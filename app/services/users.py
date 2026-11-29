"""Internal multi-user authentication, role permissions, and local scrypt store."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Final, Literal

from app.services.auth import password_verifier, verify_password
from pydantic import BaseModel, ConfigDict, Field, field_validator

if TYPE_CHECKING:
    from app.services.admin_contracts import JsonObject, ReadResource

type UserRole = Literal["admin", "operator", "viewer"]

ROLE_LABELS: Final[dict[UserRole, str]] = {
    "admin": "Administrador",
    "operator": "Operador comercial",
    "viewer": "Consulta",
}

ADMIN_RESOURCES: Final[tuple[ReadResource, ...]] = (
    "products",
    "suppliers",
    "offers",
    "inventory",
    "quotes",
    "quote_details",
    "orders",
    "order_details",
    "order_history",
    "policies",
    "audit",
)

OPERATOR_RESOURCES: Final[tuple[ReadResource, ...]] = (
    "products",
    "offers",
    "inventory",
    "quotes",
    "quote_details",
    "orders",
    "order_details",
    "order_history",
    "policies",
)

VIEWER_RESOURCES: Final[tuple[ReadResource, ...]] = (
    "products",
    "inventory",
    "policies",
)

SENSITIVE_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "unit_cost",
        "reference_cost",
        "source_unit_cost",
        "internal_unit_cost_cop",
        "internal_cost_total",
        "estimated_profit",
        "estimated_margin",
        "supplier_id",
        "contacto",
        "contact_source",
        "source_record_id",
    }
)

DEFAULT_USERS_PATH: Final = Path(".pymepilot_users.json")


class StoredUser(BaseModel):
    """Serialized internal user entry with salted scrypt verifier."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    username: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{1,31}$")]
    display_name: Annotated[str, Field(min_length=1, max_length=80)]
    role: UserRole
    password_hash: str = Field(min_length=1)
    active: bool = True

    @field_validator("display_name")
    @classmethod
    def require_nonblank_name(cls, value: str) -> str:
        """Trim and forbid blank display names."""
        clean = value.strip()
        if not clean:
            msg = "El nombre visible no puede estar vacío."
            raise ValueError(msg)
        return clean


class StoredUsersFile(BaseModel):
    """Versioned local JSON container for internal CRM accounts."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"] = "1.0"
    users: tuple[StoredUser, ...] = ()


class AuthenticatedUser(BaseModel):
    """Authenticated session identity carried inside Streamlit session_state."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    username: str
    display_name: str
    role: UserRole
    source: Literal["env_admin", "local_store"]


class UserSummary(BaseModel):
    """Non-secret user view exposed in the admin management UI and CLI."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    username: str
    display_name: str
    role: UserRole
    active: bool
    source: Literal["env_admin", "local_store"]


def can_manage_users(role: UserRole) -> bool:
    """Only administrators can inspect or mutate internal user accounts."""
    return role == "admin"


def can_view_financials(role: UserRole) -> bool:
    """Only administrators can inspect costs, profit margins, or suppliers."""
    return role == "admin"


def can_manage_orders(role: UserRole) -> bool:
    """Only administrators are authorized to mutate order states."""
    return role == "admin"


def allowed_resources(role: UserRole) -> tuple[ReadResource, ...]:
    """Return CRM read resources permitted for the given internal role."""
    if role == "admin":
        return ADMIN_RESOURCES
    if role == "operator":
        return OPERATOR_RESOURCES
    return VIEWER_RESOURCES


def filter_row_for_role(row: JsonObject, role: UserRole) -> JsonObject:
    """Strip sensitive cost, margin, and supplier fields outside admin."""
    if role == "admin":
        return dict(row)
    return {key: value for key, value in row.items() if key not in SENSITIVE_FIELDS}


class UserStore:
    """Atomic local store for single-company multi-role CRM accounts."""

    _path: Path
    _env_admin_hash: str

    def __init__(self, path: Path, env_admin_hash: str = "") -> None:
        """Bind user file path and fallback bootstrap admin hash."""
        self._path = path
        self._env_admin_hash = env_admin_hash.strip()

    @classmethod
    def from_environment(cls) -> UserStore:
        """Construct store using PYME_USERS_FILE and PYME_ADMIN_PASSWORD_HASH."""
        raw_path = os.environ.get("PYME_USERS_FILE", "").strip()
        path = Path(raw_path) if raw_path else DEFAULT_USERS_PATH
        env_admin_hash = os.environ.get("PYME_ADMIN_PASSWORD_HASH", "").strip()
        return cls(path=path, env_admin_hash=env_admin_hash)

    def _load_map(self) -> dict[str, StoredUser]:
        if self._path.is_symlink():
            msg = "El archivo de usuarios no puede ser un enlace simbólico."
            raise ValueError(msg)
        if not self._path.is_file():
            return {}
        parsed = StoredUsersFile.model_validate_json(
            self._path.read_text(encoding="utf-8")
        )
        return {user.username: user for user in parsed.users}

    def _save_map(self, users: dict[str, StoredUser]) -> None:
        self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        payload = StoredUsersFile(
            users=tuple(users[name] for name in sorted(users))
        ).model_dump_json(indent=2)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self._path.parent, delete=False
            ) as handle:
                temporary_path = Path(handle.name)
                os.fchmod(handle.fileno(), 0o600)
                _ = handle.write(payload + "\n")
            _ = temporary_path.replace(self._path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def has_any_configured_user(self) -> bool:
        """Return True if bootstrap admin or any active stored user exists."""
        if self._env_admin_hash:
            return True
        try:
            users = self._load_map()
        except ValueError:
            return False
        return any(user.active for user in users.values())

    def list_users(self) -> tuple[UserSummary, ...]:
        """List all configured users without exposing password hashes."""
        stored = self._load_map()
        summaries: dict[str, UserSummary] = {
            username: UserSummary(
                username=user.username,
                display_name=user.display_name,
                role=user.role,
                active=user.active,
                source="local_store",
            )
            for username, user in stored.items()
        }
        if self._env_admin_hash and "admin" not in summaries:
            summaries["admin"] = UserSummary(
                username="admin",
                display_name="Administrador",
                role="admin",
                active=True,
                source="env_admin",
            )
        return tuple(summaries[key] for key in sorted(summaries))

    def authenticate(self, username: str, password: str) -> AuthenticatedUser | None:
        """Authenticate username and password fail-closed."""
        clean_user = username.strip().lower()
        if not clean_user or not password:
            return None
        try:
            stored = self._load_map()
        except ValueError:
            return None
        user = stored.get(clean_user)
        if user is not None:
            if not user.active or not verify_password(password, user.password_hash):
                return None
            return AuthenticatedUser(
                username=user.username,
                display_name=user.display_name,
                role=user.role,
                source="local_store",
            )
        if (
            clean_user == "admin"
            and self._env_admin_hash
            and verify_password(password, self._env_admin_hash)
        ):
            return AuthenticatedUser(
                username="admin",
                display_name="Administrador",
                role="admin",
                source="env_admin",
            )
        return None

    def create_user(
        self,
        username: str,
        display_name: str,
        role: UserRole,
        password: str,
    ) -> UserSummary:
        """Create a new internal CRM user with a salted scrypt hash."""
        clean_user = username.strip().lower()
        existing = {summary.username for summary in self.list_users()}
        if clean_user in existing:
            msg = f"El usuario '{clean_user}' ya existe."
            raise ValueError(msg)
        if not password:
            msg = "La contraseña no puede estar vacía."
            raise ValueError(msg)
        stored = self._load_map()
        created = StoredUser(
            username=clean_user,
            display_name=display_name,
            role=role,
            password_hash=password_verifier(password),
            active=True,
        )
        stored[clean_user] = created
        self._save_map(stored)
        return UserSummary(
            username=created.username,
            display_name=created.display_name,
            role=created.role,
            active=created.active,
            source="local_store",
        )

    def update_user(
        self,
        username: str,
        *,
        display_name: str | None = None,
        role: UserRole | None = None,
        active: bool | None = None,
        new_password: str | None = None,
    ) -> UserSummary:
        """Update user profile, role, active state, or password cleanly."""
        clean_user = username.strip().lower()
        stored = self._load_map()
        target = stored.get(clean_user)
        if target is None:
            if clean_user == "admin" and self._env_admin_hash:
                target = StoredUser(
                    username="admin",
                    display_name="Administrador",
                    role="admin",
                    password_hash=self._env_admin_hash,
                    active=True,
                )
            else:
                msg = f"Usuario no encontrado: '{clean_user}'."
                raise ValueError(msg)

        password_hash = target.password_hash
        if new_password is not None:
            if not new_password:
                msg = "La nueva contraseña no puede estar vacía."
                raise ValueError(msg)
            password_hash = password_verifier(new_password)

        updated = StoredUser(
            username=target.username,
            display_name=(
                display_name if display_name is not None else target.display_name
            ),
            role=role if role is not None else target.role,
            password_hash=password_hash,
            active=active if active is not None else target.active,
        )
        stored[clean_user] = updated
        active_admins = sum(
            1 for item in stored.values() if item.active and item.role == "admin"
        )
        env_fallback_admin = int(bool(self._env_admin_hash) and "admin" not in stored)
        if active_admins + env_fallback_admin < 1:
            msg = "Debe permanecer al menos un Administrador activo."
            raise ValueError(msg)
        self._save_map(stored)
        return UserSummary(
            username=updated.username,
            display_name=updated.display_name,
            role=updated.role,
            active=updated.active,
            source="local_store",
        )

    def verify_admin_password(self, username: str, password: str) -> bool:
        """Re-authenticate an active administrator before critical actions."""
        auth = self.authenticate(username, password)
        return auth is not None and auth.role == "admin"

    def can_delete_user(
        self, username: str, *, acting_username: str | None = None
    ) -> tuple[bool, str]:
        """Return whether a stored user may be permanently deleted and why not."""
        clean_user = username.strip().lower()
        if (
            acting_username is not None
            and clean_user == acting_username.strip().lower()
        ):
            return (False, "No puedes eliminar tu propia cuenta activa.")
        if clean_user == "admin" and bool(self._env_admin_hash):
            return (
                False,
                "La cuenta bootstrap 'admin' de .env no se puede eliminar aquí.",
            )
        stored = self._load_map()
        if clean_user not in stored:
            return (
                False,
                f"Usuario no encontrado en el almacén local: '{clean_user}'.",
            )
        remaining_admins = sum(
            1
            for name, user in stored.items()
            if name != clean_user and user.active and user.role == "admin"
        ) + int(bool(self._env_admin_hash) and "admin" not in stored)
        if remaining_admins < 1:
            return (False, "Debe permanecer al menos un Administrador activo.")
        return (True, "")

    def delete_user(
        self, username: str, *, acting_username: str | None = None
    ) -> UserSummary:
        """Permanently delete a non-bootstrap user from the local store."""
        clean_user = username.strip().lower()
        allowed, reason = self.can_delete_user(
            clean_user, acting_username=acting_username
        )
        if not allowed:
            raise ValueError(reason)
        stored = self._load_map()
        removed = stored.pop(clean_user)
        self._save_map(stored)
        return UserSummary(
            username=removed.username,
            display_name=removed.display_name,
            role=removed.role,
            active=removed.active,
            source="local_store",
        )
