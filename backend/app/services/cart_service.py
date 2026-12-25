from decimal import Decimal

from app.data.loader import load_dishes, load_restaurants
from app.models import Cart, CartItem, UserProfile
from app.services.approval_service import invalidate_user_approvals
from app.services.order_policy import validate_dish_for_profile


def _dish_catalog():
    return {dish["id"]: dish for dish in load_dishes()}


def _restaurant_catalog():
    return {restaurant["id"]: restaurant for restaurant in load_restaurants()}


def _get_dish_and_restaurant(db, user_id, dish_id):
    dish = _dish_catalog().get(dish_id)
    if dish is None:
        raise LookupError("Dish not found")
    restaurant = _restaurant_catalog().get(dish["restaurant_id"])
    if restaurant is None:
        raise LookupError("Restaurant not found")
    if not restaurant["is_open"]:
        raise ValueError("This restaurant is currently closed")
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None:
        raise LookupError("User profile not found")
    validate_dish_for_profile(dish, profile)
    return dish, restaurant


def _get_cart(db, user_id, create=False):
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()
    if cart is None and create:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def get_cart(db, user_id):
    cart = _get_cart(db, user_id)
    if cart is None:
        return {"items": [], "item_count": 0, "total": 0.0}
    db.expire(cart, ["items"])

    dishes = _dish_catalog()
    restaurants = _restaurant_catalog()
    result = []
    total = Decimal("0.00")
    for item in cart.items:
        dish = dishes.get(item.dish_id)
        if dish is None:
            continue
        restaurant = restaurants.get(dish["restaurant_id"])
        if restaurant is None:
            continue
        unit_price = Decimal(str(dish["price"])).quantize(Decimal("0.01"))
        subtotal = unit_price * item.quantity
        result.append({
            "dish_id": item.dish_id,
            "dish_name": dish["name"],
            "restaurant_id": restaurant["id"],
            "restaurant_name": restaurant["name"],
            "quantity": item.quantity,
            "unit_price": float(unit_price),
            "subtotal": float(subtotal),
            "veg_type": dish["veg_type"],
        })
        total += subtotal

    return {
        "items": result,
        "item_count": sum(item["quantity"] for item in result),
        "total": float(total.quantize(Decimal("0.01"))),
    }


def add_item(db, user_id, dish_id, quantity):
    _get_dish_and_restaurant(db, user_id, dish_id)
    cart = _get_cart(db, user_id, create=True)
    item = next((entry for entry in cart.items if entry.dish_id == dish_id), None)
    new_quantity = (item.quantity if item else 0) + quantity
    if new_quantity > 20:
        raise ValueError("Maximum quantity for a dish is 20")
    if item is None:
        cart.items.append(CartItem(dish_id=dish_id, quantity=quantity))
    else:
        item.quantity = new_quantity
    invalidate_user_approvals(db, user_id)
    db.commit()
    return get_cart(db, user_id)


def update_item(db, user_id, dish_id, quantity):
    cart = _get_cart(db, user_id)
    item = next((entry for entry in cart.items if entry.dish_id == dish_id), None) if cart else None
    if item is None:
        raise LookupError("Dish is not in the cart")
    _get_dish_and_restaurant(db, user_id, dish_id)
    item.quantity = quantity
    invalidate_user_approvals(db, user_id)
    db.commit()
    return get_cart(db, user_id)


def remove_item(db, user_id, dish_id):
    cart = _get_cart(db, user_id)
    item = next((entry for entry in cart.items if entry.dish_id == dish_id), None) if cart else None
    if item is None:
        raise LookupError("Dish is not in the cart")
    db.delete(item)
    invalidate_user_approvals(db, user_id)
    db.commit()
    return get_cart(db, user_id)


def clear_cart(db, user_id):
    cart = _get_cart(db, user_id)
    if cart is not None:
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete(synchronize_session=False)
        invalidate_user_approvals(db, user_id)
        db.commit()
    return get_cart(db, user_id)
