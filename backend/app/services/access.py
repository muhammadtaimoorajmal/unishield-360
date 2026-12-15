"""Who may change whose account.

* Owners have every administrator permission and are the only ones who can grant,
  change or revoke administrator and owner access.
* Administrators manage faculty, security officers and students. They can see owner
  and administrator accounts but not change them.
* Nobody can change their own role or deactivate their own account, so there is always
  at least one active owner once one exists.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models import Role, User


@dataclass(frozen=True)
class AccessViolation(Exception):
    status_code: int
    detail: str


OWNER_ONLY_ACCOUNT = "Only the platform owner can change administrator and owner accounts"
OWNER_ONLY_GRANT = "Only the platform owner can grant administrator or owner access"


def can_manage(actor: User, target_role: Role) -> bool:
    """Whether ``actor`` may edit an account that has ``target_role``."""
    if actor.role is Role.OWNER:
        return True
    return actor.role is Role.ADMIN and not target_role.is_privileged


def assignable_roles(actor: User) -> list[Role]:
    """Roles ``actor`` may give to an account."""
    return [role for role in Role if can_manage(actor, role)]


def check_create(actor: User, role: Role) -> None:
    if not can_manage(actor, role):
        raise AccessViolation(403, OWNER_ONLY_GRANT)


def check_update(actor: User, target: User, *, new_role: Role | None, deactivate: bool) -> None:
    role_change = new_role is not None and new_role != target.role
    if actor.id == target.id:
        # Your own details are yours to keep current, but not your own access.
        if role_change:
            raise AccessViolation(409, "You cannot change your own role")
        if deactivate:
            raise AccessViolation(409, "You cannot deactivate your own account")
        return
    if not can_manage(actor, target.role):
        raise AccessViolation(403, OWNER_ONLY_ACCOUNT)
    if role_change and not can_manage(actor, new_role):  # type: ignore[arg-type]
        raise AccessViolation(403, OWNER_ONLY_GRANT)
