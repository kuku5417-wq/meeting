"""DB 지키기 — 매일 첫 실행 백업 + 무결성 점검 (결정 ①, 2026-11-13 · 결정 ⑩ M17 S3, 2026-11-30).

하루 첫 실행 때 파일마다
1) `backups/<이름>-YYYYMMDD.db` 로 복사(SQLite 백업 API — 쓰는 중이어도 일관된 사본), 오래된 것은 DB_BACKUP_KEEP 개만 남김
2) `PRAGMA integrity_check` — 깨졌으면 결과를 돌려주고 화면이 알린다(읽기 전용 전환은 4-b 잠금과 함께).
같은 날 두 번째 실행부터는 아무것도 하지 않는다(파일이 이미 있음).

**결정 ⑩ 에서 보는 대상이 바뀌었다**(S2 인계): split 모드는 엔진이 **빈 닻 파일**(`store/_main.db`)을 열고
자료는 ATTACH 하는 소유자별 파일에 있다. 닻 파일만 점검하면 표가 없으니 늘 「무결성 ok」 = **거짓 안심**이다.
그래서 `daily_all()` 이 `modules.store.attachments()` 의 **실제 소유자 파일 하나하나**를 돌고,
부르는 곳(`app/main.py`)은 그 함수를 쓴다.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

from app import settings


def daily(db_file: Path, backup_dir: Path, today: date | None = None, name: str | None = None) -> dict:
    """파일 하나를 하루 한 번. 반환: {"backup": 경로 또는 None, "made": 새로 만들었나, "integrity": "ok" 또는 오류 글, "removed": [지운 옛 백업]}.

    `name` 은 백업 파일 이름의 앞머리 — 주지 않으면 DB 파일 이름을 쓴다(`meeting.db` → `meeting-YYYYMMDD.db`).
    소유자별 파일은 이름이 달라(`dept-D3`·`shared`) 서로 덮지 않는다.
    """
    today = today or date.today()
    name = name or db_file.stem
    out = {"backup": None, "made": False, "integrity": "ok", "removed": [], "name": name,
           "file": db_file}
    if not db_file.exists():
        return out
    target = backup_dir / f"{name}-{today:%Y%m%d}.db"
    out["backup"] = target
    if target.exists():
        return out
    src = sqlite3.connect(str(db_file))
    try:
        # 깨진 파일은 PRAGMA 자체가 실패한다(DatabaseError) — 그 사유를 담고 **백업은 만들지 않는다**.
        # 깨진 것을 백업에 덮어쓰면 되돌릴 판이 사라진다.
        try:
            row = src.execute("PRAGMA integrity_check").fetchone()
            out["integrity"] = (row[0] if row else "결과 없음") or "결과 없음"
        except sqlite3.Error as e:
            out["integrity"] = f"열 수 없습니다 ({type(e).__name__}: {e})"
            return out
        if out["integrity"] != "ok":
            return out
        tmp = target.with_suffix(".tmp")
        dst = sqlite3.connect(str(tmp))
        try:
            src.backup(dst)
        finally:
            dst.close()
        tmp.replace(target)            # 임시 파일 → 이름 바꾸기(반쯤 쓴 백업이 남지 않게)
        out["made"] = True
    finally:
        src.close()
    olds = sorted(backup_dir.glob(f"{name}-*.db"))
    for p in olds[:-settings.DB_BACKUP_KEEP] if len(olds) > settings.DB_BACKUP_KEEP else []:
        p.unlink(missing_ok=True)
        out["removed"].append(p.name)
    return out


def guarded_files() -> list[Path]:
    """점검·백업할 **진짜 자료 파일** — split 모드면 소유자별 파일들, 아니면 `meeting.db` 하나.

    닻 파일(`store/_main.db`)은 표가 없어 보지 않는다(보면 늘 ok 라 거짓 안심이 된다).
    """
    from config import paths as pc
    from modules import store
    files = [p for _, p in store.attachments()]
    return files or [pc.db_path()]


def daily_all(files: list[Path] | None = None, backup_dir: Path | None = None,
              today: date | None = None) -> dict:
    """여러 파일을 각각 백업·점검하고 화면이 쓰는 한 줄로 합친다.

    `integrity` 는 **하나라도 깨지면** 그 사유를 담는다 — `app/main.py` 의 읽기 전용 미들웨어가 이것을 본다.
    """
    from config import paths as pc
    files = guarded_files() if files is None else files
    backup_dir = pc.get_backup_dir() if backup_dir is None else backup_dir
    out: dict = {"backup": None, "made": False, "integrity": "ok", "removed": [], "files": []}
    bad = []
    for f in files:
        g = daily(f, backup_dir, today)
        out["files"].append(g)
        out["made"] = out["made"] or bool(g["made"])
        out["backup"] = out["backup"] or g["backup"]
        out["removed"].extend(g["removed"])
        if g["integrity"] != "ok":
            bad.append(f"{g['name']}: {g['integrity']}")
    if bad:
        out["integrity"] = " / ".join(bad)
    return out
