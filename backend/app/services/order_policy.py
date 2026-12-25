"""Commerce-owned dietary and allergen policy helpers.

Catalog policy: an explicit empty allergen list means the catalog declares no
known allergens. A missing, null, non-list, or malformed value means allergen
status is unknown and the dish cannot be added, previewed, approved, or placed.
"""
from decimal import Decimal
import re


class PolicyViolation(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def allergen_key(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
    return {
        "peanuts": "peanut",
        "eggs": "egg",
        "tree_nuts": "tree_nut",
    }.get(normalized, normalized)


def normalized_profile_snapshot(profile) -> dict:
    allergens = profile.allergens
    if not isinstance(allergens, list) or any(
        not isinstance(value, str) or not value.strip() or not allergen_key(value)
        for value in allergens
    ):
        raise PolicyViolation(
            "profile_allergen_data_invalid",
            "Your allergy preferences could not be verified. Update your profile before ordering.",
        )
    diet = profile.dietary_preference
    if diet not in {"veg", "nonveg", "eggetarian", "jain"}:
        raise PolicyViolation(
            "profile_diet_data_invalid",
            "Your dietary preference could not be verified. Update your profile before ordering.",
        )
    try:
        budget = Decimal(str(profile.default_order_budget)).quantize(Decimal("0.01"))
    except Exception as error:
        raise PolicyViolation(
            "profile_budget_invalid", "Your order budget could not be verified. Update your profile."
        ) from error
    return {
        "dietary_preference": diet,
        "allergens": sorted({allergen_key(value) for value in allergens}),
        "default_order_budget": str(budget),
        "city": (profile.city or "").strip().casefold(),
        "delivery_address": (profile.delivery_address or "").strip(),
    }


def validate_dish_for_profile(dish: dict, profile) -> None:
    snapshot = normalized_profile_snapshot(profile)
    veg_type = dish.get("veg_type")
    if veg_type not in {"veg", "egg", "nonveg"}:
        raise PolicyViolation(
            "dish_diet_data_invalid",
            "This dish’s dietary information is unavailable, so it cannot be added safely.",
        )

    diet = snapshot["dietary_preference"]
    allowed = {
        "veg": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
        "jain": {"veg"},
    }[diet]
    if veg_type not in allowed:
        raise PolicyViolation(
            "dietary_restriction", "This dish does not match your dietary preference."
        )
    if diet == "jain" and dish.get("jain_friendly") is not True:
        raise PolicyViolation(
            "dietary_restriction", "This dish is not marked Jain-friendly."
        )

    dish_allergens = dish.get("allergens")
    if not isinstance(dish_allergens, list) or any(
        not isinstance(value, str) or not value.strip() or not allergen_key(value)
        for value in dish_allergens
    ):
        raise PolicyViolation(
            "dish_allergen_data_invalid",
            "This dish’s allergen information is unavailable, so it cannot be added safely.",
        )
    blocked = set(snapshot["allergens"])
    if blocked.intersection(allergen_key(value) for value in dish_allergens):
        raise PolicyViolation(
            "allergen_restriction", "This dish conflicts with an allergy in your profile."
        )
