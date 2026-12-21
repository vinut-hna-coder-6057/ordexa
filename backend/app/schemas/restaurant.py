from pydantic import BaseModel, Field
from app.schemas.dish import DishResponse

class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float = Field(ge=0, le=5)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class RestaurantListResponse(BaseModel):
    restaurants: list[RestaurantResponse]
    total: int


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantResponse
    dishes: list["DishResponse"]
    total_dishes: int