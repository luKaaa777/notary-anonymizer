import pytest


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """Tests never read or write the settings and data of the PC they run on."""
    monkeypatch.setenv("ANONIMIZATOR_CONFIG", str(tmp_path / "settings" / "config.json"))
    monkeypatch.setenv("ANONIMIZATOR_DATA", str(tmp_path / "data"))
