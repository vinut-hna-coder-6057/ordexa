from uuid import uuid4

from app.auth import create_access_token
from app.models import Cart, User, UserProfile


def issue_evaluation_token(db, *, city, diet, allergens, budget):
    user = User(
        email=f"eval-{uuid4()}@ordexa.invalid",
        is_evaluation=True,
        profile=UserProfile(
            full_name="Evaluation User",
            # Keep evaluation identities complete so checkout behavior can be
            # exercised without inventing user-provided address information.
            delivery_address=f"1 Evaluation Test Street, {city}",
            city=city,
            dietary_preference=diet,
            allergens=allergens,
            default_order_budget=budget,
        ),
        cart=Cart(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return create_access_token(user.id)
