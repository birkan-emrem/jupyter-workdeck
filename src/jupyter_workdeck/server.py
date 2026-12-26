from __future__ import annotations

import asyncio
import contextlib
import json
import shutil
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import tornado.httpclient
import tornado.web
import tornado.websocket
from jupyter_server.base.handlers import APIHandler, JupyterHandler
from jupyter_server.utils import url_path_join

from . import transfers
from ._monitor import record_file_event
from ._session_report import save_session_report
from .apps_api import app_session_response, catalog_api_response, sessions_response
from .apps_discovery import discover
from .apps_manager import apps_manager
from .apps_runtime import apps_asset_root
from .apps_ui import build_apps
from .assets import asset
from .audit import audit
from .browser_api import VALID_ACTIONS as BROWSER_API_ACTIONS
from .browser_api import browser_api_response
from .browser_manager import browser_manager
from .browser_runtime import browser_asset_root
from .browser_ui import build_browser
from .constants import (
    JUPYTER_WORKDECK_STATE_DIR,
    MAX_EDIT_BYTES,
    MAX_INSERT_BYTES,
    VERSION,
)
from .diagnostics import inspect_server
from .events import workspace_key
from .gui_runtime.private_display import checked_viewer_path
from .gui_runtime.viewer_auth import origin_allowed, user_key
from .inspector import inspect_file
from .operations import (
    atomic_write,
    delete,
    diff_backup,
    duplicate,
    list_backups,
    list_trash,
    mkdir,
    preview_save_diff,
    properties,
    read_for_editor,
    rename,
    restore_backup,
    restore_from_trash,
    touch,
)
from .preview import preview_file
from .resources import get_session_lens
from .search import search_workspace
from .security import SecurityContext, WorkdeckSecurityError, authorize
from .sessions import (
    FILES_ACTIONS_SCOPE,
    FILES_EDIT_SCOPE,
    FILES_READ_SCOPE,
    SESSION_CLOSE_SCOPE,
    check_active_session,
    create_session,
    get_session,
    revoke_session,
)
from .slurm import dispatch as job_action
from .snippets import file_content_for_cell, load_snippet, path_code
from .terminal_sessions import (
    MAX_TERMINAL_INPUT_BYTES,
    active_slots,
    cleanup_dead_terminals,
    get_terminal,
    read_terminal,
    reset_terminal_snapshot,
    resize_terminal,
    start_terminal,
    stop_terminal,
    terminal_status,
    write_terminal,
)
from .tree import list_dir
from .ui import build_app
from .validation import RequestValidationError, bounded_int, bounded_text, require_mapping
from .workspaces import checkpoint, scoped_name


def _canonical_launch_root(p: Path) -> Path:
    """Return a canonical standalone server base; never climb to a project parent."""
    return p.expanduser().resolve()


def _server_root(server_app) -> Path:
    """Keep the /workdeck/open base local to this Jupyter web application."""
    root_value = None

    for attr in ("root_dir", "notebook_dir"):
        try:
            value = getattr(server_app, attr, None)
        except Exception:
            value = None
        if value:
            root_value = value
            break

    if not root_value:
        try:
            contents_manager = getattr(server_app, "contents_manager", None)
            value = getattr(contents_manager, "root_dir", None) if contents_manager else None
        except Exception:
            value = None
        if value:
            root_value = value

    root = _canonical_launch_root(Path(root_value) if root_value else Path.cwd())
    return root


def ctx_from_session(body: dict, token: str) -> SecurityContext:
    sid = body.get('session_id')
    if not sid:
        raise WorkdeckSecurityError('Missing Workdeck session id.')
    sess = get_session(str(sid), token)
    return SecurityContext(
        safe_root=sess.root,
        allow_actions=sess.allow_actions,
        editor=sess.editor,
        allow_sensitive=sess.allow_sensitive,
        max_insert_bytes=sess.max_insert_bytes,
        max_edit_bytes=sess.max_edit_bytes,
        session_id=sess.session_id,
        expires_at=sess.expires_at,
        token_version=sess.token_version,
        audience=sess.audience,
        scopes=sess.scopes,
    )


def _resolve_for_app(path_arg: str | None, launch_root: Path) -> tuple[Path, Path, str]:
    raw = path_arg or "."
    p = Path(raw).expanduser()
    if p.is_absolute():
        resolved = p.resolve()
        reason = "absolute path was used directly"
    else:
        resolved = (launch_root / p).resolve()
        reason = "relative path resolved from standalone server base"
    if resolved.exists() and resolved.is_file():
        resolved = resolved.parent
    # The standalone page may choose a subfolder, but never escape the recorded standalone server base.
    probe = resolved if resolved.exists() else resolved.parent
    if not (probe == launch_root or launch_root in probe.parents):
        raise WorkdeckSecurityError(f"Path escapes Workdeck standalone server base: {resolved}")
    if not resolved.exists() or not resolved.is_dir():
        raise FileNotFoundError(str(resolved))
    return resolved, launch_root, reason


class WorkdeckAssetsHandler(JupyterHandler):
    @tornado.web.authenticated
    def get(self, version, name):
        if version != VERSION:
            raise tornado.web.HTTPError(404, "Workdeck version mismatch. Rerun the cell.")
        try:
            content = asset(name)
        except FileNotFoundError as exc:
            raise tornado.web.HTTPError(404) from exc
        mime = "text/css" if name.endswith(".css") else "application/javascript"
        self.set_header("Content-Type", mime + "; charset=utf-8")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("Cache-Control", "private, max-age=3600")
        self.finish(content)


class WorkdeckAppHandler(JupyterHandler):
    @tornado.web.authenticated
    def get(self):
        _ = self.xsrf_token  # Set a cookie even on direct navigation outside Lab.
        try:
            path_arg = self.get_query_argument("path", ".")
            style = self.get_query_argument("style", "auto")
            appearance = self.get_query_argument("appearance", "auto")
            density = self.get_query_argument("density", "auto")
            actions = self.get_query_argument("actions", "0").lower() in {"1", "true", "yes"}
            editor = self.get_query_argument("editor", "0").lower() in {"1", "true", "yes"}
            allow_sensitive = self.get_query_argument("allow_sensitive", "0").lower() in {"1", "true", "yes"}
            root, launch_root, reason = _resolve_for_app(path_arg, self.settings["workdeck_root"])
            ctx = SecurityContext(
                safe_root=root,
                allow_actions=bool(actions),
                editor=bool(editor),
                allow_sensitive=bool(allow_sensitive),
            )
            sess, token = create_session(
                root,
                actions=bool(actions),
                editor=bool(editor),
                allow_sensitive=bool(allow_sensitive),
                max_insert_bytes=MAX_INSERT_BYTES,
                max_edit_bytes=MAX_EDIT_BYTES,
                audience="desktop",
            )
            html_doc = build_app(
                root,
                ctx,
                actions=bool(actions),
                editor=bool(editor),
                height=900,
                style=style,
                appearance=appearance,
                density=density,
                session_id=sess.session_id,
                capability_token=token,
                companion=False,
                root_input=path_arg,
                python_cwd="standalone server page; no notebook kernel cwd",
                launch_root=str(launch_root),
                base_used=str(launch_root),
                root_strategy="standalone-launch-root-only",
                literal_root=str(root),
                project_root="",
                root_reason=reason + "; standalone page does not create or require Untitled.ipynb",
                session=True,
                watch=self.get_query_argument("watch", "0").lower() in {"1", "true", "yes"},
                snapshot=self.get_query_argument("snapshot", "0").lower() in {"1", "true", "yes"},
                refresh=max(1, int(self.get_query_argument("refresh", "3"))),
            )
            self.set_header("Content-Type", "text/html; charset=utf-8")
            self.set_header("Cache-Control", "no-store")
            self.finish(html_doc)
        except (WorkdeckSecurityError, PermissionError) as e:
            self.set_status(403); self.finish(str(e))
        except Exception as e:
            self.set_status(400); self.finish(str(e))


_ACTION_SCOPES = {
    "workspace_slots":"workspace.read","workspace_diagnostics":"workspace.read",
    "workspace_load":"workspace.read", "workspace_save":"workspace.save",
    "jobs_status": "jobs.read", "jobs_history": "jobs.read", "jobs_tail": "jobs.read", "jobs_gpu": "jobs.read",
    "jobs_prepare": "jobs.control", "jobs_confirm": "jobs.control",
    "list": FILES_READ_SCOPE,
    "changes": FILES_READ_SCOPE,
    "download": FILES_READ_SCOPE,
    "upload": FILES_ACTIONS_SCOPE,
    "transfer": FILES_ACTIONS_SCOPE,
    "search": FILES_READ_SCOPE,
    "preview": FILES_READ_SCOPE,
    "read": FILES_READ_SCOPE,
    "trash": FILES_READ_SCOPE,
    "backups": FILES_READ_SCOPE,
    "diff_backup": FILES_READ_SCOPE,
    "session": FILES_READ_SCOPE,
    "snapshot": FILES_READ_SCOPE,
    "properties": FILES_READ_SCOPE,
    "snippet": FILES_READ_SCOPE,
    "write": FILES_EDIT_SCOPE,
    "preview_save": FILES_EDIT_SCOPE,
    "mkdir": FILES_ACTIONS_SCOPE,
    "touch": FILES_ACTIONS_SCOPE,
    "rename": FILES_ACTIONS_SCOPE,
    "delete": FILES_ACTIONS_SCOPE,
    "restore": FILES_ACTIONS_SCOPE,
    "restore_backup": FILES_ACTIONS_SCOPE,
    "duplicate": FILES_ACTIONS_SCOPE,
    "session_export": FILES_ACTIONS_SCOPE,
    "terminal_start": "terminal.start",
    "terminal_read": "terminal.read",
    "terminal_input": "terminal.input",
    "terminal_resize": "terminal.resize",
    "terminal_status": "terminal.status",
    "terminal_reset_snapshot": "terminal.reset",
    "terminal_stop": "terminal.stop",
    "session_close": SESSION_CLOSE_SCOPE,
}


def _require_action_scope(action: str, ctx: SecurityContext) -> None:
    action = str(action)
    required = _ACTION_SCOPES.get(action)
    if not required:
        return
    if action.startswith("terminal_"):
        if ctx.token_version < 2:
            raise WorkdeckSecurityError(
                "Terminal access is unavailable in this output. Rerun the workspace cell."
            )
        if ctx.audience != "terminal":
            raise WorkdeckSecurityError("Workdeck Terminal actions require a terminal capability audience.")
    elif action != "session_close" and ctx.audience not in {"desktop", "legacy-desktop"}:
        raise WorkdeckSecurityError("Workdeck file actions require a desktop capability audience.")
    if required in ctx.scopes:
        return
    raise WorkdeckSecurityError(
        f"Workdeck capability does not grant the required scope: {required}."
    )


def _terminal_offset(data: dict, ctx: SecurityContext) -> int | None:
    if "offset" not in data or not any(x.startswith("workspace.pty.") for x in ctx.scopes):
        return None
    return bounded_int(data, "offset", default=0, minimum=0, maximum=2**53-1)


class WorkdeckHandler(APIHandler):
    @tornado.web.authenticated
    async def post(self, action):
        try:
            body = require_mapping(self.get_json_body())
            token = self.request.headers.get('X-Workdeck-Token') or body.get('capability') or ''
            ctx = ctx_from_session(body, token)
            _require_action_scope(action, ctx)
            path = body.get('path', str(ctx.safe_root))
            if action in ('workspace_load','workspace_save'):
                result = await asyncio.to_thread(checkpoint, action, body, ctx)
                if action == 'workspace_load':
                    result['scheduler'] = bool(shutil.which('squeue'))
            elif action=="workspace_diagnostics":
                result=await asyncio.to_thread(inspect_server,ctx.safe_root,probe=body.get("probe") is True)
            elif action=="workspace_slots":
                key=scoped_name(ctx)
                keys={name:workspace_key(ctx.safe_root,key+name) for name in ("terminal","terminal2","terminal3")}
                result={"ok":True,"active":active_slots(ctx.safe_root,keys)}
            elif action.startswith('jobs_'):
                result = await asyncio.to_thread(job_action, action, body, ctx)
            elif action == "list":
                result = await asyncio.to_thread(
                    list_dir, path, ctx, show_hidden=body.get("show_hidden") is True,
                    offset=bounded_int(body,"offset",default=0,minimum=0,maximum=100000000)
                )
                if result.get("fingerprint") and result["fingerprint"]==body.get("known"):
                    result={"unchanged":True}
            elif action == "changes":
                result = await asyncio.to_thread(transfers.changes,ctx,body)
            elif action == "upload":
                result = await asyncio.to_thread(transfers.upload,ctx,body)
                record_file_event(ctx.safe_root, "upload", result["path"])
            elif action == "transfer":
                result = await asyncio.to_thread(transfers.transfer,ctx,body)
                for entry in result["completed"]:
                    record_file_event(ctx.safe_root, body["operation"], entry["path"])
            elif action == "download":
                name, data = await asyncio.to_thread(transfers.download, ctx, body)
                self.set_header("Content-Type","application/octet-stream")
                self.set_header("Cache-Control","private, no-store")
                self.set_header("X-Content-Type-Options","nosniff")
                self.set_header("Content-Disposition","attachment; filename*=UTF-8''"+quote(name,safe=""))
                self.finish(data)
                return
            elif action == 'search': result = await asyncio.to_thread(search_workspace, path, bounded_text(body, 'query', max_length=500), ctx, max_results=bounded_int(body, 'max_results', default=80, minimum=1, maximum=500), include_content=bool(body.get('include_content') or False), show_hidden=body.get('show_hidden') is True)
            elif action == 'preview' and body.get('inspector'): result = await asyncio.to_thread(inspect_file, path, ctx, body)
            elif action == 'preview': result = await asyncio.to_thread(preview_file, path, ctx, max_bytes=body.get('max_bytes'), allow_large=bool(body.get('allow_large') or False))
            elif action == 'read': result = await asyncio.to_thread(read_for_editor, path, ctx)
            elif action == 'write':
                result = await asyncio.to_thread(atomic_write, path, body.get('content', ''), ctx, body.get('mtime'), body.get('revision'))
                record_file_event(ctx.safe_root, 'write', result.get('path', path))
            elif action == 'preview_save': result = await asyncio.to_thread(preview_save_diff, path, body.get('content', ''), ctx, body.get('mtime'), body.get('revision'))
            elif action == 'mkdir':
                result = await asyncio.to_thread(mkdir, path, ctx)
                record_file_event(ctx.safe_root, 'mkdir', result.get('path', path))
            elif action == 'touch':
                result = await asyncio.to_thread(touch, path, ctx, body.get('content', ''))
                record_file_event(ctx.safe_root, 'touch', result.get('path', path))
            elif action == 'rename':
                old_path = path
                result = await asyncio.to_thread(rename, path, body['new_name'], ctx)
                files = {'created': [{'path': result.get('path', old_path)}], 'modified': [], 'deleted': [{'path': old_path}]}
                record_file_event(ctx.safe_root, 'rename', result.get('path', old_path), files=files)
            elif action == 'delete':
                old_path = path
                result = await asyncio.to_thread(delete, path, ctx)
                record_file_event(ctx.safe_root, 'delete', old_path)
            elif action == 'trash': result = await asyncio.to_thread(list_trash, ctx)
            elif action == 'restore':
                result = await asyncio.to_thread(restore_from_trash, str(body.get('trash_id', '')), ctx, body.get('new_name'))
                record_file_event(ctx.safe_root, 'restore', result.get('path', ctx.safe_root))
            elif action == 'backups': result = await asyncio.to_thread(list_backups, path, ctx)
            elif action == 'diff_backup': result = await asyncio.to_thread(diff_backup, path, ctx, body.get('backup_id'))
            elif action == 'restore_backup': result = await asyncio.to_thread(restore_backup, path, ctx, str(body.get('backup_id', '')), body.get('new_name'))
            elif action == 'session': result = await asyncio.to_thread(get_session_lens, path, ctx)
            elif action == 'session_export':
                if not ctx.allow_actions:
                    raise WorkdeckSecurityError('Saving a Session Report requires actions=True.')
                data = await asyncio.to_thread(get_session_lens, path, ctx)
                frontend_changes = body.get('changes')
                if isinstance(frontend_changes, dict):
                    data['workspace_changes'] = frontend_changes
                result = save_session_report(
                    ctx.safe_root,
                    data,
                    format=str(body.get('format') or 'markdown'),
                    event_limit=int(body.get('event_limit') or 40),
                )
                audit(ctx.safe_root, 'session_export', Path(result['path']))
                record_file_event(ctx.safe_root, 'session_export', Path(result['path']))
            elif action == 'snapshot': result = await asyncio.to_thread(get_session_lens, path, ctx)
            elif action == 'duplicate':
                result = duplicate(path, ctx)
                record_file_event(ctx.safe_root, 'duplicate', result.get('path', path))
            elif action == 'properties': result = properties(path, ctx)
            elif action == 'terminal_start':
                await asyncio.to_thread(cleanup_dead_terminals)
                slot = scoped_name(ctx, "workspace.pty.") if any(x.startswith("workspace.pty.") for x in ctx.scopes) else ""
                start_dir=authorize(body.get("start_dir") or ctx.safe_root,"list",ctx)
                result = await asyncio.to_thread(start_terminal, ctx.safe_root, slot=slot,start_dir=start_dir, shell=bounded_text(body, 'shell', default='', max_length=512) or None, rows=bounded_int(body, 'rows', default=24, minimum=2, maximum=500), cols=bounded_int(body, 'cols', default=100, minimum=2, maximum=1000))  # nosec B604
                result["max_input_bytes"] = MAX_TERMINAL_INPUT_BYTES
                audit(ctx.safe_root, 'terminal_start', ctx.safe_root, shell=result.get('shell'), pid=result.get('pid'))  # nosec B604
            elif action == 'terminal_read':
                result = await asyncio.to_thread(read_terminal, bounded_text(body, 'terminal_id', max_length=128, allow_empty=False), ctx.safe_root, bounded_int(body, 'max_bytes', default=65536, minimum=1, maximum=1048576), _terminal_offset(body,ctx))
            elif action == 'terminal_input':
                result = await asyncio.to_thread(write_terminal, bounded_text(body, 'terminal_id', max_length=128, allow_empty=False), ctx.safe_root, bounded_text(body, 'data', max_length=262144))
            elif action == 'terminal_resize':
                result = resize_terminal(bounded_text(body, 'terminal_id', max_length=128, allow_empty=False), ctx.safe_root, bounded_int(body, 'rows', default=24, minimum=2, maximum=500), bounded_int(body, 'cols', default=100, minimum=2, maximum=1000))
            elif action == 'terminal_status':
                result = await asyncio.to_thread(terminal_status, str(body.get('terminal_id', '')), ctx.safe_root, shared=True)
            elif action == 'terminal_reset_snapshot':
                result = await asyncio.to_thread(reset_terminal_snapshot, str(body.get('terminal_id', '')), ctx.safe_root)
                audit(ctx.safe_root, 'terminal_reset_snapshot', ctx.safe_root)
            elif action == 'terminal_stop':
                result = await asyncio.to_thread(stop_terminal, str(body.get('terminal_id', '')), ctx.safe_root)
                audit(ctx.safe_root, 'terminal_stop', ctx.safe_root)
            elif action == 'session_close':
                revoke_session(ctx.session_id, ctx.expires_at)
                result = {'ok': True, 'revoked': True, 'session_id': ctx.session_id}
            elif action == 'snippet':
                kind = body.get('kind', 'load')
                p = authorize(path, 'snippet', ctx)
                if kind == 'content':
                    code = file_content_for_cell(p, ctx)
                    audit(ctx.safe_root, 'insert_content', p, bytes=len(code.encode('utf-8')))
                elif kind == 'path':
                    code = path_code(p)
                    audit(ctx.safe_root, 'insert_path', p)
                else:
                    code = load_snippet(p)
                    audit(ctx.safe_root, 'insert_load_snippet', p)
                result = {'ok': True, 'code': code}
            else:
                raise tornado.web.HTTPError(404, f'Unknown action: {action}')
            self.finish(json.dumps(result, default=str))
        except (WorkdeckSecurityError, PermissionError) as e:
            self.set_status(403); self.finish(json.dumps({'ok': False, 'error': str(e), 'type': 'security'}))
        except RequestValidationError as e:
            self.set_status(400); self.finish(json.dumps({'ok': False, 'error': str(e), 'type': 'validation'}))
        except Exception as e:
            self.set_status(400); self.finish(json.dumps({'ok': False, 'error': str(e), 'type': 'error'}))




class WorkdeckAuthenticatedWebSocketHandler(JupyterHandler, tornado.websocket.WebSocketHandler):
    """Jupyter-authenticated WebSocket base with strict viewer-origin checks."""

    async def prepare(self):
        await super().prepare(_redirect_to_login=False)
        if self.current_user is None or not self.request.headers.get("Origin"):
            raise tornado.web.HTTPError(403, "An authenticated browser connection is required.")

    def check_origin(self, origin: str) -> bool:
        return origin_allowed(origin, self.request.headers, self.settings)

    @property
    def authenticated_user_key(self) -> str:
        return user_key(self.current_user)


def _vnc_pointer_event(data: bytes) -> tuple[int, int, int] | None:
    """Decode an exact RFB PointerEvent without interpreting other frames."""
    if len(data) != 6 or data[0] != 5:
        return None
    return data[1], int.from_bytes(data[2:4], "big"), int.from_bytes(data[4:6], "big")


class WorkdeckVNCWebSocketProxyHandler(WorkdeckAuthenticatedWebSocketHandler):
    """Shared authenticated WebSocket-to-raw-VNC bridge."""

    def select_subprotocol(self, subprotocols):
        if "binary" in subprotocols:
            return "binary"
        if "base64" in subprotocols:
            return "base64"
        return subprotocols[0] if subprotocols else None

    async def _resolve_vnc_state(self, *args) -> dict[str, Any]:
        raise NotImplementedError

    def _default_log_path(self, state: dict[str, Any], *args) -> Path:
        raise NotImplementedError

    def _not_running_reason(self) -> str:
        return "Workdeck VNC session is not running"

    def _forbidden_reason(self) -> str:
        return "Workdeck VNC session belongs to another user"

    def _connect_failure_reason(self) -> str:
        return "Could not connect to local VNC server"

    async def open(self, *args):
        self._base64 = self.selected_subprotocol == "base64"
        self._reader_task = None
        self._writer_task = None
        self._write_queue = asyncio.Queue(maxsize=512)
        self._tcp_reader = None
        self._tcp_writer = None
        self._pending_pointer = None
        self._pointer_timer = None
        self._last_pointer_mask = None
        self._pointer_received = 0
        self._pointer_coalesced = 0
        try:
            state = await self._resolve_vnc_state(*args)
        except PermissionError:
            self.close(code=1008, reason=self._forbidden_reason())
            return
        if not state.get("viewer_available", state.get("running")) or not state.get("vnc_socket"):
            self.close(code=1011, reason=self._not_running_reason())
            return
        log_path = self._default_log_path(state, *args)
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_path = log_path
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(
                    f"{time.strftime('%Y-%m-%d %H:%M:%S')} open selected={self.selected_subprotocol!r} "
                    f"user={self.authenticated_user_key!r}\n"
                )
        except Exception:
            self._log_path = None
        try:
            self._tcp_reader, self._tcp_writer = await asyncio.wait_for(
                asyncio.open_unix_connection(checked_viewer_path(state["vnc_socket"])), timeout=5.0
            )
        except Exception as error:
            self._ws_log("connect error " + repr(error))
            self.close(code=1011, reason=self._connect_failure_reason())
            return
        self._reader_task = asyncio.create_task(self._read_vnc())
        self._writer_task = asyncio.create_task(self._write_vnc())

    def _ws_log(self, text: str):
        try:
            log_path = getattr(self, "_log_path", None)
            if isinstance(log_path, Path):
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        except Exception:
            pass

    async def _read_vnc(self):
        import base64

        reader = getattr(self, "_tcp_reader", None)
        if reader is None:
            return
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                if self._base64:
                    await self.write_message(base64.b64encode(data).decode("ascii"), binary=False)
                else:
                    await self.write_message(data, binary=True)
        except Exception as error:
            self._ws_log("read_vnc error " + repr(error))
        with contextlib.suppress(Exception):
            self.close()

    async def _write_vnc(self):
        writer = getattr(self, "_tcp_writer", None)
        queue = getattr(self, "_write_queue", None)
        if writer is None or queue is None:
            return
        try:
            while True:
                first = await queue.get()
                chunks = [first]
                total = len(first)
                # noVNC emits many tiny pointer/key packets. Preserve protocol
                # order while draining the TCP socket once per short batch.
                while total < 65536:
                    try:
                        chunk = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                writer.write(b"".join(chunks))
                await writer.drain()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._ws_log("write_vnc error " + repr(error))
            with contextlib.suppress(Exception):
                self.close(code=1011, reason=self._connect_failure_reason())

    def _flush_pointer_nowait(self):
        self._pointer_timer = None
        data = self._pending_pointer
        self._pending_pointer = None
        queue = getattr(self, "_write_queue", None)
        if data is None or queue is None:
            return
        try:
            queue.put_nowait(data)
        except asyncio.QueueFull:
            # Never let an obsolete position enlarge an already backlogged
            # input queue. The next pointer or button event carries position.
            self._pointer_coalesced += 1

    async def _flush_pointer(self):
        timer = getattr(self, "_pointer_timer", None)
        if timer is not None:
            timer.cancel()
        self._pointer_timer = None
        data = self._pending_pointer
        self._pending_pointer = None
        queue = getattr(self, "_write_queue", None)
        if data is not None and queue is not None:
            await queue.put(data)

    def _schedule_pointer(self, data: bytes):
        if self._pending_pointer is not None:
            self._pointer_coalesced += 1
        self._pending_pointer = data
        if self._pointer_timer is None:
            self._pointer_timer = asyncio.get_running_loop().call_later(1 / 60, self._flush_pointer_nowait)

    async def on_message(self, message):
        import base64

        queue = getattr(self, "_write_queue", None)
        if queue is None:
            return
        try:
            if isinstance(message, str):
                data = base64.b64decode(message) if self._base64 else message.encode("latin1")
            else:
                data = bytes(message)
            pointer = _vnc_pointer_event(data)
            if pointer is not None:
                self._pointer_received += 1
                mask = pointer[0]
                if self._last_pointer_mask is not None and mask == self._last_pointer_mask:
                    self._schedule_pointer(data)
                    return
                await self._flush_pointer()
                self._last_pointer_mask = mask
            else:
                # Key, wheel/button transitions, and all protocol messages are
                # ordered immediately after the newest queued pointer position.
                await self._flush_pointer()
            await queue.put(data)
        except Exception as error:
            self._ws_log("queue_vnc error " + repr(error))
            self.close(code=1011, reason=self._connect_failure_reason())

    def on_close(self):
        with contextlib.suppress(Exception):
            pointer_timer = getattr(self, "_pointer_timer", None)
            if pointer_timer is not None:
                pointer_timer.cancel()
        self._ws_log(
            "pointer input received="
            + str(getattr(self, "_pointer_received", 0))
            + " coalesced="
            + str(getattr(self, "_pointer_coalesced", 0))
        )
        with contextlib.suppress(Exception):
            reader_task = getattr(self, "_reader_task", None)
            if reader_task is not None:
                reader_task.cancel()
        with contextlib.suppress(Exception):
            writer_task = getattr(self, "_writer_task", None)
            if writer_task is not None:
                writer_task.cancel()
        with contextlib.suppress(Exception):
            writer = getattr(self, "_tcp_writer", None)
            if writer is not None:
                writer.close()


class WorkdeckTerminalWebSocketHandler(WorkdeckAuthenticatedWebSocketHandler):
    """Authenticated bidirectional PTY transport for Workdeck Terminal."""

    async def open(self):
        self._terminal_authenticated = False
        self._terminal_reader_task = None
        self._terminal_id = ""
        self._terminal_ctx = None
        await self.write_message(json.dumps({"type": "hello", "transport": "workdeck-terminal-v1"}))

    async def on_message(self, message):
        if not isinstance(message, str) or len(message.encode("utf-8", errors="replace")) > 524288:
            self.close(code=1009, reason="Terminal WebSocket message is too large")
            return
        try:
            payload = require_mapping(json.loads(message or "{}"))
            message_type = bounded_text(payload, "type", default="", max_length=32)
            if not self._terminal_authenticated:
                if message_type != "authenticate":
                    raise WorkdeckSecurityError("Authenticate the Workdeck Terminal WebSocket first.")
                token = bounded_text(payload, "capability", default="", max_length=8192, allow_empty=False)
                body = {
                    "session_id": bounded_text(payload, "session_id", default="", max_length=128, allow_empty=False),
                    "path": bounded_text(payload, "path", default="", max_length=4096, allow_empty=False),
                }
                ctx = ctx_from_session(body, token)
                for action in ("terminal_read", "terminal_input", "terminal_resize", "terminal_status"):
                    _require_action_scope(action, ctx)
                terminal_id = bounded_text(payload, "terminal_id", default="", max_length=128, allow_empty=False)
                status = await asyncio.to_thread(terminal_status, terminal_id, ctx.safe_root, shared=True)
                self._terminal_ctx = ctx
                self._terminal_id = terminal_id
                self._terminal_offset = _terminal_offset(payload,ctx)
                self._terminal_check_at = time.monotonic() + 2.0
                self._terminal_authenticated = True
                await self.write_message(json.dumps({
                    "type": "ready",
                    "terminal_id": terminal_id,
                    "pid": status.get("pid"),
                    "proxy_stage": "terminal-attached",
                }))
                self._terminal_reader_task = asyncio.create_task(self._pump_terminal_output())
                return

            ctx = self._terminal_ctx
            if ctx is None:
                raise WorkdeckSecurityError("Terminal WebSocket authentication state was lost.")
            await self._check_authorization(ctx)
            if message_type == "input":
                _require_action_scope("terminal_input", ctx)
                data = bounded_text(payload, "data", default="", max_length=262144)
                await asyncio.to_thread(write_terminal, self._terminal_id, ctx.safe_root, data)
            elif message_type == "resize":
                _require_action_scope("terminal_resize", ctx)
                rows = bounded_int(payload, "rows", default=24, minimum=2, maximum=500)
                cols = bounded_int(payload, "cols", default=100, minimum=2, maximum=1000)
                await asyncio.to_thread(resize_terminal, self._terminal_id, ctx.safe_root, rows, cols)
            elif message_type == "ping":
                await self.write_message(json.dumps({"type": "pong", "time": time.time()}))
            else:
                raise RequestValidationError(f"Unknown Terminal WebSocket message type: {message_type}")
        except (WorkdeckSecurityError, PermissionError) as error:
            with contextlib.suppress(Exception):
                await self.write_message(json.dumps({"type": "error", "code": "forbidden", "message": str(error)}))
            self.close(code=1008, reason="Terminal authorization failed")
        except (RequestValidationError, ValueError, KeyError, json.JSONDecodeError) as error:
            with contextlib.suppress(Exception):
                await self.write_message(json.dumps({"type": "error", "code": "validation", "message": str(error)}))
        except Exception as error:
            with contextlib.suppress(Exception):
                await self.write_message(json.dumps({"type": "error", "code": "terminal-transport", "message": str(error)}))

    async def _check_authorization(self, ctx: SecurityContext):
        # Keep keystrokes off the filesystem. Check revocations periodically even
        # on idle connections and enforce expiry without a polling delay.
        if ctx.expires_at <= time.time():
            raise WorkdeckSecurityError("Terminal session expired.")
        if time.monotonic() >= self._terminal_check_at:
            try:
                await asyncio.to_thread(check_active_session, ctx.session_id, ctx.expires_at)
            except (OSError, ValueError) as error:
                raise WorkdeckSecurityError("Terminal session is no longer valid.") from error
            self._terminal_check_at = time.monotonic() + 2.0

    async def _pump_terminal_output(self):
        ctx = self._terminal_ctx
        if ctx is None:
            return
        try:
            terminal = await asyncio.to_thread(get_terminal, self._terminal_id, ctx.safe_root)
            empty_reads = 0
            while self._terminal_authenticated:
                await self._check_authorization(ctx)
                result = await asyncio.to_thread(read_terminal, self._terminal_id, ctx.safe_root, 65536, self._terminal_offset)
                self._terminal_offset = result.get("offset")
                output = str(result.get("output") or "")
                if output:
                    await self.write_message(json.dumps({"type": "output", "data": output, "offset": self._terminal_offset}))
                if not result.get("alive"):
                    await self.write_message(json.dumps({
                        "type": "exit",
                        "returncode": result.get("returncode"),
                    }))
                    break
                empty_reads = 0 if output else empty_reads + 1
                if empty_reads:
                    # A hung-up PTY may stay readable until the child exits.
                    if empty_reads > 1:
                        await asyncio.sleep(0.01)
                    await terminal.wait_for_output(self._terminal_offset)
        except PermissionError:
            self.close(code=1008, reason="Terminal authorization expired or revoked")
        except asyncio.CancelledError:
            pass
        except Exception as error:
            with contextlib.suppress(Exception):
                await self.write_message(json.dumps({"type": "error", "code": "terminal-output", "message": str(error)}))
        finally:
            self._terminal_authenticated = False

    def on_close(self):
        self._terminal_authenticated = False
        task = getattr(self, "_terminal_reader_task", None)
        if task is not None:
            task.cancel()


class WorkdeckAppsHandler(JupyterHandler):
    """Serve the standalone Workdeck Apps single-page application."""

    @tornado.web.authenticated
    def get(self):
        _ = self.xsrf_token  # Set a cookie even on direct navigation outside Lab.
        mode = self.get_query_argument("mode", "auto").lower()
        if mode not in {"auto", "local", "jupyter"}:
            raise tornado.web.HTTPError(400, "mode must be auto, local, or jupyter")
        session_id = self.get_query_argument("session", "").strip()
        page = build_apps(mode=mode, session_id=session_id)
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.set_header("Cache-Control", "no-store")
        self.finish(page)


class WorkdeckAppsAPIHandler(APIHandler):
    """Authenticated v1 catalog and lifecycle API for Workdeck Apps."""

    def _finish_json(self, payload: dict, *, status: int = 200):
        self.set_status(status)
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.set_header("Cache-Control", "no-store")
        self.finish(json.dumps(payload, default=str))

    @staticmethod
    def _parts(tail: str) -> list[str]:
        return [part for part in str(tail or "").strip("/").split("/") if part]

    @tornado.web.authenticated
    async def get(self, tail: str = ""):
        parts = self._parts(tail)
        owner_user = user_key(self.current_user)
        try:
            if parts == ["catalog"]:
                payload = catalog_api_response(await asyncio.to_thread(apps_manager.catalog))
            elif parts == ["catalog", "user"]:
                payload = {
                    "api_version": 1,
                    "ok": True,
                    "apps": await asyncio.to_thread(apps_manager.user_entries),
                }
            elif parts == ["sessions"]:
                payload = sessions_response(
                    await asyncio.to_thread(apps_manager.sessions, owner_user=owner_user)
                )
            elif parts == ["check"]:
                app_id = self.get_query_argument("app_id", "").strip()
                mode = self.get_query_argument("mode", "auto").strip().lower()
                checked = await asyncio.to_thread(apps_manager.check, app_id, mode)
                payload = {"api_version": 1, **checked}
            elif len(parts) == 2 and parts[0] == "sessions":
                payload = app_session_response(
                    await asyncio.to_thread(apps_manager.status, parts[1], owner_user=owner_user)
                )
            elif len(parts) == 3 and parts[0] == "sessions" and parts[2] == "diagnostics":
                payload = {
                    "api_version": 1,
                    **await asyncio.to_thread(
                        apps_manager.diagnostics, parts[1], owner_user=owner_user
                    ),
                }
            else:
                raise tornado.web.HTTPError(404, "Unknown Workdeck Apps API route")
            self._finish_json(payload)
        except tornado.web.HTTPError:
            raise
        except PermissionError as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "forbidden", "message": str(error)}}, status=403)
        except (KeyError, ValueError, RequestValidationError) as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "validation", "message": str(error)}}, status=400)
        except Exception as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "apps-error", "message": str(error)}}, status=400)

    @tornado.web.authenticated
    async def post(self, tail: str = ""):
        parts = self._parts(tail)
        owner_user = user_key(self.current_user)
        try:
            body = require_mapping(json.loads(self.request.body or b"{}"))
            if parts == ["refresh"]:
                payload = catalog_api_response(await asyncio.to_thread(apps_manager.catalog, refresh=True))
            elif parts == ["discover"]:
                options = await asyncio.to_thread(
                    discover, bounded_text(body, "source", max_length=16),
                    bounded_text(body, "selection", default="", max_length=512),
                    refresh=body.get("refresh") is True,
                )
                payload = {"ok": True, **options}
            elif parts == ["launch"]:
                app_id = bounded_text(body, "app_id", max_length=64)
                mode = bounded_text(body, "mode", default="auto", max_length=32)
                width = bounded_int(body, "width", default=0, minimum=0, maximum=3840)
                height = bounded_int(body, "height", default=0, minimum=0, maximum=2160)
                working_directory = bounded_text(body, "working_directory", default="", max_length=4096)
                appearance = bounded_text(body, "appearance", default="system", max_length=16)
                desktop_background = bounded_text(body, "desktop_background", default="", max_length=16)
                launch_options = {}
                if "open_file" in body:
                    ctx = ctx_from_session(body, self.request.headers.get("X-Workdeck-Token", ""))
                    _require_action_scope("preview", ctx)
                    selected = await asyncio.to_thread(
                        authorize, bounded_text(body, "open_file", max_length=4096), "preview", ctx
                    )
                    if not selected.is_file():
                        raise ValueError("Choose a regular file in this project.")
                    launch_options["open_file"] = str(selected)
                payload = app_session_response(
                    await asyncio.to_thread(
                        apps_manager.launch,
                        app_id,
                        mode=mode,
                        width=width,
                        height=height,
                        working_directory=working_directory,
                        owner_user=owner_user,
                        appearance=appearance,
                        desktop_background=desktop_background,
                        **launch_options,
                    )
                )
            elif parts == ["catalog", "validate"]:
                manifest = require_mapping(body.get("manifest"))
                checked = await asyncio.to_thread(apps_manager.validate_user_app, manifest)
                payload = {"api_version": 1, **checked}
            elif parts == ["catalog", "apps"]:
                manifest = require_mapping(body.get("manifest"))
                saved = await asyncio.to_thread(apps_manager.save_user_app, manifest, create=body.get("create") is True)
                payload = {"api_version": 1, "ok": True, "app": saved["app"], "catalog": catalog_api_response(saved["catalog"])}
            elif len(parts) == 4 and parts[0] == "catalog" and parts[1] == "apps" and parts[3] == "remove":
                result = await asyncio.to_thread(apps_manager.remove_user_app, parts[2])
                payload = {"api_version": 1, **result}
            elif len(parts) == 4 and parts[0] == "catalog" and parts[1] == "apps" and parts[3] in {"enable", "disable"}:
                result = await asyncio.to_thread(apps_manager.set_user_app_enabled, parts[2], parts[3] == "enable")
                payload = {"api_version": 1, **result}
            elif len(parts) == 3 and parts[0] == "sessions" and parts[2] == "resize":
                width = bounded_int(body, "width", default=0, minimum=320, maximum=3840)
                height = bounded_int(body, "height", default=0, minimum=220, maximum=2160)
                payload = app_session_response(await asyncio.to_thread(apps_manager.resize, parts[1], width, height, owner_user=owner_user))
            elif len(parts) == 3 and parts[0] == "sessions" and parts[2] == "restart":
                width = bounded_int(body, "width", default=0, minimum=0, maximum=3840)
                height = bounded_int(body, "height", default=0, minimum=0, maximum=2160)
                payload = app_session_response(await asyncio.to_thread(apps_manager.restart, parts[1], width=width, height=height, owner_user=owner_user))
            elif len(parts) == 3 and parts[0] == "sessions" and parts[2] == "stop":
                payload = app_session_response(await asyncio.to_thread(apps_manager.stop, parts[1], owner_user=owner_user))
            else:
                raise tornado.web.HTTPError(404, "Unknown Workdeck Apps API route")
            status = 200 if payload.get("ok") else 400
            self._finish_json(payload, status=status)
        except tornado.web.HTTPError:
            raise
        except PermissionError as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "forbidden", "message": str(error)}}, status=403)
        except (KeyError, ValueError, RequestValidationError) as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "validation", "message": str(error)}}, status=400)
        except Exception as error:
            self._finish_json({"api_version": 1, "ok": False, "message": str(error), "error": {"code": "apps-error", "message": str(error)}}, status=400)


class WorkdeckAppsAssetsHandler(JupyterHandler):
    """Authenticated noVNC asset route shared by all Apps sessions."""

    @tornado.web.authenticated
    async def get(self, tail: str = ""):
        root = apps_asset_root()
        if not root:
            raise tornado.web.HTTPError(404, "noVNC assets not found; install novnc or set JUPYTER_WORKDECK_NOVNC_DIR")
        tail = str(tail or "").lstrip("/") or "vnc_lite.html"
        candidate = (Path(root) / tail).resolve()
        root_path = Path(root).resolve()
        if not (candidate == root_path or root_path in candidate.parents) or not candidate.is_file():
            raise tornado.web.HTTPError(404, f"noVNC asset not found: {tail}")
        content_type = "application/octet-stream"
        if candidate.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        elif candidate.suffix in {".html", ".htm"}:
            content_type = "text/html; charset=utf-8"
        elif candidate.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif candidate.suffix == ".svg":
            content_type = "image/svg+xml"
        self.set_header("Content-Type", content_type)
        self.set_header("Cache-Control", "no-store")
        self.write(candidate.read_bytes())


class WorkdeckAppsWebSocketHandler(WorkdeckVNCWebSocketProxyHandler):
    """Shared VNC bridge resolved against one Workdeck Apps session."""

    async def _resolve_vnc_state(self, session_id: str) -> dict[str, Any]:
        self._session_id = str(session_id or "")
        return await asyncio.to_thread(
            apps_manager.status, self._session_id, owner_user=self.authenticated_user_key
        )

    def _default_log_path(self, state: dict[str, Any], session_id: str) -> Path:
        return Path(
            (state.get("logs") or {}).get("workdeck_ws")
            or (JUPYTER_WORKDECK_STATE_DIR / "apps" / "logs" / str(session_id or "") / "workdeck_ws.log")
        )

    def _not_running_reason(self) -> str:
        return "Workdeck application viewer is not ready"

    def _forbidden_reason(self) -> str:
        return "Application session belongs to another user"

    def _connect_failure_reason(self) -> str:
        return "Could not connect to application VNC server"


class WorkdeckBrowserHandler(JupyterHandler):
    """Serve the standalone Workdeck Browser single-page application."""

    @tornado.web.authenticated
    def get(self):
        _ = self.xsrf_token  # Set a cookie even on direct navigation outside Lab.
        url = self.get_query_argument("url", "").strip()
        mode = self.get_query_argument("mode", "auto").lower()
        if mode not in {"auto", "local", "jupyter"}:
            raise tornado.web.HTTPError(400, "mode must be auto, local, or jupyter")
        auto_start_arg = self.get_query_argument("auto_start", "").strip().lower()
        auto_start = None if not auto_start_arg else auto_start_arg not in {"0", "false", "no"}
        reuse = self.get_query_argument("reuse", "auto").strip().lower()
        if reuse not in {"auto", "navigate", "restart"}:
            raise tornado.web.HTTPError(400, "reuse must be auto, navigate, or restart")
        page = build_browser(url or None, mode=mode, auto_start=auto_start, reuse=reuse)
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.set_header("Cache-Control", "no-store")
        self.finish(page)


async def _browser_error_result(error: Exception, owner_user: str) -> dict[str, Any]:
    result: dict[str, Any]
    try:
        result = await asyncio.to_thread(browser_manager.status, owner_user=owner_user)
    except Exception:
        result = {"running": False}
    result.update(
        {
            "ok": False,
            "error": str(error),
            "message": str(error),
            "error_code": str(getattr(error, "code", "browser_error")),
        }
    )
    return result


class WorkdeckBrowserAPIHandler(APIHandler):
    """Authenticated v1 control API for the standalone Browser application."""

    def _finish_result(self, result: dict, *, status: int = 200):
        payload = browser_api_response(result)
        if "check" in result:
            payload["check"] = result["check"]
        self.set_status(status)
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.set_header("Cache-Control", "no-store")
        self.finish(json.dumps(payload, default=str))

    @tornado.web.authenticated
    async def get(self, action: str):
        action = str(action or "").lower()
        owner_user = user_key(self.current_user)
        if action not in BROWSER_API_ACTIONS:
            raise tornado.web.HTTPError(404, "Unknown Workdeck Browser API action")
        try:
            if action == "status":
                result = await asyncio.to_thread(browser_manager.status, owner_user=owner_user)
            elif action == "check":
                checked = await asyncio.to_thread(browser_manager.check, self.get_query_argument("mode", "auto"))
                result = dict(checked)
                result["running"] = False
                result["check"] = checked
            else:
                raise tornado.web.HTTPError(405, "Use POST for this Browser API action")
            self._finish_result(result)
        except tornado.web.HTTPError:
            raise
        except PermissionError as error:
            self._finish_result({"ok": False, "running": False, "error": str(error), "message": str(error), "type": "forbidden"}, status=403)
        except Exception as error:
            self._finish_result(await _browser_error_result(error, owner_user), status=400)

    @tornado.web.authenticated
    async def post(self, action: str):
        action = str(action or "").lower()
        owner_user = user_key(self.current_user)
        if action not in BROWSER_API_ACTIONS:
            raise tornado.web.HTTPError(404, "Unknown Workdeck Browser API action")
        try:
            body = require_mapping(json.loads(self.request.body or b"{}"))
            url = bounded_text(body, "url", default="about:blank", max_length=4096)
            mode = bounded_text(body, "mode", default="auto", max_length=32)
            reuse = bounded_text(body, "reuse", default="auto", max_length=16)
            width = bounded_int(body, "width", default=0, minimum=0, maximum=3840)
            height = bounded_int(body, "height", default=0, minimum=0, maximum=2160)
            if action == "start":
                result = await asyncio.to_thread(browser_manager.start, url, width, height, mode, owner_user=owner_user)
            elif action == "attach":
                result = await asyncio.to_thread(browser_manager.attach, owner_user=owner_user)
            elif action == "navigate":
                result = await asyncio.to_thread(browser_manager.navigate, url, reuse=reuse, owner_user=owner_user)
            elif action == "resize":
                result = await asyncio.to_thread(browser_manager.resize, width, height, owner_user=owner_user)
            elif action == "restart":
                result = await asyncio.to_thread(browser_manager.restart, url, width, height, mode, owner_user=owner_user)
            elif action == "stop":
                result = await asyncio.to_thread(browser_manager.stop, owner_user=owner_user)
            else:
                raise tornado.web.HTTPError(405, "Use GET for this Browser API action")
            self._finish_result(result)
        except tornado.web.HTTPError:
            raise
        except PermissionError as error:
            self._finish_result({"ok": False, "running": False, "error": str(error), "message": str(error), "type": "forbidden"}, status=403)
        except (RequestValidationError, ValueError) as error:
            self._finish_result({"ok": False, "running": False, "error": str(error), "message": str(error), "type": "validation"}, status=400)
        except Exception as error:
            self._finish_result(await _browser_error_result(error, owner_user), status=400)


class WorkdeckBrowserClientHandler(JupyterHandler):
    """Same-origin HTML client for Jupyter mode."""

    @tornado.web.authenticated
    def get(self):
        _ = self.xsrf_token  # Set a cookie even on direct navigation outside Lab.
        html = """<!doctype html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Workdeck Browser</title></head>
<body><script type="module" src="./browser_client.js"></script></body>
</html>"""
        self.set_header('Content-Type', 'text/html; charset=utf-8')
        self.set_header('Cache-Control', 'no-store')
        self.finish(html)


class WorkdeckBrowserClientJSHandler(JupyterHandler):
    """Serve Workdeck's small noVNC boot client."""

    @tornado.web.authenticated
    def get(self):
        from importlib import resources
        data = resources.files('jupyter_workdeck').joinpath('browser_client.js').read_text(encoding='utf-8')
        self.set_header('Content-Type', 'application/javascript; charset=utf-8')
        self.set_header('Cache-Control', 'no-store')
        self.finish(data)


class WorkdeckBrowserProxyHandler(JupyterHandler):
    """Authenticated noVNC asset proxy.

    Jupyter mode serves noVNC JavaScript from the system noVNC installation via
    this Jupyter server route. It does not expose the local websockify server.
    """

    @tornado.web.authenticated
    async def get(self, tail: str = ''):
        root = browser_asset_root()
        if not root:
            raise tornado.web.HTTPError(404, 'noVNC assets not found; install novnc or set JUPYTER_WORKDECK_NOVNC_DIR')
        tail = (tail or '').lstrip('/')
        if not tail:
            tail = 'vnc_lite.html'
        candidate = (Path(root) / tail).resolve()
        rootp = Path(root).resolve()
        if not (candidate == rootp or rootp in candidate.parents) or not candidate.exists() or not candidate.is_file():
            raise tornado.web.HTTPError(404, f'noVNC asset not found: {tail}')
        ctype = 'application/octet-stream'
        if candidate.suffix == '.js':
            ctype = 'application/javascript; charset=utf-8'
        elif candidate.suffix in {'.html', '.htm'}:
            ctype = 'text/html; charset=utf-8'
        elif candidate.suffix == '.css':
            ctype = 'text/css; charset=utf-8'
        elif candidate.suffix == '.svg':
            ctype = 'image/svg+xml'
        self.set_header('Content-Type', ctype)
        self.set_header('Cache-Control', 'no-store')
        self.write(candidate.read_bytes())


class WorkdeckBrowserWebSocketProxyHandler(WorkdeckVNCWebSocketProxyHandler):
    """Shared VNC bridge resolved against the managed Browser session."""

    async def _resolve_vnc_state(self, *args) -> dict[str, Any]:
        return await asyncio.to_thread(
            browser_manager.status, owner_user=self.authenticated_user_key
        )

    def _default_log_path(self, state: dict[str, Any], *args) -> Path:
        return Path(
            (state.get("logs") or {}).get("workdeck_ws")
            or (JUPYTER_WORKDECK_STATE_DIR / "browser_logs" / "workdeck_ws.log")
        )

    def _not_running_reason(self) -> str:
        return "Workdeck browser is not running"

    def _forbidden_reason(self) -> str:
        return "Browser session belongs to another user"

def _load_jupyter_server_extension(server_app):
    web_app = server_app.web_app
    web_app.settings["workdeck_root"] = _server_root(server_app)
    base_url = web_app.settings['base_url']
    app_route = url_path_join(base_url, 'workdeck', '?')
    open_route = url_path_join(base_url, 'workdeck', 'open')
    action_route = url_path_join(base_url, 'workdeck', '([^/]+)')
    apps_route = url_path_join(base_url, 'workdeck', 'apps', '?')
    apps_api_route = url_path_join(base_url, 'workdeck', 'apps', 'api', 'v1', '(.*)')
    apps_assets_route = url_path_join(base_url, 'workdeck', 'apps', 'assets', '(.*)')
    apps_ws_route = url_path_join(base_url, 'workdeck', 'apps', 'ws', '([^/]+)')
    terminal_ws_route = url_path_join(base_url, 'workdeck', 'terminal_ws')
    browser_route = url_path_join(base_url, 'workdeck', 'browser', '?')
    browser_api_route = url_path_join(base_url, 'workdeck', 'browser', 'api', 'v1', '([^/]+)')
    browser_proxy_route = url_path_join(base_url, 'workdeck', 'browser_proxy', '(.*)')
    browser_client_route = url_path_join(base_url, 'workdeck', 'browser_client')
    browser_client_js_route = url_path_join(base_url, 'workdeck', 'browser_client.js')
    browser_ws_route = url_path_join(base_url, 'workdeck', 'browser_ws')
    web_app.add_handlers('.*$', [
        (url_path_join(base_url, 'workdeck', 'static', '([^/]+)', '([^/]+)'), WorkdeckAssetsHandler),
        (app_route, WorkdeckAppHandler),
        (open_route, WorkdeckAppHandler),
        (apps_route, WorkdeckAppsHandler),
        (apps_api_route, WorkdeckAppsAPIHandler),
        (apps_assets_route, WorkdeckAppsAssetsHandler),
        (apps_ws_route, WorkdeckAppsWebSocketHandler),
        (terminal_ws_route, WorkdeckTerminalWebSocketHandler),
        (browser_route, WorkdeckBrowserHandler),
        (browser_api_route, WorkdeckBrowserAPIHandler),
        (browser_client_route, WorkdeckBrowserClientHandler),
        (browser_client_js_route, WorkdeckBrowserClientJSHandler),
        (browser_proxy_route, WorkdeckBrowserProxyHandler),
        (browser_ws_route, WorkdeckBrowserWebSocketProxyHandler),
        (action_route, WorkdeckHandler),
    ])
    server_app.log.info('Workdeck server extension loaded')


def _jupyter_server_extension_points():
    return [{'module': 'jupyter_workdeck.server'}]
