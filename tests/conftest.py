"""Integration helpers for the single notebook entry point."""

import pytest


@pytest.fixture
def workspace_payload(monkeypatch, tmp_path):
    from jupyter_workdeck import panels, workspace
    from jupyter_workdeck.assets import extract_payload

    monkeypatch.chdir(tmp_path)
    rendered = []

    def show(kind, data, height, pin, pin_id):
        assert kind == "workspace"
        rendered.append(dict(data, height=height, pin=pin, pin_id=pin_id))

    monkeypatch.setattr(panels, "_show", show)

    def capture(*args, **kwargs):
        rendered.clear()
        workspace(*args, **kwargs)
        assert len(rendered) == 1
        data = rendered[0]
        data["tools"] = {key: extract_payload(doc) for key, doc in data["panels"].items()}
        return data

    return capture
