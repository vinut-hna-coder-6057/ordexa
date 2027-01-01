from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError

from app.auth import DatabaseSession
from app.evaluation.token_rate_limit import (
    consume_evaluation_token_quota,
    rate_limit_settings,
)
from app.schemas.user import EvaluationTokenRequest, EvaluationTokenResponse
from app.services.evaluation_service import issue_evaluation_token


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

    token = issue_evaluation_token(
        db,
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget,
    )
    return EvaluationTokenResponse(token=token)
