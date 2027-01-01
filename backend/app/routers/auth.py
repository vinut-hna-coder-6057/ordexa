from fastapi import APIRouter, HTTPException, status

from app.auth import DatabaseSession
from app.schemas.user import AuthResponse, LoginRequest, RegisterRequest
from app.services import auth_service, user_service


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest, db: DatabaseSession):
    try:
        user, access_token = auth_service.register_user(
            db,
            email=request.email,
            password=request.password,
            full_name=request.full_name,
            phone_number=request.phone_number,
            delivery_address=request.delivery_address,
            city=request.city,
            dietary_preference=request.dietary_preference,
            allergens=request.allergens,
            default_order_budget=request.default_order_budget,
        )
    except auth_service.EmailAlreadyRegistered:
        raise HTTPException(status_code=409, detail="Email is already registered") from None
    except auth_service.RegistrationUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Registration is temporarily unavailable. Please try again.",
        ) from None
    return AuthResponse(
        access_token=access_token,
        user=user_service.profile_response(user),
    )


@router.post("/login", response_model=AuthResponse)
def login(request: LoginRequest, db: DatabaseSession):
    try:
        user, access_token = auth_service.login_user(
            db,
            email=request.email,
            password=request.password,
        )
    except auth_service.InvalidCredentials:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return AuthResponse(
        access_token=access_token,
        user=user_service.profile_response(user),
    )
