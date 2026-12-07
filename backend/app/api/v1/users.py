"""
Users API — Azure AD address-book search and committee status.

GET /api/v1/users/search?q=<query>
  Returns up to 10 matching users (user_id, name, email) from Azure AD.
  Returns an empty list when Graph API is not configured (dev mode).

GET /api/v1/users/me/committee-status
  Returns whether the current user is a committee lead or member in any category.
"""

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.dependencies.permissions import require_admin, require_super_admin
from app.integrations.graph_client import graph_client
from app.models.category_committee import CategoryCommittee
from app.models.idea import Idea, IdeaStatus
from app.repositories.employee_repository import EmployeeRepository
from app.schemas.auth import CurrentUser
from app.schemas.common import SuccessResponse
from app.schemas.user_management import PrivilegedUserOut, RoleAssignRequest

_employee_repo = EmployeeRepository()

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/users", tags=["Users"])


class UserResult(dict):
    pass


@router.get(
    "/me/committee-status",
    response_model=SuccessResponse[dict],
    summary="Check if the current user is a committee lead or member in any category",
)
async def get_my_committee_status(
    current_user: CurrentUser = Depends(get_current_user),
) -> SuccessResponse[dict]:
    email_lower = current_user.email.lower()
    committees = await CategoryCommittee.find().to_list()

    is_lead = any(
        c.committee_lead and c.committee_lead.email.lower() == email_lower
        for c in committees
    )
    is_member = any(
        any(m.email.lower() == email_lower for m in c.committee_members)
        for c in committees
    )
    is_reassign_authority = any(
        any(m.email.lower() == email_lower for m in c.reassign_authority)
        for c in committees
    )

    l2_ideas = await Idea.find(Idea.status == IdeaStatus.UNDER_REVIEW_L2).to_list()
    is_assigned_lead = any(
        i.assigned_lead and i.assigned_lead.email.lower() == email_lower
        for i in l2_ideas
    )

    direct_reports = await graph_client.get_direct_reports(current_user.user_id)
    is_manager = len(direct_reports) > 0

    return SuccessResponse(data={
        "is_committee_lead": is_lead,
        "is_committee_member": is_member,
        "is_committee": is_lead or is_member,
        "is_reassign_authority": is_reassign_authority,
        "is_assigned_lead": is_assigned_lead,
        "is_manager": is_manager,
    })


@router.get(
    "/privileged-roles",
    response_model=SuccessResponse[list[PrivilegedUserOut]],
    summary="List all users with manually assigned Admin or Super Admin roles",
)
async def get_privileged_roles(
    _: CurrentUser = Depends(require_super_admin),
) -> SuccessResponse[list[PrivilegedUserOut]]:
    employees = await _employee_repo.find_all()
    return SuccessResponse(data=[
        PrivilegedUserOut(
            user_id=e.employee_id,
            name=e.name,
            email=e.email,
            role=e.role,
        )
        for e in employees
    ])


@router.put(
    "/privileged-roles",
    response_model=SuccessResponse[PrivilegedUserOut],
    summary="Assign Admin or Super Admin role to a user",
)
async def assign_privileged_role(
    body: RoleAssignRequest,
    _: CurrentUser = Depends(require_super_admin),
) -> SuccessResponse[PrivilegedUserOut]:
    employee = await _employee_repo.create_or_update(
        user_id=body.user_id,
        name=body.name,
        email=body.email,
        role=body.role,
    )
    return SuccessResponse(data=PrivilegedUserOut(
        user_id=employee.employee_id,
        name=employee.name,
        email=employee.email,
        role=employee.role,
    ))


@router.delete(
    "/privileged-roles/{email}",
    response_model=SuccessResponse[str],
    summary="Remove a user's manually assigned role",
)
async def remove_privileged_role(
    email: str,
    _: CurrentUser = Depends(require_super_admin),
) -> SuccessResponse[str]:
    deleted = await _employee_repo.delete_by_email(email)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found in privileged roles")
    return SuccessResponse(data="Role removed")


@router.get(
    "/search",
    response_model=SuccessResponse[list[dict]],
    summary="Search organisation users from Azure AD",
)
async def search_users(
    q: str = Query(min_length=1, description="Name or email prefix to search"),
    _: CurrentUser = Depends(require_admin),
) -> SuccessResponse[list[dict]]:
    if not settings.GRAPH_CLIENT_ID:
        logger.warning("users.search.graph_not_configured")
        return SuccessResponse(data=[])
    try:
        results = await graph_client.search_users(q)
    except Exception:
        logger.exception("users.search.graph_error", query=q)
        return SuccessResponse(data=[])
    return SuccessResponse(data=results)
