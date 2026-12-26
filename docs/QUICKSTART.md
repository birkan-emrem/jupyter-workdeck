# First session

After [installation](INSTALLATION.md), open a Python notebook and run one cell.

```python
from jupyter_workdeck import workspace

workspace()
```

1. Open a text file in **Files**. Use the search field to filter the current page. Hidden entries start out of view.
2. Shift-click **Terminal** to put a shell beside the file. On a POSIX host, run `pwd` to see its directory.
3. Upload a small file with JupyterLab. Return to Files and allow a refresh interval for the new entry. Use the circular arrow for an immediate check.
4. Choose **Checkpoint**. Rerun the same cell to resume the project. The terminal can reconnect while its process is alive.
5. Stop the shell when you are finished. Clear the output before sharing the notebook.

To edit, change the call to `workspace("My Project", ".", actions=True, editor=True)`. The file permissions are part of the checkpoint identity, so opening with different permissions gives a separate layout. A read-only Files panel still permits shell commands under your account.

The [demo notebook](../examples/workdeck_demo.ipynb) opens the same workspace. See the [full guide](WORKSPACE.md) for keyboard controls, transfers, diagnostics and previews.
