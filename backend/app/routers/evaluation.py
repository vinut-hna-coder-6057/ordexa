from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError

from app.auth import create_access_token
from app.auth import DatabaseSession
from app.evaluation.token_rate_limit import (
    consume_evaluation_token_quota,
    rate_limit_settings,
)
from app.models import Cart, User, UserProfile
from app.schemas.user import EvaluationTokenRequest, EvaluationTokenResponse


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


@router.post("/token", response_model=EvaluationTokenResponse)
def create_evaluation_token(
    request: EvaluationTokenRequest,
    http_request: Request,
    db: DatabaseSession,
):
    try:
        limit, window_seconds = rate_limit_settings()
        client_key = http_request.client.host if http_request.client else "unknown"
        allowed = consume_evaluation_token_quota(
            db,
            client_key,
            limit=limit,
            window_seconds=window_seconds,
        )
    except (SQLAlchemyError, RuntimeError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="Evaluation token issuance is temporarily unavailable.",
        ) from None
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many evaluation-token requests. Try again after the rate-limit window.",
            headers={"Retry-After": str(window_seconds)},
        )

    user = User(
        email=f"eval-{uuid4()}@ordexa.invalid",
        is_evaluation=True,
        profile=UserProfile(
            full_name="Evaluation User",
            # Evaluation identities need a clearly synthetic, complete address
            # so checkout preview and acknowledgement behavior can be observed.
            delivery_address=f"1 Evaluation Test Street, {request.city}",
            city=request.city,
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
