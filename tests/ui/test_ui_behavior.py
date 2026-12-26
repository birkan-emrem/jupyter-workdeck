import json
import shutil
import subprocess
import textwrap
from importlib.resources import files

import pytest


def _run_desktop_js(script_body: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not available for frontend behavior checks")
    frontend = files("jupyter_workdeck.frontend")
    js_path = frontend.joinpath("desktop.js")
    path_utils_path = frontend.joinpath("path_utils.js")
    payload = {
        "currentPath": "/workspace",
        "listing": {"items": []},
        "style": "platinum",
        "appearance": "light",
        "density": "comfortable",
        "safeRoot": "/workspace",
        "actions": False,
        "editor": True,
        "apiBase": "/workdeck",
        "sessionId": "sid",
        "capability": "tok",
    }
    behavior_script = f"(async () => {{\n{script_body}\n}})()"
    runner = f"""
        const fs = require('fs');
        const vm = require('vm');
        const js = fs.readFileSync({json.dumps(str(path_utils_path))}, 'utf8') + '\\n' + fs.readFileSync({json.dumps(str(js_path))}, 'utf8');
        const payload = {json.dumps(payload)};
        const baseNode = {{
          innerHTML: '', style: {{}}, appendChild: () => {{}}, remove: () => {{}}, focus: () => {{}},
          classList: {{add: () => {{}}, remove: () => {{}}}},
          querySelector: () => null, querySelectorAll: () => [],
        }};
        const context = {{
          console,
          setTimeout: () => 0,
          clearTimeout: () => {{}},
          confirm: () => true,
          window: {{parent: {{}}, location: {{pathname: '/lab'}}, addEventListener: () => {{}}, frameElement: null, innerWidth: 1200, innerHeight: 800}},
          navigator: {{clipboard: {{writeText: () => {{}}}}}},
          document: {{
            cookie: '',
            body: {{focus: () => {{}}}},
            head: {{appendChild: () => {{}}}},
            documentElement: {{clientWidth: 1200, clientHeight: 800}},
            createElement: (tag) => Object.assign({{}}, baseNode, {{tagName: tag, id: '', textContent: ''}}),
            getElementById: (id) => id === 'payload' ? {{textContent: JSON.stringify(payload)}} : Object.assign({{}}, baseNode),
            querySelector: () => null,
            querySelectorAll: () => [],
            addEventListener: () => {{}},
          }},
          fetch: async () => ({{text: async () => '{{"ok": true}}', ok: true}}),
        }};
        context.window.window = context.window;
        context.window.document = context.document;
        context.window.parent.location = context.window.location;
        context.global = context;
        vm.createContext(context);
        vm.runInContext(js, context);
        vm.runInContext({json.dumps(behavior_script)}, context).catch(err => {{
          console.error(err && err.stack || err);
          process.exit(1);
        }});
    """
    result = subprocess.run(
        [node, "-e", runner],
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(result.stdout.strip())


def test_frontend_javascript_parses_in_node():
    result = _run_desktop_js("console.log(JSON.stringify({ok: typeof renderMenu === 'function'}));")
    assert result == {"ok": True}


def test_double_click_behavior_routes_editable_files_to_editor_without_actions():
    result = _run_desktop_js(
        textwrap.dedent(
            """
            const calls = [];
            editFile = async function(it){calls.push(['edit', it.path]);};
            preview = async function(it){calls.push(['preview', it.path]);};
            refresh = async function(path){calls.push(['refresh', path]);};
            await openItem({type: 'file', name: 'note.txt', path: '/workspace/note.txt'});
            await openItem({type: 'file', name: 'image.png', path: '/workspace/image.png'});
            await openItem({type: 'directory', name: 'data', path: '/workspace/data'});
            console.log(JSON.stringify({calls}));
            """
        )
    )
    assert result["calls"] == [
        ["edit", "/workspace/note.txt"],
        ["preview", "/workspace/image.png"],
        ["refresh", "/workspace/data"],
    ]


def test_context_menu_captures_item_before_closing_menu():
    result = _run_desktop_js(
        textwrap.dedent(
            r"""
            const calls = [];
            closeMenuOnly = function(){calls.push(['close', state.menu ? state.menu.it.path : null]); state.menu = null;};
            editFile = function(it){calls.push(['edit', it ? it.path : null, state.menu === null]);};
            state.menu = {it: {type: 'file', name: 'note.txt', path: '/workspace/note.txt'}, x: 20, y: 30};
            const menu = renderMenu();
            const match = menu.match(/onclick='([^']*editFile\(__pd_it\)[^']*)'>Open editor tab/);
            if(!match) throw new Error('Open editor tab handler not found: ' + menu);
            eval(match[1]);
            console.log(JSON.stringify({calls}));
            """
        )
    )
    assert result["calls"] == [
        ["close", "/workspace/note.txt"],
        ["edit", "/workspace/note.txt", True],
    ]
