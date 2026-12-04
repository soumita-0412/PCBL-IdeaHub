from app.models.category import CommitteePerson
from app.models.category_committee import CategoryCommittee
from app.repositories.base import BaseRepository


class CategoryCommitteeRepository(BaseRepository[CategoryCommittee]):
    def __init__(self) -> None:
        super().__init__(CategoryCommittee)

    async def find_by_category_name(self, category_name: str) -> CategoryCommittee | None:
        return await CategoryCommittee.find_one(
            CategoryCommittee.category_name == category_name
        )

    async def upsert(
        self,
        category_name: str,
        assignment_mode: str = "define_user",
        committee_lead: CommitteePerson | None = None,
        committee_members: list[CommitteePerson] | None = None,
        reassign_authority: list[CommitteePerson] | None = None,
    ) -> CategoryCommittee:
        existing = await self.find_by_category_name(category_name)
        if existing:
            existing.assignment_mode = assignment_mode
            existing.committee_lead = committee_lead
            existing.committee_members = committee_members or []
            existing.reassign_authority = reassign_authority or []
            await existing.save()
            return existing
        doc = CategoryCommittee(
            category_name=category_name,
            assignment_mode=assignment_mode,
            committee_lead=committee_lead,
            committee_members=committee_members or [],
            reassign_authority=reassign_authority or [],
        )
        await doc.insert()
        return doc

    async def delete_by_category_name(self, category_name: str) -> None:
        existing = await self.find_by_category_name(category_name)
        if existing:
            await existing.delete()
