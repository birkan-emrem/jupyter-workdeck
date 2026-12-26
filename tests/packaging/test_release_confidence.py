from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_confidence_docs_exist():
    expected = [
        ROOT / "docs" / "TESTING.md",
        ROOT / "docs" / "SECURITY.md",
        ROOT / "docs" / "RELEASE_PROCESS.md",
        ROOT / "docs" / "THREAT_MODEL.md",
        ROOT / "docs" / "TROUBLESHOOTING.md",
    ]
    assert all(p.exists() for p in expected)


def test_security_workflow_exists_and_mentions_tools():
    workflow = ROOT / ".github" / "workflows" / "security.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "ruff" in text
    assert "bandit" in text
    assert "pip-audit" in text


def test_release_audit_script_exists():
    script = ROOT / "scripts" / "release_audit.py"
    text = script.read_text(encoding="utf-8")
    assert "docs/SECURITY.md" in text
    assert "docs/TESTING.md" in text
    assert "--quick" in text


def test_pyproject_has_release_confidence_tooling():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.ruff]" in text
    assert "[tool.bandit]" in text
    assert "pip-audit" in text
    assert "twine" in text
