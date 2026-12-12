from flask import abort, current_app

from app.modules.branches import Branch
from app.modules.farmers import Farmer

# Each operation is separately sourced in WF03/WF04, T002 portal rules and FR03/FR04.
# These internal route keys do not expand the approved action permission matrix.
OPERATIONS = {
    "branch.read": ("M03", "read", {"R01", "R03"}),
    "branch.create": ("M03", "create", {"R01"}),
    "branch.update": ("M03", "update", {"R01"}),
    "branch.activate": ("M03", "update", {"R01"}),
    "branch.deactivate": ("M03", "update", {"R01"}),
    "branch.assign_manager": ("M03", "update", {"R01"}),
    "branch.replace_manager": ("M03", "update", {"R01"}),
    "farmer.read": ("M04", "read", {"R01", "R03", "R11"}),
    "farmer.register": ("M04", "create", {"R01", "R03"}),
    "farmer.update_routine": ("M04", "update", {"R01", "R03"}),
    "farmers.profile.approve": ("M04", "approve", {"R01", "R03"}),
    "farmer.activate_verified": ("M04", "approve", {"R01", "R03"}),
    "farmer.deactivate": ("M04", "update", {"R01"}),
    "farmer.request_transfer": ("M04", "read", {"R03"}),
    "farmer.request_bank_change": ("M04", "read", {"R03", "R11"}),
}


def policy():
    return current_app.extensions["access_policy"]


def category(account, operation):
    entry = OPERATIONS.get(operation)
    if not entry or not account.active:
        return None
    module, coarse, roles = entry
    if account.role_code not in roles or coarse not in policy().grants.get(
        (account.role_code, module), ()
    ):
        return None
    return module


def require(account, operation, *, branch=None, farmer=None):
    if not category(account, operation):
        abort(403)
    target = farmer or branch
    if target is not None and target.organization_id != account.organization_id:
        abort(404)
    if account.role_code == "R01":
        allowed = policy().assigned(account.id, "L02", account.organization_id)
    elif account.role_code == "R03":
        branch_id = farmer.branch_id if farmer else branch.id if branch else None
        allowed = branch_id is not None and policy().assigned(account.id, "L03", branch_id)
    else:
        allowed = (
            farmer is not None
            and farmer.active
            and farmer.account_id == account.id
            and policy().assigned(account.id, "L05", account.id)
        )
    if not allowed:
        abort(403)


def scoped(statement, account, operation, model):
    module = category(account, operation)
    if not module:
        abort(403)
    if account.role_code == "R01":
        return policy().scoped_query(
            statement, account, module, "L02", model.organization_id, model.organization_id
        )
    if account.role_code == "R03":
        key = Branch.id if model is Branch else Farmer.branch_id
        return policy().scoped_query(statement, account, module, "L03", key, model.organization_id)
    return policy().scoped_query(
        statement.where(Farmer.active.is_(True)),
        account,
        module,
        "L05",
        Farmer.account_id,
        Farmer.organization_id,
    )
