"""modules/store.py — 전환 지점: **저장 소유자**(결정 ⑩ · M17 S2, 2026-11-30).

결정 ⑩ = 「소유자별 파일 + 로컬에서 쓰고 원자적 게시」. 결정 ①(NAS 위 meeting.db 한 파일)을 대체한다.
계획 정본은 `docs/10_저장구조_변경계획.md` — 2장 소유자 지도, 3장 ATTACH 한도 10.

## 두 가지 모드

| 모드 | 언제 | 파일 |
|---|---|---|
| `single` | `MEETING_OWNER` 가 없을 때(기본) — 한 PC 로 쓰는 지금 방식, 사내 반입도 이 모드(`docs/09` §2-B) | `meeting.db` 하나 |
| `split`  | `MEETING_OWNER` 를 준 PC — 여러 PC 공유 | `store/shared.db` + `store/dept-<부서>.db` |

`single` 은 **지금 동작 그대로**다. 아래 가르기·뷰·쓰기 라우팅은 `split` 에서만 켜진다.

## split 모드의 생김새 (실측으로 확인한 SQLite 제약 위에 세웠다)

```
main  = store/_main.db   빈 닻 파일 — 표가 없다(ATTACH 를 걸기 위한 자리)
  dp  = store/dept-D3.db 부서 소유 표만
  co  = store/shared.db  공용 소유 표만
```

- **소유자가 하나인 표**(49개 중 46개)는 파일 하나에만 있다. SQLite 는 수식 없는 이름을
  `temp → main → 붙인 순서` 로 찾으므로 **기존 SQL·화면·템플릿이 한 글자도 바뀌지 않는다**.
- **양쪽에 나뉘는 표**(`alias` · `report_item` · `report_item_block`)는 두 파일에 다 있다.
  읽기는 **temp 합침 뷰**(UNION ALL)로 합쳐 보이고, 쓰기는 `before_cursor_execute` 가
  `INSERT INTO alias` → `INSERT INTO dp.alias` 로 **내 파일**을 가리키게 고친다.

실측으로 확인한 제약(이 설계가 이렇게 생긴 이유):

1. **트리거 안에서는 파일을 수식할 수 없다** — `qualified table names are not allowed on
   INSERT/UPDATE/DELETE within triggers`. 그래서 뷰에 INSTEAD OF 트리거로 쓰기를 돌리지 못한다.
2. **main 의 일반 뷰는 다른 파일을 못 본다** — `view alias cannot reference objects in database co`.
   그래서 합침 뷰는 **temp 뷰**다(연결마다 다시 만든다).
3. **파일을 넘는 외래키는 SQLite 가 못 본다** — `no such table: dp.department`.
   그래서 split 모드는 `PRAGMA foreign_keys = OFF` 다(제약 DDL 은 남지만 검사하지 않는다).

## S4 로 넘긴 것 (여기서 하지 않는다)

- **정수 PK 가 파일마다 1 부터 늘어난다** — 두 파일의 `alias.id` 가 같은 값일 수 있다(S4: ID 규칙).
- **남의 파일에 있는 줄은 고쳐지지 않는다** — 수식이 내 파일을 가리키므로 UPDATE 가 0행이 된다.
  S4 가 「요청」으로 안내한다. 지금은 `may_write()` 로 미리 막는 자리만 두었다(발견 3).
- `closure`(종결 요청=부서 / 승인=공용)는 **부서 소유로 둔다** — 지금 코드는 승인이 요청 줄을
  고치는 방식(`promotion._decide`)이라 두 파일로 가르면 승인이 조용히 사라진다. 관제에 보고했다.
"""
from __future__ import annotations

import re
from pathlib import Path

from config import paths as pc
from config import settings as cfg

SHARED = "공용"                 # 공용(기획·진행자) 소유자 키


class StoreReadOnly(PermissionError):
    """소유자가 아닌 PC 가 남의 파일에 쓰려 했다 — 메시지는 화면에 그대로 보여줄 한국어 한 줄."""


SCHEMA_DP = "dp"                # 붙이는 이름 — 부서 파일
SCHEMA_CO = "co"                # 붙이는 이름 — 공용 파일
SCHEMA_ALL = "all"              # 전체 검색 합본(S6) — 자리만

# ── 소유자 지도 (docs/10 2장) ────────────────────────────────────────────────
# 공용 — 기준정보. 발견 1: 이 표들은 **공용 소유자 PC 한 대만** 고친다
MASTER_TABLES = frozenset({
    "department", "person", "ship_type", "owner", "sister_group", "hull", "system", "maker",
    "equipment_model", "installed_equipment", "component", "test_item", "symptom_code", "cause_code",
    "app_setting",
})
# 공용 — 회의·판·승인
SHARED_ONLY = MASTER_TABLES | {
    "week", "meeting", "meeting_version", "meeting_comment", "directive", "meeting_candidate", "case_card",
    "edit_lock",        # 15-7 편집 잠금 — S3 에서 NAS 잠금 파일로 옮기면 이 표는 사라진다(발견 2)
}
# 부서 — 자기 작성물. `closure` 는 위 설명대로 부서 소유로 둔다(S4 에서 다시 본다)
DEPT_ONLY = frozenset({
    "section", "memo", "block", "section_block", "block_history", "block_event", "source_span",
    "ai_field_log", "block_table", "block_tag", "block_link", "photo", "photo_link", "annotation",
    "marker", "metric_def", "metric_value", "metric_table", "metric_cell", "import_job", "import_piece",
    "llm_call_log", "closure",
})
# 양쪽 — 두 파일에 다 있고, 읽기는 합침 뷰로 합친다
SPLIT_TABLES = ("alias", "report_item", "report_item_block")

# 발견 1 — **공용 소유자 PC 한 대만** 고치는 표. 아닌 PC 가 쓰려 하면 `StoreReadOnly` 로 막는다.
# `app_setting` 은 뺐다: 소유는 공용이지만 부서 화면(경보 일수·지표 평소 범위)이 쓰므로 막으면 그 화면이 죽는다.
# 소유자를 다시 정할지는 S4 에서 본다. `alias` 는 원칙 5 대로 부서도 더할 수 있어 여기 없다.
GUARDED_TABLES = MASTER_TABLES - {"app_setting"}


def owner_of(table: str) -> str:
    """표 하나의 소유자 — "공용" · "부서" · "양쪽"."""
    if table in SHARED_ONLY:
        return SHARED
    if table in DEPT_ONLY:
        return "부서"
    if table in SPLIT_TABLES:
        return "양쪽"
    raise KeyError(f"소유자 지도에 없는 표: {table} — docs/10 2장과 modules/store.py 를 함께 고치세요")


# ── 이 PC 는 누구인가 ───────────────────────────────────────────────────────
def owner_key() -> str | None:
    """`MEETING_OWNER` — "공용" 또는 부서 ID(D3 …). 비면 None = single 모드."""
    v = (cfg.value("MEETING_OWNER") or "").strip()
    if not v:
        return None
    return SHARED if v.lower() in ("공용", "shared", "co", "common") else v


def dept_key() -> str:
    """붙일 부서 파일의 부서 ID. `MEETING_DEPT` → (소유자가 부서면) 그 부서 → "공용"."""
    v = (cfg.value("MEETING_DEPT") or "").strip()
    if v:
        return v
    own = owner_key()
    return own if own and own != SHARED else SHARED


def mode() -> str:
    """"single" (지금 방식) 또는 "split" (소유자별 파일)."""
    return "split" if owner_key() else "single"


def is_split() -> bool:
    return mode() == "split"


def own_schema() -> str:
    """내가 **쓰는** 파일의 붙인 이름 — 양쪽에 나뉘는 표의 쓰기가 여기로 간다."""
    return SCHEMA_CO if owner_key() == SHARED else SCHEMA_DP


def dept_file_name(dept_id: str) -> str:
    """부서 파일 이름 — ASCII 로 둔다(NAS·압축·로그에서 안전하게).

    `MEETING_DEPT` 없는 공용 PC 는 `dept-none` 이다 — 공용 PC 도 **부서 표가 있는 파일 하나**는 붙여야
    `block`·`memo` 같은 이름이 풀려 기존 쿼리가 돈다(비어 있어도 된다). 8개 부서를 한꺼번에 보는 것은
    합본(S6)이 맡는다.
    """
    if not dept_id or dept_id == SHARED:
        return "dept-none"
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", dept_id)
    return f"dept-{safe}"


def attachments() -> list[tuple[str, Path]]:
    """split 모드에서 붙이는 파일 — 평소 **2개**(내 부서 + 공용, docs/10 3장 ATTACH 한도 10)."""
    if not is_split():
        return []
    return [(SCHEMA_DP, pc.owner_db_path(dept_file_name(dept_key()))),
            (SCHEMA_CO, pc.owner_db_path("shared"))]


def combined_attachment() -> tuple[str, Path] | None:
    """전체 검색용 **합본** — S6. 아직 만들지 않는다(자리만)."""
    return None


# ── 쓰기 권한 (발견 1·3) ────────────────────────────────────────────────────
def may_write(owner: str) -> bool:
    """이 PC 가 `owner`(SHARED 또는 부서 ID) 소유의 자료를 고칠 수 있는가."""
    if not is_split():
        return True              # single 모드 = 한 PC 가 전부 쓴다(지금 방식)
    return owner == owner_key()


def may_write_masters() -> bool:
    """발견 1 — 기준정보(호선·부서·선종…)는 공용 소유자 PC 한 대만 고친다."""
    return may_write(SHARED)


def readonly_reason(owner: str) -> str:
    """못 쓰는 이유 — 화면·로그에 그대로 쓰는 한국어 한 줄."""
    who = "공용(기획·진행자)" if owner == SHARED else f"{owner} 부서"
    return f"읽기만 - 이 자료는 {who} PC 에서만 고칩니다 (이 PC 소유자: {owner_key() or '단독'})"


def report_item_owner(owner_dept_id: str | None) -> str:
    """발견 3 — 회의자료 줄(`report_item`)의 소유자 = 그 **회의의 `owner_dept_id`**.

    값이 있으면 그 부서, 비어 있으면(팀장 정보회의·부서 현안 공유회) 공용.
    """
    return (owner_dept_id or "").strip() or SHARED


# ── 파일·표 만들기 ─────────────────────────────────────────────────────────
def tables_for(schema: str) -> tuple[str, ...]:
    """그 파일에 두는 표 이름 — 소유자 표 + 양쪽에 나뉘는 표."""
    own = SHARED_ONLY if schema == SCHEMA_CO else DEPT_ONLY
    return tuple(sorted(set(own) | set(SPLIT_TABLES)))


def prepare() -> None:
    """소유자별 파일을 만들고 그 파일의 표만 만든다(없는 것만 — 비파괴). `init_db()` 가 부른다."""
    if not is_split():
        return
    from sqlalchemy import create_engine

    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    for schema, path in attachments():
        path.parent.mkdir(parents=True, exist_ok=True)
        tables = [appdb.Base.metadata.tables[n] for n in tables_for(schema)]
        eng = create_engine(f"sqlite:///{path.as_posix()}")
        try:
            appdb._drop_changed_tables(eng)
            appdb.Base.metadata.create_all(eng, tables=tables)
            appdb._add_missing_columns(eng)
        finally:
            eng.dispose()


# 합침 뷰에서 **남의 파일** 줄의 정수 id 에 더해 주는 밴드 (S2 임시 조치, S4 의 ID 규칙이 대신한다).
# 두 파일의 정수 PK 가 둘 다 1 부터 늘어나 겹치면 ① 합침 뷰를 ORM 으로 읽을 때 두 줄이 한 객체로 접히고
# ② 그 객체를 고치면 **같은 id 의 남의 줄** 자리에 덮어쓸 수 있다(2026-11-30 리뷰 재현). 밴드를 더하면
# 읽기는 두 줄 다 보이고, 남의 줄을 고치려는 UPDATE 는 내 파일에서 0행이 되어 **엉뚱한 줄을 덮지 않는다**.
ID_BAND = 1_000_000_000
# 밴드를 같이 더해야 하는 참조 칸 — 같은 파일 안에서 가리키던 관계가 뷰에서도 이어지게.
BANDED_REFS = {"report_item_block": ("item_id",)}


def view_sql() -> list[str]:
    """양쪽에 나뉘는 표의 **temp 합침 뷰** — 연결마다 다시 만든다(temp 은 연결마다 따로다).

    temp 뷰가 수식 없는 이름을 가리므로 읽기는 합쳐 보이고, 쓰기는 `route_write` 가 수식해 비껀다.
    import 순서에 걸리지 않도록 **첫 연결 때**(모델이 모두 올라온 뒤) 부른다.
    """
    if not is_split():
        return []
    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    out: list[str] = []
    own, schemas = own_schema(), [s for s, _ in attachments()]
    for name in SPLIT_TABLES:
        banded = ("id",) + BANDED_REFS.get(name, ())
        parts = []
        for i, sch in enumerate(schemas):
            off = 0 if sch == own else ID_BAND * (i + 1)
            cols = ", ".join(
                (f'"{c.name}" + {off} AS "{c.name}"' if off and c.name in banded else f'"{c.name}"')
                for c in appdb.Base.metadata.tables[name].columns)
            parts.append(f'SELECT {cols} FROM {sch}."{name}"')
        out.append(f'CREATE TEMP VIEW IF NOT EXISTS "{name}" AS ' + " UNION ALL ".join(parts))
    return out


# ── 쓰기 라우팅 ────────────────────────────────────────────────────────────
_WRITE_RE = re.compile(
    r'^(\s*(?:INSERT(?:\s+OR\s+[A-Za-z]+)?\s+INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+[A-Za-z]+)?|DELETE\s+FROM))'
    r'\s+(")?([A-Za-z_][A-Za-z_0-9]*)(")?(?=[\s(]|$)', re.IGNORECASE)
# 느슨한 판정 — 「쓰는 문장인데 표 이름을 못 집었다」를 알아채려고 쓴다(CTE·주석 같은 모양).
# **문장 머리만** 본다 — 본문 아무 데나 찾으면 `SELECT … FOR UPDATE` 같은 읽기 문장을 잘못 막는다.
_LOOSE_HEAD_RE = re.compile(r'^\s*(?:/\*.*?\*/\s*|--[^\n]*\n\s*)*(INSERT|REPLACE|UPDATE|DELETE|WITH)\b',
                            re.IGNORECASE | re.DOTALL)
_LOOSE_WRITE_RE = re.compile(r'\b(?:INSERT\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\b', re.IGNORECASE)

FOREIGN_WRITES: dict[str, int] = {}     # 남의 소유 표에 쓴 횟수 — S4(쓰기 차례)가 쓸 실측 목록


def written_table(sql: str):
    """쓰는 문장이면 정규식 Match(앞부분·따옴표·표 이름), 아니면 None."""
    return _WRITE_RE.match(sql)


def looks_like_write(sql: str) -> bool:
    """표 이름을 집지 못했어도 쓰는 문장처럼 보이는가 — 가드를 비껴가는 모양을 잡는 그물."""
    mt = _LOOSE_HEAD_RE.match(sql)
    if mt is None:
        return False                                    # SELECT … 로 시작하면 읽기다
    if mt.group(1).upper() != "WITH":
        return True
    return bool(_LOOSE_WRITE_RE.search(sql[:400]))      # `WITH … INSERT` 처럼 CTE 뒤에 쓰기가 오는 모양


def route_write(sql: str) -> str:
    """양쪽에 나뉘는 표에 쓰는 문장이면 **내 파일**을 가리키게 수식한다. 그 밖은 그대로."""
    if not is_split():
        return sql
    mt = written_table(sql)
    if mt is None or mt.group(3) not in SPLIT_TABLES:
        return sql
    q = mt.group(2) or ""
    return f"{mt.group(1)} {own_schema()}.{q}{mt.group(3)}{q}" + sql[mt.end():]


def guard_write(sql: str) -> None:
    """발견 1 — 기준정보는 공용 소유자 PC 한 대만 고친다. 아닌 PC 면 여기서 멈춘다.

    막지 않으면 수식 없는 `INSERT INTO hull …` 이 **남의 공용 파일**에 조용히 들어가
    「한 파일 한 소유자」가 깨진다. S4 에서 화면 쪽 「요청」 안내로 바꾼다.

    표 이름을 못 집은 쓰기 문장은 **닫는다**(fail closed) — 모양이 달라 가드를 비껴가는 길을 남기지 않는다.
    """
    if not is_split():
        return
    mt = written_table(sql)
    if mt is None:
        if looks_like_write(sql):
            raise StoreReadOnly(
                "소유자별 파일에서 다룰 수 없는 모양의 쓰기 문장입니다 — modules/store.py 의 쓰기 판정에 "
                f"이 모양을 더해야 합니다: {sql.strip()[:120]}")
        return
    table = mt.group(3)
    if table in GUARDED_TABLES and not may_write_masters():
        raise StoreReadOnly(f"{readonly_reason(SHARED)} (기준정보 {table})")
    # 남의 소유 표에 쓰는 것은 아직 막지 않는다(막으면 지금 화면이 죽는다 — week·meeting 은 화면을 열 때 만들어진다).
    # 조용히 지나가지 않게 세어 두고 서버 창에 한 번 알린다. S4 의 「쓰기 차례」가 이 목록을 받는다.
    if table in SHARED_ONLY and not may_write_masters():
        FOREIGN_WRITES[table] = FOREIGN_WRITES.get(table, 0) + 1
        if FOREIGN_WRITES[table] == 1:
            print(f"[meeting] 주의: 공용 소유 표 {table} 에 이 PC(소유자 {owner_key()})가 씁니다 "
                  "- S4 쓰기 차례 전까지 공용 파일을 함께 씁니다", flush=True)


def prepare_statement(sql: str) -> str:
    """문장 하나를 보낼 준비 — 못 쓰는 표면 막고, 양쪽 표면 내 파일을 가리키게 고친다."""
    guard_write(sql)
    return route_write(sql)


_views_memo: list[str] | None = None


def install(engine) -> None:
    """엔진에 split 모드 배선 — 연결마다 ATTACH·합침 뷰, 문장마다 쓰기 라우팅.

    합침 뷰 SQL 은 **첫 연결 때** 만든다 — `app/db.py` 가 import 되는 중에 모델 표를 읽으면
    `app.models` 를 `app.db` 보다 먼저 import 한 경로에서 `KeyError: 'alias'` 로 죽는다(리뷰 지적).
    """
    if not is_split():
        return
    from sqlalchemy import event

    global _views_memo
    _views_memo = None          # 엔진마다 다시 만든다(시험이 환경을 바꿔 가며 엔진을 새로 열 수 있다)

    @event.listens_for(engine, "connect")
    def _attach(dbapi_conn, _rec):  # noqa: ANN001
        global _views_memo
        if _views_memo is None:
            _views_memo = view_sql()
        cur = dbapi_conn.cursor()
        for schema, path in attachments():
            cur.execute(f"ATTACH DATABASE ? AS {schema}", (str(path),))
        for sql in _views_memo:
            cur.execute(sql)
        cur.close()

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def _route(_conn, _cursor, statement, parameters, _context, _many):  # noqa: ANN001
        return prepare_statement(statement), parameters


def status() -> dict:
    """설정 화면·check_env 용 한 줄 요약."""
    return {"mode": mode(), "owner": owner_key() or "단독", "dept": dept_key(),
            "masters_writable": may_write_masters(),
            "files": [{"schema": s, "path": str(p), "exists": p.exists()} for s, p in attachments()]}
