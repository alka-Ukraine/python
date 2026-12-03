import hashlib
import json
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache

from .city_names import _lookup_key, canonical_city, known_city


class GeocodingBusy(Exception):
    pass


class GeocodingUnavailable(Exception):
    pass


class InvalidCity(Exception):
    pass


def resolve_city(value):
    """Accept only exact settlement names, never a fuzzy geocoder result."""
    city = ' '.join((value or '').strip().split())
    if not city or len(city) > 100 or any(char.isdigit() or not (char.isalpha() or char in " -'’.") for char in city):
        raise InvalidCity('Вкажіть назву міста літерами, без цифр і символів.')
    if len(_lookup_key(city)) < 2:
        raise InvalidCity('Вкажіть повну назву міста.')

    known = known_city(city)
    if known:
        return known

    cache_key = 'travely:city:' + hashlib.sha256(city.casefold().encode('utf-8')).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        if cached:
            return cached
        raise InvalidCity('Такого міста не знайдено. Перевірте написання назви.')

    if not cache.add('travely:geocode:request', True, timeout=1):
        raise GeocodingBusy

    params = urlencode({'q': city, 'format': 'jsonv2', 'limit': 10, 'featureType': 'city', 'addressdetails': 1, 'namedetails': 1})
    request = Request(
        f'{settings.GEOCODING_URL}?{params}',
        headers={'User-Agent': settings.GEOCODING_USER_AGENT, 'Accept': 'application/json', 'Accept-Language': 'uk,en'},
    )
    try:
        with urlopen(request, timeout=8) as response:
            results = json.load(response)
    except (URLError, TimeoutError, ValueError, OSError) as error:
        raise GeocodingUnavailable from error
    if not isinstance(results, list):
        raise GeocodingUnavailable

    requested = _lookup_key(city)
    for item in results:
        if not isinstance(item, dict) or item.get('addresstype', item.get('type')) not in ('city', 'town', 'village', 'municipality'):
            continue
        names = item.get('namedetails') or {}
        if not isinstance(names, dict):
            names = {}
        spellings = [item.get('name'), str(item.get('display_name', '')).split(',')[0], *names.values()]
        if any(isinstance(name, str) and _lookup_key(name) == requested for name in spellings):
            resolved = canonical_city(names.get('name:en') or item.get('name') or city)
            cache.set(cache_key, resolved, timeout=7 * 24 * 60 * 60)
            return resolved

    cache.set(cache_key, '', timeout=24 * 60 * 60)
    raise InvalidCity('Такого міста не знайдено. Перевірте написання назви.')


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
