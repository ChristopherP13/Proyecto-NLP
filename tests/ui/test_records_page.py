from __future__ import annotations

from streamlit.testing.v1 import AppTest


def test_records_render_source_and_selected_data_from_read_response() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok",
        "output": "ok", "requiresConfirmation": False,
        "data": {"resource": "products", "page": 1, "pageSize": 10,
                 "total": 1, "items": [{"product_id": "P-1", "source": "historical"}]},
        "evidence": [{"source": "business_sheet", "sheet": "Products",
                      "retrievedAt": "2026-01-01T00:00:00Z"}],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert any("Products" in item.value for item in app.caption)
    assert any("P-1" in item.value for item in app.text)
    assert not app.error


def test_offline_read_is_not_shown_as_empty() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    raise httpx2.ConnectError("offline", request=request)
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert len(app.warning) == 1
    assert not app.info


def test_empty_read_has_no_record_detail() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok",
        "output": "ok", "requiresConfirmation": False,
        "data": {"resource": "products", "page": 1, "pageSize": 10,
                 "total": 0, "items": []}, "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert len(app.info) == 1
    assert not app.error
    assert len(app.selectbox) == 1


def test_invalid_response_is_error_not_empty() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(200, json={"invalid": True})
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert len(app.error) == 1
    assert not app.info


def test_filters_change_visible_records() -> None:
    app = AppTest.from_string("""
import json
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    body = json.loads(request.content)
    rows = [{"product_id": "P-1", "nombre_original": "Road", "status": "active"},
            {"product_id": "P-2", "nombre_original": "Trail", "status": "inactive"}]
    rows = [r for r in rows
            if body.get("search", "").lower() in r["nombre_original"].lower()
            and (not body.get("status") or body["status"] == r["status"])]
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": "products", "page": 1, "pageSize": 10,
                 "total": len(rows), "items": rows}, "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()
    assert any("P-1" in item.value for item in app.text)
    assert any("P-2" in item.value for item in app.text)

    _ = app.text_input[0].set_value("Trail")
    _ = app.text_input[1].set_value("inactive")
    _ = app.button[0].click().run()

    assert not app.exception
    assert any("P-2" in item.value for item in app.text)
    assert all("P-1" not in item.value for item in app.text)


def test_records_error_displays_client_cause() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(403, json={"output": "Acceso denegado para la consulta."})
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert app.error
    assert any("Acceso denegado" in item.value for item in app.text)


def test_records_404_shows_safe_cause_and_status_not_empty_data() -> None:
    app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(404, json={"message": "not found"})
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert len(app.error) == 1
    assert any("n8n rechazó la solicitud." in item.value for item in app.text)
    assert any("HTTP 404" in item.value for item in app.text)
    assert not app.info
    assert not app.caption
    assert len(app.selectbox) == 1


def test_record_list_identifies_each_supported_commercial_resource() -> None:
    app = AppTest.from_string("""
import json
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    resource = json.loads(request.content)["resource"]
    fields = {"products": "product_id", "suppliers": "supplier_id",
              "offers": "offer_id", "quotes": "quote_id", "orders": "order_id"}
    rows = [{fields[resource]: resource + "-ID"}]
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": resource, "page": 1, "pageSize": 10,
                 "total": 1, "items": rows}, "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    for label, resource in (
        ("Productos", "products"),
        ("Proveedores", "suppliers"),
        ("Ofertas", "offers"),
        ("Cotizaciones", "quotes"),
        ("Pedidos", "orders"),
    ):
        _ = app.selectbox[0].set_value(label)
        _ = app.button[0].click().run()
        assert not app.exception
        assert any(f"{resource}-ID" in item.value for item in app.text)
