
from sqlalchemy import func

from app.data.loader import load_restaurants, load_dishes
from app.models import Restaurant


def search_restaurants(
    db,
    city=None,
    cuisine=None,
    is_open=None,
    min_rating=None,
    max_price_band=None,
    limit=20,
    offset=0,
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(func.lower(Restaurant.city) == city.strip().lower())

    if cuisine:
        query = query.filter(func.lower(Restaurant.cuisine) == cuisine.strip().lower())

    if is_open is not None:
        query = query.filter(Restaurant.is_open == is_open)

    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)

    if max_price_band is not None:
        query = query.filter(Restaurant.price_band <= max_price_band)

    total = query.count()
    restaurants = (
        query.order_by(Restaurant.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "page": offset // limit + 1,
        "total_pages": (total + limit - 1) // limit,
        "results": [
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "description": restaurant.description,
                "lat": restaurant.lat,
                "lng": restaurant.lng,
                "rating": restaurant.rating,
                "open_hours": restaurant.open_hours,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
            }
            for restaurant in restaurants
        ],
    }


def get_restaurant_by_id(restaurant_id):
    for restaurant in load_restaurants():
        if restaurant["id"] == restaurant_id:
            return restaurant

    return None


def get_restaurant_menu(restaurant_id):
    return [
        dish
        for dish in load_dishes()
        if dish["restaurant_id"] == restaurant_id
    ]
