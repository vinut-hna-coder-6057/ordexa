from pydantic import BaseModel, Field
from typing import Optional


class OrderPreviewRequest(BaseModel):
    delivery_address: str = Field(min_length=5, max_length=300)


class OrderPlaceRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)
    big_order_ack: bool = False


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: float
    subtotal: float


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_in_seconds: int
    delivery_address: str
    restaurant_name: str
    items: list[OrderItemResponse]
    item_count: int
    subtotal: float
    delivery_fee: float
    total: float
    requires_big_order_ack: bool


class OrderResponse(BaseModel):
    order_id: str
    confirmation_id: str
    status: str
    delivery_address: str
    restaurant_name: str
    items: list[OrderItemResponse]
    item_count: int
    subtotal: float
    delivery_fee: float
    total: float
    created_at: str


class OrderCancelResponse(BaseModel):
    order_id: str
    status: str
    message: str