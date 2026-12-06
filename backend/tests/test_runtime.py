import sys
from pathlib import Path

import pytest
from app.core.config import data_directory, listen_port
from app.main import create_app


def test_port_default_and_override(monkeypatch):
    monkeypatch.delenv("UNILIFE_PORT", raising=False)
    assert listen_port() == 8000
    monkeypatch.setenv("UNILIFE_PORT", "18473")
    assert listen_port() == 18473


@pytest.mark.parametrize("value", ["", "invalid", "-1", "0", "65536"])
def test_invalid_port_is_reported(monkeypatch, value):
    monkeypatch.setenv("UNILIFE_PORT", value)
    with pytest.raises(ValueError, match="UNILIFE_PORT"):
        listen_port()


def test_relative_data_directory_and_factory_override(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UNILIFE_DATA_DIR", "学生 资料")
    assert create_app().state.harness.store.root == tmp_path / "学生 资料"
    assert create_app(root=tmp_path / "explicit").state.harness.store.root == tmp_path / "explicit"


def test_source_and_frozen_defaults(monkeypatch, tmp_path):
    monkeypatch.delenv("UNILIFE_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    repository = Path(__file__).resolve().parents[2]
    assert data_directory() == repository / "data" / "workbench"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert data_directory().is_absolute()
    assert not data_directory().is_relative_to(repository)
    assert not data_directory().is_relative_to(tmp_path)
    assert data_directory().parts[-2:] == ("UniLife OS", "workbench")
