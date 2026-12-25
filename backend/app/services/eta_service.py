"""Deterministic, non-live delivery ETA estimates for the competition dataset."""

from dataclasses import asdict, dataclass
from math import asin, ceil, cos, radians, sin, sqrt
import os


# Straight-line distance is expanded to approximate road travel. This is a
# documented planning estimate, not live navigation or a routing-provider ETA.
ROAD_DISTANCE_FACTOR = float(os.getenv("ORDEXA_ETA_ROAD_DISTANCE_FACTOR", "1.35"))
AVERAGE_TRAVEL_SPEED_KMH = float(os.getenv("ORDEXA_ETA_AVERAGE_SPEED_KMH", "20.0"))
EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class DestinationResolution:
    latitude: float | None
    longitude: float | None
    available: bool
    reason: str | None = None


@dataclass(frozen=True)
class DeliveryEstimate:
    prep_minutes: int | None
    travel_minutes: int | None
    eta_minutes: int | None
    distance_km: float | None
    eta_available: bool
    eta_unavailable_reason: str | None


def resolve_destination(
    delivery_address: str,
    latitude: float | None = None,
    longitude: float | None = None,
) -> DestinationResolution:
    """Accept explicit coordinates; never geocode or infer from free text."""
    if latitude is None and longitude is None:
        return DestinationResolution(
            None,
            None,
            False,
            "Destination coordinates were not provided; free-text addresses are not geocoded.",
        )
    if latitude is None or longitude is None:
        return DestinationResolution(
            None, None, False, "Both destination latitude and longitude are required."
        )
    try:
        lat = float(latitude)
        lng = float(longitude)
    except (TypeError, ValueError):
        return DestinationResolution(None, None, False, "Destination coordinates are invalid.")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return DestinationResolution(None, None, False, "Destination coordinates are out of range.")
    if not delivery_address.strip():
        return DestinationResolution(None, None, False, "A delivery address is required.")
    return DestinationResolution(lat, lng, True)


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    delta_lat = radians(lat2 - lat1)
    delta_lng = radians(lng2 - lng1)
    value = (
        sin(delta_lat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(delta_lng / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(min(1.0, value)))


def estimate_delivery_eta(
    *,
    prep_minutes: int,
    restaurant_latitude: float | None,
    restaurant_longitude: float | None,
    destination: DestinationResolution,
) -> DeliveryEstimate:
    if prep_minutes < 0:
        raise ValueError("Preparation time cannot be negative")
    if not destination.available:
        return DeliveryEstimate(
            prep_minutes, None, None, None, False, destination.reason
        )
    if restaurant_latitude is None or restaurant_longitude is None:
        return DeliveryEstimate(
            prep_minutes,
            None,
            None,
            None,
            False,
            "Restaurant coordinates are unavailable.",
        )
    try:
        restaurant_latitude = float(restaurant_latitude)
        restaurant_longitude = float(restaurant_longitude)
    except (TypeError, ValueError):
        return DeliveryEstimate(
            prep_minutes, None, None, None, False, "Restaurant coordinates are invalid."
        )
    if not (-90 <= restaurant_latitude <= 90 and -180 <= restaurant_longitude <= 180):
        return DeliveryEstimate(
            prep_minutes, None, None, None, False, "Restaurant coordinates are out of range."
        )
    if ROAD_DISTANCE_FACTOR < 1 or AVERAGE_TRAVEL_SPEED_KMH <= 0:
        raise RuntimeError("ETA estimator configuration is invalid")

    straight_line_km = _haversine_km(
        restaurant_latitude,
        restaurant_longitude,
        destination.latitude,
        destination.longitude,
    )
    estimated_road_km = straight_line_km * ROAD_DISTANCE_FACTOR
    travel_minutes = ceil(estimated_road_km / AVERAGE_TRAVEL_SPEED_KMH * 60)
    return DeliveryEstimate(
        prep_minutes=prep_minutes,
        travel_minutes=travel_minutes,
        eta_minutes=prep_minutes + travel_minutes,
        distance_km=round(estimated_road_km, 2),
        eta_available=True,
        eta_unavailable_reason=None,
    )


def estimate_to_dict(estimate: DeliveryEstimate) -> dict:
    return asdict(estimate)
