from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from app.services.auth import password_verifier
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    import pytest


def test_missing_credential_never_exposes_admin_navigation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PYME_ADMIN_PASSWORD_HASH", raising=False)
    app = AppTest.from_file("../../streamlit_app.py").run()

    assert not app.exception
    assert len(app.warning) == 1
    assert not app.text_input
    assert not app.sidebar.button


def test_wrong_password_keeps_admin_signed_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYME_ADMIN_PASSWORD_HASH", password_verifier("correct"))
    app = AppTest.from_file("../../streamlit_app.py").run()

    _ = app.text_input[0].set_value("incorrect")
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.error) == 1
    assert not app.sidebar.button


def test_valid_password_authenticates_before_missing_client_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYME_ADMIN_PASSWORD_HASH", password_verifier("correct"))
    monkeypatch.delenv("N8N_ADMIN_BASE_URL", raising=False)
    monkeypatch.delenv("PYME_N8N_SERVICE_TOKEN", raising=False)
    app = AppTest.from_file("../../streamlit_app.py").run()

    _ = app.text_input[0].set_value("correct")
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.sidebar.button) == 1
    assert len(app.error) == 1
    assert not app.warning


def test_statistics_displays_chart_and_exact_sourced_table() -> None:
    app = AppTest.from_string(
        """
import httpx2
from pydantic import SecretStr
from app.pages.statistics import render_statistics
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    import json
    resource = json.loads(request.content)["resource"]
    day = "2026-01-15"
    rows = ([{"business_date": day, "sale_total": "10.123456789123456789",
              "currency_code": "COP", "status": "quoted",
              "source": "[demo](https://example.invalid)"}]
            if resource == "quotes" else [])
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": resource, "page": 1, "pageSize": 100,
                 "total": len(rows), "items": rows}, "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_statistics(client, "test-session")
""",
        default_timeout=30,
    ).run()
    _ = app.date_input[0].set_value(date(2026, 1, 1))
    _ = app.date_input[1].set_value(date(2026, 1, 31))
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 1
    assert len(app.table) == 2
    data = app.table[0].value
    assert data.loc[0, "Importe"] == "10.123456789123456789"
    assert data.loc[0, "Fuente"] == "[demo](https://example.invalid)"
    assert data.loc[0, "Moneda"] == "COP"
    assert data.loc[0, "Estado"] == "quoted"
