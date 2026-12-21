
from fastapi import APIRouter, HTTPException, Query

from app.services.dish_service import (
    search_dishes,
    get_dish_by_id
)

router = APIRouter(
    prefix="/api/v1/dishes",
    tags=["Dishes"]
)


@router.get("")
def list_dishes(
    city: str | None = None,
    veg_type: str | None = Query(
        default=None,
        pattern="^(veg|egg|nonveg)$"
    ),
    max_price: float | None = Query(default=None, ge=0),
    jain_friendly: bool | None = None,
    spice_level: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: list[str] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):
    dishes = search_dishes(
        city=city,
        veg_type=veg_type,
        max_price=max_price,
        jain_friendly=jain_friendly,
        spice_level=spice_level,
        exclude_allergens=exclude_allergens
    )

    return {
        "total": len(dishes),
        "limit": limit,
        "offset": offset,
        "results": dishes[offset:offset + limit]
    }


@router.get("/{dish_id}")
def dish_details(dish_id: str):
    dish = get_dish_by_id(dish_id)

    if dish is None:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    return dish
