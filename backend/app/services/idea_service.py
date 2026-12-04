"""
Business logic for idea submission and retrieval.

Submitter identity is always taken from the authenticated JWT (CurrentUser),
never from the request body, so users cannot submit as someone else.
"""

import asyncio

from app.core.constants import Roles
from app.integrations.graph_client import graph_client
from app.models.category import CommitteePerson
from app.models.category_committee import CategoryCommittee
from app.models.group_review import GroupReview
from app.models.idea import Idea, IdeaStatus
from app.models.manager_approval import ManagerApproval
from app.repositories.group_review_repository import GroupReviewRepository
from app.repositories.idea_repository import IdeaRepository
from app.repositories.manager_approval_repository import ManagerApprovalRepository
from app.schemas.auth import CurrentUser
from app.schemas.idea import IdeaAssignRequest, IdeaCreate, IdeaL2ReviewUpdate, IdeaResponse, IdeaListItem, IdeaReviewUpdate, IdeaStats
from app.services.notification_service import notify_assigned_lead, notify_committee_lead_of_approval, notify_manager_of_new_idea, notify_reassign_authority_of_pending_idea, notify_submitter_of_approval, notify_submitter_of_decline

_repo = IdeaRepository()
_approval_repo = ManagerApprovalRepository()
_group_review_repo = GroupReviewRepository()


async def submit_idea(payload: IdeaCreate, actor: CurrentUser) -> IdeaResponse:
    submission_number = await _repo.next_submission_number()

    idea = Idea(
        submission_number=submission_number,
        submitter_id=actor.user_id,
        submitter_name=actor.name,
        submitter_email=actor.email,
        category=payload.category,
        idea_title=payload.idea_title,
        problem=payload.problem,
        idea_description=payload.idea_description,
        benefit=payload.benefit,
        patent_search_done=payload.patent_search_done,
        patent_link=payload.patent_link if payload.patent_search_done else None,
        pcbl_function=payload.pcbl_function,
        pcbl_function_other=payload.pcbl_function_other if payload.pcbl_function == "Other" else None,
        annual_estimate=payload.annual_estimate,
        additional_info=payload.additional_info,
    )
    await idea.save_with_actor(actor.user_id)

    # Fire-and-forget: notify the submitter's manager via Graph Mail.Send.
    # Runs in the background so it never delays the HTTP response.
    asyncio.ensure_future(
        notify_manager_of_new_idea(
            submitter_id=actor.user_id,
            submitter_name=actor.name,
            submitter_email=actor.email,
            manager_email=actor.manager,
            submission_number=submission_number,
            category=payload.category,
            idea_title=payload.idea_title,
            problem=payload.problem,
            idea_description=payload.idea_description,
        )
    )

    return _to_response(idea)


async def get_my_ideas(actor: CurrentUser) -> list[IdeaListItem]:
    ideas = await _repo.find_by_submitter(actor.user_id)
    return [_to_list_item(i) for i in ideas]


_IN_REVIEW_STATUSES = {
    IdeaStatus.SUBMITTED,
    IdeaStatus.UNDER_REVIEW_L1,
    IdeaStatus.APPROVED_L1,
    IdeaStatus.UNDER_REVIEW_L2,
}

_APPROVED_STATUSES = {
    IdeaStatus.APPROVED_L2,
    IdeaStatus.IMPLEMENTED,
}


async def get_my_stats(actor: CurrentUser) -> IdeaStats:
    ideas = await _repo.find_by_submitter(actor.user_id)
    return IdeaStats(
        total=len(ideas),
        in_review=sum(1 for i in ideas if i.status in _IN_REVIEW_STATUSES),
        approved=sum(1 for i in ideas if i.status in _APPROVED_STATUSES),
    )


async def get_all_ideas(actor: CurrentUser, show_all: bool = False) -> list[IdeaResponse]:
    ideas = await _repo.find_all()
    # Repository mode or non-filtering roles: return everything
    if show_all or actor.role != Roles.L1_REVIEWER:
        return [_to_response(i) for i in ideas]
    # Review mode for L1 reviewer: filter to their direct reports only
    direct_emails = await graph_client.get_direct_reports(actor.user_id)
    return [_to_response(i) for i in ideas if i.submitter_email.lower() in direct_emails]


async def review_idea(idea_id: str, payload: IdeaReviewUpdate, actor: CurrentUser) -> IdeaResponse | None:
    idea = await _repo.get_by_id(idea_id)
    if idea is None:
        return None
    idea.status = payload.status
    idea.reviewer_comment = payload.reviewer_comment
    await idea.save_with_actor(actor.user_id)

    decision = "approved" if payload.status == IdeaStatus.APPROVED_L1 else "rejected"
    approval = ManagerApproval(
        idea_id=str(idea.id),
        submission_number=idea.submission_number,
        category=idea.category,
        idea_title=idea.idea_title,
        problem=idea.problem,
        idea_description=idea.idea_description,
        benefit=idea.benefit,
        additional_info=idea.additional_info,
        annual_estimate=idea.annual_estimate,
        employee_name=idea.submitter_name,
        employee_email=idea.submitter_email,
        decision=decision,
        reviewer_comment=payload.reviewer_comment,
        reviewed_by=actor.user_id,
        reviewed_by_name=actor.name,
        reviewed_by_email=actor.email,
    )
    await approval.save_with_actor(actor.user_id)

    if payload.status == IdeaStatus.APPROVED_L1:
        committee = await CategoryCommittee.find_one(
            CategoryCommittee.category_name == idea.category
        )
        if committee and committee.assignment_mode == "reassign_authority" and committee.reassign_authority:
            # Reassign authority mode: park idea and notify authority members
            idea.status = IdeaStatus.PENDING_ASSIGNMENT
            await idea.save_with_actor(actor.user_id)
            asyncio.ensure_future(
                notify_reassign_authority_of_pending_idea(
                    category=idea.category,
                    submitter_name=idea.submitter_name,
                    submission_number=idea.submission_number,
                    idea_title=idea.idea_title,
                    problem=idea.problem,
                    idea_description=idea.idea_description,
                    reassign_authority=committee.reassign_authority,
                )
            )
        else:
            # Define user mode (or no committee set): notify committee lead
            asyncio.ensure_future(
                notify_committee_lead_of_approval(
                    category=idea.category,
                    submitter_name=idea.submitter_name,
                    submitter_email=idea.submitter_email,
                    submission_number=idea.submission_number,
                    idea_title=idea.idea_title,
                    problem=idea.problem,
                    idea_description=idea.idea_description,
                    manager_name=actor.name,
                    reviewer_comment=payload.reviewer_comment or "",
                )
            )

    return _to_response(idea)


async def get_pending_ideas(actor: CurrentUser) -> list[IdeaResponse]:
    """Return ideas with pending_assignment status for categories where the actor has reassign authority."""
    committees = await CategoryCommittee.find().to_list()
    email_lower = actor.email.lower()
    authority_categories = {
        c.category_name
        for c in committees
        if any(m.email.lower() == email_lower for m in c.reassign_authority)
    }
    if not authority_categories:
        return []
    ideas = await _repo.find_by_status(IdeaStatus.PENDING_ASSIGNMENT)
    return [_to_response(i) for i in ideas if i.category in authority_categories]


async def assign_idea(idea_id: str, payload: IdeaAssignRequest, actor: CurrentUser) -> IdeaResponse | None:
    """Reassign authority member assigns a lead and members to a pending idea."""
    idea = await _repo.get_by_id(idea_id)
    if idea is None:
        return None
    # Verify actor has reassign authority for this category
    committee = await CategoryCommittee.find_one(
        CategoryCommittee.category_name == idea.category
    )
    email_lower = actor.email.lower()
    has_authority = committee and any(
        m.email.lower() == email_lower for m in committee.reassign_authority
    )
    if not has_authority:
        from app.core.exceptions import ForbiddenException
        raise ForbiddenException("You do not have reassign authority for this category")

    idea.assigned_lead = CommitteePerson(**payload.lead.model_dump())
    idea.assigned_members = [CommitteePerson(**m.model_dump()) for m in payload.members]
    idea.status = IdeaStatus.UNDER_REVIEW_L2
    await idea.save_with_actor(actor.user_id)

    asyncio.ensure_future(
        notify_assigned_lead(
            lead_email=payload.lead.email,
            lead_name=payload.lead.name,
            category=idea.category,
            submission_number=idea.submission_number,
            idea_title=idea.idea_title,
            problem=idea.problem,
            idea_description=idea.idea_description,
        )
    )

    return _to_response(idea)


_L2_DECISION_MAP = {
    IdeaStatus.APPROVED_L2: "approved",
    IdeaStatus.UNDER_REVIEW_L2: "held",
    IdeaStatus.REJECTED_L2: "declined",
}


async def l2_review_idea(idea_id: str, payload: IdeaL2ReviewUpdate, actor: CurrentUser) -> IdeaResponse | None:
    idea = await _repo.get_by_id(idea_id)
    if idea is None:
        return None
    idea.status = payload.status
    idea.l2_scores = payload.l2_scores
    idea.l2_weighted_score = payload.l2_weighted_score
    idea.l2_comment = payload.l2_comment
    idea.l2_next_step = payload.l2_next_step
    await idea.save_with_actor(actor.user_id)

    manager_approval = await _approval_repo.get_by_id(payload.manager_approval_id)
    if manager_approval:
        if payload.status != IdeaStatus.UNDER_REVIEW_L2:
            manager_approval.l2_reviewed = True
        await manager_approval.save_with_actor(actor.user_id)

    group_review = GroupReview(
        idea_id=str(idea.id),
        submission_number=idea.submission_number,
        manager_approval_id=payload.manager_approval_id,
        category=idea.category,
        problem=idea.problem,
        idea_description=idea.idea_description,
        additional_info=idea.additional_info,
        annual_estimate=idea.annual_estimate,
        employee_name=idea.submitter_name,
        employee_email=idea.submitter_email,
        manager_who_approved_name=manager_approval.reviewed_by_name if manager_approval else "",
        manager_who_approved_email=manager_approval.reviewed_by_email if manager_approval else "",
        criteria_scores=payload.l2_scores,
        weighted_score=payload.l2_weighted_score,
        decision=_L2_DECISION_MAP.get(payload.status, "unknown"),
        qualitative_feedback=payload.l2_comment,
        next_step=payload.l2_next_step,
        expected_timeline=payload.l2_expected_timeline,
        reviewed_by=actor.user_id,
        reviewed_by_name=actor.name,
        reviewed_by_email=actor.email,
    )
    await group_review.save_with_actor(actor.user_id)

    if idea.status == IdeaStatus.APPROVED_L2:
        approvers: list[dict] = []
        if manager_approval:
            approvers.append({"name": manager_approval.reviewed_by_name, "role": "Manager"})
        approvers.append({"name": actor.name, "role": "Committee lead"})
        members = list(idea.assigned_members) if idea.assigned_members else []
        if not members:
            committee = await CategoryCommittee.find_one(
                CategoryCommittee.category_name == idea.category
            )
            if committee:
                members = list(committee.committee_members)
        for m in members:
            approvers.append({"name": m.name, "role": "Committee member"})
        asyncio.ensure_future(notify_submitter_of_approval(
            submitter_email=idea.submitter_email,
            submitter_name=idea.submitter_name,
            submission_number=idea.submission_number,
            category=idea.category,
            idea_title=idea.idea_title,
            approvers=approvers,
        ))

    elif idea.status == IdeaStatus.REJECTED_L2:
        asyncio.ensure_future(notify_submitter_of_decline(
            submitter_email=idea.submitter_email,
            submitter_name=idea.submitter_name,
            submission_number=idea.submission_number,
            category=idea.category,
            idea_title=idea.idea_title,
            decider_name=actor.name,
            decider_role="Committee lead",
            feedback=payload.l2_comment or "",
        ))

    return _to_response(idea)


async def get_idea_by_id(idea_id: str, actor: CurrentUser) -> IdeaResponse | None:
    idea = await _repo.get_by_id(idea_id)
    if idea is None:
        return None
    return _to_response(idea)


def _to_response(idea: Idea) -> IdeaResponse:
    from app.schemas.category import CommitteePersonOut
    return IdeaResponse(
        id=str(idea.id),
        submission_number=idea.submission_number,
        status=idea.status,
        category=idea.category,
        idea_title=idea.idea_title,
        problem=idea.problem,
        idea_description=idea.idea_description,
        benefit=idea.benefit,
        patent_search_done=idea.patent_search_done,
        patent_link=idea.patent_link,
        pcbl_function=idea.pcbl_function,
        pcbl_function_other=idea.pcbl_function_other,
        annual_estimate=idea.annual_estimate,
        additional_info=idea.additional_info,
        submitter_id=idea.submitter_id,
        submitter_name=idea.submitter_name,
        submitter_email=idea.submitter_email,
        reviewer_comment=idea.reviewer_comment,
        assigned_lead=(
            CommitteePersonOut(**idea.assigned_lead.model_dump())
            if idea.assigned_lead else None
        ),
        assigned_members=[
            CommitteePersonOut(**m.model_dump()) for m in idea.assigned_members
        ],
        l2_scores=idea.l2_scores,
        l2_comment=idea.l2_comment,
        l2_weighted_score=idea.l2_weighted_score,
        l2_next_step=idea.l2_next_step,
        created_at=idea.created_at,
        updated_at=idea.updated_at,
    )


def _to_list_item(idea: Idea) -> IdeaListItem:
    return IdeaListItem(
        id=str(idea.id),
        submission_number=idea.submission_number,
        status=idea.status,
        category=idea.category,
        pcbl_function=idea.pcbl_function,
        submitter_name=idea.submitter_name,
        submitter_email=idea.submitter_email,
        created_at=idea.created_at,
    )
