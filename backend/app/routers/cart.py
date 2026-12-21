from fastapi import APIRouter, HTTPException, status

from app.schemas.cart import (
    CartItemAdd,
    CartItemUpdate,
    CartResponse
)

from app.services import cart_service


router = APIRouter(
    prefix="/api/v1/cart",
    tags=["Cart"]
)


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK
)
def add_cart_item(request: CartItemAdd):
    try:
        return cart_service.add_item(
            request.dish_id,
            request.quantity
        )

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.get(
    "",
    response_model=CartResponse
)
def view_cart():
    return cart_service.get_cart()


@router.patch(
    "/items/{dish_id}",
    response_model=CartResponse
)
def update_cart_item(
    dish_id: str,
    request: CartItemUpdate
):
    try:
        return cart_service.update_item(
            dish_id,
            request.quantity
        )

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.delete(
    "/items/{dish_id}",
    response_model=CartResponse
)
def delete_cart_item(dish_id: str):
    try:
        return cart_service.remove_item(dish_id)

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )


@router.delete(
    "",
    response_model=CartResponse
)
def delete_cart():
    return cart_service.clear_cart()