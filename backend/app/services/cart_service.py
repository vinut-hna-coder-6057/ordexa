from app.data.loader import load_dishes, load_restaurants


# Temporary single-user cart storage.
# This data will be lost when the server restarts.
_cart_items = {}


def _get_dish_and_restaurant(dish_id):
    dishes = load_dishes()
    restaurants = load_restaurants()

    dish = next(
        (item for item in dishes if item["id"] == dish_id),
        None
    )

    if dish is None:
        raise LookupError("Dish not found")

    restaurant = next(
        (
            item for item in restaurants
            if item["id"] == dish["restaurant_id"]
        ),
        None
    )

    if restaurant is None:
        raise LookupError("Restaurant not found")

    if not restaurant["is_open"]:
        raise ValueError("This restaurant is currently closed")

    return dish, restaurant


def get_cart():
    cart_items = []
    total = 0.0

    dishes = load_dishes()
    restaurants = load_restaurants()

    dishes_by_id = {
        dish["id"]: dish
        for dish in dishes
    }

    restaurants_by_id = {
        restaurant["id"]: restaurant
        for restaurant in restaurants
    }

    for dish_id, quantity in _cart_items.items():
        dish = dishes_by_id.get(dish_id)

        if dish is None:
            continue

        restaurant = restaurants_by_id.get(dish["restaurant_id"])

        if restaurant is None:
            continue

        unit_price = float(dish["price"])
        subtotal = unit_price * quantity

        cart_items.append({
            "dish_id": dish["id"],
            "dish_name": dish["name"],
            "restaurant_id": restaurant["id"],
            "restaurant_name": restaurant["name"],
            "quantity": quantity,
            "unit_price": unit_price,
            "subtotal": subtotal,
            "veg_type": dish["veg_type"]
        })

        total += subtotal

    return {
        "items": cart_items,
        "item_count": sum(_cart_items.values()),
        "total": round(total, 2)
    }


def add_item(dish_id, quantity):
    dish, restaurant = _get_dish_and_restaurant(dish_id)

    current_quantity = _cart_items.get(dish_id, 0)
    new_quantity = current_quantity + quantity

    if new_quantity > 20:
        raise ValueError("Maximum quantity for a dish is 20")

    _cart_items[dish_id] = new_quantity

    return get_cart()


def update_item(dish_id, quantity):
    if dish_id not in _cart_items:
        raise LookupError("Dish is not in the cart")

    _get_dish_and_restaurant(dish_id)

    _cart_items[dish_id] = quantity

    return get_cart()


def remove_item(dish_id):
    if dish_id not in _cart_items:
        raise LookupError("Dish is not in the cart")

    del _cart_items[dish_id]

    return get_cart()


def clear_cart():
    _cart_items.clear()

    return get_cart()