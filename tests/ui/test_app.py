from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from app.services.auth import password_verifier
from app.services.users import UserStore
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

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
    monkeypatch.delenv("PYME_USERS_FILE", raising=False)
    app = AppTest.from_file("../../streamlit_app.py").run()

    assert app.text_input[0].value == ""
    _ = app.text_input[0].set_value("admin")
    _ = app.text_input[1].set_value("incorrect")
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.error) == 1
    assert not app.sidebar.button


def test_valid_password_authenticates_before_missing_client_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYME_ADMIN_PASSWORD_HASH", password_verifier("correct"))
    monkeypatch.delenv("PYME_USERS_FILE", raising=False)
    monkeypatch.delenv("N8N_ADMIN_BASE_URL", raising=False)
    monkeypatch.delenv("PYME_N8N_SERVICE_TOKEN", raising=False)
    app = AppTest.from_file("../../streamlit_app.py").run()

    _ = app.text_input[0].set_value("admin")
    _ = app.text_input[1].set_value("correct")
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.sidebar.button) == 1
    assert len(app.error) == 1
    assert not app.warning


def test_operator_login_hides_profit_and_admin_user_management(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    users_file = tmp_path / "users.json"
    store = UserStore(path=users_file, env_admin_hash=password_verifier("admin-pass"))
    _ = store.create_user("operador1", "Operador Uno", "operator", "op-pass")

    monkeypatch.setenv("PYME_USERS_FILE", str(users_file))
    monkeypatch.setenv("PYME_ADMIN_PASSWORD_HASH", password_verifier("admin-pass"))
    monkeypatch.delenv("N8N_ADMIN_BASE_URL", raising=False)
    app = AppTest.from_file("../../streamlit_app.py").run()

    _ = app.text_input[0].set_value("operador1")
    _ = app.text_input[1].set_value("op-pass")
    _ = app.button[0].click().run()

    assert not app.exception
    assert len(app.sidebar.button) == 1
    assert any("Operador Uno" in c.value for c in app.sidebar.caption)
    assert any("Operador comercial" in m.value for m in app.sidebar.markdown)


def test_users_page_blocks_non_admin_and_lists_users_for_admin(tmp_path: Path) -> None:
    users_file = tmp_path / "users.json"
    app = AppTest.from_string(
        f"""
from pathlib import Path
from app.pages.users import render_users
from app.services.auth import password_verifier
from app.services.users import AuthenticatedUser, UserStore

store = UserStore(path=Path({str(users_file)!r}), env_admin_hash=password_verifier("a"))
op = AuthenticatedUser(
    username="operador1", display_name="Op", role="operator", source="local_store"
)
render_users(store, op)
"""
    ).run()
    assert not app.exception
    assert len(app.error) == 1
    assert not app.dataframe

    admin_app = AppTest.from_string(
        f"""
from pathlib import Path
from app.pages.users import render_users
from app.services.auth import password_verifier
from app.services.users import AuthenticatedUser, UserStore

store = UserStore(path=Path({str(users_file)!r}), env_admin_hash=password_verifier("a"))
adm = AuthenticatedUser(
    username="admin", display_name="Administrador", role="admin", source="env_admin"
)
render_users(store, adm)
"""
    ).run()
    assert not admin_app.exception
    assert not admin_app.error
    assert len(admin_app.dataframe) == 1
    assert admin_app.dataframe[0].value.loc[0, "Usuario"] == "admin"


def test_users_edit_disables_sole_admin_until_second_admin_exists(
    tmp_path: Path,
) -> None:
    users_file = tmp_path / "users.json"
    snippet = f"""
from pathlib import Path
from app.pages.users import render_users
from app.services.auth import password_verifier
from app.services.users import AuthenticatedUser, UserStore

store = UserStore(path=Path({str(users_file)!r}), env_admin_hash=password_verifier("a"))
adm = AuthenticatedUser(
    username="admin", display_name="Administrador", role="admin", source="env_admin"
)
render_users(store, adm)
"""
    sole_app = AppTest.from_string(snippet).run()
    assert not sole_app.exception
    assert any("único Administrador activo" in item.value for item in sole_app.info)
    sole_active_chk = next(c for c in sole_app.checkbox if c.label == "Usuario activo")
    sole_save_btn = next(b for b in sole_app.button if b.label == "Guardar cambios")
    assert sole_active_chk.disabled is True
    assert sole_save_btn.disabled is True

    store = UserStore(path=users_file, env_admin_hash=password_verifier("a"))
    _ = store.create_user("admin2", "Segundo Admin", "admin", "pass-2")

    two_admins_app = AppTest.from_string(snippet).run()
    assert not two_admins_app.exception
    assert not any(
        "único Administrador activo" in item.value for item in two_admins_app.info
    )
    two_active_chk = next(
        c for c in two_admins_app.checkbox if c.label == "Usuario activo"
    )
    two_save_btn = next(
        b for b in two_admins_app.button if b.label == "Guardar cambios"
    )
    assert two_active_chk.disabled is False
    assert two_save_btn.disabled is False


def test_users_delete_requires_confirmation_and_admin_password(
    tmp_path: Path,
) -> None:
    users_file = tmp_path / "users.json"
    shared_hash = password_verifier("adm-pass")
    store_fixed = UserStore(path=users_file, env_admin_hash=shared_hash)
    _ = store_fixed.create_user("operador1", "Operador Uno", "operator", "op-pass")

    snippet_fixed = f"""
from pathlib import Path
from app.pages.users import render_users
from app.services.users import AuthenticatedUser, UserStore

store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={shared_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Administrador", role="admin", source="env_admin"
)
render_users(store, adm)
"""
    del_app = AppTest.from_string(snippet_fixed).run()
    _ = del_app.selectbox(key="delete_user_select").set_value("operador1").run()
    _ = del_app.text_input(key="delete_admin_pwd").set_value("adm-pass")
    del_btn = next(b for b in del_app.button if b.label == "Eliminar usuario")
    _ = del_btn.click().run()
    assert len(del_app.warning) == 1
    assert len(store_fixed.list_users()) == 2

    _ = del_app.checkbox(key="delete_user_confirm").check()
    _ = del_app.text_input(key="delete_admin_pwd").set_value("wrong-pass")
    _ = next(b for b in del_app.button if b.label == "Eliminar usuario").click().run()
    assert len(del_app.error) == 1
    assert len(store_fixed.list_users()) == 2

    _ = del_app.checkbox(key="delete_user_confirm").check()
    _ = del_app.text_input(key="delete_admin_pwd").set_value("adm-pass")
    _ = next(b for b in del_app.button if b.label == "Eliminar usuario").click().run()
    assert not del_app.exception
    assert not del_app.error
    assert [u.username for u in store_fixed.list_users()] == ["admin"]
    assert any("operador1" in item.value for item in del_app.success)
    assert del_app.text_input(key="delete_admin_pwd").value == ""
    assert del_app.checkbox(key="delete_user_confirm").value is False
    assert del_app.selectbox(key="delete_user_select").value == "admin"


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


def test_dashboard_displays_formatted_metrics_and_source_badges() -> None:
    app = AppTest.from_string(
        """
import httpx2
from pydantic import SecretStr
from app.pages.dashboard import render_dashboard
from app.services.admin_contracts import ClientSettings
from app.services.n8n_client import N8nClient

def respond(request):
    import json
    resource = json.loads(request.content)["resource"]
    rows = (
        [{"business_date": "2026-01-15", "sale_total": "1850000",
          "estimated_profit": "370000", "currency_code": "COP",
          "status": "quoted", "source": "synthetic_demo"}]
        if resource == "quotes" else
        [{"created_at": "2026-01-16T10:00:00Z", "total": "900000",
          "currency_code": "COP", "status": "delivered",
          "source": "business_sheet"}]
    )
    return httpx2.Response(200, json={
        "schemaVersion": "1.0", "requestId": "test", "status": "ok", "output": "ok",
        "requiresConfirmation": False,
        "data": {"resource": resource, "page": 1, "pageSize": 100,
                 "total": len(rows), "items": rows}, "evidence": [],
    })
settings = ClientSettings(base_url="http://n8n:5678/webhook/v1/admin",
                          service_token=SecretStr("test-token"))
with N8nClient(settings, httpx2.MockTransport(respond)) as client:
    render_dashboard(client, "test-session")
""",
        default_timeout=30,
    ).run()
    _ = app.date_input[0].set_value(date(2026, 1, 1))
    _ = app.date_input[1].set_value(date(2026, 1, 31))
    _ = app.button[0].click().run()

    assert not app.exception
    metric_values = [item.value for item in app.metric]
    assert "COP $1,850,000" in metric_values
    assert "COP $900,000" in metric_values
    assert "COP $370,000" in metric_values
