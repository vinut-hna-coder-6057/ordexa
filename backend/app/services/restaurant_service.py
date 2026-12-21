
from app.data.loader import load_restaurants, load_dishes


def search_restaurants(
    city=None,
    cuisine=None,
    is_open=None,
    min_rating=None
):
    restaurants = load_restaurants()
    matching_restaurants = []

    for restaurant in restaurants:
        if city and restaurant["city"].lower() != city.lower():
            continue

        if cuisine and restaurant["cuisine"].lower() != cuisine.lower():
            continue

        if is_open is not None and restaurant["is_open"] != is_open:
            continue

        if min_rating is not None and restaurant["rating"] < min_rating:
            continue

        matching_restaurants.append(restaurant)

    return matching_restaurants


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
