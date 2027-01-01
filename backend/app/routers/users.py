from fastapi import APIRouter

from app.auth import CurrentUser, DatabaseSession
from app.schemas.user import ProfileUpdate, UserProfileData
from app.services import user_service


router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get("/me", response_model=UserProfileData)
def get_profile(user: CurrentUser):
    return user_service.profile_response(user)


@router.patch("/me", response_model=UserProfileData)
def update_profile(request: ProfileUpdate, user: CurrentUser, db: DatabaseSession):
    changes = request.model_dump(exclude_unset=True)
    return user_service.update_profile(db, user, changes)
