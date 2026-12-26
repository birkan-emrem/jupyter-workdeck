# Pinned windows

```python
from jupyter_workdeck import workspace

workspace(pin=True, pin_id="analysis")
```

Use a distinct `pin_id` for each pinned workspace. Drag the window, resize from the corner or collapse it to see more of the notebook. The saved position and size belong to that ID. Choose **Unpin** to return the same workspace to the cell. Select **Pin** to restore its floating position.

Closing the window can leave running processes on the server. Stop shells and apps explicitly when finished.
