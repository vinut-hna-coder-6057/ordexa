from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.auth import DatabaseSession, create_access_token, hash_password, verify_password
from app.models import Cart, User, UserProfile
from app.schemas.user import AuthResponse, LoginRequest, RegisterRequest, UserProfileData


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _safe_profile(user: User) -> UserProfileData:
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


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest, db: DatabaseSession):
    try:
        if db.query(User).filter(User.email == request.email).first():
            raise HTTPException(status_code=409, detail="Email is already registered")

        user = User(email=request.email, password_hash=hash_password(request.password))
        user.profile = UserProfile(
            full_name=request.full_name,
            phone_number=request.phone_number,
            delivery_address=request.delivery_address,
            city=request.city,
            dietary_preference=request.dietary_preference,
            allergens=request.allergens,
            default_order_budget=request.default_order_budget,
        )
        user.cart = Cart()
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Registration is temporarily unavailable. Please try again.",
        ) from None
    return AuthResponse(access_token=create_access_token(user.id), user=_safe_profile(user))


@router.post("/login", response_model=AuthResponse)
def login(request: LoginRequest, db: DatabaseSession):
    user = db.query(User).filter(User.email == request.email).first()
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return AuthResponse(access_token=create_access_token(user.id), user=_safe_profile(user))
