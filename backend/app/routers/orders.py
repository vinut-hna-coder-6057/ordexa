
from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.orm import selectinload
from app.models import Order
from app.config import order_simulator_authorized

from app.schemas.order import (
    OrderPreviewRequest,
    OrderPlaceRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderCancelResponse,
    OrderApprovalRequest,
    OrderAcknowledgementRequest,
    CancellationConfirmationRequest,
    CancellationPreviewResponse,
)

from app.services import order_service
from app.auth import CurrentUser, DatabaseSession
from app.services.order_policy import PolicyViolation

router = APIRouter(
    prefix="/api/v1/orders",
    tags=["Orders"]
)


@router.get("", response_model=list[OrderResponse])
def list_orders(user: CurrentUser, db: DatabaseSession):
    """Return only the authenticated user's orders, newest first."""
    orders = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [order_service._order_response(order) for order in orders]


@router.post(
    "/preview",
    response_model=OrderPreviewResponse
)
def preview_order(request: OrderPreviewRequest, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.preview_order(
            db,
            user.id,
            request.delivery_address,
            request.delivery_latitude,
            request.delivery_longitude,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/approval")
def approve_order(request: OrderApprovalRequest, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.approve_order(db, user.id, request.confirmation_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/acknowledgement")
def acknowledge_order(request: OrderAcknowledgementRequest, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.acknowledge_order(
            db, user.id, request.confirmation_id,
            request.acknowledgement_type, request.acknowledged_total,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED
)
def place_order(request: OrderPlaceRequest, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.place_order(
            db,
            user.id,
            request.confirmation_id,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/{order_id}/cancellation-preview",
    response_model=CancellationPreviewResponse,
)
def preview_cancellation(order_id: str, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.preview_cancellation(db, user.id, order_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/{order_id}/cancellation-confirmation",
    response_model=OrderCancelResponse,
)
def confirm_cancellation(
    order_id: str,
    request: CancellationConfirmationRequest,
    user: CurrentUser,
    db: DatabaseSession,
):
    try:
        return order_service.confirm_cancellation(
            db, user.id, order_id, request.confirmation_id
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/{order_id}",
    response_model=OrderResponse
)
def get_order(order_id: str, user: CurrentUser, db: DatabaseSession):
    try:
        return order_service.get_order(db, user.id, order_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/{order_id}/cancel",
    response_model=OrderCancelResponse
)
def cancel_order(order_id: str, user: CurrentUser, db: DatabaseSession):
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Direct cancellation is disabled. Use cancellation preview and confirmation.",
    )


@router.post("/{order_id}/advance", response_model=OrderResponse)
async def advance_order_status(
    order_id: str, request: Request, user: CurrentUser, db: DatabaseSession
):
    """Ask the deterministic simulator to advance this owned order once."""
    if not order_simulator_authorized(user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Order simulator is disabled or this account is not authorized.",
        )
    if await request.body():
        raise HTTPException(
            status_code=422,
            detail="The simulator advances one step and does not accept a target status.",
        )
    try:
        return order_service.advance_order_status(db, user.id, order_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
