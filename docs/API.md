# Notebook API

Import `workspace` from `jupyter_workdeck`. Calling it displays one workspace in the notebook output. All arguments are optional. Only `name` and `path` may be positional.

```python
from jupyter_workdeck import workspace

workspace()
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `name` | `"My Project"` | Project label and checkpoint identity, 1–96 nonblank characters |
| `path` | `"."` | Existing directory, relative to the kernel working directory or absolute |
| `actions` | `False` | Allow file actions such as create, move, upload and trash |
| `editor` | `False` | Enable text editing and draft recovery |
| `jobs_control` | `False` | Offer confirmation for Slurm submission or cancellation |
| `height` | `760` | Output height in pixels |
| `style`, `appearance`, `density` | `"auto"` | Use saved [interface settings](STYLES.md) |
| `pin` | `False` | Display a [pinned workspace](PINNED_WINDOWS.md) |
| `pin_id` | `None` | Derive the window ID from the project key |
| `refresh` | `5` | Files refresh interval in seconds, minimum 3 |
| `watch` | `True` | Check the active directory and open files automatically |
| `monitor_cells` | `False` | Enable cell activity recording for this project root |

## Example

```python
workspace("Analysis", ".", actions=True, editor=True, height=850)
```

The canonical directory, name and file access flags identify the checkpoint for this account. Choose the same values to resume. See [checkpoint behavior](WORKSPACE.md#save-and-resume) and [monitor lifetime](MONITOR.md).

The permissions above govern Workdeck controls. Shells and applications retain the account’s permissions. Use a trusted Jupyter session.
