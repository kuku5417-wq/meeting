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

## 게시 (S3, 2026-11-30)

로컬에서 쓴 **내 소유자 파일 하나**를 게시 폴더(사내망이면 NAS)로 올린다.

- `<이름>.db.tmp` 에 쓰고 **`os.replace`** 로 이름을 바꾼다 → NAS 에는 **완결된 판만** 존재한다.
- 이름을 바꾸기 전에 직전 판을 `published/versions/<이름>-<시각>.db` 로 남긴다.
  **게시할 때마다 쌓이므로 이것이 백업 역할**이다. 남기는 규칙은 개수가 아니라 **간격**이다
  (2026-11-30 사용자 결정) — **같은 시간대는 한 판 · 같은 날은 하루치 한 판**
  (`versions_keep_drop`, 기본 24시간 + 30일). 게시할 때 함께 정리한다.
- 끊김·권한 실패에 **죽지 않는다** — 로컬 파일은 그대로 두고 사유만 적어 두고 다음 기회에 다시 올린다.
- **남의 파일은 올리지 않는다** — 부서 PC 는 `shared.db` 를 게시하지 않는다(공용 PC 의 판을 덮을 수 있다).
- 올릴 때가 됐는지는 **로컬 파일의 mtime** 으로 본다 — 실패하면 기록하지 않으므로 저절로 다시 대상이 된다.

## S4 (2026-11-30) — ID·요청 안내·쓰기 차례·공용 표 소유

- **ID 에 소유자 코드** — `ISS-2026-D3-0007`(`app/services/writing._next_seq`). 두 PC 가 같은 번호를 뽑지 않는다.
  기존 ID 는 그대로 둔다(원칙 8). single 모드는 옛 모양(`ISS-2026-0142`)을 그대로 쓴다.
- **정수 PK 는 소유자마다 다른 띠(band)에서 뽑는다** — `pk_base()`·`next_pk()`·`install()` 의 `before_insert`.
  파일마다 1 부터 늘어 겹치던 것(S2 인계)을 막는다. 합침 뷰의 `ID_BAND` 는 **옛 파일용 그물로 남겨 둔다**.
- **남의 소유 줄은 「요청」으로 안내한다** — `readonly_reason(owner, what)` 이 「누구에게 요청하나」까지 말한다.
  막는 자리는 `guard_write`(기준정보·진행자 표) · `app/services/writing.require_owner`(이슈) · `studio._require_editable`.
- **`closure` 는 양쪽 표**다(결정 ⑩-a) — 요청 줄은 부서 파일, 승인·보류는 **공용 파일에 새 줄**로 쌓인다.
  읽을 때 최신 결정을 본다(`app/services/closure.latest`). 승인이 조용히 사라지지 않는다.
- **이관 대장**(`block_transfer`, 양쪽 표) — 담당 부서가 바뀌어도 행을 옮기지 않고 여기에 쌓는다.
  `install()` 의 `before_flush` 가 `block.owner_department_id` 변경을 자동으로 적는다(놓치는 길을 만들지 않는다).
- **부서 안 「쓰기 차례」** — `publish_turn()`(게시 폴더의 차례 파일). 같은 부서 두 PC 가 겹치면 늦은 쪽은 기다린다.
  로컬 입력은 그대로 남고 **올리는 것만** 미룬다. 남이 올린 판은 덮지 않는다(`dst_stamp` 대조).
- **공용 소유 표** — 셋으로 갈랐다: `DERIVED_SHARED`(파생 — 어느 PC 에서나 같은 값, 로컬 생성 허용) ·
  `GUARDED_TABLES`(공용 PC 만, 아니면 요청 안내) · `OPEN_SHARED`(**사람 결정 대기** — 세고 알리기만).

## S5 (2026-11-30) — 남의 게시본 받아오기 + 합본

S4 까지 split 모드는 **자기 로컬 파일만** 읽었다. 그래서 부서 간에 서로가 보이지 않고, 종결 승인·이관이
두 PC 사이에서 돌지 않았다. S5 가 그 길을 만든다.

```
게시 폴더(NAS)          로컬(쓰는 폴더 안)                     연결이 붙이는 것
published/shared.db  ─┐ fetched/shared.db   ─┐                 dp = 내 소유자 파일   (쓰기 O)
published/dept-D5.db ─┼→ fetched/dept-D5.db ─┼→ _combined-<세대>.db  co = 공용 파일    (쓰기 O)
published/dept-D7.db ─┘ fetched/dept-D7.db ─┘   (읽기 전용)       mix = 합본          (쓰기 X)
```

- **받아오기**(`fetch`) — 게시 폴더의 **남의** 파일만, **바뀐 것만**(크기·시각) 로컬 사본으로 내려받는다.
  받은 사본은 **읽기 전용 파생물**이다 — 깨지거나 지워져도 다시 받으면 그만이다(원본은 각자의 게시본).
  받다 끊기면 **직전에 받은 것을 그대로 쓴다**(사본을 `.part` 에 받아 `os.replace`, `quick_check` 통과만 바꿔치기).
  네트워크 파일을 **SQLite 로 열지 않는다** — 바이트만 복사하고 점검은 로컬 사본에서 한다(S2 리뷰 규칙).
- **합본**(`combine`) — 받은 파일들을 **한 파일로 모은다**. 파이썬 기본 SQLite 는 **ATTACH 10개**가 한도이고
  (실측, docs/10 3장) 결정 ⑩-b 로 파일이 **작성자 PC 단위**가 되어 20개가 넘을 수 있다. 그래서 평소 화면이
  붙이는 것은 늘 **3개**(내 파일 + 공용 + 합본)다. 모을 때는 한 파일씩 ATTACH 하므로 한도에 걸리지 않는다.
  겹친 줄은 `INSERT OR IGNORE` 로 흘린다(`dropped` 로 센다 — 0 이 아니면 남의 파일끼리 번호가 겹쳤다는 뜻).
- **합본은 읽기 전용이다.** ① ATTACH 를 `file:…?mode=ro` 로 걸어 **SQLite 가 막고**(연결은 `uri=True`),
  ② `route_write` 가 모든 쓰기를 `dp`·`co` 로 수식해 **합본을 가리킬 수 없다**. 붙인 이름은 `mix` 다 —
  `all` 은 SQL 예약어라 ATTACH 가 문법 오류다(실측).
- **세대(generation)** — Windows 는 ATTACH 중인 파일을 덮어쓸 수 없다(실측: `os.replace` → PermissionError).
  그래서 새 합본은 **새 이름**(`_combined-<세대>.db`)으로 만들고, 연결은 **반납·대출 때**(pool checkout)
  옛 합본을 떼고 새 것을 붙인다. 옛 세대 파일은 아무도 붙어 있지 않을 때 치운다(`sweep_combined`).
- **언제 받나** — 배경 스레드가 ① 화면을 열 때(`fetch_soon`, `app/db.get_session`) **묶어서**
  (`MEETING_FETCH_MIN_SEC`, 기본 20초) ② 그 사이에도 주기로(`MEETING_FETCH_SEC`, 기본 60초).
  **사람은 기다리지 않는다.** 설정 화면 「지금 다시 읽기」는 그 자리에서 한 번 받는다(`fetch_now`).
- **내 것이 이긴다** — 소유자가 하나인 표에서 같은 PK 가 내 파일과 합본에 다 있으면 합본 쪽을 **뷰에서 뺀다**.
  내 게시본은 애초에 받지 않으므로 평소에는 겹치지 않고, 겹치면(낡은 사본) **소유자인 내 줄**이 보인다.
  **양쪽에 나뉘는 표**(`closure`·`block_transfer`·`alias`·`report_item`…)는 **덧붙이는 기록**이라 가리지 않고
  `MIX_BAND` 로 갈라 둘 다 보여 준다 — 공용 PC 의 종결 승인이 사라지면 안 되기 때문이다.
- 그래서 합침 뷰는 이제 **양쪽 표 다섯 개가 아니라 모든 표**에 붙는다(합본이 있을 때). 수식 없는 이름이
  그 뷰를 가리키므로 **기존 SQL·화면·템플릿은 그대로**다. 쓰기는 `route_write` 가 소유자 파일로 수식한다.
- `attachments()` = 내가 쓰는 로컬 파일 둘(백업·무결성·표 만들기가 보는 것) · `read_attachments()` = 거기에
  합본을 더한 **연결이 실제로 붙이는 것**. 합본은 파생물이라 백업·점검 대상이 아니다.

## split 모드의 한계 — 아직 못 하는 것 (2026-11-30 리뷰에서 확인)

1. **부서당 쓰는 PC 는 한 대다.** 띠와 ID 코드가 **부서 단위**라 같은 부서의 두 PC 는 같은 번호를 뽑는다.
   쓰기 차례와 「남의 판은 덮지 않는다」가 **판이 사라지는 것**은 막지만, 두 로컬 파일의 입력을 합치지는
   못한다(둘째 PC 의 입력은 로컬에 남고 올라가지 않는다). 둘째 PC 를 쓰려면 PC 단위 코드와 합치기 경로가
   필요하다 — 결정 ⑩-b 로 **하기로 정해졌고 S6 의 일**이다. 합본은 파일이 20개 넘게 늘어나는 것을 전제로 짰다.
2. 공용 소유 표(`meeting`·`meeting_version`·`directive`·`app_setting`)의 소유 모델이 아직 `OPEN_SHARED` 다 —
   부서 PC 가 쓴 그 줄은 자기 로컬 `shared.db` 에만 남고 **올라가지 않는다**. S6 가 양쪽 표로 가른다.
   그 전에는 **split 모드를 여러 PC 에 배포하지 않는다**(store-reviewer 조건).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from config import paths as pc
from config import settings as cfg

SHARED = "공용"                 # 공용(기획·진행자) 소유자 키


class StoreReadOnly(PermissionError):
    """소유자가 아닌 PC 가 남의 파일에 쓰려 했다 — 메시지는 화면에 그대로 보여줄 한국어 한 줄."""


SCHEMA_DP = "dp"                # 붙이는 이름 — 부서 파일
SCHEMA_CO = "co"                # 붙이는 이름 — 공용 파일
SCHEMA_MIX = "mix"              # 합본(S5) — 받아온 남의 판을 모은 읽기 전용 파일.
#                                 이름이 `all` 이 아닌 이유: ALL 은 SQL 예약어라 ATTACH 가 문법 오류다(실측)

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
}   # 편집 잠금(`edit_lock`)은 표가 아니다 — S3 에서 NAS 잠금 파일로 옮겼다(발견 2, `app/services/locks.py`)
# 부서 — 자기 작성물
DEPT_ONLY = frozenset({
    "section", "memo", "block", "section_block", "block_history", "block_event", "source_span",
    "ai_field_log", "block_table", "block_tag", "block_link", "photo", "photo_link", "annotation",
    "marker", "metric_def", "metric_value", "metric_table", "metric_cell", "import_job", "import_piece",
    "llm_call_log",
})
# 양쪽 — 두 파일에 다 있고, 읽기는 합침 뷰로 합친다
#   `closure` (S4, 결정 ⑩-a) — 요청 줄은 부서 파일, 승인·보류는 공용 파일에 **새 줄**로 쌓인다.
#   `block_transfer` (S4) — 이관 대장. 이관한 쪽이 자기 파일에 적고, 읽을 때 최신값이 현재 담당이다.
SPLIT_TABLES = ("alias", "report_item", "report_item_block", "closure", "block_transfer")
# 합본에서 겹치면 **설계대로 접히는** 표 — docs/10 2장: 별칭은 양쪽이 더하고 읽을 때
# `(text, target_kind, scope_hull_id)` 로 중복을 접는다. 그 UNIQUE 충돌은 경고가 아니다(`folded` 로 센다).
FOLD_TABLES = frozenset({"alias"})

# ── 공용 소유 표를 누가 만드나 (S4 할 일 6) ─────────────────────────────────
# split 모드에서 부서 PC 가 공용 표에 쓰면 그 줄은 **자기 로컬 `shared.db` 에만 남고 아무 데도 올라가지 않는다**
# (게시는 내 소유자 파일 하나뿐 — `own_file()`). 그래서 공용 소유 표를 셋으로 가른다.
#
# ① 파생 — 어느 PC 에서나 **같은 값**이 나오는 줄. 로컬에 만들어도 어긋나지 않고, 올리지 않아도 잃을 것이 없다.
#    `week` 는 ISO 주차(id·시작일·끝일)라 계산값이다 — 화면을 열 때 만들어지는 것을 그대로 허용한다.
DERIVED_SHARED = frozenset({"week"})
# ② 공용 PC 만 — 아닌 PC 가 쓰려 하면 `StoreReadOnly` 로 막고 **「요청」으로 안내**한다(S4 할 일 2).
#    기준정보(발견 1) + 회의 진행·승격 산물(원칙 7 — 진행자·기획만 만든다).
#    `app_setting` 은 뺐다: 소유는 공용이지만 부서 화면(경보 일수·지표 평소 범위)이 쓴다 → ③.
#    `alias` 는 원칙 5 대로 부서도 더할 수 있어 양쪽 표다.
#    ⚠ `directive` 는 여기 넣지 않는다 — 만드는 것은 진행자지만 **부서가 「한 줄 보고로 완료」** 를 쓴다
#      (CLAUDE.md 9장 용어 · `run.complete_directive`). 막으면 그 보고가 서버 오류가 된다. → ③
GUARDED_TABLES = (MASTER_TABLES - {"app_setting"}) | {
    "case_card", "meeting_candidate", "meeting_comment",
}
# ③ **사람 결정 대기** — 부서 화면이 지금 쓰고 있어서 막으면 화면이 죽는다. 세고 한 번 알린다(S2 와 같다).
#    `meeting`·`meeting_version`: 부서 회의자료의 회의 줄을 부서 소유로 옮길지(발견 3 과 어긋남) 결정이 필요하다.
#    `app_setting`: 경보 일수·지표 평소 범위를 부서가 정할 수 있어야 하나(업무 결정).
#    ⚠ 이 둘이 정해지기 전에는 split 모드를 여러 PC 에 배포하지 않는다(store-reviewer 조건).
#    `directive`: 진행자가 만들고 **부서가 완료 보고를 쓴다** — 둘로 갈린 표라 소유자를 정해야 한다.
OPEN_SHARED = frozenset({"meeting", "meeting_version", "app_setting", "directive"})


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
    """**내가 쓰는** 로컬 파일 — 2개(내 부서 + 공용). 백업·무결성·표 만들기가 보는 것도 이것이다.

    합본(남의 게시본)은 여기에 들지 않는다 — 파생물이라 백업할 것이 없다(`read_attachments()` 참고).
    """
    if not is_split():
        return []
    return [(SCHEMA_DP, pc.owner_db_path(dept_file_name(dept_key()))),
            (SCHEMA_CO, pc.owner_db_path("shared"))]


def combined_attachment() -> tuple[str, Path] | None:
    """남의 게시본을 모은 **합본**(S5) — 아직 받은 것이 없으면 None."""
    if not is_split():
        return None
    gen = current_gen()
    if not gen:
        return None
    p = pc.combined_db_path(gen)
    return (SCHEMA_MIX, p) if p.exists() else None


def read_attachments() -> list[tuple[str, Path]]:
    """연결이 실제로 붙이는 파일 — 내 파일 2개 + 합본 1개. 늘 **3개 이하**다(ATTACH 한도 10).

    소유자 파일이 12개든 20개든 여기서는 늘 3개다 — 남의 것은 합본 하나로 모아 두기 때문이다(S5).
    """
    atts = attachments()
    comb = combined_attachment()
    return atts + ([comb] if comb else [])


# ── 쓰기 권한 (발견 1·3) ────────────────────────────────────────────────────
def may_write(owner: str) -> bool:
    """이 PC 가 `owner`(SHARED 또는 부서 ID) 소유의 자료를 고칠 수 있는가."""
    if not is_split():
        return True              # single 모드 = 한 PC 가 전부 쓴다(지금 방식)
    return owner == owner_key()


def may_write_masters() -> bool:
    """발견 1 — 기준정보(호선·부서·선종…)는 공용 소유자 PC 한 대만 고친다."""
    return may_write(SHARED)


def owner_label(owner: str) -> str:
    return "공용(기획·진행자)" if owner == SHARED else f"{owner} 부서"


def readonly_reason(owner: str, what: str = "") -> str:
    """못 쓰는 이유 + **누구에게 무엇을 요청하나** — 화면·로그에 그대로 쓰는 한국어 한 줄(S4 할 일 2).

    split 모드에서 남의 소유 줄을 고치면 수식이 내 파일을 가리켜 **0행**이 된다(조용히 사라진다).
    그래서 쓰기 전에 막고, 사람이 다음에 할 일(= 그 PC 에 요청)을 같은 문장에 담는다.
    """
    who = owner_label(owner)
    return (f"읽기만 - {what or '이 자료'} 는 {who} PC 에서만 고칩니다. {who} 담당자에게 수정을 요청해주세요"
            f" (이 PC 소유자: {owner_key() or '단독'})")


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


# ── 정수 PK 띠 (S4 할 일 1 — S2 인계: 정수 PK 가 파일마다 1 부터 늘어 겹친다) ──────────────
# 소유자마다 **다른 자리**에서 번호를 뽑는다. 그래서 두 PC 가 같은 정수 PK 를 쓰는 일이 없고,
# S5 가 파일을 가른 뒤에도(기존 작은 id 는 그대로 둔다) 새 번호가 그것과 겹치지 않는다.
#
#   id = 띠번호 × PK_BAND + 그 띠 안의 일련번호
#
# PK_BAND(1조)는 합침 뷰의 `ID_BAND`(10억)보다 **훨씬 커야 한다** — 그러지 않으면 뷰에서 밴드를 더한
# 남의 줄이 내 띠 안으로 들어와 번호 뽑기가 그 줄을 보게 된다.
PK_BAND = 10 ** 12


BAND_WARNINGS: list[str] = []       # 띠가 겹치는 소유자 — 화면(`status()`)과 서버 창에 함께 올린다


def band_index(owner: str | None) -> int:
    """소유자의 띠 번호 — 세 구간이 **서로 절대 겹치지 않게** 나눠 둔다.

    | 소유자 | 띠 |
    |---|---|
    | 공용 | 1 |
    | `D3` 처럼 `D` + 숫자 | 1000 + 숫자 (D3 → 1003) |
    | 그 밖(글자만·네 자리 숫자…) | 100 ~ 999 (글자에서 뽑는다) |

    세 구간을 가른 이유: 「접두를 버리고 숫자만 쓰기」로 하면 `D0` 이 공용과, `A3` 이 `D3` 과 같은 띠가 된다
    (2026-11-30 리뷰 지적). 셋째 구간은 글자에서 뽑으므로 **다른 두 소유자가 같은 띠에 들 수 있다** —
    그때는 `band_conflicts()` 가 서버 창과 설정 화면에 올린다(부서 ID 를 `D1`~`D9` 로 두면 생기지 않는다).
    """
    if not owner:
        return 0                                    # single 모드 — 띠를 쓰지 않는다(지금 동작 그대로)
    own = owner.strip()
    if own == SHARED:
        return 1
    mt = re.fullmatch(r"[Dd]([0-9]{1,3})", own)
    if mt:
        return 1000 + int(mt.group(1))              # 사람이 읽어도 어느 PC 가 쓴 번호인지 보인다
    import zlib
    return 100 + zlib.crc32(own.encode("utf-8")) % 900


def pk_base() -> int:
    """이 PC 가 쓰는 띠의 시작 — single 모드면 0(옛 방식대로 1 부터)."""
    return band_index(owner_key()) * PK_BAND


_band_checked = False


def band_conflicts(conn) -> list[str]:
    """띠가 겹치는 소유자가 있나 — 있으면 두 PC 의 정수 PK 가 겹칠 수 있어 **반드시 알려야 한다**.

    기준정보 `department` 는 모든 PC 에 붙는 공용 파일에 있어서 여기서 읽을 수 있다.
    """
    try:
        depts = [r[0] for r in conn.exec_driver_sql("SELECT id FROM department")]
    except Exception:                               # noqa: BLE001 — 표가 아직 없을 수 있다(첫 실행)
        return []
    seen: dict[int, str] = {}
    bad = []
    for own in [SHARED, *sorted(x for x in depts if x)]:
        b = band_index(own)
        if b in seen:
            bad.append(f"{seen[b]} ↔ {own}")
        seen[b] = own
    for x in bad:                   # 화면(`status()`)에도 올린다 — 서버 창의 한 줄은 아무도 안 본다
        if x not in BAND_WARNINGS:
            BAND_WARNINGS.append(x)
    return bad


_pk_issued: dict[tuple, int] = {}       # 방금 내준 번호 — 한 번에 여러 줄을 넣을 때(executemany) 쓴다


def next_pk(conn, table: str, col: str = "id") -> int:
    """내 띠 안에서 다음 정수 PK — 남의 파일 줄(띠가 다르다)은 세지 않는다.

    DB 가 아는 최대값과 **방금 내준 번호** 중 큰 쪽에서 센다 — SQLAlchemy 가 같은 표의 여러 줄을
    `executemany` 로 한 번에 보낼 때는 모두 `before_insert` 를 먼저 거치므로, DB 만 보면 같은 번호가 나온다
    (실측: 회의 두 줄을 한꺼번에 만들 때 `UNIQUE constraint failed: meeting.id`).
    """
    base = pk_base()
    # 합본이 붙으면 모든 표에 합침 뷰가 생긴다(S5) — 번호는 **내 파일**에서만 세야 하므로 늘 수식한다.
    sch = schema_of(table)
    qual = f"{sch}." if sch else ""
    got = conn.exec_driver_sql(
        f'SELECT max("{col}") FROM {qual}"{table}" WHERE "{col}" > {base} AND "{col}" < {base + PK_BAND}'
    ).scalar()
    key = (str(pc.get_store_dir()), own_schema(), table)
    n = max(int(got or base), _pk_issued.get(key, 0), base) + 1
    _pk_issued[key] = n
    return n


# 합침 뷰에서 **남의 파일** 줄의 정수 id 에 더해 주는 밴드 (S2).
# 두 파일의 정수 PK 가 둘 다 1 부터 늘어나 겹치면 ① 합침 뷰를 ORM 으로 읽을 때 두 줄이 한 객체로 접히고
# ② 그 객체를 고치면 **같은 id 의 남의 줄** 자리에 덮어쓸 수 있다(2026-11-30 리뷰 재현). 밴드를 더하면
# 읽기는 두 줄 다 보이고, 남의 줄을 고치려는 UPDATE 는 내 파일에서 0행이 되어 **엉뚱한 줄을 덮지 않는다**.
# S4 에서 새 줄은 `pk_base()` 띠에서 번호를 받으므로 앞으로는 겹치지 않는다. 이 밴드는 **S4 앞에 만든 파일**과
# S5 가 가른 옛 파일(작은 id)을 위한 그물로 남겨 둔다 — 지워서 얻는 것은 없고, 틀리면 자료를 덮는다.
ID_BAND = 1_000_000_000
# 합본(S5)에서 **양쪽에 나뉘는 표**의 줄에 더하는 밴드 — 로컬 파일이 쓰는 ID_BAND·ID_BAND×2 다음 자리.
MIX_BAND = ID_BAND * 3
# 밴드를 같이 더해야 하는 참조 칸 — 같은 파일 안에서 가리키던 관계가 뷰에서도 이어지게.
BANDED_REFS = {"report_item_block": ("item_id",)}


def schema_of(table: str) -> str:
    """그 표를 **내가 쓰는** 파일의 붙인 이름 — 쓰기는 늘 이쪽으로 수식한다(합본에는 못 간다).

    양쪽에 나뉘는 표는 내 소유자 파일, 부서 표는 `dp`, 공용 표는 `co`. 모르는 표는 빈 문자열(손대지 않는다).
    SQLite 의 표 이름은 대소문자를 가리지 않으므로(`INSERT INTO BLOCK`) 소문자로 맞춰 본다 —
    그러지 않으면 기준정보 보호(`guard_write`)를 그 모양으로 비껄 수 있다(S5 리뷰 제안).
    """
    table = table.lower()
    if table in SPLIT_TABLES:
        return own_schema()
    if table in DEPT_ONLY:
        return SCHEMA_DP
    if table in SHARED_ONLY:
        return SCHEMA_CO
    return ""


def owns_table(table: str) -> bool:
    """이 PC 가 그 표의 **소유자**인가 — 합본과 겹칠 때 누가 이기나를 정한다(S5 리뷰 필수 1).

    부서 PC 의 로컬 `shared.db` 는 **공용 표의 정본이 아니다**(단독 모드에서 옮겨 온 사본·시드·
    `OPEN_SHARED` 로 쓴 줄이 들어 있다). 그걸 「내 것」으로 보면 **공용 PC 가 고친 줄을 낡은 로컬 줄이 가린다.**
    그래서 내가 소유자인 표만 내 파일이 이기고, 아닌 표는 **소유자의 게시본(합본)이 이긴다.**
    """
    own = owner_of(table)
    if own == "양쪽":
        return True                 # 가리지 않는다 — 밴드로 갈라 둘 다 보여 준다
    return (own == SHARED) == (owner_key() == SHARED)


def _local_view_sources() -> list[tuple[str, int, frozenset[str]]]:
    """합침 뷰에 쓸 **로컬** 파일 목록 — (붙인 이름, 정수 id 에 더할 밴드, 그 파일의 표).

    내 파일을 **먼저** 놓는다(앞의 것이 기준 = 내 것이 이긴다). 밴드 숫자는 S2 그대로 둔다 —
    바꾸면 이미 돌아가는 화면의 id 가 달라진다.
    """
    own = own_schema()
    out = [(sch, 0 if sch == own else ID_BAND * (i + 1), frozenset(tables_for(sch)))
           for i, (sch, _) in enumerate(attachments())]
    out.sort(key=lambda x: x[1])                # 밴드 0(내 파일)이 앞
    return out


def view_sql(combined_tables: set[str] | None = None) -> list[str]:
    """여러 파일에 있는 표의 **temp 합침 뷰** — 연결마다 다시 만든다(temp 은 연결마다 따로다).

    temp 뷰가 수식 없는 이름을 가리므로 읽기는 합쳐 보이고, 쓰기는 `route_write` 가 수식해 비껀다.
    import 순서에 걸리지 않도록 **첫 연결 때**(모델이 모두 올라온 뒤) 부른다.

    합본이 붙으면(S5) **모든 표**가 두 곳 이상에 있어 뷰가 전부 생긴다. 합본 줄은 밴드를 더하지 않고,
    대신 **내 파일에 같은 PK 가 있으면 뺀다**(내 것이 이긴다). 한 곳에만 있는 표는 뷰를 만들지 않는다 —
    수식 없는 이름이 그 파일을 그대로 찾아간다.
    """
    if not is_split():
        return []
    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    from sqlalchemy import Integer

    local = _local_view_sources()
    ctabs = set(combined_tables or ())
    out: list[str] = []
    for name, table in appdb.Base.metadata.tables.items():
        srcs = [(sch, off) for sch, off, tabs in local if name in tabs]
        in_comb = name in ctabs
        if len(srcs) + int(in_comb) < 2:
            continue
        if srcs:
            srcs[0] = (srcs[0][0], 0)       # **첫 출처는 그대로** — 밴드는 둘 이상일 때 가르기 위한 것이다.
            #                                 한 파일에만 있는 표에 밴드를 더하면 읽은 id 로 고치지 못한다(실측).
        # 밴드는 **정수 칸에만** 더한다 — 글자 PK(`week.id` = '2026-W43')에 더하면 값이 망가진다(실측).
        banded = {c.name for c in table.columns
                  if c.name in ("id",) + BANDED_REFS.get(name, ()) and isinstance(c.type, Integer)}

        def cols(off: int, t=table) -> str:
            return ", ".join(
                (f'"{c.name}" + {off} AS "{c.name}"' if off and c.name in banded else f'"{c.name}"')
                for c in t.columns)

        parts = [f'SELECT {cols(off)} FROM {sch}."{name}"' for sch, off in srcs]
        if in_comb and name in SPLIT_TABLES:
            # 양쪽에 나뉘는 표는 **덧붙이는 기록**이다(종결 결정·이관 대장·별칭). 같은 번호가 보이면
            # 가리는 것이 아니라 **밴드로 갈라** 둘 다 보여 준다 — 공용 PC 의 종결 승인이 사라지면 안 된다.
            parts.append(f'SELECT {cols(MIX_BAND)} FROM {SCHEMA_MIX}."{name}"')
        elif in_comb:
            # 소유자가 하나인 표는 같은 PK 가 둘이면 **한 줄이 두 군데 있는 것**이다(낡은 사본·이관 전 사본).
            # 그때는 **소유자 쪽**을 쓴다 — 내가 소유자면 내 파일이 이기고(브리프 5), 아니면 합본이 이긴다
            # (부서 PC 의 로컬 `shared.db` 가 공용 PC 가 고친 줄을 가리던 것 — S5 리뷰 필수 1).
            pk = [c.name for c in table.primary_key.columns]
            sel = ", ".join(f'"{c}"' for c in pk)
            lhs = sel if len(pk) == 1 else f"({sel})"
            mine = f'SELECT {cols(0)} FROM {SCHEMA_MIX}."{name}"'
            if owns_table(name):
                where = " AND ".join(f'{lhs} NOT IN (SELECT {sel} FROM {sch}."{name}")' for sch, _ in srcs)
                parts.append(mine + (f" WHERE {where}" if where else ""))
            else:                           # 소유자의 게시본이 앞선다 — 내 로컬 줄에서 겹치는 PK 를 뺀다
                skip = f'{lhs} NOT IN (SELECT {sel} FROM {SCHEMA_MIX}."{name}")'
                parts = [mine] + [f"{p} WHERE {skip}" for p in parts]
        out.append(f'CREATE TEMP VIEW "{name}" AS ' + " UNION ALL ".join(parts))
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
    """쓰는 문장이면 **내 소유자 파일**을 가리키게 수식한다(S5: 모든 표). 모르는 표는 그대로.

    S2 는 양쪽에 나뉘는 표만 수식했다. 합본이 붙으면 모든 표에 합침 뷰가 생기므로(S5) 수식하지 않으면
    「뷰에 쓰려 했다」로 죽는다. 수식하는 곳은 수식 없는 이름이 어차피 찾아갈 그 파일이라 뜻이 달라지지 않고,
    **합본(`all`)은 어떤 경우에도 가리키지 않는다.**
    """
    if not is_split():
        return sql
    mt = written_table(sql)
    if mt is None:
        return sql
    sch = schema_of(mt.group(3))
    if not sch:
        return sql
    q = mt.group(2) or ""
    return f"{mt.group(1)} {sch}.{q}{mt.group(3)}{q}" + sql[mt.end():]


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
    table = mt.group(3).lower()     # SQLite 는 표 이름의 대소문자를 가리지 않는다(S5 리뷰 제안)
    if may_write_masters():
        return                                  # 공용 소유자 PC — 공용 표는 다 내 것이다
    if table in GUARDED_TABLES:                 # ② 공용 PC 만 — 막고 「요청」으로 안내한다
        kind = "기준정보" if table in MASTER_TABLES else "회의 진행 기록"
        raise StoreReadOnly(readonly_reason(SHARED, f"{kind}({table})"))
    if table in DERIVED_SHARED:
        return                                  # ① 파생 — 어느 PC 에서나 같은 값이 나온다(올리지 않아도 된다)
    if table in SHARED_ONLY:                    # ③ 사람 결정 대기 — 막으면 화면이 죽으므로 세고 한 번 알린다
        FOREIGN_WRITES[table] = FOREIGN_WRITES.get(table, 0) + 1
        if FOREIGN_WRITES[table] == 1:
            print(f"[meeting] 주의: 공용 소유 표 {table} 에 이 PC(소유자 {owner_key()})가 씁니다 "
                  "- 이 줄은 이 PC 에만 남습니다(소유 모델 결정 전까지 여러 PC 배포 금지)", flush=True)


def prepare_statement(sql: str) -> str:
    """문장 하나를 보낼 준비 — 못 쓰는 표면 막고, 양쪽 표면 내 파일을 가리키게 고친다."""
    guard_write(sql)
    return route_write(sql)


_views_memo: tuple[str, list[str]] | None = None     # (합본 세대, 뷰 SQL) — 세대가 바뀌면 다시 만든다


def _attach_combined(cur, path: Path) -> bool:
    """합본을 **읽기 전용으로** 붙인다(S5) — `file:…?mode=ro` 면 SQLite 가 쓰기를 막아 준다.

    연결이 `uri=True` 로 열렸을 때만 URI 가 먹는다(`app/db.py`). 안 되면 보통 경로로 붙이지만,
    **파일이 있을 때만** 그렇게 한다 — 없는 경로를 보통 ATTACH 하면 SQLite 가 **빈 파일을 만들어** 붙이고,
    그 연결은 표가 없는 합본을 붙인 채 굳어 남의 판이 통째로 안 보인다(S5 리뷰 필수).
    """
    try:
        cur.execute(f"ATTACH DATABASE ? AS {SCHEMA_MIX}", (f"{path.as_uri()}?mode=ro",))
        return True
    except sqlite3.Error:
        pass
    if not path.is_file():
        return False            # 그 사이에 세대가 바뀌어 치워졌다 — 합본 없이 돈다(다음 대출 때 새 세대를 붙인다)
    try:
        cur.execute(f"ATTACH DATABASE ? AS {SCHEMA_MIX}", (str(path),))
        print("[meeting] 합본을 읽기 전용(mode=ro)으로 붙이지 못해 보통 경로로 붙였습니다 "
              "- 쓰기는 route_write 가 막습니다", flush=True)
        return True
    except sqlite3.Error:
        return False            # 합본 없이 돈다 — 내 파일은 그대로 읽힌다(화면이 죽지 않는다)


def _wire(dbapi_conn) -> str:
    """연결 하나에 split 배선을 (다시) 건다 — ATTACH 3개 + 합침 뷰. 돌려주는 것은 **붙인 합본 세대**.

    합침 뷰 SQL 은 **첫 연결 때** 만든다 — `app/db.py` 가 import 되는 중에 모델 표를 읽으면
    `app.models` 를 `app.db` 보다 먼저 import 한 경로에서 `KeyError: 'alias'` 로 죽는다(S2 리뷰 지적).
    """
    global _views_memo
    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    cur = dbapi_conn.cursor()
    try:
        have = {r[1] for r in cur.execute("PRAGMA database_list").fetchall()}
        for schema, path in attachments():
            if schema not in have:
                cur.execute(f"ATTACH DATABASE ? AS {schema}", (str(path),))
        if SCHEMA_MIX in have:
            cur.execute(f"DETACH DATABASE {SCHEMA_MIX}")     # 옛 세대를 뗀다(새 세대는 새 파일이다)
        comb, ctabs = combined_attachment(), set()
        gen = ""
        if comb is not None and _attach_combined(cur, comb[1]):
            # 세대는 **붙인 파일에서** 뽑는다 — 다시 `current_gen()` 을 읽으면, 그 사이에 배경 스레드가
            # 새 세대를 만들었을 때 「붙인 것은 옛 세대인데 최신이라고 적어」 그 연결이 굳는다(S5 리뷰 필수).
            gen = gen_of(comb[1])
            ctabs = {r[0] for r in cur.execute(
                f"SELECT name FROM {SCHEMA_MIX}.sqlite_master WHERE type='table'").fetchall()}
        if _views_memo is None or _views_memo[0] != gen:
            _views_memo = (gen, view_sql(ctabs))
        for name in appdb.Base.metadata.tables:
            cur.execute(f'DROP VIEW IF EXISTS temp."{name}"')
        for sql in _views_memo[1]:
            cur.execute(sql)
    finally:
        cur.close()
    return gen


def install(engine) -> None:
    """엔진에 split 모드 배선 — 연결마다 ATTACH·합침 뷰, 문장마다 쓰기 라우팅.

    S5 — 합본은 **세대마다 새 파일**이라(Windows 는 붙어 있는 파일을 덮어쓸 수 없다) 연결이 대출될 때
    세대를 대조해 바뀌었으면 다시 배선한다. 실패하면 **옛 세대로 그냥 읽는다**(화면이 죽지 않는다).
    """
    install_orm_hooks()         # 이관 대장은 single 모드에서도 적는다(두 모드가 같은 이력을 남긴다)
    if not is_split():
        return
    from sqlalchemy import event

    global _views_memo
    _views_memo = None          # 엔진마다 다시 만든다(시험이 환경을 바꿔 가며 엔진을 새로 열 수 있다)

    @event.listens_for(engine, "connect")
    def _attach(dbapi_conn, rec):  # noqa: ANN001
        rec.info["meeting_gen"] = _wire(dbapi_conn)

    @event.listens_for(engine, "checkout")
    def _refresh(dbapi_conn, rec, _proxy):  # noqa: ANN001
        if rec.info.get("meeting_gen") == current_gen():
            return
        try:
            rec.info["meeting_gen"] = _wire(dbapi_conn)
        except sqlite3.Error as e:      # 트랜잭션이 열려 DETACH 가 안 되는 등 — 다음 대출 때 다시 한다
            print(f"[meeting] 합본을 다시 붙이지 못했습니다(옛 판으로 읽습니다): {e}", flush=True)

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def _route(_conn, _cursor, statement, parameters, _context, _many):  # noqa: ANN001
        return prepare_statement(statement), parameters


# ── ORM 배선 (S4) ──────────────────────────────────────────────────────────
# 두 가지를 모델 전체에 한 번만 건다. **소유자별 파일 때문에 생긴 일**이라 전환 지점인 여기에 둔다.
#   ① 정수 PK 를 내 띠에서 뽑는다 (`before_insert`) — 두 PC 가 같은 번호를 쓰지 않게.
#   ② 담당 부서가 바뀌면 **이관 대장**에 한 줄 적는다 (`before_flush`) — 행은 옮기지 않는다(원칙 8).
# ② 를 쓰기 지점마다 부르지 않고 여기 두는 이유: 담당 부서를 고치는 길이 하나가 아니고
#   (`carry_over.transfer` · 일괄 이관 · 이전 스크립트), 한 군데라도 빠지면 **대장이 조용히 틀린다**.
_orm_hooked = False


def install_orm_hooks() -> None:
    global _orm_hooked
    if _orm_hooked:
        return
    from sqlalchemy import Integer, event
    from sqlalchemy.orm import Session as _Session

    from app.db import Base

    @event.listens_for(Base, "before_insert", propagate=True)
    def _band_pk(mapper, connection, target):  # noqa: ANN001
        if not is_split():
            return                                      # single 모드 — SQLite 가 1 부터 매긴다(지금 동작)
        tbl = mapper.local_table
        pks = list(tbl.primary_key.columns) if tbl is not None else []
        if len(pks) != 1 or not isinstance(pks[0].type, Integer):
            return                                      # 글자 PK(ISS-…)는 `writing._next_seq` 가 맡는다
        col = pks[0]
        if getattr(target, col.key, None) is not None:
            return                                      # 사람이 번호를 직접 준 줄(시드·시연)은 그대로 둔다
        global _band_checked
        if not _band_checked:
            _band_checked = True
            for pair in band_conflicts(connection):
                print(f"[meeting] 주의: 소유자 {pair} 의 정수 PK 띠가 겹칩니다 - MEETING_OWNER 를 "
                      "다른 값으로 바꾸거나 band_index() 를 고쳐야 두 PC 의 번호가 겹치지 않습니다", flush=True)
        setattr(target, col.key, next_pk(connection, tbl.name, col.name))

    @event.listens_for(_Session, "before_flush")
    def _ledger(session, _ctx, _instances):  # noqa: ANN001
        from sqlalchemy import inspect as sa_inspect, select

        from app import models as m
        for obj in list(session.dirty):
            if not isinstance(obj, m.Block):
                continue
            hist = sa_inspect(obj).attrs.owner_department_id.history
            if not hist.has_changes():
                continue
            was = (list(hist.deleted) or [None])[0]
            now = (list(hist.added) or [None])[0]
            if not now or was == now:
                continue
            with session.no_autoflush:          # flush 안에서 다시 flush 하지 않게
                prev = session.scalar(
                    select(m.BlockTransfer.created_at).where(m.BlockTransfer.block_id == obj.id)
                    .order_by(m.BlockTransfer.created_at.desc(), m.BlockTransfer.id.desc()).limit(1))
            at = datetime.now()
            if prev is not None and prev >= at:         # A→B→C 의 순서를 PC 시계에 맡기지 않는다
                at = prev + timedelta(seconds=1)
            session.add(m.BlockTransfer(block_id=obj.id, from_dept_id=was, to_dept_id=now,
                                        week_id=_this_week(), created_at=at))

    _orm_hooked = True


def _this_week() -> str | None:
    try:
        from app.services import weeks
        return weeks.current().id
    except Exception:       # noqa: BLE001 — 대장에 주차가 비어도 「언제」는 created_at 에 남는다
        return None


# ── 게시 (S3) ───────────────────────────────────────────────────────────────
PUBLISH_STATE_NAME = "publish.json"     # 로컬에만 두는 게시 기록(언제·어떤 판을 올렸나)
_pub_mutex = threading.Lock()           # 게시는 한 번에 하나만(배경 스레드와 수동 게시가 겹치지 않게)
_pub_wake = threading.Event()           # 저장이 끝나면 깨운다
_pub_thread: threading.Thread | None = None


def own_name() -> str | None:
    """이 PC 가 **쓰는** 파일 이름 — `shared` 또는 `dept-D3`. single 모드면 None."""
    own = owner_key()
    if not own:
        return None
    return "shared" if own == SHARED else dept_file_name(own)


def own_file() -> tuple[str, Path] | None:
    """게시 대상 — (이름, 로컬 파일). **내 소유자 파일 하나뿐**이다.

    부서 PC 도 `shared.db` 를 로컬에 함께 열지만(공용 표를 읽기 위해) **게시하지 않는다** —
    올리면 공용 PC 가 올린 판을 덮어 「한 파일 한 소유자」가 깨진다.
    """
    name = own_name()
    return (name, pc.owner_db_path(name)) if name else None


def publish_state_path() -> Path:
    return pc.get_store_dir() / PUBLISH_STATE_NAME


def read_publish_state() -> dict:
    """게시 기록을 읽는다 — 없거나 깨졌으면 빈 기록(다시 올리면 된다)."""
    try:
        d = json.loads(publish_state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_publish_state(d: dict) -> None:
    """로컬 기록도 `.tmp` → 이름 바꾸기 — 반쯤 쓴 json 이 남지 않게."""
    p = publish_state_path()
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass                        # 기록을 못 써도 게시 자체는 이미 끝났다 — 다음에 다시 올릴 뿐이다


def _stamp(p: Path) -> tuple[int, int] | None:
    """파일이 바뀌었는지 보는 표 — (수정 시각ns, 크기). 파일이 없으면 None."""
    try:
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def is_pending(name: str, src: Path, state: dict | None = None) -> bool:
    """올릴 것이 밀려 있나 — 로컬 파일이 마지막으로 올린 판과 다르면 올릴 때다."""
    st = state if state is not None else read_publish_state()
    rec = (st.get("files") or {}).get(name)
    mt = _stamp(src)
    if mt is None:
        return False                                    # 아직 파일이 없다(쓴 적이 없다)
    return not rec or list(rec.get("src_stamp") or []) != list(mt)


class _PublishStop(Exception):
    """올리지(받지) 않고 멈춘 이유 — 사람이 읽을 한 줄(깨진 파일 등). 밖으로 새지 않는다.

    S5 의 받아오기도 같은 뜻으로 쓴다 — 「이번에는 바꿔치지 않고 직전에 받은 것을 쓴다」.
    """


class _PublishWait(Exception):
    """지금은 올리지 않고 **다음 기회에** 올린다 — 같은 부서의 다른 PC 가 올리는 중(S4 할 일 4)."""


# ── 부서 안 「쓰기 차례」 (S4 할 일 4) ──────────────────────────────────────
# 한 부서에서 두 사람이 쓰면 파일이 둘이고, 늦게 올린 쪽이 **먼저 올린 판을 덮는다**.
# 그래서 게시 바로 앞에서 그 파일의 차례를 잡는다. 못 잡으면 **올리는 것만** 미룬다 —
# 로컬 입력은 그대로 남고, `is_pending()` 이 아직 참이라 다음 주기에 저절로 다시 시도된다.
TURN_STALE_SEC = 300            # 이보다 오래된 차례 표시는 주인이 죽은 것으로 보고 가져간다
_TURN_SUFFIX = ".turn"


def turn_path(name: str) -> Path:
    """차례 파일 — 게시 폴더 옆 잠금 폴더(여러 PC 가 함께 보는 곳). 담는 것은 시각과 토큰뿐이다."""
    return pc.get_lock_dir() / f"publish-{name}{_TURN_SUFFIX}"


def _turn_alive(p: Path) -> bool:
    """살아 있는 차례인가 — 적힌 시각과 파일 시각 중 **더 최근**(미래 제외)으로 본다(PC 시계 어긋남)."""
    now = time.time()
    try:
        body = json.loads(p.read_text(encoding="utf-8"))
        at = float(body.get("at") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        at = 0.0
    try:
        mt = p.stat().st_mtime
    except OSError:
        return False                            # 그 사이에 사라졌다 — 잡을 수 있다
    sane = [x for x in (at, mt) if x <= now + 60]
    if not sane:
        return True                             # 둘 다 미래 — 살아 있는 차례를 빼앗지 않는 쪽으로 틀린다
    return (now - max(sane)) < TURN_STALE_SEC


def take_turn(name: str) -> str:
    """차례를 잡으면 토큰, 못 잡으면 빈 문자열. 낡은 차례는 **고유 이름으로 옮긴 쪽만** 가져간다."""
    p = turn_path(name)
    token = f"{os.getpid()}-{time.time_ns()}"
    body = json.dumps({"at": time.time(), "token": token}, ensure_ascii=False)
    for _ in range(2):
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _turn_alive(p):
                return ""                       # 같은 부서의 다른 PC 가 올리는 중이다
            # 낡았다 — 옮기기에 성공한 쪽만 치운다(둘이 동시에 가져가지 않게).
            # 옮긴 뒤 **그것이 정말 낡은 것이었는지** 다시 본다: 둘이 같이 「낡음」을 보고 한 쪽이 먼저
            # 새 차례를 만들었으면, 내 `replace` 가 그 **살아 있는** 차례를 옮겨 버린다(2026-11-30 리뷰 지적).
            stale = p.with_name(p.name + f".stale-{token}")
            try:
                p.replace(stale)
            except OSError:
                return ""
            if _turn_alive(stale):              # 살아 있는 차례를 가져왔다 — 되돌리고 포기한다
                try:
                    stale.replace(p)
                except OSError:
                    pass
                return ""
            continue
        except OSError:
            return ""                           # 잠금 폴더가 안 보인다(NAS 끊김) — 다음 기회에
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(body)
        except OSError:
            try:
                p.unlink(missing_ok=True)       # 본문을 못 썼으면 지운다 — 아무도 못 푸는 빈 차례를 남기지 않는다
            except OSError:
                pass
            return ""
        return token if _turn_token(p) == token else ""     # 만든 뒤 다시 확인(경쟁에서 밀렸으면 포기)
    return ""


def _turn_token(p: Path) -> str:
    try:
        return str(json.loads(p.read_text(encoding="utf-8")).get("token") or "")
    except (OSError, ValueError, TypeError, AttributeError):
        return ""


def give_turn(name: str, token: str) -> None:
    """내 차례만 놓는다 — 남이 가져간 차례는 건드리지 않는다."""
    p = turn_path(name)
    if token and _turn_token(p) == token:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def sweep_turns() -> int:
    """낡은 차례·잔여물 치우기 — 치운 개수."""
    n = 0
    try:
        for q in pc.get_lock_dir().glob(f"publish-*{_TURN_SUFFIX}*"):
            if q.name.endswith(_TURN_SUFFIX) and _turn_alive(q):
                continue
            try:
                q.unlink()
                n += 1
            except OSError:
                pass
    except OSError:
        pass
    return n


def _quick_check(p: Path) -> str:
    """사본이 온전한가 — 온전하면 빈 문자열, 아니면 사유.

    깨진 사본을 올리면 게시 폴더의 **좋은 직전 판이 판 보관으로 밀려난다**(S3 리뷰 지적).
    `quick_check` 는 전체 점검보다 훨씬 싸서 저장마다 돌려도 된다.
    """
    try:
        con = sqlite3.connect(str(p))
        try:
            row = con.execute("PRAGMA quick_check").fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        return f"{type(e).__name__}: {e}"
    got = (row[0] if row else "결과 없음") or "결과 없음"
    return "" if got == "ok" else got


def snapshot(src: Path, dst: Path) -> None:
    """일관된 사본 — SQLite 백업 API 라 쓰는 중이어도 반쯤 쓴 상태가 섞이지 않는다."""
    con = sqlite3.connect(str(src))
    try:
        out = sqlite3.connect(str(dst))
        try:
            con.backup(out)
        finally:
            out.close()
    finally:
        con.close()


def _version_name(name: str, when: datetime) -> str:
    return f"{name}-{when:%Y%m%d-%H%M%S}.db"


def _keep_version(dst: Path, name: str, on: bool, when: datetime) -> Path | None:
    """이름을 바꾸기 **전의** 판을 보관 폴더로 남긴다 — 게시마다 쌓여 백업이 된다.

    먼저 하드링크를 걸어 본다(같은 공유 안이면 바이트를 다시 보내지 않는다). 안 되면 복사한다.
    실패해도 게시는 계속한다 — 판 보관은 덤이고, 못 남겨도 직전 판은 게시 폴더에 그대로 있다.
    돌려준 경로는 **게시가 실패하면 되돌리는 데** 쓴다(아래 `publish`) — 이름 바꾸기가 실패했는데 판만 쌓이면
    재시도마다 같은 직전 판이 쌓여 **좋은 이력이 같은 사본으로 밀려난다**(2026-11-30 S3 리뷰 지적).
    """
    if not on or not dst.exists():
        return None
    vdir = pc.get_publish_versions_dir()
    stem = _version_name(name, when)[:-3]
    target = vdir / f"{stem}.db"
    for i in range(1, 100):                 # 같은 초에 두 번 게시해도 덮지 않는다(이름순 = 시간순을 지킨다)
        if not target.exists():
            break
        target = vdir / f"{stem}_{i:02d}.db"
    try:
        try:
            os.link(dst, target)            # 공유 안 하드링크 — 네트워크로 다시 보내지 않는다
        except (OSError, NotImplementedError, AttributeError):
            shutil.copyfile(dst, target)
        return target
    except OSError:
        try:
            target.unlink(missing_ok=True)  # 반쯤 쓴 판을 남기지 않는다
        except OSError:
            pass
        return None


# 판 이름에서 시각을 집는다 — `<이름>-YYYYmmdd-HHMMSS.db` (같은 초면 `_01` 이 붙는다, S3)
_VER_RE = re.compile(r"-(\d{8})-(\d{2})\d{4}(?:_\d+)?\.db$")


def version_slots(file_name: str) -> tuple[str, str] | None:
    """그 판이 든 (날, 시간대). 이름 모양이 다르면 None — **모르는 파일은 지우지 않는다**."""
    mt = _VER_RE.search(file_name)
    return (mt.group(1), mt.group(1) + mt.group(2)) if mt else None


def versions_keep_drop(files: list[Path], hours: int, days: int) -> tuple[list[Path], list[Path]]:
    """남길 판과 지울 판을 가른다 — **같은 시간대는 한 판 · 같은 날은 하루치 한 판**(2026-11-30 결정).

    새 것부터 보며 ① 아직 안 찬 **시간대** 대표를 `hours` 개까지 남기고 ② 그 뒤로는 아직 없는 **날**
    대표를 `days` 개까지 남긴다. 한 시간대·한 날의 **가장 새 판**이 대표다(그 시간의 마지막 모습).
    그래서 방금 올린 판은 늘 남고, 「어제로 되돌리기」가 되는 깊이가 날짜로 보장된다.

    옛 규칙(게시 횟수로 최근 N 판)은 많이 저장하는 날엔 반나절치밖에 안 됐다.
    판단은 **이름으로만** 한다 — 이름순 = 시간순이고(S3), 파일 시각은 복사·백업이 바꿀 수 있다.

    두 가지는 알고 쓴다(2026-11-30 리뷰):
    - 판에 적힌 시각은 **그 내용을 덮어쓴 시각**이다(판 = 덮어쓰기 직전의 내용). 그래서 「어제 판」은
      어제 마지막 게시 **직전**의 모습이다.
    - PC 시계가 되돌아가면 방금 만든 판이 더 늦은 이름의 판에 밀려 바로 지워질 수 있다. 한 소유자 파일은
      한 PC 만 올리므로 가능성은 낮고, 지워지는 것은 **이력**이다(지금 판은 게시 폴더에 그대로 있다).
    """
    keep, drop = [], []
    hour_seen: set[str] = set()
    day_seen: set[str] = set()
    for q in sorted(files, key=lambda x: x.name, reverse=True):
        slots = version_slots(q.name)
        if slots is None:
            keep.append(q)                              # 모르는 모양 — 손대지 않는다
            continue
        day, hour = slots
        if hour not in hour_seen and len(hour_seen) < max(0, hours):
            hour_seen.add(hour)                         # 그 시간대의 대표
        elif day in day_seen or len(day_seen) >= max(0, days):
            drop.append(q)
            continue                                    # 그 시간대도 그 날도 이미 대표가 있다
        day_seen.add(day)                               # 남긴 판이 그 날을 대표한다
        keep.append(q)
    return keep, drop


def prune_versions(name: str, hours: int | None = None, days: int | None = None) -> list[str]:
    """간격 규칙(시간당 한 판 + 날마다 한 판)에 들지 않는 판을 지운다 — 지운 이름 목록."""
    from app import settings as app_settings
    hours = app_settings.PUBLISH_KEEP_HOURS if hours is None else hours
    days = app_settings.PUBLISH_KEEP_DAYS if days is None else days
    if hours <= 0 and days <= 0:
        return []           # 판 보관을 끈 설정 — 새로 남기지 않을 뿐, **이미 있는 판은 지우지 않는다**
    # 이름이 **정확히** 이 소유자의 판인 것만 본다 — `glob` 은 접두만 보므로 소유자 이름이 겹치면
    # (`a` 와 `a-b`) 남의 판을 내 시간대 칸으로 세어 지울 수 있다(2026-11-30 리뷰 지적).
    mine = re.compile(rf"^{re.escape(name)}-\d{{8}}-\d{{6}}(?:_\d+)?\.db$")
    try:
        olds = [q for q in pc.get_publish_versions_dir().glob(f"{name}-*.db") if mine.match(q.name)]
    except OSError:
        return []
    gone = []
    for q in versions_keep_drop(olds, hours, days)[1]:
        try:
            q.unlink()
            gone.append(q.name)
        except OSError:
            pass
    return sorted(gone)


def publish(force: bool = False, when: datetime | None = None, overwrite: bool = False,
            hours: int | None = None, days: int | None = None) -> dict:
    """로컬 소유자 파일을 게시 폴더로 올린다 — `.tmp` 에 쓰고 `os.replace`.

    **예외를 올리지 않는다.** 끊김·권한 실패는 사유를 담아 돌려주고 로컬 파일은 그대로 둔다
    (다음 기회에 `is_pending()` 이 다시 참이라 저절로 재시도된다).

    S4 — 올리기 직전에 **부서 안 「쓰기 차례」**를 잡는다. 못 잡으면 미루고(`waited`), 내가 마지막으로
    올린 판이 아니면(= 같은 부서의 다른 PC 가 올렸다) **덮지 않는다**. `overwrite=True` 는 그 보호를 끈다 —
    사람이 두 PC 의 입력을 합친 뒤에만 쓴다.
    """
    out: dict = {"mode": mode(), "ok": True, "published": [], "skipped": [], "failed": [],
                 "at": None, "dir": "", "versions": [], "removed": [], "waited": False}
    tgt = own_file()
    if tgt is None:
        out["skipped"].append("single 모드 - 게시할 소유자 파일이 없습니다")
        return out
    from app import settings as app_settings
    hours = app_settings.PUBLISH_KEEP_HOURS if hours is None else hours
    days = app_settings.PUBLISH_KEEP_DAYS if days is None else days
    overwrite = overwrite or app_settings.PUBLISH_OVERWRITE
    name, src = tgt
    when = when or datetime.now()
    with _pub_mutex:
        state = read_publish_state()
        if _stamp(src) is None:
            out["skipped"].append(f"{name} - 아직 쓴 적이 없습니다")
            return out
        if not force and not is_pending(name, src, state):
            out["skipped"].append(f"{name} - 바뀐 것이 없습니다")
            return out
        local_tmp = src.with_suffix(".publish.tmp")
        dst_tmp, turn = None, ""
        try:
            dst = pc.published_db_path(name)
            out["dir"] = str(dst.parent)
            if not dst.parent.is_dir():
                raise OSError(f"게시 폴더가 보이지 않습니다: {dst.parent}")
            if dst.exists() and dst.resolve() == src.resolve():
                out["skipped"].append(f"{name} - 게시 폴더가 쓰는 폴더와 같습니다")
                return out
            turn = take_turn(name)                      # ⓞ 부서 안 쓰기 차례 (S4)
            if not turn:
                raise _PublishWait(f"{name} - 같은 부서의 다른 PC 가 올리는 중입니다. "
                                   "입력은 그대로 남아 있고 잠시 뒤 다시 올립니다")
            rec = (state.get("files") or {}).get(name) or {}
            now_dst = _stamp(dst)
            # S3 가 남긴 기록에는 `dst_stamp` 가 없다 — 그 자리에 올린 것은 이 PC 가 맞으니(기록이 그렇다)
            # 「내 판」으로 본다. 첫 S4 게시가 지나면 기록에 모양이 들어가 제대로 대조된다.
            mine_there = (rec.get("to") == str(dst)
                          and (not rec.get("dst_stamp")
                               or list(rec["dst_stamp"]) == list(now_dst or ())))
            # 게시 폴더에 판이 있는데 **내가 올린 그 판이 아니면** 덮지 않는다.
            # 기록이 없을 때(같은 부서 두 번째 PC 의 첫 게시 · 재설치 · publish.json 지움)도 덮지 않는다 —
            # 보호가 가장 필요한 경우에 꺼져 있었다(2026-11-30 리뷰 지적).
            if now_dst is not None and not mine_there and not overwrite:
                raise _PublishStop(
                    f"{name} - 게시 폴더에 이 PC 가 올린 것이 아닌 판이 있어 덮지 않았습니다. "
                    "같은 부서의 다른 PC 가 올렸거나 이 PC 를 다시 설치한 경우입니다. 그 판을 받아 입력을 합친 뒤 "
                    "MEETING_PUBLISH_OVERWRITE=on 으로 한 번 올려주세요(직전 판은 versions 에 남습니다)")
            mt = _stamp(src)                            # 사본을 뜨기 직전의 모양을 기록한다
            try:
                snapshot(src, local_tmp)                # ① 로컬에서 일관된 사본을 뜬다
                bad = _quick_check(local_tmp)           # ② 깨진 것을 올리지 않는다(올리면 좋은 판이 밀려난다)
            except sqlite3.Error as e:                  # 파일이 아예 DB 가 아니면 사본 뜨기부터 실패한다
                bad = f"{type(e).__name__}: {e}"
            if bad:
                raise _PublishStop(f"{name}.db 가 깨져 있어 올리지 않았습니다 ({bad}) - "
                                   "store/backups 의 어제 백업으로 되돌린 뒤 다시 켜 주세요")
            # `.tmp` 이름에 **차례 토큰**을 넣는다 — 느린 NAS 에서 복사가 차례 만료를 넘겨 다른 PC 가
            # 인수해도 둘이 같은 `.tmp` 에 쓰지 않는다(섞인 파일이 올라가는 것을 막는다, 리뷰 지적).
            dst_tmp = dst.with_name(f"{dst.name}.{turn[-12:]}.tmp")
            shutil.copyfile(local_tmp, dst_tmp)         # ③ 게시 폴더에 .tmp 로 올린다
            if _turn_token(turn_path(name)) != turn:    # 복사 중에 차례를 잃었으면 올리지 않는다
                raise _PublishWait(f"{name} - 올리는 동안 쓰기 차례를 잃었습니다. 잠시 뒤 다시 올립니다")
            ver = _keep_version(dst, name, hours > 0 or days > 0, when)   # ④ 직전 판 보관(덤 - 실패해도 계속)
            try:
                os.replace(dst_tmp, dst)                # ⑤ 이름 바꾸기 = 이 순간부터 새 판
            except OSError:
                if ver is not None:                     # 못 바꿨으면 방금 쌓은 판도 되돌린다(중복이 쌓이지 않게)
                    try:
                        ver.unlink(missing_ok=True)
                    except OSError:
                        pass
                raise
            dst_tmp = None
            out["removed"] = prune_versions(name, hours, days)   # 간격 규칙 정리는 게시할 때 함께 한다
            if ver is not None:
                out["versions"].append(ver.name)
            at = when.isoformat(timespec="seconds")
            state.setdefault("files", {})[name] = {
                "at": at, "src_stamp": list(mt or ()), "size": dst.stat().st_size, "to": str(dst),
                "dst_stamp": list(_stamp(dst) or ())}   # 다음에 올릴 때 「남이 올렸나」를 이것으로 본다(S4)
            state["last_at"], state["last_error"] = at, ""
            out["published"].append(name)
            out["at"] = at
        except _PublishWait as e:                       # 차례를 못 잡았다 — 실패가 아니라 미룸이다
            out["waited"] = True
            out["skipped"].append(str(e))
        except (OSError, sqlite3.Error, _PublishStop) as e:
            # sqlite3.Error 는 OSError 가 아니다 — 로컬 파일이 깨져 `snapshot()` 이 실패하면 여기로 와야
            # 사유가 화면에 남는다(2026-11-30 S3 리뷰 지적). 「예외를 올리지 않는다」가 이 함수의 계약이다.
            reason = str(e) if isinstance(e, _PublishStop) else f"{type(e).__name__}: {e}"
            out["ok"] = False
            out["failed"].append({"name": name, "reason": reason})
            state["last_error"] = reason
            state["last_try"] = when.isoformat(timespec="seconds")
        finally:
            give_turn(name, turn)
            for q in (local_tmp, dst_tmp):      # 반쯤 올린 .tmp 는 치운다(게시 폴더에 쓰레기를 남기지 않는다)
                if q is None:
                    continue
                try:
                    q.unlink(missing_ok=True)
                except OSError:
                    pass
            _write_publish_state(state)
    return out


def publish_status() -> dict:
    """화면·점검이 보는 「마지막 게시 시각」 — 값만 담고 아무것도 올리지 않는다.

    S5 의 「마지막으로 받은 시각」을 `fetch` 로 함께 담는다 — 설정 화면·`/healthz` 가 보는 맥락이
    `publish` 하나라서 그 옆에 붙여 주면 **화면 쪽 고칠 곳이 한 줄**로 끝난다.
    """
    tgt = own_file()
    st = read_publish_state()
    out = {"mode": mode(), "owner": owner_key() or "단독", "on": False, "name": "",
           "dir": "", "at": "", "ago_min": None, "pending": False, "keep": "", "versions": 0,
           "fetch": fetch_status(),
           "last_error": st.get("last_error", ""), "text": "게시하지 않습니다 (단독 모드)"}
    if tgt is None:
        return out
    from app import settings as app_settings
    name, src = tgt
    rec = (st.get("files") or {}).get(name) or {}
    # `keep` 은 사람이 읽는 한 줄이다 — 판은 개수가 아니라 **간격**으로 남는다(2026-11-30 결정)
    out.update(on=bool(app_settings.PUBLISH), name=name,
               keep=f"시간당 1판 {int(app_settings.PUBLISH_KEEP_HOURS)}시간 + 날마다 1판 "
                    f"{int(app_settings.PUBLISH_KEEP_DAYS)}일",
               at=rec.get("at", ""), pending=is_pending(name, src, st))
    try:
        out["dir"] = str(pc.get_publish_dir())
        out["versions"] = len(list(pc.get_publish_versions_dir().glob(f"{name}-*.db")))
    except OSError:
        pass
    if out["at"]:
        try:
            out["ago_min"] = max(0, int((datetime.now()
                                         - datetime.fromisoformat(out["at"])).total_seconds() // 60))
        except ValueError:
            out["ago_min"] = None
    at_txt = (out["at"] or "").replace("T", " ")
    out["text"] = ((f"마지막 게시 {at_txt}" if at_txt else "아직 게시한 적이 없습니다")
                   + (" · 올릴 것이 밀려 있습니다" if out["pending"] else ""))
    if out["last_error"] and out["pending"]:
        out["text"] += f" ({out['last_error'][:60]})"
    return out


def mark_dirty() -> None:
    """저장이 끝났다 — 배경 스레드를 깨운다(사람은 기다리지 않는다)."""
    _pub_wake.set()


def _publish_loop() -> None:
    """저장이 끝나면 조금 모아서 한 번에 올리고, 못 올렸으면 주기적으로 다시 시도한다."""
    from app import settings as app_settings
    delay = max(0, int(app_settings.PUBLISH_DELAY_SEC))
    retry = max(5, int(app_settings.PUBLISH_RETRY_SEC))
    while True:
        woken = _pub_wake.wait(retry)
        _pub_wake.clear()
        if woken and delay:
            time.sleep(delay)                   # 연달아 저장할 때 한 번만 올린다
            _pub_wake.clear()
        try:
            publish()
        except Exception as e:  # noqa: BLE001 — 배경 스레드가 죽으면 다시 올릴 사람이 없다
            print(f"[meeting] 게시 실패(배경): {type(e).__name__}: {e}", flush=True)


def start_publisher(session_factory=None) -> bool:
    """저장할 때마다 게시한다 — 세션 공장에 이벤트를 달고 배경 스레드를 띄운다.

    `app/main.py` 가 서버 시작 때 부른다. single 모드·게시 끔(`MEETING_PUBLISH=off`)이면 아무것도 하지 않는다.
    S5 — **받아오기는 게시와 별개**라 게시를 꺼도 띄운다(올리지 않는 PC 도 남의 판은 읽어야 한다).
    """
    global _pub_thread
    from app import settings as app_settings
    start_fetcher()
    if not is_split() or not app_settings.PUBLISH:
        return False
    if session_factory is not None and not getattr(session_factory, "_meeting_publish_hooked", False):
        from sqlalchemy import event

        @event.listens_for(session_factory, "after_commit")
        def _after_commit(_session):  # noqa: ANN001
            mark_dirty()
        session_factory._meeting_publish_hooked = True      # noqa: SLF001 — 두 번 달지 않게
    if _pub_thread is None or not _pub_thread.is_alive():
        sweep_turns()               # 주인 없이 남은 쓰기 차례·잔여물 치우기(S4) — 켤 때 한 번
        _pub_thread = threading.Thread(target=_publish_loop, name="meeting-publish", daemon=True)
        _pub_thread.start()
    mark_dirty()                    # 지난번에 못 올린 것이 있으면 지금 올린다
    return True


# ── 받아오기 · 합본 (S5) ───────────────────────────────────────────────────
FETCH_STATE_NAME = "fetch.json"     # 로컬 기록 — 무엇을 언제 받았나 + 지금 합본 세대
_fetch_mutex = threading.Lock()     # 받아오기는 한 번에 하나만(배경 스레드와 「지금 다시 읽기」가 겹치지 않게)
_fetch_wake = threading.Event()     # 화면을 열면 깨운다
_fetch_thread: threading.Thread | None = None
_fetch_at = 0.0                     # 마지막으로 받아온 시각(monotonic) — 「너무 잦으면 묶어서」
_gen: str | None = None             # 지금 합본 세대(프로세스 안 정본 — 새 세대를 만드는 것은 이 프로세스다)


def forget_cache() -> None:
    """경로·환경이 바뀌었다 — 기억한 합본 세대를 버린다(`config.paths.invalidate_cache` 가 부른다)."""
    global _gen, _views_memo
    _gen = None
    _views_memo = None


def fetch_state_path() -> Path:
    return pc.get_store_dir() / FETCH_STATE_NAME


def read_fetch_state() -> dict:
    """받아온 기록 — 없거나 깨졌으면 빈 기록(다시 받으면 된다)."""
    try:
        d = json.loads(fetch_state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_fetch_state(d: dict) -> None:
    p = fetch_state_path()
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass                    # 기록을 못 써도 받은 것은 그대로 쓴다 — 다음에 한 번 더 받을 뿐이다


def gen_of(path: Path) -> str:
    """합본 파일 이름에서 세대를 뽑는다 — `_combined-<세대>.db`."""
    stem = path.stem
    return stem[len(pc.COMBINED_PREFIX):] if stem.startswith(pc.COMBINED_PREFIX) else ""


def current_gen() -> str:
    """지금 쓰는 합본 세대 — 없으면 빈 문자열. 파일이 사라졌으면 기록을 다시 본다.

    기억한 세대의 파일이 없어지는 경우가 둘 있다: 처음 읽을 때(없는 세대가 적혀 있다)와
    같은 PC 의 **다른 프로세스**(`check_env`·둘째 서버)가 새 세대를 만들고 옛 것을 치운 때.
    그때 기록을 다시 읽으면 그 프로세스가 만든 세대를 따라간다.
    """
    global _gen
    if _gen is None or (_gen and not pc.combined_db_path(_gen).exists()):
        g = str(read_fetch_state().get("gen") or "")
        _gen = g if g and pc.combined_db_path(g).exists() else ""
    return _gen


def published_others() -> list[tuple[str, Path]]:
    """게시 폴더에 올라온 **남의** 소유자 파일 — 내 것은 받지 않는다(내 로컬 파일이 이긴다).

    `_` 로 시작하는 이름(닻·합본 같은 파생물)과 판 보관 폴더는 보지 않는다.
    """
    mine = own_name()
    try:
        files = sorted(pc.get_publish_dir().glob("*.db"))
    except OSError:                         # 게시 폴더가 안 보인다(NAS 끊김) — 직전에 받은 것으로 돈다
        return []
    return [(p.stem, p) for p in files if not p.stem.startswith("_") and p.stem != mine]


def _combine(files: list[Path], gen: str) -> dict:
    """받은 파일들을 **한 파일**로 모은다(S5) — 모을 때는 한 파일씩 붙여 ATTACH 한도를 쓰지 않는다.

    **양쪽에 나뉘는 표**(`closure`·`block_transfer`·`alias`·`report_item`…)는 덧붙이는 **기록**이라
    한 줄도 사라지면 안 된다(종결 승인·이관 줄). 그래서 그 표는 **파일마다 다른 밴드**를 정수 PK 와
    딸린 참조 칸에 더해 담는다 — 두 파일이 같은 번호를 써도 겹치지 않는다(S5 리뷰 필수 2).
    그 밖(소유자가 하나인 표)은 `INSERT OR IGNORE` 로 흘리고 **센다**: `dropped`(사람이 봐야 하는 겹침,
    어느 파일·표인지 `drops` 에 남긴다)와 `folded`(설계대로 접히는 `alias` 중복 — docs/10 2장)로 나눈다.
    평소 `dropped` 는 0 이다: S4 뒤 새 번호는 소유자 띠에서 나오고(`pk_base`), S7 이 가를 옛 자료는
    한 줄짜리 수열에서 왔다. 0 이 아니면 **이름이 앞선 파일의 줄이 남았다**는 뜻이라 설정 화면에 띄운다.
    다 모은 뒤 `quick_check` 로 보고 이름을 바꾼다.
    """
    from sqlalchemy import Integer, create_engine

    from app import db as appdb
    from app import models  # noqa: F401 — 모델 등록 부수효과

    out = {"gen": gen, "rows": 0, "dropped": 0, "folded": 0, "drops": {}, "files": [], "reason": ""}
    path = pc.combined_db_path(gen)
    tmp = path.with_suffix(".db.part")
    try:
        tmp.unlink(missing_ok=True)
    except OSError:
        pass
    eng = create_engine(f"sqlite:///{tmp.as_posix()}")
    try:
        appdb.Base.metadata.create_all(eng)     # 세대마다 새 파일 — 늘 지금 모양이다
    finally:
        eng.dispose()
    want = list(appdb.Base.metadata.tables)
    con = sqlite3.connect(str(tmp))
    try:
        for i, f in enumerate(files):
            # 파일마다 다른 밴드 — 양쪽 표의 번호가 겹쳐도 가려지지 않는다. 뷰가 여기에 `MIX_BAND` 를 더
            # 얹으므로 로컬 파일이 쓰는 ID_BAND·×2 자리와도 섞이지 않는다(파일 1000개까지 PK 띠를 넘지 않는다).
            off = (i + 1) * ID_BAND
            con.execute("ATTACH DATABASE ? AS src", (str(f),))
            try:
                src_t = {r[0] for r in con.execute("SELECT name FROM src.sqlite_master WHERE type='table'")}
                for name in want:
                    if name not in src_t:
                        continue
                    table = appdb.Base.metadata.tables[name]
                    cols = [r[1] for r in con.execute(f'PRAGMA src.table_info("{name}")')]
                    keep = [c.name for c in table.columns if c.name in cols]
                    if not keep:
                        continue
                    banded = {c.name for c in table.columns
                              if name in SPLIT_TABLES and isinstance(c.type, Integer)
                              and c.name in ("id",) + BANDED_REFS.get(name, ())}
                    q = ", ".join(f'"{c}"' for c in keep)
                    sel = ", ".join(f'"{c}" + {off}' if c in banded else f'"{c}"' for c in keep)
                    n_src = con.execute(f'SELECT count(*) FROM src."{name}"').fetchone()[0]
                    cur = con.execute(f'INSERT OR IGNORE INTO main."{name}" ({q}) SELECT {sel} FROM src."{name}"')
                    got = max(0, cur.rowcount)
                    out["rows"] += got
                    lost = max(0, n_src - got)
                    if not lost:
                        continue
                    if name in FOLD_TABLES:         # 설계대로 접히는 중복(docs/10 2장) — 경고가 아니다
                        out["folded"] += lost
                    else:
                        out["dropped"] += lost
                        out["drops"][f"{f.stem}.{name}"] = lost
                con.commit()
                out["files"].append(f.stem)
            finally:
                con.execute("DETACH DATABASE src")
    except sqlite3.Error as e:
        out["reason"] = f"{type(e).__name__}: {e}"
    finally:
        con.close()
    if not out["reason"]:
        out["reason"] = _quick_check(tmp)
    if out["reason"]:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return out
    os.replace(tmp, path)       # 아무도 붙어 있지 않은 **새 이름**이라 안전하다
    return out


def sweep_combined(keep: str = "") -> int:
    """옛 세대 합본·반쯤 만든 조각을 치운다 — 치운 개수.

    아직 붙어 있는 파일은 Windows 에서 지워지지 않는다(PermissionError) — 그냥 두고 다음에 다시 치운다.
    """
    n = 0
    live = pc.combined_db_path(keep).name if keep else ""
    try:
        olds = list(pc.get_store_dir().glob(f"{pc.COMBINED_PREFIX}*"))
    except OSError:
        return 0
    for q in olds:
        if q.name == live:
            continue
        try:
            q.unlink()
            n += 1
        except OSError:
            pass                # 누군가 읽는 중이다 — 다음 기회에
    return n


def _gen_name(when: datetime) -> str:
    """세대 이름 — 이름순 = 시간순. 같은 초에 두 번 만들어도 겹치지 않게 뒤에 번호를 붙인다."""
    stem = f"{when:%Y%m%d-%H%M%S}"
    for i in range(0, 100):
        gen = stem if i == 0 else f"{stem}_{i:02d}"
        if not pc.combined_db_path(gen).exists():
            return gen
    return f"{stem}_{os.getpid()}"


def fetch(force: bool = False, when: datetime | None = None) -> dict:
    """게시 폴더의 **남의 판**을 로컬로 받아 합본을 다시 만든다 (S5).

    **예외를 올리지 않는다.** 못 붙거나 깨졌으면 사유만 담고 **직전에 받은 것을 그대로 쓴다** —
    화면은 그 합본으로 계속 뜬다.
    """
    global _gen, _fetch_at
    out: dict = {"mode": mode(), "ok": True, "fetched": [], "skipped": [], "failed": [], "sources": 0,
                 "gen": "", "rows": 0, "dropped": 0, "folded": 0, "drops": {}, "at": None,
                 "combined": False}
    if not is_split():
        out["skipped"].append("single 모드 - 받아올 남의 판이 없습니다")
        return out
    when = when or datetime.now()
    with _fetch_mutex:
        _fetch_at = time.monotonic()
        state = read_fetch_state()
        files = dict(state.get("files") or {})
        others = published_others()
        changed = False
        for name, src in others:
            dst = pc.fetched_db_path(name)
            st = _stamp(src)
            rec = files.get(name) or {}
            if (not force and dst.exists() and st is not None
                    and list(rec.get("stamp") or []) == list(st)):
                out["skipped"].append(name)
                continue
            part = dst.with_suffix(".db.part")
            try:
                # 네트워크 파일을 **SQLite 로 열지 않는다** — 바이트만 복사하고 점검은 로컬 사본에서 한다.
                shutil.copyfile(src, part)
                bad = _quick_check(part)
                if bad:
                    raise _PublishStop(f"{name} - 받은 사본이 온전하지 않습니다({bad}). "
                                       "직전에 받은 것으로 계속 보여 줍니다")
                os.replace(part, dst)           # 받은 파일은 붙여 두지 않으므로 덮어써도 된다
            except (OSError, _PublishStop) as e:
                out["ok"] = False
                out["failed"].append({"name": name, "reason": str(e) if isinstance(e, _PublishStop)
                                      else f"{type(e).__name__}: {e}"})
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    pass
                continue
            files[name] = {"at": when.isoformat(timespec="seconds"), "stamp": list(st or ())}
            out["fetched"].append(name)
            changed = True
        # 받아 둔 것 전부로 합본을 만든다 — 지금 못 받은 소유자도 **직전에 받은 판**으로 보인다.
        # 소유자를 바꾼 PC 에는 **내 이름의 옛 사본**이 남아 있을 수 있다 — 그건 쓰지 않는다(S5 리뷰 제안):
        # 내 줄은 로컬 파일에 있으니 합본에 또 들어가면 양쪽 표에서 두 번 보인다.
        mine_name = own_name()
        files = {n: v for n, v in files.items() if n != mine_name and pc.fetched_db_path(n).exists()}
        have = [pc.fetched_db_path(n) for n in sorted(files)]
        out["sources"] = len(have)
        if have and (changed or force or not current_gen()):
            rep = _combine(have, _gen_name(when))
            if rep["reason"]:
                out["ok"] = False
                out["failed"].append({"name": "합본", "reason": rep["reason"]})
            else:
                _gen = rep["gen"]
                out.update(gen=rep["gen"], rows=rep["rows"], dropped=rep["dropped"],
                           folded=rep["folded"], drops=dict(rep["drops"]), combined=True)
                if rep["dropped"]:      # 두 소유자 파일이 같은 번호를 썼다 — 사람이 봐야 한다
                    print(f"[meeting] 주의: 합본에서 번호가 겹쳐 가려진 줄 {rep['dropped']}개 "
                          f"({', '.join(f'{k} {v}' for k, v in sorted(rep['drops'].items())[:4])})"
                          " - 이름이 앞선 파일의 줄이 남았습니다", flush=True)
                sweep_combined(rep["gen"])
        state["files"] = files
        state["gen"] = current_gen()
        state["sources"] = out["sources"]
        state["at"] = when.isoformat(timespec="seconds") if (out["fetched"] or out["combined"]) \
            else state.get("at", "")
        state["tried_at"] = when.isoformat(timespec="seconds")
        state["last_error"] = out["failed"][0]["reason"] if out["failed"] else ""
        state["rows"] = out["rows"] if out["combined"] else state.get("rows", 0)
        for k in ("dropped", "folded", "drops"):        # 합본을 다시 만들었을 때만 갱신한다
            state[k] = out[k] if out["combined"] else state.get(k, 0 if k != "drops" else {})
        out["at"] = state["at"] or None
        _write_fetch_state(state)
    return out


def fetch_status() -> dict:
    """화면·점검이 보는 「마지막으로 받은 시각」 — 값만 담고 아무것도 받지 않는다."""
    st = read_fetch_state()
    out = {"mode": mode(), "on": False, "at": "", "tried_at": "", "ago_min": None, "sources": 0,
           "gen": "", "rows": 0, "dropped": 0, "folded": 0, "drops": {}, "dir": "",
           "last_error": st.get("last_error", ""), "text": "받아오지 않습니다 (단독 모드)"}
    if not is_split():
        return out
    from app import settings as app_settings
    out.update(on=bool(app_settings.FETCH), at=st.get("at", "") or "", gen=current_gen(),
               tried_at=st.get("tried_at", "") or "",
               sources=int(st.get("sources") or 0), rows=int(st.get("rows") or 0),
               dropped=int(st.get("dropped") or 0), folded=int(st.get("folded") or 0),
               drops=dict(st.get("drops") or {}))
    try:
        out["dir"] = str(pc.get_publish_dir())
    except OSError:
        pass
    if out["at"]:
        try:
            out["ago_min"] = max(0, int((datetime.now()
                                         - datetime.fromisoformat(out["at"])).total_seconds() // 60))
        except ValueError:
            out["ago_min"] = None
    at_txt = (out["at"] or "").replace("T", " ")
    out["text"] = (f"마지막으로 받음 {at_txt} · 남의 판 {out['sources']}개"
                   if at_txt else "아직 받은 적이 없습니다")
    # 「받음」은 **바뀐 것이 있었던** 때다. 방금 확인했는데 바뀐 것이 없으면 그 시각을 함께 보여 준다 —
    # 그러지 않으면 한 시간 전 값이 떠서 끊긴 것처럼 보인다(S5 리뷰 제안).
    tried = (out["tried_at"] or "").replace("T", " ")
    if tried and tried != at_txt:
        out["text"] += f" · 확인 {tried[11:16] or tried}"
    if out["dropped"]:
        first = ", ".join(f"{k} {v}" for k, v in sorted(out["drops"].items())[:2])
        out["text"] += f" (번호가 겹쳐 가려진 줄 {out['dropped']}개{': ' + first if first else ''})"
    if out["last_error"]:
        out["text"] += f" ({out['last_error'][:60]})"
    return out


def fetch_soon() -> None:
    """화면을 열었다 — 배경 스레드를 깨운다. 너무 잦으면 묶인다(사람은 기다리지 않는다)."""
    if is_split():
        _fetch_wake.set()


def fetch_now(when: datetime | None = None) -> dict:
    """설정 화면 「지금 다시 읽기」 — 그 자리에서 한 번 받는다(바뀐 것만)."""
    return fetch(when=when)


def _fetch_loop() -> None:
    """화면을 열 때 묶어서, 그 사이에도 주기로 받아온다."""
    from app import settings as app_settings
    period = max(5, int(app_settings.FETCH_SEC))
    gap = max(0, int(app_settings.FETCH_MIN_SEC))
    while True:
        woken = _fetch_wake.wait(period)
        _fetch_wake.clear()
        if woken and (time.monotonic() - _fetch_at) < gap:
            continue                    # 방금 받았다 — 묶어서 다음 주기에 한 번만 본다
        try:
            fetch()
        except Exception as e:  # noqa: BLE001 — 배경 스레드가 죽으면 남의 판이 영구히 안 보인다
            print(f"[meeting] 받아오기 실패(배경): {type(e).__name__}: {e}", flush=True)


def start_fetcher() -> bool:
    """남의 게시본을 받아오는 배경 스레드를 띄운다 (S5).

    게시(`MEETING_PUBLISH=off`)와 **별개**로 돈다 — 올리지 않는 PC 도 남의 판은 읽어야 한다.
    """
    global _fetch_thread
    from app import settings as app_settings
    if not is_split() or not app_settings.FETCH:
        return False
    if _fetch_thread is None or not _fetch_thread.is_alive():
        sweep_combined(current_gen())       # 주인 없이 남은 옛 세대·조각 치우기 — 켤 때 한 번
        _fetch_thread = threading.Thread(target=_fetch_loop, name="meeting-fetch", daemon=True)
        _fetch_thread.start()
    _fetch_wake.set()                       # 켜자마자 한 번 받는다(사람을 기다리게 하지 않는다)
    return True


def status() -> dict:
    """설정 화면·check_env 용 한 줄 요약."""
    return {"mode": mode(), "owner": owner_key() or "단독", "dept": dept_key(),
            "masters_writable": may_write_masters(), "publish": publish_status(),
            "fetch": fetch_status(),            # S5 — 「마지막으로 받은 시각」·남의 판 개수
            "reads": [{"schema": s, "path": str(p)} for s, p in read_attachments()],
            "band": band_index(owner_key()), "id_code": owner_code(), "band_warnings": list(BAND_WARNINGS),
            # 공용 소유 표에 이 PC 가 쓴 횟수 — 그 줄은 이 PC 에만 남는다(소유 모델 결정 대기, 할 일 6)
            "shared_writes": dict(FOREIGN_WRITES),
            "files": [{"schema": s, "path": str(p), "exists": p.exists()} for s, p in attachments()]}


def owner_code() -> str:
    """ID 에 넣는 소유자 코드 — `ISS-2026-**D3**-0007`. single 모드면 빈 문자열(옛 모양 그대로).

    `app/services/writing._next_seq` 가 이것을 쓴다. 두 PC 가 **서로 다른 코드**로 번호를 세므로
    「기존 최대 + 1」이 겹치지 않는다. 이미 있는 ID 는 건드리지 않는다(원칙 8).
    """
    own = owner_key()
    if not own:
        return ""
    if own == SHARED:
        return "CO"
    # 여덟 자까지 그대로 쓴다 — 넉 자로 줄이면 `DEPT1`·`DEPT2` 가 같은 코드가 되어 두 PC 가 같은 ID 를 뽑는다
    return re.sub(r"[^A-Za-z0-9]", "", own).upper()[:8] or f"B{band_index(own)}"
