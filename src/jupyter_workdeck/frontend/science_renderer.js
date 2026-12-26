/* Orthographic camera shared by WebGL2 and the Canvas fallback.
   GPU instances are spheres or round-ended rods, in Cartesian units. */
(() => {
  'use strict';
  const { length, add, sub, times, coord } = globalThis.WorkdeckGeometry;
  const vertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 a;
layout(location=1) in vec3 b;
layout(location=2) in vec3 rgb;
layout(location=3) in float radius;
uniform mat3 rotation;
uniform vec3 origin;
uniform vec2 viewport;
uniform vec2 pan;
uniform float magnify;
uniform float depth;
out vec3 tint;
flat out vec3 start;
flat out vec3 stop;
flat out float rad;
void main(){
  vec3 p=rotation*(a-origin)*magnify;
  vec3 q=rotation*(b-origin)*magnify;
  p.xy+=viewport*.5+pan;
  q.xy+=viewport*.5+pan;
  start=p; stop=q; tint=rgb;
  rad=max(radius*magnify,radius<0. ? .62 : 1.15);
  vec2 stepv=q.xy-p.xy;
  vec2 dir=length(stepv)>.0001?normalize(stepv):vec2(1.,0.);
  vec2 normal=vec2(-dir.y,dir.x);
  float side=(gl_VertexID%2==0)?-1.:1.;
  vec2 at=(gl_VertexID<2)?p.xy-rad*dir:q.xy+rad*dir;
  gl_Position=vec4((at+normal*side*rad)/viewport*2.-1.,0.,1.);
}`;
  const fragment = `#version 300 es
precision highp float;
in vec3 tint;
flat in vec3 start;
flat in vec3 stop;
flat in float rad;
uniform float depth;
out vec4 color;
void main(){
  vec2 axis=stop.xy-start.xy;
  float t=clamp(dot(axis,gl_FragCoord.xy-start.xy)/max(1.e-8,dot(axis,axis)),0.,1.);
  vec3 p=mix(start,stop,t);
  vec2 xy=(gl_FragCoord.xy-p.xy)/rad;
  float r2=dot(xy,xy);
  if(r2>1.) discard;
  vec3 n=vec3(xy,sqrt(max(0.,1.-r2)));
  gl_FragDepth=clamp(.5-(p.z+n.z*rad)/depth,0.,1.);
  vec3 light=normalize(vec3(-.44,.68,1.));
  float d=max(0.,dot(n,light));
  float shine=pow(max(0.,dot(n,normalize(light+vec3(0.,0.,1.)))),30.);
  color=vec4(tint*(.42+.63*d)+.38*shine+.07*(1.-n.z),1.);
}`;
  const colors = new Map();
  function rgb(hex) {
    if (!colors.has(hex))
      colors.set(
        hex,
        [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255),
      );
    return colors.get(hex);
  }
  function gpu() {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) return null;
    const program = gl.createProgram();
    function attach(type, source) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    attach(gl.VERTEX_SHADER, vertex);
    attach(gl.FRAGMENT_SHADER, fragment);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.enable(gl.DEPTH_TEST);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    for (let i = 0; i < 4; i++) {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, i === 3 ? 1 : 3, gl.FLOAT, false, 40, i * 12);
      gl.vertexAttribDivisor(i, 1);
    }
    const loc = (name) => gl.getUniformLocation(program, name);
    const rotation = loc('rotation'),
      origin = loc('origin'),
      viewport = loc('viewport'),
      pan = loc('pan'),
      magnify = loc('magnify'),
      depth = loc('depth');
    let instances = 0;
    function load(scene, opts) {
      const data = new Float32Array((scene.atoms.length + 2 * scene.links.length + 12) * 10);
      let pos = 0;
      function addShape(a, b, color, r) {
        data.set(a, pos);
        data.set(b, pos + 3);
        data.set(rgb(color), pos + 6);
        data[pos + 9] = r;
        pos += 10;
      }
      segments(scene, opts, addShape);
      for (const a of scene.atoms) addShape(a.p, a.p, a.color, size(a, opts));
      gl.bufferData(gl.ARRAY_BUFFER, data.subarray(0, pos), gl.STATIC_DRAW);
      instances = pos / 10;
    }
    function draw(ctx, camera, w, h) {
      if (gl.isContextLost()) return false;
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      if (gl.drawingBufferWidth !== w || gl.drawingBufferHeight !== h) return false;
      gl.viewport(0, 0, w, h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const m = camera.matrix;
      gl.uniformMatrix3fv(rotation, false, [
        m[0][0],
        m[1][0],
        m[2][0],
        m[0][1],
        m[1][1],
        m[2][1],
        m[0][2],
        m[1][2],
        m[2][2],
      ]);
      gl.uniform3fv(origin, camera.center);
      gl.uniform2f(viewport, w, h);
      gl.uniform2f(pan, camera.panX, -camera.panY);
      gl.uniform1f(magnify, camera.scale);
      gl.uniform1f(depth, Math.max(100, 8 * camera.radius * camera.scale));
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, instances);
      ctx.drawImage(canvas, 0, 0);
      return true;
    }
    function free() {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    }
    return { draw, load, free };
  }
  function segments(scene, o, emit) {
    if (o.cell)
      scene.corners.forEach((v, i) => {
        for (let j = 0; j < 3; j++)
          if (!(i & (1 << j)))
            emit(v, scene.corners[i | (1 << j)], i ? '#617491' : ['#f07874', '#7fd99a', '#71bef5'][j], -1);
      });
    const radius = scene.trace ? 0.27 : o.mode === 'Wireframe' ? -1 : 0.086;
    for (const [i, j, shift] of scene.links) {
      const a = scene.atoms[i],
        b = scene.atoms[j];
      const half = times(sub(shift ? add(b.p, shift) : b.p, a.p), 0.5);
      emit(a.p, add(a.p, half), shift ? '#59e4dc' : a.color, radius);
      emit(b.p, sub(b.p, half), shift ? '#59e4dc' : b.color, radius);
    }
  }
  function size(a, o) {
    return o.mode === 'Space fill'
      ? a.vdw
      : o.mode === 'Wireframe'
        ? 0.065
        : o.mode === 'Trace'
          ? 0.36
          : Math.min(0.66, 0.16 + 0.27 * a.r);
  }
  function rotation(x, y) {
    const c = Math.cos(y),
      s = Math.sin(y),
      u = Math.cos(x),
      v = Math.sin(x);
    return [
      [c, 0, s],
      [s * v, u, -c * v],
      [-s * u, v, c * u],
    ];
  }
  function fit(scene, o) {
    const lo = [Infinity, Infinity, Infinity],
      hi = [-Infinity, -Infinity, -Infinity];
    function include(p, r) {
      for (let j = 0; j < 3; j++) {
        lo[j] = Math.min(lo[j], p[j] - r);
        hi[j] = Math.max(hi[j], p[j] + r);
      }
    }
    for (const atom of scene.atoms) include(atom.p, size(atom, o));
    if (o.cell) for (const p of scene.corners) include(p, 0);
    if (!Number.isFinite(lo[0])) return { center: [0, 0, 0], radius: 1 };
    const center = times(add(lo, hi), 0.5);
    let radius = 0.6;
    for (const a of scene.atoms) radius = Math.max(radius, length(sub(a.p, center)) + size(a, o));
    if (o.cell) for (const p of scene.corners) radius = Math.max(radius, length(sub(p, center)));
    return { center, radius };
  }
  function create(canvas) {
    const ctx = canvas.getContext('2d', { alpha: false });
    let engine = null;
    try {
      engine = gpu();
    } catch (err) {
      console.warn('Workdeck graphics fallback', err.message);
    }
    let scene, o, bounds, project, ratio, scale;
    function set(data, options, refit = true) {
      scene = data;
      o = options;
      if (refit || !bounds) bounds = fit(scene, o);
      engine?.load(scene, o);
    }
    function pick(x, y) {
      if (!project) return -1;
      let best = -1,
        score = -Infinity;
      scene.atoms.forEach((a, i) => {
        const p = project(a.p),
          dist = Math.hypot(p[0] - x * ratio, p[1] - y * ratio);
        const r = Math.max(1.15, size(a, o) * scale);
        const z = dist <= r ? p[2] + Math.sqrt(r * r - dist * dist) : -1e30 * (1 + dist);
        if (dist <= Math.max(r, 7 * ratio) && z > score) {
          score = z;
          best = i;
        }
      });
      return best;
    }
    function fallback(w, h, drag) {
      const fast = drag && (scene.atoms.length > 8000 || scene.links.length > 12000);
      if (!fast) {
        ctx.lineCap = 'round';
        segments(scene, o, (a, b, c, r) => {
          const p = project(a),
            q = project(b);
          ctx.strokeStyle = c;
          ctx.lineWidth = Math.max(1.3, 2 * r * scale);
          ctx.beginPath();
          ctx.moveTo(p[0], p[1]);
          ctx.lineTo(q[0], q[1]);
          ctx.stroke();
        });
      }
      const order = [];
      for (let i = 0; i < scene.atoms.length; i += fast ? Math.ceil(scene.atoms.length / 8000) : 1) {
        const a = scene.atoms[i],
          [x, y, z] = project(a.p),
          r = Math.max(1.15, size(a, o) * scale);
        if (x + r < 0 || y + r < 0 || x - r > w || y - r > h) continue;
        order.push([x, y, z, r, a.color]);
      }
      order.sort((a, b) => a[2] - b[2]);
      for (const [x, y, , r, color] of order) {
        if (r < 2.1) {
          ctx.fillStyle = color;
          ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
          continue;
        }
        if (r > 5 && !fast && order.length < 5000) {
          const g = ctx.createRadialGradient(x - 0.33 * r, y - 0.38 * r, 0, x, y, r);
          g.addColorStop(0, '#ffffff');
          g.addColorStop(0.31, color);
          g.addColorStop(1, color + '65');
          ctx.fillStyle = g;
        } else ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    function paint(view, picks, exporting = false) {
      const cw = canvas.clientWidth,
        ch = canvas.clientHeight;
      if (!cw || !ch || !bounds) return;
      ratio = Math.min(
        4096 / Math.max(cw, ch),
        exporting ? Math.max(2, 2400 / Math.max(cw, ch)) : Math.min(2, window.devicePixelRatio || 1),
      );
      const w = Math.round(cw * ratio),
        h = Math.round(ch * ratio);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      const bg = ctx.createRadialGradient(w * 0.49, h * 0.46, 0, w * 0.5, h * 0.5, Math.hypot(w, h) * 0.6);
      bg.addColorStop(0, '#223b57');
      bg.addColorStop(1, '#0b172a');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);
      scale = (0.45 * Math.min(w, h) * view.zoom) / bounds.radius;
      const matrix = rotation(view.x, view.y),
        panX = view.panX * ratio,
        panY = view.panY * ratio;
      project = (p) => {
        const v = coord(matrix, sub(p, bounds.center));
        return [w / 2 + panX + v[0] * scale, h / 2 + panY - v[1] * scale, v[2] * scale];
      };
      if (!engine?.draw(ctx, { ...bounds, matrix, scale, panX, panY }, w, h)) {
        if (engine) {
          engine.free();
          engine = null;
        }
        fallback(w, h, view.drag && !exporting);
      }
      ctx.save();
      ctx.font = '600 ' + Math.round(12 * ratio) + 'px system-ui';
      ctx.lineWidth = 3 * ratio;
      ctx.strokeStyle = '#04142a';
      const label = (p, text, color = 'white') => {
        ctx.fillStyle = color;
        ctx.strokeText(text, p[0], p[1]);
        ctx.fillText(text, p[0], p[1]);
      };
      if (o.cell && scene.corners.length)
        for (let j = 0; j < 3; j++)
          label(project(scene.corners[1 << j]), 'abc'[j], ['#ff9997', '#98fcb6', '#9bd7ff'][j]);
      if (o.labels && scene.atoms.length <= 400)
        for (const a of scene.atoms) {
          const p = project(a.p);
          p[0] += size(a, o) * scale + 3 * ratio;
          label(p, a.e);
        }
      ctx.strokeStyle = '#fff7a4';
      ctx.lineWidth = 2 * ratio;
      let last = null;
      for (const [j, i] of picks.entries()) {
        const atom = scene.atoms[i],
          p = project(atom.p),
          r = size(atom, o) * scale + 5 * ratio;
        if (last) {
          ctx.setLineDash([6 * ratio, 4 * ratio]);
          ctx.beginPath();
          ctx.moveTo(...last.slice(0, 2));
          ctx.lineTo(p[0], p[1]);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        ctx.beginPath();
        ctx.arc(p[0], p[1], r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = '#fffaad';
        ctx.fillText(atom.e + ' ' + (j + 1), p[0] + r, p[1] - 3 * ratio);
        last = p;
      }
      ctx.restore();
      canvas.dataset.engine = engine ? 'WebGL2' : 'Canvas';
    }
    return {
      set,
      paint,
      pick,
      refit: () => {
        bounds = fit(scene, o);
      },
      dispose: () => engine?.free(),
    };
  }
  globalThis.WorkdeckRenderer = Object.freeze({ create, rotation, fit });
})();
