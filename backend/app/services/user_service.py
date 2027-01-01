from app.schemas.user import UserProfileData
from app.services.approval_service import invalidate_user_approvals


def profile_response(user) -> UserProfileData:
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


def update_profile(db, user, changes):
    for key, value in changes.items():
        setattr(user.profile, key, value)
    if changes:
        invalidate_user_approvals(db, user.id)
    db.commit()
    db.refresh(user.profile)
    return profile_response(user)
