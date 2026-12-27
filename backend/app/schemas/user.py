import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


DietPreference = Literal["veg", "nonveg", "jain", "eggetarian"]


def _normalize_email(value: str) -> str:
    normalized = value.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise ValueError("A valid email address is required")
    return normalized


def _validate_allergens(values: list[str]) -> list[str]:
    cleaned = []
    for value in values:
        item = value.strip().casefold()
        if not item or len(item) > 50 or not re.fullmatch(r"[a-z0-9][a-z0-9 _-]*", item):
            raise ValueError("Each allergen must be a short, plain-text label")
        if item not in cleaned:
            cleaned.append(item)
    if len(cleaned) > 50:
        raise ValueError("No more than 50 allergens may be specified")
    return cleaned


class UserProfileData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone_number: str | None
    delivery_address: str
    city: str
    dietary_preference: DietPreference
    allergens: list[str]
    default_order_budget: Decimal


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(
        min_length=8,
        max_length=128,
        description="At least 8 characters with lowercase, uppercase, and numeric characters.",
    )
    phone_number: str | None = Field(default=None, max_length=30)
    delivery_address: str = Field(min_length=5, max_length=300)
    city: str = Field(min_length=2, max_length=100)
    dietary_preference: DietPreference = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=50)
    default_order_budget: Decimal = Field(default=Decimal("500.00"), gt=0, le=Decimal("1000000"))

    @field_validator("full_name", "delivery_address", "city", mode="before")
    @classmethod
    def normalize_nonblank_strings(cls, value: str, info):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError(f"{info.field_name.replace('_', ' ').capitalize()} is required")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("phone_number", mode="before")
    @classmethod
    def normalize_phone_number(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
            raise ValueError("Password must contain lowercase, uppercase, and numeric characters")
        return value

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        return _validate_allergens(values)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone_number: str | None = Field(default=None, max_length=30)
    delivery_address: str | None = Field(default=None, min_length=5, max_length=300)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    dietary_preference: DietPreference | None = None
    allergens: list[str] | None = Field(default=None, max_length=50)
    default_order_budget: Decimal | None = Field(default=None, gt=0, le=Decimal("1000000"))

    @field_validator("full_name", "delivery_address", "city", mode="before")
    @classmethod
    def normalize_required_strings(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("This field cannot be null")
        return value.strip() if isinstance(value, str) else value

    @field_validator("dietary_preference", "allergens", "default_order_budget", mode="before")
    @classmethod
    def reject_null_for_required_values(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value

    @field_validator("phone_number", mode="before")
    @classmethod
    def normalize_phone_number(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str] | None) -> list[str] | None:
        return _validate_allergens(values) if values is not None else None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileData


class EvaluationTokenRequest(BaseModel):
    diet: DietPreference
    allergens: list[str] = Field(default_factory=list, max_length=50)
    city: str = Field(min_length=2, max_length=100)
    budget: Decimal = Field(gt=0, le=Decimal("1000000"))

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        city = value.strip()
        if not city:
            raise ValueError("City must not be blank")
        return city

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        return _validate_allergens(values)


class EvaluationTokenResponse(BaseModel):
    token: str
