"""날씨 가져오기 — 8개 공항(ICN KIX BKK SIN DXB LHR ARN LAX)의 과거 METAR 관측값

날씨를 받아 오고, 캐시에 저장하고, METAR를 해석해 Obs(관측값)로 돌려주는 부분만 담당.
출발 가능 여부 판단은 weather_rules.py 가 담당.
외부 패키지 없이 파이썬 표준 라이브러리만 사용 (Python 3.9 이상).
날씨 출처: Iowa Environmental Mesonet(IEM) ASOS 다운로드의 METAR 정시 관측값.

──────────────── 사용법 ────────────────
    from datetime import date, datetime
    from weather_data import WeatherDB

    db = WeatherDB()                                     # 캐시 폴더: ./weather_cache
    db.load(["ICN", "LHR"], date(2026, 12, 1), date(2026, 12, 7))   # 미리 받기 (선택)

    o   = db.observation("ICN", datetime(2026, 12, 6, 8, 0))         # 그 시각에 유효한 관측 1개
    obs = db.observations("ICN", datetime(2026, 12, 6), datetime(2026, 12, 7))   # 기간 관측 리스트
    t   = db.first_time("LHR", 시작, 끝, lambda o: o.vis_m >= 550)    # 조건을 처음 만족하는 시각
    # 시각은 모두 UTC (tzinfo 없으면 UTC로 간주). 현지 시각은 db.local_to_utc("ICN", 현지시각)

──────────────── 관측값(Obs)에서 꺼낼 수 있는 것 ────────────────
    o.time            관측 시각 (UTC)
    o.airport         공항 코드, 예: "ICN"
    o.vis_m           시정 (m)
    o.wind_dir        풍향 (도, 북=360). 방향이 변하는 바람(VRB)이면 None
    o.wind_kt         평균 풍속 (kt)
    o.gust_kt         돌풍 (kt), 없으면 None
    o.wind_max_kt     평균 풍속과 돌풍 중 큰 값
    o.temp_c          기온 (°C)
    o.ceiling_ft      운고 = BKN·OVC·VV 중 가장 낮은 구름 밑 높이 (ft). 없으면 None
    o.clouds          [("BKN", 1500), ("OVC", 2500)] 같은 구름층 목록
    o.weather         현재 날씨 그룹 목록 (Weather 객체). 예: -SHSN → 강도 "-", 서술 "SH", 현상 ("SN",)
    o.wx              현재 날씨 코드 문자열 목록. 예: ["-SHSN", "VCTS"]
    o.metar           METAR 원문

    o.has("TS")                       공항 위 뇌우가 있나 (VC=공항 주변은 기본 제외)
    o.has("SN", "PL")                 눈 또는 얼음싸라기가 있나 (여러 코드 중 하나라도)
    o.has("TS", vicinity=True)        공항 주변 뇌우(VCTS)까지 포함
    o.has("SN", min_intensity="+")    강한 눈만
    o.crosswind_kt(150)               활주로 방향 150°에 대한 측풍 (kt, 돌풍 포함)
    o.flight_category                 "VFR" | "MVFR" | "IFR" | "LIFR" (FAA 비행 기상 등급)

    parse_metar("EGLL 060850Z ...")   METAR 원문 한 줄 → Obs (네트워크 없이 테스트할 때)

──────────────── 명령줄 ────────────────
    python weather_data.py download 2026-12-01 2026-12-07          8개 공항 모두 받아 두기
    python weather_data.py download 2026-12-01 2026-12-07 ICN LHR  일부 공항만
    python weather_data.py show ICN 2026-12-06                     그날 관측값 목록

주의
- IEM은 요청이 몰리면 429(Too Many Requests)를 반환함 → 자동으로 쉬었다 재시도.
  같은 날짜를 반복해서 받지 않도록 캐시 폴더(weather_cache)를 지우지 말 것.
- 관측이 빠진 시각은 바로 앞 관측값을 씀.
- METAR 해석: 예보(TEMPO·BECMG 뒤)와 지난 날씨(RE로 시작)는 빼고 관측 시점의 날씨만 씀.
"""
from __future__ import annotations

import csv
import http.client
import io
import math
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

__all__ = ["WeatherDB", "Obs", "Weather", "parse_metar", "format_obs", "AIRPORTS", "UTC", "as_utc"]

UTC = timezone.utc

# 공항(IATA) → 기상 관측소(ICAO), 현지 시간대
AIRPORTS = {
    "ICN": ("RKSI", "Asia/Seoul"),
    "KIX": ("RJBB", "Asia/Tokyo"),
    "BKK": ("VTBS", "Asia/Bangkok"),
    "SIN": ("WSSS", "Asia/Singapore"),
    "DXB": ("OMDB", "Asia/Dubai"),
    "LHR": ("EGLL", "Europe/London"),
    "ARN": ("ESSA", "Europe/Stockholm"),
    "LAX": ("KLAX", "America/Los_Angeles"),
}

CLEAR_VIS_M = 10000.0           # CAVOK 또는 시정 값 없음 → 10 km로 간주
IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
MI_TO_M = 1609.344

_DESC = "MI|BC|PR|DR|BL|SH|TS|FZ"
_PHEN = "DZ|RA|SN|SG|PL|GR|GS|IC|UP|FG|BR|HZ|FU|DU|SA|VA|PO|SQ|FC|SS|DS"
_WX_RE = re.compile(rf"^(?P<pre>[-+]|VC)?(?P<desc>{_DESC})?(?P<phen>(?:{_PHEN})*)$")
_WIND_RE = re.compile(r"^(?P<dir>VRB|\d{3})(?P<spd>\d{2,3})(?:G(?P<gust>\d{2,3}))?KT$")
_TEMP_RE = re.compile(r"^(?P<t>M?\d{2})/(M?\d{2})?$")
_CLOUD_RE = re.compile(r"^(?P<amt>FEW|SCT|BKN|OVC|VV)(?P<h>\d{3}|///)")
_STOP = {"RMK", "TEMPO", "BECMG", "NOSIG"}
_INTENSITY_RANK = {"-": 0, "": 1, "+": 2}


# ─────────────────────────── 자료형 ───────────────────────────
@dataclass(frozen=True)
class Weather:
    """METAR 현재 날씨 그룹 하나. 예: '-SHSN' → intensity '-', descriptor 'SH', phenomena ('SN',)"""
    code: str               # 원문 그대로, 예: "-SHSN"
    intensity: str          # "-" 약함 | "" 보통 | "+" 강함
    vicinity: bool          # True면 공항 주변(VC), 공항 위가 아님
    descriptor: str         # "TS" "SH" "FZ" 등, 없으면 ""
    phenomena: tuple        # ("SN",) ("RA", "SN") 등

    def matches(self, code: str) -> bool:
        """code가 이 그룹의 현상이나 서술어에 해당하는지. 예: 'TS', 'SN', 'FZ'"""
        return code in self.phenomena or code == self.descriptor


@dataclass
class Obs:
    """정시 관측값 하나"""
    time: datetime                      # UTC (tz-aware)
    vis_m: float                        # 시정 (m)
    wind_dir: Optional[int]             # 풍향 (도). VRB면 None
    wind_kt: float                      # 평균 풍속 (kt)
    gust_kt: Optional[float]            # 돌풍 (kt)
    temp_c: Optional[float]             # 기온 (°C)
    clouds: list = field(default_factory=list)    # [("BKN", 1500), ...] 높이는 ft
    weather: list = field(default_factory=list)   # [Weather, ...]
    metar: str = ""                     # METAR 원문
    airport: str = ""                   # 공항 코드 (IATA)

    @property
    def wind_max_kt(self) -> float:
        """평균 풍속과 돌풍 중 큰 값"""
        return max(self.wind_kt, self.gust_kt or 0.0)

    @property
    def wx(self) -> list:
        """현재 날씨 코드 문자열 목록"""
        return [w.code for w in self.weather]

    @property
    def ceiling_ft(self) -> Optional[int]:
        """운고: BKN·OVC·VV 중 가장 낮은 층 높이 (ft). 없으면 None"""
        hs = [h for amt, h in self.clouds if amt in ("BKN", "OVC", "VV") and h is not None]
        return min(hs) if hs else None

    def has(self, *codes: str, vicinity: bool = False, min_intensity: str = "-") -> bool:
        """날씨 코드 중 하나라도 있으면 True.
        vicinity=False: 공항 위 날씨만 봄 (VC 그룹 제외). True: VC 그룹도 포함.
        min_intensity: "-" 전부, "" 보통 이상, "+" 강한 것만."""
        need = _INTENSITY_RANK[min_intensity]
        for w in self.weather:
            if w.vicinity and not vicinity:
                continue
            if _INTENSITY_RANK[w.intensity] < need:
                continue
            if any(w.matches(c) for c in codes):
                return True
        return False

    def crosswind_kt(self, runway_heading: float, use_gust: bool = True) -> float:
        """활주로 방향(도)에 대한 측풍 크기 (kt). 풍향이 VRB면 최악(바람 전부가 측풍)으로 봄"""
        spd = self.wind_max_kt if use_gust else self.wind_kt
        if self.wind_dir is None:
            return spd
        return abs(spd * math.sin(math.radians(self.wind_dir - runway_heading)))

    @property
    def flight_category(self) -> str:
        """FAA 비행 기상 등급: LIFR(운고<500ft 또는 시정<1mi) IFR(<1000ft/<3mi) MVFR(≤3000ft/≤5mi) VFR"""
        c = self.ceiling_ft if self.ceiling_ft is not None else 99999
        v = self.vis_m / MI_TO_M
        if c < 500 or v < 1:
            return "LIFR"
        if c < 1000 or v < 3:
            return "IFR"
        if c <= 3000 or v <= 5:
            return "MVFR"
        return "VFR"


# ─────────────────────────── METAR 해석 ───────────────────────────
def parse_weather_group(tok: str) -> Optional[Weather]:
    """'-SHSN' 같은 토큰 → Weather. 날씨 그룹이 아니면 None"""
    m = _WX_RE.match(tok)
    if not m or not (m["desc"] or m["phen"]):
        return None
    phen = tuple(m["phen"][i:i + 2] for i in range(0, len(m["phen"]), 2))
    pre = m["pre"] or ""
    return Weather(tok, "" if pre == "VC" else pre, pre == "VC", m["desc"] or "", phen)


def _parse_metar_body(metar: str):
    """METAR 원문 → (풍향, 날씨 목록, 구름 목록, 기온). 예보(TEMPO 등)·지난 날씨(RE)는 제외"""
    wind_dir, weather, clouds, temp = None, [], [], None
    toks = metar.split()
    # 앞부분 (METAR/COR, 관측소) 건너뛰기
    while toks and (toks[0] in ("METAR", "COR") or re.fullmatch(r"[A-Z]{4}", toks[0])):
        toks = toks[1:]
    for tok in toks:
        if tok in _STOP:
            break
        if tok.startswith("RE"):
            continue
        if (m := _WIND_RE.match(tok)):
            wind_dir = None if m["dir"] == "VRB" else int(m["dir"]) % 360 or 360
            continue
        if (m := _TEMP_RE.match(tok)):
            temp = _metar_temp(m["t"])
            continue
        if (m := _CLOUD_RE.match(tok)):
            clouds.append((m["amt"], None if m["h"] == "///" else int(m["h"]) * 100))
            continue
        w = parse_weather_group(tok)
        if w:
            weather.append(w)
    return wind_dir, weather, clouds, temp


def _metar_temp(s: str) -> float:
    return -float(s[1:]) if s.startswith("M") else float(s)


def parse_metar(metar: str, when: Optional[datetime] = None, airport: str = "") -> Obs:
    """METAR 원문 한 줄만으로 Obs 만들기 (테스트·예시용). 시정은 4자리 m 값 또는 CAVOK만 해석"""
    wind_dir, weather, clouds, temp = _parse_metar_body(metar)
    spd, gust = 0.0, None
    vis = CLEAR_VIS_M
    for tok in metar.split():
        if tok in _STOP:
            break
        if (m := _WIND_RE.match(tok)):
            spd = float(m["spd"])
            gust = float(m["gust"]) if m["gust"] else None
        elif re.fullmatch(r"\d{4}", tok):
            vis = float(tok) if tok != "9999" else CLEAR_VIS_M
    return Obs(as_utc(when) if when else datetime(2000, 1, 1, tzinfo=UTC), vis, wind_dir, spd, gust,
               temp, clouds, weather, metar, airport)


# ─────────────────────────── 데이터 불러오기 ───────────────────────────
class WeatherDB:
    """공항별 METAR 관측값 저장소. 필요한 날짜는 자동으로 받아서 캐시에 저장."""

    def __init__(self, cache_dir: str | Path = "weather_cache", pause_sec: float = 2.0):
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.pause_sec = pause_sec          # 요청 사이 쉬는 시간 (IEM 부담 줄이기)
        self._days: dict = {}               # (공항, date) → [Obs]

    def load(self, airports: Iterable[str] | str, start: date, end: date) -> None:
        """start~end(포함) 날짜를 미리 받아 둠. 공항당 요청 1번으로 기간 전체를 받음."""
        if isinstance(airports, str):
            airports = [airports]
        for ap in airports:
            ap = _check_airport(ap)
            days = [start + timedelta(d) for d in range((end - start).days + 1)]
            missing = [d for d in days
                       if (ap, d) not in self._days and not self._cache_file(ap, d).exists()]
            if missing:
                self._download(ap, min(missing), max(missing))
            for d in days:
                self._day(ap, d)

    def observations(self, airport: str, start: datetime, end: datetime) -> list:
        """start~end(UTC, 양 끝 포함) 사이 관측값 리스트 (시간순)"""
        start, end = as_utc(start), as_utc(end)
        ap = _check_airport(airport)
        out = []
        d = start.date()
        while d <= end.date():
            out += [o for o in self._day(ap, d) if start <= o.time <= end]
            d += timedelta(1)
        return out

    def observation(self, airport: str, when: datetime) -> Obs:
        """when(UTC) 시각에 유효한 관측값 (같거나 바로 앞 관측)"""
        when = as_utc(when)
        obs = self.observations(airport, when - timedelta(hours=6), when)
        if not obs:
            raise LookupError(f"{airport} {when:%Y-%m-%d %H:%M}Z 이전 6시간 안에 관측값 없음")
        return obs[-1]

    def first_time(self, airport: str, start: datetime, end: datetime,
                   condition: Callable[[Obs], bool]) -> Optional[datetime]:
        """start~end 사이에서 condition(o)이 처음 True인 관측 시각. 없으면 None"""
        for o in self.observations(airport, start, end):
            if condition(o):
                return o.time
        return None

    @staticmethod
    def local_to_utc(airport: str, local: datetime) -> datetime:
        """공항 현지 시각(tzinfo 없음) → UTC"""
        return local.replace(tzinfo=_zone(airport)).astimezone(UTC)

    # ── 내부 ──
    def _cache_file(self, ap: str, d: date) -> Path:
        return self.cache / f"{ap}_{d:%Y-%m-%d}.csv"

    def _day(self, ap: str, d: date) -> list:
        key = (ap, d)
        if key not in self._days:
            f = self._cache_file(ap, d)
            if not f.exists():
                self._download(ap, d, d)
            if key not in self._days:      # 오늘 이후 날짜는 _download가 메모리에 바로 넣음
                self._days[key] = _parse_csv(f.read_text(encoding="utf-8"), ap)
        return self._days[key]

    def _download(self, ap: str, start: date, end: date) -> None:
        station = AIRPORTS[ap][0]
        stop = end + timedelta(1)
        params = (
            f"station={station}&data=sknt&data=gust&data=vsby&data=tmpc&data=metar"
            f"&year1={start.year}&month1={start.month}&day1={start.day}&hour1=0"
            f"&year2={stop.year}&month2={stop.month}&day2={stop.day}&hour2=0"
            "&tz=Etc/UTC&format=onlycomma&latlon=no&missing=M&report_type=3"
        )
        text = _fetch(f"{IEM_URL}?{params}")
        time.sleep(self.pause_sec)
        lines = text.splitlines()
        if not lines or not lines[0].startswith("station"):
            raise RuntimeError(f"IEM 응답이 예상과 다름: {text[:200]!r}")
        header, rows = lines[0], lines[1:]
        by_day = {start + timedelta(k): [] for k in range((end - start).days + 1)}
        for row in rows:
            try:
                d = datetime.strptime(row.split(",")[1][:10], "%Y-%m-%d").date()
            except (IndexError, ValueError):
                continue
            if d in by_day:
                by_day[d].append(row)
        today = datetime.now(UTC).date()
        for d, day_rows in by_day.items():
            body = "\n".join([header] + day_rows) + "\n"
            if d >= today:
                # 오늘·미래 날짜는 아직 관측이 다 안 쌓였으므로 파일로 저장하지 않고 메모리에만 둠
                self._days[(ap, d)] = _parse_csv(body, ap)
            else:
                self._cache_file(ap, d).write_text(body, encoding="utf-8")
                self._days.pop((ap, d), None)


def _fetch(url: str, tries: int = 6) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "airport-weather-sim/1.0"})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
        except (urllib.error.URLError, ConnectionError, TimeoutError, http.client.IncompleteRead):
            # 받는 도중 연결이 끊겨도 (WinError 10054 등) 잠시 쉬고 다시 시도
            if k == tries - 1:
                raise
        time.sleep(10 * (k + 1))     # 10, 20, 30 ... 초 쉬고 재시도
    raise RuntimeError("unreachable")


def _parse_csv(text: str, airport: str = "") -> list:
    obs = []
    for row in csv.DictReader(io.StringIO(text)):
        metar = row.get("metar") or ""
        sknt, gust, vsby = _num(row.get("sknt")), _num(row.get("gust")), _num(row.get("vsby"))
        wind_dir, weather, clouds, m_temp = _parse_metar_body(metar)
        temp = _num(row.get("tmpc"))
        obs.append(Obs(
            time=datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC),
            vis_m=CLEAR_VIS_M if ("CAVOK" in metar or vsby is None) else vsby * MI_TO_M,
            wind_dir=wind_dir,
            wind_kt=sknt or 0.0,
            gust_kt=gust,
            temp_c=temp if temp is not None else m_temp,
            clouds=clouds,
            weather=weather,
            metar=metar,
            airport=airport,
        ))
    obs.sort(key=lambda o: o.time)
    return obs


def _num(v):
    return None if v in (None, "", "M") else float(v)


def as_utc(dt: datetime) -> datetime:
    """tzinfo 없으면 UTC로 간주, 있으면 UTC로 변환"""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _check_airport(ap: str) -> str:
    ap = ap.upper()
    if ap not in AIRPORTS:
        raise KeyError(f"모르는 공항 코드 {ap}. 가능한 값: {', '.join(AIRPORTS)}")
    return ap


def _zone(ap: str):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        return ZoneInfo(AIRPORTS[_check_airport(ap)][1])
    except ZoneInfoNotFoundError:
        raise RuntimeError("시간대 정보가 없습니다. Windows라면 `pip install tzdata` 후 다시 실행") from None


def format_obs(o: Obs) -> str:
    """관측값 한 줄 요약 (화면 출력용)"""
    wd = "VRB" if o.wind_dir is None else f"{o.wind_dir:03d}°"
    g = f"G{o.gust_kt:.0f}" if o.gust_kt else ""
    ceil = o.ceiling_ft if o.ceiling_ft is not None else "-"
    temp = o.temp_c if o.temp_c is not None else "-"
    return (f"{o.time:%H:%M}Z  {wd} {o.wind_kt:.0f}{g}kt  시정 {o.vis_m:>6.0f}m  운고 {ceil:>5}ft  "
            f"{temp:>5}°C  {' '.join(o.wx) or '-':<12} {o.flight_category:<4}")


# ─────────────────────────── 명령줄 ───────────────────────────
def _main(argv: list) -> None:
    if len(argv) < 2 or argv[1] not in ("download", "show"):
        print(__doc__)
        return
    db = WeatherDB()
    if argv[1] == "download":
        start, end = date.fromisoformat(argv[2]), date.fromisoformat(argv[3])
        for ap in argv[4:] or list(AIRPORTS):
            db.load(ap, start, end)
            print(f"{ap}: {start}~{end} 저장 완료 → {db.cache}/")
    else:
        ap, d = argv[2], date.fromisoformat(argv[3])
        day0 = datetime(d.year, d.month, d.day)
        for o in db.observations(ap, day0, day0 + timedelta(hours=23, minutes=59)):
            print(format_obs(o))


if __name__ == "__main__":
    _main(sys.argv)
