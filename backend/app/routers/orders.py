
from fastapi import APIRouter, HTTPException, status

from app.schemas.order import (
    OrderPreviewRequest,
    OrderPlaceRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderCancelResponse,
)

from app.services import order_service

router = APIRouter(
    prefix="/api/v1/orders",
    tags=["Orders"]
)


@router.post(
    "/preview",
    response_model=OrderPreviewResponse
)
def preview_order(request: OrderPreviewRequest):
    try:
        return order_service.preview_order(
            request.delivery_address
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED
)
def place_order(request: OrderPlaceRequest):
    try:
        return order_service.place_order(
            request.confirmation_id,
            request.big_order_ack
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/{order_id}",
    response_model=OrderResponse
)
def get_order(order_id: str):
    try:
        return order_service.get_order(order_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/{order_id}/cancel",
    response_model=OrderCancelResponse
)
def cancel_order(order_id: str):
    try:
        return order_service.cancel_order(order_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
