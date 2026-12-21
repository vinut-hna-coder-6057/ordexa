from pydantic import BaseModel, Field


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str = Field(pattern="^(veg|egg|nonveg)$")
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    price: float = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


class DishListResponse(BaseModel):
    dishes: list[DishResponse]
    total: int