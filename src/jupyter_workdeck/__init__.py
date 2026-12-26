"""Open a computational workspace inside Jupyter."""

from . import constants as _constants
from .panels import workspace

__version__ = _constants.VERSION
__all__ = ["workspace"]


def _jupyter_server_extension_points():
    return [{"module": "jupyter_workdeck.server"}]
