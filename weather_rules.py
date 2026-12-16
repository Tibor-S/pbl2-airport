"""날씨 판단 — 관측값(Obs)으로 출발 가능 여부(정상·지연·결항)를 정함

날씨 데이터는 weather_data.py 에서 가져오고, 이 파일은 판단 규칙과 대기 처리만 담당.
외부 패키지 없이 파이썬 표준 라이브러리만 사용 (Python 3.9 이상).

──────────────── 사용법 ────────────────
    from datetime import datetime, timedelta
    from weather_data import WeatherDB
    from weather_rules import status, default_rule, Verdict, GO, HOLD, CANCEL

    db = WeatherDB()
    r = status(db, "ICN", datetime(2026, 12, 6, 8, 0))   # 기본 규칙, 출발 예정 시각은 UTC
    r.status      "정상" | "지연" | "결항"
    r.delay_min   지연 분 (결항이면 None)
    r.depart_at   실제 출발 시각 UTC (결항이면 None)
    r.reason      이유
    도착 판단도 도착 공항·도착 시각으로 똑같이 부르면 됨.

──────────────── 판단 규칙 직접 만들기 ────────────────
    규칙 = 관측값 하나(Obs)를 받아 Verdict를 돌려주는 함수.
      Verdict(GO)                    출발 가능
      Verdict(GO, 20, "제빙")        출발 가능, 20분 더 걸림
      Verdict(HOLD, reason="시정")   이 관측 동안은 못 뜸 → 다음 관측까지 기다림
      Verdict(CANCEL, reason="VA")   결항

    def my_rule(o):
        if o.has("VA"):        return Verdict(CANCEL, reason="화산재")
        if o.vis_m < 300:      return Verdict(HOLD, reason="시정")
        return Verdict(GO)

    r = status(db, "ICN", 출발시각, rule=my_rule)
    r = status(db, "ICN", 출발시각, max_wait=timedelta(hours=2))   # 대기 한도를 두고 싶을 때만 (넘으면 결항)
    관측값에서 쓸 수 있는 값과 함수(o.has 등)는 weather_data.py 설명 참고. 예시는 examples.py.

──────────────── 기본 규칙 default_rule (위에서부터 먼저 걸리는 것) ────────────────
    1. 공항 위 화산재(VA)·깔때기 구름/토네이도(FC)        → 결항
    2. 시정 400 m 미만                                   → 대기
    3. 평균 풍속·돌풍 중 큰 값 40 kt 이상                  → 대기
    4. 공항 위 뇌우(TS)·스콜(SQ)                          → 대기
    5. 기온 3 °C 이하 + 공항 위 눈·비·이슬비·안개·어는 강수  → 출발 가능, 제빙 20분
    6. 나머지                                            → 출발 가능
    대기는 시간 제한 없이 출발 가능한 관측이 나올 때까지 계속 (대기만으로는 결항되지 않음).
    근거: https://claude.ai/artifact/XZEMLaVXRf1iU2J2fnP6w2

──────────────── 명령줄 ────────────────
    python weather_rules.py check ICN "2026-12-06 08:00"     기본 규칙으로 출발 판단 (UTC)
    python weather_rules.py show ICN 2026-12-06              그날 관측값과 기본 규칙 판단 목록
"""
from __future__ import annotations

import sys
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from weather_data import Obs, WeatherDB, as_utc, format_obs

__all__ = ["GO", "HOLD", "CANCEL", "Verdict", "Result", "default_rule", "decide", "status"]

# 판단 결과 종류 (규칙 함수가 Verdict에 넣는 값)
GO, HOLD, CANCEL = "출발", "대기", "결항"

# 구현 가정: 기본 규칙의 기준값 (근거는 모듈 설명의 문서 참고)
VIS_MIN_M = 400                 # 시정 400 m 미만 → 대기
WIND_MAX_KT = 40                # 평균 풍속·돌풍 중 큰 값 40 kt 이상 → 대기
DEICE_TEMP_C = 3                # 3 °C 이하 + 강수/안개 → 제빙
DEICE_MIN = 20                  # 제빙 20분
MAX_WAIT: Optional[timedelta] = None   # 대기 한도 없음. 값을 주면 그보다 오래 대기할 때 결항
# 구현 가정: 한도가 없을 때 출발 시각 뒤로 이만큼까지만 관측을 찾음 (그 안에 출발 가능한 관측이 없으면 결항)
LOOKAHEAD = timedelta(hours=48)


@dataclass
class Verdict:
    """규칙 함수가 관측값 하나에 대해 내리는 판단"""
    action: str                 # GO | HOLD | CANCEL
    extra_min: int = 0          # GO일 때 추가로 걸리는 분 (예: 제빙)
    reason: str = ""


@dataclass
class Result:
    """출발 판단 최종 결과"""
    status: str                     # "정상" | "지연" | "결항"
    delay_min: Optional[int]        # 지연 분 (결항이면 None)
    depart_at: Optional[datetime]   # 실제 출발 시각 UTC (결항이면 None)
    reason: str


Rule = Callable[[Obs], Verdict]


def default_rule(o: Obs) -> Verdict:
    """설명 문서의 기본 규칙. 위에서부터 먼저 걸리는 것으로 판단"""
    if o.has("VA", "FC"):
        return Verdict(CANCEL, reason=f"화산재/토네이도 {' '.join(o.wx)}")
    if o.vis_m < VIS_MIN_M:
        return Verdict(HOLD, reason=f"시정 {o.vis_m:.0f}m")
    if o.wind_max_kt >= WIND_MAX_KT:
        return Verdict(HOLD, reason=f"바람 {o.wind_max_kt:.0f}kt")
    if o.has("TS", "SQ"):
        return Verdict(HOLD, reason=f"뇌우/스콜 {' '.join(o.wx)}")
    if (o.temp_c is not None and o.temp_c <= DEICE_TEMP_C
            and o.has("SN", "SG", "PL", "RA", "DZ", "FG", "FZ")):
        return Verdict(GO, DEICE_MIN, f"제빙 {o.temp_c:.0f}°C {' '.join(o.wx)}")
    return Verdict(GO)


def decide(obs: list, dep: datetime, rule: Rule = default_rule,
           max_wait: Optional[timedelta] = MAX_WAIT) -> Result:
    """시간순 관측 리스트와 출발 예정 시각(UTC)으로 최종 결과 계산.
    dep 직전 관측부터 rule을 적용하고, HOLD면 다음 관측으로 넘어감. max_wait를 주면 그보다 오래 대기할 때 결항."""
    dep = as_utc(dep)
    if not obs:
        raise ValueError("관측값이 없습니다")
    times = [o.time for o in obs]
    i = max(bisect_right(times, dep) - 1, 0)
    wait_reason = ""
    while i < len(obs):
        v = rule(obs[i])
        t = max(obs[i].time, dep)
        if max_wait is not None and t - dep > max_wait:
            return Result("결항", None, None, f"{wait_reason} 대기 한도 초과".strip())
        if v.action == CANCEL:
            return Result("결항", None, None, v.reason)
        if v.action == HOLD:
            wait_reason = wait_reason or v.reason
            i += 1
            continue
        if v.action != GO:
            raise ValueError(f"규칙이 알 수 없는 판단을 돌려줌: {v.action!r} (GO/HOLD/CANCEL 중 하나)")
        depart = t + timedelta(minutes=v.extra_min)
        delay = int((depart - dep).total_seconds() // 60)
        why = " + ".join(x for x in (wait_reason, v.reason if v.extra_min else "") if x)
        return Result("정상" if delay == 0 else "지연", delay, depart, why)
    return Result("결항", None, None, f"{wait_reason} 이후 관측값 없음".strip())


def status(db: WeatherDB, airport: str, dep: datetime, rule: Rule = default_rule,
           max_wait: Optional[timedelta] = MAX_WAIT) -> Result:
    """db에서 필요한 관측값을 꺼내 출발 예정 시각 dep(UTC)의 최종 결과 계산"""
    dep = as_utc(dep)
    obs = db.observations(airport, dep - timedelta(hours=6), dep + (max_wait if max_wait is not None else LOOKAHEAD) + timedelta(hours=1))
    return decide(obs, dep, rule, max_wait)


# ─────────────────────────── 명령줄 ───────────────────────────
def _main(argv: list) -> None:
    if len(argv) < 2 or argv[1] not in ("check", "show"):
        print(__doc__)
        return
    db = WeatherDB()
    if argv[1] == "check":
        ap, dep = argv[2], datetime.fromisoformat(argv[3])
        r = status(db, ap, dep)
        at = f"{r.depart_at:%Y-%m-%d %H:%M}Z" if r.depart_at else "-"
        print(f"{ap.upper()} {dep:%Y-%m-%d %H:%M}Z 출발 예정 → {r.status}, 지연 {r.delay_min}분, 출발 {at}, {r.reason}")
    else:
        ap, d = argv[2], date.fromisoformat(argv[3])
        day0 = datetime(d.year, d.month, d.day)
        for o in db.observations(ap, day0, day0 + timedelta(hours=23, minutes=59)):
            v = default_rule(o)
            extra = f" +{v.extra_min}분" if v.extra_min else ""
            print(f"{format_obs(o)} → {v.action}{extra} {v.reason}")


if __name__ == "__main__":
    _main(sys.argv)
