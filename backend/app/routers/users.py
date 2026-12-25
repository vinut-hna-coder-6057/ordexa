from fastapi import APIRouter

from app.auth import CurrentUser, DatabaseSession
from app.schemas.user import ProfileUpdate, UserProfileData
from app.services.approval_service import invalidate_user_approvals


router = APIRouter(prefix="/api/v1/users", tags=["Users"])


def _profile(user) -> UserProfileData:
    return UserProfileData(
        id=user.id,
        full_name=user.profile.full_name,
        email=user.email,
        phone_number=user.profile.phone_number,
        delivery_address=user.profile.delivery_address,
        city=user.profile.city,
        dietary_preference=user.profile.dietary_preference,
        allergens=user.profile.allergens,
        default_order_budget=user.profile.default_order_budget,
    )


@router.get("/me", response_model=UserProfileData)
def get_profile(user: CurrentUser):
    return _profile(user)


@router.patch("/me", response_model=UserProfileData)
def update_profile(request: ProfileUpdate, user: CurrentUser, db: DatabaseSession):
    changes = request.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(user.profile, key, value)
    if changes:
        invalidate_user_approvals(db, user.id)
    db.commit()
    db.refresh(user.profile)
    return _profile(user)
