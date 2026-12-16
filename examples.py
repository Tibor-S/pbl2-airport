"""날씨 모듈 사용 예시 — 알고리즘 팀이 자기 판단 규칙을 만들 때 참고용

weather_data.py  : 날씨 가져오기 (WeatherDB, Obs, parse_metar)
weather_rules.py : 판단 (status, decide, default_rule, Verdict, GO/HOLD/CANCEL)

실행: python examples.py   (weather_data.py, weather_rules.py와 같은 폴더에서)
처음 실행 시 IEM에서 날씨를 받아 weather_cache/ 에 저장함.
"""
from datetime import date, datetime, timedelta

from weather_data import WeatherDB, parse_metar
from weather_rules import CANCEL, GO, HOLD, Verdict, decide, default_rule, status

db = WeatherDB()

# ── 예시 1. 관측값 꺼내 보기 ──────────────────────────────────────────
o = db.observation("LHR", datetime(2026, 12, 6, 8, 0))     # UTC
print("예시 1:", o.time, f"시정 {o.vis_m:.0f}m", f"바람 {o.wind_dir}°/{o.wind_kt:.0f}kt",
      f"운고 {o.ceiling_ft}ft", o.wx, o.flight_category)


# ── 예시 2. 기본 규칙 그대로 쓰기 ──────────────────────────────────────
r = status(db, "ICN", datetime(2026, 12, 6, 8, 0))
print("예시 2:", r.status, r.delay_min, r.depart_at, r.reason)


# ── 예시 3. 내 규칙 만들기: 활주로 방향 측풍 + 강한 눈이면 제빙 더 길게 ─────
# 구현 가정: 활주로 방향은 예시 값. 실제 값은 공항 자료(AIP)로 확인해서 넣을 것
RUNWAY_HEADING = {"ICN": 150, "LHR": 270}

def my_rule(o):
    if o.has("VA", "FC"):
        return Verdict(CANCEL, reason="화산재/토네이도")
    if o.vis_m < 550:                                        # 시정 기준을 더 엄격하게
        return Verdict(HOLD, reason=f"시정 {o.vis_m:.0f}m")
    if o.crosswind_kt(RUNWAY_HEADING.get(o.airport, 0)) > 35:  # 풍속 대신 측풍으로 (공항별 활주로)
        return Verdict(HOLD, reason="측풍")
    if o.has("TS", "SQ"):
        return Verdict(HOLD, reason="뇌우")
    if o.temp_c is not None and o.temp_c <= 3:
        if o.has("SN", min_intensity="+"):                   # 강한 눈 → 제빙 40분
            return Verdict(GO, 40, "강한 눈 제빙")
        if o.has("SN", "RA", "DZ", "FG", "FZ"):
            return Verdict(GO, 20, "제빙")
    return Verdict(GO)

r = status(db, "ICN", datetime(2026, 12, 6, 8, 0), rule=my_rule, max_wait=timedelta(hours=2))
print("예시 3:", r.status, r.delay_min, r.reason)


# ── 예시 4. 기본 규칙에 조건 하나만 덧붙이기 ─────────────────────────────
def default_plus_ceiling(o):
    if o.ceiling_ft is not None and o.ceiling_ft < 100:      # 운고 100 ft 미만이면 대기 추가
        return Verdict(HOLD, reason=f"운고 {o.ceiling_ft}ft")
    return default_rule(o)

print("예시 4:", status(db, "LHR", datetime(2026, 12, 6, 8, 0), rule=default_plus_ceiling))


# ── 예시 5. 도착 공항 날씨도 보기 ───────────────────────────────────────
dep = datetime(2026, 12, 6, 1, 0)                 # ICN 출발 (UTC)
flight_time = timedelta(hours=14, minutes=30)
d = status(db, "ICN", dep)
if d.status != "결항":
    a = status(db, "LHR", d.depart_at + flight_time)   # 출발이 늦어진 만큼 도착도 늦게 판단
    print("예시 5: 출발", d.status, d.delay_min, "/ 도착", a.status, a.delay_min)


# ── 예시 6. 조건이 처음 풀리는 시각 찾기 ────────────────────────────────
t = db.first_time("LHR", datetime(2026, 12, 6), datetime(2026, 12, 7), lambda o: o.flight_category == "VFR")
print("예시 6: LHR 처음 VFR 된 시각", t)


# ── 예시 7. 가짜 METAR로 규칙 테스트하기 (네트워크 없이) ──────────────────
fog = parse_metar("EGLL 060750Z 24005KT 0300 FG VV001 02/02 Q1012", datetime(2026, 12, 6, 7, 50))
clear = parse_metar("EGLL 060950Z 24005KT 9999 FEW020 05/02 Q1012", datetime(2026, 12, 6, 9, 50))
print("예시 7:", decide([fog, clear], datetime(2026, 12, 6, 8, 0)))


# ── 예시 8. 스케줄러에 붙이기 (속성 이름은 팀 코드에 맞게 바꿀 것) ──────────
def apply_weather(flights, rule=default_rule):
    """flights: dep_airport, dep_time(UTC), arr_time(UTC) 속성을 가진 객체 목록이라고 가정"""
    kept = []
    for f in flights:
        r = status(db, f.dep_airport, f.dep_time, rule=rule)
        if r.status == "결항":
            continue                                   # 배정 대상에서 제외
        f.dep_time += timedelta(minutes=r.delay_min)   # 출발 지연
        f.arr_time += timedelta(minutes=r.delay_min)   # 도착도 같이 지연
        kept.append(f)
    return kept
