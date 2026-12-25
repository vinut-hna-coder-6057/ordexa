from uuid import uuid4

from fastapi import APIRouter

from app.auth import create_access_token
from app.auth import DatabaseSession
from app.models import Cart, User, UserProfile
from app.schemas.user import EvaluationTokenRequest, EvaluationTokenResponse


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


@router.post("/token", response_model=EvaluationTokenResponse)
def create_evaluation_token(request: EvaluationTokenRequest, db: DatabaseSession):
    user = User(
        email=f"eval-{uuid4()}@ordexa.invalid",
        is_evaluation=True,
        profile=UserProfile(
            full_name="Evaluation User",
            delivery_address="",
            city=request.city.strip(),
            dietary_preference=request.diet,
            allergens=request.allergens,
            default_order_budget=request.budget,
        ),
        cart=Cart(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return EvaluationTokenResponse(token=create_access_token(user.id))
