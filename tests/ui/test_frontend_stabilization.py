import re
from pathlib import Path

from jupyter_workdeck.constants import VERSION

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "src" / "jupyter_workdeck" / "frontend" / "desktop.js").read_text(encoding="utf-8")
CONTRACT = (ROOT / "docs" / "FRONTEND_CONTRACT.md").read_text(encoding="utf-8")

EXPECTED_ACTIONS = {
    "backups",
    "changes",
    "download",
    "transfer",
    "upload",
    "delete",
    "diff_backup",
    "duplicate",
    "list",
    "mkdir",
    "preview",
    "preview_save",
    "properties",
    "read",
    "rename",
    "restore_backup",
    "trash",
    "restore",
    "search",
    "session",
    "session_export",
    "snippet",
    "touch",
    "write",
}


def _frontend_actions() -> set[str]:
    block = re.search(r"const ACTIONS=Object\.freeze\(\{(?P<body>.*?)\}\);", JS, re.S)
    assert block, "desktop.js should define a central ACTIONS registry"
    return set(re.findall(r":[\s]*'([^']+)'", block.group("body")))


def test_frontend_actions_are_centralized():
    assert _frontend_actions() == EXPECTED_ACTIONS
    assert "function normalizeAction(action)" in JS
    assert "const JUPYTER_WORKDECK_ACTION_SET=new Set(Object.values(ACTIONS));" in JS
    assert "api(ACTIONS.LIST" in JS
    assert "api(ACTIONS.PREVIEW" in JS
    assert "api(ACTIONS.WRITE" in JS


def test_frontend_api_calls_do_not_use_raw_action_strings():
    assert not re.search(r"api\(['\"][a-z_]+['\"]", JS)


def test_frontend_contract_documents_action_boundary():
    assert f"Workdeck v{VERSION}" in CONTRACT
    assert "api(ACTIONS.LIST" in CONTRACT
    assert "normalizeAction()" in CONTRACT
    for action in EXPECTED_ACTIONS:
        assert action in CONTRACT
