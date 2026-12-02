"""Scheduled nonstop flight times between our 8 airports.

Block times from the November 2026 (winter) schedule, one representative
flight per direction. Times differ by direction (e.g. ICN->DXB != DXB->ICN).
Full sources: flight_times.csv
"""

AIRPORTS = ["ICN", "KIX", "BKK", "SIN", "DXB", "LHR", "ARN", "LAX"]

# (origin, destination): flight time in minutes
FLIGHT_TIMES: dict[tuple[str, str], int] = {
    ("ARN", "BKK"): 645,  # 10h45
    ("ARN", "DXB"): 395,  # 6h35
    ("ARN", "LHR"): 165,  # 2h45
    ("BKK", "ARN"): 760,  # 12h40
    ("BKK", "DXB"): 435,  # 7h15
    ("BKK", "ICN"): 300,  # 5h00
    ("BKK", "KIX"): 315,  # 5h15
    ("BKK", "LHR"): 805,  # 13h25
    ("BKK", "SIN"): 155,  # 2h35
    ("DXB", "ARN"): 440,  # 7h20
    ("DXB", "BKK"): 360,  # 6h00
    ("DXB", "ICN"): 500,  # 8h20
    ("DXB", "KIX"): 555,  # 9h15
    ("DXB", "LAX"): 1040,  # 17h20
    ("DXB", "LHR"): 480,  # 8h00
    ("DXB", "SIN"): 450,  # 7h30
    ("ICN", "BKK"): 355,  # 5h55
    ("ICN", "DXB"): 625,  # 10h25
    ("ICN", "KIX"): 115,  # 1h55
    ("ICN", "LAX"): 670,  # 11h10
    ("ICN", "LHR"): 895,  # 14h55
    ("ICN", "SIN"): 400,  # 6h40
    ("KIX", "BKK"): 375,  # 6h15
    ("KIX", "DXB"): 675,  # 11h15
    ("KIX", "ICN"): 125,  # 2h05
    ("KIX", "LAX"): 615,  # 10h15
    ("KIX", "SIN"): 415,  # 6h55
    ("LAX", "DXB"): 955,  # 15h55
    ("LAX", "ICN"): 815,  # 13h35
    ("LAX", "KIX"): 760,  # 12h40
    ("LAX", "LHR"): 635,  # 10h35
    ("LAX", "SIN"): 1070,  # 17h50
    ("LHR", "ARN"): 150,  # 2h30
    ("LHR", "BKK"): 700,  # 11h40
    ("LHR", "DXB"): 420,  # 7h00
    ("LHR", "ICN"): 750,  # 12h30
    ("LHR", "LAX"): 680,  # 11h20
    ("LHR", "SIN"): 780,  # 13h00
    ("SIN", "BKK"): 145,  # 2h25
    ("SIN", "DXB"): 480,  # 8h00
    ("SIN", "ICN"): 370,  # 6h10
    ("SIN", "KIX"): 370,  # 6h10
    ("SIN", "LAX"): 910,  # 15h10
    ("SIN", "LHR"): 860,  # 14h20
}


def flight_time(origin: str, destination: str) -> int | None:
    """Return flight time in minutes, or None if there is no nonstop route."""
    return FLIGHT_TIMES.get((origin, destination))


def has_route(origin: str, destination: str) -> bool:
    return (origin, destination) in FLIGHT_TIMES