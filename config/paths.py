"""config/paths.py — 전환 지점: 저장 위치 (meeting 주간 회의자료·지식화).

shi 규약(전환 지점 네 곳)의 첫 번째. **경로 리터럴은 이 파일에만 둔다**(공통지침 1: 경로 하드코딩 금지).
옛 이름 `path_config.py` 는 이 파일을 부르는 얇은 래퍼로 남아 있다(import 13곳을 한꺼번에 고치지 않기 위해 —
래퍼 제거는 계획 단계 11).

이 앱의 데이터(SQLite DB·사진 원본·내보낸 PPT)는 중앙 parquet 폴더를 오염시키지 않도록 `<base>/meeting` 에 둔다.
이 앱은 parquet 을 **생산하지 않는다**(공통규칙 2: 단일 생산자 = data_manager_F). 중앙 parquet 은
`pjtlist`·`milestone` 만 **읽는다**(2026-10-21, `app/services/central.py`).

결정 ⑤(2026-11-13) — **경로 존재로 망을 판정하지 않는다.** 사내망/사외망은 `config.settings.net()`
(`.claude/shi.json` 의 `net`) 하나로 정하고, NAS 는 사내망일 때만 쓴다.
비밀(.env) 읽기는 `config.settings` 가 맡는다.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from config import settings as cfg

BASE_DIR = cfg.ROOT                             # meeting/
CODE_DIR = BASE_DIR.parent                      # code_N/
DATA_LOCAL = CODE_DIR / "data"                  # code_N/data (폴백 base)

DATA_SUBDIR = "meeting"
DB_NAME = "meeting.db"

# 결정 ⑩(2026-11-30, M17 S2) — 소유자별 파일. 소유자가 정해진 PC 는 `meeting.db` 하나가 아니라
# `store/` 안의 파일 여러 개를 쓴다. 누가 무엇을 쓰는지는 `modules/store.py` 가 정하고,
# **경로 리터럴은 여기에만** 둔다(공통지침 1).
STORE_SUBDIR = "store"              # 로컬에서 쓰는 소유자별 파일
PUBLISH_SUBDIR = "published"        # 게시된 판(S3 에서 NAS 로 바뀐다)
STORE_MAIN_NAME = "_main.db"        # 빈 닻 파일 — 표가 없고 ATTACH 를 걸기 위한 자리
FETCH_SUBDIR = "fetched"            # 받아온 **남의 게시본** 사본(S5) — 읽기 전용 파생물
COMBINED_PREFIX = "_combined-"      # 합본(S5) — 파생물이라 지워도 다시 만든다. 이름에 **세대**가 붙는다
PUBLISH_VERSIONS_SUBDIR = "versions"   # 게시된 판 보관(S3) — 게시할 때마다 직전 판이 쌓인다
LOCK_SUBDIR = "locks"               # 편집 잠금 파일(S3, 발견 2) — 여러 PC 가 함께 보는 곳

_ensured: set[Path] = set()


def _ensure(d: Path) -> Path:
    """디렉토리 생성 — **만든 뒤에만** 기억한다(성공한 폴더는 프로세스당 1회만 시도).

    실패를 기억하면 NAS 가 끊긴 채로 서버를 켠 PC 에서 `published/`·`locks/` 가 **다시 붙어도 영구히**
    안 만들어진다(2026-11-30 S3 리뷰 지적). 그래서 실패는 기억하지 않고 다음 호출에서 또 시도한다.
    """
    if d not in _ensured:
        try:
            d.mkdir(parents=True, exist_ok=True)
            _ensured.add(d)
        except Exception:  # noqa: BLE001 — 권한/NAS 미가용 → 실제 저장 시점에 표면화(기억하지 않는다)
            pass
    return d


@lru_cache(maxsize=1)
def _nas_base() -> Path | None:
    """NAS base 경로 — **사내망이고 설정이 있을 때**. 경로가 보이는지는 보지 않는다.

    결정 ⑤: 경로 존재로 망을 추론하지 않는다. 단계 5: 사내망에서 NAS 가 아직 안 보여도
    **로컬로 폴백하지 않는다** — 폴백하면 사내망 자료가 조용히 각자 PC 에 쌓인다.
    연결은 `modules/nas.py` 가 하고, 연결 전에는 `app/main.py` 가 쓰기를 막는다.
    """
    if not cfg.is_internal():
        return None
    nas = cfg.value("NAS_BASE_PATH")
    return Path(nas) if nas else None


def is_internal() -> bool:
    """사내망인가 — `.claude/shi.json` 의 `net` 하나로 정한다(자동 감지 없음)."""
    return cfg.is_internal()


def _local_base() -> Path:
    base = cfg.value("DATA_PATH")
    return Path(base) if base else DATA_LOCAL


def get_central_parquet_dir() -> Path:
    """중앙 parquet 폴더 — pjtlist·milestone 을 **읽기만** 한다(쓰지 않음).

    우선순위(pjtcost 와 같은 규칙): 환경변수 MEETING_CENTRAL_PARQUET(개발·시험용) → .env 같은 키
    → NAS(`NAS_PARQUET_PATH` 또는 `NAS_BASE_PATH/parquet`) → `<DATA_PATH 또는 code_N/data>/parquet`.
    """
    ov = cfg.value("MEETING_CENTRAL_PARQUET")
    if ov:
        return Path(ov)
    nas = _nas_base()
    if nas:
        p = cfg.value("NAS_PARQUET_PATH")
        return Path(p) if p else (nas / "parquet")
    return _local_base() / "parquet"


def central_parquet(name: str) -> Path:
    return get_central_parquet_dir() / f"{name}.parquet"


def get_data_dir() -> Path:
    """앱 데이터 루트 (DB·사진·내보내기).

    우선순위: 환경변수 MEETING_DATA_PATH → .env MEETING_DATA_PATH → <NAS or DATA_PATH>/meeting
    → code_N/data/meeting.
    환경변수를 .env 보다 먼저 보는 이유: `_smoke.py` 가 임시폴더를 주입해 실 DB 를 건드리지 않게 하려고.
    """
    return _ensure(data_dir_choice()[0])


def _expand(raw: str) -> Path:
    """`%LOCALAPPDATA%/meeting`·`~/meeting` 같은 표기를 풀어 준다. 상대경로는 secret 폴더 기준."""
    p = Path(os.path.expanduser(os.path.expandvars(raw.strip())))
    return p if p.is_absolute() else (cfg.SECRET_ENV.parent / p)


def data_dir_choice() -> tuple[Path, str]:
    """(데이터 폴더, 어느 규칙으로 정해졌는지) — check_env·서버 시작 로그가 함께 쓴다."""
    env = os.environ.get("MEETING_DATA_PATH")   # None = 미설정 · "" = 일부러 비움(.env 값도 쓰지 않는다)
    sec = cfg.secret("MEETING_DATA_PATH")
    if env:                                     # .env 를 환경변수로 올리지 않으므로 이건 진짜 환경변수다(단계 2-c)
        return _expand(env), "환경변수 MEETING_DATA_PATH"
    if env is None and sec:
        return _expand(sec), ".env MEETING_DATA_PATH"
    nas = _nas_base()
    if nas:
        return nas / DATA_SUBDIR, "NAS_BASE_PATH/meeting (사내망 기본)"
    if cfg.value("DATA_PATH"):
        return _local_base() / DATA_SUBDIR, "DATA_PATH/meeting"
    return DATA_LOCAL / DATA_SUBDIR, "기본값 code_N/data/meeting"


def is_network_path(p: Path) -> bool:
    """UNC(서버 공유 경로) 또는 네트워크 드라이브(Z: 등)면 True — SQLite 를 두기엔 위험한 곳."""
    s = str(p)
    if s.startswith(("\\\\", "//")):
        return True
    if os.name == "nt" and len(s) >= 2 and s[1] == ":":
        try:
            import ctypes
            return ctypes.windll.kernel32.GetDriveTypeW(s[:2] + "\\") == 4   # DRIVE_REMOTE
        except Exception:  # noqa: BLE001 — 판정 불가 → 로컬로 본다
            return False
    return False


def db_path() -> Path:
    """엔진이 여는 SQLite 파일.

    - 소유자가 없는 PC(single 모드, 기본): 지금까지와 같은 `meeting.db`.
    - 소유자가 정해진 PC(split 모드, 결정 ⑩): `store/_main.db` — **표가 없는 빈 닻 파일**이고
      실제 자료는 여기에 ATTACH 하는 소유자별 파일에 있다(`modules/store.py`).
    """
    from modules import store
    return store_main_path() if store.is_split() else (get_data_dir() / DB_NAME)


def store_dir_choice() -> tuple[Path, str]:
    """(소유자별 파일 폴더, 어느 규칙으로 정해졌는지).

    결정 ⑩ 의 핵심은 「**로컬**에서 쓰고 완결된 판만 올린다」다. 그래서 이 폴더는 **절대 NAS 가 아니어야** 한다 —
    사내망에서 `MEETING_DATA_PATH` 를 주지 않으면 데이터 폴더가 `NAS_BASE_PATH/meeting` 이 되고,
    그 안에 두면 모든 PC 가 같은 `shared.db` 를 직접 여는 결정 ① 의 모양으로 되돌아간다(2026-11-30 리뷰 지적).
    우선순위: `MEETING_STORE_PATH` → 데이터 폴더가 로컬이면 그 안 `store/` → (네트워크면) `%LOCALAPPDATA%\\meeting\\store`.
    """
    ov = os.environ.get("MEETING_STORE_PATH") or cfg.secret("MEETING_STORE_PATH")
    if ov:
        p = _expand(ov)
        if not is_network_path(p):
            return p, "MEETING_STORE_PATH"
        # 못 박은 값이라도 네트워크 경로면 따르지 않는다 — 따르면 모든 PC 가 같은 .db 를 직접 열게 된다
        print(f"[meeting] 주의: MEETING_STORE_PATH 가 네트워크 경로({p})라 쓰지 않습니다 "
              "- 소유자별 DB 는 로컬에만 둡니다", flush=True)
    d = data_dir_choice()[0]
    if not is_network_path(d):
        return d / STORE_SUBDIR, "데이터 폴더 안 store/"
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(local) / DATA_SUBDIR / STORE_SUBDIR, "데이터 폴더가 네트워크 경로여서 로컬로 옮김"


def get_store_dir() -> Path:
    """소유자별 파일을 **로컬에서 쓰는** 폴더 (결정 ⑩ — 쓰기는 로컬, 게시는 S3)."""
    return _ensure(store_dir_choice()[0])


def store_main_path() -> Path:
    """split 모드에서 엔진이 여는 빈 닻 파일."""
    return get_store_dir() / STORE_MAIN_NAME


def owner_db_path(name: str) -> Path:
    """소유자 파일 하나 — `shared` 또는 `dept-D3` 같은 이름(`modules.store` 가 짓는다)."""
    return get_store_dir() / f"{name}.db"


def get_publish_dir() -> Path:
    """게시된 판이 놓이는 폴더 — 여기는 **데이터 폴더(사내망이면 NAS)** 가 맞다(완결된 판만 올라간다, S3)."""
    return _ensure(get_data_dir() / PUBLISH_SUBDIR)


def published_db_path(name: str) -> Path:
    """게시된 소유자 파일 하나 (S3)."""
    return get_publish_dir() / f"{name}.db"


def get_publish_versions_dir() -> Path:
    """게시할 때마다 쌓이는 **판** 보관 폴더 (S3) — 직전 판들이 여기 남아 백업 역할을 한다.

    게시는 「.tmp 에 쓰고 os.replace」이므로 NAS 에는 완결된 판만 보인다. 이름을 바꾸기 **전의**
    판을 여기에 남겨 두고, **간격**으로 지킨다 — 같은 시간대는 한 판 · 같은 날은 하루치 한 판
    (`MEETING_PUBLISH_KEEP_HOURS` 기본 24 · `MEETING_PUBLISH_KEEP_DAYS` 기본 30, S4 사용자 결정).
    """
    return _ensure(get_publish_dir() / PUBLISH_VERSIONS_SUBDIR)


def get_lock_dir() -> Path:
    """편집 잠금 파일 폴더 (S3, docs/10 발견 2) — **여러 PC 가 함께 보는 곳**이라 데이터 폴더(사내망이면 NAS) 다.

    자료 하나 = 파일 하나(`meeting-<id>.lock`). 내용은 브라우저 표와 시각뿐이고 **사람 이름·IP 는 담지 않는다**.
    쓰는 DB 파일과 달리 잠금은 작고 원자적으로만 만들어·지우므로 NAS 에 두어도 깨질 것이 없다.
    """
    return _ensure(get_data_dir() / LOCK_SUBDIR)


def get_fetch_dir() -> Path:
    """받아온 **남의 게시본** 사본을 두는 폴더 (S5) — 로컬이고 **읽기 전용 파생물**이다.

    깨지거나 지워져도 다시 받으면 그만이다(원본은 각자의 게시본). 그래서 백업·무결성 대상이 아니다.
    """
    return _ensure(get_store_dir() / FETCH_SUBDIR)


def fetched_db_path(name: str) -> Path:
    """받아온 남의 소유자 파일 하나 (S5) — 이름은 게시본과 같다(`shared`·`dept-D5`)."""
    return get_fetch_dir() / f"{name}.db"


def combined_db_path(gen: str) -> Path:
    """받아온 판을 한 파일로 모은 **합본** (S5) — 게시된 소유자 파일을 모은 파생물.

    이름에 **세대**(`gen`)가 붙는다: Windows 는 ATTACH 중인 파일을 덮어쓸 수 없어서
    (실측: `os.replace` → PermissionError) 새 합본은 **새 이름**으로 만들고 연결이 그쪽으로 옮겨 간다.
    옛 세대는 아무도 붙어 있지 않을 때 치운다(`modules.store.sweep_combined`).
    """
    return get_store_dir() / f"{COMBINED_PREFIX}{gen}.db"


def combined_files() -> list[Path]:
    """있는 합본 세대 파일 전부 — 옛 세대를 치울 때 쓴다(S5)."""
    try:
        return sorted(get_store_dir().glob(f"{COMBINED_PREFIX}*.db"))
    except OSError:
        return []


def get_photo_dir() -> Path:
    """사진 원본 저장소. **원본 불변** — 덮어쓰기·삭제하지 않는다(CLAUDE.md 원칙 1)."""
    return _ensure(get_data_dir() / "photos")


def get_import_dir() -> Path:
    """가져온 외부 자료 원본(PPT·HTML·메일과 첨부). **원본 불변** — 원칙 1."""
    return _ensure(get_data_dir() / "imports")


def get_export_dir() -> Path:
    """내보낸 PPT 저장소."""
    return _ensure(get_data_dir() / "exports")


def get_backup_dir() -> Path:
    """DB 백업(매일 첫 실행, 결정 ①). 데이터 폴더 안 backups/ — 정본 DB 를 덮어쓰지 않는다.

    split 모드(결정 ⑩, S3)에서는 **로컬** store 폴더 안에 둔다. 두 가지 이유다 —
    ① 같은 이름(`shared-YYYYMMDD.db`)으로 여러 PC 가 NAS 에 쓰면 서로 덮는다(「한 파일 한 소유자」 위반),
    ② NAS 가 끊긴 동안에도 백업이 돌아야 한다. NAS 쪽 백업 역할은 **게시할 때마다 쌓이는 판**이 한다.
    """
    from modules import store
    base = get_store_dir() if store.is_split() else get_data_dir()
    return _ensure(base / "backups")


def get_env_label() -> str:
    """현재 환경 레이블 (UI 표시용)."""
    return cfg.env_label()


def invalidate_cache() -> None:
    """경로 캐시 무효화 (NAS 재연결·망 설정 변경 시 사용)."""
    _nas_base.cache_clear()
    _ensured.clear()
    from modules import store
    store.forget_cache()        # 경로가 바뀌면 합본 세대도 다시 본다(S5)
