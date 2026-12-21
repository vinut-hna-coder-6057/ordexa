from pydantic import BaseModel, Field


class CartItemAdd(BaseModel):
    dish_id: str = Field(min_length=1)
    quantity: int = Field(default=1, gt=0, le=20)


class CartItemUpdate(BaseModel):
    quantity: int = Field(gt=0, le=20)


class CartItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: float
    subtotal: float
    veg_type: str


class CartResponse(BaseModel):
    items: list[CartItemResponse]
    item_count: int
    total: float