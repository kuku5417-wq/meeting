"""app/db.py — SQLAlchemy 엔진·세션·Base.

DB 위치는 `config.paths.db_path()` 가 정한다. 테이블 생성은 `init_db()` 의 `create_all` —
기존 테이블은 건드리지 않는다(비파괴).

결정 ⑩(2026-11-30, M17 S2) — **소유자별 파일**. `MEETING_OWNER` 를 준 PC 는 빈 닻 파일을 열고
소유자별 파일을 ATTACH 한다(`modules/store.py`). 소유자가 없으면 지금까지와 같은 `meeting.db` 하나다.
"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app import settings
from modules import store      # 전환 지점 — 저장 소유자(결정 ⑩). app 을 import 하지 않으므로 순환이 없다


class Base(DeclarativeBase):
    pass


def _make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        args: dict = {"check_same_thread": False}
        # 결정 ⑩ S5 — 합본(남의 게시본)을 `file:…?mode=ro` 로 붙여 **SQLite 가 쓰기를 막게** 한다.
        # URI 를 쓰려면 연결을 열 때 켜 두어야 한다. 보통 경로는 URI 모드에서도 그대로 열린다(실측).
        if store.is_split():
            args["uri"] = True
        eng = create_engine(url, connect_args=args)

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _rec):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            # split 모드(결정 ⑩)에서는 파일을 넘는 외래키를 SQLite 가 못 본다(실측: no such table: dp.department).
            # 제약 DDL 은 각 파일에 남지만 검사는 끈다 — 참조 무결성은 서비스 코드가 지킨다.
            cur.execute("PRAGMA foreign_keys = " + ("OFF" if store.is_split() else "ON"))
            # 저널은 롤백(DELETE)로 고정한다 — 네트워크 드라이브에서 WAL 이 깨지기 때문(결정 ①).
            # split 모드(결정 ⑩)에서는 파일이 로컬이고 한 PC 만 쓰므로 기다릴 일이 없지만, 저널·대기 설정은
            # single 모드와 같게 두어 두 모드가 같은 모양으로 열리게 한다. 쓰기 순서는 S4 의 「쓰기 차례」가 맡는다.
            cur.execute("PRAGMA journal_mode = DELETE")
            cur.execute(f"PRAGMA busy_timeout = {settings.DB_BUSY_TIMEOUT_MS}")
            cur.close()

        return eng
    return create_engine(url)


engine = _make_engine(settings.database_url())

# 결정 ⑩ — 소유자별 파일 배선(ATTACH · 합침 뷰 · 쓰기 라우팅). single 모드면 아무것도 하지 않는다.
if settings.database_url().startswith("sqlite"):
    store.install(engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def lock_path():
    from config import paths as pc
    return pc.get_data_dir() / "meeting.lock"


if settings.DB_LOCK and settings.database_url().startswith("sqlite"):
    from app.services import nas_lock as _nas_lock
    _nas_lock.install(SessionLocal, lock_path)      # 결정 ① 4-b — 쓰기 트랜잭션은 NAS 잠금 파일을 잡고


def init_db() -> None:
    """모든 모델 테이블 생성(없는 것만).

    split 모드(결정 ⑩)에서는 **소유자별 파일마다 그 파일의 표만** 만든다 — 닻 파일(main)에는 표를
    만들지 않는다. 표가 main 에 생기면 수식 없는 이름이 거기로 가 소유자별 파일이 무용지물이 된다.
    """
    from app import models  # noqa: F401  — 모델 등록 부수효과
    from modules import store

    if store.is_split():
        store.prepare()
        return
    _drop_changed_tables()          # 모양이 바뀐 임시 표는 먼저 버리고(아래) — create_all 이 새 모양으로 만든다
    Base.metadata.create_all(engine)
    _add_missing_columns()


# create_all 은 이미 있는 표에 열을 더하지 않는다 — 나중에 생긴 열은 여기서 비파괴로 보강한다(SQLite 전용)
_LATER_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("memo", "revises_id", "VARCHAR(24) REFERENCES memo(id)"),     # 2026-10-21 원문 수정본
    ("photo_link", "caption", "VARCHAR(80) NOT NULL DEFAULT ''"),  # 2026-10-21 사진 이름
    ("photo_link", "note", "TEXT NOT NULL DEFAULT ''"),            # 2026-10-21 사진 설명
    ("block_tag", "dismissed", "BOOLEAN NOT NULL DEFAULT 0"),      # 2026-10-21 사람이 뺀 태그
    ("hull", "title", "VARCHAR(128)"),                             # 2026-10-21 pjtlist 동기화
    ("hull", "dock", "VARCHAR(32)"),
    ("hull", "ship_class", "VARCHAR(32)"),
    ("hull", "source", "VARCHAR(16)"),
    ("block", "draft_state", "VARCHAR(8) NOT NULL DEFAULT 'none'"),   # 2026-10-23 M9 이슈 원장
    ("block", "row_version", "INTEGER NOT NULL DEFAULT 0"),          # 2026-11-13 결정 ① 판 번호
    ("block", "cause_text", "TEXT NOT NULL DEFAULT ''"),
    ("block", "action_text", "TEXT NOT NULL DEFAULT ''"),
    ("block", "decision_needed", "TEXT NOT NULL DEFAULT ''"),
    ("block", "important", "BOOLEAN NOT NULL DEFAULT 0"),
    ("meeting", "kind", "VARCHAR(8) NOT NULL DEFAULT 'share'"),          # 2026-10-23 M10 회의마다 따로
    ("meeting", "title", "VARCHAR(128) NOT NULL DEFAULT ''"),
    ("meeting", "owner_dept_id", "VARCHAR(16)"),
    ("meeting", "held_on", "DATE"),
    ("meeting", "status", "VARCHAR(8) NOT NULL DEFAULT '구성 중'"),
    ("meeting", "start_mode", "VARCHAR(8)"),
    ("meeting", "version", "INTEGER NOT NULL DEFAULT 0"),
    ("meeting", "hull_id", "VARCHAR(16)"),
    ("meeting", "order_json", "TEXT NOT NULL DEFAULT ''"),               # 2026-10-23 M11 공유회 부서 순서
    ("report_item", "dept_id", "VARCHAR(16)"),                           # M11 공유회 부서 칸
    ("report_item", "free_on", "BOOLEAN NOT NULL DEFAULT 0"),            # 2026-11-24 결정 ⑦ 15-2 자유 편집
    ("report_item", "objects_json", "TEXT NOT NULL DEFAULT ''"),
    ("report_item", "prev_json", "TEXT NOT NULL DEFAULT ''"),
    ("report_item", "free_rev", "INTEGER NOT NULL DEFAULT 0"),
    ("meeting_comment", "kind", "VARCHAR(8) NOT NULL DEFAULT 'comment'"), # 2026-10-23 M12 코멘트 / 결정
    ("meeting_comment", "created_at", "DATETIME"),
    ("block", "due_event", "VARCHAR(8) NOT NULL DEFAULT ''"),           # 2026-10-23 F21 일정 경보
    ("block", "due_date", "DATE"),
    ("block", "alert_days", "INTEGER"),
    ("block", "alert_off_reason", "TEXT NOT NULL DEFAULT ''"),
    ("block", "alert_off_at", "DATETIME"),
    ("block", "alert_off_date", "DATE"),
    ("metric_def", "hidden", "BOOLEAN NOT NULL DEFAULT 0"),            # F16 숨기기
    ("metric_value", "human", "BOOLEAN NOT NULL DEFAULT 0"),           # F16 사람 값(블록 없이 넣어도 AI 가 덮지 않게)
    ("report_item", "table_id", "INTEGER REFERENCES metric_table(id)"),  # 2026-10-29 기간 표 단독 장
    ("closure", "created_at", "DATETIME"),       # 2026-11-30 결정 ⑩-a — 파일을 넘어 줄 순서를 매긴다(M17 S4)
    ("directive", "reports_id", "INTEGER REFERENCES directive(id)"),   # 2026-11-30 결정 ⑩-b ㉯ — 완료 보고는 새 줄(M17 S6)
)


# 칸을 **뺀** 표 — SQLite 는 ALTER TABLE DROP COLUMN 이 없고, 옛 칸이 NOT NULL 이면 새 코드의 INSERT 가 깨진다.
# 담고 있는 것이 금방 다시 생기는 값일 때만 통째로 버리고 다시 만든다(`create_all` 이 새 모양으로 만든다).
_REBUILD_IF_HAS: tuple[tuple[str, str], ...] = (
    ("edit_lock", "label"),      # 2026-11-24 15-7 — 편집 잠금에서 「어디서」를 빼기로 했다(최소수집). 잠금은 사라져도 10분이면 어차피 풀린다
)


def _drop_changed_tables(eng: Engine | None = None) -> None:
    """모양이 바뀐 **임시** 표를 버린다 — 바로 뒤의 `create_all` 이 새 모양으로 다시 만든다."""
    eng = eng or engine
    if eng.dialect.name != "sqlite":
        return
    from sqlalchemy import text
    with eng.begin() as conn:
        for table, col in _REBUILD_IF_HAS:
            have = {r[1] for r in conn.execute(text(f"PRAGMA table_info({table})"))}
            if col in have:
                conn.execute(text(f"DROP TABLE {table}"))


def _add_missing_columns(eng: Engine | None = None) -> None:
    eng = eng or engine
    if eng.dialect.name != "sqlite":
        return
    from sqlalchemy import text
    with eng.begin() as conn:
        for table, col, ddl in _LATER_COLUMNS:
            have = {r[1] for r in conn.execute(text(f"PRAGMA table_info({table})"))}
            if have and col not in have:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def get_session() -> Iterator[Session]:
    """FastAPI 의존성 — 요청당 세션 1개.

    결정 ⑩ S5 — 화면을 열 때 **남의 게시본을 받아올 때가 됐는지** 배경 스레드를 깨운다.
    여기서 기다리지 않는다(이벤트 하나만 올린다) — 받아오기는 배경에서 돌고, 너무 잦으면 묶인다.
    """
    store.fetch_soon()
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()
