import hashlib
import json
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache


class GeocodingBusy(Exception):
    pass


class GeocodingUnavailable(Exception):
    pass


def search_address(address, city='', country=''):
    query = ', '.join(part for part in (address.strip(), city.strip(), country.strip()) if part)
    cache_key = 'travely:geocode:' + hashlib.sha256(query.casefold().encode('utf-8')).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    # The public Nominatim endpoint allows at most one request per second.
    if not cache.add('travely:geocode:request', True, timeout=1):
        raise GeocodingBusy

    params = urlencode({'q': query, 'format': 'jsonv2', 'limit': 5, 'addressdetails': 1})
    request = Request(
        f'{settings.GEOCODING_URL}?{params}',
        headers={'User-Agent': settings.GEOCODING_USER_AGENT, 'Accept': 'application/json', 'Accept-Language': 'uk'},
    )
    try:
        with urlopen(request, timeout=8) as response:
            results = json.load(response)
    except (URLError, TimeoutError, ValueError, OSError) as error:
        raise GeocodingUnavailable from error

    if not isinstance(results, list):
        raise GeocodingUnavailable

    places = []
    for item in results:
        if not isinstance(item, dict):
            continue
        try:
            latitude = float(item['lat'])
            longitude = float(item['lon'])
            label = str(item['display_name'])
        except (KeyError, TypeError, ValueError):
            continue
        if -90 <= latitude <= 90 and -180 <= longitude <= 180 and label:
            places.append({'label': label, 'lat': latitude, 'lng': longitude})
    cache.set(cache_key, places, timeout=7 * 24 * 60 * 60)
    return places
