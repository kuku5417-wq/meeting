# -*- coding: utf-8 -*-
"""30일 샘플 입력물(메모·사진) 펼치기 + 도식형 사진 생성 + 정합성 검사.

왜 — meeting 앱의 입력물은 사람이 쓴 메모와 현장 사진인데, 저장소에 있던 샘플은 메모 4줄·사례 5건이
     전부여서 ① 이슈가 여러 주에 걸쳐 전개되는 모습 ② 같은 결함이 동형선으로 수평 전개되는 모습
     ③ 프로젝트 전체 결과 보고, 어느 것도 시험할 수 없었다.
무엇을 — `data/samples/case30/` 의 메모·마스터 보강분·보고서 양식을 `--out` 폴더로 펼치고,
     manifest.json 에 적힌 15장의 사진을 Pillow 로 그린다. 사진 속 수치는 메모 본문의 수치와 같다.
     사진을 저장소에 넣지 않는 이유 — 이 스크립트와 manifest 만 있으면 어느 PC 에서도 같은 그림이 나온다.
어떻게 실행 —
     cd /d <meeting 폴더>
     uv run python scripts/mksample.py --check            정합성만 검사(파일 안 만든다)
     uv run python scripts/mksample.py --out ..\\sample     사진 생성 + 펼치기
     uv run python scripts/mksample.py --apply-masters    기준정보 보강분을 masters/*.csv 에 덧붙인다

⚠ 가상 데이터다. 실제 회사 데이터가 아니다 — 호선·선주·제조사·장비 모델·도면번호·측정값은 모두 합성이다.
⚠ MEETING_DATA_PATH 와 운영 DB 는 건드리지 않는다. 이 스크립트는 파일만 만든다.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import re
import shutil
import sys
from pathlib import Path

try:  # noqa: SIM105 — 콘솔 CP949 에서 한글이 깨지는 것 방어
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 — 구 파이썬·리다이렉션 환경 → 그대로 둔다
    pass

ROOT = Path(__file__).resolve().parents[1]          # meeting 저장소 루트
SRC = ROOT / "data" / "samples" / "case30"          # 샘플 정본
MASTERS = ROOT / "data" / "samples" / "masters"     # 앱이 읽는 기준정보
ADD = SRC / "masters_add"                        # 기준정보 보강분
sys.path.insert(0, str(ROOT))

random.seed(2026)                                   # 같은 그림이 다시 나오게

# ── 색 ───────────────────────────────────────────────────
# 모의 현장 사진·화면 캡션이라 앱 디자인 토큰(design/tokens.css)과 무관하다. 섞지 말 것.
PAPER = (247, 247, 244)
INK = (32, 36, 42)
GRID = (206, 211, 218)
LINE = (38, 86, 148)
WARN = (198, 56, 44)
OKC = (32, 124, 84)
PLATE = (138, 142, 146)
PLATE_D = (96, 100, 104)
SCR_BG = (22, 27, 34)
SCR_FG = (222, 228, 236)
SCR_HD = (46, 54, 66)

W, H = 1600, 1200
SS = 2                                              # 2배로 그린 뒤 LANCZOS 로 줄인다
MARGIN = 72

_FONT = {"r": "C:/Windows/Fonts/malgun.ttf", "b": "C:/Windows/Fonts/malgunbd.ttf"}


def F(size: int, bold: bool = False):
    """맑은 고딕. 없으면 기본 폰트로 떨어진다(글자 위치만 흔들리고 검사는 돈다)."""
    from PIL import ImageFont

    try:
        return ImageFont.truetype(_FONT["b" if bold else "r"], size * SS)
    except Exception:  # noqa: BLE001 — 폰트 없음 → 기본 폰트
        return ImageFont.load_default()


def S(*v):
    return tuple(int(round(x * SS)) for x in v)


def _canvas(bg):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W * SS, H * SS), bg)
    return img, ImageDraw.Draw(img)


def _fin(img):
    from PIL import Image

    return img.resize((W, H), Image.LANCZOS)


def _head(d, title, sub, tag=None):
    d.text(S(MARGIN, 56), title, font=F(40, True), fill=INK)
    if sub:
        d.text(S(MARGIN, 112), sub, font=F(24), fill=(96, 102, 110))
    if tag:
        col = OKC if tag == "조치 후" else WARN
        bw = 150
        d.rounded_rectangle(S(W - MARGIN - bw, 52, W - MARGIN, 100), radius=int(8 * SS), fill=col)
        d.text(S(W - MARGIN - bw + 28, 62), tag, font=F(24, True), fill=(255, 255, 255))


def _foot(d, text):
    d.text(S(MARGIN, H - 54), text, font=F(20), fill=(130, 136, 144))


# ── 그림 6종 ─────────────────────────────────────────────
def draw_trend(sp):
    img, d = _canvas(PAPER)
    _head(d, sp["title"], sp.get("sub"), sp.get("tag"))
    x0, y0, x1, y1 = MARGIN + 96, 190, W - MARGIN, H - 150
    d.rectangle(S(x0, y0, x1, y1), fill=(255, 255, 255), outline=GRID, width=int(1 * SS))
    lo, hi = sp["ylim"]
    ticks = sp["yticks"]
    for t in ticks:
        y = y1 - (t - lo) / (hi - lo) * (y1 - y0)
        d.line(S(x0, y, x1, y), fill=GRID, width=int(1 * SS))
        d.text(S(x0 - 88, y - 14), sp["yfmt"].format(t), font=F(20), fill=(110, 116, 124))
    xl = sp["xlabels"]
    for i, lb in enumerate(xl):
        x = x0 + (x1 - x0) * i / max(1, len(xl) - 1)
        d.line(S(x, y1, x, y1 + 10), fill=GRID, width=int(1 * SS))
        d.text(S(x - 30, y1 + 18), lb, font=F(20), fill=(110, 116, 124))
    for ref, lab, col in sp.get("refs", []):
        y = y1 - (ref - lo) / (hi - lo) * (y1 - y0)
        for xx in range(int(x0), int(x1), 18):
            d.line(S(xx, y, min(xx + 9, x1), y), fill=col, width=int(2 * SS))
        d.text(S(x1 - 320, y - 34), lab, font=F(22, True), fill=col)
    vs = sp["series"]
    pts = []
    for i, v in enumerate(vs):
        x = x0 + (x1 - x0) * i / max(1, len(vs) - 1)
        y = y1 - (v - lo) / (hi - lo) * (y1 - y0)
        pts.append((x, y))
    flat = []
    for x, y in pts:
        flat += [x, y]
    d.line(S(*flat), fill=LINE, width=int(3 * SS), joint="curve")
    for an in sp.get("annots", []):
        i = an["i"]
        x, y = pts[i]
        d.ellipse(S(x - 9, y - 9, x + 9, y + 9), fill=WARN)
        tx = min(x + 24, x1 - 300)
        d.text(S(tx, y - 52), an["text"], font=F(28, True), fill=WARN)
    _foot(d, sp["foot"])
    return _fin(img)


def draw_bars(sp):
    img, d = _canvas(PAPER)
    _head(d, sp["title"], sp.get("sub"), sp.get("tag"))
    x0, y0, x1, y1 = MARGIN + 96, 200, W - MARGIN, H - 170
    d.rectangle(S(x0, y0, x1, y1), fill=(255, 255, 255), outline=GRID, width=int(1 * SS))
    lo, hi = sp["ylim"]
    for t in sp["yticks"]:
        y = y1 - (t - lo) / (hi - lo) * (y1 - y0)
        d.line(S(x0, y, x1, y), fill=GRID, width=int(1 * SS))
        d.text(S(x0 - 88, y - 14), str(t), font=F(20), fill=(110, 116, 124))
    vs = sp["values"]
    n = len(vs)
    slot = (x1 - x0) / n
    bw = slot * 0.5
    for i, v in enumerate(vs):
        cx = x0 + slot * (i + 0.5)
        y = y1 - (v - lo) / (hi - lo) * (y1 - y0)
        col = WARN if i in sp.get("hot", []) else LINE
        d.rectangle(S(cx - bw / 2, y, cx + bw / 2, y1), fill=col)
        d.text(S(cx - 34, y - 38), str(v), font=F(24, True), fill=col)
        d.text(S(cx - 30, y1 + 16), sp["labels"][i], font=F(22), fill=(96, 102, 110))
    for ref, lab, col in sp.get("refs", []):
        y = y1 - (ref - lo) / (hi - lo) * (y1 - y0)
        for xx in range(int(x0), int(x1), 18):
            d.line(S(xx, y, min(xx + 9, x1), y), fill=col, width=int(2 * SS))
        d.text(S(x0, y0 - 36), lab, font=F(22, True), fill=col)
    if sp.get("note"):
        d.text(S(MARGIN, H - 112), sp["note"], font=F(30, True), fill=sp.get("notecol", WARN))
    _foot(d, sp["foot"])
    return _fin(img)


def draw_screen(sp):
    img, d = _canvas(SCR_BG)
    d.rectangle(S(0, 0, W, 132), fill=SCR_HD)
    d.text(S(MARGIN, 34), sp["title"], font=F(32, True), fill=SCR_FG)
    d.text(S(MARGIN, 82), sp.get("sub", ""), font=F(22), fill=(150, 160, 174))
    cols = sp["cols"]
    xs = sp["xs"]
    y = 184
    for c, x in zip(cols, xs):
        d.text(S(x, y), c, font=F(22, True), fill=(142, 196, 240))
    y += 44
    d.line(S(MARGIN, y, W - MARGIN, y), fill=(70, 80, 94), width=int(2 * SS))
    y += 18
    for r in sp["rows"]:
        hot = r[-1] in ("ACTIVE", "MISMATCH")
        if hot:
            d.rectangle(S(MARGIN - 16, y - 10, W - MARGIN + 16, y + 44), fill=(58, 30, 30))
        for cell, x in zip(r, xs):
            col = WARN if hot and cell == r[-1] else SCR_FG
            d.text(S(x, y), str(cell), font=F(24, bool(hot)), fill=col)
        y += 58
    y += 26
    if sp.get("big"):
        d.text(S(MARGIN, y), sp["big"], font=F(64, True), fill=(120, 220, 170))
        y += 104
    if sp.get("note"):
        d.text(S(MARGIN, y), sp["note"], font=F(26), fill=(190, 200, 212))
    d.text(S(MARGIN, H - 54), sp["foot"], font=F(20), fill=(110, 120, 134))
    return _fin(img)


def draw_plate(sp):
    img, d = _canvas((58, 60, 64))
    px0, py0 = 150, 150
    px1 = W - 150
    py1 = min(H - 150, py0 + 230 + 66 * len(sp["rows"]) + (90 if sp.get("stamp") else 0))
    d.rounded_rectangle(S(px0, py0, px1, py1), radius=int(18 * SS), fill=PLATE)
    d.rounded_rectangle(S(px0 + 18, py0 + 18, px1 - 18, py1 - 18), radius=int(10 * SS),
                        outline=PLATE_D, width=int(3 * SS))
    for r in (px0 + 56, px1 - 56):
        for c in (py0 + 56, py1 - 56):
            d.ellipse(S(r - 16, c - 16, r + 16, c + 16), fill=(70, 74, 78))
    d.text(S(px0 + 96, py0 + 70), sp["head"], font=F(40, True), fill=(36, 38, 40))
    y = py0 + 164
    for k, v in sp["rows"]:
        d.text(S(px0 + 96, y), k, font=F(26), fill=(74, 78, 82))
        d.text(S(px0 + 420, y), v, font=F(30, True), fill=(28, 30, 32))
        y += 66
    if sp.get("stamp"):
        d.rounded_rectangle(S(px1 - 520, py1 - 150, px1 - 96, py1 - 80), radius=int(8 * SS),
                            outline=WARN, width=int(4 * SS))
        d.text(S(px1 - 496, py1 - 136), sp["stamp"], font=F(28, True), fill=WARN)
    _foot(d, sp["foot"])
    return _fin(img)


def draw_sketch(sp):
    img, d = _canvas(PAPER)
    _head(d, sp["title"], sp.get("sub"))
    for x in range(MARGIN, W - MARGIN, 40):
        d.line(S(x, 190, x, H - 190), fill=(232, 234, 230), width=int(1 * SS))
    for y in range(190, H - 190, 40):
        d.line(S(MARGIN, y, W - MARGIN, y), fill=(232, 234, 230), width=int(1 * SS))
    for sh in sp["shapes"]:
        k = sh[0]
        if k == "rect":
            d.rectangle(S(*sh[1]), outline=INK, width=int(3 * SS))
        elif k == "pipe":
            d.line(S(*sh[1]), fill=INK, width=int(12 * SS))
            d.line(S(*sh[1]), fill=(236, 238, 234), width=int(4 * SS))
        elif k == "flange":
            cx, cy = sh[1]
            d.rectangle(S(cx - 9, cy - 34, cx + 9, cy + 34), fill=INK)
        elif k == "circle":
            d.ellipse(S(*sh[1]), outline=INK, width=int(3 * SS))
        elif k == "label":
            d.text(S(*sh[1]), sh[2], font=F(24), fill=(78, 84, 92))
    for i, (mx, my) in enumerate(sp["marks"], 1):
        d.ellipse(S(mx - 40, my - 40, mx + 40, my + 40), outline=WARN, width=int(5 * SS))
        d.ellipse(S(mx - 15, my - 15, mx + 15, my + 15), fill=WARN)
        d.text(S(mx + 50, my - 22), chr(0x2460 + i - 1), font=F(36, True), fill=WARN)
    y = max([m[1] for m in sp["marks"]] + [620]) + 150
    for i, lg in enumerate(sp["legend"], 1):
        d.text(S(MARGIN, y), f"{chr(0x2460 + i - 1)} {lg}", font=F(26, True), fill=WARN)
        y += 44
    _foot(d, sp["foot"])
    return _fin(img)


def draw_measure(sp):
    img, d = _canvas(PAPER)
    _head(d, sp["title"], sp.get("sub"), sp.get("tag"))
    d.rounded_rectangle(S(MARGIN, 210, W - MARGIN, 560), radius=int(14 * SS),
                        fill=(255, 255, 255), outline=GRID, width=int(2 * SS))
    d.text(S(MARGIN + 56, 258), "실측값", font=F(28), fill=(110, 116, 124))
    d.text(S(MARGIN + 56, 318), sp["value"], font=F(130, True), fill=INK)
    sx = MARGIN + 860
    d.line(S(sx, 250, sx, 520), fill=GRID, width=int(2 * SS))
    for i in range(11):
        yy = 270 + i * 24
        long = i % 5 == 0
        d.line(S(sx + 20, yy, sx + (74 if long else 48), yy), fill=INK, width=int(2 * SS))
    d.polygon(S(sx + 96, 270 + sp["needle"] * 24, sx + 130, 258 + sp["needle"] * 24,
                sx + 130, 282 + sp["needle"] * 24), fill=WARN)
    d.rounded_rectangle(S(MARGIN, 616, W - MARGIN, 860), radius=int(14 * SS),
                        fill=(255, 255, 255), outline=GRID, width=int(2 * SS))
    d.text(S(MARGIN + 56, 656), "기준", font=F(28), fill=(110, 116, 124))
    d.text(S(MARGIN + 56, 706), sp["spec"], font=F(44, True), fill=(60, 66, 74))
    col = OKC if sp["ok"] else WARN
    d.rounded_rectangle(S(MARGIN, 912, MARGIN + 740, 1010), radius=int(12 * SS), fill=col)
    d.text(S(MARGIN + 44, 934), sp["verdict"], font=F(42, True), fill=(255, 255, 255))
    _foot(d, sp["foot"])
    return _fin(img)


# ── 사진 15장 — 값은 메모 본문의 값과 같아야 한다 ────────────
FOOT = "가상 데이터 — 실제 회사 자료가 아니다 (meeting 샘플 case30)"

SPECS = {
    "2026-W46_D4_사진1.png": ("screen", {
        "title": "BALLAST WATER TREATMENT SYSTEM - ALARM LIST",
        "sub": "SN2508 / 2026-11-11 14:22",
        "cols": ["TIME", "ALARM", "SOURCE", "STATE"], "xs": [72, 330, 940, 1330],
        "rows": [("14:22:07", "UV LAMP FAILURE", "UV MODULE 2", "ACTIVE"),
                 ("14:19:55", "UV LAMP FAILURE", "UV MODULE 2", "ACTIVE"),
                 ("14:11:02", "UV LAMP FAILURE", "UV MODULE 2", "CLEARED"),
                 ("13:58:41", "UV INTENSITY LOW", "UV MODULE 2", "CLEARED"),
                 ("13:40:16", "BACKWASH FILTER DP HIGH", "FILTER", "CLEARED")],
        "note": "동일 알람 1시간 내 7회 반복 - 작동시험 중단", "foot": FOOT}),

    "2026-W46_D5_사진1.png": ("plate", {
        "head": "교정 성적서", "stamp": "만료 임박",
        "rows": [("성적서번호", "CAL-2025-1187"), ("기기명", "휴대용 진동계"),
                 ("모델", "VB-220"), ("관리번호", "COM-VIB-02"),
                 ("교정일", "2025-12-01"), ("유효기간", "2026-11-30")], "foot": FOOT}),

    "2026-W47_D4_사진1.png": ("bars", {
        "title": "SN2508 주기관 부하시험 - 실린더별 배기온도",
        "sub": "2026-11-17 10:40 / 부하 100%",
        "labels": ["No.1", "No.2", "No.3", "No.4", "No.5", "No.6"],
        "values": [371, 368, 374, 415, 369, 366], "hot": [3],
        "ylim": (340, 440), "yticks": [340, 360, 380, 400, 420, 440],
        "refs": [(370, "평균 370℃ (4번 제외)", OKC)],
        "note": "4번 실린더 평균 대비 +45℃ → 부하 85% 하향", "foot": FOOT}),

    "2026-W47_D4_사진2.png": ("screen", {
        "title": "BALLAST VALVE REMOTE CONTROL",
        "sub": "SN2509 / 2026-11-20 09:12",
        "cols": ["VALVE", "REMOTE", "LOCAL", "STATE"], "xs": [72, 560, 900, 1270],
        "rows": [("No.3 WBT (P)", "CLOSED", "OPEN", "MISMATCH"),
                 ("No.3 WBT (S)", "OPEN", "OPEN", "OK"),
                 ("No.4 WBT (P)", "CLOSED", "CLOSED", "OK"),
                 ("No.4 WBT (S)", "CLOSED", "CLOSED", "OK")],
        "note": "원격 지시와 현장 개도 불일치 1건", "foot": FOOT}),

    "2026-W48_D2_사진1.png": ("trend", {
        "title": "SN2511 C/C#1 흡입 차압 트렌드",
        "sub": "2026-11-25 13:40~14:10 / 서지 발생 14:05",
        "xlabels": ["13:40", "13:45", "13:50", "13:55", "14:00", "14:05", "14:10"],
        "series": [0.12, 0.15, 0.19, 0.26, 0.27, 0.41, 0.40],
        "ylim": (0.0, 0.50), "yticks": [0.0, 0.10, 0.20, 0.30, 0.40, 0.50], "yfmt": "{:.2f}",
        "refs": [(0.15, "정상 상한 0.15bar", OKC)],
        "annots": [{"i": 5, "text": "0.41bar 서지"}], "foot": FOOT}),

    "2026-W48_D2_사진2.png": ("plate", {
        "head": "CARGO COMPRESSOR",
        "rows": [("MODEL", "E-CC-2S"), ("SERIAL", "CC-2026-0481"),
                 ("CAPACITY", "3,200 m3/h"), ("SPEED", "3,550 rpm"),
                 ("MAKER", "제조사 E"), ("HULL / UNIT", "SN2511 / No.1")], "foot": FOOT}),

    "2026-W48_D4_사진1.png": ("trend", {
        "title": "SN2508 선미관 베어링 온도 추이",
        "sub": "2026-11-27 해상시운전",
        "xlabels": ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00"],
        "series": [51, 52, 54, 57, 59, 61, 62],
        "ylim": (40, 75), "yticks": [40, 50, 60, 70], "yfmt": "{:.0f}",
        "refs": [(70, "경보 70℃", WARN)],
        "annots": [{"i": 6, "text": "62℃"}], "foot": FOOT}),

    "2026-W48_D5_사진1.png": ("sketch", {
        "title": "SN2515 카고펌프 No.3 메카니컬씰 누유 위치",
        "sub": "2026-11-26 현장 스케치",
        "shapes": [("rect", (260, 300, 860, 640)), ("rect", (860, 380, 1060, 560)),
                   ("circle", (320, 400, 420, 500)),
                   ("pipe", (1060, 470, 1380, 470)), ("pipe", (1380, 470, 1380, 760)),
                   ("label", (280, 660), "카고펌프 No.3 케이싱"),
                   ("label", (862, 336), "메카니컬씰 하우징"),
                   ("label", (1120, 410), "드레인 배관")],
        "marks": [(960, 560), (1380, 700)],
        "legend": ["하우징 하부 누유 - 시간당 수십 방울",
                   "드레인 배관 외면 젖음"], "foot": FOOT}),

    "2026-W48_D7_사진1.png": ("sketch", {
        "title": "SN2512 CO2 소화배관 플랜지 누설점",
        "sub": "2026-11-26 압력시험 중",
        "shapes": [("rect", (160, 360, 250, 480)), ("pipe", (250, 420, 1400, 420)),
                   ("flange", (480, 420)), ("flange", (840, 420)), ("flange", (1200, 420)),
                   ("label", (168, 510), "CO2 병 헤더"),
                   ("label", (440, 500), "F-1"), ("label", (800, 500), "F-2"),
                   ("label", (1160, 500), "F-3")],
        "marks": [(840, 420)],
        "legend": ["F-2 플랜지 - 비눗물 거품 확인, 시험압력 유지 불가"], "foot": FOOT}),

    "2026-W49_D2_사진1.png": ("measure", {
        "title": "SN2511 C/C#1 흡입 오리피스 실측", "sub": "2026-12-01 / 버니어 캘리퍼스",
        "value": "Ø 9.0 mm", "needle": 2, "tag": "조치 전",
        "spec": "도면 DWG-CC-0142 Rev.B : Ø 12.0 mm",
        "ok": False, "verdict": "불일치 - 설계 치수 오기", "foot": FOOT}),

    "2026-W49_D2_사진2.png": ("measure", {
        "title": "SN2511 C/C#1 교체품 오리피스 실측", "sub": "2026-12-02 / 버니어 캘리퍼스",
        "value": "Ø 12.0 mm", "needle": 7, "tag": "조치 후",
        "spec": "도면 DWG-CC-0142 Rev.B : Ø 12.0 mm",
        "ok": True, "verdict": "일치 - 교체품 확인", "foot": FOOT}),

    "2026-W49_D4_사진1.png": ("measure", {
        "title": "SN2508 주기관 4번 실린더 배기밸브 간극", "sub": "2026-12-03 / 필러 게이지",
        "value": "1.20 mm", "needle": 9, "tag": "조치 전",
        "spec": "규정 0.60 ± 0.10 mm",
        "ok": False, "verdict": "간극 과대", "foot": FOOT}),

    "2026-W49_D4_사진2.png": ("bars", {
        "title": "SN2508 조정 후 실린더별 배기온도",
        "sub": "2026-12-03 / 부하 100% 재시험", "tag": "조치 후",
        "labels": ["No.1", "No.2", "No.3", "No.4", "No.5", "No.6"],
        "values": [371, 368, 374, 376, 369, 368], "hot": [],
        "ylim": (340, 440), "yticks": [340, 360, 380, 400, 420, 440],
        "refs": [(371, "평균 371℃", OKC)],
        "note": "실린더 간 편차 8℃ - 규정 이내", "notecol": OKC, "foot": FOOT}),

    "2026-W50_D3_사진1.png": ("trend", {
        "title": "SN2511 해상시운전 선속 기록",
        "sub": "2026-12-08 / 흘수 조건 보정 전",
        "xlabels": ["Run1", "Run2", "Run3", "Run4", "Run5", "Run6"],
        "series": [19.0, 19.2, 19.1, 19.0, 19.2, 19.1],
        "ylim": (18.0, 20.0), "yticks": [18.0, 18.5, 19.0, 19.5, 20.0], "yfmt": "{:.1f}",
        "refs": [(19.5, "계약 19.5kn", WARN)],
        "annots": [{"i": 5, "text": "평균 19.1kn"}], "foot": FOOT}),

    "2026-W50_D4_사진1.png": ("screen", {
        "title": "SN2508 시운전 펀치 소거 진도",
        "sub": "2026-12-09 기준",
        "cols": ["주차", "완료율", "신규 펀치", "누적 미결"], "xs": [72, 430, 780, 1160],
        "rows": [("2026-W46", "68%", "22", "57"), ("2026-W47", "74%", "18", "51"),
                 ("2026-W48", "81%", "11", "44"), ("2026-W49", "89%", "7", "31"),
                 ("2026-W50", "96%", "3", "11")],
        "big": "완료율 96% / 미결 11건",
        "note": "인도 2026-12-20 - 인도 전 소거 목표 0건", "foot": FOOT}),
}

DRAW = {"trend": draw_trend, "bars": draw_bars, "screen": draw_screen,
        "plate": draw_plate, "sketch": draw_sketch, "measure": draw_measure}


# ── 기준정보 읽기 ────────────────────────────────────────
def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with io.open(path, encoding="utf-8", newline="") as fh:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()}
                for r in csv.DictReader(fh)]


def load_masters() -> dict[str, list[dict]]:
    """기존 기준정보 + case30 보강분을 합친다(같은 id 는 보강분이 이긴다)."""
    out: dict[str, list[dict]] = {}
    names = {p.stem for p in MASTERS.glob("*.csv")} | {p.stem for p in ADD.glob("*.csv")}
    for name in sorted(names):
        base = _rows(MASTERS / f"{name}.csv")
        add = _rows(ADD / f"{name}.csv")
        if name == "alias":                      # alias 는 id 가 없다 — 그냥 이어 붙인다
            out[name] = base + add
            continue
        merged = {r.get("id", ""): r for r in base}
        for r in add:
            merged[r.get("id", "")] = r
        out[name] = list(merged.values())
    return out


def _ids(ms, name) -> set[str]:
    return {r.get("id", "") for r in ms.get(name, [])}


# ── 검사 ────────────────────────────────────────────────
PHOTO_REF = re.compile(r"\(사진(\d+)\)")
ALIAS_TABLE = {"installed_equipment": "installed_equipment", "component": "component",
               "symptom": "symptom_code", "cause": "cause_code", "hull": "hull",
               "system": "system", "test_item": "test_item"}


def check() -> list[str]:
    """LLM 없이 입력물의 정합성만 본다. 돌려주는 건 사유 목록(빈 목록 = 통과)."""
    bad: list[str] = []
    mf = json.load(io.open(SRC / "manifest.json", encoding="utf-8"))
    ms = load_masters()
    hulls, eqs = _ids(ms, "hull"), _ids(ms, "installed_equipment")
    syms, causes = _ids(ms, "symptom_code"), _ids(ms, "cause_code")

    # 1) manifest ↔ 메모 파일
    listed = {m["file"] for m in mf["메모"]}
    actual = {f"memo/{p.name}" for p in (SRC / "memo").glob("*.txt")}
    for f in sorted(listed - actual):
        bad.append(f"manifest 에 있는데 파일이 없다: {f}")
    for f in sorted(actual - listed):
        bad.append(f"파일은 있는데 manifest 에 없다: {f}")

    # 2) 작성자 ↔ 부서 (한 부서에 두 문체가 섞이지 않았는지)
    by_dept: dict[str, set[str]] = {}
    codes = {w["코드"]: w["부서"] for w in mf["작성자"]}
    for m in mf["메모"]:
        by_dept.setdefault(m["dept"], set()).add(m["작성자"])
        if codes.get(m["작성자"]) != m["dept"]:
            bad.append(f"{m['file']} 작성자 {m['작성자']} 는 {codes.get(m['작성자'])} 담당인데 부서가 {m['dept']}")
    for dept, who in sorted(by_dept.items()):
        if len(who) > 1:
            bad.append(f"부서 {dept} 에 문체가 {len(who)}개 섞였다: {sorted(who)}")
    if len(codes) != 5:
        bad.append(f"작성자가 5명이 아니다: {len(codes)}명")
    for c in codes:
        if not any(m["작성자"] == c for m in mf["메모"]):
            bad.append(f"작성자 {c} 의 메모가 없다")

    # 3) 사진 — 메모 본문의 (사진N) ↔ manifest ↔ SPECS
    want: set[str] = set()
    for m in mf["메모"]:
        raw = io.open(SRC / m["file"], encoding="utf-8").read()
        for n in PHOTO_REF.findall(raw):
            want.add(f"{m['week']}_{m['dept']}_사진{n}.png")
        for ln in m["lines"]:
            for ph in ln["사진"]:
                if not ph.startswith(f"photo/{m['week']}_{m['dept']}_"):
                    bad.append(f"{m['file']}#{ln['no']} 사진 이름이 주차·부서와 안 맞는다: {ph}")
    listed_ph = {Path(p["file"]).name for p in mf["사진"]}
    for f in sorted(want - listed_ph):
        bad.append(f"메모 본문이 가리키는 사진이 manifest 에 없다: {f}")
    for f in sorted(listed_ph - want):
        bad.append(f"manifest 사진을 가리키는 메모 줄이 없다: {f}")
    for f in sorted(listed_ph - set(SPECS)):
        bad.append(f"그릴 방법이 정해지지 않은 사진: {f}")
    for f in sorted(set(SPECS) - listed_ph):
        bad.append(f"SPECS 에만 있고 manifest 에 없는 사진: {f}")

    # 4) 호선 — 앱이 실제로 뽑아낼 호선 ↔ manifest 기대값
    from sn_util import ensure_sn

    try:
        from app.services.extract import _HULL_NUM as HRE
    except Exception as e:  # noqa: BLE001 — 앱 모듈 로드 실패 → 검사 생략(사유는 남긴다)
        HRE = None
        bad.append(f"[생략] 호선 추출 정규식을 못 읽어 대조를 건너뜀: {e}")
    if HRE is not None:
        for m in mf["메모"]:
            raws = io.open(SRC / m["file"], encoding="utf-8").read().splitlines()
            for ln in m["lines"]:
                if ln["기대_블록유형"] == "제거":
                    continue
                txt = raws[ln["no"] - 1] if ln["no"] <= len(raws) else ""
                got = {s for s in (ensure_sn(x) for x in HRE.findall(txt)) if s in hulls}
                exp = set(ln["기대_호선"])
                ref = set(ln.get("참조_호선") or [])      # 선례·동형선으로만 언급된 호선
                if exp & ref:
                    bad.append(f"{m['file']}#{ln['no']} 같은 호선이 기대와 참조에 둘 다 있다: {sorted(exp & ref)}")
                if got != exp | ref:
                    bad.append(f"{m['file']}#{ln['no']} 호선 추출 {sorted(got) or '없음'} != 기대+참조 {sorted(exp | ref) or '없음'}")

    # 5) manifest 가 가리키는 기준정보 ID 가 전부 있는지
    for m in mf["메모"]:
        for ln in m["lines"]:
            for h in ln["기대_호선"]:
                if h not in hulls:
                    bad.append(f"{m['file']}#{ln['no']} 호선 {h} 이 hull 에 없다")
            if ln["기대_장비"] and ln["기대_장비"] not in eqs:
                bad.append(f"{m['file']}#{ln['no']} 장비 {ln['기대_장비']} 가 installed_equipment 에 없다")
            for s in (ln["기대_증상"] or []):
                if s not in syms:
                    bad.append(f"{m['file']}#{ln['no']} 증상코드 {s} 가 symptom_code 에 없다")
            for c in (ln["기대_원인"] or []):
                if c not in causes:
                    bad.append(f"{m['file']}#{ln['no']} 원인코드 {c} 가 cause_code 에 없다")
    for t in mf["이슈스레드"]:
        for h in t["hulls"]:
            if h not in hulls:
                bad.append(f"스레드 {t['id']} 호선 {h} 이 hull 에 없다")
        for s in t.get("증상", []):
            if s not in syms:
                bad.append(f"스레드 {t['id']} 증상코드 {s} 가 symptom_code 에 없다")
        for key in ("확정원인", "배제원인"):
            v = t.get(key)
            if v and v not in causes:
                bad.append(f"스레드 {t['id']} {key} {v} 가 cause_code 에 없다")

    # 6) 보강분 참조 정합
    fk = [("hull", "ship_type_id", "ship_type"), ("hull", "owner_id", "owner"),
          ("hull", "sister_group_id", "sister_group"), ("system", "parent_id", "system"),
          ("equipment_model", "maker_id", "maker"),
          ("installed_equipment", "hull_id", "hull"),
          ("installed_equipment", "equipment_model_id", "equipment_model"),
          ("installed_equipment", "system_id", "system"),
          ("component", "equipment_model_id", "equipment_model"),
          ("test_item", "system_id", "system"),
          ("symptom_code", "parent_id", "symptom_code"),
          ("cause_code", "parent_id", "cause_code")]
    for table, col, target in fk:
        pool = _ids(ms, target)
        for r in _rows(ADD / f"{table}.csv"):
            v = r.get(col, "")
            if v and v not in pool:
                bad.append(f"보강분 {table}.csv {r.get('id')} 의 {col}={v} 가 {target} 에 없다")
    seen: set[tuple[str, str, str]] = set()
    for r in ms.get("alias", []):
        kind = r.get("target_kind", "")
        tbl = ALIAS_TABLE.get(kind)
        if tbl is None:
            bad.append(f"별칭 '{r.get('text')}' 의 target_kind 가 모르는 종류다: {kind}")
        elif r.get("target_id") not in _ids(ms, tbl):
            bad.append(f"별칭 '{r.get('text')}' 의 target_id {r.get('target_id')} 가 {tbl} 에 없다")
        if r.get("scope_hull_id") and r["scope_hull_id"] not in hulls:
            bad.append(f"별칭 '{r.get('text')}' 의 scope_hull_id {r['scope_hull_id']} 가 hull 에 없다")
        key = (r.get("text", ""), kind, r.get("scope_hull_id", ""))
        if key in seen:
            bad.append(f"별칭 중복 (text, target_kind, scope_hull_id) = {key} — uq_alias_text_scope 위반")
        seen.add(key)

    # 7) 메신저 복붙 메모가 clean_messenger 를 타는지
    try:
        from app.services.importer import clean_messenger
    except Exception as e:  # noqa: BLE001 — 앱 모듈 로드 실패 → 검사 생략
        bad.append(f"[생략] clean_messenger 를 못 읽어 메신저 검사를 건너뜀: {e}")
    else:
        for m in mf["메모"]:
            drops = sum(1 for ln in m["lines"] if ln["기대_블록유형"] == "제거")
            raw = io.open(SRC / m["file"], encoding="utf-8").read()
            c = clean_messenger(raw)
            msg = bool(m.get("메신저복붙"))
            if msg and not c.messenger:
                bad.append(f"{m['file']} 는 메신저 복붙인데 clean_messenger 가 못 알아본다")
            if not msg and c.messenger:
                bad.append(f"{m['file']} 는 메신저가 아닌데 clean_messenger 가 손을 댄다")
            if msg:
                left = [x for x in c.text.splitlines() if x.strip()]
                if len(left) != len(m["lines"]) - drops:
                    bad.append(f"{m['file']} 정리 후 {len(left)}줄 != 기대 {len(m['lines']) - drops}줄")
                if any(("안벽반장" in x) or ("의장담당" in x) for x in left):
                    bad.append(f"{m['file']} 정리 후에도 보낸 사람 표기가 남아 있다")

    # 8) 호선 세 표기가 한 호선으로 모이는지
    for a, b in (("S2515", "SN2515"), ("2515", "SN2515"), ("SN2515", "SN2515")):
        if ensure_sn(a) != b:
            bad.append(f"ensure_sn('{a}') = {ensure_sn(a)} != {b}")

    # 9) 집계
    agg = mf.get("집계", {})
    nraw = sum(len(m["lines"]) for m in mf["메모"])
    ndrop = sum(1 for m in mf["메모"] for ln in m["lines"] if ln["기대_블록유형"] == "제거")
    for k, v in (("메모파일", len(mf["메모"])), ("원문줄", nraw),
                 ("제거예정줄", ndrop), ("메모줄", nraw - ndrop), ("사진", len(mf["사진"])),
                 ("이슈스레드", len(mf["이슈스레드"]))):
        if agg.get(k) != v:
            bad.append(f"집계 '{k}' = {agg.get(k)} != 실제 {v}")
    for m in mf["메모"]:
        raws = [x for x in io.open(SRC / m["file"], encoding="utf-8").read().splitlines() if x.strip()]
        if len(raws) != len(m["lines"]):
            bad.append(f"{m['file']} 원문 {len(raws)}줄 != manifest {len(m['lines'])}줄")
    return bad


# ── 펼치기 ──────────────────────────────────────────────
COPY = ("README.md", "manifest.json")
COPY_DIR = ("masters_add", "memo", "report_forms", "report_samples")


def build(out: Path) -> None:
    """사진을 그리고 샘플 한 벌을 out 으로 펼친다. out 안의 같은 이름만 덮어쓴다."""
    out.mkdir(parents=True, exist_ok=True)
    for name in COPY:
        src = SRC / name
        if src.exists():
            shutil.copy2(src, out / name)
            print(f"  복사 {name}")
    for d in COPY_DIR:
        src = SRC / d
        if not src.exists():
            continue
        (out / d).mkdir(exist_ok=True)
        n = 0
        for p in sorted(src.iterdir()):
            if p.is_file():
                shutil.copy2(p, out / d / p.name)
                n += 1
        print(f"  복사 {d}/ {n}개")
    ph = out / "photo"
    ph.mkdir(exist_ok=True)
    for name, (kind, spec) in SPECS.items():
        DRAW[kind](spec).save(ph / name, "PNG", optimize=True)
    print(f"  사진 {len(SPECS)}장 생성 photo/")
    big = [p.name for p in ph.glob("*.png") if p.stat().st_size > 20 * 1024 * 1024]
    if big:
        print(f"  ! 20MB 를 넘는 사진이 있다(앱 업로드 상한): {big}")


def apply_masters() -> None:
    """보강분 가운데 기존 기준정보에 없는 행만 덧붙인다. 다시 돌려도 결과가 같다."""
    for p in sorted(ADD.glob("*.csv")):
        dst = MASTERS / p.name
        add = _rows(p)
        if not add:
            continue
        if not dst.exists():
            shutil.copy2(p, dst)
            print(f"  새로 만듦 {p.name} ({len(add)}행)")
            continue
        base = _rows(dst)
        head = list(add[0].keys())
        if p.stem == "alias":
            key = lambda r: (r.get("text", ""), r.get("target_kind", ""), r.get("scope_hull_id", ""))  # noqa: E731
        else:
            key = lambda r: (r.get("id", ""),)  # noqa: E731
        have = {key(r) for r in base}
        new = [r for r in add if key(r) not in have]
        changed = [r for r in add if key(r) in have and r != next(b for b in base if key(b) == key(r))]
        if not new and not changed:
            print(f"  변화 없음 {p.name}")
            continue
        rows = []
        for b in base:
            rep = next((r for r in changed if key(r) == key(b)), None)
            rows.append(rep or b)
        rows += new
        buf = io.StringIO()
        wr = csv.DictWriter(buf, fieldnames=head, lineterminator="\r\n")
        wr.writeheader()
        wr.writerows([{k: r.get(k, "") for k in head} for r in rows])
        io.open(dst, "w", encoding="utf-8", newline="").write(buf.getvalue())
        print(f"  {p.name} 추가 {len(new)}행 / 갱신 {len(changed)}행")


def main() -> int:
    ap = argparse.ArgumentParser(description="meeting 30일 샘플 — 사진 생성·펼치기·검사")
    ap.add_argument("--out", default=None, help="펼칠 폴더 (기본: <code_N>/sample)")
    ap.add_argument("--check", action="store_true", help="정합성만 검사하고 파일은 만들지 않는다")
    ap.add_argument("--apply-masters", action="store_true",
                    help="기준정보 보강분을 앱이 읽는 masters 쪽에 덧붙인다")
    a = ap.parse_args()

    print("가상 데이터다. 실제 회사 데이터가 아니다.")
    bad = check()
    if bad:
        print(f"\n검사 실패 — {len(bad)}건")
        for b in bad:
            print(f"  - {b}")
        return 1
    print("검사 통과 — manifest·메모·사진·기준정보가 서로 맞는다.")

    if a.check:
        return 0
    if a.apply_masters:
        print("\n기준정보 보강분 반영")
        apply_masters()
    out = Path(a.out) if a.out else ROOT.parent / "sample"
    print(f"\n펼치기 → {out}")
    build(out.resolve())
    print("\n끝. 앱에 넣는 순서는 README.md 를 본다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
