from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

import pytest
from app.services.auth import password_verifier
from app.services.users import (
    UserStore,
    allowed_resources,
    can_manage_orders,
    can_manage_users,
    can_view_financials,
    filter_row_for_role,
)

if TYPE_CHECKING:
    from pathlib import Path

    from app.services.admin_contracts import JsonObject


def test_env_admin_fallback_authenticates_admin_and_rejects_others(
    tmp_path: Path,
) -> None:
    admin_secret = secrets.token_urlsafe(12)
    store = UserStore(
        path=tmp_path / "users.json",
        env_admin_hash=password_verifier(admin_secret),
    )
    assert store.has_any_configured_user()
    auth = store.authenticate("admin", admin_secret)
    assert auth is not None
    assert auth.role == "admin"
    assert auth.source == "env_admin"

    assert store.authenticate("operator", admin_secret) is None
    assert store.authenticate("admin", "wrong") is None


def test_create_update_deactivate_and_last_admin_guard(tmp_path: Path) -> None:
    users_file = tmp_path / "nested" / "users.json"
    admin_secret = secrets.token_urlsafe(12)
    op_secret = secrets.token_urlsafe(12)
    vw_secret = secrets.token_urlsafe(12)
    new_vw_secret = secrets.token_urlsafe(12)
    store = UserStore(
        path=users_file,
        env_admin_hash=password_verifier(admin_secret),
    )

    op = store.create_user("operador1", "Operador Uno", "operator", op_secret)
    viewer = store.create_user("consulta1", "Lector Catalogo", "viewer", vw_secret)
    assert op.role == "operator"
    assert viewer.role == "viewer"
    assert (users_file.stat().st_mode & 0o777) == 0o600

    auth_op = store.authenticate("OPERADOR1", op_secret)
    assert auth_op is not None
    assert auth_op.role == "operator"

    _ = store.update_user("operador1", active=False)
    assert store.authenticate("operador1", op_secret) is None

    _ = store.update_user(
        "consulta1", role="operator", new_password=new_vw_secret, active=True
    )
    upgraded = store.authenticate("consulta1", new_vw_secret)
    assert upgraded is not None
    assert upgraded.role == "operator"

    with pytest.raises(ValueError, match="Administrador activo"):
        _ = store.update_user("admin", active=False)

    with pytest.raises(ValueError, match="Administrador activo"):
        _ = store.update_user("admin", role="operator")


def test_verify_admin_password_and_delete_user_guards(tmp_path: Path) -> None:
    users_file = tmp_path / "users.json"
    admin_secret = secrets.token_urlsafe(12)
    op_secret = secrets.token_urlsafe(12)
    adm2_secret = secrets.token_urlsafe(12)
    store = UserStore(
        path=users_file,
        env_admin_hash=password_verifier(admin_secret),
    )
    _ = store.create_user("operador1", "Operador Uno", "operator", op_secret)
    _ = store.create_user("admin2", "Segundo Admin", "admin", adm2_secret)

    assert store.verify_admin_password("admin", admin_secret) is True
    assert store.verify_admin_password("admin", op_secret) is False
    assert store.verify_admin_password("operador1", op_secret) is False

    allowed_self, _ = store.can_delete_user("admin2", acting_username="admin2")
    assert allowed_self is False
    with pytest.raises(ValueError, match="propia cuenta"):
        _ = store.delete_user("admin2", acting_username="admin2")

    allowed_env, _ = store.can_delete_user("admin", acting_username="admin2")
    assert allowed_env is False
    with pytest.raises(ValueError, match="bootstrap 'admin'"):
        _ = store.delete_user("admin", acting_username="admin2")

    allowed_op, _ = store.can_delete_user("operador1", acting_username="admin")
    assert allowed_op is True
    removed = store.delete_user("operador1", acting_username="admin")
    assert removed.username == "operador1"
    assert store.authenticate("operador1", op_secret) is None


def test_role_permissions_and_sensitive_field_filtering() -> None:
    assert can_manage_users("admin") is True
    assert can_view_financials("admin") is True
    assert can_manage_orders("admin") is True
    assert "suppliers" in allowed_resources("admin")
    assert "audit" in allowed_resources("admin")

    for limited in ("operator", "viewer"):
        assert can_manage_users(limited) is False
        assert can_view_financials(limited) is False
        assert can_manage_orders(limited) is False
        assert "suppliers" not in allowed_resources(limited)
        assert "audit" not in allowed_resources(limited)

    assert "quotes" in allowed_resources("operator")
    assert "quotes" not in allowed_resources("viewer")

    row: JsonObject = {
        "offer_id": "OFF-DEMO-001",
        "product_id": "AW-749",
        "supplier_id": "SUP-DEMO-01",
        "unit_cost": 1850000,
        "source_currency": "COP",
        "estimated_margin": "0.20",
        "availability": 15,
    }
    admin_view = filter_row_for_role(row, "admin")
    op_view = filter_row_for_role(row, "operator")
    assert "unit_cost" in admin_view
    assert "supplier_id" in admin_view
    assert "unit_cost" not in op_view
    assert "supplier_id" not in op_view
    assert "estimated_margin" not in op_view
    assert op_view["offer_id"] == "OFF-DEMO-001"
    assert op_view["availability"] == 15
