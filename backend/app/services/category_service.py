"""
Business logic for category management.

Default categories are seeded once on first startup if the collection is empty.
"""

from app.core.exceptions import ConflictException, NotFoundException, ValidationException
from app.models.category import Category, CommitteePerson, MatrixOption
from app.models.category_criteria import CriteriaItem
from app.repositories.category_committee_repository import CategoryCommitteeRepository
from app.repositories.category_criteria_repository import CategoryCriteriaRepository
from app.repositories.category_repository import CategoryRepository
from app.schemas.auth import CurrentUser
from app.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    CommitteePersonOut,
    MatrixOptionOut,
)

_DEFAULT_NAMES = [
    "Cost Optimization",
    "Cyber Security",
    "Employee Experience",
    "Operations",
    "HR",
    "Finance",
    "IT",
    "Specialty Business",
    "Rubber Business",
    "Battery Business",
]

_repo = CategoryRepository()
_criteria_repo = CategoryCriteriaRepository()
_committee_repo = CategoryCommitteeRepository()


async def seed_defaults() -> None:
    """Insert the default categories if the collection is empty."""
    if await _repo.total_count() == 0:
        for name in _DEFAULT_NAMES:
            await Category(name=name).insert()


async def list_categories() -> list[CategoryResponse]:
    cats = await _repo.find_all_sorted()
    return [_to_response(c) for c in cats]


async def create_category(payload: CategoryCreate, actor: CurrentUser) -> CategoryResponse:
    _validate_matrix(payload.matrix)
    if await _repo.find_by_name(payload.name):
        raise ConflictException(f"Category '{payload.name}' already exists")
    is_reassign = payload.assignment_mode == "reassign_authority"
    cat = Category(
        name=payload.name,
        department=payload.department,
        matrix=[MatrixOption(label=o.label, weight=o.weight) for o in payload.matrix],
        assignment_mode=payload.assignment_mode,
        # define_user mode: set lead + members, clear reassign_authority
        committee_lead=(
            CommitteePerson(**payload.committee_lead.model_dump())
            if payload.committee_lead and not is_reassign else None
        ),
        committee_members=[
            CommitteePerson(**m.model_dump()) for m in payload.committee_members
        ] if not is_reassign else [],
        # reassign_authority mode: set authority, clear lead + members
        reassign_authority=[
            CommitteePerson(**m.model_dump()) for m in payload.reassign_authority
        ] if is_reassign else [],
    )
    await cat.save_with_actor(actor.user_id)
    await _sync_criteria(cat)
    await _sync_committee(cat)
    return _to_response(cat)


async def update_category(
    category_id: str, payload: CategoryUpdate, actor: CurrentUser
) -> CategoryResponse:
    cat = await _repo.get_by_id(category_id)
    if cat is None:
        raise NotFoundException(f"Category '{category_id}' not found")
    if payload.name is not None:
        existing = await _repo.find_by_name(payload.name)
        if existing and str(existing.id) != category_id:
            raise ConflictException(f"Category '{payload.name}' already exists")
        cat.name = payload.name
    if payload.department is not None:
        cat.department = payload.department
    if payload.matrix is not None:
        _validate_matrix(payload.matrix)
        cat.matrix = [MatrixOption(label=o.label, weight=o.weight) for o in payload.matrix]
    if payload.assignment_mode is not None:
        cat.assignment_mode = payload.assignment_mode
    is_reassign = cat.assignment_mode == "reassign_authority"
    if is_reassign:
        # reassign_authority mode: clear define_user fields
        cat.committee_lead = None
        cat.committee_members = []
        if payload.reassign_authority is not None:
            cat.reassign_authority = [CommitteePerson(**m.model_dump()) for m in payload.reassign_authority]
    else:
        # define_user mode: clear reassign_authority
        cat.reassign_authority = []
        if "committee_lead" in payload.model_fields_set:
            cat.committee_lead = (
                CommitteePerson(**payload.committee_lead.model_dump())
                if payload.committee_lead else None
            )
        if payload.committee_members is not None:
            cat.committee_members = [
                CommitteePerson(**m.model_dump()) for m in payload.committee_members
            ]
    await cat.save_with_actor(actor.user_id)
    await _sync_criteria(cat)
    await _sync_committee(cat)
    return _to_response(cat)


async def delete_category(category_id: str) -> None:
    cat = await _repo.get_by_id(category_id)
    if cat is None:
        raise NotFoundException(f"Category '{category_id}' not found")
    await _repo.delete(category_id)
    await _criteria_repo.delete_by_category_id(category_id)
    await _committee_repo.delete_by_category_name(cat.name)


async def _sync_committee(cat: Category) -> None:
    """Keep category_committee in sync with the category's committee data."""
    await _committee_repo.upsert(
        category_name=cat.name,
        assignment_mode=cat.assignment_mode,
        committee_lead=cat.committee_lead,
        committee_members=cat.committee_members,
        reassign_authority=cat.reassign_authority,
    )


async def _sync_criteria(cat: Category) -> None:
    """Keep category_criteria in sync with the category's matrix and committee."""
    has_data = (
        bool(cat.matrix)
        or cat.committee_lead is not None
        or bool(cat.committee_members)
    )
    if has_data:
        await _criteria_repo.upsert(
            category_id=str(cat.id),
            category_name=cat.name,
            criteria=[CriteriaItem(label=o.label, weight=o.weight) for o in cat.matrix],
            committee_lead=cat.committee_lead,
            committee_members=cat.committee_members,
        )
    else:
        await _criteria_repo.delete_by_category_id(str(cat.id))


def _validate_matrix(matrix: list) -> None:
    if matrix:
        total = sum(o.weight for o in matrix)
        if total != 100:
            raise ValidationException(
                f"Scoring matrix weights must total 100 (got {total})"
            )


def _to_response(cat: Category) -> CategoryResponse:
    return CategoryResponse(
        id=str(cat.id),
        name=cat.name,
        department=cat.department,
        matrix=[MatrixOptionOut(label=o.label, weight=o.weight) for o in cat.matrix],
        assignment_mode=cat.assignment_mode,
        committee_lead=(
            CommitteePersonOut(**cat.committee_lead.model_dump())
            if cat.committee_lead else None
        ),
        committee_members=[
            CommitteePersonOut(**m.model_dump()) for m in cat.committee_members
        ],
        reassign_authority=[
            CommitteePersonOut(**m.model_dump()) for m in cat.reassign_authority
        ],
        created_at=cat.created_at,
        updated_at=cat.updated_at,
    )
