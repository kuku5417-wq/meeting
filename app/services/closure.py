"""종결 요청 (원칙 7 — 종결은 회의 승인으로만).

부서는 「종결 요청」까지만 한다. 조치 내용(`action_text`)이 없으면 요청할 수 없다 —
종결된 이슈가 곧 사례 카드(증상·원인·조치)가 되기 때문이다. 승인·보류는 M6 회의 화면에서 한다.

**결정 ⑩-a (2026-11-30, M17 S4) — `closure` 는 덧붙이기만 한다.**
요청 줄은 부서 파일에, 승인·보류는 공용 파일에 **새 줄**로 쌓인다(`promotion._decide`).
그래서 「지금 결정」은 칸 하나를 읽어서는 알 수 없고 **블록의 가장 늦은 줄**을 봐야 한다 —
이 모듈의 `latest`·`pending`·`decision_of`·`open_requests` 가 그 한 가지 방법이다.
요청 줄을 고치는 옛 방식이면 두 파일로 갈렸을 때 공용 PC 의 승인이 부서 파일 줄에 닿지 못해
**승인이 조용히 사라진다**(파일을 넘는 UPDATE 는 0행이 된다).

순서는 `created_at` 으로 매긴다 — 정수 `id` 는 **파일마다 따로** 늘어나므로 두 파일을 합쳐 보면
`id` 크기가 시간 순서가 아니다(합침 뷰가 남의 파일 줄에 밴드를 더하기도 한다).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app.services import carry_over as co
from app.services import writing as w

_EPOCH = datetime(1970, 1, 1)


def _order(c: m.Closure):
    """줄 순서 — 옛 줄은 `created_at` 이 비어 있어 가장 앞(= 가장 오래된 것)으로 둔다."""
    return (c.created_at or _EPOCH, c.id or 0)


def next_at(s: Session, block_id: str) -> datetime:
    """새 줄에 적을 시각 — **앞 줄보다 반드시 늦게** 둔다.

    줄을 쓰는 PC 가 서로 다르므로 시계가 어긋나면(부서 PC 가 공용 PC 보다 몇 분 빠르면) 승인 줄이
    요청 줄보다 **앞서** 보여 「대기」가 최신이 되고 승인이 사라진다(2026-11-30 리뷰 지적).
    순서는 시계가 아니라 **인과**(앞 줄 다음)로 정한다.
    """
    now = datetime.now()
    prev = latest(s, block_id)
    at = prev.created_at if prev is not None else None
    return now if at is None or now > at else at + timedelta(seconds=1)


def rows(s: Session, block_id: str) -> list[m.Closure]:
    """그 블록의 종결 줄 전부 — 오래된 것부터(요청 → 승인·보류 → 되돌림 …)."""
    return sorted(s.scalars(select(m.Closure).where(m.Closure.block_id == block_id)), key=_order)


def latest(s: Session, block_id: str) -> m.Closure | None:
    """가장 늦은 줄 = **지금 상태**. 없으면 None."""
    xs = rows(s, block_id)
    return xs[-1] if xs else None


def pending(s: Session, block_id: str) -> m.Closure | None:
    """승인·보류를 기다리는 요청 — 최신 줄이 「대기」일 때만."""
    c = latest(s, block_id)
    return c if c is not None and c.decision == "대기" else None


def decision_of(s: Session, block_id: str) -> str:
    """지금 결정 — "승인" · "보류" · "대기", 종결 줄이 없으면 ""."""
    c = latest(s, block_id)
    return c.decision if c is not None else ""


def effective_status(s: Session, block: m.Block) -> str:
    """결정이 말하는 블록 상태 — 블록 줄이 **남의 파일**에 있어 못 고칠 때도 화면이 맞게 보이도록.

    같은 PC 가 둘 다 쓸 수 있으면 `block.status` 와 같은 값이다(그래서 화면 동작이 지금과 같다).
    """
    return {"승인": "종결", "보류": "진행", "대기": "종결요청"}.get(decision_of(s, block.id)) or block.status


def open_requests(s: Session) -> list[m.Closure]:
    """승인을 기다리는 요청 전부(홈 「종결 요청」) — 블록마다 **최신 줄만** 보고 고른다.

    요청 줄은 승인 뒤에도 「대기」로 남아 있다(덧붙이기만 하므로). `decision == "대기"` 로
    통째로 긁으면 이미 승인된 것이 다시 올라온다.
    """
    best: dict[str, m.Closure] = {}
    for c in sorted(s.scalars(select(m.Closure)), key=_order):
        best[c.block_id] = c
    return sorted((c for c in best.values() if c.decision == "대기"), key=_order)


def request(s: Session, block: m.Block, week_id: str, action_text: str, person_id: int | None = None) -> m.Closure:
    if block.block_type not in w.TRACKED:
        raise w.WriteError("종결 요청은 이슈·문제점만 할 수 있습니다.")
    w.require_owner(s, block, f"이슈 {block.id} 의 종결 요청")
    # 블록 상태는 **부서 소유**라, 공용 PC 가 보류·승인한 뒤에는 「종결요청」으로 남아 있을 수 있다
    # (남의 파일 줄을 고치지 못해서다). 그때는 결정 줄이 정본이므로 다시 요청할 수 있어야 한다.
    if pending(s, block.id) or (block.status == "종결요청" and not decision_of(s, block.id)):
        raise w.WriteError("이미 종결 요청한 블록입니다. 회의에서 승인·보류를 기다립니다.")
    action_text = (action_text or "").strip()
    if not action_text:
        raise w.WriteError(f"{block.title or block.id}: 조치 내용을 적어야 종결 요청할 수 있습니다.")
    c = m.Closure(block_id=block.id, action_text=action_text, requested_by=person_id,
                  requested_week_id=week_id, decision="대기", created_at=next_at(s, block.id))
    s.add(c)
    block.status = "종결요청"
    s.add(m.AiFieldLog(block_id=block.id, field="status", ai_value=None, human_value="종결요청"))
    co.add_history(s, block, week_id, note=f"종결 요청 — {action_text}")
    s.flush()
    return c
