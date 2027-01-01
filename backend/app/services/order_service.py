from datetime import datetime, timedelta, timezone
from decimal import Decimal
from secrets import token_urlsafe

from sqlalchemy.orm import selectinload

from app.data.loader import load_dishes, load_restaurants
from app.models import (
    Cart,
    CartItem,
    Order,
    OrderItem,
    PendingCancellationConfirmation,
    PendingOrderConfirmation,
    UserProfile,
)
from app.config import (
    cancellation_confirmation_ttl_seconds,
    order_simulator_authorized,
)
from app.services import cart_service
from app.services.approval_service import approval_fingerprint, profile_snapshot
from app.services.eta_service import estimate_delivery_eta, estimate_to_dict, resolve_destination
from app.services.order_policy import PolicyViolation, validate_dish_for_profile


CONFIRMATION_EXPIRY_SECONDS = 300
BIG_ORDER_THRESHOLD = Decimal("2000")
DELIVERY_FEE = Decimal("0.00")
ORDER_STATUS_TRANSITIONS = {
    "placed": "accepted",
    "accepted": "preparing",
    "preparing": "out_for_delivery",
    "out_for_delivery": "delivered",
}
CANCELLABLE_ORDER_STATUSES = {"placed", "accepted"}


def _money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _cart_and_restaurant(db, user_id):
    cart = cart_service.get_cart(db, user_id)
    if not cart["items"]:
        raise ValueError("Your cart is empty")
    restaurant_ids = {item["restaurant_id"] for item in cart["items"]}
    if len(restaurant_ids) != 1:
        raise ValueError("All items in an order must belong to one restaurant")
    restaurant_id = next(iter(restaurant_ids))
    restaurant = next(
        (item for item in load_restaurants() if item["id"] == restaurant_id),
        None,
    )
    if restaurant is None:
        raise LookupError("Restaurant not found")
    if not restaurant["is_open"]:
        raise ValueError("Restaurant is currently closed")
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None:
        raise LookupError("User profile not found")
    dish_catalog = {dish["id"]: dish for dish in load_dishes()}
    for item in cart["items"]:
        dish = dish_catalog.get(item["dish_id"])
        if dish is None:
            raise LookupError("A dish in your cart is no longer available")
        validate_dish_for_profile(dish, profile)
    return cart, restaurant, profile


def _cart_snapshot(cart, restaurant):
    return {
        "restaurant_id": restaurant["id"],
        "items": sorted(
            [
                {
                    "dish_id": item["dish_id"],
                    "quantity": item["quantity"],
                    "unit_price": str(_money(item["unit_price"])),
                }
                for item in cart["items"]
            ],
            key=lambda item: item["dish_id"],
        ),
    }


def _item_response(item):
    value = item.get if isinstance(item, dict) else lambda key: getattr(item, key)
    return {
        "dish_id": value("dish_id"),
        "dish_name": value("dish_name"),
        "restaurant_id": value("restaurant_id"),
        "restaurant_name": value("restaurant_name"),
        "quantity": value("quantity"),
        "unit_price": float(value("unit_price")),
        "subtotal": float(value("subtotal")),
    }


def _order_response(order):
    return {
        "order_id": order.order_id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "delivery_address": order.delivery_address,
        "restaurant_name": order.restaurant_name,
        "items": [_item_response(item) for item in order.items],
        "item_count": order.item_count,
        "subtotal": float(order.subtotal),
        "delivery_fee": float(order.delivery_fee),
        "total": float(order.total),
        "created_at": order.created_at.isoformat(),
        "prep_minutes": order.prep_minutes,
        "travel_minutes": order.travel_minutes,
        "eta_minutes": order.eta_minutes,
        "distance_km": float(order.distance_km) if order.distance_km is not None else None,
        "eta_available": order.eta_minutes is not None,
        "eta_unavailable_reason": order.eta_unavailable_reason,
    }


def list_orders(db, user_id):
    orders = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [_order_response(order) for order in orders]


def preview_order(
    db,
    user_id,
    delivery_address,
    delivery_latitude=None,
    delivery_longitude=None,
):
    if not delivery_address or not delivery_address.strip():
        raise ValueError("Delivery address is required")
    cart, restaurant, profile = _cart_and_restaurant(db, user_id)
    # Items from a single restaurant can be prepared concurrently. Estimate
    # the kitchen portion using the longest item's prep time, not their sum.
    dishes_by_id = {item["id"]: item for item in load_dishes()}
    prep_minutes = max(
        (int(dishes_by_id[item["dish_id"]]["prep_minutes"]) for item in cart["items"]),
        default=0,
    )
    destination = resolve_destination(
        delivery_address, delivery_latitude, delivery_longitude
    )
    eta = estimate_delivery_eta(
        prep_minutes=prep_minutes,
        restaurant_latitude=restaurant.get("lat"),
        restaurant_longitude=restaurant.get("lng"),
        destination=destination,
    )
    eta_fields = estimate_to_dict(eta)
    subtotal = _money(cart["total"])
    delivery_fee = DELIVERY_FEE
    total = subtotal + delivery_fee
    trusted_profile = profile_snapshot(profile)
    budget_limit = _money(trusted_profile["default_order_budget"])
    confirmation_id = token_urlsafe(32)
    items = [_item_response(item) for item in cart["items"]]
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=CONFIRMATION_EXPIRY_SECONDS)
    pending = PendingOrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user_id,
        cart_snapshot=_cart_snapshot(cart, restaurant),
        delivery_address=delivery_address.strip(),
        restaurant_name=restaurant["name"],
        items_snapshot=items,
        item_count=cart["item_count"],
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        prep_minutes=eta.prep_minutes,
        travel_minutes=eta.travel_minutes,
        eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        eta_unavailable_reason=eta.eta_unavailable_reason,
        expires_at=expires_at,
        profile_snapshot=trusted_profile,
    )
    db.add(pending)
    db.commit()
    return {
        "confirmation_id": confirmation_id,
        "expires_in_seconds": CONFIRMATION_EXPIRY_SECONDS,
        "delivery_address": pending.delivery_address,
        "restaurant_name": pending.restaurant_name,
        "items": items,
        "item_count": pending.item_count,
        "subtotal": float(subtotal),
        "delivery_fee": float(delivery_fee),
        "total": float(total),
        "requires_big_order_ack": total > BIG_ORDER_THRESHOLD,
        "budget_limit": float(budget_limit),
        "over_budget": total > budget_limit,
        "requires_budget_ack": total > budget_limit,
        **eta_fields,
    }


def _get_pending(db, user_id, confirmation_id):
    pending = (
        db.query(PendingOrderConfirmation)
        .filter(
            PendingOrderConfirmation.confirmation_id == confirmation_id,
            PendingOrderConfirmation.user_id == user_id,
        )
        .first()
    )
    if pending is None:
        raise LookupError("Invalid or already used confirmation ID")

    expires_at = pending.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        db.delete(pending)
        db.commit()
        raise ValueError("Order confirmation has expired")
    return pending


def _validate_pending_snapshot(db, user_id, pending):
    if pending.profile_snapshot is None:
        raise ValueError("This preview predates secure approval. Create a fresh preview.")
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None:
        raise LookupError("User profile not found")
    if profile_snapshot(profile) != pending.profile_snapshot:
        raise ValueError("Your profile preferences or budget changed. Create a fresh preview.")
    cart, restaurant, profile = _cart_and_restaurant(db, user_id)
    if _cart_snapshot(cart, restaurant) != pending.cart_snapshot:
        raise ValueError("Your cart has changed. Please preview your order again.")
    current_items = sorted(
        [_item_response(item) for item in cart["items"]], key=lambda item: item["dish_id"]
    )
    saved_items = sorted(pending.items_snapshot, key=lambda item: item["dish_id"])
    if current_items != saved_items or restaurant["name"] != pending.restaurant_name:
        raise ValueError("Menu prices or details changed. Create a fresh preview.")
    if _money(cart["total"]) + _money(pending.delivery_fee) != _money(pending.total):
        raise ValueError("The order total changed. Create a fresh preview.")
    return cart, restaurant, profile


def approve_order(db, user_id, confirmation_id):
    pending = _get_pending(db, user_id, confirmation_id)
    _validate_pending_snapshot(db, user_id, pending)
    pending.approved_at = datetime.now(timezone.utc)
    pending.approval_fingerprint = approval_fingerprint(pending)
    pending.budget_acknowledged_at = None
    pending.budget_acknowledged_total = None
    pending.large_order_acknowledged_at = None
    pending.large_order_acknowledged_total = None
    db.commit()
    budget = _money(pending.profile_snapshot["default_order_budget"])
    return {
        "confirmation_id": pending.confirmation_id,
        "approved": True,
        "requires_budget_ack": pending.total > budget,
        "requires_large_order_ack": pending.total > BIG_ORDER_THRESHOLD,
        "total": float(pending.total),
    }


def acknowledge_order(db, user_id, confirmation_id, acknowledgement_type, acknowledged_total):
    pending = _get_pending(db, user_id, confirmation_id)
    _validate_pending_snapshot(db, user_id, pending)
    if pending.approved_at is None or pending.approval_fingerprint != approval_fingerprint(pending):
        raise ValueError("Approve this exact preview before acknowledging it.")
    if _money(acknowledged_total) != _money(pending.total):
        raise ValueError("Acknowledged total does not match this order preview.")
    if acknowledgement_type == "budget":
        if pending.total <= _money(pending.profile_snapshot["default_order_budget"]):
            raise ValueError("This preview does not exceed your configured budget.")
        pending.budget_acknowledged_at = datetime.now(timezone.utc)
        pending.budget_acknowledged_total = _money(pending.total)
    elif acknowledgement_type == "large_order":
        if pending.total <= BIG_ORDER_THRESHOLD:
            raise ValueError("The separate acknowledgement is only required above â‚¹2,000.")
        pending.large_order_acknowledged_at = datetime.now(timezone.utc)
        pending.large_order_acknowledged_total = _money(pending.total)
    else:
        raise ValueError("Unsupported order acknowledgement.")
    db.commit()
    return {
        "confirmation_id": pending.confirmation_id,
        "acknowledgement_type": acknowledgement_type,
        "acknowledged_total": float(pending.total),
        "recorded": True,
    }


def place_order(db, user_id, confirmation_id):
    pending = _get_pending(db, user_id, confirmation_id)
    cart, restaurant, profile = _validate_pending_snapshot(db, user_id, pending)
    if _cart_snapshot(cart, restaurant) != pending.cart_snapshot:
        raise ValueError("Your cart has changed. Please preview your order again.")
    if pending.approved_at is None or pending.approval_fingerprint != approval_fingerprint(pending):
        raise ValueError("This preview has not been explicitly approved by you.")
    if pending.total > _money(profile.default_order_budget) and (
        pending.budget_acknowledged_at is None
        or pending.budget_acknowledged_total != _money(pending.total)
    ):
        raise ValueError("A separate acknowledgement of the exact over-budget total is required.")
    if pending.total > BIG_ORDER_THRESHOLD and (
        pending.large_order_acknowledged_at is None
        or pending.large_order_acknowledged_total != _money(pending.total)
    ):
        raise ValueError("A separate acknowledgement of the exact total above â‚¹2,000 is required.")

    order = Order(
        order_id="ORD-" + token_urlsafe(12),
        user_id=user_id,
        confirmation_id=pending.confirmation_id,
        status="placed",
        delivery_address=pending.delivery_address,
        restaurant_name=pending.restaurant_name,
        item_count=pending.item_count,
        subtotal=pending.subtotal,
        delivery_fee=pending.delivery_fee,
        total=pending.total,
        prep_minutes=pending.prep_minutes,
        travel_minutes=pending.travel_minutes,
        eta_minutes=pending.eta_minutes,
        distance_km=pending.distance_km,
        eta_unavailable_reason=pending.eta_unavailable_reason,
    )
    for item in pending.items_snapshot:
        order.items.append(OrderItem(**item))

    db.add(order)
    db.delete(pending)
    cart_record = db.query(Cart).filter(Cart.user_id == user_id).first()
    if cart_record is not None:
        db.query(CartItem).filter(CartItem.cart_id == cart_record.id).delete(synchronize_session=False)
    db.commit()
    db.refresh(order)
    return _order_response(order)


def get_order(db, user_id, order_id):
    order = db.query(Order).filter(Order.order_id == order_id, Order.user_id == user_id).first()
    if order is None:
        raise LookupError("Order not found")
    return _order_response(order)


def cancel_order(db, user_id, order_id):
    raise ValueError(
        "Direct cancellation is disabled. Preview and confirm the cancellation."
    )


def preview_cancellation(db, user_id, order_id):
    order = db.query(Order).filter(Order.order_id == order_id, Order.user_id == user_id).first()
    if order is None:
        raise LookupError("Order not found")
    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise ValueError("This order can no longer be cancelled")

    ttl = cancellation_confirmation_ttl_seconds()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl)
    confirmation_id = token_urlsafe(32)
    snapshot = {
        "status": order.status,
        "restaurant_name": order.restaurant_name,
        "items": [
            {
                "dish_name": item.dish_name,
                "quantity": item.quantity,
            }
            for item in order.items
        ],
        "item_count": order.item_count,
    }
    pending = PendingCancellationConfirmation(
        confirmation_id=confirmation_id,
        user_id=user_id,
        order_id=order_id,
        order_status=order.status,
        order_snapshot=snapshot,
        created_at=now,
        expires_at=expires_at,
    )
    db.add(pending)
    db.commit()
    return {
        "order_id": order.order_id,
        "restaurant_name": order.restaurant_name,
        "items": snapshot["items"],
        "item_count": order.item_count,
        "status": order.status,
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "expires_in_seconds": ttl,
        "cancellation_available": True,
        "message": "Review the cancellation preview before confirming.",
    }


def confirm_cancellation(db, user_id, order_id, confirmation_id):
    pending = (
        db.query(PendingCancellationConfirmation)
        .with_for_update()
        .filter(
            PendingCancellationConfirmation.confirmation_id == confirmation_id,
            PendingCancellationConfirmation.user_id == user_id,
            PendingCancellationConfirmation.order_id == order_id,
        )
        .first()
    )
    if pending is None:
        raise LookupError("Invalid cancellation confirmation")
    if pending.consumed_at is not None:
        raise ValueError("This cancellation confirmation has already been used")

    expires_at = pending.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) >= expires_at:
        raise ValueError("Cancellation confirmation has expired")

    order = (
        db.query(Order)
        .with_for_update()
        .filter(Order.order_id == order_id, Order.user_id == user_id)
        .first()
    )
    if order is None:
        raise LookupError("Order not found")
    if order.status != pending.order_status:
        raise ValueError("The order status changed after the cancellation preview")
    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise ValueError("This order can no longer be cancelled")

    from sqlalchemy import update

    consumed_at = datetime.now(timezone.utc)
    consumed = db.execute(
        update(PendingCancellationConfirmation)
        .where(
            PendingCancellationConfirmation.confirmation_id == confirmation_id,
            PendingCancellationConfirmation.consumed_at.is_(None),
        )
        .values(consumed_at=consumed_at)
    )
    if consumed.rowcount != 1:
        db.rollback()
        raise ValueError("This cancellation confirmation has already been used")

    order.status = "cancelled"
    db.commit()
    return {
        "order_id": order.order_id,
        "status": "cancelled",
        "message": "Order cancelled successfully",
    }


def advance_order_status(db, user_id, order_id):
    """Advance an owned order for an explicitly authorized demo user only."""
    if not order_simulator_authorized(user_id):
        raise PermissionError("Order simulator is not enabled for this account")

    order = db.query(Order).filter(
        Order.order_id == order_id,
        Order.user_id == user_id,
    ).first()
    if order is None:
        raise LookupError("Order not found")
    next_status = ORDER_STATUS_TRANSITIONS.get(order.status)
    if next_status is None:
        raise ValueError("This order cannot advance to another status")

    if next_status == "accepted":
        restaurant_ids = {item.restaurant_id for item in order.items}
        restaurants = {item["id"]: item for item in load_restaurants()}
        if not restaurant_ids or any(
            restaurant_id not in restaurants or not restaurants[restaurant_id]["is_open"]
            for restaurant_id in restaurant_ids
        ):
            raise ValueError("A closed or unavailable restaurant cannot accept this order")

    order.status = next_status
    db.commit()
    db.refresh(order)
    return _order_response(order)
