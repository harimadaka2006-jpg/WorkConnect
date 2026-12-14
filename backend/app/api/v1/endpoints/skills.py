
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import (
    SkillServiceDependency,
    SkillId,
)

from app.schemas import (
    SkillResponse,
    SkillListResponse,
)


router = APIRouter(
    prefix="/skills",
    tags=["Skills Catalogue"],
)


# ========================================
# Search and browse skills
# ========================================

@router.get(
    "",
    response_model=SkillListResponse,
    summary="Browse and search skills",
)
def list_skills(
    service: SkillServiceDependency,

    search: Annotated[
        str | None,
        Query(
            max_length=150,
            description="Search skill name or category",
        ),
    ] = None,

    category: Annotated[
        str | None,
        Query(
            max_length=100,
            description="Filter by skill category",
        ),
    ] = None,

    page: Annotated[
        int,
        Query(
            ge=1,
            le=1_000_000,
        ),
    ] = 1,

    page_size: Annotated[
        int,
        Query(
            ge=1,
            le=100,
        ),
    ] = 20,
):

    if category is not None:

        category = category.strip() or None

    return service.list_skills(
        search=search,
        category=category,
        page=page,
        page_size=page_size,
    )


# ========================================
# Get available categories
# ========================================

@router.get(
    "/categories",
    response_model=list[str],
    summary="List skill categories",
)
def list_skill_categories(
    service: SkillServiceDependency,
):

    return service.list_categories()


# ========================================
# Get skill details
# ========================================

@router.get(
    "/{skill_id}",
    response_model=SkillResponse,
    summary="Get skill details",
)
def get_skill(
    skill_id: SkillId,
    service: SkillServiceDependency,
):

    return service.get_skill(
        skill_id
    )
