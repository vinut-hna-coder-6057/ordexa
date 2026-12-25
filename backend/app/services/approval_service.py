"""Server-side preview approval and invalidation helpers."""
from datetime import datetime, timezone
from hashlib import sha256
import json

from app.services.order_policy import normalized_profile_snapshot


def profile_snapshot(user) -> dict:
    return normalized_profile_snapshot(getattr(user, "profile", user))


def approval_fingerprint(pending) -> str:
    value = {
        "confirmation_id": pending.confirmation_id,
        "user_id": pending.user_id,
        "cart_snapshot": pending.cart_snapshot,
        "profile_snapshot": pending.profile_snapshot,
        "delivery_address": pending.delivery_address,
        "restaurant_name": pending.restaurant_name,
        "items_snapshot": pending.items_snapshot,
        "subtotal": str(pending.subtotal),
        "delivery_fee": str(pending.delivery_fee),
        "total": str(pending.total),
    }
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return sha256(encoded).hexdigest()


def clear_approval(pending) -> None:
    pending.approved_at = None
    pending.approval_fingerprint = None
    pending.budget_acknowledged_at = None
    pending.budget_acknowledged_total = None
    pending.large_order_acknowledged_at = None
    pending.large_order_acknowledged_total = None


def invalidate_user_approvals(db, user_id: str) -> None:
    from app.models import PendingOrderConfirmation

    for pending in db.query(PendingOrderConfirmation).filter(
        PendingOrderConfirmation.user_id == user_id
    ):
        clear_approval(pending)


def now_utc():
    return datetime.now(timezone.utc)
