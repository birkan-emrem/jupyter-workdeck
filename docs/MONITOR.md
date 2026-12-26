# Monitor

Open **Monitor** to view available host resource and activity information. The host can be a laptop, a server or an allocated node. Host totals can differ from a job’s resource limits.

## Cell activity

```python
from jupyter_workdeck import workspace

workspace(monitor_cells=True)
```

IPython hooks record activity for subsequent cells in the kernel, including cells outside Workdeck. The monitor records timing, status, available memory information and detected file changes. Source previews are off. File names, error messages and paths can still reveal private information.

Rerunning the cell for the same root keeps the recording. Run `workspace(monitor_cells=False)` for that root to stop collecting new cells. A kernel records one root at a time. Enabling another root switches the recording. Opening a different root with monitoring off leaves the active recording alone.
