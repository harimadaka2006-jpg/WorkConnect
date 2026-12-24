
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from pydantic import ValidationError

from app.schemas import (
    UserUpdateRequest,
    ProfileUpdateRequest,
    ProfileResponse,
    ProfileCompletenessResponse,
    SkillCreateRequest,
    SkillUpdateRequest,
    SkillResponse,
    UserSkillCreateRequest,
    UserSkillUpdateRequest,
    UserSkillResponse,
    SkillListResponse,
)


# ========================================
# Account update tests
# ========================================


# Test 1

def test_user_name_update():

    request = UserUpdateRequest(
        full_name="  Ravi   Kumar  "
    )

    assert request.full_name == "Ravi Kumar"


# Test 2

def test_user_phone_normalization():

    request = UserUpdateRequest(
        phone="9876543210"
    )

    assert request.phone == "+919876543210"


# Test 3

@pytest.mark.parametrize(
    "phone",
    ["12345", "987654321", "+91987654321", "+12025550123"],
)
def test_user_invalid_phone_rejected(phone):

    with pytest.raises(ValidationError):

        UserUpdateRequest(phone=phone)


# Test 4

def test_user_phone_can_be_removed():

    request = UserUpdateRequest(
        phone=None
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {"phone": None}


# Test 5

def test_null_user_name_rejected():

    with pytest.raises(ValidationError):

        UserUpdateRequest(
            full_name=None
        )


# Test 6

def test_user_admin_update_rejected():

    with pytest.raises(ValidationError):

        UserUpdateRequest(is_admin=True)


# Test 7

def test_user_email_update_rejected():

    with pytest.raises(ValidationError):

        UserUpdateRequest(
            email="another@example.com"
        )


# ========================================
# Profile update tests
# ========================================


# Test 8

def test_valid_profile_update():

    request = ProfileUpdateRequest(
        bio="Experienced agricultural worker",
        city="Amaravati",
        state="Andhra Pradesh",
        experience_years=Decimal("3.50"),
        preferred_language="te",
        is_available_for_work=True,
    )

    assert request.city == "Amaravati"

    assert request.experience_years == (
        Decimal("3.50")
    )

    assert request.preferred_language == "te"


# Test 9

def test_profile_partial_update():

    request = ProfileUpdateRequest(
        is_available_for_work=False
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "is_available_for_work": False
    }


# Test 10

def test_profile_empty_update():

    request = ProfileUpdateRequest()

    assert request.model_dump(
        exclude_unset=True
    ) == {}


# Test 11

def test_profile_text_normalization():

    request = ProfileUpdateRequest(
        city="  Amaravati  ",
        bio="   ",
    )

    assert request.city == "Amaravati"

    assert request.bio is None


# Test 12

def test_negative_experience_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            experience_years=-1
        )


# Test 13

def test_excessive_experience_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            experience_years=81
        )


# Test 14

def test_valid_language_normalization():

    request = ProfileUpdateRequest(
        preferred_language=" TE "
    )

    assert request.preferred_language == "te"


# Test 15

def test_unsupported_language_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            preferred_language="unknown"
        )


# Test 16

def test_null_language_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            preferred_language=None
        )


# Test 17

def test_valid_coordinates():

    request = ProfileUpdateRequest(
        latitude=Decimal("16.506200"),
        longitude=Decimal("80.648000"),
    )

    assert request.latitude == (
        Decimal("16.506200")
    )

    assert request.longitude == (
        Decimal("80.648000")
    )


# Test 18

def test_invalid_latitude_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            latitude=91,
            longitude=80,
        )


# Test 19

def test_invalid_longitude_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            latitude=16,
            longitude=181,
        )


# Test 20

def test_missing_coordinate_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            latitude=16
        )


# Test 21

def test_mixed_null_coordinates_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            latitude=None,
            longitude=80,
        )


# Test 22

def test_clear_coordinates():

    request = ProfileUpdateRequest(
        latitude=None,
        longitude=None,
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "latitude": None,
        "longitude": None,
    }


# Test 23

def test_null_country_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            country=None
        )


# Test 24

def test_valid_profile_image_url():

    url = "https://example.com/profile.jpg"

    request = ProfileUpdateRequest(
        profile_image_url=url
    )

    assert request.profile_image_url == url


# Test 25

def test_invalid_profile_image_url():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            profile_image_url="invalid-url"
        )


# Test 26

def test_profile_user_id_injection_rejected():

    with pytest.raises(ValidationError):

        ProfileUpdateRequest(
            user_id=100
        )


# ========================================
# Skill tests
# ========================================


# Test 27

def test_skill_creation():

    request = SkillCreateRequest(
        name="Paddy Harvesting",
        category="Agriculture",
    )

    assert request.name == "Paddy Harvesting"

    assert request.category == "Agriculture"


# Test 28


def test_skill_name_normalization():

    request = SkillCreateRequest(
        name="  Paddy   Harvesting  ",
        category="  Agriculture  ",
    )

    assert request.name == "Paddy Harvesting"

    assert request.category == "Agriculture"

# Test 29

def test_empty_skill_name_rejected():

    with pytest.raises(ValidationError):

        SkillCreateRequest(
            name="   ",
            category="Agriculture",
        )


# Test 30

def test_skill_partial_update():

    request = SkillUpdateRequest(
        category="Construction"
    )

    assert request.model_dump(
        exclude_unset=True
    ) == {
        "category": "Construction"
    }


# Test 31

def test_null_skill_name_rejected():

    with pytest.raises(ValidationError):

        SkillUpdateRequest(name=None)


# Test 32

def test_user_skill_creation():

    request = UserSkillCreateRequest(
        skill_id=1,
        experience_years=Decimal("2.50"),
    )

    assert request.skill_id == 1

    assert request.experience_years == (
        Decimal("2.50")
    )


# Test 33

def test_user_skill_default_experience():

    request = UserSkillCreateRequest(
        skill_id=1
    )

    assert request.experience_years == (
        Decimal("0.00")
    )


# Test 34

def test_invalid_skill_id_rejected():

    with pytest.raises(ValidationError):

        UserSkillCreateRequest(
            skill_id=0
        )


# Test 35

def test_negative_skill_experience_rejected():

    with pytest.raises(ValidationError):

        UserSkillCreateRequest(
            skill_id=1,
            experience_years=-1,
        )


# Test 36

def test_update_skill_experience():

    request = UserSkillUpdateRequest(
        experience_years=Decimal("5.00")
    )

    assert request.experience_years == (
        Decimal("5.00")
    )


# Test 37

def test_user_skill_owner_injection_rejected():

    with pytest.raises(ValidationError):

        UserSkillCreateRequest(
            skill_id=1,
            user_id=100,
        )


# ========================================
# Response schema tests
# ========================================

def sample_skill():

    now = datetime.now(timezone.utc)

    return SkillResponse(
        id=1,
        name="Paddy Harvesting",
        category="Agriculture",
        created_at=now,
        updated_at=now,
    )


# Test 38

def test_profile_response():

    now = datetime.now(timezone.utc)

    profile = SimpleNamespace(
        id=1,
        user_id=10,
        bio="Agricultural worker",
        location="Amaravati",
        city="Amaravati",
        state="Andhra Pradesh",
        country="India",
        latitude=None,
        longitude=None,
        preferred_language="te",
        experience_years=Decimal("3.00"),
        is_available_for_work=True,
        profile_image_url=None,
        created_at=now,
        updated_at=now,
    )

    response = ProfileResponse.model_validate(
        profile
    )

    assert response.user_id == 10

    assert response.preferred_language == "te"


# Test 39

def test_profile_completeness_response():

    response = ProfileCompletenessResponse(
        completeness_percentage=75,
        completed_fields=[
            "bio",
            "city",
            "skills",
        ],
        missing_fields=["experience"],
        is_complete=False,
    )

    assert response.completeness_percentage == 75

    assert response.is_complete is False


# Test 40

def test_invalid_completeness_rejected():

    with pytest.raises(ValidationError):

        ProfileCompletenessResponse(
            completeness_percentage=101,
            completed_fields=[],
            missing_fields=[],
            is_complete=True,
        )


# Test 41

def test_nested_user_skill_response():

    now = datetime.now(timezone.utc)

    response = UserSkillResponse(
        user_id=10,
        skill_id=1,
        experience_years=Decimal("3.00"),
        skill=sample_skill(),
        created_at=now,
        updated_at=now,
    )

    assert response.skill.name == (
        "Paddy Harvesting"
    )

    assert response.skill.id == (
        response.skill_id
    )


# Test 42

def test_skill_list_response():

    response = SkillListResponse(
        items=[sample_skill()],
        total=1,
        page=1,
        page_size=20,
    )

    assert response.total == 1

    assert len(response.items) == 1


# Test 43

def test_invalid_page_size_rejected():

    with pytest.raises(ValidationError):

        SkillListResponse(
            items=[],
            total=0,
            page=1,
            page_size=101,
        )


# ========================================
# Additional skill validation tests
# ========================================


# Test 44

def test_skill_missing_category_rejected():

    with pytest.raises(ValidationError):

        SkillCreateRequest(
            name="Paddy Harvesting",
        )


# Test 45

def test_skill_null_category_rejected():

    with pytest.raises(ValidationError):

        SkillCreateRequest(
            name="Paddy Harvesting",
            category=None,
        )


# Test 46

def test_skill_blank_category_rejected():

    with pytest.raises(ValidationError):

        SkillCreateRequest(
            name="Paddy Harvesting",
            category="   ",
        )


# Test 47

def test_skill_update_null_category_rejected():

    with pytest.raises(ValidationError):

        SkillUpdateRequest(
            category=None
        )


# Test 48

def test_skill_name_maximum_length():

    request = SkillCreateRequest(
        name="x" * 150,
        category="Agriculture",
    )

    assert len(request.name) == 150


# Test 49

def test_skill_name_above_maximum_rejected():

    with pytest.raises(ValidationError):

        SkillCreateRequest(
            name="x" * 151,
            category="Agriculture",
        )
