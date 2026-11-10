"""Distance and location-precision helpers.

The design stores a quest's fuzzy area in PostGIS and measures distance against
it. This build has no PostGIS extension, so the fuzzy centre is derived from the
stored coordinate by rounding and distance is computed in Python. Both are
deliberate approximations, documented where they differ from the contract.
"""

import math
from decimal import Decimal

EARTH_RADIUS_KM = 6371.0088

# Rounding to 3 decimal places puts the true point inside a cell of roughly
# 111 m by 111 m, so the maximum error from the reported centre is ~79 m on a
# diagonal. The radius below is the stated uncertainty, with margin.
FUZZY_DECIMAL_PLACES = 3
FUZZY_RADIUS_M = 150


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Great-circle distance in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def fuzzy_center(
    latitude: Decimal,
    longitude: Decimal,
) -> tuple[Decimal, Decimal]:
    """The area centre shown to everyone who is not a participant.

    Deterministic, so the same quest always reports the same area: a value that
    changed per read could be averaged back to the precise point.
    """
    quantum = Decimal(1).scaleb(-FUZZY_DECIMAL_PLACES)
    return (
        latitude.quantize(quantum),
        longitude.quantize(quantum),
    )
