"""Shared runtime primitives for Workdeck-managed GUI sessions.

The package intentionally contains transport- and application-neutral helpers.
Browser-specific Firefox policy remains in :mod:`jupyter_workdeck.browser_runtime`, and
future GUI applications can reuse the same display, process, state, and locking
infrastructure without copying the Browser lifecycle implementation.
"""

from .diagnostics import executable_any
from .display import (
    clamp_framebuffer_size,
    current_display_size,
    fit_application_window,
    free_display,
    managed_display_env,
    resize_display,
    resize_visible_windows,
    resize_windows_by_class,
    select_application_window,
    set_root_background,
    visible_window_geometry,
    visible_windows,
    wait_for_x,
    window_contained,
    window_geometry_by_class,
)
from .environment import (
    ModuleEnvironmentError,
    detect_gui_mode,
    merged_environment,
    module_environment,
    module_stack_available,
    resolve_gui_mode,
    validate_module_names,
)
from .locking import FileOperationLock
from .module_backend import clear_module_cache, module_backend_diagnostics
from .native_x11 import (
    activate_window_verified,
    executable_status,
    execution_context,
    probe_graphics,
    probe_x11_tools,
    resolve_graphics_profile,
    runtime_tool_inventory,
    wait_for_window_manager,
    window_manager_status,
    write_openbox_config,
)
from .process import (
    pid_alive,
    process_identity,
    process_identity_matches,
    run_quiet,
    spawn_logged,
    tail_text,
    terminate_managed_pid,
    terminate_pid,
)
from .session import required_pids_alive
from .state import ensure_private_dirs, load_json_state, remove_json_state, save_json_state
from .transport import find_novnc, free_port, local_novnc_url, wait_for_port
from .x11_registry import (
    move_window_group_inside_x11,
    move_window_inside_x11,
    set_root_background_x11,
    x11_display_size,
    x11_registry_available,
)

__all__ = [
    "FileOperationLock",
    "ModuleEnvironmentError",
    "activate_window_verified",
    "clamp_framebuffer_size",
    "clear_module_cache",
    "current_display_size",
    "detect_gui_mode",
    "ensure_private_dirs",
    "executable_any",
    "executable_status",
    "execution_context",
    "find_novnc",
    "free_display",
    "fit_application_window",
    "select_application_window",
    "free_port",
    "load_json_state",
    "local_novnc_url",
    "merged_environment",
    "module_backend_diagnostics",
    "module_environment",
    "module_stack_available",
    "move_window_group_inside_x11",
    "move_window_inside_x11",
    "managed_display_env",
    "pid_alive",
    "process_identity",
    "process_identity_matches",
    "probe_graphics",
    "probe_x11_tools",
    "remove_json_state",
    "resolve_gui_mode",
    "resolve_graphics_profile",
    "required_pids_alive",
    "resize_display",
    "resize_visible_windows",
    "resize_windows_by_class",
    "set_root_background",
    "set_root_background_x11",
    "window_contained",
    "visible_window_geometry",
    "visible_windows",
    "window_geometry_by_class",
    "run_quiet",
    "runtime_tool_inventory",
    "save_json_state",
    "spawn_logged",
    "tail_text",
    "terminate_managed_pid",
    "terminate_pid",
    "wait_for_port",
    "wait_for_window_manager",
    "validate_module_names",
    "wait_for_x",
    "x11_display_size",
    "x11_registry_available",
    "window_manager_status",
    "write_openbox_config",
]
