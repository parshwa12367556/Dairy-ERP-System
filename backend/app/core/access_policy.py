import csv
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from uuid import UUID

from sqlalchemy import exists, select

from app.extensions import db
from app.modules.access import ScopeAssignment

ACTIONS = frozenset(
    (
        "create",
        "read",
        "update",
        "delete",
        "approve",
        "reject",
        "export",
        "reverse",
        "sync",
        "post",
        "manage",
    )
)
PRIVILEGED_ACTIONS = frozenset(("approve", "reject", "reverse", "post", "manage"))


@dataclass(frozen=True)
class ResourceScope:
    organization_id: UUID
    branch_id: UUID | None = None
    facility_id: UUID | None = None
    owner_account_id: UUID | None = None


class AccessPolicy:
    def __init__(self, path):
        matrix = {}
        self.role_names = {}
        with Path(path).open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if set(reader.fieldnames or []) != ACTIONS | {"role_id", "role", "module_id", "module"}:
                raise ValueError("Unexpected V4 permission matrix columns")
            for row in reader:
                key = row["role_id"], row["module_id"]
                if self.role_names.setdefault(key[0], row["role"]) != row["role"]:
                    raise ValueError("Inconsistent role name")
                if key in matrix or any(row[action] not in {"Yes", "No"} for action in ACTIONS):
                    raise ValueError("Malformed or duplicate V4 permission matrix row")
                matrix[key] = frozenset(action for action in ACTIONS if row[action] == "Yes")
        self.role_codes = frozenset(f"R{i:02}" for i in range(1, 22))
        expected = {(role, f"M{i:02}") for role in self.role_codes for i in range(1, 33)}
        if matrix.keys() != expected:
            raise ValueError("V4 permission matrix is incomplete")
        self.grants = MappingProxyType(matrix)
        self.privileged = {"R01", "R03"} | {
            role for (role, _), actions in matrix.items() if actions & PRIVILEGED_ACTIONS
        }

    def permits_action(self, account, action, resource):
        # Only source-verified administration actions have live handlers.
        if action not in {"users.account.create", "users.account.deactivate"}:
            return False
        coarse = "create" if action.endswith(".create") else "update"
        return (
            account.active
            and account.role_code == "R01"
            and coarse in self.grants.get(("R01", "M02"), ())
            and account.organization_id == resource.organization_id
            and self.assigned(account.id, "L02", resource.organization_id)
        )

    @staticmethod
    def assigned(account_id, scope, resource_id):
        return bool(
            db.session.scalar(
                select(
                    exists().where(
                        ScopeAssignment.account_id == account_id,
                        ScopeAssignment.scope_code == scope,
                        ScopeAssignment.revoked_at.is_(None),
                        ScopeAssignment.resource_id == resource_id,
                    )
                )
            )
        )

    def scoped_query(self, statement, account, module, scope, resource_column, org_column):
        """Limit a reviewed read to its owning organization and typed assignment."""
        if (
            not account.active
            or "read" not in self.grants.get((account.role_code, module), ())
            or scope not in {"L02", "L03", "L05", "L07"}
        ):
            return statement.where(False)
        match = [org_column == account.organization_id]
        if scope == "L05":
            match.append(resource_column == account.id)
        return statement.where(
            *match,
            exists().where(
                ScopeAssignment.account_id == account.id,
                ScopeAssignment.scope_code == scope,
                ScopeAssignment.revoked_at.is_(None),
                ScopeAssignment.resource_id == resource_column,
            ),
        )

    def permits_read(self, account, module, resource, required_scopes):
        """Evaluate a reviewed read using scope derived from authoritative records."""
        if not account.active or account.organization_id != resource.organization_id:
            return False
        if "read" not in self.grants.get((account.role_code, module), ()):
            return False
        expected = {
            "L02": resource.organization_id,
            "L03": resource.branch_id,
            "L05": resource.owner_account_id,
            "L07": resource.facility_id,
        }
        if not required_scopes or any(not expected.get(scope) for scope in required_scopes):
            return False
        if "L05" in required_scopes and resource.owner_account_id != account.id:
            return False
        assigned = set(
            db.session.execute(
                select(ScopeAssignment.scope_code, ScopeAssignment.resource_id).where(
                    ScopeAssignment.account_id == account.id, ScopeAssignment.revoked_at.is_(None)
                )
            )
        )
        return all((scope, expected[scope]) in assigned for scope in required_scopes)
