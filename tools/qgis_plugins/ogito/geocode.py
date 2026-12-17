from functools import lru_cache
from math import isfinite

from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import GoogleV3, Nominatim, Photon


def coordinates(value, count, name):
    if not value:
        return None
    try:
        values = tuple(float(item) for item in value.split(","))
        if len(values) == count and all(
            isfinite(v) and abs(v) <= (90 if i % 2 == 0 else 180)
            for i, v in enumerate(values)
        ):
            return values
    except ValueError:
        pass
    raise ValueError(f"Invalid {name} coordinates.")


class Geocoder:
    def __init__(self, provider=None):
        self.provider = provider or Photon(user_agent="OGITO")
        self.lookup = RateLimiter(self.provider.geocode, min_delay_seconds=0.05,
                                  max_retries=0, swallow_exceptions=False)
        self.cached_search = lru_cache(maxsize=1000)(self._search)

    def search(self, request):
        address = request.parameter("ADDRESS").strip()
        if not address:
            raise ValueError("Missing mandatory 'address' parameter.")
        try:
            limit = int(request.parameter("LIMIT") or 5)
            if limit < 1:
                raise ValueError
        except ValueError:
            raise ValueError("'limit' must be a positive integer.")
        bbox = coordinates(request.parameter("BBOX"), 4, "bbox")
        proximity = coordinates(request.parameter("PROXIMITY"), 2, "proximity")
        raw = request.parameter("RAW").lower() == "true"
        return self.cached_search(address, limit, bbox, proximity, raw)

    def _search(self, address, limit, bbox, proximity, raw):
        bounds = (bbox[:2], bbox[2:]) if bbox else None
        options = dict(exactly_one=False, language="de", timeout=2)
        if isinstance(self.provider, GoogleV3):
            options.update(bounds=bounds)
        elif isinstance(self.provider, Nominatim):
            options.update(viewbox=bounds, bounded=bool(bounds), limit=limit,
                           addressdetails=True, geometry="geojson")
        else:
            options.update(bbox=bounds, location_bias=proximity, limit=limit)
        locations = self.lookup(address, **options) or []
        results = []
        for location in locations[:limit]:
            item = dict(label=location.address, latitude=location.latitude, longitude=location.longitude)
            if raw:
                item["raw"] = location.raw
            results.append(item)
        message = f"Found {len(results)} result(s)." if results else "No results found."
        return {"query": address, "results": results, "message": message}
