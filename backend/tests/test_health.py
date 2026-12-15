from __future__ import annotations

import main
from fastapi.testclient import TestClient


def test_root_and_health_endpoints_without_external_database(monkeypatch):
    # The API smoke tests should not require a developer's local PostgreSQL instance.
    monkeypatch.setattr(main, "init_db", lambda: None)

    with TestClient(main.app) as client:
        root = client.get("/")
        health = client.get("/health")

    assert root.status_code == 200
    assert root.json() == {
        "system": "NyayaSetu",
        "tagline": "From Court Judgments to Verified Action Plans",
        "version": "1.0.0",
        "status": "operational",
    }
    assert health.status_code == 200
    assert health.json() == {"status": "healthy"}
