from __future__ import annotations

import inspect

import pytest

from jupyter_workdeck import workspace
from jupyter_workdeck.apps_ui import build_apps
from jupyter_workdeck.browser_ui import build_browser
from jupyter_workdeck.design import APPEARANCE_IDS, DENSITY_IDS, STYLE_IDS, design_manifest
from jupyter_workdeck.security import SecurityContext
from jupyter_workdeck.terminal_ui import build_terminal_app
from jupyter_workdeck.ui import build_app

DESIGN_TARGETS = (workspace, build_app, build_terminal_app, build_browser, build_apps)


def test_workspace_and_panels_share_design_signature():
    for application in DESIGN_TARGETS:
        parameters = inspect.signature(application).parameters
        assert parameters["style"].default == "auto"
        assert parameters["appearance"].default == "auto"
        assert parameters["density"].default == "auto"
        assert ("the" + "me") not in parameters


def test_design_manifest_is_the_canonical_registry():
    manifest = design_manifest()
    assert STYLE_IDS == ("horizon", "platinum", "relay", "blockline", "canvas", "phosphor")
    assert APPEARANCE_IDS == ("system", "light", "dark")
    assert DENSITY_IDS == ("compact", "comfortable")
    assert [item["id"] for item in manifest["styles"]] == list(STYLE_IDS)
    assert manifest["preference_keys"]["style"] == "jupyter-workdeck-ui-style"
    assert manifest["preference_keys"]["appearance"] == "jupyter-workdeck-ui-appearance"
    assert manifest["preference_keys"]["density"] == "jupyter-workdeck-ui-density"


@pytest.mark.parametrize("application", DESIGN_TARGETS)
def test_workspace_and_panels_reject_unknown_style(application, tmp_path):
    kwargs = {"style": "unknown"}
    args = (tmp_path, SecurityContext(tmp_path)) if application in {build_app, build_terminal_app} else ()
    with pytest.raises(ValueError, match="style must be one of"):
        application(*args, **kwargs)
