"""자료 하나 = 한 명씩 편집 — **NAS 잠금 파일** (결정 ⑦ 15-7, 2026-11-24 · 결정 ⑩ M17 S3, 2026-11-30).

왜 필요한가: 회의자료의 장 순서·회의용 한 줄·개체 배치는 **판 번호로 막을 수 없는 것**이 섞여 있다
(결정 ① 의 `row_version` 은 이슈 사실 칸을, 15-2 의 `free_rev` 는 개체 묶음을 막는다).
두 사람이 같은 자료를 동시에 꾸미면 나중에 저장한 쪽이 앞사람 작업을 조용히 덮는다.

**왜 표가 아니라 파일인가**(docs/10 발견 2, M17 S3): 편집 잠금은 **여러 PC 가 함께 봐야** 뜻이 있다.
결정 ⑩ 에서 저장은 「소유자별 파일 + 로컬에서 쓰고 게시」로 바뀌었고, 로컬 파일에 쓴 잠금은 남이 볼 수 없다.
그래서 `edit_lock` **표를 없애고** 데이터 폴더(사내망이면 NAS)의 **잠금 파일 하나 = 자료 하나**로 옮겼다.
기법은 쓰기 잠금(`nas_lock`)과 같다 — **단독 생성**(O_EXCL)으로 경쟁을 가르고, 오래된 잠금은 정리한다.

어떻게 가르는가: 로그인이 없으므로 **브라우저 표(token)** 하나를 사람으로 본다.
  - 같은 브라우저의 여러 탭 = 한 사람(표가 `localStorage` 에 있다).
  - 다른 PC·다른 브라우저 = 다른 사람.
  - 표는 그냥 구분용 난수다 — 개인정보가 아니고, 화면에도 보여 주지 않는다.
  - 파일에 담는 것은 **표와 시각뿐**이다. **사람 이름·PC 이름·IP 는 적지 않는다**(최소수집, 공통규칙 7).

언제 풀리는가: **입력이 없으면 10분 뒤**(`settings.EDIT_LOCK_MIN`).
저장할 때마다 시각을 새로 찍으므로, 쓰는 동안에는 풀리지 않고 창을 그냥 닫으면 10분 뒤 다음 사람이 가져간다.
읽기만 하는 사람은 아무것도 잡지 않는다 — 잠금은 **쓸 때와 편집 화면을 열 때**만 잡는다.

잠금 폴더가 보이지 않으면(NAS 끊김) **막지 않는다** — 잠금은 사람을 돕는 장치이지 문지기가 아니고,
끊긴 동안 입력이 죽는 쪽이 더 나쁘다(결정 ⑩: 끊겨도 자기 일은 계속한다).
`single` 모드에서도 같은 코드가 돈다 — 폴더가 로컬일 뿐이고, 혼자 쓰면 잠금이 걸릴 일이 없다.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from app import settings
from app.services import writing as w


class Locked(w.WriteError):
    """다른 사람이 편집 중 — 라우터가 409 로 돌려주고 화면은 읽기 전용으로 바꾼다."""


SEP = "\t"          # 파일 내용: `<표>\t<시각 ISO>` — 한 줄, 그 밖에는 아무것도 담지 않는다


def path(meeting_id: int) -> Path:
    """자료 하나의 잠금 파일 — 이름에 자료 ID, 내용에 표·시각."""
    from config import paths as pc
    return pc.get_lock_dir() / f"meeting-{int(meeting_id)}.lock"


def _ttl() -> timedelta:
    return timedelta(minutes=max(1, int(settings.EDIT_LOCK_MIN)))


def _body(token: str, when: datetime | None = None) -> str:
    return f"{token}{SEP}{(when or datetime.now()).isoformat(timespec='seconds')}"


def _read(p: Path) -> tuple[str, datetime] | None:
    """(표, 마지막 입력 시각) — 파일이 없거나 폴더가 안 보이면 None(= 아무도 잡지 않았다).

    **표가 빈 파일도 None 이다** — O_EXCL 로 만든 뒤 내용을 못 쓴 찌꺼기가 「아무도 풀 수 없는 10분 잠금」이
    되지 않게(2026-11-30 S3 리뷰 지적).

    시각은 **적힌 시각과 파일 시각 중 더 최근 것**(미래는 빼고)으로 본다. PC 사이 시계가 어긋나도
    **살아 있는 잠금을 빼앗지 않는 쪽**으로 틀리게 하려는 것이다 — 파일 시각은 보통 서버가 찍는다.
    """
    try:
        raw = p.read_text(encoding="utf-8").strip()
    except OSError:
        return None                                     # 없음 · 끊김 · 권한 — 어느 쪽이든 막지 않는다
    tok, _, when = raw.partition(SEP)
    tok = tok.strip()[:40]
    if not tok:
        return None                                     # 표가 없는 잠금은 잠금이 아니다
    now = datetime.now()
    stamps = []
    try:
        stamps.append(datetime.fromisoformat(when.strip()))
    except ValueError:
        pass
    try:
        stamps.append(datetime.fromtimestamp(p.stat().st_mtime))
    except OSError:
        pass
    if not stamps:
        return None
    return tok, min(max(stamps), now)


def _alive(info: tuple[str, datetime] | None) -> bool:
    return info is not None and (datetime.now() - info[1]) < _ttl()


def _create(p: Path, token: str) -> bool:
    """단독 생성(O_EXCL) — 두 PC 가 동시에 잡으려 하면 한쪽만 성공한다(`nas_lock` 과 같은 기법)."""
    try:
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    except OSError:
        return False                                    # 폴더가 안 보임 — 잠그지 않고 넘어간다
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(_body(token))
    except OSError:
        _drop(p)                    # 내용을 못 쓴 빈 잠금을 남기지 않는다(아무도 풀 수 없는 잠금이 된다)
        return False
    return True


def _touch(p: Path, token: str) -> bool:
    """내 잠금의 시각을 새로 찍는다 — `.tmp` 에 쓰고 이름 바꾸기(반쯤 쓴 잠금을 남이 읽지 않게).

    쓰기 직전에 **아직 내 것인지 다시 본다** — 내가 읽은 뒤 10분이 지나 남이 가져갔다면 덮지 않는다.
    """
    cur = _read(p)
    if cur is not None and cur[0] != token:
        return False
    tmp = p.with_suffix(".lock.tmp")
    try:
        tmp.write_text(_body(token), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _drop(p: Path) -> None:
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


def _left_min(at: datetime) -> int:
    """몇 분 뒤에 풀리나(올림, 최소 1)."""
    gone = _ttl() - (datetime.now() - at)
    return max(1, int(gone.total_seconds() // 60) + 1)


def _since_min(at: datetime) -> int:
    return max(0, int((datetime.now() - at).total_seconds() // 60))


def _state(info: tuple[str, datetime] | None, token: str) -> dict:
    if not _alive(info):
        return {"held": False, "mine": False, "min_": int(settings.EDIT_LOCK_MIN)}
    tok, at = info                                      # type: ignore[misc]
    return {"held": True, "mine": tok == (token or ""),
            "since": _since_min(at), "left": _left_min(at), "min_": int(settings.EDIT_LOCK_MIN)}


def state(_s, meeting_id: int, token: str) -> dict:
    """화면에 주는 잠금 상태 — 남의 표는 돌려주지 않는다(알 이유가 없다).

    첫 인자는 쓰지 않는다 — 잠금이 표였던 때의 자리를 그대로 두어 라우터를 고치지 않는다.
    """
    return _state(_read(path(meeting_id)), token)


def claim(_s, meeting_id: int, token: str) -> dict:
    """편집을 잡는다(또는 이어 간다). 다른 사람이 쥐고 있으면 잡지 않고 상태만 돌려준다."""
    if not token:
        return state(_s, meeting_id, token)
    p = path(meeting_id)
    info = _read(p)
    if _alive(info) and info[0] != token:               # type: ignore[index]
        return _state(info, token)
    if info is not None and info[0] == token:
        _touch(p, token)                                # 내 것 — 시각만 새로 찍는다
    elif not _create(p, token) and not _take_over(p, token):
        # 파일이 없으면 단독 생성으로 잡고, 남아 있으면(10분 지난 잠금·표가 없는 찌꺼기) 옮겨 가져간다.
        # 둘 다 실패 = 그 사이 다른 PC 가 먼저 가져갔다(또는 폴더가 안 보인다).
        return _state(_read(p), token)
    return _state(_read(p), token)


def _take_over(p: Path, token: str) -> bool:
    """주인 없는(10분 지난) 잠금을 가져간다 — **한쪽만 이기게**.

    지우고 새로 만들면, 두 PC 가 같은 낡은 잠금을 보았을 때 뒷사람이 **앞사람의 새 잠금을 지우고** 자기 것을
    만들어 둘 다 잡은 것처럼 보인다(2026-11-30 S3 리뷰 지적). 그래서 낡은 파일을 **고유 이름으로 옮긴다** —
    옮기기는 한쪽만 성공하고, 진 쪽은 옮길 파일이 없어 바로 드러난다.
    """
    gone = p.with_suffix(f".lock.stale-{os.urandom(4).hex()}")      # 둘이 같은 이름으로 옮기지 않게
    try:
        os.replace(p, gone)
    except OSError:
        return False                                    # 남이 먼저 가져갔다(또는 폴더가 안 보인다)
    try:
        gone.unlink(missing_ok=True)
    except OSError:
        pass
    if not _create(p, token):
        return False
    cur = _read(p)
    return cur is not None and cur[0] == token          # 만든 뒤 한 번 더 — 정말 내 것인지


def require(_s, meeting_id: int, token: str) -> dict:
    """쓰기 전에 — 내 것이면 시각을 새로 찍고, 남의 것이면 **거절**한다.

    표가 없는 요청(옛 화면·검사 도구)은 막지 않는다 — 잠금은 사람을 돕는 장치이지 문지기가 아니다.
    대신 그런 요청은 잠금을 잡지도 않는다.
    """
    if not token:
        return state(_s, meeting_id, token)
    info = _read(path(meeting_id))
    if _alive(info) and info[0] != token:               # type: ignore[index]
        raise Locked(f"이 자료는 다른 곳에서 편집 중입니다(마지막 입력 {_since_min(info[1])}분 전). "   # type: ignore[index]
                     f"{_left_min(info[1])}분 안에 입력이 없으면 풀립니다 — 그때 「내가 편집」을 누르세요.")  # type: ignore[index]
    return claim(_s, meeting_id, token)


def release(_s, meeting_id: int, token: str) -> None:
    """내 편집을 놓는다(창을 닫을 때). 남의 것은 건드리지 않는다."""
    p = path(meeting_id)
    info = _read(p)
    if info is not None and info[0] == (token or ""):
        _drop(p)


def sweep(stale_sec: float | None = None) -> int:
    """주인 없는 잠금 파일 정리 — 서버 시작 때 한 번(`nas_lock` 의 오래된 잠금 정리와 같은 뜻).

    창을 그냥 닫은 사람의 파일이 쌓이지 않게 한다. 살아 있는 잠금은 건드리지 않는다.
    """
    from config import paths as pc
    limit = _ttl().total_seconds() if stale_sec is None else stale_sec
    n = 0
    try:
        d = pc.get_lock_dir()
        files = list(d.glob("meeting-*.lock"))
        junk = list(d.glob("*.lock.tmp")) + list(d.glob("*.lock.stale-*"))
    except OSError:
        return 0
    for p in files:
        info = _read(p)
        if info is None or (datetime.now() - info[1]).total_seconds() >= limit:
            _drop(p)
            n += 1
    for p in junk:                  # 반쯤 쓴·가져가다 남은 찌꺼기(잠금이 아니다)
        _drop(p)
    return n
