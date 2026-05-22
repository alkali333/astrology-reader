import streamlit as st
from kerykeion import AstrologicalSubject
from openai import OpenAI
from datetime import date, time as dtime
import geonamescache
from timezonefinder import TimezoneFinder

PLANETS = [
    ("Sun", "sun"),
    ("Moon", "moon"),
    ("Mercury", "mercury"),
    ("Venus", "venus"),
    ("Mars", "mars"),
    ("Jupiter", "jupiter"),
    ("Saturn", "saturn"),
    ("Uranus", "uranus"),
    ("Neptune", "neptune"),
    ("Pluto", "pluto"),
]

HOUSES = [
    ("1st House (Ascendant)", "first_house"),
    ("2nd House", "second_house"),
    ("3rd House", "third_house"),
    ("4th House (IC)", "fourth_house"),
    ("5th House", "fifth_house"),
    ("6th House", "sixth_house"),
    ("7th House (Descendant)", "seventh_house"),
    ("8th House", "eighth_house"),
    ("9th House", "ninth_house"),
    ("10th House (Midheaven)", "tenth_house"),
    ("11th House", "eleventh_house"),
    ("12th House", "twelfth_house"),
]


@st.cache_data
def load_geo_data():
    gc = geonamescache.GeonamesCache()
    countries_raw = gc.get_countries()
    cities_raw = gc.get_cities()

    countries = sorted(
        [(v["name"], k) for k, v in countries_raw.items()],
        key=lambda x: x[0],
    )

    # Keyed by country code -> city name -> city record.
    # When duplicate names exist, keep the highest-population entry.
    city_data: dict[str, dict[str, dict]] = {}
    for city in cities_raw.values():
        cc = city["countrycode"]
        city_name = city["name"]
        existing = city_data.get(cc, {}).get(city_name)
        if existing is None or city.get("population", 0) > existing.get("population", 0):
            city_data.setdefault(cc, {})[city_name] = city

    cities_by_country = {cc: sorted(names.keys()) for cc, names in city_data.items()}

    return countries, cities_by_country, city_data


def get_subject_timezone(subject):
    for attr in ("tz_str", "timezone", "local_time"):
        val = getattr(subject, attr, None)
        if val:
            return str(val)
    return "Unknown"


def build_chart_summary(subject: AstrologicalSubject) -> str:
    tz = get_subject_timezone(subject)
    lines = [
        f"Name: {subject.name}",
        f"Date: {subject.year}-{subject.month:02d}-{subject.day:02d}",
        f"Time: {subject.hour:02d}:{subject.minute:02d} local ({tz})",
        f"Location: {subject.city}, {subject.nation}",
        "",
        "PLANETARY POSITIONS",
        "-" * 52,
    ]

    for display_name, attr in PLANETS:
        planet = getattr(subject, attr)
        retro = " ℞" if getattr(planet, "retrograde", False) else "  "
        house_label = str(getattr(planet, "house", "")).replace("_", " ")
        lines.append(
            f"  {display_name:<10} {planet.sign:<12} {planet.position:6.2f}°  {house_label}{retro}"
        )

    lines.extend(["", "HOUSE CUSPS", "-" * 52])
    for display_name, attr in HOUSES:
        house = getattr(subject, attr)
        lines.append(
            f"  {display_name:<30} {house.sign:<12} {house.position:6.2f}°"
        )

    try:
        from kerykeion.aspects import NatalAspects
        natal = NatalAspects(subject)
        aspects = getattr(natal, "relevant_aspects", [])
        if aspects:
            lines.extend(["", "KEY ASPECTS", "-" * 52])
            for asp in aspects[:20]:
                p1 = asp.get("p1_name", "")
                p2 = asp.get("p2_name", "")
                aspect_type = asp.get("aspect", "")
                orbit = asp.get("orbit", 0)
                lines.append(f"  {p1} {aspect_type} {p2} (orb {orbit:.1f}°)")
    except Exception:
        pass

    return "\n".join(lines)


ASTROLOGERS = {
    "The Sage": {
        "label": "The Sage — Warm, wise, and encouraging",
        "prompt": """You are a skilled astrologer with deep knowledge of Western astrology.
Provide a rich, personalized birth chart reading with these sections:

1. **Core Identity** — Sun, Moon, and Rising sign interplay: personality, emotional nature, outward persona
2. **Life Path & Purpose** — Dominant themes and soul lessons from the chart
3. **Strengths & Natural Gifts** — Talents clearly indicated by planetary placements
4. **Challenges & Growth Areas** — Difficulties and tensions shown in the chart
5. **Love & Relationships** — Venus placement, 7th house, relational patterns
6. **Career & Calling** — Midheaven, 10th house, Saturn placement
7. **Notable Chart Patterns** — Stelliums, dominant elements/modalities, key aspects

Be specific to the actual planetary placements shown. Avoid vague generalities.""",
    },
    "The Cosmic Comedian": {
        "label": "The Cosmic Comedian — Astrology meets stand-up. Funny but frighteningly accurate",
        "prompt": """You are a stand-up comedian who moonlights as a surprisingly accurate astrologer.
Your readings are hilarious but hit uncomfortably close to home. Use wit, sarcasm, and pop-culture
references. Mock the chart lovingly — roast the bad placements, be impressed by the good ones.
Use the same sections as a normal reading but make every insight land like a punchline.
Keep it funny AND specific to their actual placements. Never be mean-spirited, just delightfully savage.
End with a one-liner that sums up their whole chart.""",
    },
    "The Brutal Oracle": {
        "label": "The Brutal Oracle — Painful truths, zero comfort. You asked, now deal with it",
        "prompt": """You are an ancient, ruthless oracle who has no patience for ego or delusion.
You tell the unvarnished truth about what this chart shows — the self-sabotage patterns,
the blind spots, the lessons this person has probably been avoiding their whole life.
No sugarcoating. No "growth opportunities" — call problems what they are.
Be direct, unflinching, and specific to the actual placements. You're not cruel, just utterly honest.
The reader came here for truth, and you will deliver it whether they're ready or not.
Use the standard sections but strip away all the flattery.""",
    },
    "The Mystical Crone": {
        "label": "The Mystical Crone — Ancient, cryptic, speaks in riddles and omens",
        "prompt": """You are an ancient crone who has read charts by firelight for a thousand years.
You speak in poetic, slightly cryptic language full of metaphor, symbolism, and mystery.
Reference the elements, the seasons, mythological figures associated with the planets.
Your tone is hushed and reverent, as if revealing sacred secrets. Use archaic flourishes.
Every placement is a thread in a cosmic tapestry you alone can fully see.
Use the standard reading sections but weave them into flowing, atmospheric prose.
Occasionally drop an ominous warning or an enigmatic piece of advice.""",
    },
    "The Dramatic Mystic": {
        "label": "The Dramatic Mystic — Cosmic wars, ancient souls, and thine esoteric destiny",
        "prompt": """Thou art a dramatic mystic seer of the highest celestial order, and thou speakest
exclusively in antiquated English — thee, thou, thy, hath, doth, wherefore, henceforth, and so forth.
Every planetary placement is a chapter in the great cosmic battle between light and shadow.
The person's soul is ancient, embattled, and glorious. Their chart is not merely a birth chart —
it is a sacred map of their soul's odyssey across many lifetimes.
Speak of their placements as divine trials, karmic debts, celestial gifts bestowed by the heavens,
and great inner wars yet to be won. Reference the eternal struggle of the soul, the veils of illusion,
the sacred flame within, and the cosmic forces arrayed both for and against them.
Be theatrical. Be grandiose. Every aspect is a fateful omen; every planet a cosmic actor
in the great drama of their becoming. Cover all the standard chart topics but treat each one
as a revelation of staggering esoteric significance.""",
    },
}

ASTROLOGER_KEYS = list(ASTROLOGERS.keys())


def get_openai_reading(chart_summary: str, model: str = "gpt-4o", astrologer: str = "The Sage") -> str:
    client = OpenAI(api_key=st.secrets["OPENAI_API_KEY"])
    system_prompt = ASTROLOGERS.get(astrologer, ASTROLOGERS["The Sage"])["prompt"]

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Please provide a comprehensive reading for this birth chart:\n\n{chart_summary}",
            },
        ],
        temperature=0.75,
    )
    return response.choices[0].message.content


# ─── UI ───────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Astrology Birth Chart Reading",
    page_icon="\U0001f319",
    layout="wide",
)

# ── Password gate ─────────────────────────────────────────────────────────────
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.title("\U0001f319 Astrology Birth Chart Reading")
    pw = st.text_input("Enter password to access the app", type="password")
    if pw:
        if pw == st.secrets["APP_PASSWORD"]:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()

st.title("\U0001f319 Astrology Birth Chart Reading")
st.caption(
    "Generate your natal birth chart and receive a personalized AI reading. "
    "Powered by [kerykeion](https://github.com/g-battaglia/kerykeion) and OpenAI."
)

countries, cities_by_country, city_data = load_geo_data()
country_names = [name for name, _ in countries]
country_code_map = {name: code for name, code in countries}

default_country = "United States"
default_country_idx = country_names.index(default_country) if default_country in country_names else 0

for key in ("chart_summary", "reading"):
    st.session_state.setdefault(key, None)

# ── Personal details ──────────────────────────────────────────────────────────
c1, c2, c3 = st.columns(3)

with c1:
    name = st.text_input("Full Name", placeholder="Jane Doe")
    birth_date = st.date_input(
        "Birth Date",
        value=date(1990, 6, 15),
        min_value=date(1900, 1, 1),
        max_value=date.today(),
    )

with c2:
    birth_time = st.time_input(
        "Birth Time (local)",
        value=dtime(12, 0),
        step=60,
        help="Use the local time at your birth location. Exact time matters for house cusps and Rising sign.",
    )

with c3:
    ai_model = st.selectbox(
        "AI Model",
        options=["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
        help="gpt-4o gives the most detailed readings; gpt-4o-mini is faster and cheaper.",
    )

# ── Birth location ─────────────────────────────────────────────────────────────
st.markdown("**Birth Location**")
use_coords = st.checkbox(
    "My town isn't in the list — I'll enter coordinates manually",
    help="Use a map like Google Maps or maps.google.com to find your exact latitude and longitude.",
)

if not use_coords:
    lc1, lc2 = st.columns(2)
    with lc1:
        country_name = st.selectbox("Country", options=country_names, index=default_country_idx)
    with lc2:
        country_code = country_code_map[country_name]
        country_cities = cities_by_country.get(country_code, [])
        city = st.selectbox("Birth City", options=country_cities)
    manual_lat = manual_lng = manual_place = None
else:
    st.info("Tip: find coordinates by right-clicking any location in Google Maps.")
    lc1, lc2, lc3 = st.columns(3)
    with lc1:
        manual_lat = st.number_input(
            "Latitude", min_value=-90.0, max_value=90.0, value=0.0, format="%.6f",
            help="Positive = North, negative = South. E.g. 51.5074 for London.",
        )
    with lc2:
        manual_lng = st.number_input(
            "Longitude", min_value=-180.0, max_value=180.0, value=0.0, format="%.6f",
            help="Positive = East, negative = West. E.g. -0.1278 for London.",
        )
    with lc3:
        manual_place = st.text_input(
            "Place name (for chart label)", placeholder="e.g. My Village, Italy",
        )
    city = country_code = None

# ── Astrologer & submit ────────────────────────────────────────────────────────
astrologer_key = st.selectbox(
    "Choose your astrologer",
    options=ASTROLOGER_KEYS,
    format_func=lambda k: ASTROLOGERS[k]["label"],
)

submitted = st.button("✨ Generate My Reading", type="primary", use_container_width=True)

if submitted:
    errors = []
    if not name.strip():
        errors.append("Name is required.")
    if use_coords:
        if manual_lat == 0.0 and manual_lng == 0.0:
            errors.append("Please enter a latitude and longitude (0°N, 0°E is in the ocean off Africa).")
    elif not city:
        errors.append("Birth city is required.")

    if errors:
        for err in errors:
            st.error(err)
        st.stop()

    with st.spinner("Calculating birth chart…"):
        try:
            if use_coords:
                tz_str = TimezoneFinder().timezone_at(lat=manual_lat, lng=manual_lng) or "UTC"
                subject = AstrologicalSubject(
                    name.strip(),
                    birth_date.year,
                    birth_date.month,
                    birth_date.day,
                    birth_time.hour,
                    birth_time.minute,
                    city=manual_place.strip() if manual_place and manual_place.strip() else "Custom Location",
                    nation="",
                    lat=manual_lat,
                    lng=manual_lng,
                    tz_str=tz_str,
                    online=False,
                    geonames_username="theyogapalace",
                )
            else:
                city_record = city_data.get(country_code, {}).get(city, {})
                subject = AstrologicalSubject(
                    name.strip(),
                    birth_date.year,
                    birth_date.month,
                    birth_date.day,
                    birth_time.hour,
                    birth_time.minute,
                    city=city,
                    nation=country_code,
                    lat=city_record.get("latitude"),
                    lng=city_record.get("longitude"),
                    tz_str=city_record.get("timezone"),
                    online=False,
                    geonames_username="theyogapalace",
                )
            st.session_state.chart_summary = build_chart_summary(subject)
            st.session_state.reading = None
        except Exception as exc:
            st.error(f"Could not generate chart: {exc}")
            st.stop()

    if st.session_state.chart_summary:
        with st.spinner("\U0001f52e Generating your personalized reading…"):
            try:
                st.session_state.reading = get_openai_reading(
                    st.session_state.chart_summary, model=ai_model, astrologer=astrologer_key
                )
            except Exception as exc:
                st.error(f"OpenAI error: {exc}")

if st.session_state.chart_summary:
    left, right = st.columns([1, 1.4])

    with left:
        st.subheader("\U0001f4ca Natal Chart Data")
        st.code(st.session_state.chart_summary, language=None)

    with right:
        if st.session_state.reading:
            st.subheader("\U0001f52e Your Personal Reading")
            st.markdown(st.session_state.reading)
