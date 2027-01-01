from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field
from typing import Optional


class OrderPreviewRequest(BaseModel):
    delivery_address: str = Field(min_length=5, max_length=300)
    delivery_latitude: float | None = Field(default=None, ge=-90, le=90)
    delivery_longitude: float | None = Field(default=None, ge=-180, le=180)


class OrderPlaceRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)


class OrderApprovalRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)


class OrderAcknowledgementRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)
    acknowledgement_type: Literal["budget", "large_order"]
    acknowledged_total: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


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
    budget_limit: float
    over_budget: bool
    requires_budget_ack: bool
    prep_minutes: int | None
    travel_minutes: int | None
    eta_minutes: int | None
    distance_km: float | None
    eta_available: bool
    eta_unavailable_reason: str | None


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
    prep_minutes: int | None = None
    travel_minutes: int | None = None
    eta_minutes: int | None = None
    distance_km: float | None = None
    eta_available: bool = False
    eta_unavailable_reason: str | None = None


class OrderCancelResponse(BaseModel):
    order_id: str
    status: str
    message: str


class CancellationItemResponse(BaseModel):
    dish_name: str
    quantity: int


class CancellationPreviewResponse(BaseModel):
    order_id: str
    restaurant_name: str
    items: list[CancellationItemResponse]
    item_count: int
    status: str
    confirmation_id: str
    expires_at: str
    expires_in_seconds: int
    cancellation_available: bool
    message: str


class CancellationConfirmationRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)
