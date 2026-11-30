"""scripts/split_store.py — 이전 스크립트: 지금 `meeting.db` 를 소유자별 파일로 가른다 (결정 ⑩ · M17 S7).

single 모드로 쌓인 **한 파일**(`meeting.db`)을 split 모드의 **소유자별 파일**로 옮긴다.
계획 정본은 `docs/10_저장구조_변경계획.md`(2장 소유자 지도 · 5장 조각표), 소유자 판정은
**`modules/store.py` 를 그대로 읽어** 쓴다 — 여기서 다시 정하지 않는다.

    meeting.db  ─→  store/shared.db       공용 소유 표(기준정보·주차·회의 기록·승격 산물)
                ─→  store/dept-<부서>.db  그 부서가 쓴 것
                ─→  store/_main.db        빈 닻 파일(표가 없다 — ATTACH 자리)

## 쓰는 법

    # ① 무엇이 어디로 몇 행 가는지만 본다 — **아무것도 쓰지 않는다**(기본)
    set MEETING_DATA_PATH=D:\\meeting_data
    uv run python scripts/split_store.py --db D:\\meeting_data\\meeting.db --out D:\\split_20261130

    # ② 실제로 가른다 (①에서 「주인 미정」이 0 이거나 `--unassigned <부서>` 를 정한 뒤)
    uv run python scripts/split_store.py --db D:\\meeting_data\\meeting.db --out D:\\split_20261130 --apply

    # ③ 가른 결과만 다시 대조한다
    uv run python scripts/split_store.py --db ... --out ... --check

`--db` 는 **반드시** 준다. `MEETING_DATA_PATH` 를 주지 않으면 멈춘다 — 기본값이 운영 데이터 폴더라
그대로 돌리면 운영 자료를 건드린다. 원본 `meeting.db` 는 **읽기 전용(`mode=ro`)으로만 연다** —
한 줄도 고치지 않는다(원칙 1). NAS 위 원본은 SQLite 가 UNC 를 URI 로 못 열므로 **로컬로 복사해서** 준다.

`--out` 은 **작업 폴더**다. 쓰는 store 폴더(`config/paths.get_store_dir()`)를 주면 멈춘다 —
거기에 남의 `dept-*.db` 가 쌓이면 낡은 사본이 그 소유자의 게시본을 가린다(규칙 2).
이미 `.db` 가 있는 폴더에 다시 쓰려면 `--again` 을 준다(**같은 원본일 때만** 뜻이 있다 — 원본이 바뀌었으면
새 폴더에 새로 가른다. 이미 옮긴 줄의 바뀐 내용은 갱신되지 않고 대조에서 걸린다).

## 가른 다음 (여러 PC 로 나누는 순서)

0. **가르기 전에 모든 PC 의 앱을 닫는다.** 가른 뒤 옛 `meeting.db` 는 이름을 바꿔 둔다 —
   누군가 단독 모드로 계속 쓰면 자료가 둘로 갈라진다.
1. 작업 폴더(`--out`)에서 **각 PC 에 자기 파일 하나만** 복사한다 — 부서 PC 는 `dept-<부서>.db`,
   기획 PC 는 `shared.db`. `MEETING_OWNER` 를 그 이름으로 준다. 빈 공용 파일·빈 닻 파일은 **앱이 만든다**.
2. 남의 파일은 **로컬에 두지 않는다.** 받아오기(S5)가 게시 폴더에서 가져와 합본으로 읽는다 —
   남의 파일을 로컬에 두면 그 낡은 사본이 그 소유자의 게시본을 가린다(규칙 2).
3. **게시 폴더는 이 스크립트가 건드리지 않는다.** 각 PC 를 처음 켜면 `modules/store.publish()` 가
   자기 파일을 올린다(판 보관·쓰기 차례·게시 기록을 거친다). 그래서 게시 폴더에 **미리 올려 두지 않는다** —
   올려 두면 그 PC 가 「내가 올린 판이 아니다」로 보고 첫 게시를 멈춘다.
   서로가 보이는 것은 각 PC 가 한 번 켜지고 받아오기가 한 바퀴 돈 뒤부터다.
   **기획 PC(`shared.db`)를 가장 먼저 켠다** — 기준정보(부서·호선·장비)는 그 파일에만 있고 부서 PC 는
   빈 공용 파일로 시작하므로, 기획 PC 가 첫 게시를 하기 전에는 부서 PC 에 기준정보가 보이지 않는다.
4. 한 부서에서 PC 가 둘 이상이면 옛 자료가 든 `dept-<부서>.db` 는 **한 PC 에만** 두고
   그 PC 에 `MEETING_OWNER=<부서>`(예: `D3`)를 준다. 같은 파일을 두 PC 에 복사하면 소유자가 둘이 되어
   쓰기 차례와 게시 보호에 걸린다. 나머지 PC 는 `MEETING_OWNER=D3a`·`D3b` 로 **빈 파일에서 시작**한다 —
   번호는 PK 띠가 갈라 주므로 겹치지 않는다.

## 지키는 규칙

1. **기본이 `--dry-run`** 이다. `--apply` 를 줄 때만 쓴다.
2. **한 줄은 한 파일에만 둔다.** 사본을 남기지 않는다 — 양쪽 표에서 두 번 보이고, 줄 단위 소유 판정은
   내 파일이 먼저 이기므로 낡은 사본이 그 소유자의 게시본을 가린다(`store.ROW_OWNED` 머리글).
3. **id 를 다시 매기지 않는다.** 정수 id·ID 문자열을 그대로 옮긴다(원칙 8). 새 번호는 S4 의 PK 띠가
   겹치지 않는 자리에서 뽑는다.
4. **다시 돌려도 중복이 없다** — **PK 가 같은 줄만** 건너뛰고 넣는다(`WHERE NOT EXISTS`). `INSERT OR IGNORE`
   로 하지 않는다 — 그러면 NOT NULL·UNIQUE·CHECK 위반까지 조용히 삼켜 표가 통째로 비어도 모른다.
5. 가른 뒤 **합쳐 읽은 결과가 가르기 전과 행 수·내용이 같아야** 한다(`verify`). 아니면 실패로 끝난다.

## 주인을 어떻게 아나

표마다 「그 줄의 주인을 구하는 SQL 식」을 하나 둔다(`OWNER_SQL`). 조인으로 행이 불어나지 않게
**스칼라 부속질의**만 쓴다. 구해지지 않으면(`NULL`) 두 가지로 갈린다.

- `공용` — 설계대로 공용이 주인인 줄이다(공유회·팀장 회의 줄, 팀 기본 설정, 별칭…).
- `미정` — 주인을 알 길이 없는 줄이다(어느 블록에도 붙지 않은 사진, `llm_call_log` …).
  **`--apply` 를 막는다.** `--unassigned <부서 ID>` 로 어디에 둘지 사람이 정해 줘야 넘어간다.
  **부서 ID 만** 받는다 — 부서 표의 줄을 공용에 두면 아무 PC 도 게시하지 않는 주인 없는 파일이 생긴다.

옮기면서 **뜻이 조금 바뀌는 것 하나**: 단독 모드의 접미 없는 `metric_range_weeks` 한 줄은 **팀 기본값**
(공용)으로 간다 — 그 값을 쓰던 부서는 설정 화면에서 자기 값(`metric_range_weeks:<부서>`)을 새로 정하면 된다.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 — 리다이렉트 환경
    pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules import store                                    # noqa: E402

SHARED = store.SHARED           # "공용"
UNASSIGNED = "미정"
MAIN_ONLY_TABLES = ("edit_lock",)   # 표가 아니라 파일로 옮겨간 것(S3) — 있으면 버린다


# ── 그 줄의 주인을 구하는 SQL (원본 DB 안에서 푼다. 별칭 `t` = 그 표) ─────────────
def _blk(col: str) -> str:
    return f"(SELECT b.owner_department_id FROM src.block b WHERE b.id = {col})"


def _photo_dept(col: str) -> str:
    """사진의 주인 — 그 사진을 붙인 블록의 부서(여럿이면 이름 순 하나)."""
    return ("(SELECT b2.owner_department_id FROM src.photo_link pl "
            f"JOIN src.block b2 ON b2.id = pl.block_id WHERE pl.photo_id = {col} "
            "ORDER BY b2.owner_department_id LIMIT 1)")


def _setting_sql() -> str:
    """`app_setting` — 키마다 주인이 다르다(`store.setting_owner` 와 **같은 규칙**).

    `LIKE` 를 쓰지 않는다 — SQLite 의 `LIKE` 는 대소문자를 가리지 않고 `_` 가 한 글자 와일드카드라
    `setting_owner`(파이썬)와 갈릴 수 있다(2026-11-30 리뷰 지적). `substr` 로 정확히 맞춘다.
    """
    whens = " ".join(f"WHEN substr(TRIM(t.key), 1, {len(k) + 1}) = '{k}:' "
                     f"THEN substr(TRIM(t.key), {len(k) + 2})" for k in store.DEPT_SETTING_KEYS)
    return f"CASE {whens} ELSE NULL END" if whens else "NULL"


_ANN_DEPT = f"COALESCE({_blk('t.block_id')}, {_photo_dept('t.photo_id')})"

# 표 → (주인을 구하는 식, 못 구했을 때)
OWNER_SQL: dict[str, tuple[str, str]] = {
    # ── 부서가 쓴 것 ────────────────────────────────────────────────────────
    "section": ("t.department_id", UNASSIGNED),
    "memo": ("(SELECT s.department_id FROM src.section s WHERE s.id = t.section_id)", UNASSIGNED),
    "block": ("t.owner_department_id", UNASSIGNED),
    "section_block": ("(SELECT s.department_id FROM src.section s WHERE s.id = t.section_id)",
                      UNASSIGNED),
    "block_history": ("t.department_id", UNASSIGNED),
    "block_event": (_blk("t.block_id"), UNASSIGNED),
    "source_span": (_blk("t.block_id"), UNASSIGNED),
    "ai_field_log": (_blk("t.block_id"), UNASSIGNED),
    "block_table": (_blk("t.block_id"), UNASSIGNED),
    "block_tag": (_blk("t.block_id"), UNASSIGNED),
    "block_link": (_blk("t.from_block_id"), UNASSIGNED),
    "photo": (_photo_dept("t.id"), UNASSIGNED),
    "photo_link": (_blk("t.block_id"), UNASSIGNED),
    "annotation": (_ANN_DEPT, UNASSIGNED),
    "marker": (f"(SELECT COALESCE({_blk('a.block_id')}, {_photo_dept('a.photo_id')}) "
               "FROM src.annotation a WHERE a.id = t.annotation_id)", UNASSIGNED),
    "metric_def": ("t.department_id", UNASSIGNED),
    "metric_value": ("(SELECT d.department_id FROM src.metric_def d WHERE d.id = t.metric_def_id)",
                     UNASSIGNED),
    "metric_table": ("t.department_id", UNASSIGNED),
    "metric_cell": ("(SELECT mt.department_id FROM src.metric_table mt WHERE mt.id = t.table_id)",
                    UNASSIGNED),
    "import_job": ("t.dept_id", UNASSIGNED),
    "import_piece": ("(SELECT j.dept_id FROM src.import_job j WHERE j.id = t.job_id)", UNASSIGNED),
    "llm_call_log": ("NULL", UNASSIGNED),   # 어느 PC 가 불렀는지 자료에 없다 — 사람이 정한다
    # ── 양쪽에 나뉘는 표 (`store.SPLIT_TABLES`) ──────────────────────────────
    #   별칭은 기준정보 사전이라 공용(기획 PC)에 둔다. 부서가 새로 더하는 줄은 그 뒤로 자기 파일에 쌓인다.
    "alias": ("NULL", SHARED),
    "report_item": ("(SELECT m.owner_dept_id FROM src.meeting m WHERE m.id = t.meeting_id)", SHARED),
    "report_item_block": ("(SELECT m.owner_dept_id FROM src.meeting m JOIN src.report_item ri "
                          "ON ri.meeting_id = m.id WHERE ri.id = t.item_id)", SHARED),
    #   종결은 **요청한 부서**가 쓴 줄이다(승인이 그 줄에 찍혀 있어도 줄을 쪼개지 않는다 — 규칙 2).
    #   읽을 때는 합침 뷰에서 최신 결정이 보인다(`app/services/closure.latest`).
    "closure": (_blk("t.block_id"), UNASSIGNED),
    "block_transfer": ("t.from_dept_id", SHARED),       # 처음 이관(from 없음)은 공용 대장에
    #   회의 줄·판 — `owner_dept_id` 가 있으면 그 부서, 없으면(공유회·팀장) 공용 (`store.meeting_owner`)
    "meeting": ("t.owner_dept_id", SHARED),
    "meeting_version": ("(SELECT m.owner_dept_id FROM src.meeting m WHERE m.id = t.meeting_id)",
                        SHARED),
    #   제출 상태 줄(S9, 결정 ⑩-c) — 판과 같다. 그 회의의 주인 것이다(부서 자료만 쌓인다).
    "meeting_status": ("(SELECT m.owner_dept_id FROM src.meeting m WHERE m.id = t.meeting_id)",
                       SHARED),
    #   지시사항 — 만드는 것은 진행자(공용). **완료 보고 줄**(`reports_id` 있음)만 그 부서 파일로.
    #   옛 한 줄에 `status='완료'`·`done_note` 가 적혀 있으면 그대로 둔다(두 줄로 쪼개지 않는다).
    "directive": ("CASE WHEN t.reports_id IS NOT NULL THEN t.dept_id ELSE NULL END", SHARED),
    "app_setting": (_setting_sql(), SHARED),
}


def owner_sql(table: str) -> tuple[str, str]:
    """그 표의 (주인 식, 못 구했을 때). 공용 소유 표는 늘 공용이다."""
    if table in OWNER_SQL:
        return OWNER_SQL[table]
    if table in store.SHARED_ONLY:
        return "NULL", SHARED
    raise KeyError(f"가르는 규칙이 없는 표: {table} — docs/10 2장·modules/store.py 와 함께 고치세요")


def all_tables() -> list[str]:
    return sorted(set(store.SHARED_ONLY) | set(store.DEPT_ONLY) | set(store.SPLIT_TABLES))


def owner_expr(table: str) -> str:
    """그 표의 「줄마다 주인」 식 — 늘 값이 있다(못 구하면 `공용` 또는 `미정`).

    `TRIM` 을 거친다 — `store.setting_owner`·`store.meeting_owner` 가 파이썬에서 `strip()` 하므로
    공백만 든 값이 둘 사이에서 갈리지 않게 한다(2026-11-30 리뷰 지적).
    """
    expr, when_null = owner_sql(table)
    return f"COALESCE(NULLIF(TRIM({expr}), ''), '{when_null}')"


def file_for(table: str, owner: str) -> str:
    """그 줄이 갈 파일 이름 — 표의 소유자 종류 × 그 줄의 주인.

    부서 표는 **부서 파일**에만 있고 공용 표는 **공용 파일**에만 있다(`store.tables_for`).
    그래서 주인이 공용인 **부서 표** 줄은 둘 곳이 없다 — `dept-none.db`(공용 PC 가 붙이는 빈 부서 파일)에
    넣으면 그 파일은 **아무 PC 도 게시하지 않아 주인이 없고**, 기획 PC 가 그것을 로컬에도 두면 합본과
    겹쳐 같은 줄이 둘로 보인다(2026-11-30 리뷰 지적). 그래서 `--unassigned` 는 **부서 ID 만** 받는다.
    """
    if table in store.SHARED_ONLY:
        return "shared"
    if owner == SHARED and table in store.DEPT_ONLY:
        raise SystemExit(f"가를 수 없습니다: 부서 표 {table} 의 줄을 공용에 둘 수 없습니다 "
                         "— `--unassigned` 에는 부서 ID 를 주세요(주인 없는 파일이 생깁니다)")
    return "shared" if owner == SHARED else store.dept_file_name(owner)


def schema_of_file(name: str) -> str:
    """그 파일에 어느 표를 만드나 — `shared` 는 공용 표, 그 밖(`dept-*`)은 부서 표."""
    return store.SCHEMA_CO if name == "shared" else store.SCHEMA_DP


# ── 원본 열기 ───────────────────────────────────────────────────────────────
def open_src(src: Path) -> sqlite3.Connection:
    """원본을 **읽기 전용**으로 붙인 메모리 연결 — 표 이름은 `src.<표>` 로 쓴다."""
    if not src.exists():
        raise SystemExit(f"원본 DB 가 없습니다: {src}")
    con = sqlite3.connect(":memory:", uri=True)
    con.execute("ATTACH DATABASE ? AS src", (f"file:{src.as_posix()}?mode=ro",))
    return con


def _tables_in(con: sqlite3.Connection, schema: str = "src") -> set[str]:
    rows = con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'").fetchall()
    return {r[0] for r in rows}


def _cols(con: sqlite3.Connection, table: str, schema: str = "src") -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA {schema}.table_info({table})").fetchall()]


def _pk_cols(con: sqlite3.Connection, table: str, schema: str = "src") -> list[str]:
    rows = con.execute(f"PRAGMA {schema}.table_info({table})").fetchall()
    return [r[1] for r in sorted((r for r in rows if r[5]), key=lambda r: r[5])]


# ── ① 계획 ─────────────────────────────────────────────────────────────────
def plan(src: Path) -> dict:
    """무엇이 어디로 몇 행 가는지 — 아무것도 쓰지 않는다."""
    con = open_src(src)
    try:
        present = _tables_in(con)
        out: dict = {"src": str(src), "rows": {}, "missing": [], "unassigned": {},
                     "no_pk": [], "dropped": {}, "total": 0}
        for table in all_tables():
            if table not in present:
                out["missing"].append(table)
                continue
            own = owner_expr(table)
            got = con.execute(f"SELECT {own} AS own, COUNT(*) FROM src.{table} t "
                              "GROUP BY own ORDER BY own").fetchall()
            for owner, n in got:
                out["rows"][(table, owner)] = n
                out["total"] += n
                if owner == UNASSIGNED:
                    out["unassigned"][table] = n
            if not _pk_cols(con, table):
                out["no_pk"].append(table)
        for t in MAIN_ONLY_TABLES:
            if t in present:
                out["dropped"][t] = con.execute(f"SELECT COUNT(*) FROM src.{t}").fetchone()[0]
        out["owners"] = sorted({o for _, o in out["rows"]})
        out["files"] = sorted({file_for(t, o) for t, o in out["rows"] if o != UNASSIGNED})
        return out
    finally:
        con.close()


def print_plan(p: dict, unassigned: str | None = None) -> None:
    print(f"원본: {p['src']}")
    print(f"표 {len({t for t, _ in p['rows']})}개 · 행 {p['total']}개 → 파일 {len(p['files'])}개"
          f" ({', '.join(p['files']) or '없음'})")
    print("-" * 72)
    print(f"{'표':<22}{'주인':<10}{'행':>8}  파일")
    for (table, owner), n in sorted(p["rows"].items()):
        if owner == UNASSIGNED and not unassigned:
            print(f"{table:<22}{owner:<10}{n:>8}  (어디에 둘지 정해야 합니다 - --unassigned)")
            continue
        where = unassigned if owner == UNASSIGNED else owner
        print(f"{table:<22}{owner:<10}{n:>8}  {file_for(table, where)}.db")
    print("-" * 72)
    if p["missing"]:
        print(f"원본에 없는 표(건너뜀): {', '.join(p['missing'])}")
    if p["dropped"]:
        print(f"옮기지 않는 표(S3 에서 파일로 옮겨갔다): "
              f"{', '.join(f'{k} {v}행' for k, v in p['dropped'].items())}")
    if p["no_pk"]:
        print(f"주의: PK 가 없는 표(다시 돌리면 중복될 수 있다): {', '.join(p['no_pk'])}")
    total_un = sum(p["unassigned"].values())
    if total_un and not unassigned:
        print(f"주의: 주인 미정 {total_un}행 - `--unassigned <부서 ID>` 로 어디에 둘지 정해야 "
              "`--apply` 가 됩니다")
        for t, n in sorted(p["unassigned"].items()):
            print(f"       {t} {n}행")
    elif total_un:
        print(f"주인 미정 {total_un}행 → `--unassigned {unassigned}` 가 정한 파일로")


# ── ② 가르기 ───────────────────────────────────────────────────────────────
def make_files(out_dir: Path, names: list[str]) -> dict[str, Path]:
    """소유자별 파일을 만들고 **그 파일의 표만** 만든다(없는 것만 — 비파괴)."""
    from sqlalchemy import create_engine

    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    out_dir.mkdir(parents=True, exist_ok=True)
    made: dict[str, Path] = {}
    sqlite3.connect(str(out_dir / "_main.db")).close()   # 빈 닻 파일 — 표를 만들지 않는다
    for name in sorted(set(names)):
        path = out_dir / f"{name}.db"
        tables = [appdb.Base.metadata.tables[n] for n in store.tables_for(schema_of_file(name))]
        eng = create_engine(f"sqlite:///{path.as_posix()}")
        try:
            appdb.Base.metadata.create_all(eng, tables=tables)
        finally:
            eng.dispose()
        made[name] = path
    return made


# 게시 폴더는 이 스크립트가 **건드리지 않는다**(2026-11-30 리뷰 반려 — 필수).
# 올리는 일은 `modules/store.publish()` 만 한다: 판 보관(`_keep_version`) · 쓰기 차례(`take_turn`) ·
# 게시 기록(`publish.json`) · 「남의 판은 덮지 않는다」(`dst_stamp` 대조)가 모두 거기에 있다.
# 여기서 게시 폴더에 미리 올려 두면 ① 각 PC 의 **첫 게시가 「내가 올린 판이 아니다」로 멈추고**
# ② 운영이 시작된 뒤 다시 돌리면 남이 올린 새 판을 옛 가름본으로 **조용히 덮는다**(되돌릴 사본도 없다).


def split(src: Path, out_dir: Path, apply: bool = False, unassigned: str | None = None,
          again: bool = False) -> dict:
    """가르기 — `apply=False` 면 계획만 돌려준다."""
    if unassigned in (UNASSIGNED, SHARED):
        raise SystemExit("`--unassigned` 에는 **부서 ID** 를 주세요 — 부서 표의 줄을 공용에 두면 "
                         "아무 PC 도 게시하지 않는 주인 없는 파일이 생깁니다")
    p = plan(src)
    if not apply:
        return {"mode": "dry-run", "plan": p}
    if p["unassigned"] and not unassigned:
        raise SystemExit(f"주인 미정 {sum(p['unassigned'].values())}행이 있습니다 — "
                         "`--unassigned <부서 ID>` 로 어디에 둘지 정해 주세요 (무엇이 미정인지는 "
                         "`--apply` 없이 그냥 돌려 보면 나옵니다)")
    if unassigned:
        con = open_src(src)
        try:
            known = {r[0] for r in con.execute("SELECT id FROM src.department")}
        except sqlite3.OperationalError:
            known = set()            # 기준정보 표가 없는 원본(빈 DB) — 대조할 것이 없다
        finally:
            con.close()
        if known and unassigned not in known:
            raise SystemExit(f"`--unassigned {unassigned}` 는 기준정보에 없는 부서입니다 "
                             f"(있는 부서: {', '.join(sorted(known))})")
    old = sorted(q.name for q in out_dir.glob("*.db")) if out_dir.exists() else []
    if old and not again:
        raise SystemExit(f"작업 폴더에 이미 파일이 있습니다({', '.join(old)}) — 새 폴더를 쓰거나, "
                         "같은 원본으로 이어서 돌리는 것이면 `--again` 을 주세요")
    # (파일 → 표 → 그 파일로 갈 주인들). 주인 값은 **원본 그대로**(미정 포함) — WHERE 에 그대로 쓴다
    jobs: dict[str, dict[str, set[str]]] = {}
    for table, owner in p["rows"]:
        where = unassigned if owner == UNASSIGNED else owner
        jobs.setdefault(file_for(table, where), {}).setdefault(table, set()).add(owner)
    files = make_files(out_dir, list(jobs))

    moved: dict[tuple[str, str], int] = {}
    already: dict[tuple[str, str], int] = {}
    src_con = open_src(src)
    try:
        present = _tables_in(src_con)
    finally:
        src_con.close()
    for name, tables in jobs.items():
        path = files[name]
        con = sqlite3.connect(str(path), uri=True)
        try:
            con.execute("PRAGMA foreign_keys = OFF")
            con.execute("ATTACH DATABASE ? AS src", (f"file:{src.as_posix()}?mode=ro",))
            have = _tables_in(con, "main")
            for table, owners in sorted(tables.items()):
                if table not in present or table not in have:
                    raise SystemExit(f"가를 수 없습니다: {table} 이 {name}.db 에 없습니다 "
                                     "— 소유자 지도(docs/10 2장)와 가르는 규칙이 어긋납니다")
                cols = [c for c in _cols(con, table, "main") if c in set(_cols(con, table, "src"))]
                if not cols:
                    continue
                collist = ", ".join(f'"{c}"' for c in cols)
                sel = ", ".join(f't."{c}"' for c in cols)
                own = owner_expr(table)
                want = sorted(owners)
                marks = ", ".join("?" for _ in want)
                # 다시 돌릴 때 **PK 가 같은 줄만** 건너뛴다. `INSERT OR IGNORE` 로 하면 NOT NULL·UNIQUE·
                # CHECK 위반까지 조용히 삼켜 그 표가 통째로 비어도 모른다(2026-11-30 리뷰 지적).
                pk = [c for c in _pk_cols(con, table, "main") if c in cols]
                if pk:
                    same = " AND ".join(f'd."{c}" = t."{c}"' for c in pk)
                    skip = f" AND NOT EXISTS (SELECT 1 FROM main.{table} d WHERE {same})"
                    head = "INSERT INTO"
                else:                       # PK 가 없는 표(지금은 없다 — 계획 출력이 경고한다)
                    skip, head = "", "INSERT OR IGNORE INTO"
                before = con.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
                con.execute(f"{head} main.{table} ({collist}) "
                            f"SELECT {sel} FROM src.{table} t WHERE {own} IN ({marks}){skip}", want)
                after = con.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
                n_want = con.execute(f"SELECT COUNT(*) FROM src.{table} t "
                                     f"WHERE {own} IN ({marks})", want).fetchone()[0]
                if after - before:
                    moved[(table, name)] = after - before
                if n_want > after - before:
                    already[(table, name)] = n_want - (after - before)   # 이미 있던 줄(다시 돌렸다)
            con.commit()
        finally:
            con.close()
    rep = {"mode": "apply", "plan": p, "out": str(out_dir),
           "files": {n: str(x) for n, x in files.items()}, "moved": moved, "already": already}
    rep["verify"] = verify(src, out_dir, list(files.values()), unassigned=unassigned)
    mark = out_dir / "_대조실패.txt"
    if rep["verify"]["ok"]:
        mark.unlink(missing_ok=True)
    else:       # 작업 폴더에 표시를 남긴다 — 이 폴더의 파일을 PC 로 복사하면 안 된다
        v = rep["verify"]
        mark.write_text("이 폴더의 가름본은 원본과 대조가 맞지 않습니다. PC 로 복사하지 마세요.\n"
                        f"원본: {src}\n행 수 다름: {v['count_diff']}\n내용 다름: {v['content_diff']}\n"
                        f"두 파일에 있는 줄: {v['dupes'][:5]}\n", encoding="utf-8")
    return rep


# ── ③ 대조 ─────────────────────────────────────────────────────────────────
def verify(src: Path, out_dir: Path, targets: list[Path] | None = None,
           unassigned: str | None = None) -> dict:
    """가른 뒤 **합쳐 읽은 결과**가 가르기 전과 같은지 — 행 수 + 내용 + 한 줄이 두 파일에 없는지."""
    if targets is None:
        targets = sorted(q for q in out_dir.glob("*.db")
                         if q.name != "_main.db" and not q.name.startswith("_combined"))
    src_con = open_src(src)
    out: dict = {"tables": 0, "rows": 0, "count_diff": [], "content_diff": [], "dupes": [],
                 "files": [q.name for q in targets]}
    try:
        present = _tables_in(src_con)
        for table in all_tables():
            if table not in present:
                continue
            src_cols = _cols(src_con, table, "src")
            got = Counter()
            pk_seen: dict[tuple, list[str]] = {}
            pk_cols: list[str] = []
            for q in targets:
                con = sqlite3.connect(f"file:{q.as_posix()}?mode=ro", uri=True)
                try:
                    if table not in _tables_in(con, "main"):
                        continue
                    cols = [c for c in _cols(con, table, "main") if c in set(src_cols)]
                    pk_cols = pk_cols or [c for c in _pk_cols(con, table, "main") if c in cols]
                    collist = ", ".join(f'"{c}"' for c in cols)
                    for row in con.execute(f"SELECT {collist} FROM main.{table}"):
                        got[tuple(row)] += 1
                        if pk_cols:
                            key = tuple(row[cols.index(c)] for c in pk_cols)
                            pk_seen.setdefault(key, []).append(q.name)
                finally:
                    con.close()
            cols = [c for c in src_cols]
            collist = ", ".join(f'"{c}"' for c in cols)
            want = Counter(tuple(r) for r in src_con.execute(f"SELECT {collist} FROM src.{table}"))
            # 목표 파일이 가진 칸만 비교한다(원본에만 있는 옛 칸은 세는 데서 뺀다)
            if got and len(next(iter(got))) != len(cols):
                keep = len(next(iter(got)))
                want = Counter(r[:keep] for r in want)
            out["tables"] += 1
            out["rows"] += sum(want.values())
            if sum(want.values()) != sum(got.values()):
                out["count_diff"].append((table, sum(want.values()), sum(got.values())))
            elif want != got:
                lost = list((want - got).keys())[:3]
                out["content_diff"].append((table, len(list((want - got).keys())), lost))
            for key, where in pk_seen.items():
                if len(where) > 1:
                    out["dupes"].append((table, key, where))
        out["same"] = not (out["count_diff"] or out["content_diff"])
        out["one_file_per_row"] = not out["dupes"]
        out["ok"] = out["same"] and out["one_file_per_row"]
        return out
    finally:
        src_con.close()


def print_verify(v: dict) -> None:
    print(f"대조: 표 {v['tables']}개 · 행 {v['rows']}개 · 파일 {len(v['files'])}개")
    for table, want, got in v["count_diff"]:
        print(f"  [FAIL] {table}: 가르기 전 {want}행 → 합쳐 읽으면 {got}행")
    for table, n, lost in v["content_diff"]:
        print(f"  [FAIL] {table}: {n}행이 달라졌다 (보기: {lost})")
    for table, key, where in v["dupes"][:10]:
        print(f"  [FAIL] {table} {key} 가 두 파일에 있다: {', '.join(where)}")
    print("  [OK] 행 수·내용이 같고, 한 줄은 한 파일에만 있다" if v["ok"] else "  [FAIL] 대조 실패")


# ── 실행 ───────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="meeting.db 를 소유자별 파일로 가른다 (결정 ⑩ · M17 S7). 기본은 dry-run.")
    ap.add_argument("--db", required=True, help="원본 meeting.db 경로 (읽기 전용으로만 연다)")
    ap.add_argument("--out", required=True, help="가른 파일을 둘 **작업 폴더** (쓰는 store 폴더는 안 된다)")
    ap.add_argument("--apply", action="store_true", help="실제로 가른다 (기본은 보여주기만)")
    ap.add_argument("--check", action="store_true", help="가른 결과만 다시 대조한다")
    ap.add_argument("--unassigned", default=None, help="주인 미정 줄을 둘 부서 ID")
    ap.add_argument("--again", action="store_true",
                    help="이미 파일이 있는 작업 폴더에 **같은 원본으로** 이어서 돌린다")
    a = ap.parse_args(argv)

    if not (os.environ.get("MEETING_DATA_PATH") or "").strip():
        print("멈춤: MEETING_DATA_PATH 를 먼저 주세요 — 기본값이 운영 데이터 폴더라 "
              "그대로 돌리면 운영 자료를 건드립니다.", flush=True)
        return 2
    from config import paths as pc
    src = Path(a.db).expanduser()
    out_dir = Path(a.out).expanduser()
    if pc.is_network_path(src):
        print(f"멈춤: 원본이 네트워크 경로입니다({src}) — SQLite 가 UNC 를 URI 로 열지 못합니다. "
              "로컬로 복사한 뒤 그 경로를 주세요.", flush=True)
        return 2
    if pc.is_network_path(out_dir):
        print(f"멈춤: 가른 파일은 로컬에만 둡니다 — {out_dir} 는 네트워크 경로입니다 "
              "(결정 ⑩: 로컬에서 쓰고 완결된 판만 게시).", flush=True)
        return 2
    live = pc.store_dir_choice()[0]          # `get_store_dir()` 은 폴더를 만든다 — dry-run 에서는 부르지 않는다
    if out_dir.resolve() == live.resolve():
        print(f"멈춤: --out 이 이 PC 가 **쓰는** store 폴더입니다({live}) — 작업 폴더를 따로 주세요. "
              "거기에 남의 dept-*.db 가 쌓이면 낡은 사본이 그 소유자의 게시본을 가립니다.", flush=True)
        return 2

    if a.check:
        v = verify(src, out_dir)
        print_verify(v)
        mark = out_dir / "_대조실패.txt"            # 맞으면 옛 표시를 치운다(헷갈리지 않게)
        if v["ok"]:
            mark.unlink(missing_ok=True)
        return 0 if v["ok"] else 1

    rep = split(src, out_dir, apply=a.apply, unassigned=a.unassigned, again=a.again)
    print_plan(rep["plan"], a.unassigned)
    if not a.apply:
        print()
        print("아무것도 쓰지 않았습니다(dry-run). 실제로 가르려면 같은 명령에 `--apply` 를 붙이세요.")
        return 0
    print()
    print(f"가른 곳: {out_dir}")
    for name, path in sorted(rep["files"].items()):
        n = sum(v for (_, f), v in rep["moved"].items() if f == name)
        print(f"  {Path(path).name:<20} 새로 넣은 행 {n}")
    if rep["already"]:
        print(f"  (이미 있던 행 {sum(rep['already'].values())}개는 건너뜀 — 다시 돌려도 중복이 없다)")
    print()
    print_verify(rep["verify"])
    print()
    if rep["verify"]["ok"]:
        print("다음: 이 폴더에서 **각 PC 에 자기 파일 하나만** 복사하고 `MEETING_OWNER` 를 그 이름으로 주세요.")
        print("      게시 폴더에는 아무것도 올리지 않았습니다 — 각 PC 를 처음 켤 때 앱이 자기 파일을 올립니다.")
    else:
        print("대조가 맞지 않습니다. 이 폴더의 파일을 PC 로 복사하지 마세요(`_대조실패.txt` 를 남겼습니다).")
    return 0 if rep["verify"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
