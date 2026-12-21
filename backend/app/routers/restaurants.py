
from fastapi import APIRouter, HTTPException, Query

from app.services.restaurant_service import (
    search_restaurants,
    get_restaurant_by_id,
    get_restaurant_menu
)

router = APIRouter(
    prefix="/api/v1/restaurants",
    tags=["Restaurants"]
)


@router.get("")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    is_open: bool | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):
    restaurants = search_restaurants(
        city=city,
        cuisine=cuisine,
        is_open=is_open,
        min_rating=min_rating
    )

    return {
        "total": len(restaurants),
        "limit": limit,
        "offset": offset,
        "results": restaurants[offset:offset + limit]
    }


@router.get("/{restaurant_id}")
def restaurant_details(restaurant_id: str):
    restaurant = get_restaurant_by_id(restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    return restaurant


@router.get("/{restaurant_id}/menu")
def restaurant_menu(restaurant_id: str):
    restaurant = get_restaurant_by_id(restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant["name"],
        "total": len(get_restaurant_menu(restaurant_id)),
        "dishes": get_restaurant_menu(restaurant_id)
    }
