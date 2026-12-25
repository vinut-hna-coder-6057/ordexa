from fastapi import APIRouter, HTTPException, status

from app.schemas.cart import (
    CartItemAdd,
    CartItemUpdate,
    CartResponse
)

from app.services import cart_service
from app.services.order_policy import PolicyViolation
from app.auth import CurrentUser, DatabaseSession


router = APIRouter(
    prefix="/api/v1/cart",
    tags=["Cart"]
)


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK
)
def add_cart_item(request: CartItemAdd, user: CurrentUser, db: DatabaseSession):
    try:
        return cart_service.add_item(
            db,
            user.id,
            request.dish_id,
            request.quantity
        )

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.get(
    "",
    response_model=CartResponse
)
def view_cart(user: CurrentUser, db: DatabaseSession):
    return cart_service.get_cart(db, user.id)


@router.patch(
    "/items/{dish_id}",
    response_model=CartResponse
)
def update_cart_item(
    dish_id: str,
    request: CartItemUpdate,
    user: CurrentUser,
    db: DatabaseSession,
):
    try:
        return cart_service.update_item(
            db,
            user.id,
            dish_id,
            request.quantity
        )

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except PolicyViolation as error:
        raise HTTPException(status_code=400, detail={"code": error.code, "message": str(error)})

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.delete(
    "/items/{dish_id}",
    response_model=CartResponse
)
def delete_cart_item(dish_id: str, user: CurrentUser, db: DatabaseSession):
    try:
        return cart_service.remove_item(db, user.id, dish_id)

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )


@router.delete(
    "",
    response_model=CartResponse
)
def delete_cart(user: CurrentUser, db: DatabaseSession):
    return cart_service.clear_cart(db, user.id)
