"""Hourly departure-time distribution for our 8 airports.

HOURLY_SHARE[airport][h] = % of the airport's daily departing passengers
that leave between h:00 and h:59 LOCAL time (24 values, ~100 in total).
"""

UTC_OFFSET: dict[str, int] = {
    "ICN": 9, "KIX": 9, "BKK": 7, "SIN": 8,
    "DXB": 4, "LHR": 0, "ARN": 1, "LAX": -8,
}

# Daily departing passengers (2025 annual passengers / 2 / 365).
# Useful for splitting flights between airports.
DAILY_DEPARTURES: dict[str, int] = {
    "ICN": 101_468, "KIX": 46_708, "BKK": 86_151, "SIN": 95_863,
    "DXB": 130_411, "LHR": 115_726, "ARN": 33_288, "LAX": 100_972,
}

# hour 0..23 (local time)  ->  % of daily departures
HOURLY_SHARE: dict[str, list[float]] = {
    "ICN": [
        1.42, 0.33, 0.68, 0.09, 0.09, 0.12,  # 00-05h
        0.95, 4.02, 7.53, 7.92, 8.44, 6.74,  # 06-11h
        5.54, 6.27, 5.2, 5.75, 5.12, 4.25,  # 12-17h
        4.73, 6.81, 6.54, 6.01, 3.33, 2.11,  # 18-23h
    ],
    "KIX": [
        0.9, 0, 0.4, 0, 0, 0,  # 00-05h
        1.1, 4.5, 3.4, 8.3, 9, 8.3,  # 06-11h
        6.6, 5.3, 7.3, 5.1, 6.2, 4.9,  # 12-17h
        6.4, 8.3, 4.7, 3.2, 2.6, 3.4,  # 18-23h
    ],
    "BKK": [
        3.9, 4.1, 3.4, 0.7, 0, 1.5,  # 00-05h
        2.1, 4.5, 6.5, 5.1, 5.2, 6,  # 06-11h
        6.5, 5, 5.2, 4.3, 4.3, 4.8,  # 12-17h
        6, 5.3, 3.9, 2.9, 3.1, 5.5,  # 18-23h
    ],
    "SIN": [
        4.7, 5.8, 3.5, 1.5, 0.9, 0.6,  # 00-05h
        2.5, 4.9, 6.3, 5.2, 4.9, 4.2,  # 06-11h
        4.3, 3.4, 4.2, 4.5, 5.1, 5.5,  # 12-17h
        4.4, 5.4, 5.1, 4, 2.9, 6.2,  # 18-23h
    ],
    "DXB": [
        0.8, 1.4, 8, 8.2, 3.4, 1.1,  # 00-05h
        0.7, 6.8, 10, 7.5, 8.4, 2.7,  # 06-11h
        3.3, 2.8, 7, 5.2, 2.9, 3.1,  # 12-17h
        2.7, 2.5, 1.8, 4.2, 3.7, 1.8,  # 18-23h
    ],
    "LHR": [
        0, 0, 0, 0, 0, 0,  # 00-05h
        3.5, 4.5, 6.7, 6.4, 7.2, 7.3,  # 06-11h
        5.9, 7.3, 7.1, 6.8, 5.4, 7,  # 12-17h
        6.6, 5.4, 5.1, 4.5, 3.3, 0,  # 18-23h
    ],
    "ARN": [
        0, 0, 0, 0, 0, 0,  # 00-05h
        6, 6, 12.2, 6, 2.7, 4.2,  # 06-11h
        5.1, 5.1, 8.4, 8.1, 5.7, 9,  # 12-17h
        7.8, 3, 3.3, 6, 1.8, 0,  # 18-23h
    ],
    "LAX": [
        1.2, 0.3, 0, 0, 0, 1,  # 00-05h
        3.7, 6.1, 7, 8, 7.4, 7.8,  # 06-11h
        4.8, 5.7, 4.4, 5.5, 4.1, 4.2,  # 12-17h
        4.9, 4.3, 3.3, 2.6, 8.4, 5.5,  # 18-23h
    ],
}


def hourly_weights(airport: str) -> list[float]:
    """24 probabilities (local hours) that sum to exactly 1."""
    share = HOURLY_SHARE[airport]
    total = sum(share)
    return [s / total for s in share]