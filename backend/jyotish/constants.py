"""Classical Parashari Jyotish reference constants & lookup tables (BPHS standard)."""

from __future__ import annotations

# 12 Rashis (0 = Mesha / Aries ... 11 = Meena / Pisces)
RASHIS = [
    {"index": 0, "sanskrit": "Mesha", "short": "Mesh", "english": "Aries", "lord": "Mars", "element": "Fire", "quality": "Movable", "gender": "Masculine", "symbol": "♈"},
    {"index": 1, "sanskrit": "Vrishabha", "short": "Vrish", "english": "Taurus", "lord": "Venus", "element": "Earth", "quality": "Fixed", "gender": "Feminine", "symbol": "♉"},
    {"index": 2, "sanskrit": "Mithuna", "short": "Mith", "english": "Gemini", "lord": "Mercury", "element": "Air", "quality": "Common", "gender": "Masculine", "symbol": "♊"},
    {"index": 3, "sanskrit": "Karka", "short": "Kark", "english": "Cancer", "lord": "Moon", "element": "Water", "quality": "Movable", "gender": "Feminine", "symbol": "♋"},
    {"index": 4, "sanskrit": "Simha", "short": "Simh", "english": "Leo", "lord": "Sun", "element": "Fire", "quality": "Fixed", "gender": "Masculine", "symbol": "♌"},
    {"index": 5, "sanskrit": "Kanya", "short": "Kany", "english": "Virgo", "lord": "Mercury", "element": "Earth", "quality": "Common", "gender": "Feminine", "symbol": "♍"},
    {"index": 6, "sanskrit": "Tula", "short": "Tula", "english": "Libra", "lord": "Venus", "element": "Air", "quality": "Movable", "gender": "Masculine", "symbol": "♎"},
    {"index": 7, "sanskrit": "Vrishchika", "short": "Vris", "english": "Scorpio", "lord": "Mars", "element": "Water", "quality": "Fixed", "gender": "Feminine", "symbol": "♏"},
    {"index": 8, "sanskrit": "Dhanu", "short": "Dhan", "english": "Sagittarius", "lord": "Jupiter", "element": "Fire", "quality": "Common", "gender": "Masculine", "symbol": "♐"},
    {"index": 9, "sanskrit": "Makara", "short": "Maka", "english": "Capricorn", "lord": "Saturn", "element": "Earth", "quality": "Movable", "gender": "Feminine", "symbol": "♑"},
    {"index": 10, "sanskrit": "Kumbha", "short": "Kumb", "english": "Aquarius", "lord": "Saturn", "element": "Air", "quality": "Fixed", "gender": "Masculine", "symbol": "♒"},
    {"index": 11, "sanskrit": "Meena", "short": "Meen", "english": "Pisces", "lord": "Jupiter", "element": "Water", "quality": "Common", "gender": "Feminine", "symbol": "♓"},
]

# 27 Nakshatras (span = 13°20' = 13.333333...°; 4 Padas each of 3°20')
NAKSHATRAS = [
    {"index": 0, "name": "Ashwini", "lord": "Ketu", "deity": "Ashwini Kumaras", "gana": "Deva"},
    {"index": 1, "name": "Bharani", "lord": "Venus", "deity": "Yama", "gana": "Manushya"},
    {"index": 2, "name": "Krittika", "lord": "Sun", "deity": "Agni", "gana": "Rakshasa"},
    {"index": 3, "name": "Rohini", "lord": "Moon", "deity": "Brahma", "gana": "Manushya"},
    {"index": 4, "name": "Mrigashira", "lord": "Mars", "deity": "Soma", "gana": "Deva"},
    {"index": 5, "name": "Ardra", "lord": "Rahu", "deity": "Rudra", "gana": "Manushya"},
    {"index": 6, "name": "Punarvasu", "lord": "Jupiter", "deity": "Aditi", "gana": "Deva"},
    {"index": 7, "name": "Pushya", "lord": "Saturn", "deity": "Brihaspati", "gana": "Deva"},
    {"index": 8, "name": "Ashlesha", "lord": "Mercury", "deity": "Sarpa", "gana": "Rakshasa"},
    {"index": 9, "name": "Magha", "lord": "Ketu", "deity": "Pitris", "gana": "Rakshasa"},
    {"index": 10, "name": "Purva Phalguni", "lord": "Venus", "deity": "Bhaga", "gana": "Manushya"},
    {"index": 11, "name": "Uttara Phalguni", "lord": "Sun", "deity": "Aryaman", "gana": "Manushya"},
    {"index": 12, "name": "Hasta", "lord": "Moon", "deity": "Savitar", "gana": "Deva"},
    {"index": 13, "name": "Chitra", "lord": "Mars", "deity": "Tvastar", "gana": "Rakshasa"},
    {"index": 14, "name": "Swati", "lord": "Rahu", "deity": "Vayu", "gana": "Deva"},
    {"index": 15, "name": "Vishakha", "lord": "Jupiter", "deity": "Indragni", "gana": "Rakshasa"},
    {"index": 16, "name": "Anuradha", "lord": "Saturn", "deity": "Mitra", "gana": "Deva"},
    {"index": 17, "name": "Jyeshtha", "lord": "Mercury", "deity": "Indra", "gana": "Rakshasa"},
    {"index": 18, "name": "Mula", "lord": "Ketu", "deity": "Nirriti", "gana": "Rakshasa"},
    {"index": 19, "name": "Purva Ashadha", "lord": "Venus", "deity": "Apas", "gana": "Manushya"},
    {"index": 20, "name": "Uttara Ashadha", "lord": "Sun", "deity": "Vishvedevas", "gana": "Manushya"},
    {"index": 21, "name": "Shravana", "lord": "Moon", "deity": "Vishnu", "gana": "Deva"},
    {"index": 22, "name": "Dhanishtha", "lord": "Mars", "deity": "Vasus", "gana": "Rakshasa"},
    {"index": 23, "name": "Shatabhisha", "lord": "Rahu", "deity": "Varuna", "gana": "Rakshasa"},
    {"index": 24, "name": "Purva Bhadrapada", "lord": "Jupiter", "deity": "Aja Ekapada", "gana": "Manushya"},
    {"index": 25, "name": "Uttara Bhadrapada", "lord": "Saturn", "deity": "Ahir Budhnya", "gana": "Manushya"},
    {"index": 26, "name": "Revati", "lord": "Mercury", "deity": "Pushan", "gana": "Deva"},
]

# Navagraha metadata
GRAHA_META = {
    "Lagna": {"sanskrit": "Lagna", "short_en": "Asc", "short_sa": "Lg", "symbol": "As", "is_planet": False},
    "Sun": {"sanskrit": "Surya", "short_en": "Su", "short_sa": "Sur", "symbol": "☉", "is_planet": True},
    "Moon": {"sanskrit": "Chandra", "short_en": "Mo", "short_sa": "Cha", "symbol": "☾", "is_planet": True},
    "Mars": {"sanskrit": "Mangal", "short_en": "Ma", "short_sa": "Man", "symbol": "♂", "is_planet": True},
    "Mercury": {"sanskrit": "Budha", "short_en": "Me", "short_sa": "Bud", "symbol": "☿", "is_planet": True},
    "Jupiter": {"sanskrit": "Guru", "short_en": "Ju", "short_sa": "Gur", "symbol": "♃", "is_planet": True},
    "Venus": {"sanskrit": "Shukra", "short_en": "Ve", "short_sa": "Shu", "symbol": "♀", "is_planet": True},
    "Saturn": {"sanskrit": "Shani", "short_en": "Sa", "short_sa": "Sha", "symbol": "♄", "is_planet": True},
    "Rahu": {"sanskrit": "Rahu", "short_en": "Ra", "short_sa": "Rah", "symbol": "☊", "is_planet": True},
    "Ketu": {"sanskrit": "Ketu", "short_en": "Ke", "short_sa": "Ket", "symbol": "☋", "is_planet": True},
}

SEVEN_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
NAVAGRAHAS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
ALL_BODIES = ["Lagna"] + NAVAGRAHAS

# Own signs (0-based rashi indices)
OWN_SIGNS: dict[str, list[int]] = {
    "Sun": [4],
    "Moon": [3],
    "Mars": [0, 7],
    "Mercury": [2, 5],
    "Jupiter": [8, 11],
    "Venus": [1, 6],
    "Saturn": [9, 10],
    "Rahu": [10],
    "Ketu": [7],
}

# Exaltation sign and exact peak degree within sign (sidereal)
EXALTATION: dict[str, tuple[int, float]] = {
    "Sun": (0, 10.0),      # Mesha 10°
    "Moon": (1, 3.0),      # Vrishabha 3°
    "Mars": (9, 28.0),     # Makara 28°
    "Mercury": (5, 15.0),  # Kanya 15°
    "Jupiter": (3, 5.0),   # Karka 5°
    "Venus": (11, 27.0),   # Meena 27°
    "Saturn": (6, 20.0),   # Tula 20°
    "Rahu": (1, 20.0),     # Vrishabha (traditional)
    "Ketu": (7, 20.0),     # Vrishchika (traditional)
}

# Debilitation sign and exact deepest degree
DEBILITATION: dict[str, tuple[int, float]] = {
    p: ((sign + 6) % 12, deg) for p, (sign, deg) in EXALTATION.items()
}

# Mooltrikona sign and degree range (start_deg, end_deg)
MOOLTRIKONA: dict[str, tuple[int, float, float]] = {
    "Sun": (4, 0.0, 20.0),       # Simha 0-20°
    "Moon": (1, 3.0, 30.0),      # Vrishabha 3-30°
    "Mars": (0, 0.0, 12.0),      # Mesha 0-12°
    "Mercury": (5, 15.0, 20.0),  # Kanya 15-20°
    "Jupiter": (8, 0.0, 10.0),   # Dhanu 0-10°
    "Venus": (6, 0.0, 15.0),     # Tula 0-15°
    "Saturn": (10, 0.0, 20.0),   # Kumbha 0-20°
}

# Naisargika Maitri (Natural / Permanent friendships — BPHS)
NATURAL_FRIENDS: dict[str, set[str]] = {
    "Sun": {"Moon", "Mars", "Jupiter"},
    "Moon": {"Sun", "Mercury"},
    "Mars": {"Sun", "Moon", "Jupiter"},
    "Mercury": {"Sun", "Venus"},
    "Jupiter": {"Sun", "Moon", "Mars"},
    "Venus": {"Mercury", "Saturn"},
    "Saturn": {"Mercury", "Venus"},
    "Rahu": {"Mercury", "Venus", "Saturn"},
    "Ketu": {"Mars", "Venus", "Saturn"},
}

NATURAL_ENEMIES: dict[str, set[str]] = {
    "Sun": {"Venus", "Saturn"},
    "Moon": set(),
    "Mars": {"Mercury"},
    "Mercury": {"Moon"},
    "Jupiter": {"Mercury", "Venus"},
    "Venus": {"Sun", "Moon"},
    "Saturn": {"Sun", "Moon", "Mars"},
    "Rahu": {"Sun", "Moon", "Mars"},
    "Ketu": {"Sun", "Moon"},
}

# Combustion (Asta) orbs in degrees from Sun (direct, retrograde)
COMBUSTION_ORBS: dict[str, tuple[float, float]] = {
    "Moon": (12.0, 12.0),
    "Mars": (17.0, 17.0),
    "Mercury": (14.0, 12.0),
    "Jupiter": (11.0, 11.0),
    "Venus": (10.0, 8.0),
    "Saturn": (15.0, 15.0),
}

# Parashari Graha Drishti (house offsets aspected by each planet, 1-indexed)
PLANET_ASPECTS: dict[str, list[int]] = {
    "Sun": [7],
    "Moon": [7],
    "Mars": [4, 7, 8],
    "Mercury": [7],
    "Jupiter": [5, 7, 9],
    "Venus": [7],
    "Saturn": [3, 7, 10],
    "Rahu": [5, 7, 9],
    "Ketu": [5, 7, 9],
}

# Vimshottari Dasha order and duration in years (total = 120 years)
VIMSHOTTARI_ORDER = [
    ("Ketu", 7),
    ("Venus", 20),
    ("Sun", 6),
    ("Moon", 10),
    ("Mars", 7),
    ("Rahu", 18),
    ("Jupiter", 16),
    ("Saturn", 19),
    ("Mercury", 17),
]
VIMSHOTTARI_YEARS = dict(VIMSHOTTARI_ORDER)
VIMSHOTTARI_SEQUENCE = [p for p, _ in VIMSHOTTARI_ORDER]

# Natural benefic / malefic classification
NATURAL_BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}
NATURAL_MALEFICS = {"Sun", "Mars", "Saturn", "Rahu", "Ketu"}

# Naisargika Bala (fixed natural strength in Virupas — BPHS)
NAISARGIKA_BALA = {
    "Sun": 60.0,
    "Moon": 51.43,
    "Venus": 42.86,
    "Jupiter": 34.29,
    "Mercury": 25.71,
    "Mars": 17.14,
    "Saturn": 8.57,
}

# Required minimum Shadbala in Rupas (1 Rupa = 60 Virupas)
SHADBALA_REQUIRED_RUPAS = {
    "Sun": 6.5,
    "Moon": 6.0,
    "Mars": 5.0,
    "Mercury": 7.0,
    "Jupiter": 6.5,
    "Venus": 5.5,
    "Saturn": 5.0,
}

# Dig Bala strongest house (1-based) for each planet
DIG_BALA_PEAK_HOUSE = {
    "Mercury": 1,
    "Jupiter": 1,
    "Moon": 4,
    "Venus": 4,
    "Saturn": 7,
    "Sun": 10,
    "Mars": 10,
}

# Classical BPHS Bhinna Ashtakavarga benefic house offsets (1-indexed from contributor)
# Verified sum: Sun 48 + Moon 49 + Mars 39 + Mercury 54 + Jupiter 56 + Venus 52 + Saturn 39 = 337
ASHTAKAVARGA_RULES: dict[str, dict[str, list[int]]] = {
    "Sun": {
        "Sun": [1, 2, 4, 7, 8, 9, 10, 11],
        "Moon": [3, 6, 10, 11],
        "Mars": [1, 2, 4, 7, 8, 9, 10, 11],
        "Mercury": [3, 5, 6, 9, 10, 11, 12],
        "Jupiter": [5, 6, 9, 11],
        "Venus": [6, 7, 12],
        "Saturn": [1, 2, 4, 7, 8, 9, 10, 11],
        "Lagna": [3, 4, 6, 10, 11, 12],
    },
    "Moon": {
        "Sun": [3, 6, 7, 8, 10, 11],
        "Moon": [1, 3, 6, 7, 10, 11],
        "Mars": [2, 3, 5, 6, 9, 10, 11],
        "Mercury": [1, 3, 4, 5, 7, 8, 10, 11],
        "Jupiter": [1, 4, 7, 8, 10, 11, 12],
        "Venus": [3, 4, 5, 7, 9, 10, 11],
        "Saturn": [3, 5, 6, 11],
        "Lagna": [3, 6, 10, 11],
    },
    "Mars": {
        "Sun": [3, 5, 6, 10, 11],
        "Moon": [3, 6, 11],
        "Mars": [1, 2, 4, 7, 8, 10, 11],
        "Mercury": [3, 5, 6, 11],
        "Jupiter": [6, 10, 11, 12],
        "Venus": [6, 8, 11, 12],
        "Saturn": [1, 4, 7, 8, 9, 10, 11],
        "Lagna": [1, 3, 6, 10, 11],
    },
    "Mercury": {
        "Sun": [5, 6, 9, 11, 12],
        "Moon": [2, 4, 6, 8, 10, 11],
        "Mars": [1, 2, 4, 7, 8, 9, 10, 11],
        "Mercury": [1, 3, 5, 6, 9, 10, 11, 12],
        "Jupiter": [6, 8, 11, 12],
        "Venus": [1, 2, 3, 4, 5, 8, 9, 11],
        "Saturn": [1, 2, 4, 7, 8, 9, 10, 11],
        "Lagna": [1, 2, 4, 6, 8, 10, 11],
    },
    "Jupiter": {
        "Sun": [1, 2, 3, 4, 7, 8, 9, 10, 11],
        "Moon": [2, 5, 7, 9, 11],
        "Mars": [1, 2, 4, 7, 8, 10, 11],
        "Mercury": [1, 2, 4, 5, 6, 9, 10, 11],
        "Jupiter": [1, 2, 3, 4, 7, 8, 10, 11],
        "Venus": [2, 5, 6, 9, 10, 11],
        "Saturn": [3, 5, 6, 12],
        "Lagna": [1, 2, 4, 5, 6, 7, 9, 10, 11],
    },
    "Venus": {
        "Sun": [8, 11, 12],
        "Moon": [1, 2, 3, 4, 5, 8, 9, 11, 12],
        "Mars": [3, 5, 6, 9, 11, 12],
        "Mercury": [3, 5, 6, 9, 11],
        "Jupiter": [5, 8, 9, 10, 11],
        "Venus": [1, 2, 3, 4, 5, 8, 9, 10, 11],
        "Saturn": [3, 4, 5, 8, 9, 10, 11],
        "Lagna": [1, 2, 3, 4, 5, 8, 9, 11],
    },
    "Saturn": {
        "Sun": [1, 2, 4, 7, 8, 10, 11],
        "Moon": [3, 6, 11],
        "Mars": [3, 5, 6, 10, 11, 12],
        "Mercury": [6, 8, 9, 10, 11, 12],
        "Jupiter": [5, 6, 11, 12],
        "Venus": [6, 11, 12],
        "Saturn": [3, 5, 6, 11],
        "Lagna": [1, 3, 4, 6, 10, 11],
    },
}

# Panchang reference tables
TITHI_NAMES = [
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami",
    "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami",
    "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi", "Purnima",
    "Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami",
    "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami",
    "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi", "Amavasya",
]

NITYA_YOGAS = [
    "Vishkambha", "Priti", "Ayushman", "Saubhagya", "Shobhana",
    "Atiganda", "Sukarma", "Dhriti", "Shula", "Ganda",
    "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra",
    "Siddhi", "Vyatipata", "Variyan", "Parigha", "Shiva",
    "Siddha", "Sadhya", "Shubha", "Shukla", "Brahma",
    "Indra", "Vaidhriti",
]

MOVABLE_KARANAS = ["Bava", "Balava", "Kaulava", "Taitila", "Garaja", "Vanija", "Vishti"]
VARA_NAMES = [
    ("Ravivara", "Sunday", "Sun"),
    ("Somavara", "Monday", "Moon"),
    ("Mangalavara", "Tuesday", "Mars"),
    ("Budhavara", "Wednesday", "Mercury"),
    ("Guruvara", "Thursday", "Jupiter"),
    ("Shukravara", "Friday", "Venus"),
    ("Shanivara", "Saturday", "Saturn"),
]

# Divisional chart metadata (Shodashvarga + extended Drik Panchang charts)
VARGA_META = {
    "D1": {"name": "Rashi (Lagna)", "domain": "Body, personality, physical life & overall destiny"},
    "BC": {"name": "Bhav Chalit", "domain": "True cusp-based house placements (Sripati)"},
    "D2": {"name": "Hora", "domain": "Wealth, finances & material prosperity"},
    "D3": {"name": "Drekkana", "domain": "Siblings, courage, initiative & communication"},
    "D4": {"name": "Chaturthamsha", "domain": "Home, property, land, vehicles & inner contentment"},
    "D5": {"name": "Panchamsha", "domain": "Fame, authority & spiritual merit"},
    "D6": {"name": "Shasthamsha", "domain": "Health vulnerabilities, obstacles & daily service"},
    "D7": {"name": "Saptamsha", "domain": "Children, creativity & progeny"},
    "D8": {"name": "Ashtamsha", "domain": "Longevity, sudden changes & hidden matters"},
    "D9": {"name": "Navamsha", "domain": "Marriage, dharma, inner strength & second half of life"},
    "D10": {"name": "Dashamsha", "domain": "Career, profession, status & public achievements"},
    "D11": {"name": "Ekadashamsha", "domain": "Gains, unearned income & fulfillment of desires"},
    "D12": {"name": "Dwadashamsha", "domain": "Parents, ancestry & lineage"},
    "D16": {"name": "Shodashamsha", "domain": "Vehicles, luxuries, comforts & mental happiness"},
    "D20": {"name": "Vimshamsha", "domain": "Spiritual inclinations, devotion & upasana"},
    "D24": {"name": "Chaturvimshamsha", "domain": "Higher education, learning & academic wisdom"},
    "D27": {"name": "Saptavimshamsha", "domain": "Physical stamina, resilience & core strengths"},
    "D30": {"name": "Trimshamsha", "domain": "Misfortunes, subtle karmic challenges & resilience"},
    "D40": {"name": "Khavedamsha", "domain": "Auspicious/inauspicious maternal heritage & emotional poise"},
    "D45": {"name": "Akshavedamsha", "domain": "Character, paternal heritage & moral strength"},
    "D60": {"name": "Shashtiamsha", "domain": "Past-life karma & finest micro-level chart confirmation"},
}


def norm_deg(deg: float) -> float:
    """Normalize any angle into [0, 360)."""
    return deg % 360.0


def format_dms(deg_in_sign: float) -> str:
    """Format degrees within a sign (0..30) as DD° MM′ SS″."""
    d = int(deg_in_sign)
    rem = (deg_in_sign - d) * 60.0
    m = int(rem)
    s = int(round((rem - m) * 60.0))
    if s == 60:
        s = 0
        m += 1
    if m == 60:
        m = 0
        d += 1
    return f"{d:02d}° {m:02d}′ {s:02d}″"
