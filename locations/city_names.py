"""Keep city names and their common spellings under one English display name."""

import unicodedata


def _lookup_key(value: str) -> str:
    folded = unicodedata.normalize('NFKD', value.casefold())
    without_accents = ''.join(char for char in folded if not unicodedata.combining(char))
    return ''.join(char for char in without_accents if char.isalpha())


_ALIASES = {
    'Kyiv': ('Київ', 'Киев', 'Kiev', 'Kiyiv', 'Kyïv', 'Kyjiv', 'Kyyiv'),
    'Lviv': ('Львів', 'Львов', 'Lvov', 'Lwow'),
    'Odesa': ('Одеса', 'Одесса', 'Odessa'),
    'Tokyo': ('Токіо', 'Токио', 'Tokio'),
    'Osaka': ('Осака',),
    'London': ('Лондон',),
    'Paris': ('Париж',),
    'Rome': ('Рим', 'Римі'),
    'New York': ('Нью-Йорк', 'Нью Йорк', 'New-York'),
    'Berlin': ('Берлін', 'Берлин'),
    'Warsaw': ('Варшава',),
    'Prague': ('Прага',),
    'Vienna': ('Відень', 'Вена', 'Wien'),
    'Munich': ('Мюнхен', 'München', 'Munchen'),
    'Krakow': ('Краків', 'Краков', 'Cracow', 'Kraków'),
    'Kharkiv': ('Харків', 'Харьков', 'Kharkov'),
    'Dnipro': ('Дніпро', 'Днепр', 'Dnepr'),
    'Zaporizhzhia': ('Запоріжжя', 'Запорожье', 'Zaporozhye'),
}
CITY_ALIASES = {
    _lookup_key(spelling): english
    for english, spellings in _ALIASES.items()
    for spelling in (english, *spellings)
}


def known_city(value: str) -> str | None:
    """Return a verified spelling from the local city catalogue, if present."""
    return CITY_ALIASES.get(_lookup_key(value))

_CYRILLIC = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'h', 'ґ': 'g', 'д': 'd', 'е': 'e',
    'є': 'ie', 'ж': 'zh', 'з': 'z', 'и': 'y', 'і': 'i', 'ї': 'i',
    'й': 'i', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o',
    'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f',
    'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ь': '', 'ю': 'iu', 'я': 'ia', 'ы': 'y', 'э': 'e', 'ё': 'io', 'ъ': '',
}


def canonical_city(value: str) -> str:
    """Return a stable Latin city name; known exonyms use English spelling."""
    city = ' '.join((value or '').strip().split())
    if not city:
        return ''
    known = CITY_ALIASES.get(_lookup_key(city))
    if known:
        return known
    latin = ''.join(_CYRILLIC.get(char.casefold(), char) for char in city)
    latin = unicodedata.normalize('NFKD', latin)
    latin = ''.join(char for char in latin if not unicodedata.combining(char))
    return ' '.join(part[:1].upper() + part[1:].lower() for part in latin.split())


def matching_city_keys(model, city: str) -> list[str]:
    """Include historical spellings until old rows are naturally updated."""
    canonical = canonical_city(city).casefold()
    return [
        key for key in model.objects.order_by().values_list('city_key', flat=True).distinct()
        if canonical_city(key).casefold() == canonical
    ]
