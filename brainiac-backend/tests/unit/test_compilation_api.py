from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.api import main


class _FakeStore:
    def __init__(self) -> None:
        self.deleted: tuple[str, str] | None = None

    def delete_compilation(self, organization_name: str, cache_key: str) -> tuple[bool, bool]:
        self.deleted = (organization_name, cache_key)
        return True, False


def test_delete_compilation_endpoint_forwards_validated_identity(monkeypatch) -> None:
    store = _FakeStore()
    monkeypatch.setattr(main, "_container", SimpleNamespace(store=store))
    cache_key = "a" * 64

    response = TestClient(main.app).request(
        "DELETE",
        "/v1/compilation",
        json={"organization_name": "Example Organization", "cache_key": cache_key},
    )

    assert response.status_code == 200
    assert response.json() == {"manifest_deleted": True, "runtime_deleted": False}
    assert store.deleted == ("Example Organization", cache_key)


def test_delete_compilation_endpoint_rejects_malformed_cache_key(monkeypatch) -> None:
    store = _FakeStore()
    monkeypatch.setattr(main, "_container", SimpleNamespace(store=store))

    response = TestClient(main.app).request(
        "DELETE",
        "/v1/compilation",
        json={"organization_name": "Example Organization", "cache_key": "../manifest"},
    )

    assert response.status_code == 422
    assert store.deleted is None
