"""Weather rules: what one METAR observation (weather_data.Obs) means for flights.

assess(airport, obs) -> Assessment
    closed      True if the airport cannot take off / land at all (flights must wait)
    dep_delay   extra minutes for a departure in this weather (de-icing, spacing, ...)
    arr_delay   extra minutes for an arrival in this weather (spacing, holding)
    reasons     short labels, e.g. ["TS", "LVP"]

The thresholds are simple, typical operating limits, not any airport's official
numbers. Change them in the tables below.

Airport closed (nobody moves until the weather gets better):
    TS          thunderstorm over the airport
    FZRA/FZDZ   freezing rain or drizzle
    GR          hail
    +SN         heavy snow (runway clearing)
    VIS<200     visibility below 200 m (below CAT III limits)
    XWIND>35    crosswind above 35 kt on the best runway
    WIND>50     wind or gusts above 50 kt

Airport open but slower (extra minutes, added up, at most MAX_EXTRA):
    DEICE       snow / ice pellets / freezing fog, or <= 0 C with rain or drizzle (departures)
    LVP         low visibility procedures: visibility < 800 m or ceiling < 200 ft
    IFR         IFR / LIFR flight category
    VCTS        thunderstorm near the airport
    PRECIP      moderate or heavy rain or snow
    WIND>30     wind or gusts above 30 kt
"""

from __future__ import annotations

from dataclasses import dataclass, field

from weather_data import Obs

# Main runway headings (degrees), approximate. Crosswind uses the best runway.
RUNWAYS: dict[str, list[int]] = {
    "ICN": [150, 160],
    "KIX": [60],
    "BKK": [10],
    "SIN": [20],
    "DXB": [120],
    "LHR": [90],
    "ARN": [10, 80],
    "LAX": [60, 70],
}

CLOSED_VIS_M = 200
CLOSED_CROSSWIND_KT = 35
CLOSED_WIND_KT = 50

LVP_VIS_M = 800
LVP_CEILING_FT = 200
STRONG_WIND_KT = 30

# extra minutes: (departure, arrival)
EXTRA: dict[str, tuple[int, int]] = {
    "DEICE": (25, 0),
    "LVP": (20, 20),
    "IFR": (10, 10),
    "VCTS": (15, 15),
    "PRECIP": (10, 10),
    "WIND>30": (10, 10),
}
MAX_EXTRA = 60


@dataclass
class Assessment:
    closed: bool = False
    dep_delay: int = 0
    arr_delay: int = 0
    reasons: list = field(default_factory=list)


def crosswind(airport: str, obs: Obs) -> float:
    return min(obs.crosswind_kt(h) for h in RUNWAYS.get(airport, [0]))


def assess(airport: str, obs: Obs) -> Assessment:
    a = Assessment()

    # ---- closed
    closed = []
    if obs.has("TS"):
        closed.append("TS")
    if any(w.descriptor == "FZ" and set(w.phenomena) & {"RA", "DZ"} and not w.vicinity for w in obs.weather):
        closed.append("FZRA")
    if obs.has("GR"):
        closed.append("GR")
    if obs.has("SN", min_intensity="+"):
        closed.append("+SN")
    if obs.vis_m < CLOSED_VIS_M:
        closed.append("VIS<200")
    if crosswind(airport, obs) > CLOSED_CROSSWIND_KT:
        closed.append("XWIND>35")
    if obs.wind_max_kt > CLOSED_WIND_KT:
        closed.append("WIND>50")
    if closed:
        a.closed = True
        a.reasons = closed
        return a

    # ---- open but slower
    slow = []
    cold = obs.temp_c is not None and obs.temp_c <= 0
    if obs.has("SN", "PL", "FZ") or (cold and obs.has("RA", "DZ")):
        slow.append("DEICE")
    ceiling = obs.ceiling_ft
    if obs.vis_m < LVP_VIS_M or (ceiling is not None and ceiling < LVP_CEILING_FT):
        slow.append("LVP")
    elif obs.flight_category in ("IFR", "LIFR"):
        slow.append("IFR")
    if obs.has("TS", vicinity=True):
        slow.append("VCTS")
    if obs.has("RA", "SN", min_intensity=""):
        slow.append("PRECIP")
    if obs.wind_max_kt > STRONG_WIND_KT:
        slow.append("WIND>30")

    a.reasons = slow
    a.dep_delay = min(MAX_EXTRA, sum(EXTRA[r][0] for r in slow))
    a.arr_delay = min(MAX_EXTRA, sum(EXTRA[r][1] for r in slow))
    return a
