"""recount_notes.py — 스토리보드의 「말할 것 (약 N초)」 초 값을 본문에서 다시 계산해 박는다.

원고는 손으로 고치고, 초 값만 이 스크립트가 맞춘다(사람이 두 곳을 맞출 일이 없게).
기준은 한국어 발표 분당 275자(250~300 의 가운데, 발표자료_검토.md 겹 4).

⚠ 글자 수는 파일에서 직접 센다 — 파이프로 넘기면 한글이 깨져 두 배로 잡힌다.
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 — 리다이렉트 환경
    pass

TARGET = Path(r"C:/Users/Administrator/Documents/code_N/meeting") / "docs" / "12_과제발표_스토리보드.md"
CPM = 275

ROW = re.compile(r"^\| 말할 것 \(약 \d+초\) \| (.*) \|$")

with io.open(TARGET, encoding="utf-8") as f:
    lines = f.read().splitlines(keepends=True)

tot = 0
hit = 0
for i, ln in enumerate(lines):
    m = ROW.match(ln.rstrip("\n"))
    if not m:
        continue
    hit += 1
    body = m.group(1)
    # 세는 대상 = 실제로 입에서 나오는 글자. 강조 기호·따옴표·공백·줄바꿈 태그는 뺀다
    plain = body.replace("<br>", "")
    plain = re.sub(r"[*「」『』]", "", plain)
    n = len(re.sub(r'[ "]', "", plain))
    sec = round(n / CPM * 60 / 5) * 5          # 5초 단위로 끊는다
    lines[i] = f"| 말할 것 (약 {sec}초) | {body} |\n"
    tot += n
    print(f"{hit:2d}장  {n:4d}자  약 {sec:3d}초")

SLIDES = 12                                 # 2026-12-08 ② 11장 → 12장 (성과를 쓰는 쪽·찾는 쪽 둘로)

if hit != SLIDES:
    print(f"[FAIL] 「말할 것」 줄이 {hit}개 — {SLIDES}개여야 한다")
    raise SystemExit(1)

with io.open(TARGET, "w", encoding="utf-8") as f:
    f.write("".join(lines))

print(f"\n합계 {tot}자")
for cpm in (250, 275, 300):
    print(f"  분당 {cpm}자 -> {tot / cpm:.1f}분")
