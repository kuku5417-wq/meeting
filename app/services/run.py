"""회의 진행 · 종결 · 지시사항 — M12 (2026-10-23, F12·F13·F20, 최종 시안 design/mockups/v2m-meeting-run).

- 안건은 그 회의의 **최신 발행본**(meeting_version)이다. 발행 전이면 진행하지 않는다(「먼저 발행」 안내).
- 안건마다 「기록하고 다음」 한 번에 코멘트·결정·지시·종결 승인/보류를 남긴다. 기록은 이슈 쪽에 쌓인다:
  코멘트·결정 = meeting_comment(kind), 결정은 이슈의 「결정 필요」 칸을 비운다(ai_field_log 에 사람 값으로 남음),
  지시 = directive(다음 주 담당 부서 회의자료 맨 위), 종결 승인 = 사례 카드(promotion.approve).
- 이슈의 주간 한 줄(block_history)에는 회의 기록을 섞지 않는다 — 한 줄은 작성자가 쓰는 진행 상황이다.
- 종결 승인은 부서 현안 공유회에서만(원칙 7). 기획 주관자는 홈에서 언제든(같은 approve/hold).
- 확인 창 대신 되돌리기: 종결 승인·보류는 `undo_close` 로 되돌린다(사례 카드 삭제, 요청 상태로).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m
from app import settings
from app.services import closure as cl
from app.services import promotion
from app.services import studio as st
from app.services import weeks
from app.services import writing as w

TEXT_MAX = 1000


class RunError(w.WriteError):
    """화면에 그대로 보여줄 한국어 사유."""


def next_week(week_id: str) -> str:
    return weeks.shift(week_id, 1).id


def published_deck(s: Session, mt: m.Meeting) -> dict:
    d = st.version_deck(st.latest_version(s, mt))
    if d is None:
        raise RunError("아직 발행하지 않은 회의입니다. 스튜디오에서 발행한 뒤 회의를 시작해주세요.")
    return d


def start(s: Session, mt: m.Meeting) -> None:
    """진행 화면을 처음 연 때 = 회의 시작.

    S6 — 그 회의 줄이 내 파일에 없으면(부서 PC 가 공유회 진행 화면을 열었다) **조용히 넘어간다**:
    화면을 **여는** 길이라 막으면 볼 수조차 없고, 시작 시각은 진행자 PC 가 적는다.
    """
    if mt.held_at is None and st.may_edit_row(s, mt):
        mt.held_at = datetime.now()
        s.flush()


def _deck_ids(d: dict) -> set[str]:
    return set(st.deck_block_ids(d))


def records(s: Session, mt: m.Meeting, d: dict) -> dict[str, dict]:
    """이 회의에서 이슈마다 남긴 것 — 진행 화면의 ✓ 와 카드 채움에 쓴다."""
    out: dict[str, dict] = {}
    for bid in _deck_ids(d):
        out[bid] = {"comments": [], "decision": "", "directives": [], "close": "", "closure_id": None}
    for c in s.scalars(select(m.MeetingComment).where(m.MeetingComment.meeting_id == mt.id).order_by(m.MeetingComment.id)):
        r = out.get(c.block_id)
        if r is None:
            continue
        if c.kind == "decision":
            r["decision"] = c.text
        else:
            r["comments"].append(c.text)
    for dv in s.scalars(select(m.Directive).where(m.Directive.meeting_id == mt.id,
                                                  m.Directive.reports_id.is_(None))   # S6 — 보고 줄은 지시가 아니다
                        .order_by(m.Directive.id)):
        if dv.block_id in out:
            out[dv.block_id]["directives"].append(dv.text)
    for bid, r in out.items():
        c = cl.latest(s, bid)           # 결정 ⑩-a — 승인·보류가 **새 줄**이라 가장 늦은 줄이 지금 결정이다
        if c is None:
            continue
        if c.decision == "대기":
            r["closure_id"] = c.id
        elif c.decided_week_id == mt.week_id:
            r["close"] = c.decision
    return out


def record(s: Session, mt: m.Meeting, block_id: str, comment: str = "", decision: str = "",
           directive: dict | None = None, close: str = "", cause: str = "") -> list[str]:
    """한 안건의 기록을 한 번에 — 남긴 것의 이름 목록(「코멘트」·「결정」·…)."""
    if mt.status == "종료":
        raise RunError("끝난 회의입니다. 기록을 더할 수 없습니다.")
    if close in ("ok", "hold") and mt.kind != "share":
        raise RunError("종결 승인·보류는 부서 현안 공유회에서 합니다(기획 주관자는 홈에서).")
    d = published_deck(s, mt)
    b = s.get(m.Block, block_id)
    if b is None or block_id not in _deck_ids(d):
        raise RunError("이 회의 안건이 아닌 이슈입니다. 화면을 새로 고쳐주세요.")
    done: list[str] = []
    comment, decision = (comment or "").strip(), (decision or "").strip()
    if len(comment) > TEXT_MAX or len(decision) > TEXT_MAX:
        raise RunError(f"코멘트·결정은 {TEXT_MAX}자 이내로 적어주세요.")
    if comment:
        s.add(m.MeetingComment(meeting_id=mt.id, block_id=b.id, text=comment, kind="comment"))
        done.append("코멘트")
    if decision:
        old = (b.decision_needed or "").strip()
        s.add(m.MeetingComment(meeting_id=mt.id, block_id=b.id, kind="decision",
                               text=decision + (f" (결정 필요였던 것: {old})" if old else "")))
        if old:
            w.update_block(s, b, "decision_needed", "")          # 결정하면 칸을 비운다 — 이전 값은 ai_field_log·회의 기록에
        done.append("결정")
    if directive and (directive.get("text") or "").strip():
        add_directive(s, mt, str(directive.get("text")), str(directive.get("dept_id") or b.owner_department_id),
                      str(directive.get("due") or next_week(mt.week_id)), b.id)
        done.append("지시")
    if close in ("ok", "hold"):
        c = cl.pending(s, b.id)
        if c is None:
            raise RunError(f"{b.id} 는 종결 요청이 없습니다.")
        if close == "ok":
            promotion.approve(s, c, mt.week_id, cause or b.cause_text or "")
            done.append("종결 승인")
        else:
            promotion.hold(s, c, mt.week_id, comment)
            done.append("보류")
    s.flush()
    return done


def undo_close(s: Session, block_id: str, week_id: str) -> None:
    """종결 승인·보류 되돌리기 — 요청 상태로 돌리고, 승인으로 만든 사례 카드는 지운다(그 주에 결정한 것만).

    결정 ⑩-a 로 결정은 **새 줄**이 됐다. 되돌리기는 그 **결정 줄을 지운다** — 요청 줄이 그대로 남아 다시
    「대기」가 된다. 「대기」를 한 줄 더 쌓는 방법은 쓰지 않는다: 승인 줄이 남아 회의자료의
    「이번 주 종결」·종결 수에 계속 잡힌다(2026-11-30 리뷰 지적).
    **결정 ⑩-a 앞에 쌓인 줄은 요청과 결정이 한 줄**이다(승인이 요청 줄을 고쳐 썼다 — 운영 DB·시연 데이터).
    그 줄을 지우면 조치 내용과 요청자가 사라지고 블록이 갇힌다. 그래서 **앞에 요청 줄이 없으면
    옛 방식대로 그 줄을 「대기」로 되돌린다**(두 번째 리뷰 지적).
    결정 줄은 **결정한 PC 의 파일**에 있다. 승인·보류는 공유회·기획(공용)만 하므로(원칙 7)
    되돌리기도 그 PC 에서 한다 — 아닌 PC 에서는 누구에게 요청할지 알려 준다.
    """
    from modules import store
    rows = cl.rows(s, block_id)
    c = rows[-1] if rows else None
    if c is None or c.decision == "대기" or c.decided_week_id != week_id:
        raise RunError("되돌릴 종결 결정이 없습니다.")
    if not store.may_write(store.SHARED):
        raise RunError(store.readonly_reason(store.SHARED, f"{block_id} 의 종결 결정 되돌리기"))
    b = s.get(m.Block, block_id)
    split_rows = len(rows) >= 2 and rows[-2].decision == "대기"
    if not split_rows and not w.may_edit_block(s, b):
        # 옛 한 줄은 **부서 파일**에 있다(요청 줄이기도 하다) — 공용 PC 는 그 줄을 고칠 수 없다.
        # S5 이전 스크립트가 옛 한 줄을 요청(부서) + 결정(공용) 두 줄로 나누면 이 길로 오지 않는다.
        raise RunError(f"{block_id} 의 종결 줄이 결정 ⑩-a 앞 모양(요청 + 결정 한 줄)입니다. "
                       f"{store.owner_label(w.current_dept(s, b))} PC 에서 되돌려주세요")
    if c.decision == "승인":
        for card in s.scalars(select(m.CaseCard).where(m.CaseCard.block_id == block_id, m.CaseCard.approved_week_id == week_id)):
            s.delete(card)
    if split_rows:
        s.delete(c)                         # 요청 줄이 따로 남아 있다 — 결정 줄만 지운다
    else:                                   # 옛 한 줄(요청 + 결정) — 지우면 조치 내용이 사라진다
        c.decision, c.decided_week_id, c.decided_at = "대기", None, None
    if w.may_edit_block(s, b):              # 이력·상태는 부서 소유 — 남의 파일 줄은 고칠 수 없다
        last = s.scalar(select(m.BlockHistory).where(m.BlockHistory.block_id == block_id, m.BlockHistory.week_id == week_id)
                        .order_by(m.BlockHistory.id.desc()).limit(1))
        if last is not None and (last.note or "").startswith(("회의 종결 승인", "회의 보류")):
            s.delete(last)
        b.status = "종결요청"
    s.flush()


def require_meeting_row(s: Session, mt: m.Meeting, what: str) -> None:
    """회의 **줄**을 고치는 자리 — 못 고치면 한국어로 안내한다 (S6).

    공유회·팀장 회의 줄은 공용 소유이고, 부서 자료 줄은 **그 줄을 만든 PC** 의 파일에 있다.
    막지 않으면 UPDATE 가 0행이 되어 `StaleDataError` 로 터진다.
    """
    from modules import store
    own = st.item_owner(mt)
    kind = st.KINDS.get(mt.kind, mt.kind)
    if not store.may_write(own):
        raise RunError(store.readonly_reason(own, f"{kind} {what}"))
    if not store.row_is_mine(s, "meeting", "id", mt.id):
        raise RunError(store.row_reason(own, f"{kind} {what}"))


def finish(s: Session, mt: m.Meeting) -> None:
    published_deck(s, mt)
    require_meeting_row(s, mt, "종료")       # S6 — 회의 줄은 진행자(그 줄을 가진 PC)가 닫는다
    mt.status = "종료"
    s.flush()


# ── 지시사항 ────────────────────────────────────────────
# **결정 ⑩-b ㉯ (M17 S6)** — 지시사항은 소유가 **줄마다** 갈린다: 만드는 것은 진행자(공용 파일),
# **완료 보고는 그 부서**다. 부서 PC 는 공용 파일의 줄을 고칠 수 없으므로(파일을 넘는 UPDATE 는 0행)
# 완료 보고를 **그 지시를 가리키는 새 줄**(`reports_id`)로 자기 파일에 쌓고, 읽을 때 합친다
# (`closure` 와 같은 추가 전용 모양 — 결정 ⑩-a). single 모드와 공용 PC 는 **지금처럼 그 줄을 고친다**.
def add_directive(s: Session, mt: m.Meeting, text: str, dept_id: str, due_week_id: str, block_id: str | None = None) -> m.Directive:
    from modules import store
    text = (text or "").strip()
    if not text:
        raise RunError("지시 내용을 적어주세요.")
    if len(text) > 500:
        raise RunError("지시는 500자 이내로 적어주세요.")
    if s.get(m.Department, dept_id) is None:
        raise RunError("지시를 받을 부서를 골라주세요.")
    if weeks.parse(due_week_id) is None:
        raise RunError("기한 주차 형식이 맞지 않습니다. 2026-W44 처럼 적어주세요.")
    if not store.may_write(store.SHARED):       # 지시는 회의 진행자(기획)가 만든다(원칙 7 과 같은 결)
        raise RunError(store.readonly_reason(store.SHARED, "지시사항 만들기"))
    dv = m.Directive(meeting_id=mt.id, block_id=block_id, dept_id=dept_id, text=text, due_week_id=due_week_id)
    s.add(dv)
    s.flush()
    return dv


def reports(s: Session, dv: m.Directive) -> list[m.Directive]:
    """그 지시의 **완료 보고 줄**들 — 오래된 것부터(부서 파일에 쌓인다, S6)."""
    if dv.id is None:
        return []
    return list(s.scalars(select(m.Directive).where(m.Directive.reports_id == dv.id)
                          .order_by(m.Directive.created_at, m.Directive.id)))


def directive_state(s: Session, dv: m.Directive) -> tuple[str, str, str | None]:
    """지금 상태 — (상태, 완료 보고, 완료 주차). 부서가 쌓은 **마지막 보고**가 이긴다 (S6).

    보고 줄이 없으면 지시 줄의 칸 그대로다(single 모드·공용 PC 가 직접 적은 경우 — 지금 동작).
    """
    xs = reports(s, dv)
    if not xs:
        return dv.status, dv.done_note, dv.done_week_id
    last = xs[-1]
    return last.status, last.done_note, last.done_week_id


def complete_directive(s: Session, dv: m.Directive, note: str, week_id: str) -> None:
    """한 줄 보고로 완료 — 그 지시 줄이 내 파일이면 그 자리에서, 아니면 **새 보고 줄**로(S6)."""
    from modules import store
    note = (note or "").strip()
    if not note:
        raise RunError("완료 보고를 한 줄 적어주세요.")
    if dv.reports_id:
        raise RunError("이미 완료 보고 줄입니다. 화면을 새로 고쳐주세요.")
    if directive_state(s, dv)[0] == "완료":
        raise RunError("이미 완료 보고한 지시사항입니다. 화면을 새로 고쳐주세요.")
    # 보고 줄이 한 번이라도 쌓였으면 **그 줄들이 정본**이다(마지막 줄이 이긴다) — 지시 줄을 고쳐도
    # 화면이 바뀌지 않으므로, 그때는 내 파일이어도 **새 줄로** 쌓는다(2026-11-30 2차 리뷰 지적).
    if not reports(s, dv) and store.row_is_mine(s, "directive", "id", dv.id):
        dv.status, dv.done_note, dv.done_week_id = "완료", note[:500], week_id
        s.flush()
        return
    if not store.may_write(dv.dept_id):         # 남의 부서 지시는 그 부서가 보고한다
        raise RunError(store.readonly_reason(dv.dept_id, f"지시사항 「{dv.text[:20]}」의 완료 보고"))
    s.add(m.Directive(meeting_id=dv.meeting_id, block_id=dv.block_id, dept_id=dv.dept_id, text=dv.text,
                      due_week_id=dv.due_week_id, status="완료", done_note=note[:500],
                      done_week_id=week_id, reports_id=dv.id, created_at=_report_at(s, dv)))
    s.flush()


def _report_at(s: Session, dv: m.Directive) -> datetime:
    """보고 줄에 적을 시각 — **앞 줄보다 반드시 늦게**(PC 시계가 어긋나도 순서가 뒤집히지 않게).

    `closure.next_at` 과 같은 뜻이다 — 순서는 시계가 아니라 **인과**로 정한다.
    """
    now = datetime.now()
    xs = reports(s, dv)
    at = xs[-1].created_at if xs else dv.created_at
    return now if at is None or now > at else at + timedelta(seconds=1)


def reopen_directive(s: Session, dv: m.Directive) -> None:
    """되돌리기 — 보고가 쌓여 있으면 **「열림」 줄을 하나 더 쌓는다**(지우지 않는다, S6).

    결정 ⑩-a 와 같은 결이다: 보고는 추가 전용이고 「지금 상태」는 **마지막 줄**이다(`directive_state`).
    지우면 ① 보고 이력이 사라지고 ② 두 PC 가 보고를 쌓은 경우 내 줄만 지워져 상태가 「완료」로 남는데
    화면에는 되돌린 것처럼 보인다(2026-11-30 리뷰 지적).
    """
    from modules import store
    if dv.reports_id:
        raise RunError("완료 보고 줄은 되돌리지 않습니다. 지시사항에서 되돌려주세요.")
    if reports(s, dv):
        if not store.may_write(dv.dept_id):     # 보고를 되돌리는 것은 **보고한 부서**다
            raise RunError(store.readonly_reason(dv.dept_id, f"지시사항 「{dv.text[:20]}」의 완료 보고"))
        s.add(m.Directive(meeting_id=dv.meeting_id, block_id=dv.block_id, dept_id=dv.dept_id, text=dv.text,
                          due_week_id=dv.due_week_id, status="열림", done_note="", done_week_id=None,
                          reports_id=dv.id, created_at=_report_at(s, dv)))
        s.flush()
        return
    if not store.row_is_mine(s, "directive", "id", dv.id):   # 보고가 없으면 지시 줄 자체를 되돌린다
        raise RunError(store.readonly_reason(store.SHARED, f"지시사항 「{dv.text[:20]}」 되돌리기"))
    dv.status, dv.done_note, dv.done_week_id = "열림", "", None
    s.flush()


def directive_json(s: Session, dv: m.Directive, week_id: str) -> dict:
    src = s.get(m.Meeting, dv.meeting_id)
    dept = s.get(m.Department, dv.dept_id)
    status, done_note, _done_week = directive_state(s, dv)       # S6 — 부서가 쌓은 보고를 합쳐 본다
    return {"id": dv.id, "text": dv.text, "dept_id": dv.dept_id, "dept": dept.name if dept else dv.dept_id, "due": dv.due_week_id,
            "late": status == "열림" and dv.due_week_id < week_id, "status": status, "done_note": done_note,
            "block_id": dv.block_id or "", "src": src.title if src else ""}


def directives_for(s: Session, mt: m.Meeting) -> list[dict]:
    """회의자료 맨 위 「지난 지시사항」 — 부서 자료면 그 부서가 받은 것, 그 밖의 회의면 같은 갈래 지난 회의에서 나온 것.
    열린 것 + 이번 주에 완료한 것(완료 보고를 회의에서 보도록).

    S6 — 완료 보고는 **따로 쌓인 줄**이라 목록에는 지시 줄만 올리고(`reports_id` 가 빈 줄),
    열림·완료는 `directive_state` 로 가린다(지시 줄의 칸은 보고가 있으면 낡은 값이다).
    """
    q = select(m.Directive).where(m.Directive.reports_id.is_(None))
    if mt.kind == "dept":
        q = q.where(m.Directive.dept_id == mt.owner_dept_id)
    else:
        earlier = select(m.Meeting.id).where(m.Meeting.kind == mt.kind, m.Meeting.week_id < mt.week_id)
        q = q.where(m.Directive.meeting_id.in_(earlier))
    out = []
    for dv in s.scalars(q.order_by(m.Directive.due_week_id, m.Directive.id)):
        status, _note, done_week = directive_state(s, dv)
        if status == "열림" or done_week == mt.week_id:
            out.append(directive_json(s, dv, mt.week_id))
    return out


def open_directives(s: Session, dept_id: str, week_id: str) -> list[dict]:
    q = (select(m.Directive).where(m.Directive.dept_id == dept_id, m.Directive.reports_id.is_(None))
         .order_by(m.Directive.due_week_id, m.Directive.id))
    return [directive_json(s, dv, week_id) for dv in s.scalars(q)
            if directive_state(s, dv)[0] == "열림"]


# ── 진행 화면 상태 ──────────────────────────────────────
def state(s: Session, mt: m.Meeting) -> dict:
    d = published_deck(s, mt)
    v = st.latest_version(s, mt)
    return {"deck": d, "meeting": {"id": mt.id, "title": mt.title, "kind": mt.kind, "status": mt.status, "week": mt.week_id,
                                   "version": v.version, "published_at": v.published_at.strftime("%m/%d %H:%M")},
            "records": records(s, mt, d), "can_close": mt.kind == "share", "next_week": next_week(mt.week_id),
            "depts": [{"id": x.id, "name": x.name} for x in s.scalars(select(m.Department).order_by(m.Department.order_no))],
            "long_weeks": settings.LONG_OPEN_WEEKS}
