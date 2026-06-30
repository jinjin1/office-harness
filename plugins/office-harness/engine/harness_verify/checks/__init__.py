"""The verifier menu — six checks, dispatched by id from config["checks"].

핵심 철학: 재계산만이 검증이 아니다. 숫자는 재계산으로, 산문은 출처-스팬으로,
누락은 커버리지로, 형식은 스키마로, 분류는 집합소속으로, 다중소스는 신선도로 —
질적 태스크도 가능한 만큼은 결정론 게이트를 갖는다.
"""

from . import (citation, coverage, freshness, membership, numeric,
               numeric_closure, schema)

CHECKS = {
    "numeric_recompute": numeric.run,       # ① 숫자 재계산 + 방향-모순
    "citation": citation.run,               # ② 출처-스팬 추적
    "coverage": coverage.run,               # ③ 커버리지 게이트
    "schema": schema.run,                   # ④ 스키마/형식 가드
    "membership": membership.run,           # ⑤ 집합소속 & 정의버전
    "freshness": freshness.run,             # ⑥ 신선도 & 조인-무결성
    "numeric_closure": numeric_closure.run, # ⑦ 파생뷰 numeric-closure
}

__all__ = ["CHECKS"]
