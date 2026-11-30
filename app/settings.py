"""app/settings.py — meeting 앱 **업무 설정** (DB 위치·LLM 체인·저장·메일·업무 값).

망·비밀·프록시는 전환 지점 `config/settings.py`, 경로는 `config/paths.py` 가 맡는다(단계 2-c, 2026-11-24).
이 파일은 그 둘에서 받은 값으로 앱이 쓰는 설정만 내놓는다. 전 repo 동일본이던 `app_config.py` 는 지웠다(결정 ⑤).

※ 값은 `config.settings.value()` 로 읽는다 — 환경변수가 있으면 그것, 없으면 `secret/.env`.
  `.env` 를 환경변수로 올리지 않으므로(`load_dotenv` 금지) `os.getenv` 로는 `.env` 값이 보이지 않는다.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # meeting/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))                      # 자기 폴더 최우선 — 형제 앱 app_config 오인 방지

from config import paths as pc  # noqa: E402
from config import settings as cfg  # noqa: E402

APP_TITLE = "커미셔닝팀 주간보고"
PORT = 8600


def _int(key: str, default: int) -> int:
    try:
        return int(cfg.value(key) or default)
    except ValueError:  # noqa: PERF203 — 잘못된 값 → 기본값
        return default


def database_url() -> str:
    """SQLAlchemy URL. `MEETING_DATABASE_URL` 로 덮어쓸 수 있다(운영 PostgreSQL 전환 대비).

    결정 ⑩(M17 S2): 소유자가 정해진 PC 는 `pc.db_path()` 가 빈 닻 파일(`store/_main.db`)을 주고,
    실제 자료는 거기에 ATTACH 하는 소유자별 파일에 있다(`modules/store.py`).
    """
    ov = cfg.value("MEETING_DATABASE_URL")
    if ov:
        return ov
    return f"sqlite:///{pc.db_path().as_posix()}"


# ── 저장 소유자(결정 ⑩, M17 S2) ─
# 값은 `MEETING_OWNER`("공용" 또는 **작성자 PC** 키 `D3`·`D3a` — S6 결정 ⑩-b ㉮) ·
# `MEETING_DEPT`(이 PC 가 속한 부서, `D3a` 처럼 모양으로 알 수 있으면 생략). 둘 다 없으면 단독 모드.
# 판정과 지도는 전환 지점 `modules/store.py` 에 있다 — 여기서는 화면·점검이 쓰는 입구만 둔다.
def store_mode() -> str:
    from modules import store
    return store.mode()


def store_status() -> dict:
    from modules import store
    return store.status()


# ── 게시(결정 ⑩, M17 S3) ─
# 로컬에서 쓴 소유자 파일을 게시 폴더(사내망이면 NAS)로 올린다 — `.tmp` 에 쓰고 이름 바꾸기.
# 게시할 때마다 직전 판이 쌓이므로 그것이 백업 역할을 한다.
PUBLISH = (cfg.value("MEETING_PUBLISH") or "on").strip().lower() not in ("off", "0", "false", "no")
# 남기는 규칙은 **간격**이다(2026-11-30 사용자 결정) — **같은 시간대는 한 판 · 같은 날은 하루치 한 판.**
# 최근 `PUBLISH_KEEP_HOURS` 개 시간대는 시간 단위로 남기고, 그보다 앞은 날마다 한 판씩 `PUBLISH_KEEP_DAYS`
# 일까지 남긴다. 옛 방식(게시 횟수로 최근 30판)은 많이 저장하는 날엔 **반나절치**밖에 안 돼
# 「어제로 되돌리기」가 되지 않아 바꿨다. 옛 키 `MEETING_PUBLISH_KEEP` 는 쓰지 않는다.
# 날짜 단위 이력은 `db_guard` 의 하루 백업(DB_BACKUP_KEEP 개, split 모드에서는 로컬 store/backups)도 맡는다.
PUBLISH_KEEP_HOURS = _int("MEETING_PUBLISH_KEEP_HOURS", 24)     # 시간 단위로 남기는 시간대 수(기본 24)
PUBLISH_KEEP_DAYS = _int("MEETING_PUBLISH_KEEP_DAYS", 30)       # 그 앞은 날마다 한 판, 며칠까지(기본 30)
# 게시 폴더에 「내가 올린 것이 아닌 판」이 있으면 덮지 않는다(S4) — 사람이 입력을 합친 뒤 한 번 켜서 올린다.
# 켜 두고 쓰면 같은 부서의 다른 PC 가 올린 판을 덮으므로 **쓰고 나면 다시 끈다**(직전 판은 versions 에 남는다).
PUBLISH_OVERWRITE = (cfg.value("MEETING_PUBLISH_OVERWRITE") or "off").strip().lower() in ("on", "1", "true", "yes")
PUBLISH_DELAY_SEC = _int("MEETING_PUBLISH_DELAY_SEC", 3)        # 저장 뒤 이만큼 모아서 한 번에 올린다(사람을 기다리게 하지 않는다)
PUBLISH_RETRY_SEC = _int("MEETING_PUBLISH_RETRY_SEC", 60)       # 끊겨서 못 올렸으면 이 주기로 다시 시도
# S6 — 이름 바꾸기(`os.replace`) 재시도. Windows 는 남이 **읽는 중인** 파일을 덮어쓰지 못하므로
# (남의 PC 의 받아오기가 우리 게시본을 읽는 순간) 짧게 몇 번 다시 해 본다. 그래도 안 되면 다음 주기.
PUBLISH_REPLACE_TRIES = _int("MEETING_PUBLISH_REPLACE_TRIES", 5)
PUBLISH_REPLACE_WAIT_MS = _int("MEETING_PUBLISH_REPLACE_WAIT_MS", 200)


def publish_status() -> dict:
    """화면·점검이 보는 「마지막 게시 시각」(+ S5 「마지막으로 받은 시각」은 `["fetch"]`)."""
    from modules import store
    return store.publish_status()


# ── 받아오기(결정 ⑩, M17 S5) ─
# 게시 폴더에 올라온 **남의 판**을 로컬 사본으로 받아 한 파일(합본)로 모아 읽는다. 게시와 **별개**로 돈다 —
# 올리지 않는 PC 도 남의 판은 읽어야 한다. 받은 사본·합본은 읽기 전용 파생물이라 지워도 다시 받으면 그만이다.
FETCH = (cfg.value("MEETING_FETCH") or "on").strip().lower() not in ("off", "0", "false", "no")
FETCH_SEC = _int("MEETING_FETCH_SEC", 60)           # 화면을 열지 않아도 이 주기로 한 번 본다
FETCH_MIN_SEC = _int("MEETING_FETCH_MIN_SEC", 20)   # 화면을 열 때는 묶는다 — 이 간격 안이면 건너뛴다


def fetch_status() -> dict:
    """화면·점검이 보는 「마지막으로 받은 시각」."""
    from modules import store
    return store.fetch_status()


# ── 저장(결정 ①) ─
DB_BUSY_TIMEOUT_MS = _int("MEETING_DB_BUSY_TIMEOUT_MS", 5000)   # 다른 PC 가 쓰는 중일 때 기다리는 시간
DB_BACKUP_KEEP = _int("MEETING_DB_BACKUP_KEEP", 14)             # 매일 백업 몇 개를 남기나
_DB_LOCK_CFG = (cfg.value("MEETING_DB_LOCK") or "on").strip().lower() not in ("off", "0", "false", "no")


def _db_lock_on() -> bool:
    """NAS 쓰기 잠금(결정 ① 4-b)을 쓰나.

    결정 ⑩ S3 — **split 모드에서는 쓰지 않는다**: 쓰는 파일이 로컬이고 한 PC 만 쓰므로 막을 것이 없고,
    NAS 가 끊긴 동안 잠금 파일을 만들지 못해 **입력 자체가 죽는 것**을 피한다(docs/10 §5 「없애는 것」).
    """
    from modules import store
    return _DB_LOCK_CFG and not store.is_split()


DB_LOCK = _db_lock_on()
DB_LOCK_WAIT_SEC = _int("MEETING_DB_LOCK_WAIT_SEC", 30)         # 다른 PC 가 저장 중일 때 기다리는 최대 초
DB_LOCK_STALE_SEC = _int("MEETING_DB_LOCK_STALE_SEC", 120)      # 이보다 오래된 잠금은 주인 없는 것으로 보고 정리
EDIT_LOCK_MIN = _int("MEETING_EDIT_LOCK_MIN", 10)               # 자료 하나 = 한 명씩(15-7). 이 분 동안 입력이 없으면 풀린다

# ── LLM ─────────────────────────────────────────────────
# 앞에서부터 시도하는 공급자 목록 — 결정 ④(2026-11-13): SOLA·GPT 두 개. Upstage 뺌, Mock 은 테스트 전용(사용자 체인에 넣지 않음).
# 둘 다 실패하면 공급자별 사유를 보여 주고 메모는 그대로 남는다 — 이슈는 사람이 직접 쓴다.
# ⚠ openai 는 외부 API 다. 원칙 9(사내 LLM 으로만)의 테스트 단계 예외 — 실제 회사 메모를 넣기 전에 sola 하나로 줄일지 다시 정한다.
#   외부로 보내지 않으려면 secret/.env 에 MEETING_LLM_CHAIN=sola 를 둔다.
LLM_CHAIN_DEFAULT = "sola,openai"
LLM_CHAIN = [s.strip().lower() for s in (cfg.value("MEETING_LLM_CHAIN") or LLM_CHAIN_DEFAULT).split(",")
             if s.strip()]
LLM_TIMEOUT_SEC = _int("MEETING_LLM_TIMEOUT_SEC", 60)

# ── 업무 설정 ───────────────────────────────────────────
LONG_OPEN_WEEKS = _int("MEETING_LONG_OPEN_WEEKS", 4)   # 장기 미결 기준 주 수(로드맵 「미정」, 기본 4)

# ── 메일 수집(M13, F22) — 서버 PC 의 클래식 Outlook(COM)에서 읽는다. pywin32·Outlook 이 없으면 휴면 ──
# 결정 ③(2026-11-13): 메일함·DRM 엑셀(Outlook·Excel COM)은 1차 판에서 끈다 — 각자 PC 실행이라 「서버 PC 한 대」 전제가 없어짐.
# 코드는 그대로 두고 MEETING_COM_IMPORTS=on 일 때만 켠다(2차에서 어느 PC 에서 켤지 다시 정함).
COM_IMPORTS = (cfg.value("MEETING_COM_IMPORTS") or "off").strip().lower() in ("on", "1", "true", "yes")
MAIL_FOLDER = cfg.value("MEETING_MAIL_FOLDER").strip()     # 받은편지함 아래 경로(예: 회의자료). 비면 메일함 입구가 꺼진다
MAIL_DAYS = _int("MEETING_MAIL_DAYS", 14)                       # 「메일함에서 가져오기」가 보는 기간(일)
IMPORT_MAX_MB = _int("MEETING_IMPORT_MAX_MB", 30)               # 올리는 파일 한 개 크기 한도

ENV_LABEL = cfg.env_label()      # 설정값(net) 그대로 — NAS 접속 상태는 modules/nas.py
