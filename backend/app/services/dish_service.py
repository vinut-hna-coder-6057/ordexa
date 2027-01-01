
from app.data.loader import load_dishes, load_restaurants
from app.services.order_policy import allergen_key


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

        dish_allergens = dish.get("allergens")
        if not isinstance(dish_allergens, list) or any(
            not isinstance(value, str) or not value.strip() or not allergen_key(value)
            for value in dish_allergens
        ):
            # Unknown catalog allergy data must never be presented as safe.
            continue
        blocked_allergens = {
            allergen_key(value)
            for value in (exclude_allergens or [])
            if isinstance(value, str) and value.strip() and allergen_key(value)
        }

        if {allergen_key(value) for value in dish_allergens}.intersection(blocked_allergens):
            continue

        matching_dishes.append({
            **dish,
            "restaurant_name": restaurant["name"],
            "city": restaurant["city"]
        })

    return matching_dishes


def search_dishes_page(
    *,
    city=None,
    veg_type=None,
    max_price=None,
    jain_friendly=None,
    spice_level=None,
    exclude_allergens=None,
    limit=20,
    offset=0,
):
    dishes = search_dishes(
        city=city,
        veg_type=veg_type,
        max_price=max_price,
        jain_friendly=jain_friendly,
        spice_level=spice_level,
        exclude_allergens=exclude_allergens,
    )
    return {
        "total": len(dishes),
        "limit": limit,
        "offset": offset,
        "results": dishes[offset:offset + limit],
    }


def get_dish_by_id(dish_id):
    for dish in load_dishes():
        if dish["id"] == dish_id:
            return dish

    return None
