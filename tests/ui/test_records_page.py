from __future__ import annotations

from streamlit.testing.v1 import AppTest


def test_records_render_table_and_parsed_detail_without_raw_json() -> None:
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
                 "total": 1, "items": [{
                     "product_id": "P-1",
                     "sku": "BK-1",
                     "nombre_espanol": "Bicicleta Ruta P-1",
                     "especificaciones_json": (
                         "{\\"color\\":\\"Red\\",\\"size\\":\\"44\\"}"
                     ),
                     "reference_cost": "1000",
                     "source": "adventureworks_derived",
                     "status": "historical",
                 }]},
        "evidence": [{"source": "business_sheet", "sheet": "Products",
                      "retrievedAt": "2026-01-01T00:00:00Z"}],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session", role="operator")
""").run()

    assert not app.exception
    assert any("Products" in item.value for item in app.caption)
    assert len(app.dataframe) == 1
    df = app.dataframe[0].value
    assert df.loc[0, "ID"] == "P-1"
    assert any("Bicicleta Ruta P-1" in item.value for item in app.subheader)
    md_values = [item.value for item in app.markdown]
    assert "Rojo" in md_values
    assert "44" in md_values
    assert not any("{" in val for val in md_values)
    assert not any("Costo de referencia" in cap.value for cap in app.caption)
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
    df_initial = app.dataframe[0].value
    assert df_initial.loc[0, "ID"] == "P-1"
    assert df_initial.loc[1, "ID"] == "P-2"

    _ = app.text_input[0].set_value("Trail")
    _ = app.text_input[1].set_value("inactive")
    _ = app.button[0].click().run()

    assert not app.exception
    df_filtered = app.dataframe[0].value
    assert len(df_filtered) == 1
    assert df_filtered.loc[0, "ID"] == "P-2"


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
              "offers": "offer_id", "quotes": "quote_id",
              "quote_details": "line_id", "orders": "order_id"}
    rows = [{fields.get(resource, "id"): resource + "-ID"}]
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
        assert any(f"{resource}-ID" in item.value for item in app.subheader) or any(
            f"{resource}-ID" in item.value for item in app.caption
        )


def test_records_pagination_arrows_navigate_pages_and_reset_on_filter_change() -> None:
    app = AppTest.from_string("""
import json
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    body = json.loads(request.content)
    page = body["page"]
    search = body.get("search") or ""
    rows = [
        {"product_id": f"P-{idx}", "nombre_original": f"Bici {idx}", "status": "active"}
        for idx in range(1, 26)
        if not search or search.lower() in f"Bici {idx}".lower()
    ]
    start = (page - 1) * 10
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": "products", "page": page, "pageSize": 10,
                 "total": len(rows), "items": rows[start:start + 10]},
        "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session")
""").run()

    assert not app.exception
    assert not app.number_input
    assert app.dataframe[0].value.loc[0, "ID"] == "P-1"
    assert any("Página 1 de 3" in item.value for item in app.caption)

    # First/previous disabled on page 1; next/last enabled
    assert app.button(key="rec_first_top").disabled is True
    assert app.button(key="rec_prev_top").disabled is True
    assert app.button(key="rec_next_top").disabled is False
    assert app.button(key="rec_last_top").disabled is False

    _ = app.button(key="rec_next_top").click().run()
    assert not app.exception
    assert app.dataframe[0].value.loc[0, "ID"] == "P-11"
    assert any("Página 2 de 3" in item.value for item in app.caption)

    _ = app.button(key="rec_last_bottom").click().run()
    assert not app.exception
    assert app.dataframe[0].value.loc[0, "ID"] == "P-21"
    assert any("Página 3 de 3" in item.value for item in app.caption)
    assert app.button(key="rec_next_bottom").disabled is True
    assert app.button(key="rec_last_bottom").disabled is True

    # Filter change resets pagination back to page 1
    _ = app.text_input[0].set_value("Bici 1")
    _ = app.button[0].click().run()
    assert not app.exception
    assert app.dataframe[0].value.loc[0, "ID"] == "P-1"
    assert any("Página 1 de 2" in item.value for item in app.caption)


def test_quotes_view_gates_internal_pdf_by_role() -> None:
    def run_for_role(role: str) -> AppTest:
        app = AppTest.from_string(f"""
import json
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    body = json.loads(request.content)
    resource = body["resource"]
    if resource == "quote_details":
        items = [{{"quote_id": "COT-90", "line_id": "COT-90:1",
                  "product_id": "BICI-1", "quantity": 1,
                  "sale_unit_price": "950000", "sale_currency": "COP",
                  "subtotal": "950000", "supplier_id": "SUP-PRIV-90",
                  "source": "synthetic_demo"}}]
    else:
        items = [{{"quote_id": "COT-90", "status": "accepted", "currency_code": "COP",
                  "sale_total": "950000", "internal_cost_total": "610000",
                  "estimated_profit": "340000", "estimated_margin": "0.3579"}}]
    return httpx2.Response(200, json={{
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {{"resource": resource, "page": 1, "pageSize": body["pageSize"],
                 "total": len(items), "items": items}}, "evidence": [],
    }})
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session", role={role!r})
""").run()
        _ = app.selectbox[0].set_value("Cotizaciones")
        return app.button[0].click().run()

    admin_app = run_for_role("admin")
    assert not admin_app.exception
    admin_downloads = [str(item) for item in admin_app.get("download_button")]
    assert len(admin_downloads) == 2
    assert any("cotización pública" in item for item in admin_downloads)
    assert any("informe interno" in item for item in admin_downloads)

    operator_app = run_for_role("operator")
    assert not operator_app.exception
    operator_downloads = [str(item) for item in operator_app.get("download_button")]
    assert len(operator_downloads) == 1
    assert "cotización pública" in operator_downloads[0]
    assert not any("informe interno" in item for item in operator_downloads)

    viewer_app = AppTest.from_string("""
import httpx2
from pydantic import SecretStr
from app.pages.records import render_records
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": "products", "page": 1, "pageSize": 10,
                 "total": 0, "items": []},
        "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_records(client, "test-session", role="viewer")
""").run()
    assert not viewer_app.exception
    assert "Cotizaciones" not in viewer_app.selectbox[0].options
    assert len(viewer_app.get("download_button")) == 0
