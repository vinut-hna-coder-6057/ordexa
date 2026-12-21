
from app.data.loader import load_dishes, load_restaurants


def search_dishes(
    city=None,
    veg_type=None,
    max_price=None,
    jain_friendly=None,
    spice_level=None,
    exclude_allergens=None
):
    dishes = load_dishes()
    restaurants = load_restaurants()

    restaurant_lookup = {
        restaurant["id"]: restaurant
        for restaurant in restaurants
    }

    matching_dishes = []

    for dish in dishes:
        restaurant = restaurant_lookup.get(dish["restaurant_id"])

        if restaurant is None:
            continue

        if city and restaurant["city"].lower() != city.lower():
            continue

        if veg_type and dish["veg_type"] != veg_type:
            continue

        if max_price is not None and dish["price"] > max_price:
            continue

        if jain_friendly is not None:
            if dish["jain_friendly"] != jain_friendly:
                continue

        if spice_level is not None and dish["spice_level"] != spice_level:
            continue

        dish_allergens = set(dish["allergens"] or [])
        blocked_allergens = set(exclude_allergens or [])

        if dish_allergens.intersection(blocked_allergens):
            continue

        matching_dishes.append({
            **dish,
            "restaurant_name": restaurant["name"],
            "city": restaurant["city"]
        })

    return matching_dishes


def get_dish_by_id(dish_id):
    for dish in load_dishes():
        if dish["id"] == dish_id:
            return dish

    return None
