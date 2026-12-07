"""_smoke.py — 회귀 확인 (공통지침: pytest 대신 이 스크립트).

실행: uv run python _smoke.py     (실패가 하나라도 있으면 종료코드 1)

임시 폴더를 MEETING_DATA_PATH 로 주입하므로 실제 DB·사진 폴더는 건드리지 않는다.
화면 라벨 문자열(탭 이름 등)에 의존하는 검사는 **계약**이다 — 문구를 바꾸면 여기도 고친다.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 — 리다이렉트 환경
    pass

_TMP = tempfile.mkdtemp(prefix="meeting_smoke_")
os.environ["MEETING_DATA_PATH"] = _TMP          # ★ app import 전에 주입해야 엔진이 임시 DB 를 잡는다
os.environ.pop("MEETING_DATABASE_URL", None)
os.environ["MEETING_CENTRAL_PARQUET"] = str(Path(_TMP) / "central")   # 공용 data/parquet 은 읽지 않는다(시험용 작은 파일)
os.environ["MEETING_LLM_CHAIN"] = "sola,upstage,openai,mock"   # 시험용 체인(공급자 3개 폴백 + Mock) — 키는 아래에서 비워 네트워크를 타지 않는다. 앱 기본값은 결정 ④ sola,openai
os.environ["MEETING_TODAY"] = "2026-10-23"           # 오늘 고정 — 주차(W43)·D-n 이 실행 날짜에 따라 바뀌지 않게
os.environ["MEETING_NO_OUTLOOK"] = "1"                # 메일함 — 켜진 Outlook 에 붙지 않게(휴면으로 시험)
sys.path.insert(0, str(Path(__file__).resolve().parent))

_results: list[tuple[bool, str]] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    _results.append((bool(cond), name))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail and not cond else ""))


# docs/03 §3 의 테이블 전체 — 모델을 바꾸면 문서와 이 목록을 함께 고친다.
EXPECTED_TABLES = {
    "department", "person", "week", "section", "memo", "block", "section_block", "block_history", "block_event",
    "source_span", "ai_field_log", "closure", "block_transfer", "block_tag", "block_table",
    "photo", "photo_link", "annotation", "marker",
    "metric_def", "metric_value",
    "meeting", "meeting_comment", "meeting_candidate", "report_item", "report_item_block", "meeting_version", "directive", "import_job", "import_piece", "app_setting", "metric_table", "metric_cell",
    "case_card", "block_link", "llm_call_log",
    "ship_type", "owner", "sister_group", "hull", "system", "maker", "equipment_model",
    "installed_equipment", "component", "test_item", "symptom_code", "cause_code", "alias",
}


def t_paths() -> None:
    from config import paths as pc
    check("데이터 폴더 = 주입한 임시 폴더", pc.get_data_dir() == Path(_TMP), str(pc.get_data_dir()))
    check("DB 파일이 데이터 폴더 안", pc.db_path().parent == Path(_TMP))


def t_switch() -> None:
    """전환 지점(단계 2-a) — 망은 `.claude/shi.json` 하나, 사외망에서 프록시가 새지 않는다, 옛 이름 래퍼가 산다."""
    from config import paths as pc

    import config.paths as paths
    from config import settings as cfg

    had = os.environ.pop("SHI_NET", None)
    had_json = cfg.SHI_JSON
    try:
        # 이 PC 의 .claude/shi.json 은 건드리지 않고 「파일 없음」만 재현한다.
        # (/shi:init 을 돌린 PC 에는 그 파일이 있어서, 그냥 부르면 출처가 ".claude/shi.json" 이라 이 검사가 영구히 실패했다 — 2026-12-07)
        cfg.SHI_JSON = Path(_TMP) / "no_such_dir" / "shi.json"
        paths.invalidate_cache()
        net, src = cfg.net_source()
        check("결정⑤ — shi.json 이 없으면 사외망(external)", net == "external" and "기본값" in src, f"{net} / {src}")
        check("결정⑤ — 사외망에서 proxies() 는 None (사내 프록시가 사외망으로 새지 않는다)", cfg.proxies() is None)
        os.environ["SHI_NET"] = "corporate"
        paths.invalidate_cache()
        check("결정⑤ — SHI_NET 이 망을 덮는다 (corporate = 사내망)",
              cfg.net() == "internal" and cfg.env_label() == "사내망", cfg.net())
    finally:
        cfg.SHI_JSON = had_json
        os.environ.pop("SHI_NET", None)
        if had is not None:
            os.environ["SHI_NET"] = had
        paths.invalidate_cache()

    had_key = os.environ.pop("LLM_SOLAR_API_KEY", None)
    try:
        os.environ["LLM_SOLAR_API_KEY"] = ""
        empty_ok = cfg.value("LLM_SOLAR_API_KEY") == ""      # 일부러 비운 환경변수를 .env 로 되살리지 않는다
    finally:
        os.environ.pop("LLM_SOLAR_API_KEY", None)
        if had_key is not None:
            os.environ["LLM_SOLAR_API_KEY"] = had_key
    check("비밀 읽기 — 빈 환경변수를 존중한다(시험이 키를 비워 네트워크를 막는 방식)", empty_ok)

    check("단계11 — 옛 이름 래퍼(path_config.py)가 없다(부르는 곳은 config.paths 로)",
          not (Path(__file__).resolve().parent / "path_config.py").exists())

    # ── 단계 2-c: 망·비밀이 전환 지점에만 있다 ──
    root = Path(__file__).resolve().parent
    check("단계 2-c — app_config.py 가 없다(망·비밀·프록시는 config/settings.py)",
          not (root / "app_config.py").exists())
    srcs = [f for d in ("app", "config", "modules", "scripts") for f in (root / d).rglob("*.py")]
    srcs += [root / "check_env.py", root / "path_config.py", root / "sn_util.py"]
    # 실제 호출·import 만 본다(문서·주석의 「load_dotenv 금지」 문구는 세지 않는다)
    dotenv_users = [f.relative_to(root).as_posix() for f in srcs if f.exists()
                    and any(k in f.read_text(encoding="utf-8")
                            for k in ("load_dotenv(", "from dotenv", "import dotenv"))]
    check("앱 코드가 load_dotenv 를 부르지 않는다(.env 가 환경변수로 새지 않는다)",
          not dotenv_users, repr(dotenv_users))

    # ── 단계 2-b: LLM·NAS 전환 지점 ──
    from modules import llm_client as llm_new
    from modules import nas
    check("단계11 — 옛 이름 래퍼(app/llm/client.py)가 없다(부르는 곳은 modules.llm_client 로)",
          not (Path(__file__).resolve().parent / "app" / "llm" / "client.py").exists()
          and callable(llm_new.complete_json))

    had = os.environ.pop("SHI_NET", None)
    had_proxy = os.environ.pop("HTTP_PROXY", None)
    had_proxys = os.environ.pop("HTTPS_PROXY", None)
    had_vdi = os.environ.pop("VDI", None)
    try:
        os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = ""
        os.environ["VDI"] = "true"
        check("프록시 — VDI 예외는 살아 있지만 값이 없으면 None", cfg.proxies() is None)
        os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"          # 접속하지 않는다 — 값만 본다
        check("프록시 — 사외망이어도 VDI 면 프록시를 쓴다(공통지침)",
              (cfg.proxies() or {}).get("http") == "http://127.0.0.1:9", repr(cfg.proxies()))
        os.environ["VDI"] = "false"
        check("프록시 — VDI 가 아니면 사외망에서 값이 있어도 쓰지 않는다", cfg.proxies() is None)
        ok_ext, msg_ext = nas.ensure_connected()
        check("NAS — 사외망이면 아무것도 하지 않고 통과", ok_ext and "사외망" in msg_ext, msg_ext)
        os.environ["SHI_NET"] = "corporate"
        ok_int, msg_int = nas.ensure_connected()
        check("NAS — 사내망에서 못 붙으면 무엇을 해야 하는지 알려 준다",
              (not ok_int) and ("NAS" in msg_int), f"{ok_int} / {msg_int}")
    finally:
        for k, v in (("SHI_NET", had), ("HTTP_PROXY", had_proxy), ("HTTPS_PROXY", had_proxys), ("VDI", had_vdi)):
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        paths.invalidate_cache()


def t_tokens() -> None:
    root = Path(__file__).resolve().parent
    a, b = root / "design" / "tokens.css", root / "app" / "static" / "css" / "tokens.css"
    check("토큰 사본 일치 (design/tokens.css = app/static/css/tokens.css)", a.read_bytes() == b.read_bytes())


def t_weeks() -> None:
    from datetime import date

    from app.services import weeks
    w = weeks.from_date(date(2026, 10, 14))
    check("ISO 주차 계산 2026-10-14 → 2026-W42", w.id == "2026-W42", w.id)
    check("머리글 표기 = 시안과 동일", w.label == "2026-W42 · 10.12–10.16", w.label)
    check("잘못된 주차는 None", weeks.parse("2026-42") is None and weeks.parse("2026-W99") is None)


def t_app() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:      # with → lifespan(init_db) 실행
        t_base(c)
        for fn in GROUPS:             # 한 묶음이 죽어도 다음 묶음은 돌린다(앞 묶음이 만든 데이터에 기대는 검사는 그 자리에서 FAIL)
            try:
                fn(c)
            except Exception as e:  # noqa: BLE001 — 묶음 단위 실패를 결과로 남긴다
                import traceback
                traceback.print_exc()
                check(f"{getattr(fn, '__name__', 'llm')} 실행", False, repr(e))


def t_nas(c) -> None:
    """단계 5 — NAS 접속 전환 지점: 연결 화면·쓰기 차단·3회 한도·비번 미보관·사내망 폴백 금지."""
    import config.paths as paths
    from config import settings as cfg

    from modules import nas

    # ① 공유 뿌리 파싱 (UNC 만)
    unc = "\\\\nas01\\공유"
    check("NAS — 공유 뿌리 파싱 (UNC 만)",
          nas.share_root(Path(unc + "\\meeting\\data")) == unc
          and nas.share_root(Path("C:\\data")) == "", nas.share_root(Path(unc + "\\meeting")))

    # ② 연결 화면은 DB 없이도 뜬다
    r = c.get("/nas")
    check("NAS — 「NAS 연결」 화면이 열린다", r.status_code == 200 and "NAS 연결" in r.text, str(r.status_code))

    had = {k: os.environ.get(k) for k in ("SHI_NET", "NAS_BASE_PATH", "MEETING_DATA_PATH")}
    try:
        os.environ["SHI_NET"] = "corporate"
        os.environ["NAS_BASE_PATH"] = str(Path(_TMP) / "nas_없음")     # 로컬 경로 → 네트워크를 타지 않는다
        os.environ["MEETING_DATA_PATH"] = ""       # 일부러 비움 → .env 값도 쓰지 않는다(사내망 기본 경로를 보려고)
        paths.invalidate_cache()

        # ③ 사내망에서 NAS 가 안 보여도 로컬로 폴백하지 않는다
        d, src = paths.data_dir_choice()
        check("단계5 — 사내망이면 NAS 가 안 보여도 로컬로 폴백하지 않는다",
              "사내망" in src and str(d).startswith(os.environ["NAS_BASE_PATH"]), f"{d} / {src}")

        # ④ 아이디·비번 3회 한도 (가짜 커넥터 — Windows API 를 부르지 않는다)
        os.environ["NAS_BASE_PATH"] = unc
        paths.invalidate_cache()
        nas.reset_tries()
        bad = lambda remote, user, pw: 1326                      # noqa: E731 — 로그온 실패
        msgs = [nas.connect("sabun", "x", _connector=bad)[1] for _ in range(4)]
        check("단계5 — 아이디·비번이 틀리면 사유와 남은 시도를 알려 준다",
              "아이디 또는 비밀번호" in msgs[0] and "남은 시도 2번" in msgs[0], msgs[0])
        check(f"단계5 — {nas.MAX_RETRY}번 넘으면 더 시도하지 않고 다시 켜라고 안내",
              "번 연결에 실패" in msgs[3] and "다시 켜고" in msgs[3], msgs[3])

        # ⑤ 붙었다고 해도 폴더가 안 보이면 성공으로 보지 않는다
        nas.reset_tries()
        ok_fake, msg_fake = nas.connect("sabun", "x", _connector=lambda *a: 0)
        check("단계5 — 연결됐다는 응답이라도 폴더가 안 보이면 실패로 본다",
              (not ok_fake) and "폴더가 보이지 않습니다" in msg_fake, msg_fake)

        # ⑥ 비밀번호는 어디에도 남지 않는다
        st = nas.status()
        check("단계5 — 비밀번호를 상태에 담지 않는다",
              not any("x" == str(v) for v in st.values()) and "password" not in st, repr(sorted(st)))
    finally:
        for k, v in had.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        nas.reset_tries()
        paths.invalidate_cache()

    # ⑦ 단계 11 — 실행·설치 스크립트가 127.0.0.1 만 열고, 프록시·포트를 박아 두지 않는다
    root11 = Path(__file__).resolve().parent
    bats = {p.name: p.read_bytes() for p in root11.glob("*.bat")}
    nonascii = [n for n, b in bats.items() if any(x > 127 for x in b)]
    check("단계11 — .bat 은 ASCII 전용(CP949 충돌 방지)", not nonascii, repr(nonascii))
    # 제어문자(0x0B 등)가 섞이면 cmd 가 경로를 다른 것으로 읽는다 — 실제로 run.bat 의 envs 가
    # 세로탭+envs 로 들어가 「venv 없음」만 띄우고 앱이 뜨지 않았다(2026-11-24).
    ctrl = [n for n, b in bats.items() if any(x < 32 and x not in (9, 10, 13) for x in b)]
    check("단계11 — .bat 에 제어문자가 없다(경로가 조용히 깨진다)", not ctrl, repr(ctrl))
    bad_venv = [n for n, b in bats.items() if b"LOCALAPPDATA%" in b and b"LOCALAPPDATA%" + bytes([92]) + b"venvs" not in b]
    check(r"단계11 — venv 경로가 %LOCALAPPDATA%\venvs\<앱> 그대로다", not bad_venv, repr(bad_venv))
    texts = {n: b.decode("ascii", "replace") for n, b in bats.items()}
    check("단계11 — .bat 에 0.0.0.0 이 없다(127.0.0.1 만 연다)",
          not [n for n, x in texts.items() if "0.0.0.0" in x],
          repr([n for n, x in texts.items() if "0.0.0.0" in x]))
    import re as _re
    ip_bats = [n for n, x in texts.items() if _re.search(r"\d{1,3}(?:\.\d{1,3}){3}",
                                                        x.replace("127.0.0.1", ""))]
    check("단계11 — .bat 에 박힌 IP 가 없다(프록시는 secret/.env 에서)", not ip_bats, repr(ip_bats))
    check("단계11 — run.bat 이 빈 포트를 찾아 쓴다", "_freeport.py" in texts.get("run.bat", ""))

    from _freeport import find, is_free
    port11 = find()
    check("단계11 — 빈 포트를 찾아 준다(8600~8610)", 8600 <= port11 <= 8610 and is_free(port11), str(port11))

    import _netcheck
    had_net = os.environ.pop("SHI_NET", None)
    try:
        os.environ["SHI_NET"] = "corporate"
        a = _netcheck.net_from_setting()
        os.environ["SHI_NET"] = "external"
        b = _netcheck.net_from_setting()
        check("단계11 — 설치 판정도 SHI_NET/shi.json 을 먼저 본다",
              a == (True, "환경변수 SHI_NET") and b == (False, "환경변수 SHI_NET"), f"{a} / {b}")
    finally:
        os.environ.pop("SHI_NET", None)
        if had_net is not None:
            os.environ["SHI_NET"] = had_net
    check("단계11 — 설치 스크립트에 프록시 주소를 박지 않는다",
          "DEFAULT_PROXY" not in (root11 / "_netcheck.py").read_text(encoding="utf-8"))

    # ⑧ 콘솔(CP949)에서 서버가 죽지 않는다 — 실측 2026-11-24
    from app.main import _safe_console
    line = "[meeting] NAS: 사외망 — NAS 를 쓰지 않습니다 「연결」"
    safe = _safe_console(line, "cp949")
    try:
        safe.encode("cp949")
        enc_ok = True
    except UnicodeEncodeError:
        enc_ok = False
    check("단계5 — 콘솔 안내가 CP949 에서도 깨지지 않는다(줄표·「」 치환)",
          enc_ok and "—" not in safe and "사외망" in safe, safe)

    # ⑨ 못 붙은 동안은 쓰기 차단, 화면은 연결 화면으로
    c.app.state.nas_blocked = "NAS 에 연결되지 않았습니다 — 설정 화면의 「NAS 연결」"
    try:
        r = c.post("/settings/alerts", data={}, follow_redirects=False)
        check("단계5 — NAS 미연결 중 쓰기 요청은 503 + 안내",
              r.status_code == 503 and "NAS" in r.text, f"{r.status_code} {r.text[:80]}")
        r = c.get("/issues", follow_redirects=False)
        check("단계5 — NAS 미연결 중 화면 요청은 「NAS 연결」 화면으로",
              r.status_code == 303 and r.headers.get("location") == "/nas", str(r.status_code))
        r = c.get("/healthz")
        check("단계5 — NAS 미연결에도 /healthz 는 답한다(DB 를 열지 않는다)",
              r.status_code == 200 and r.json().get("ok") is False and "nas" in r.json(), r.text[:80])
    finally:
        c.app.state.nas_blocked = ""


def t_free(c) -> None:
    """결정 ⑦ 15-2 자유 편집 — 초안·자동 저장(판 번호)·검증·형태 바꾸기와 되돌리기·사실 불변."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import studio as st

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    state = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in state.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-2 — 시험할 장이 있다", False, "부서 자료에 이슈 장이 없다")
        return
    iid = items[0]["id"]
    bid = items[0]["blocks"][0]["id"]

    r = c.post(f"/api/studio/items/{iid}", json={"field": "form", "value": "detail"})
    check("15-2 — 형태 상세 한 장으로 맞춤", r.json().get("ok"), r.text[:120])

    r = c.post(f"/api/studio/items/{iid}/free", json={"on": True})
    j = r.json()
    free = j.get("free", {})
    labels = [o["label"] for o in free.get("objects", [])]
    check("15-2 — 자유 편집을 켜면 지금 형태대로 개체 초안이 생긴다(상세: 제목·한 줄·현상·원인·조치)",
          j.get("ok") and {"제목", "한 줄", "현상", "원인", "조치 · 계획"} <= set(labels), repr(labels))
    check("15-2 — 개체가 이슈 칸과 연결된 채로 만들어진다(15-3 에서 쓴다)",
          any((o.get("link") or {}).get("field") == "cause" for o in free["objects"]))

    objs = [dict(o) for o in free["objects"]]
    rev0 = free["rev"]
    objs[1]["text"] = "노즐 마모 추정"            # 캔버스에서 줄여 쓴 표현(케이스 A2)
    objs[1]["x"], objs[1]["y"] = 300, 400
    r = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": rev0})
    j = r.json()
    check("15-2 — 자동 저장: 서버가 받으면 판 번호가 오른다(가짜 「저장됨」 금지)",
          j.get("ok") and j["free"]["rev"] == rev0 + 1 and j["free"]["objects"][1]["text"] == "노즐 마모 추정", r.text[:160])
    r = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": rev0})
    check("15-2 — 옛 판 번호로 저장하면 거절(다른 창의 작업을 덮지 않는다)",
          r.status_code == 400 and "다른 곳에서 먼저" in r.json()["err"], r.text[:160])

    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        check("15-2 — 캔버스에서 고친 글은 이 자료에만, 이슈 사실은 그대로(케이스 A2)",
              (b.cause_text or "") != "노즐 마모 추정", repr(b.cause_text))

    rev1 = c.get(f"/api/studio/{mid}").json()["state"]["items"][0]["free"]["rev"]
    bad = [dict(objs[0], x=9999, y=-50, w=5, style={"size": 500, "tone": "무지개", "align": "가운데"})]
    r = c.post(f"/api/studio/items/{iid}/objects", json={"objects": bad, "rev": rev1})
    o = r.json()["free"]["objects"][0]
    check("15-2 — 좌표·크기·글자 크기를 캔버스 안으로 자르고 모르는 값은 기본값으로",
          0 <= o["x"] <= 1920 and o["y"] >= 0 and o["w"] >= 40 and 13 <= o["style"]["size"] <= 96
          and o["style"]["tone"] == "fg" and o["style"]["align"] == "left", repr(o))
    rev2 = r.json()["free"]["rev"]
    r = c.post(f"/api/studio/items/{iid}/objects", json={"objects": [dict(objs[0], id=f"x{n}") for n in range(61)], "rev": rev2})
    check("15-2 — 개체 수 한도를 넘으면 거절(조용히 자르지 않는다)",
          r.status_code == 400 and "60개까지" in r.json()["err"], r.text[:140])

    rev3 = c.get(f"/api/studio/{mid}").json()["state"]["items"][0]["free"]["rev"]
    c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": rev3})   # 꾸민 판으로 되돌려 놓고
    r = c.post(f"/api/studio/items/{iid}", json={"field": "form", "value": "card"})
    j = r.json()
    it_now = next(x for x in j["state"]["items"] if x["id"] == iid)
    check("15-2 — 자유 편집 중 형태를 바꾸면 새로 그리고 되돌릴 수 있다(케이스 B1)",
          it_now["form"] == "card" and it_now["free"]["can_undo"]
          and {"담당", "상태"} <= {o["label"] for o in it_now["free"]["objects"]}, repr(it_now["free"]["can_undo"]))
    r = c.post(f"/api/studio/items/{iid}/undo-form")
    it_back = next(x for x in r.json()["state"]["items"] if x["id"] == iid)
    check("15-2 — 되돌리기 — 형태와 꾸민 개체가 함께 돌아온다",
          it_back["form"] == "detail" and any(o["text"] == "노즐 마모 추정" for o in it_back["free"]["objects"]),
          repr(it_back["form"]))

    r = c.post(f"/api/studio/items/{iid}/free", json={"on": False})
    it_off = next(x for x in r.json()["state"]["items"] if x["id"] == iid)
    check("15-2 — 자유 편집을 꺼도 꾸민 개체는 남는다(다시 켜면 그대로)",
          (not it_off["free"]["on"]) and len(it_off["free"]["objects"]) >= 3, repr(it_off["free"]["on"]))
    r = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs})
    check("15-2 — 꺼진 장에는 저장하지 않는다", r.status_code == 400 and "꺼져" in r.json()["err"], r.text[:120])


def t_free_link(c) -> None:
    """결정 ⑦ 15-3 연결 개체 — 칸 칩·「이슈와 다름」·「이슈에도 반영」·「다시 가져오기」·끊기/다시 연결·장에 없는 칸."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import issues as iss

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    st0 = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in st0.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-3 — 시험할 장이 있다", False, "이슈 장이 없다")
        return
    iid, bid = items[0]["id"], items[0]["blocks"][0]["id"]
    c.post(f"/api/studio/items/{iid}", json={"field": "form", "value": "detail"})
    c.post(f"/api/studio/items/{iid}/free", json={"on": True})
    with SessionLocal() as s:                       # 원인 칸을 또렷한 값으로 맞춰 둔다
        iss.save_field(s, s.get(m.Block, bid), "cause_text", "분사밸브 노즐 마모로 추정 — 자매선 SN2510 동일 사례")
        s.commit()
    free = c.post(f"/api/studio/items/{iid}/link", json={"op": "pull", "oid": _cause_oid(c, mid, iid)}).json()["free"]
    o = next(x for x in free["objects"] if (x.get("link") or {}).get("field") == "cause")
    check("15-3 — 연결 개체는 어느 이슈 어느 칸인지 들고 있다(칩)",
          o["field_label"] == "원인" and o["state"] == "same" and o["fact"], repr([o.get("field_label"), o.get("state")]))

    objs = [dict(x) for x in free["objects"]]
    for x in objs:
        if (x.get("link") or {}).get("field") == "cause":
            x["text"] = "노즐 마모 추정"            # 회의용으로 줄여 쓰기(케이스 A2)
    j = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": free["rev"]}).json()
    o = next(x for x in j["free"]["objects"] if (x.get("link") or {}).get("field") == "cause")
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        ev = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
    check("15-3 — 캔버스에서 줄여 쓰면 「이슈와 다름」, 이슈 사실은 그대로(케이스 A2)",
          o["state"] == "diff" and b.cause_text.startswith("분사밸브"), f'{o["state"]} / {b.cause_text[:12]}')
    check("15-3 — 자료만 고친 것은 「자료수정」으로 기록에 남는다(사실변경 아님)",
          ev is not None and ev.kind == "자료수정" and ev.after == "노즐 마모 추정", repr(ev and (ev.kind, ev.after)))

    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "apply", "oid": o["id"]}).json()
    o2 = next(x for x in j["free"]["objects"] if (x.get("link") or {}).get("field") == "cause")
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        ev = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
    check("15-3 — 「이슈에도 반영」을 한 번 더 눌러야 사실이 바뀐다(케이스 A3)",
          b.cause_text == "노즐 마모 추정" and o2["state"] == "same" and ev.kind == "사실변경",
          f'{b.cause_text} / {o2["state"]} / {ev.kind}')

    with SessionLocal() as s:                       # 그 사이 이슈가 또 바뀌면
        iss.save_field(s, s.get(m.Block, bid), "cause_text", "노즐 마모 확인 — 교체 완료")
        s.commit()
    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it_now = next(x for x in stt["items"] if x["id"] == iid)
    o3 = next(x for x in it_now["free"]["objects"] if (x.get("link") or {}).get("field") == "cause")
    check("15-3 — 내가 가져온 뒤 이슈가 바뀌면 「이슈가 바뀜」으로 알린다(케이스 C2)", o3["state"] == "stale", o3["state"])
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pull", "oid": o3["id"]}).json()
    o4 = next(x for x in j["free"]["objects"] if (x.get("link") or {}).get("field") == "cause")
    check("15-3 — 「다시 가져오기」로 이슈 값을 받아 온다",
          o4["text"] == "노즐 마모 확인 — 교체 완료" and o4["state"] == "same", repr(o4["text"]))

    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "unlink", "oid": o4["id"]}).json()
    o5 = next(x for x in j["free"]["objects"] if x["id"] == o4["id"])
    check("15-3 — 연결 끊기(글은 그대로, 연결만)", o5.get("link") is None and o5["text"], repr(o5.get("link")))
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "relink", "oid": o4["id"], "field": "cause"}).json()
    o6 = next(x for x in j["free"]["objects"] if x["id"] == o4["id"])
    check("15-3 — 다시 연결하면 그때 값을 기준으로 삼는다", (o6.get("link") or {}).get("field") == "cause" and o6["state"] == "same")

    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "relink", "oid": o6["id"], "field": "status"}).json()
    r = c.post(f"/api/studio/items/{iid}/link", json={"op": "apply", "oid": o6["id"]})
    check("15-3 — 「상태」는 고르는 칸이라 캔버스 글로 덮지 않는다(이슈 화면에서 고른다)",
          r.status_code == 400 and "고르는 칸" in r.json()["err"], r.text[:140])
    c.post(f"/api/studio/items/{iid}/link", json={"op": "relink", "oid": o6["id"], "field": "cause"})
    r = c.post(f"/api/studio/items/{iid}/link", json={"op": "apply", "oid": _line_oid(c, mid, iid)})
    check("15-3 — 표현 칸(회의용 한 줄)은 이슈에 반영하지 않는다",
          r.status_code == 400 and "표현" in r.json()["err"], r.text[:120])

    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it_now = next(x for x in stt["items"] if x["id"] == iid)
    miss = it_now["free"]["missing"]
    if miss:
        j = c.post(f"/api/studio/items/{iid}/link", json={"op": "add", "field": miss[0]["field"]}).json()
        check("15-3 — 장에 없는 칸을 알려 주고, 누를 때만 넣는다(케이스 C4)",
              j["ok"] and any((x.get("link") or {}).get("field") == miss[0]["field"] for x in j["free"]["objects"])
              and all(x["field"] != miss[0]["field"] for x in j["free"]["missing"]), repr([m2["field"] for m2 in miss]))
    else:
        check("15-3 — 장에 없는 칸을 알려 준다(케이스 C4)", True, "빠진 칸 없음")


def t_free_scope(c) -> None:
    """결정 ⑦ 15-4 개체 추가 칩 — 매번 고름(기본값 없음)·네 갈래가 어디에 남나·안 고른 수 안내·두 번 금지."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import carry_over as co

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    st0 = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in st0.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-4 — 시험할 장이 있다", False, "이슈 장이 없다")
        return
    iid, bid = items[0]["id"], items[0]["blocks"][0]["id"]
    c.post(f"/api/studio/items/{iid}/free", json={"on": True})

    def add_one(text: str, oid: str) -> dict:
        """캔버스에서 개체를 하나 더해 저장하고, 그 개체를 돌려준다(화면은 scope 를 보내지 않는다)."""
        stt = c.get(f"/api/studio/{mid}").json()["state"]
        it = next(x for x in stt["items"] if x["id"] == iid)
        objs = [dict(o) for o in it["free"]["objects"]]
        objs.append({"id": oid, "type": "text", "x": 96, "y": 940, "w": 1700, "h": 100, "text": text,
                     "label": "", "link": None, "style": {"size": 28}})
        j = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": it["free"]["rev"]}).json()
        return next(x for x in j["free"]["objects"] if x["id"] == oid)

    o = add_one("냉각수 라인 보온 미施工 구간 확인", "s1")
    check("15-4 — 더한 개체는 갈래가 「미정」으로 남는다(기본값 없음 — 화면이 안 보내도 서버가 표시)",
          o.get("scope") == "미정", repr(o.get("scope")))
    stt = c.get(f"/api/studio/{mid}").json()["state"]
    check("15-4 — 안 고른 개체 수를 제출 전에 알린다(막지 않는다)",
          stt["meeting"]["unchosen"] >= 1 and c.post(f"/api/studio/{mid}/submit").json().get("ok"),
          repr(stt["meeting"]["unchosen"]))

    r = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s1", "scope": "아무거나"})
    check("15-4 — 모르는 갈래는 거절하고 네 갈래를 알려 준다",
          r.status_code == 400 and "새 이슈로" in r.json()["err"], r.text[:140])

    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s1", "scope": "자료만"}).json()
    o1 = next(x for x in j["free"]["objects"] if x["id"] == "s1")
    with SessionLocal() as s:
        ev = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
    check("15-4 — 「이 자료만」: 이슈 기록에 「개체추가」 한 줄만(사실은 안 바뀐다)",
          o1["scope"] == "자료만" and ev.kind == "개체추가" and "자료에 개체 추가" in ev.after,
          f'{o1["scope"]} / {ev.kind} / {ev.after[:20]}')
    check("15-4 — 갈래를 고르면 안 고른 수에서 빠진다",
          j["free"]["unchosen"] == 0, repr(j["free"]["unchosen"]))
    r = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s1", "scope": "진행"})
    check("15-4 — 한 번 고른 개체를 다시 보내지 않는다(같은 글이 두 번 덧붙는 것을 막는다)",
          r.status_code == 400 and "이미" in r.json()["err"], r.text[:140])

    add_one("보온 시공 요청 공문 발송", "s2")
    with SessionLocal() as s:
        row = co.week_row(s, bid, wk)
        before = ((row.note if row else "") or "")
    c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s2", "scope": "진행"})
    with SessionLocal() as s:
        note = (co.week_row(s, bid, wk).note or "")
    check("15-4 — 「이번 주 진행」: 이슈의 이번 주 한 줄에 덧붙인다(앞 글을 지우지 않는다)",
          "보온 시공 요청 공문 발송" in note and (not before.strip() or before.strip() in note), repr(note[:60]))

    add_one("노즐 고착도 함께 의심됨", "s3")
    r = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s3", "scope": "사실"})
    check("15-4 — 「이슈 사실」은 어느 칸인지 골라야 한다", r.status_code == 400 and "사실 칸" in r.json()["err"], r.text[:140])
    with SessionLocal() as s:
        cause_before = (s.get(m.Block, bid).cause_text or "")
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s3", "scope": "사실", "field": "cause"}).json()
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        ev = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
    check("15-4 — 「이슈 사실」: 그 칸에 **덧붙이고**(덮지 않는다) 「사실변경」으로 남는다(케이스 A4)",
          cause_before in b.cause_text and b.cause_text.endswith("노즐 고착도 함께 의심됨") and ev.kind == "사실변경",
          f'{b.cause_text[-30:]} / {ev.kind}')

    add_one("배전반 접지 저항 초과 — 다른 문제", "s4")
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "s4", "scope": "새이슈"}).json()
    nid = j.get("new_block") or ""
    o4 = next(x for x in j["free"]["objects"] if x["id"] == "s4")
    with SessionLocal() as s:
        nb = s.get(m.Block, nid) if nid else None
        parent = s.get(m.Block, bid)
        link = s.get(m.BlockLink, {"from_block_id": bid, "to_block_id": nid, "relation": "파생"}) if nid else None
        tags_p = {(t.kind, t.target_id) for t in s.scalars(select(m.BlockTag).where(m.BlockTag.block_id == bid)) if not t.dismissed}
        tags_n = {(t.kind, t.target_id) for t in s.scalars(select(m.BlockTag).where(m.BlockTag.block_id == nid))} if nid else set()
    check("15-4 — 「새 이슈로」: 새 ID 로 떼어내고 원래 이슈는 그대로 열려 있다",
          nb is not None and nb.title.startswith("배전반") and nb.status == "신규"
          and parent.status != "종결" and bid not in (nid,), repr(nid))
    check("15-4 — 「새 이슈로」: 「파생」으로 이어 두고 기준정보 태그를 물려받는다(원칙 5)",
          link is not None and tags_p <= tags_n, f'{link is not None} / {sorted(tags_p)} ⊄ {sorted(tags_n)}')
    check("15-4 — 「새 이슈로」: 개체는 새 이슈와 연결된다(값은 그 이슈에서 읽는다 — 15-5)",
          o4.get("scope_block") == nid and o4["scope"] == "새이슈"
          and (o4.get("link") or {}).get("block") == nid and o4["state"] == "same",
          f'{o4.get("scope_block")} / {o4.get("link")} / {o4.get("state")}')
    with SessionLocal() as s:
        evp = [e.kind for e in s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc()).limit(1))]
        evn = [e.kind for e in s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == nid).order_by(m.BlockEvent.id))] if nid else []
    check("15-4 — 「새 이슈로」: 양쪽 이슈 기록에 「파생」이 남는다", evp[:1] == ["파생"] and "파생" in evn, f'{evp[:1]} / {evn}')

    stt = c.get(f"/api/studio/{mid}").json()["state"]
    check("15-4 — 초안 개체(이슈에서 온 것)는 고를 것이 없다 — 갈래를 묻지 않는다",
          all(not x.get("scope") for it2 in stt["items"] if not it2["ro"]
              for x in it2["free"]["objects"] if (x.get("link") or {}).get("field") in ("title", "line")),
          "초안 개체에 scope 가 붙었다")


def t_free_merge(c) -> None:
    """결정 ⑦ 15-5 파생·합치기 — 다른 이슈 값 읽기·양쪽 칩·사례 카드 파생 목록·합치기(ID 는 남는다)."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import carry_over as co
    from app.services import derive
    from app.services import issues as iss
    from app.services import knowledge as kn

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    st0 = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in st0.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-5 — 시험할 장이 있다", False, "이슈 장이 없다")
        return
    iid, bid = items[0]["id"], items[0]["blocks"][0]["id"]
    c.post(f"/api/studio/items/{iid}/free", json={"on": True})

    def add_one(text: str, oid: str) -> dict:
        stt = c.get(f"/api/studio/{mid}").json()["state"]
        it = next(x for x in stt["items"] if x["id"] == iid)
        objs = [dict(o) for o in it["free"]["objects"]]
        objs.append({"id": oid, "type": "text", "x": 96, "y": 900, "w": 1700, "h": 100, "text": text,
                     "label": "", "link": None, "style": {"size": 28}})
        j = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": it["free"]["rev"]}).json()
        return next(x for x in j["free"]["objects"] if x["id"] == oid)

    add_one("윤활유 차압 상승 — 다른 계통", "m1")
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pick", "oid": "m1", "scope": "새이슈"}).json()
    nid = j.get("new_block") or ""
    check("15-5 — 떼어낸 이슈가 생기고 개체가 그 이슈를 가리킨다", bool(nid) and nid != bid, repr(nid))

    with SessionLocal() as s:                      # **떼어낸 이슈**의 사실만 고친다
        iss.save_field(s, s.get(m.Block, nid), "body", "윤활유 차압 0.8bar — 필터 막힘 의심")
        s.commit()
    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it_now = next(x for x in stt["items"] if x["id"] == iid)
    o = next(x for x in it_now["free"]["objects"] if x["id"] == "m1")
    check("15-5 — 다른 이슈에 건 연결은 **그 이슈** 값으로 잰다(이 장의 이슈가 아니다)",
          o["other_block"] == nid and o["state"] == "stale" and o["issue_text"].startswith("윤활유 차압 0.8"),
          f'{o.get("other_block")} / {o["state"]} / {o["issue_text"][:16]}')
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "pull", "oid": "m1"}).json()
    o = next(x for x in j["free"]["objects"] if x["id"] == "m1")
    check("15-5 — 「다시 가져오기」는 떼어낸 이슈에서 읽어 온다",
          o["text"].startswith("윤활유 차압 0.8") and o["state"] == "same", repr(o["text"][:20]))

    objs = [dict(x) for x in j["free"]["objects"]]
    for x in objs:
        if x["id"] == "m1":
            x["text"] = "윤활유 차압 상승 — 필터 교체 예정"
    rev = j["free"]["rev"]
    c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": rev})
    c.post(f"/api/studio/items/{iid}/link", json={"op": "apply", "oid": "m1"})
    with SessionLocal() as s:
        nb, pb = s.get(m.Block, nid), s.get(m.Block, bid)
        ev = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == nid).order_by(m.BlockEvent.id.desc())).first()
    check("15-5 — 「이슈에도 반영」은 **떼어낸 이슈**의 사실을 바꾼다(원래 이슈는 그대로)",
          nb.body == "윤활유 차압 상승 — 필터 교체 예정" and ev.kind == "사실변경"
          and not (pb.body or "").endswith("필터 교체 예정"), f'{nb.body} / {ev.kind}')

    with SessionLocal() as s:
        cp, cn = derive.chips(s, bid), derive.chips(s, nid)
    check("15-5 — 양쪽에 칩이 걸린다(원래 → 파생 / 파생 ← 나온 곳)",
          any(x["id"] == nid and x["rel"] == "to" for x in cp) and any(x["id"] == bid and x["rel"] == "from" for x in cn),
          f'{[(x["id"], x["rel"]) for x in cp]} / {[(x["id"], x["rel"]) for x in cn]}')
    page = c.get(f"/issues?id={nid}").text
    check("15-5 — 이슈 화면에 「…에서 나옴」 칩이 보인다", bid in page and "에서 나옴" in page, "칩 없음")

    with SessionLocal() as s:                      # 사례 카드 — 파생 목록
        card = s.scalars(select(m.CaseCard)).first()
        if card is not None:
            s.add(m.BlockLink(from_block_id=card.block_id, to_block_id=nid, relation=derive.DERIVED))
            s.commit()
            kids = kn.case_view(s, card)["derived"]
            check("15-5 — 사례 카드에 파생 이슈 목록이 실린다(종결은 따로 간다)",
                  any(x["id"] == nid for x in kids), repr(kids))
        else:
            check("15-5 — 사례 카드에 파생 이슈 목록이 실린다", False, "사례 카드가 없어 확인하지 못했다")

    with SessionLocal() as s:                      # 관계 없는 두 이슈는 합치지 않는다
        other = s.scalars(select(m.Block).where(m.Block.id.not_in([bid, nid]), m.Block.block_type.in_(("issue", "problem")))).first()
        why = derive.can_merge(s, nid, other.id) if other is not None else "파생"
    check("15-5 — 「파생」으로 이어진 이슈끼리만 합친다", "파생" in why, repr(why))

    with SessionLocal() as s:
        line0 = (co.week_row(s, bid, wk).note if co.week_row(s, bid, wk) else "") or ""
        co.update_line(s, s.get(m.Block, nid), wk, "필터 발주 완료")
        check("15-5 — 떼어낸 이슈의 이번 주 한 줄은 비어 있다(「…에서 떼어냄」 표시를 넣지 않는다)",
              "떼어냄" not in line0, repr(line0[:30]))
        s.commit()
    r = c.post(f"/issues/{nid}/merge", data={"into": bid}, follow_redirects=False)
    with SessionLocal() as s:
        pb = s.get(m.Block, bid)
        into = derive.merged_into(s, nid)
        line = (co.week_row(s, bid, wk).note or "")
        evp = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
    check("15-5 — 합치기: 「합쳐짐」으로 남기고 현상을 덧붙인다(덮지 않는다)",
          r.status_code == 303 and into == bid and "필터 교체 예정" in (pb.body or "") and evp.kind == "합치기",
          f'{r.status_code} / {into} / {evp and evp.kind}')
    check("15-5 — 합치기: 이번 주 한 줄도 이어 붙인다(앞 글을 지우지 않는다)",
          "필터 발주 완료" in line and (not line0.strip() or line0.strip() in line), repr(line[:40]))
    rows = c.get("/issues").text
    stt = c.get(f"/api/studio/{mid}").json()["state"]
    cands = {b["id"] for g in stt["candidates"] for b in g["blocks"]}
    check("15-5 — 합쳐진 이슈는 원장·후보에서 빠진다",
          nid not in cands and f'id={nid}"' not in rows, f'후보에 {nid in cands}')
    check("15-5 — ID 는 지우지 않는다 — 이슈 화면은 그대로 열리고 어디로 합쳐졌는지 알려 준다",
          c.get(f"/issues?id={nid}").status_code == 200 and "로 합쳐졌습니다" in c.get(f"/issues?id={nid}").text)
    r2 = c.post(f"/issues/{nid}/merge", data={"into": bid}, follow_redirects=False)
    check("15-5 — 이미 합쳐진 이슈는 다시 합치지 않는다",
          "err=" in (r2.headers.get("location") or ""), repr(r2.headers.get("location"))[:120])

    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it_now = next(x for x in stt["items"] if x["id"] == iid)
    o = next(x for x in it_now["free"]["objects"] if x["id"] == "m1")
    r3 = c.post(f"/api/studio/items/{iid}/link", json={"op": "apply", "oid": "m1"})
    check("15-5 — 합쳐진 이슈를 가리키는 개체는 사실을 반영하지 않고, 남는 이슈를 알려 준다",
          o.get("merged_block") == bid and r3.status_code == 400 and bid in r3.json()["err"],
          f'{o.get("merged_block")} / {r3.text[:90]}')
    j = c.post(f"/api/studio/items/{iid}/link", json={"op": "relink", "oid": "m1", "field": "body"}).json()
    o = next(x for x in j["free"]["objects"] if x["id"] == "m1")
    check("15-5 — 연결을 남는 이슈로 옮길 수 있다",
          (o.get("link") or {}).get("block") == bid and not o.get("other_block"), repr(o.get("link")))


def t_free_adopt(c) -> None:
    """결정 ⑦ 15-6 — 「사실로 채택」·이슈 「흐름」(주차 × 단계)·기획 홈 「이번 주 바뀐 이슈」."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import events as ev
    from app.services import issues as iss

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    st0 = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in st0.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-6 — 시험할 장이 있다", False, "이슈 장이 없다")
        return
    iid, bid = items[0]["id"], items[0]["blocks"][0]["id"]
    c.post(f"/api/studio/items/{iid}", json={"field": "form", "value": "detail"})
    c.post(f"/api/studio/items/{iid}/free", json={"on": True})
    with SessionLocal() as s:
        iss.save_field(s, s.get(m.Block, bid), "action_text", "분사밸브 발주 — 다음 주 입고 예정")
        s.commit()
    c.post(f"/api/studio/items/{iid}/link", json={"op": "pull", "oid": _field_oid(c, mid, iid, "act")})

    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it_now = next(x for x in stt["items"] if x["id"] == iid)
    objs = [dict(x) for x in it_now["free"]["objects"]]
    for x in objs:                                  # 회의용으로 줄여 쓰기 — 자료에만 남는다(케이스 A2)
        if (x.get("link") or {}).get("field") == "act":
            x["text"] = "분사밸브 발주 완료"
    c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": it_now["free"]["rev"]})

    with SessionLocal() as s:
        wait = ev.pending(s, bid)
        b = s.get(m.Block, bid)
    check("15-6 — 자료에서만 고친 것이 「사실로 채택」 대기로 잡힌다(사실은 아직 그대로)",
          any(x["field"] == "action_text" and x["deck_text"] == "분사밸브 발주 완료" for x in wait)
          and b.action_text.startswith("분사밸브 발주 —"), f'{[(x["field"], x["deck_text"]) for x in wait]} / {b.action_text}')
    check("15-6 — 대기 줄은 이슈 값과 자료 값을 나란히 보여 준다",
          all({"issue_text", "deck_text", "label", "where"} <= set(x) for x in wait), repr(wait[:1]))

    page = c.get(f"/issues?id={bid}").text
    check("15-6 — 이슈 화면에 「사실로 채택」 버튼이 보인다", "사실로 채택" in page and "채택 기다림" in page)

    one = next(x for x in wait if x["field"] == "action_text")
    r = c.post(f"/issues/{bid}/adopt", data={"event_id": one["id"]}, follow_redirects=False)
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        last = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id.desc())).first()
        wait2 = ev.pending(s, bid)
    check("15-6 — 채택하면 이슈 사실이 바뀌고 「사실변경」으로 남는다",
          r.status_code == 303 and b.action_text == "분사밸브 발주 완료" and last.kind == "사실변경",
          f'{r.status_code} / {b.action_text} / {last.kind}')
    check("15-6 — 채택한 것은 대기에서 빠진다(표에 표시를 쓰지 않고 값으로 본다)",
          not any(x["field"] == "action_text" for x in wait2), repr([x["field"] for x in wait2]))
    r2 = c.post(f"/issues/{bid}/adopt", data={"event_id": one["id"]}, follow_redirects=False)
    check("15-6 — 같은 것을 두 번 채택하지 않는다",
          "err=" in (r2.headers.get("location") or ""), repr(r2.headers.get("location"))[:120])
    r3 = c.post(f"/issues/{bid}/adopt", data={"event_id": 999999}, follow_redirects=False)
    check("15-6 — 없는 기록은 거절한다", "err=" in (r3.headers.get("location") or ""))

    with SessionLocal() as s:
        fl = ev.flow(s, bid)
    weeks_seen = [x["week"] for x in fl]
    stages = {st["stage"] for x in fl for st in x["stages"]}
    kinds = {row["kind"] for x in fl for st in x["stages"] for row in st["rows"]}
    check("15-6 — 흐름은 주차 × 단계로 묶인다", bool(weeks_seen) and weeks_seen == sorted(weeks_seen)
          and stages <= set(ev.STAGE_ORDER), f'{weeks_seen} / {stages}')
    check("15-6 — 흐름에 한 줄·회의 기록·사실 변경이 함께 들어간다",
          {"사실변경"} <= kinds and ("한 줄" in kinds or "회의" in kinds), repr(kinds))
    check("15-6 — 사실이 바뀐 줄만 굵게 표시한다(fact)",
          all(row["fact"] == (row["kind"] == "사실변경") for x in fl for st in x["stages"] for row in st["rows"]))

    with SessionLocal() as s:
        rows = ev.changed_this_week(s, wk)
    mine = next((x for x in rows if x["id"] == bid), None)
    check("15-6 — 기획 홈 「이번 주 바뀐 이슈」 — 이슈마다 무엇이 몇 건인지",
          mine is not None and mine["fact"] >= 1 and mine["deck"] >= 1 and {"split", "wait", "title"} <= set(mine),
          repr(mine))
    home = c.get("/home", params={"role": "p"}).text
    check("15-6 — 기획 홈에 묶음이 보인다", "이번 주 바뀐 이슈" in home and bid in home)


def t_free_ppt(c) -> None:
    """결정 ⑦ 15-8 — PPT 는 자유 편집 장을 개체 좌표 그대로 그린다 · 넘침 어림(맑은 고딕)."""
    import io as _io

    from pptx import Presentation
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import freeform as ff

    # ── 넘침 어림 ──
    big = {"id": "x1", "type": "text", "x": 96, "y": 96, "w": 600, "h": 80,
           "text": "분사밸브 노즐 마모로 추정되며 자매선 SN2510 에서도 같은 증상이 있었습니다. 다음 주 부하시험에서 다시 확인합니다.",
           "style": {"size": 40}}
    small = dict(big, id="x2", text="노즐 마모 추정")
    over = ff.overflowing([big, small])
    check("15-8 — 상자를 넘칠 글을 서버도 어림해 알린다(PPT 는 넘친 글을 잘라 버린다 — 케이스 E3)",
          over == ["x1"], repr(over))
    three = "가" + chr(10) + "나" + chr(10) + "다"
    check("15-8 — 줄바꿈도 줄로 센다",
          ff.est_lines(three, 600, 40) == 3 and ff.est_lines("가나다", 600, 40) == 1,
          f"{ff.est_lines(three, 600, 40)}")

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    st0 = c.get(f"/api/studio/{mid}").json().get("state", {}) if mid else {}
    items = [it for it in st0.get("items", []) if it["kind"] == "single" and not it["ro"]]
    if not items:
        check("15-8 — 시험할 장이 있다", False, "이슈 장이 없다")
        return
    iid = items[0]["id"]
    c.post(f"/api/studio/items/{iid}/free", json={"on": True})
    stt = c.get(f"/api/studio/{mid}").json()["state"]
    it = next(x for x in stt["items"] if x["id"] == iid)
    objs = [dict(o) for o in it["free"]["objects"]]
    objs[0] = dict(objs[0], x=240, y=600, w=1200, h=160, text="자유 편집 자리 확인용", style={"size": 44, "bold": True, "tone": "decide", "align": "center"})
    j = c.post(f"/api/studio/items/{iid}/objects", json={"objects": objs, "rev": it["free"]["rev"]}).json()
    check("15-8 — 개체를 옮겨 두었다", j["ok"] and j["free"]["objects"][0]["x"] == 240, r_text(j))

    # PPT 는 **제출·발행판**을 그린다(회의에서 본 그대로) — 꾸민 자리가 판에도 담기는지 함께 본다
    c.post(f"/api/studio/{mid}/submit")
    r = c.get(f"/export/meeting/{mid}/pptx")
    prs = Presentation(_io.BytesIO(r.content))
    hit = None
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame and "자유 편집 자리 확인용" in sh.text_frame.text:
                hit = sh
    check("15-8 — PPT 에 자유 편집 장이 그대로 나온다(제출판에도 꾸민 자리가 담긴다)",
          hit is not None, "개체 글을 찾지 못했다")
    if hit is not None:
        from pptx.util import Inches
        left_in, top_in = hit.left / Inches(1), hit.top / Inches(1)
        want_l, want_t = 240 / 1920 * 13.333, 600 / 1080 * 7.5
        run = hit.text_frame.paragraphs[0].runs[0]
        check("15-8 — 개체 자리가 캔버스와 같다(1920×1080 → 13.333in × 7.5in)",
              abs(left_in - want_l) < 0.05 and abs(top_in - want_t) < 0.05, f"{left_in:.2f}/{want_l:.2f} · {top_in:.2f}/{want_t:.2f}")
        check("15-8 — 글자 크기는 px ÷ 2 = pt, 굵게·색도 따라간다",
              abs(run.font.size.pt - 22) < 0.6 and run.font.bold and run.font.name == "맑은 고딕",
              f"{run.font.size.pt} / {run.font.bold} / {run.font.name}")
    c.post(f"/api/studio/items/{iid}/free", json={"on": False})


def r_text(j) -> str:
    return str(j)[:160]


from pathlib import Path as _P  # noqa: E402 — 잠금 검사가 쓴다


def _smoke_tables() -> set:
    from app.db import Base
    return set(Base.metadata.tables)


def _hostname() -> str:
    import socket
    return socket.gethostname()


def t_edit_lock(c) -> None:
    """결정 ⑦ 15-7 — 자료 하나는 한 명씩 편집(브라우저 표·10분 무입력 해제·놓기).

    M17 S3(결정 ⑩, docs/10 발견 2) — 잠금은 **표가 아니라 NAS 잠금 파일**이다. 화면 계약(409·「다른 곳에서
    편집 중」·10분)은 그대로이고, 아래 검사는 그 계약을 파일 잠금으로 다시 확인한다.
    """
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import locks as lk

    wk = "2026-W43"
    with SessionLocal() as s:
        dmt = s.scalars(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept")).first()
        mid = dmt.id if dmt else 0
    if not mid:
        check("15-7 — 시험할 자료가 있다", False, "부서 회의자료가 없다")
        return
    A, B = {"X-Editor": "pc-a"}, {"X-Editor": "pc-b"}

    j = c.post(f"/api/studio/{mid}/claim", headers=A).json()
    check("15-7 — 편집 화면을 열면 내가 잡는다", j["ok"] and j["lock"]["held"] and j["lock"]["mine"], repr(j.get("lock")))
    j2 = c.get(f"/api/studio/{mid}", headers=B).json()
    check("15-7 — 다른 사람에게는 「남이 편집 중」으로 보인다(표는 알려 주지 않는다)",
          j2["lock"]["held"] and not j2["lock"]["mine"] and "token" not in j2["lock"], repr(j2.get("lock")))

    r = c.post(f"/api/studio/{mid}/reorder", headers=B, json={"ids": []})
    check("15-7 — 남이 편집 중이면 쓰기를 거절한다(409, 무엇을 기다리면 되는지 알려 준다)",
          r.status_code == 409 and "다른 곳에서 편집 중" in r.json()["err"] and "분" in r.json()["err"], r.text[:160])
    r = c.post(f"/api/studio/{mid}/claim", headers=B)
    check("15-7 — 남의 편집을 빼앗지 않는다", not r.json()["lock"]["mine"], repr(r.json()["lock"]))

    ids = [x["id"] for x in c.get(f"/api/studio/{mid}").json()["state"]["items"] if x["id"]]
    r = c.post(f"/api/studio/{mid}/reorder", headers=A, json={"ids": ids})     # 그대로 둔 순서 — 언제나 되는 쓰기
    check("15-7 — 잡은 사람은 그대로 쓴다", r.status_code == 200 and r.json()["ok"], r.text[:120])

    r = c.post(f"/api/studio/{mid}/reorder", json={"ids": ids})
    check("15-7 — 표가 없는 요청은 막지 않는다(옛 화면·점검 도구)", r.status_code == 200 and r.json()["ok"], r.text[:120])

    lkp = lk.path(mid)
    check("15-7 S3 — 잠금은 DB 표가 아니라 잠금 파일이다(자료 ID 가 이름, 내용은 표·시각)",
          lkp.exists() and lkp.name == f"meeting-{mid}.lock"
          and not hasattr(m, "EditLock") and "edit_lock" not in _smoke_tables(), str(lkp))
    body = lkp.read_text(encoding="utf-8")
    check("15-7 S3 — 잠금 파일에 사람 이름·PC 이름·IP 를 적지 않는다(최소수집)",
          body.count("\t") == 1 and body.split("\t")[0] == "pc-a"
          and not any(x in body for x in (_hostname(), "\\\\", "127.0.0.1")), body[:80])

    old_at = datetime.now() - timedelta(minutes=11)      # 10분 무입력 — 적힌 시각과 파일 시각을 함께 돌린다
    lkp.write_text(lk._body("pc-a", old_at), encoding="utf-8")
    os.utime(lkp, (old_at.timestamp(), old_at.timestamp()))
    j = c.post(f"/api/studio/{mid}/claim", headers=B).json()
    check("15-7 — 10분 동안 입력이 없으면 다음 사람이 가져간다(창을 그냥 닫아도 잠기지 않는다)",
          j["lock"]["held"] and j["lock"]["mine"], repr(j["lock"]))
    r = c.post(f"/api/studio/{mid}/reorder", headers=A, json={"ids": ids})
    check("15-7 — 이제는 먼저 쓰던 사람이 기다린다", r.status_code == 409, r.text[:120])

    c.post(f"/api/studio/{mid}/release", headers=B)
    gone = not lkp.exists()
    j = c.post(f"/api/studio/{mid}/claim", headers=A).json()
    check("15-7 — 창을 닫으면 바로 놓는다(잠금 파일이 사라진다)", gone and j["lock"]["mine"], f"{gone} / {j['lock']}")
    c.post(f"/api/studio/{mid}/release", headers=B)
    still = lk._read(lkp)
    check("15-7 — 남의 편집을 대신 놓지는 못한다", still is not None and still[0] == "pc-a",
          repr(still and still[0]))
    c.post(f"/api/studio/{mid}/release", headers=A)
    check("15-7 S3 — 주인 없는 잠금 파일은 서버 시작 때 정리된다(창을 그냥 닫은 파일이 쌓이지 않게)",
          lk.claim(None, mid, "pc-c")["mine"] and lk.sweep(stale_sec=0) >= 1 and not lkp.exists())
    check("15-7 S3 — 잠금 폴더가 보이지 않으면(NAS 끊김) 막지 않는다(입력이 죽는 쪽이 더 나쁘다)",
          not lk._state(None, "pc-a")["held"] and not lk._create(_P("/없는폴더_x/y.lock"), "pc-a"))
    empty = lkp.parent / "meeting-9991.lock"
    empty.write_text("", encoding="utf-8")               # O_EXCL 로 만든 뒤 내용을 못 쓴 찌꺼기
    junk = lkp.parent / "meeting-9991.lock.tmp"
    junk.write_text("x", encoding="utf-8")
    check("15-7 S3 — 표가 없는 빈 잠금 파일은 잠금이 아니다(아무도 풀 수 없는 10분 잠금이 되지 않게)",
          not lk.state(None, 9991, "pc-a")["held"] and lk.claim(None, 9991, "pc-a")["mine"])
    lk.release(None, 9991, "pc-a")
    lk.sweep(stale_sec=0)
    check("15-7 S3 — 반쯤 쓴 잠금 찌꺼기(.lock.tmp)도 정리한다", not junk.exists() and not empty.exists())
    # 낡은 잠금을 두 사람이 동시에 가져가려 하면 **한쪽만** 이긴다(지우고 만들면 둘 다 잡은 것처럼 보였다)
    import threading as _th
    lkp.write_text(lk._body("pc-old", old_at), encoding="utf-8")
    os.utime(lkp, (old_at.timestamp(), old_at.timestamp()))
    gate, won = _th.Barrier(2), []
    def _race(tok):
        gate.wait()
        if lk.claim(None, mid, tok)["mine"]:
            won.append(tok)
    ths = [_th.Thread(target=_race, args=(f"pc-{x}",)) for x in ("r1", "r2")]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    holder = lk._read(lkp)
    check("15-7 S3 — 낡은 잠금을 둘이 동시에 가져가면 한쪽만 이긴다(고유 이름으로 옮겨 가른다)",
          len(won) == 1 and holder is not None and holder[0] == won[0], f"{won} / {holder}")
    lk._drop(lkp)

    with SessionLocal() as s:                     # 표가 사라졌어도 자료는 그대로 읽힌다(계약 확인)
        check("15-7 S3 — 잠금 표를 없애도 회의자료는 그대로다", s.get(m.Meeting, mid) is not None)


def _field_oid(c, mid, iid, field) -> str:
    st = c.get(f"/api/studio/{mid}").json()["state"]
    it = next(x for x in st["items"] if x["id"] == iid)
    return next(x["id"] for x in it["free"]["objects"] if (x.get("link") or {}).get("field") == field)


def _cause_oid(c, mid, iid) -> str:
    st = c.get(f"/api/studio/{mid}").json()["state"]
    it = next(x for x in st["items"] if x["id"] == iid)
    return next(x["id"] for x in it["free"]["objects"] if (x.get("link") or {}).get("field") == "cause")


def _line_oid(c, mid, iid) -> str:
    st = c.get(f"/api/studio/{mid}").json()["state"]
    it = next(x for x in st["items"] if x["id"] == iid)
    return next((x["id"] for x in it["free"]["objects"] if (x.get("link") or {}).get("field") == "line"),
                it["free"]["objects"][0]["id"])


def t_base(c) -> None:
    """앱 공통 — 표 생성·화면 탭·기준정보 시드·글꼴. 뒤 묶음들이 이 데이터를 쓴다(tests/test_01_base.py)."""
    from sqlalchemy import inspect

    from app.db import engine
    from app.services import weeks
    if True:
        tables = set(inspect(engine).get_table_names())
        missing = EXPECTED_TABLES - tables
        check(f"create_all — docs/03 테이블 {len(EXPECTED_TABLES)}개 생성", not missing, f"누락 {sorted(missing)}")

        r = c.get("/healthz")
        check("/healthz 200 + ok", r.status_code == 200 and r.json().get("ok") is True, r.text[:200])

        r = c.get("/hub")
        check("시드 전 장비 허브 — 기준정보 없음 안내", r.status_code == 200 and "seed_masters.py" in r.text)

        t_seed_and_alias()          # ← 여기서부터 기준정보가 들어 있다

        wk = weeks.current().id
        r = c.get("/write", follow_redirects=False)
        check("M13 — 옛 /write → 가져오기(메모)", r.status_code == 307
              and r.headers["location"] == "/import?entry=memo", r.headers.get("location", ""))

        pages = {
            "가져오기": "/import",
            "회의": "/meetings",
            "지식창고": "/knowledge",
            "장비 허브": "/hub",
            "장비 허브(장비)": "/hub/equipment/EQ-SN2511-GE-02",
        }
        for name, url in pages.items():
            r = c.get(url)
            body = r.text
            ok = (r.status_code == 200 and ">가져오기<" in body and ">지표<" in body and ">회의<" in body and "메모 넣기(옛)" not in body
                  and "지식창고" in body and "장비 허브" in body and 'aria-current="page"' in body)
            check(f"화면 {name} {url} — 탭 4개·현재 탭 표시", ok, f"status {r.status_code}")

        r = c.get("/meeting/2026-42")
        check("잘못된 주차 → 404 + 고치는 법 안내(옛 회의 주소)", r.status_code == 404 and "2026-W42" in r.text, r.text[:200])
        r = c.get(f"/meeting/{wk}", follow_redirects=False)
        check("M12 — 옛 「회의 · 팀 보고서」 주소 → 그 주 공유회 보기", r.status_code == 307 and r.headers["location"].startswith("/meetings/"), r.headers.get("location", ""))
        r = c.get("/static/css/tokens.css")
        check("tokens.css 서빙", r.status_code == 200 and "--accent" in r.text)

        # 로컬 글꼴 — fonts.css 가 가리키는 woff2 가 전부 있어야 사내망에서도 시안 글꼴로 보인다
        import re
        r = c.get("/static/css/fonts.css")
        urls = re.findall(r'url\("\.\./fonts/([^"]+)"\)', r.text)
        missing = [u for u in urls if c.get(f"/static/fonts/{u}").status_code != 200]
        check(f"로컬 글꼴 {len(urls)}개 서빙", r.status_code == 200 and len(urls) == 5 and not missing, f"없음 {missing}")
        check("base.html 이 fonts.css 를 불러온다", "css/fonts.css" in c.get("/knowledge").text)
        check("외부 글꼴 CDN 미사용", "fonts.googleapis.com" not in c.get("/knowledge").text)



def t_save_and_extract(c) -> None:
    """작성 화면 재배치(2026-10-21) — 「저장하고 AI 정리」 한 번에."""
    from app.db import SessionLocal
    from app.services import writing as w
    wk = "2026-W45"
    memo_text = (Path(__file__).parent / "data" / "samples" / "memo_W42_dept3.txt").read_text(encoding="utf-8")
    r = c.post(f"/write/{wk}/D6/memo", data={"raw_text": memo_text, "then": "extract"})
    with SessionLocal() as s:
        sec6 = w.get_section(s, wk, "D6")
        n6 = len(w.section_blocks(s, sec6)) if sec6 else 0
        mid = w.latest_memos(s, sec6)[0].id if sec6 else ""
    check("「저장하고 AI 정리」 한 번에 메모 저장 + 블록 생성 + 그 메모를 연 채로", "메모를 저장했습니다" in r.text
          and "AI 정리 완료" in r.text and n6 >= 3 and f'data-memo="{mid}"' in r.text, str(n6))


def t_unregistered(c) -> None:
    """기준정보에 없는 장비·호선·부위 — 미등록으로 두기·태그 빼기·마커 설명만·미등록 목록·다시 연결 (2026-10-21)."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import masters as ms
    from app.services import photos as ph
    from app.services import writing as w
    wk, dept = "2026-W46", "D7"
    memo_text = (Path(__file__).parent / "data" / "samples" / "memo_W42_dept3.txt").read_text(encoding="utf-8")
    c.post(f"/write/{wk}/{dept}/memo", data={"raw_text": memo_text, "then": "extract"})
    with SessionLocal() as s:
        sec = w.get_section(s, wk, dept)
        blk = next(b for b in w.section_blocks(s, sec) if b.block_type == "problem")
        for t in w.block_tags(s, blk.id):                 # 이 시험과 무관한 확인 대기는 먼저 정리
            if w.tag_needs_check(t):
                t.confirmed = True
        unk = m.BlockTag(block_id=blk.id, kind="installed_equipment", raw_text="Sterntube", confidence=0.9, confirmed=False)
        sysx = m.BlockTag(block_id=blk.id, kind="system", raw_text="선미관 계통", confidence=0.9, confirmed=False)
        bad = m.BlockTag(block_id=blk.id, kind="hull", raw_text="2696", confidence=0.5, confirmed=False)
        s.add_all([unk, sysx, bad])
        s.commit()
        unk_id, sys_id, bad_id, blk_id = unk.id, sysx.id, bad.id, blk.id
        left = sum(1 for t in w.block_tags(s, blk_id) if w.tag_needs_check(t))
        sys_opts = w.link_options(s, sysx)
    check("미연결 장비·시스템·호선 → 확인할 태그로 남음", left == 3, repr(left))
    check("시스템 태그도 연결 후보가 나온다", len(sys_opts) > 0)
    r = c.get(f"/issues?id={blk_id}")
    check("M12 이슈 원장 매핑 칸 — 미등록으로 두기·빼기 버튼", f'/tags/{unk_id}/unregistered' in r.text and f'/tags/{bad_id}/dismiss' in r.text)
    r = c.post(f"/tags/{unk_id}/unregistered")
    c.post(f"/tags/{sys_id}/unregistered")
    r2 = c.post(f"/tags/{bad_id}/dismiss")
    with SessionLocal() as s:
        sec = w.get_section(s, wk, dept)
        left = sum(1 for t in w.block_tags(s, blk_id) if w.tag_needs_check(t))
        shown = [t.raw_text for t in w.block_tags(s, blk_id)]
    check("미등록으로 두기 → 확인할 태그에서 빠짐·회색 「미등록」 표시", not left and "미등록으로 두었습니다" in r.text and "unreg-l" in r.text, repr(left))
    check("태그 빼기 → 화면·목록에서 사라짐", "2696" not in shown and "뺐습니다" in r2.text, repr(shown))
    c.post(f"/write/{wk}/{dept}/memo/{w.latest_memos(SessionLocal(), w.get_section(SessionLocal(), wk, dept))[0].id}/extract")
    with SessionLocal() as s:
        rows = {t.raw_text: (t.confirmed, t.target_id, t.dismissed) for t in s.scalars(select(m.BlockTag).where(m.BlockTag.block_id == blk_id))}
    check("다시 정리해도 미등록 유지·뺀 태그는 되살아나지 않음", rows.get("Sterntube") == (True, None, False) and rows.get("2696") == (True, None, True),
          repr({k: v for k, v in rows.items() if k in ("Sterntube", "2696")}))
    # 마커 부위 — 목록에 없으면 설명만 적어도 통과
    with SessionLocal() as s:
        ann = m.Annotation(photo_id=s.scalars(select(m.Photo.id)).first(), block_id=blk_id, shapes_json="[]")
        s.add(ann)
        s.flush()
        s.add_all([m.Marker(annotation_id=ann.id, no=1, x=10, y=10, label="선미관 씰 손상", component_id=None),
                   m.Marker(annotation_id=ann.id, no=2, x=20, y=20, label="  ", component_id=None)])
        s.commit()
        miss = ph.markers_missing_part(s, blk_id)
    check("마커 — 부위 없이 설명만 있으면 통과, 둘 다 비면 남음", miss == 1, str(miss))
    with SessionLocal() as s:
        s.query(m.Marker).filter(m.Marker.label.like(" %")).delete(synchronize_session=False)
        s.commit()
        sec = w.get_section(s, wk, dept)
        left_all = sum(1 for t in w.block_tags(s, blk_id) if w.tag_needs_check(t)) + ph.markers_missing_part(s, blk_id)
    check("미등록·설명만 마커로 확인할 것(태그·마커) 0", left_all == 0, repr(left_all))
    # 미등록 목록 · 다시 연결
    r = c.get("/hub")
    with SessionLocal() as s:
        lst = ms.unregistered(s)
    check("장비 허브 — 기준정보에 없는 표기 목록", any(g["text"] == "Sterntube" and g["kind"] == "installed_equipment" for g in lst)
          and 'id="unreg"' in r.text and "Sterntube" in r.text, repr([(g["kind"], g["text"]) for g in lst]))
    with SessionLocal() as s:
        eq = s.scalars(select(m.InstalledEquipment).order_by(m.InstalledEquipment.id)).first()
        s.add(m.Alias(text="Sterntube", target_kind="installed_equipment", target_id=eq.id, scope_hull_id=None, source="seed"))
        s.commit()
        eq_id = eq.id
    r = c.post("/hub/relink")
    with SessionLocal() as s:
        t = s.get(m.BlockTag, unk_id)
    check("기준정보·별칭에 넣은 뒤 「다시 이어 보기」 → 미등록 태그가 연결됨", t.target_id == eq_id and "1건을 기준정보에 이었습니다" in r.text,
          repr(t.target_id))
    with SessionLocal() as s:
        sec = w.get_section(s, wk, dept)
        from datetime import datetime
        sec.status, sec.confirmed_at = "확정", datetime.now()
        s.commit()
    r = c.post(f"/tags/{sys_id}/dismiss")
    check("확정 섹션이어도 태그(매핑)는 고침 — M11 사실 잠금 풀림", "확정 후에는 고칠 수 없습니다" not in r.text and r.status_code == 200)


def t_dashboard_report(c) -> None:
    """블록이 보고서에서 조용히 빠지지 않게 — 지표 없는 대시보드 (2026-10-21, 사용자 D1 사례)."""
    import json as _json

    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import writing as w
    llm = _offline_llm()
    prompt = (Path(__file__).parent / "app" / "llm" / "prompts" / "extract_blocks.md").read_text(encoding="utf-8")
    check("추출 프롬프트에 규칙 문단이 남아 있음(근거·없는 내용 금지·대시보드 기준)",
          "메모에 없는 내용은 만들지 않는다" in prompt and "근거를 단다" in prompt and "dashboard 는 metrics" in prompt
          and "carried_block_ref" in prompt and prompt.index("규칙") < prompt.index("출력 형식"))
    wk, dept = "2026-W47", "D1"
    memo = "Sterntube 금속이물질 발견   SN2402,2510\n안전사고 예방 캠페인 실시 10/6~10/30\n"
    c.post(f"/write/{wk}/{dept}/memo", data={"raw_text": memo})
    with SessionLocal() as s:
        memo_id = w.latest_memos(s, w.get_section(s, wk, dept))[0].id

    def fake(task, system, user, timeout):     # 사용자 사례: 일정 줄을 지표 없는 대시보드로 분류한 응답
        return _json.dumps({"blocks": [
            {"block_type": "problem", "title": "Sterntube 금속이물질 발견", "body": "SN2402, SN2510 Sterntube 금속이물질", "status": "신규",
             "tags": [], "evidence": [{"line": 1, "quote": "Sterntube 금속이물질 발견"}]},
            {"block_type": "dashboard", "title": "안전사고 예방 캠페인 일정", "body": "캠페인 10/6~10/30", "metrics": [],
             "tags": [], "evidence": [{"line": 2, "quote": "안전사고 예방 캠페인 실시 10/6~10/30"}]}], "questions": []},
            ensure_ascii=False), "fake"
    llm.PROVIDERS["fake"] = fake
    saved = list(llm.settings.LLM_CHAIN)
    llm.settings.LLM_CHAIN[:] = ["fake"]
    try:
        r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/extract")
    finally:
        llm.settings.LLM_CHAIN[:] = saved
        llm.PROVIDERS.pop("fake")
    with SessionLocal() as s:
        types = sorted(b.block_type for b in w.section_blocks(s, w.get_section(s, wk, dept)))
    check("지표 없는 대시보드(AI) → 공유정보로 저장·알림", types == ["problem", "share"] and "지표 없는 대시보드 1개 → 공유정보" in r.text,
          repr(types))
    r = c.get(f"/metrics/{dept}")
    check("F16 — 지표는 블록 없이 지표 화면에서(대시보드 블록을 만들 필요 없음)", r.status_code == 200 and "+ 지표 추가" in r.text and "지표 칸 만들기" not in r.text)


def _offline_llm():
    """공급자 키를 비워 sola·upstage·openai 가 「미설정」으로 바로 넘어가게 한다(네트워크 없음).

    단계 2-b: 전환 지점(`modules/llm_client`)은 호출할 때마다 `config.settings.llm_keys()` 를 읽으므로
    환경변수를 비우면 된다 — 빈 환경변수는 「일부러 비운 것」으로 존중된다(`config.settings.value`).
    """
    from modules import llm_client as llm
    for k in ("LLM_SOLAR_API_URL", "LLM_SOLAR_API_KEY", "LLM_UPSTAGE_API_KEY", "LLM_OPENAI_API_KEY"):
        os.environ[k] = ""
    return llm


def t_llm() -> None:
    import json as _json

    from app.db import SessionLocal
    from app.models import LlmCallLog
    llm = _offline_llm()
    schema = _json.loads((Path(__file__).parent / "schema" / "extraction.schema.json").read_text(encoding="utf-8"))
    check("시험 체인 = SOLA → Upstage → OpenAI → Mock(환경 주입)", llm.settings.LLM_CHAIN == ["sola", "upstage", "openai", "mock"],
          repr(llm.settings.LLM_CHAIN))
    check("결정④ — 앱 기본 체인 = sola,openai (Mock·Upstage 없음)", llm.settings.LLM_CHAIN_DEFAULT == "sola,openai")
    with SessionLocal() as s:
        r = llm.complete_json("extract_blocks", "sys", "user", schema, session=s, chain=["sola", "openai"])
        check("결정④ — 기본 체인 둘 다 실패(키 없음) → 결과 없음 + 공급자별 사유 2개", not r.ok and len(r.errors) == 2
              and "SOLA" in r.errors[0] and "OpenAI" in r.errors[1], repr(r.errors))
    with SessionLocal() as s:
        r = llm.complete_json("extract_blocks", "sys", "user", schema, session=s)
        check("3단 모두 미설정 → Mock 으로 폴백 + 실패 사유 3개 누적",
              r.ok and r.provider == "mock" and len(r.errors) == 3 and all("미설정" in e for e in r.errors), repr(r.errors))
        calls = {"n": 0}

        def bad(task, system, user, timeout):
            calls["n"] += 1
            return '<think>생각</think>{"blocks": "아님", "questions": []}', "bad-model"
        llm.PROVIDERS["bad"] = bad
        r = llm.complete_json("extract_blocks", "sys", "user", schema, session=s, chain=["bad", "mock"])
        check("스키마 불일치 → 같은 공급자 2회 후 다음 공급자", r.provider == "mock" and calls["n"] == 2
              and "스키마 불일치" in r.errors[0], repr(r.errors))
        r = llm.complete_json("extract_blocks", "sys", "user", schema, session=s, chain=["bad"])
        check("전부 실패 → data 없음 + 사유", not r.ok and r.errors)
        llm.PROVIDERS.pop("bad")
        # 사내 Gemma 실측 형태: blocks[0] = 키 이름 배열, questions 없음 → 오류를 알려 준 재시도에서 바로잡으면 통과
        seen_users: list[str] = []
        good = _json.loads((Path(__file__).parent / "data" / "samples" / "mock_extraction.json").read_text(encoding="utf-8"))

        def gemma(task, system, user, timeout):
            seen_users.append(user)
            if len(seen_users) == 1:
                return '{"blocks": [["block_type", "type_confidence", "title"], {"block_type": "share"}]}', "gemma"
            return _json.dumps(good, ensure_ascii=False), "gemma"
        llm.PROVIDERS["gemma"] = gemma
        r = llm.complete_json("extract_blocks", "sys", "user", schema, session=s, chain=["gemma", "mock"])
        llm.PROVIDERS.pop("gemma")
        check("스키마 불일치 재시도 — 무엇이 틀렸는지 알려 주고 같은 공급자로 통과",
              r.provider == "gemma" and len(seen_users) == 2 and "blocks/0:" in seen_users[1] and "questions" in seen_users[1]
              and "[앞 응답 오류]" not in seen_users[0], repr(seen_users[-1][-160:]))
        prompt = (Path(__file__).parent / "app" / "llm" / "prompts" / "extract_blocks.md").read_text(encoding="utf-8")
        ex_json = _json.loads(prompt[prompt.index("출력:") + 3:])
        try:
            llm.jsonschema.validate(ex_json, schema)
            ex_ok = True
        except llm.jsonschema.ValidationError:
            ex_ok = False
        check("프롬프트 예시가 실제 값이 든 객체이고 스키마를 통과", ex_ok and isinstance(ex_json["blocks"][0], dict))
        check("think 태그·코드펜스 제거 후 파싱",
              llm.parse_json_text('<think>x</think>```json\n{"a": 1}\n```') == {"a": 1})
        s.flush()
        logs = s.query(LlmCallLog).all()
        check("호출 로그가 남는다(본문 컬럼 없음)", len(logs) >= 6 and not hasattr(LlmCallLog, "prompt"), str(len(logs)))
        s.rollback()


def t_write_flow(c) -> None:
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import extract as ex
    from app.services import writing as w
    llm = _offline_llm()

    wk, dept = "2026-W42", "D3"
    memo_text = (Path(__file__).parent / "data" / "samples" / "memo_W42_dept3.txt").read_text(encoding="utf-8")
    memo_text_with_trailing = memo_text + "   \n"          # 원문 그대로 남는지 — 끝 공백까지
    r = c.post(f"/write/{wk}/{dept}/memo", data={"raw_text": "   "}, follow_redirects=False)
    check("빈 메모 → 저장 안 함 + 안내", r.status_code == 303 and "err=" in r.headers["location"])
    r = c.post(f"/write/{wk}/{dept}/memo", data={"raw_text": memo_text_with_trailing})
    check("메모 저장 → 작성 화면", r.status_code == 200 and "MEMO-" in r.text and "AI 정리" in r.text)
    with SessionLocal() as s:
        memo = s.scalars(select(m.Memo)).first()
        check("메모 원문 불변(끝 공백 포함)", memo.raw_text == memo_text_with_trailing)
        memo_id = memo.id

    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/extract")
    body = r.text
    check("AI 정리(3단 → Mock) → 메모 화면에 「이 메모에서 나온 이슈」 4개(카드는 고를 때만)", r.status_code == 200
          and body.count('class="chip-link"') == 4 and body.count('class="block"') == 0
          and "AI 정리 완료 — Mock" in body and "사내 SOLA: 미설정" in body, f"status {r.status_code}")
    r = c.get(f"/write/{wk}/{dept}?block=ISS-2026-0001", follow_redirects=False)
    check("M13 — 옛 작성 주소 ?block=이슈 → 이슈 원장", r.status_code == 307 and r.headers["location"] == "/issues?id=ISS-2026-0001", r.headers.get("location", ""))
    body = c.get("/issues?id=ISS-2026-0001").text
    check("M12 — 이슈 원장에 근거·별칭 연결 표시(매핑 칸)", "근거 · 메모" in body and "← DG2" in body and 'id="attach"' in body)
    with SessionLocal() as s:
        qs_ = w.questions(s, [s.get(m.Block, "PRB-2026-0001")]).get("PRB-2026-0001", [])
    check("빈 칸 질문 — 문제점 원인 1개", len(qs_) == 1 and "원인이 확인됐나요" in qs_[0].text, repr([q.text for q in qs_]))

    with SessionLocal() as s:
        sec = w.get_section(s, wk, dept)
        blocks = w.section_blocks(s, sec)
        ids = [b.id for b in blocks]
        check("블록 ID 규칙 ISS/PRB/SHR/DSH-2026-NNNN", ids == ["ISS-2026-0001", "PRB-2026-0001",
              "SHR-2026-0001", "DSH-2026-0001"], repr(ids))
        tags = {(t.kind, t.raw_text): t.target_id for t in w.block_tags(s, "ISS-2026-0001")}
        check("태그 ID 는 별칭 사전으로 확정 (DG2 → EQ-SN2511-GE-02)", tags.get(("installed_equipment", "DG2")) == "EQ-SN2511-GE-02")
        spans = s.scalars(select(m.SourceSpan).where(m.SourceSpan.block_id == "ISS-2026-0001",
                                                     m.SourceSpan.field == "block")).all()
        check("source_span 위치가 원문과 일치", spans and memo_text_with_trailing[spans[0].start:spans[0].end] == spans[0].quote)
        from app.services import metrics as mt
        dash = s.get(m.Block, "DSH-2026-0001")
        got = {d.name: (mt.value_row(s, d.id, wk).value, d.unit) for d in mt.defs(s, dept)}
        check("대시보드 지표 → metric_def·metric_value (본문 아님)", got == {"시운전 항목 완료율": (74, "%"),
              "신규 펀치": (18, "건"), "미결 펀치": (41, "건")} and "74" not in dash.body, repr(got))
        n_tags = sum(1 for b in blocks for t in w.block_tags(s, b.id) if w.tag_needs_check(t))
        check("확인할 태그 3개(이슈 원장 매핑 칸에서 연결·확인)", n_tags == 3, str(n_tags))

        # 근거 검증 — quote 가 메모에 없으면 그 블록을 버린다
        lines = ex.memo_lines(memo_text)
        check("근거 검증 — 줄 범위·글자 그대로", ex._ev_ok({"line": 1, "quote": "DG2 배기온도"}, lines)
              and not ex._ev_ok({"line": 1, "quote": "없는 문장"}, lines) and not ex._ev_ok({"line": 99, "quote": "DG2"}, lines))

    r = c.post(f"/write/{wk}/{dept}/confirm", follow_redirects=False)
    check("M12 — 섹션 확정 동작 없음", r.status_code in (404, 405), str(r.status_code))

    # 사람 수정 → ai_field_log → 다시 정리해도 유지
    r = c.post("/blocks/ISS-2026-0001/edit", data={"block_type": "issue", "title": "DG2 배기온도 편차 (사람 수정)",
                                                    "status": "진행", "body": "사람이 쓴 본문"})
    with SessionLocal() as s:
        log = s.scalars(select(m.AiFieldLog).where(m.AiFieldLog.block_id == "ISS-2026-0001",
                                                   m.AiFieldLog.field == "title", m.AiFieldLog.human_value.is_not(None))).first()
        check("사람 수정 → ai_field_log(AI 값, 사람 값)", log is not None and log.ai_value == "SN2511 발전기 No.2 배기온도 편차"
              and log.human_value == "DG2 배기온도 편차 (사람 수정)")
    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/extract")
    with SessionLocal() as s:
        b = s.get(m.Block, "ISS-2026-0001")
        check("다시 정리 — 사람 값 보존·새 블록 없음", b.title == "DG2 배기온도 편차 (사람 수정)" and b.body == "사람이 쓴 본문"
              and len(w.section_blocks(s, w.get_section(s, wk, dept))) == 4 and "사람이 고친 값 2칸 유지" in r.text, b.title)

    # 원문 수정 — 새 판으로 저장(옛 판 불변), 자동 재정리는 같은 블록을 이어받는다
    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/revise", data={"raw_text": memo_text_with_trailing})
    check("원문 수정 — 바뀐 내용 없으면 거부", "바뀐 내용이 없습니다" in r.text)
    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/revise", data={"raw_text": "  "})
    check("원문 수정 — 빈 내용 거부", "고친 원문이 비어 있습니다" in r.text)
    rev1_text = memo_text.replace("정비업체 일정 조율중", "정비업체 일정 조율 중, 금요일 확정") + "- 냉각수 압력 정상\n"
    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/revise", data={"raw_text": rev1_text})
    with SessionLocal() as s:
        old = s.get(m.Memo, memo_id)
        rev1 = s.scalars(select(m.Memo).where(m.Memo.revises_id == memo_id)).first()
        sec = w.get_section(s, wk, dept)
        check("원문 수정 → 새 판(revises_id 연결)·옛 판 원문 불변", rev1 is not None and rev1.raw_text == rev1_text
              and old.raw_text == memo_text_with_trailing)
        b = s.get(m.Block, "ISS-2026-0001")
        n_blocks = len(w.section_blocks(s, sec))
        sp = s.scalars(select(m.SourceSpan).where(m.SourceSpan.block_id == "ISS-2026-0001", m.SourceSpan.field == "block")).first()
        check("수정본 자동 재정리 — 새 블록 없이 같은 ID 갱신·사람 값 유지",
              n_blocks == 4 and b.title == "DG2 배기온도 편차 (사람 수정)" and "새 블록 0" in r.text and "갱신 4" in r.text
              and "원문을 고쳤습니다" in r.text, f"{n_blocks} {b.title}")
        check("근거가 새 판 원문 위치를 가리킴", sp is not None and sp.memo_id == rev1.id and rev1_text[sp.start:sp.end] == sp.quote)
        check("화면 — 최신 판만·수정본 표시·이전 판 보기·새 메모 추가 구분",
              f'<span class="id">{rev1.id}</span>' in r.text and f"수정본 ← {memo_id}" in r.text and "이전 판 보기 (1)" in r.text
              and "메모 붙여넣기" in r.text and "원문 수정" in r.text and f'href="?memo={memo_id}#memo"' not in r.text)
        rev1_id = rev1.id
    r = c.post(f"/write/{wk}/{dept}/memo/{memo_id}/revise", data={"raw_text": rev1_text + "x"})
    check("옛 판은 고칠 수 없음 — 최신 판으로 안내", f"이미 {rev1_id} 로 고쳐졌습니다" in r.text)
    rev2_text = rev1_text.replace("- 선급 검사 일정 변경 : 2511 조타기 검사 10/21 → 10/23", "- 선급 일정은 추후 공지")
    r = c.post(f"/write/{wk}/{dept}/memo/{rev1_id}/revise", data={"raw_text": rev2_text})
    with SessionLocal() as s:
        check("줄을 바꿔 대응 블록이 없으면 지우지 않고 「그대로 둠」",
              "이전 판에서 나온 블록 1개는 그대로 둠(SHR-2026-0001)" in r.text and s.get(m.Block, "SHR-2026-0001") is not None
              and len(w.section_blocks(s, w.get_section(s, wk, dept))) == 4, r.text[:0])
    # 기존 DB 보강 — revises_id 열이 없던 DB 도 init 때 열이 생긴다
    import sqlite3
    import tempfile

    from sqlalchemy import create_engine

    from app.db import _add_missing_columns
    with tempfile.TemporaryDirectory() as td:
        dbf = Path(td) / "old.db"
        con = sqlite3.connect(dbf)
        con.execute("CREATE TABLE memo (id VARCHAR(24) PRIMARY KEY, section_id INTEGER, author_id INTEGER, raw_text TEXT, created_at DATETIME)")
        con.execute("CREATE TABLE photo_link (photo_id VARCHAR(16), block_id VARCHAR(24), role VARCHAR(8), order_no INTEGER)")
        con.execute("INSERT INTO photo_link VALUES ('PH-1', 'ISS-1', 'main', 0)")
        con.execute("CREATE TABLE block_tag (id INTEGER PRIMARY KEY, block_id VARCHAR(24), kind VARCHAR(32), target_id VARCHAR(48), raw_text VARCHAR(256), confidence FLOAT, confirmed BOOLEAN, confirmed_by INTEGER)")
        con.commit()
        con.close()
        eng = create_engine(f"sqlite:///{dbf}")
        _add_missing_columns(eng)
        _add_missing_columns(eng)                       # 두 번 불러도 문제없음
        with eng.connect() as conn:
            cols = [r_[1] for r_ in conn.exec_driver_sql("PRAGMA table_info(memo)")]
            pcols = [r_[1] for r_ in conn.exec_driver_sql("PRAGMA table_info(photo_link)")]
            prow = conn.exec_driver_sql("SELECT caption, note FROM photo_link").fetchone()
            tcols = [r_[1] for r_ in conn.exec_driver_sql("PRAGMA table_info(block_tag)")]
        eng.dispose()
        check("기존 DB 보강 — memo.revises_id 열 추가(비파괴·반복 안전)", "revises_id" in cols, repr(cols))
        check("기존 DB 보강 — photo_link.caption·note 열(기존 행은 빈 값)", {"caption", "note"} <= set(pcols)
              and tuple(prow) == ("", ""), repr(pcols))
        check("기존 DB 보강 — block_tag.dismissed 열", "dismissed" in tcols, repr(tcols))
    with tempfile.TemporaryDirectory() as td:
        dbf = Path(td) / "old_hull.db"
        con = sqlite3.connect(dbf)
        con.execute("CREATE TABLE hull (id VARCHAR(16) PRIMARY KEY, ship_type_id VARCHAR(32), owner_id VARCHAR(32), "
                    "sister_group_id VARCHAR(32), stage VARCHAR(32), delivery_date DATE)")
        con.execute("INSERT INTO hull (id, stage) VALUES ('SN2511', '시운전')")
        con.commit()
        con.close()
        eng = create_engine(f"sqlite:///{dbf}")
        _add_missing_columns(eng)
        with eng.connect() as conn:
            hcols = [r_[1] for r_ in conn.exec_driver_sql("PRAGMA table_info(hull)")]
            hrow = conn.exec_driver_sql("SELECT id, stage, source FROM hull").fetchone()
        eng.dispose()
        check("기존 DB 보강 — hull.title·dock·ship_class·source 열(기존 호선 유지)",
              {"title", "dock", "ship_class", "source"} <= set(hcols) and tuple(hrow) == ("SN2511", "시운전", None), repr(hcols))

    # 작성 화면 재배치(2026-10-21) — 메모 목록·메모 하나 열기·저장하고 AI 정리
    import io

    from sqlalchemy import func

    with SessionLocal() as s:
        cur_memo = w.latest_memos(s, w.get_section(s, wk, dept))[0].id
    r = c.get(f"/import?memo={cur_memo}")
    check("M13 가져오기 — 메모 하나: 원문 근거 줄·AI 다시 정리·원문 수정, 왼쪽 메모 목록",
          'class="memo-lines"' in r.text and 'id="L1"' in r.text and "AI 다시 정리" in r.text and "원문 수정" in r.text and f'?memo={cur_memo}' in r.text)
    check("M13 가져오기 — 메모에서 나온 이슈는 이슈 원장, 대시보드는 지표 화면 링크",
          'href="/issues?id=ISS-2026-0001"' in r.text and f'href="/metrics/{dept}"' in r.text)
    r = c.post("/blocks/SHR-2026-0001/edit", data={"block_type": "share", "title": "SN2511 조타기 선급 검사 10/21 → 10/23", "body": ""},
               follow_redirects=False)
    check("M12 — 블록 저장 뒤 이슈 원장의 그 이슈로", r.headers.get("location", "").startswith("/issues?id=SHR-2026-0001"), r.headers.get("location", ""))
    r = c.get(f"/write/{wk}/{dept}?memo=new")
    check("M13 — 옛 ?memo=new → 가져오기 메모 입구(저장하고 AI 정리 / 저장만)",
          "저장하고 AI 정리" in r.text and "저장만" in r.text and 'class="memo-lines"' not in r.text)
    with SessionLocal() as s:
        latest_id = w.latest_memos(s, w.get_section(s, wk, dept))[0].id
    r = c.get(f"/write/{wk}/{dept}?memo={memo_id}")
    check("재배치 — 옛 판 ID 로 열어도 최신 판이 열림", f'data-memo="{latest_id}"' in r.text and latest_id != memo_id)
    # 표 붙이기 — 이슈·문제점 블록
    from app.services import tables as tb_
    p1 = tb_.parse_paste("실린더\t배기온도\t편차\n1\t352\t-4\n\n3\t394\t+38\n")
    p2 = tb_.parse_paste("| 항목 | 값 |\n|---|---|\n| 압력 | 3.2 |")
    p3 = tb_.parse_paste("\n".join("\t".join(str(c_) for c_ in range(10)) for _ in range(25)))
    check("표 붙여넣기 파싱 — 탭·마크다운·크기 제한(20×8)",
          p1.rows == [["실린더", "배기온도", "편차"], ["1", "352", "-4"], ["3", "394", "+38"]]
          and p2.rows == [["항목", "값"], ["압력", "3.2"]]
          and (len(p3.rows), len(p3.rows[0]), p3.cut_rows, p3.cut_cols) == (20, 8, 5, 2), repr(p2.rows))
    tsv = "실린더\t배기온도(℃)\t편차\n1\t352\t-4\n3\t394\t+38"
    r = c.post("/blocks/PRB-2026-0001/tables", data={"title": "실린더 배기온도", "text": tsv})
    check("표 저장 → 카드에 표로 표시", "표를 붙였습니다 (2행 × 3열)" in r.text and "<th>배기온도(℃)</th>" in r.text
          and "<td>+38</td>" in r.text)
    r = c.post("/blocks/PRB-2026-0001/tables", data={"title": "", "text": "한 줄뿐"})
    check("표 — 두 줄 미만이면 거부", "표로 읽을 내용이 없습니다" in r.text)
    r = c.post("/blocks/DSH-2026-0001/tables", data={"title": "x", "text": tsv})
    check("표 — 대시보드 블록에는 거부(지표 표 안내)", "이슈·문제점 블록에만" in r.text)
    with SessionLocal() as s:
        tid = s.scalars(select(m.BlockTable).where(m.BlockTable.block_id == "PRB-2026-0001")).first().id
    r = c.get("/issues?id=PRB-2026-0001")
    check("M12 — 이슈 원장에 표가 보이고 고치기·추가 칸", "<td>+38</td>" in r.text and "표 고치기" in r.text and "표 추가" in r.text)
    r = c.post(f"/blocks/PRB-2026-0001/tables/{tid}/update", data={"title": "실린더 배기온도(수정)", "text": tsv + "\n4\t360\t+4"})
    check("표 고치기", "표를 고쳤습니다" in r.text and "<td>360</td>" in r.text and "실린더 배기온도(수정)" in r.text)
    r = c.post(f"/blocks/PRB-2026-0001/tables/{tid}/delete")
    with SessionLocal() as s:
        left_t = s.scalar(select(func.count()).select_from(m.BlockTable))
    check("표 지우기", "표를 지웠습니다" in r.text and left_t == 0, str(left_t))

    # 빈 칸 답 · 태그 확인 · 연결 → 확정
    r = c.post("/blocks/PRB-2026-0001/answer", data={"field": "cause", "value": "조사 중"})
    with SessionLocal() as s:
        sec = w.get_section(s, wk, dept)
        pending = [t for b in w.section_blocks(s, sec) for t in w.block_tags(s, b.id) if w.tag_needs_check(t)]
        pending_ids = [t.id for t in pending]
    for tid in pending_ids:
        r = c.post(f"/tags/{tid}/confirm", follow_redirects=False)
    check("M12 — 태그 확인 뒤 이슈 원장 매핑 칸으로", r.headers.get("location", "").startswith("/issues?id=") and r.headers["location"].endswith("#attach"))
    with SessionLocal() as s:          # 옛 확정 섹션(기록)이 남은 DB 를 흉내 낸다 — 이전 스크립트·사실 수정 검사가 쓴다
        sec_ = w.get_section(s, wk, dept)
        sec_.status = "확정"
        s.commit()
    r = c.post("/blocks/SHR-2026-0001/edit", data={"block_type": "share", "title": "바꿔 보기", "body": ""})
    with SessionLocal() as s:
        logged = s.scalar(select(m.AiFieldLog).where(m.AiFieldLog.block_id == "SHR-2026-0001", m.AiFieldLog.field == "title",
                                                     m.AiFieldLog.human_value == "바꿔 보기")) is not None
    check("M11 — 확정 섹션이어도 사실은 고침 + 수정 이력(ai_field_log)", "확정 후에는 고칠 수 없습니다" not in r.text and logged)
    with SessionLocal() as s:
        latest = w.latest_memos(s, w.get_section(s, wk, dept))[0].id
    r = c.post(f"/write/{wk}/{dept}/memo/{latest}/revise", data={"raw_text": "확정 뒤 고치기"})
    check("M12 — 옛 확정 섹션이어도 메모 원문은 새 판으로 고침(잠금 없음)", "확정 후에는 고칠 수 없습니다" not in r.text and "원문을 고쳤습니다" in r.text)
    r = c.post("/blocks/PRB-2026-0001/tables", data={"title": "x", "text": "a\tb\n1\t2"})
    check("M11 — 확정 섹션이어도 표 붙이기(사실) 됨", "확정 후에는 고칠 수 없습니다" not in r.text)
    r = c.get(f"/write/{wk}/D1")
    check("부서 바꾸기 — 부서 목록(확정 표시 없음)", r.status_code == 200 and "시운전1부" in r.text and "p-ok\">확정" not in r.text)

    # 사람이 대상을 고르면 별칭 사전에 추가된다 (다른 부서·새 메모로)
    c.post(f"/write/{wk}/D4/memo", data={"raw_text": "- 2511 2번 제너레이터 진동 큼"})
    with SessionLocal() as s:
        memo4 = s.scalars(select(m.Memo).order_by(m.Memo.id.desc())).first()
        sec4 = w.get_section(s, wk, "D4")
        b = m.Block(id="ISS-2026-0099", block_type="issue", title="발전기 진동", status="신규",
                    owner_department_id="D4", created_week_id=wk, origin="manual")
        s.add(b)
        s.add(m.SectionBlock(section_id=sec4.id, block_id=b.id, order_no=0))
        s.add(m.BlockTag(block_id=b.id, kind="hull", target_id="SN2511", raw_text="2511", confidence=0.9))
        t = m.BlockTag(block_id=b.id, kind="installed_equipment", raw_text="2번 제너레이터", confidence=0.4)
        s.add(t)
        s.commit()
        tid = t.id
    r = c.post(f"/tags/{tid}/link", data={"target_id": "EQ-SN2511-GE-02"})
    with SessionLocal() as s:
        a = s.scalars(select(m.Alias).where(m.Alias.text == "2번 제너레이터")).first()
        check("태그 연결 → 별칭 사전 추가(source=user, 호선 범위)", a is not None and a.source == "user"
              and a.scope_hull_id == "SN2511" and a.target_id == "EQ-SN2511-GE-02")
    from app.services import alias as alias_svc
    with SessionLocal() as s:
        check("추가된 별칭으로 다음부터 자동 연결", alias_svc.resolve(s, "2511 2번 제너레이터").target_id == "EQ-SN2511-GE-02")
    _ = llm, memo4


def t_sn() -> None:
    from sn_util import ensure_sn
    cases = {"2511": "SN2511", "S2511": "SN2511", "sn2511": "SN2511", " SN2511 ": "SN2511",
             None: "", float("nan"): "", "nan": "", "NaT": "", "None": "", "": "", "ABC": "ABC"}
    bad = {k: ensure_sn(k) for k, v in cases.items() if ensure_sn(k) != v}
    check("ensure_sn — 정상 변환 + NAN/NAT/NONE 유령 호선 차단", not bad, repr(bad))


def t_seed_and_alias() -> None:
    from sqlalchemy import func, select

    from app import models as m
    from app.db import SessionLocal
    from app.services import alias
    from app.services.seed import seed_masters

    with SessionLocal() as s:
        rep1 = seed_masters(s)
        n1 = {t.__tablename__: s.scalar(select(func.count()).select_from(t))
              for t in (m.Hull, m.InstalledEquipment, m.Alias, m.System, m.Department)}
        rep2 = seed_masters(s)      # 두 번째 실행 — 늘어나면 안 된다
        n2 = {t.__tablename__: s.scalar(select(func.count()).select_from(t))
              for t in (m.Hull, m.InstalledEquipment, m.Alias, m.System, m.Department)}
        check("시드 — 호선 8·탑재 장비 9·별칭 14·부서 8", n1 == {"hull": 8, "installed_equipment": 9,
              "alias": 14, "system": 7, "department": 8}, repr(n1))
        check("시드 — 다시 실행해도 중복 없음", n1 == n2, f"{n1} → {n2}")
        check("시드 — 경고 없음", not rep1.warnings and not rep2.warnings, repr(rep1.warnings))
        check("시드 — 호선 ID 가 전부 SN 형식",
              all(h.startswith("SN") for h in s.scalars(select(m.Hull.id))))

        eq2 = "EQ-SN2511-GE-02"
        for text in ("DG2", "D/G #2", "2번 발전기", "G/E No.2"):     # 로드맵 M1 완료 조건
            r = alias.resolve(s, text, hull_id="SN2511")
            check(f"별칭 '{text}' + 문맥 SN2511 → {eq2}", r.target_id == eq2 and r.via == "alias-hull",
                  f"{r.target_id} via {r.via}")
        r = alias.resolve(s, "2511 D/G #2")
        check("연결 표시는 입력과 같은 별칭 (← D/G #2)", r.alias_text == "D/G #2", repr(r.alias_text))
        r = alias.resolve(s, "DG2")
        check("별칭 'DG2' — 호선 문맥 없으면 미연결", not r.linked and r.hull_id is None, f"{r.target_id}")
        r = alias.resolve(s, "DG2", hull_id="SN2510")
        check("별칭 'DG2' — 다른 호선 범위 별칭은 쓰지 않는다", not r.linked, f"{r.target_id}")
        for text in ("2511 DG2", "SN2511 D/G #2", "H2511 2번 발전기", "s2511 G/E No.2"):
            r = alias.resolve(s, text)
            check(f"입력 속 호선 '{text}' → {eq2}", r.hull_id == "SN2511" and r.target_id == eq2,
                  f"{r.hull_id} {r.target_id}")
        r = alias.resolve(s, "GE2", hull_id="SN2510")
        check("패턴 GE2 + SN2510 → EQ-SN2510-GE-02", r.target_id == "EQ-SN2510-GE-02" and r.via == "pattern",
              f"{r.target_id} via {r.via}")
        r = alias.resolve(s, "씰")
        check("전역 별칭 '씰' → 부위 CP-CP-MSEAL", r.target_kind == "component" and r.target_id == "CP-CP-MSEAL")
        r = alias.resolve(s, "2599 DG2")
        check("기준정보에 없는 호선 → 호선 미확인·미연결", r.hull_id is None and not r.linked)
        r = alias.resolve(s, "eq-sn2511-ge-02")
        check("ID 를 그대로 입력 → 그 장비", r.target_id == eq2 and r.via == "id")

        # 충돌: 같은 표기가 같은 범위에서 다른 장비를 가리키면 고르지 않는다
        s.add(m.Alias(text="D/G 2", target_kind="installed_equipment", target_id="EQ-SN2511-GE-01",
                      scope_hull_id="SN2511", source="user"))
        s.flush()
        r = alias.resolve(s, "DG2", hull_id="SN2511")
        check("충돌 표기 → 미연결 + 후보 2개", r.conflict and not r.linked and len(r.candidates) == 2,
              f"{r.conflict} {r.candidates}")
        check("충돌 목록에 잡힌다", any(k == "DG2" for k, _, _ in alias.conflicts(s)))
        s.rollback()                # 시드 상태로 되돌린다


def t_masters_api(c) -> None:
    r = c.get("/api/masters/hull")
    check("API /api/masters/hull — 8행", r.status_code == 200 and len(r.json()) == 8, r.text[:120])
    r = c.get("/api/masters/installed_equipment/EQ-SN2511-GE-02")
    check("API 탑재 장비 1건", r.status_code == 200 and r.json().get("hull_id") == "SN2511")
    r = c.get("/api/masters/nope")
    check("API 없는 종류 → 404 + 가능한 값 안내", r.status_code == 404 and "hull" in r.text)
    r = c.get("/api/alias/resolve", params={"q": "2511 DG2"})
    j = r.json()
    check("API 별칭 확인 2511 DG2", r.status_code == 200 and j["linked"] and j["target_id"] == "EQ-SN2511-GE-02")
    r = c.get("/api/equipment/EQ-SN2511-GE-02/card")
    j = r.json()
    check("API 기준정보 카드 — 시스템 계층·자매선·별칭",
          j.get("system_path") == ["기관", "발전 시스템", "주발전기"]
          and j.get("sisters") == ["SN2510", "SN2511", "SN2512"] and "DG2" in j.get("aliases", []), repr(j)[:200])


def t_hub(c) -> None:
    r = c.get("/hub", params={"q": "2511 DG2"}, follow_redirects=False)
    check("장비 허브 찾기 2511 DG2 → 장비 화면으로 이동",
          r.status_code == 303 and r.headers["location"].startswith("/hub/equipment/EQ-SN2511-GE-02"),
          r.headers.get("location", ""))
    r = c.get(r.headers.get("location", "/hub"))
    body = r.text
    check("장비 화면 — 제목·연결 결과·기준정보 카드",
          r.status_code == 200 and "SN2511 발전기 No.2" in body and "별칭 사전으로 연결됨" in body
          and "기준정보" in body and "주발전기" in body and "LNG 운반선" in body, f"status {r.status_code}")
    check("장비 화면 — SN 중복 부착 없음", "SNSN" not in body)
    r = c.get("/hub", params={"q": "2599 DG2"})
    check("못 찾으면 호선·장비 미확인 표시", r.status_code == 200 and "호선 미확인" in r.text and "장비 미확인" in r.text)
    r = c.get("/hub", params={"q": ""})
    check("빈 입력 → 입력 안내", "찾을 장비 표기를 입력하세요" in r.text)
    r = c.get("/hub/equipment/EQ-NOPE")
    check("없는 장비 → 404 + 다시 찾는 법 안내", r.status_code == 404 and "현장 표기로" in r.text)


def t_carry(c) -> None:
    """M3 — W42 에 만든 이슈·문제점이 W43 섹션에 자동으로 올라오고 이력이 이어진다."""
    import json as _json

    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import carry_over as co
    from app.services import writing as w
    llm = _offline_llm()
    nxt, dept = "2026-W43", "D3"

    from app.services import studio as st_
    with SessionLocal() as s:                      # M13: 정기 회의를 볼 때(홈·이슈·회의) 이어받는다 — 두 번 불러도 중복 없어야 한다
        st_.ensure_week_meetings(s, nxt)
        st_.ensure_week_meetings(s, nxt)
        s.commit()
    with SessionLocal() as s:
        sec = w.get_section(s, nxt, dept)
        ids = [b.id for b in w.section_blocks(s, sec)] if sec else []
        check("이어받기 — 열린 이슈·문제점만 W43 으로 (공유정보·대시보드 제외)",
              ids == ["ISS-2026-0001", "PRB-2026-0001"], repr(ids))
        check("이어받기 — 같은 ID·carried_over 표시", all(x.carried_over for x in s.scalars(
            select(m.SectionBlock).where(m.SectionBlock.section_id == sec.id))))
        nb = m.Block(id="ISS-2026-0098", block_type="issue", title="이어받기 시험", status="신규", owner_department_id="D8",
                     created_week_id="2026-W42", origin="manual")
        s.add(nb)
        s.add(m.SectionBlock(section_id=w.get_section(s, "2026-W42", "D8", create=True).id, block_id=nb.id, order_no=0))
        s.flush()
        co.carry_over(s, nxt, "D8")
        check("이어받기 — 신규 → 진행 자동", s.get(m.Block, "ISS-2026-0098").status == "진행")
        s.rollback()
        hist = [(h.week_id, h.note) for h in co.history(s, "ISS-2026-0001")]
        check("이력 — W42 신규 등록 + W43 행", hist[0] == ("2026-W42", "신규 등록") and hist[-1][0] == nxt, repr(hist))
        check("이어온 항목 — 이번 주 한 줄 없음 2개(홈·이슈 원장 「한 줄 없음」)", sum(1 for b in co.carried_blocks(s, sec) if co.needs_line(s, b, nxt)) == 2)
    r = c.get("/issues", params={"dept": dept, "f": "line"})
    check("이슈 원장 「한 줄 없음」에 이어온 이슈", "PRB-2026-0001" in r.text)

    # 메모에 업데이트가 있으면 새 블록 대신 그 블록의 이번 주 한 줄로
    memo = "- 2514 카고펌프 No.3 메카니컬씰 교체 완료, 재시운전 예정"
    c.post(f"/write/{nxt}/{dept}/memo", data={"raw_text": memo})
    with SessionLocal() as s:
        memo_id = s.scalars(select(m.Memo).order_by(m.Memo.id.desc())).first().id

    def fake(task, system, user, timeout):
        assert "PRB-2026-0001" in user        # 이어온 블록 목록이 프롬프트에 들어간다
        return _json.dumps({"blocks": [{"block_type": "problem", "title": "카고펌프 씰", "body": "메카니컬씰 교체 완료, 재시운전 예정",
                                        "status": "진행", "carried_block_ref": "PRB-2026-0001", "tags": [],
                                        "evidence": [{"line": 1, "quote": "메카니컬씰 교체 완료"}]}], "questions": []}), "fake"
    llm.PROVIDERS["fake"] = fake
    saved = list(llm.settings.LLM_CHAIN)
    llm.settings.LLM_CHAIN[:] = ["fake"]
    try:
        r = c.post(f"/write/{nxt}/{dept}/memo/{memo_id}/extract")
    finally:
        llm.settings.LLM_CHAIN[:] = saved
        llm.PROVIDERS.pop("fake")
    with SessionLocal() as s:
        sec = w.get_section(s, nxt, dept)
        row = co.week_row(s, "PRB-2026-0001", nxt)
        check("메모 업데이트 매칭 — 새 블록 없이 이번 주 한 줄로", len(w.section_blocks(s, sec)) == 2
              and row is not None and "교체 완료" in row.note and "이어온 항목 업데이트 1" in r.text, row.note if row else "")

    r = c.post("/blocks/ISS-2026-0001/line", data={"text": ""}, follow_redirects=False)
    check("한 줄 빈칸 → 안내", "err=" in r.headers["location"])
    c.post("/blocks/ISS-2026-0001/line", data={"text": "밸브 입고 지연, 다음 주 교체"})
    with SessionLocal() as s:
        sec = w.get_section(s, nxt, dept)
        check("한 줄 저장 → 「한 줄 없음」에서 빠짐", not co.needs_line(s, s.get(m.Block, "ISS-2026-0001"), nxt))

    # 종결 요청 — 조치 내용 필수
    r = c.post("/blocks/PRB-2026-0001/close-request", data={"action_text": "  "})
    check("종결 요청 — 조치 내용 없으면 거부", "조치 내용을 적어야" in r.text)
    c.post("/blocks/PRB-2026-0001/close-request", data={"action_text": "메카니컬씰 교체, 누유 없음 확인"})
    with SessionLocal() as s:
        b = s.get(m.Block, "PRB-2026-0001")
        cl = s.scalars(select(m.Closure).where(m.Closure.block_id == b.id)).first()
        check("종결 요청 → 상태 종결요청 + closure(대기)", b.status == "종결요청" and cl and cl.decision == "대기"
              and cl.action_text.startswith("메카니컬씰"))

    # 이관 — ID 유지, 이력, 받는 부서 섹션으로
    r = c.post("/blocks/ISS-2026-0001/transfer", data={"to_dept": "D5"})
    with SessionLocal() as s:
        b = s.get(m.Block, "ISS-2026-0001")
        d3 = [x.id for x in w.section_blocks(s, w.get_section(s, nxt, "D3"))]
        d5 = [x.id for x in w.section_blocks(s, w.get_section(s, nxt, "D5"))]
        last = co.history(s, b.id)[-1]
        check("이관 — 담당 부서 변경·ID 그대로·섹션 이동", b.owner_department_id == "D5" and "ISS-2026-0001" in d5
              and "ISS-2026-0001" not in d3, f"{d3} {d5}")
        check("이관 — 이력에 「시운전1부 → 시운전3부 이관」", last.note == "시운전1부 → 시운전3부 이관" and last.department_id == "D5")
    r = c.post("/blocks/PRB-2026-0001/transfer", data={"to_dept": "D5"})
    with SessionLocal() as s:
        owner = s.get(m.Block, "PRB-2026-0001").owner_department_id
    check("종결 요청 중 블록 — 이관 버튼 없음 + 서버도 거부", 'action="/blocks/PRB-2026-0001/transfer"' not in r.text
          and "이관할 수 없습니다" in r.text and owner == "D3", owner)

    # 장기 미결 — 진행 상태로 N주(기본 4) 이상 업데이트 없음 → 표시만
    with SessionLocal() as s:
        b = s.get(m.Block, "ISS-2026-0099")
        b.status = "진행"
        s.flush()
        n45, n46 = co.long_open(s, b, "2026-W45"), co.long_open(s, b, "2026-W46")
        check("장기 미결 — W42 생성 → W45 아님 · W46 4주", n45 is None and n46 == 4, f"{n45} {n46}")
        s.rollback()


def t_photos(c) -> None:
    """M4 — 업로드(원본 불변·중복 방지)·주석 저장·마커·서버 합성·편집기 화면."""
    import hashlib
    import io

    from PIL import Image
    from sqlalchemy import func, select

    from config import paths as pc
    from app import models as m
    from app.db import SessionLocal
    from app.services import writing as w

    vend = Path(__file__).parent / "app" / "static" / "vendor" / "konva.min.js"
    check("Konva vendor 사본(9.3.6) — CDN 없이", vend.exists() and vend.stat().st_size > 100_000
          and "v9.3.6" in vend.read_text(encoding="utf-8", errors="ignore")[:400])

    # EXIF 방향 6(시계 90°) — 저장된 원본은 400×300, 보이는 방향은 300×400
    raw = Image.new("RGB", (400, 300), (120, 140, 150))
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    raw.save(buf, format="JPEG", exif=exif, quality=90)
    jpg = buf.getvalue()
    blk = "ISS-2026-0001"                              # W43 · 시운전3부 (열린 섹션)
    r = c.post(f"/blocks/{blk}/photos", data={"role": "main"}, files={"file": ("a.jpg", jpg, "image/jpeg")})
    check("사진 업로드 → 블록에 연결", r.status_code == 200 and "PH-00001" in r.text and "마킹 편집" in r.text, r.text[-200:] if r.status_code != 200 else "")
    c.post(f"/blocks/{blk}/photos", data={"role": "before"}, files={"file": ("same.jpg", jpg, "image/jpeg")})
    r = c.post(f"/blocks/{blk}/photos", data={"role": "main"}, files={"file": ("x.txt", b"not image", "text/plain")},
               follow_redirects=False)
    check("사진이 아닌 파일 → 거부 + 안내", "err=" in r.headers.get("location", ""))
    with SessionLocal() as s:
        photos = s.scalars(select(m.Photo)).all()
        p = photos[0]
        path = pc.get_data_dir() / p.file_path
        n_files = len(list((pc.get_data_dir() / "photos").rglob("*.jpg")))
        check("같은 사진 두 번 → photo 1행·파일 1개(sha256)", len(photos) == 1 and n_files == 1, f"{len(photos)} {n_files}")
        check("보이는 방향 크기 저장(EXIF 적용 300×400)", (p.width, p.height) == (300, 400), f"{p.width}x{p.height}")
        links = s.scalar(select(func.count()).select_from(m.PhotoLink).where(m.PhotoLink.block_id == blk))
        check("조치 전 칸에도 같은 원본 연결", links == 2, str(links))
        pid_ = p.id
    r = c.post(f"/blocks/{blk}/photos/{pid_}/role", data={"role": "main", "to_role": "after"})
    with SessionLocal() as s:
        roles_ = sorted(x.role for x in s.scalars(select(m.PhotoLink).where(m.PhotoLink.block_id == blk)))
    check("사진 칸 옮기기(사진 → 조치 후) — 원본 그대로", roles_ == ["after", "before"] and "조치 후 칸으로 옮겼습니다" in r.text, repr(roles_))
    c.post(f"/blocks/{blk}/photos/{pid_}/role", data={"role": "after", "to_role": "main"})

    # 한 이슈 여러 장 — 같은 구분 여러 장·이름·설명·순서 (2026-10-21)
    from app.services import photos as ph

    def _jpg(rgb):
        b_ = io.BytesIO()
        Image.new("RGB", (320, 240), rgb).save(b_, format="JPEG")
        return b_.getvalue()
    c.post(f"/blocks/{blk}/photos", data={"role": "before"}, files={"file": ("b2.jpg", _jpg((200, 60, 60)), "image/jpeg")})
    r = c.post(f"/blocks/{blk}/photos", data={"role": "after"}, files={"file": ("a1.jpg", _jpg((60, 200, 60)), "image/jpeg")})
    with SessionLocal() as s:
        lk_ = [(x.photo_id, x.role) for x, _ in ph.block_photos(s, blk)]
    check("같은 구분 여러 장 — 조치 전 2장이 서로 바꾸지 않음", [r_ for _, r_ in lk_].count("before") == 2 and len(lk_) == 4, repr(lk_))
    after_id = next(pid for pid, r_ in lk_ if r_ == "after")
    r = c.post(f"/blocks/{blk}/photos/{after_id}/info", data={"role": "after", "to_role": "after",
                                                              "caption": "교체 후 씰 면", "note": "4시간 운전 후 누유 없음"})
    with SessionLocal() as s:
        row_ = s.get(m.PhotoLink, (after_id, blk, "after"))
    check("사진 이름·설명 저장 → 카드 캡션", row_.caption == "교체 후 씰 면" and row_.note == "4시간 운전 후 누유 없음"
          and "교체 후 씰 면" in r.text and "4시간 운전 후 누유 없음" in r.text)
    r = c.post(f"/blocks/{blk}/photos/{pid_}/info", data={"role": "main", "to_role": "before", "caption": "", "note": ""})
    check("같은 사진이 이미 그 구분에 있으면 거부", "이미 조치 전 구분에 있습니다" in r.text)
    r = c.post(f"/blocks/{blk}/photos/{after_id}/move", data={"role": "after", "dir": "up"})
    with SessionLocal() as s:
        order_ = [(x.photo_id, x.role) for x, _ in ph.block_photos(s, blk)]
    check("사진 순서 앞으로", order_.index((after_id, "after")) == 2 and "앞으로 옮겼습니다" in r.text, repr(order_))
    r = c.get(f"/photos/{after_id}/edit?block={blk}&role=after")
    check("편집기 — 사진 정보 폼·이전/다음 사진·선택/지우기/다시 실행 도구", r.status_code == 200 and 'id="pi-cap"' in r.text
          and "교체 후 씰 면" in r.text and "사진 3/4" in r.text and "이전 사진" in r.text and "다음 사진" in r.text
          and 'data-tool="select"' in r.text and 'id="redoBtn"' in r.text and 'id="clearBtn"' in r.text
          and 'id="saveBackBtn"' in r.text and 'id="cropApply"' in r.text)
    r = c.post(f"/blocks/{blk}/photos/{after_id}/info", data={"role": "after", "to_role": "after", "caption": "교체 후 씰 면",
                                                              "note": "4시간 운전 후 누유 없음", "back": "edit"}, follow_redirects=False)
    check("편집기에서 정보 저장 → 편집기로 돌아감", r.status_code == 303 and r.headers["location"].startswith(f"/photos/{after_id}/edit"))
    r = c.get(f"/issues?id={blk}&photo={after_id}-after")
    figs = r.text.count('data-ph="')
    check("이슈 사진 — 큰 사진 1장(나머지 숨김) + 썸네일 줄, ?photo= 로 고른 사진", figs == 4 and r.text.count("data-off") == 3
          and r.text.count('class="thumb"') == 4 and f'data-ph="{after_id}-after">' in r.text, str(figs))
    _wm = ph.WORK_MAX
    ph.WORK_MAX = 200                                   # 시험 사진(400×300)도 작업용 축소본을 쓰게
    r = c.get(f"/photos/{after_id}/edit?block={blk}&role=after")
    ph.WORK_MAX = _wm
    rw = c.get(f"/photos/{after_id}/render", params={"w": 200})
    check("편집기 — 큰 사진은 줄인 작업용 사진(JPEG)을 쓰고 좌표는 원본 크기", f"/photos/{after_id}/render?w=200" in r.text
          and '"width": 320' in r.text and rw.headers["content-type"] == "image/jpeg")
    with SessionLocal() as s:
        sha_before = hashlib.sha256(path.read_bytes()).hexdigest()

    doc = {"base": {"rotate": 90, "crop": [10, 20, 200, 300], "brightness": 0.1},
           "shapes": [{"type": "arrow", "points": [10, 10, 100, 100], "color": "#d4402a", "width": 4},
                      {"type": "circle", "x": 150, "y": 150, "r": 30, "color": "#f0b400", "width": 4},
                      {"type": "rect", "x": 20, "y": 20, "w": 60, "h": 40, "color": "#2f6fd6", "width": 4},
                      {"type": "free", "points": [5, 5, 30, 40, 60, 20], "color": "#d4402a", "width": 3},
                      {"type": "text", "x": 30, "y": 300, "text": "누유 지점", "size": 24, "color": "#d4402a"},
                      {"type": "mosaic", "x": 200, "y": 300, "w": 80, "h": 60},
                      {"type": "inset", "src": [140, 140, 40, 40], "dst": [200, 10, 90, 90], "color": "#d4402a", "width": 3}],
           "markers": [{"x": 150, "y": 150, "label": "씰 하우징", "component_id": "CP-GE-INJ"},
                       {"x": 60, "y": 260, "label": "", "component_id": None}]}   # 부위·설명 둘 다 없음 → 체크에 남음
    r = c.post("/api/photos/PH-00001/annotation", params={"block": blk}, json=doc)
    j = r.json()
    check("주석 저장 — 도형 7종·마커 2·부위·설명 없는 마커 1", r.status_code == 200 and j["ok"] and j["markers"] == 2
          and j["missing_part"] == 1, repr(j))
    bad = dict(doc, shapes=[{"type": "rect", "x": 1, "y": 1, "w": 5, "h": 5, "color": "#00ff00"}])
    r = c.post("/api/photos/PH-00001/annotation", params={"block": blk}, json=bad)
    check("허용하지 않은 색 → 400 + 안내", r.status_code == 400 and "빨강·노랑·파랑" in r.json()["error"])
    with SessionLocal() as s:
        mk = s.scalars(select(m.Marker).order_by(m.Marker.no)).all()
        check("marker 행 = 번호·좌표·부위", [(x.no, x.component_id) for x in mk] == [(1, "CP-GE-INJ"), (2, None)])
        check("마커 부위 미지정 1개(이슈 원장 사진 칸에서 보임)", ph.markers_missing_part(s, blk) == 1)
        check("원본 파일 불변(주석 저장 후 sha256 동일)", hashlib.sha256(path.read_bytes()).hexdigest() == sha_before)

    r = c.get("/photos/PH-00001/render", params={"block": blk})
    out = Image.open(io.BytesIO(r.content))
    check("서버 합성 — 자르기 200×300 후 회전 90° → 300×200 PNG", r.headers["content-type"] == "image/png"
          and out.size == (300, 200), str(out.size))
    r = c.get("/photos/PH-00001/render", params={"block": blk, "w": 150})
    check("합성 축소본(w=150)", Image.open(io.BytesIO(r.content)).size[0] == 150)
    r = c.get("/photos/PH-00001/original")
    check("원본 내려받기 = 올린 바이트 그대로", r.content == jpg)
    with SessionLocal() as s:
        check("합성 후에도 원본 불변", hashlib.sha256(path.read_bytes()).hexdigest() == sha_before)

    r = c.get("/photos/PH-00001/edit", params={"block": blk})
    check("편집기 화면 — Konva·도구·주석 데이터", r.status_code == 200 and "vendor/konva.min.js" in r.text
          and "확대 인셋" in r.text and "모자이크" in r.text and '"markers"' in r.text)
    r = c.get("/photos/PH-00001/edit", params={"block": "SHR-2026-0001"})
    check("연결 안 된 블록으로 편집기 → 404", r.status_code == 404)

    c.post(f"/blocks/{blk}/photos/PH-00001/unlink", data={"role": "before"})
    with SessionLocal() as s:
        left = s.scalar(select(func.count()).select_from(m.PhotoLink).where(m.PhotoLink.block_id == blk))
        check("떼기 → 연결만 지우고 원본·photo 행은 남김", left == 3 and path.exists() and s.get(m.Photo, "PH-00001") is not None)


def t_metrics(c) -> None:
    """M5 → F16 — 지표 정의·주차 값(블록 없이)·추이·평소 범위·차이 사유·숨기기·순서·사람 값 보호."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import metrics as mt
    nxt, dept = "2026-W43", "D3"

    r = c.get(f"/metrics/{dept}", params={"week": nxt})
    check("F16 지표 화면 — 블록 없이 바로 표·6주 추이(W42 값 포함)", r.status_code == 200 and "6주 추이" in r.text
          and 'class="spark"' in r.text and "시운전 항목 완료율" in r.text and "지표 칸 만들기" not in r.text)
    with SessionLocal() as s:
        ids = {d.name: d.id for d in mt.defs(s, dept)}
    done, new, opn = ids["시운전 항목 완료율"], ids["신규 펀치"], ids["미결 펀치"]

    # 평소 범위 — 정의값(완료율 70~90) / 지난 값 평균 ± 2σ(미결 펀치)
    c.post(f"/metric-defs/{done}/update", data={"week_id": nxt, "unit": "%", "low": "70", "high": "90"})
    with SessionLocal() as s:
        for wid, v in (("2026-W38", 40), ("2026-W39", 42), ("2026-W40", 41), ("2026-W41", 43)):
            mt.set_value(s, s.get(m.MetricDef, opn), wid, v, human=True)
        s.commit()
    r = c.post(f"/metrics/{dept}/values", data={"week": nxt, f"v_{done}": "95", f"c_{done}": "시운전 막바지",
                                                f"v_{new}": "12", f"v_{opn}": "80"})
    check("지표 저장 → 바뀐 값 3개(블록 없이)", "바뀐 값 3개" in r.text)
    check("평소 범위 벗어남 표시(정의 범위·지난 값 범위 둘 다)", r.text.count("평소보다 높음") == 2, str(r.text.count("평소보다 높음")))
    body = r.text
    i0, i1 = body.index(f'data-metric="{opn}"'), body.index("</tr>", body.index(f'data-metric="{opn}"'))
    j0, j1 = body.index(f'data-metric="{done}"'), body.index("</tr>", body.index(f'data-metric="{done}"'))
    check("F16 — 이탈인데 사유가 비면 「사유를 적어주세요」, 코멘트가 있으면 없음",
          '<span class="pill p-issue needs">' in body[i0:i1] and '<span class="pill p-issue needs" hidden>' in body[j0:j1])
    check("막대 차트에 평소 범위 띠", 'fill="var(--ok-soft)"' in r.text)
    check("지표 표에 이번 주 값", f'id="v-{done}"' in r.text and 'value="95"' in r.text)
    with SessionLocal() as s:
        mv = mt.view(s, s.get(m.MetricDef, opn), nxt)
        check("6주 추이 = W38~W43 순서·값", mv.weeks[0] == "2026-W38" and mv.series == [40, 42, 41, 43, 41, 80],
              repr(mv.series))
        check("지난 값 범위 출처 표시(최근 n주, 처음 8주)", mv.range_src == "최근 5주 값" and mv.flag == "높음" and mv.needs_note
              and mt.range_weeks(s) == 8, mv.range_src)
        d = s.get(m.MetricDef, done)
        changed = mt.set_value(s, d, nxt, 50, block_id=None, human=False)
        check("F16 — 화면에서 넣은 사람 값은 AI 가 덮지 않는다(블록 없이도)", not changed and mt.value_row(s, done, nxt).value == 95)
        s.rollback()
        miss = mt.missing(s, dept, nxt)
    check("F16 — 이번 주 미입력 지표 목록(모두 넣었으면 0)", miss == [], repr(miss))
    r = c.post("/settings/metrics", data={"range_weeks": "2"}, follow_redirects=False)
    check("F16 — 평소 범위 기간 3주 미만 → 거부", "3~52" in unquote(r.headers["location"]))
    r = c.post("/settings/metrics", data={"range_weeks": "3"}, follow_redirects=False)
    with SessionLocal() as s:
        mv3 = mt.view(s, s.get(m.MetricDef, opn), nxt)
    check("F16 — 평소 범위 기간 3주로 → 최근 3주 값으로 판단", "바꿨습니다" in unquote(r.headers["location"])
          and mv3.range_src == "최근 3주 값" and mt.range_weeks(SessionLocal()) == 3, mv3.range_src)
    r = c.get("/settings")
    check("F16 — 설정 화면 평소 범위 기간 칸", 'name="range_weeks" value="3"' in r.text)
    c.post("/settings/metrics", data={"range_weeks": "8"})

    r = c.post(f"/metrics/{dept}/defs", data={"name": "신규  펀치", "unit": "건", "week": nxt}, follow_redirects=False)
    check("같은 이름 지표 추가 → 거부", "err=" in r.headers["location"])
    r = c.post(f"/metric-defs/{opn}/delete", data={"week_id": nxt}, follow_redirects=False)
    check("값이 쌓인 지표 지우기 → 거부(추이 보호)", "err=" in r.headers["location"])
    c.post(f"/metrics/{dept}/defs", data={"name": "안전 점검", "unit": "회", "week": nxt})
    with SessionLocal() as s:
        sid = next(d.id for d in mt.defs(s, dept) if d.name == "안전 점검")
    r = c.get("/home", params={"role": "d", "dept": dept})
    check("F16 — 홈(부서 편집자) 「이번 주 지표 미입력」", "이번 주 지표 미입력 1" in r.text and f"/metrics/{dept}" in r.text)
    c.post(f"/metric-defs/{sid}/move", data={"step": "-1", "week_id": nxt})
    with SessionLocal() as s:
        names = [d.name for d in mt.defs(s, dept)]
    check("F16 — 지표 순서 위로", names.index("안전 점검") == len(names) - 2, repr(names))
    c.post(f"/metric-defs/{opn}/hide", data={"hidden": "1", "week_id": nxt})
    r = c.get(f"/metrics/{dept}", params={"week": nxt})
    with SessionLocal() as s:
        kept = mt.value_row(s, opn, nxt).value
    check("F16 — 숨기기: 표에서 빠지고 값은 남음·다시 보이기", f'data-metric="{opn}"' not in r.text and "(숨김)" in r.text and kept == 80)
    c.post(f"/metric-defs/{opn}/hide", data={"hidden": "0", "week_id": nxt})
    r = c.post(f"/metric-defs/{sid}/delete", data={"week_id": nxt}, follow_redirects=False)
    check("값 없는 지표는 지울 수 있다", "msg=" in r.headers["location"])
    # 기간 표 — 행 이름 자유(1과·2과), 날짜 × 계획/실적, 차이 사유
    r = c.post(f"/metrics/{dept}/tables", data={"name": "특근 인원", "unit": "명", "start": "2026-10-19", "end": "2026-10-23",
                                                "rows": "1과\n2과, 2과\n작업조 A", "week": nxt}, follow_redirects=False)
    with SessionLocal() as s:
        t = s.scalars(select(m.MetricTable).where(m.MetricTable.department_id == dept)).first()
        tid, rows_ = t.id, __import__("json").loads(t.rows_json)
    check("F16 기간 표 — 만들기(행 이름 자유·중복 제거)", rows_ == ["1과", "2과", "작업조 A"] and "msg=" in r.headers["location"], repr(rows_))
    r = c.post(f"/metrics/{dept}/tables", data={"name": "x", "start": "2026-10-01", "end": "2026-12-31", "rows": "a", "week": nxt})
    check("F16 기간 표 — 62일 넘으면 거부", "62일까지" in r.text)
    r = c.post(f"/metric-tables/{tid}/cells", data={"week": nxt, "p_0_20261019": "3", "a_0_20261019": "5", "p_1_20261020": "2", "a_1_20261020": "2",
                                                     "n_0": "", "n_1": ""})
    with SessionLocal() as s:
        tv = mt.table_view(s, s.get(m.MetricTable, tid))
    r0, r1 = tv["rows"][0], tv["rows"][1]
    check("F16 기간 표 — 계획/실적 저장·행 합계·차이", "바뀐 칸 2개" in r.text and (r0["plan"], r0["actual"], r0["diff"]) == (3, 5, 2) and r1["diff"] == 0
          and tv["plan"] == 5 and tv["actual"] == 7, repr((r0["plan"], r0["actual"], r0["diff"])))
    check("F16 기간 표 — 차이가 있는데 사유가 비면 표시", r0["needs_note"] and not r1["needs_note"] and 'class="needs-in"' in r.text)
    c.post(f"/metric-tables/{tid}/cells", data={"week": nxt, "n_0": "선주 검사 대응 추가 투입"})
    with SessionLocal() as s:
        tv = mt.table_view(s, s.get(m.MetricTable, tid))
    check("F16 기간 표 — 사유 저장 → 표시 사라짐", tv["rows"][0]["note"] == "선주 검사 대응 추가 투입" and not tv["rows"][0]["needs_note"])
    r = c.post(f"/metric-tables/{tid}/delete", data={"week": nxt})
    check("F16 기간 표 — 값이 있으면 지우지 못하고 숨기기 안내", "숨기기를 쓰세요" in r.text)
    r = c.get("/static/js/metrics.js")
    check("즉시 갱신 스크립트 서빙(추이·기간 표 합계)", r.status_code == 200 and "sparkSvg" in r.text and "data-prow" in r.text)
    check("SVG 좌표 규칙 — 서버 막대 폭", mt.bar_svg(["W1"], [1.0]).count("<rect") == 1)


def t_meeting(c) -> None:
    """M6 → M12 — 종결 승인 → 사례 카드·보류(기획 주관자 홈)·회의 중 등록·회의록 추출(진행 화면 API)."""
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import carry_over as co
    from app.services import studio as st
    from app.services import writing as w
    _offline_llm()
    wk = "2026-W43"
    with SessionLocal() as s:
        st.ensure_week_meetings(s, wk)
        s.commit()
        share_id = st.week_meeting(s, wk, "share").id

    r = c.get("/home", params={"role": "p"})
    check("홈(기획) — 종결 요청 PRB-2026-0001 승인·보류 버튼", r.status_code == 200 and "PRB-2026-0001" in r.text and "/approve" in r.text and "보류" in r.text)

    # 승인 → 사례 카드 (원인 태그 「조사 중」 + 조치 내용)
    with SessionLocal() as s:
        cid = s.scalars(select(m.Closure.id).where(m.Closure.block_id == "PRB-2026-0001")).first()
    r = c.post(f"/closures/{cid}/approve", data={})
    with SessionLocal() as s:
        card = s.scalars(select(m.CaseCard).where(m.CaseCard.block_id == "PRB-2026-0001")).first()
        b = s.get(m.Block, "PRB-2026-0001")
        from app.services import closure as _cl
        last = _cl.latest(s, "PRB-2026-0001")
        check("종결 승인 → 사례 카드(증상·원인·조치)", card is not None and card.id == "CASE-0001"
              and card.cause_text == "조사 중" and card.action_text.startswith("메카니컬씰")
              and card.installed_equipment_id == "EQ-SN2514-CP-03", repr(card and (card.symptom_text, card.cause_text)))
        # 결정 ⑩-a — 요청 줄은 그대로 두고 승인이 **새 줄**로 쌓인다(요청=부서 파일 / 승인=공용 파일)
        check("승인 → 블록 종결·closure 승인·이력", b.status == "종결" and _cl.decision_of(s, b.id) == "승인"
              and co.history(s, b.id)[-1].note.startswith("회의 종결 승인"), repr(_cl.decision_of(s, b.id)))
        req = [x for x in _cl.rows(s, b.id) if x.decision == "대기"]
        check("S4 — 승인은 요청 줄을 고치지 않고 새 줄로 쌓인다(두 파일로 갈려도 사라지지 않는다)",
              len(_cl.rows(s, b.id)) == 2 and len(req) == 1 and req[0].id == cid
              and last.decision == "승인" and last.decided_week_id and last.id != cid,
              repr([(x.id, x.decision) for x in _cl.rows(s, b.id)]))
        check("S4 — 요청을 기다리는 목록에서는 빠진다(최신 줄만 본다)",
              all(x.block_id != "PRB-2026-0001" for x in _cl.open_requests(s))
              and _cl.pending(s, "PRB-2026-0001") is None)
    check("승인 뒤 홈으로 · 안내", "사례 카드 CASE-0001" in r.text)
    r = c.post(f"/closures/{cid}/approve", data={}, follow_redirects=False)
    check("같은 요청 두 번 승인 → 거부", "err=" in r.headers["location"])
    r = c.get("/knowledge")
    check("지식창고에 사례 카드가 나타난다", "CASE-0001" in r.text and "조사 중" in r.text and "메카니컬씰" in r.text)

    # 원인이 없으면 승인 실패 → 원인을 적으면 승인(이슈의 원인 칸도 쓴다)
    c.post("/blocks/ISS-2026-0001/close-request", data={"action_text": "연료분사밸브 교체 후 편차 해소"})
    with SessionLocal() as s:
        cid2 = s.scalars(select(m.Closure.id).where(m.Closure.block_id == "ISS-2026-0001")).first()
        s.get(m.Block, "ISS-2026-0001").cause_text = ""
        s.commit()
    r = c.post(f"/closures/{cid2}/approve", data={})
    check("원인 없으면 승인 실패 + 안내", "원인이 없어 사례 카드를 만들 수 없습니다" in r.text)
    c.post(f"/closures/{cid2}/approve", data={"cause_text": "분사밸브 노즐 막힘"})
    with SessionLocal() as s:
        card2 = s.scalars(select(m.CaseCard).where(m.CaseCard.block_id == "ISS-2026-0001")).first()
        check("적은 원인으로 승인 → 사례 카드·원인 태그", card2 is not None and card2.cause_text == "분사밸브 노즐 막힘"
              and any(t.kind == "cause" and t.raw_text == "분사밸브 노즐 막힘" for t in w.block_tags(s, "ISS-2026-0001")))

    # 보류 → 진행으로
    c.post("/blocks/ISS-2026-0099/close-request", data={"action_text": "진동 측정 재실시"})
    with SessionLocal() as s:
        cid3 = s.scalars(select(m.Closure.id).where(m.Closure.block_id == "ISS-2026-0099")).first()
    c.post(f"/closures/{cid3}/hold", data={"reason": "측정 데이터 부족"})
    with SessionLocal() as s:
        b = s.get(m.Block, "ISS-2026-0099")
        from app.services import closure as _cl2
        check("보류 → 블록 진행·closure 보류·이력 사유", b.status == "진행" and _cl2.decision_of(s, b.id) == "보류"
              and co.history(s, b.id)[-1].note == "회의 보류 — 측정 데이터 부족", repr(_cl2.decision_of(s, b.id)))

    # 회의 중 바로 등록 → 다음 주 그 부서 회의자료 후보
    r = c.post(f"/api/run/{share_id}/register", json={"title": "SN2512 발전기 No.1 기동 지연 확인", "dept_id": "D2"})
    with SessionLocal() as s:
        reg = s.scalars(select(m.Block).where(m.Block.origin == "meeting")).first()
        check("회의 중 등록 → origin=meeting 블록", r.json().get("ok") is not False and reg is not None and reg.owner_department_id == "D2"
              and reg.created_week_id == wk, r.text[:200])
        reg_id = reg.id
        st.ensure_week_meetings(s, "2026-W44")
        s.commit()
        nxt = st.week_meeting(s, "2026-W44", "dept", "D2")
        cand = {b_.id for _, bs in st.candidates(s, nxt) for b_ in bs}
    check("다음 주(W44) 시운전기술 회의자료 후보에 등장", reg_id in cand)

    # 회의록 추출 (3단 → Mock)
    minutes = (Path(__file__).parent / "data" / "samples" / "minutes_W42.txt").read_text(encoding="utf-8")
    j = c.post(f"/api/run/{share_id}/minutes", json={"raw_text": minutes}).json()
    titles = [x["title"] for x in j.get("candidates", [])]
    check("회의록 추출 → 후보 2건(Mock)", j.get("added") == 2 and "동일 모델 카고펌프 타 호선 점검" in titles
          and any(x["link"] == "ISS-2026-0001" for x in j["candidates"]), repr(j)[:200])
    j = c.post(f"/api/run/{share_id}/minutes", json={"raw_text": "전혀 다른 회의 내용"}).json()
    check("근거가 맞지 않는 후보는 버림", j.get("added") == 0 and len(j.get("dropped", [])) == 2, repr(j)[:200])
    with SessionLocal() as s:
        cands = s.scalars(select(m.MeetingCandidate).order_by(m.MeetingCandidate.id)).all()
        new_c, link_c = cands[0].id, cands[1].id
        check("후보 부서 힌트(줄임말 「3부」) → 시운전3부", cands[0].suggested_department_id == "D5")
        from app.services import departments as dp
        abbr = {"시운전3부에서": "D5", "2부가": "D4", "해운": "D6", "기술팀": "D2", "시운전기술부": "D2",
                "기획": "D1", "의장": "D7", "실증랩": "D8", "친환경 실증 Lab": "D8", "COM1": "D3",
                "시운전": None, "전": None, "기계팀": None}
        got = {k: dp.resolve(s, k) for k in abbr}
        check("부서 줄임말 연결 — 한 부서로 좁혀질 때만", got == abbr, repr({k: v for k, v in got.items() if v != abbr[k]}))
        lines_ = {"동일 모델 점검 필요. 3부에서 확인하기로.": "D5", "실증랩이 시료 채취": "D8",
                  "기술 검토 필요, 내부 일정 조율": None, "해운부와 안벽의장그룹 협의": None}
        got = {k: dp.find_in_text(s, k) for k in lines_}
        check("메모 줄에서 부서 찾기 — …부·팀·Lab 낱말만, 둘이면 안 고름", got == lines_, repr(got))
    c.post(f"/api/run/{share_id}/candidates/{link_c}/link", json={"block_id": "ISS-2026-0001"})
    c.post(f"/api/run/{share_id}/candidates/{new_c}/register", json={"title": "동일 모델 카고펌프 타 호선 점검", "dept_id": "D5"})
    with SessionLocal() as s:
        last = co.history(s, "ISS-2026-0001")[-2:]
        check("후보 연결 → 그 블록 이력에 「회의: …」", any(h.note.startswith("회의: 발전기 배기온도") for h in last), repr([h.note for h in last]))
        cs = {x.id: (x.state, x.linked_block_id) for x in s.scalars(select(m.MeetingCandidate))}
        check("후보 등록 → 새 블록·상태 등록", cs[new_c][0] == "등록" and cs[new_c][1] and cs[link_c] == ("연결", "ISS-2026-0001"))
    r = c.post(f"/api/run/{share_id}/candidates/{new_c}/drop", json={})
    check("처리한 후보 다시 처리 → 거부", r.status_code == 400 and "이미 처리한 후보" in r.json()["err"])


def t_export(c) -> None:
    """M7 → M12 — 회의자료 PPT(build_meeting): 16:9·사진 강조 장에 마킹 합성 그림·내려받기 사본·원본 사진 불변."""
    import hashlib
    import io

    from pptx import Presentation
    from sqlalchemy import select

    from config import paths as pc
    from app import models as m
    from app.db import SessionLocal

    wk = "2026-W43"
    r = c.post(f"/meetings/{wk}/adhoc", data={"kind": "review"}, follow_redirects=False)
    rid = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as s:
        pb_id = s.scalars(select(m.PhotoLink.block_id).order_by(m.PhotoLink.block_id)).first()
    j = c.post(f"/api/studio/{rid}/items", json={"block_id": pb_id}).json()
    c.post(f"/api/studio/items/{j['item_id']}", json={"field": "form", "value": "photo"})
    r = c.get(f"/export/meeting/{rid}/pptx")
    check("회의자료 PPT 내려받기", r.status_code == 200 and r.headers["content-type"].startswith(
          "application/vnd.openxmlformats-officedocument.presentationml") and "filename*=UTF-8''" in r.headers["content-disposition"])
    prs = Presentation(io.BytesIO(r.content))
    slides = list(prs.slides)
    check("16:9 · 표지 + 장", round(prs.slide_width / prs.slide_height, 2) == 1.78 and len(slides) == 2)
    check("사진 강조 장 — 마킹 합성 그림(편집 가능한 PPT 그림)", any(sh.shape_type == 13 for sh in slides[1].shapes))
    check("내려준 파일 사본을 exports/<주차>/ 에 남김", any((pc.get_export_dir() / wk).glob("*.pptx")))
    with SessionLocal() as s:
        p = s.get(m.Photo, "PH-00001")
        orig = (pc.get_data_dir() / p.file_path).read_bytes()
    check("원본 사진 불변(PPT 를 만든 뒤에도 sha256 = DB 값)", hashlib.sha256(orig).hexdigest() == p.sha256)
    r = c.get(f"/export/{wk}/pptx")
    check("M12 — 옛 합본 PPT 주소 없음", r.status_code == 404)


def t_knowledge(c) -> None:
    """M8 — 검색·필터·인용 답변·장비 허브 전체·작성 중 유사 사례. 완료 기준 질문에 근거 사례로 답한다."""
    import json as _json

    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import answer as ans
    from app.services import demo
    from app.services import knowledge as kn
    llm = _offline_llm()

    with SessionLocal() as s:
        r1 = demo.seed_demo_cases(s)
        r2 = demo.seed_demo_cases(s)
    check("데모 사례 시드 — 4건+진행 1건, 다시 실행해도 중복 없음", r1 == {"cases": 4, "open": 1} and r2 == {"cases": 0, "open": 0}, f"{r1} {r2}")

    question = "LNGC 발전기 배기온도 편차 조치 이력"
    check("낱말 — 불용어(조치·이력) 제거", kn.tokens(question) == ["LNGC", "발전기", "배기온도", "편차"], repr(kn.tokens(question)))
    check("낱말 — 조사 떼기", kn.tokens("발전기의 배기온도를") == ["발전기", "배기온도"])
    with SessionLocal() as s:
        res = kn.search(s, question)
        ids = [d.key for d in res.cases]
        check("완료 기준 질문 → LNGC 발전기 배기온도 사례가 앞에", set(ids[:4]) >= {"CASE-0298", "CASE-0311", "CASE-0287"}
              and "CASE-0001" not in ids[:4], repr(ids))
        a = ans.ask(s, question, res.cases)
        check("인용 답변 — 근거 사례만 인용", a.ok and set(a.citations) <= set(ids[:ans.TOP_K]) and "[CASE-0311]" in a.text, a.problem or a.text[:80])
        r = kn.search(s, "DG 배기온도")
        check("별칭 넓히기 — 「DG」 → 발전기", any(d.key == "CASE-0311" for d in r.cases))
        r = kn.search(s, "", filters={"hull": "SN2433"})
        check("필터 호선 SN2433 → 그 호선 사례만", {d.key for d in r.results if d.kind == "case"} == {"CASE-0311", "CASE-0352"},
              repr([d.key for d in r.results]))
        r = kn.search(s, "배기온도")
        check("필터 개수 — 선종 LNG 운반선", dict(r.facets["ship_type"]).get("LNG 운반선", 0) >= 4, repr(r.facets["ship_type"]))
        r = kn.search(s, "연료분사밸브", kind="photo")
        check("사진 검색 — 마커 부위(연료분사밸브)", r.counts["photo"] >= 1 and all(d.kind == "photo" for d in r.results))
        r = kn.search(s, "", period="8", now_week="2026-W43")
        check("기간 — 최근 8주(2025 사례 제외)", "CASE-0311" not in {d.key for d in r.results})

        # 근거 밖 인용은 보여주지 않는다
        def liar(task, system, user, timeout):
            return _json.dumps({"answer": "원인은 밸브입니다 [CASE-9999]", "citations": ["CASE-9999"]}), "liar"
        llm.PROVIDERS["liar"] = liar
        saved = list(llm.settings.LLM_CHAIN)
        llm.settings.LLM_CHAIN[:] = ["liar"]
        try:
            bad = ans.ask(s, question, res.cases)
        finally:
            llm.settings.LLM_CHAIN[:] = saved
            llm.PROVIDERS.pop("liar")
        check("근거 목록 밖 사례 인용 → 답 숨김", not bad.ok and "CASE-9999" in bad.problem, bad.problem)
        empty = ans.ask(s, "아무것도 없는 질문", [])
        check("맞는 사례가 없으면 답하지 않음", not empty.ok and "사례가 없어" in empty.problem)
        s.rollback()

    r = c.get("/knowledge", params={"q": question})
    check("M13 — 「찾기」는 검색만(AI 요약 없음)·「질문하기」 버튼", r.status_code == 200 and "AI 요약" not in r.text and "질문하기" in r.text and "CASE-0311" in r.text)
    r = c.get("/knowledge", params={"q": question, "ask": "1"})
    check("지식창고 화면 — 질문하기 → AI 요약·인용 링크·사례 카드", r.status_code == 200 and "AI 요약 · 사례" in r.text
          and 'class="cite"' in r.text and "CASE-0311" in r.text and "연료분사밸브 노즐 마모" in r.text)
    r = c.get("/knowledge", params={"q": question, "case": "CASE-0311"})
    check("사례 선택 → 이력 타임라인(부서 이관 포함)", 'id="detail"' in r.text and "시운전1부 → 시운전3부 이관" in r.text)
    r = c.get("/knowledge", params={"kind": "share"})
    check("종류 — 공유정보", "SHR-2026-0001" in r.text and "CASE-0311" not in r.text)

    # 장비 허브 전체
    r = c.get("/hub/equipment/EQ-SN2511-GE-02")
    t = r.text
    check("허브 — 연결 지도(노드 9)", r.status_code == 200 and t.count('class="node ') == 9 and "n-center" in t)
    check("허브 — 자매선 같은 위치 선행 사례 알림(SN2510 · CASE-0298)", "선행 사례" in t and "SN2510" in t and "CASE-0298" in t)
    check("허브 — 동일 모델 표(자매선·같은 위치 강조, SN2512 진행)", 'class="sister"' in t and "같은 위치" in t and "기동 실패" in t)
    check("허브 — 원인 순위 1위 연료분사밸브 불량", "주요 원인 1위" in t and t.index("연료분사밸브 불량") < t.index("센서 오차"))
    check("허브 — 이 장비의 이력(ISS-2026-0001)", "이 장비의 이력" in t and "ISS-2026-0001" in t)
    check("허브 — 부위별 사진(마커 부위 연료분사밸브)", "부위별 사진" in t and "<b>연료분사밸브</b>" in t)
    with SessionLocal() as s:
        rank = kn.cause_ranking(s, "EM-GE6L")
        check("원인 순위 — 코드 이름으로 묶음", rank[0] == ("연료분사밸브 불량", 3), repr(rank))

    # 작성 중 유사 사례 (기능 10)
    with SessionLocal() as s:
        b = s.scalars(select(m.Block).where(m.Block.origin == "meeting", m.Block.owner_department_id == "D2")).first()
        s.add(m.BlockTag(block_id=b.id, kind="installed_equipment", target_id="EQ-SN2512-GE-01", raw_text="DG1", confirmed=True))
        s.add(m.BlockTag(block_id=b.id, kind="symptom", target_id="SY-EXH-DEV", raw_text="배기온도 편차", confirmed=True))
        s.commit()
        bid = b.id
        sim = kn.similar_cases(s, bid)
        check("유사 사례 — 같은 모델·자매선·같은 증상 순", sim and sim[0]["c"].id == "CASE-0298" and sim[0]["sister"], repr([(x["c"].id, x["why"]) for x in sim]))
    r = c.get("/issues", params={"id": bid})
    check("M12 이슈 원장 — 유사 사례 패널·자매선 표시", 'id="similar"' in r.text and "CASE-0298" in r.text and "자매선" in r.text)


def t_settings(c) -> None:
    """설정 화면 — 부서 이름·순서 고치기(ID 유지), 빈 이름·중복 거부."""
    from app.db import SessionLocal
    from app.models import Department
    from app.services import weeks
    r = c.get("/settings")
    check("설정 화면 — 탭 「설정」·부서 표·호선 연계", r.status_code == 200 and 'href="/settings" aria-current="page"' in r.text
          and "부서 저장" in r.text and "지금 다시 읽기" in r.text, f"status {r.status_code}")
    with SessionLocal() as s:
        rows = [(d.id, d.name, d.code, d.order_no) for d in s.query(Department).order_by(Department.order_no)]

    def post(rows_, new=("", "", "")):
        all_ = list(rows_) + [("", new[0], new[1], new[2] or "999")]
        data = {k: [str(r_[i]) for r_ in all_] for i, k in enumerate(("id", "name", "code", "order_no"))}
        return c.post("/settings/departments", data=data, follow_redirects=True)

    r = post([(rows[0][0], "", rows[0][2], rows[0][3])] + rows[1:])
    check("부서 — 빈 이름 거부·무엇을 고칠지 안내", "저장하지 않았습니다" in r.text and "부서 이름이 비어 있습니다" in r.text,
          f"{r.status_code} {r.text[r.text.find('<main>'):][:300]!r}")
    r = post([(rows[0][0], rows[1][1], rows[0][2], rows[0][3])] + rows[1:])
    check("부서 — 중복 이름 거부", "이름이 다른 부서와 같습니다" in r.text)
    with SessionLocal() as s:
        check("거부하면 아무것도 바뀌지 않음", s.get(Department, rows[0][0]).name == rows[0][1])
    renamed = [(rows[0][0], "기획운영팀", rows[1][2], 900), (rows[1][0], rows[1][1], rows[0][2], rows[1][3])] + rows[2:]
    r = post(renamed, new=("신규검증부", "", "950"))
    with SessionLocal() as s:
        d0 = s.get(Department, rows[0][0])
        news = s.query(Department).filter(Department.name == "신규검증부").all()
        ok = (d0.name == "기획운영팀" and d0.order_no == 900 and d0.code == rows[1][2]
              and s.get(Department, rows[1][0]).code == rows[0][2] and len(news) == 1 and news[0].code == "신규검증부")
        check("부서 — 이름·순서 저장(ID 유지)·코드 맞바꾸기·새 부서 추가(코드 비우면 이름)", ok and "부서를 저장했습니다" in r.text,
              repr((d0.name, d0.code, d0.order_no, [n.id for n in news])))
    r = c.get(f"/write/{weeks.current().id}/{rows[0][0]}")
    check("바꾼 부서 이름이 작성 화면에 반영", "기획운영팀" in r.text)
    post(rows)                                       # 이름은 원래대로(새 부서는 남는다 — 지우지 않는 규칙)


def _write_central(folder: Path) -> None:
    """시험용 pjtlist·milestone — 실적이 없는 칸은 전망, 그것도 없으면 계획."""
    from datetime import datetime as dt

    import pyarrow as pa
    import pyarrow.parquet as pq
    folder.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist([
        {"SHIPNUM": "SN2701", "TITLE": "174K LNGC", "TYPEMODEL": "LNGC174", "SHIPCLASS": "DNV", "DOCK": "D3",
         "REGOWNER": "OWNER-A", "MAINHULLNUM": "SN2701", "WORKFINISH": dt(2027, 12, 1)},
        {"SHIPNUM": "2702", "TITLE": "174K LNGC", "TYPEMODEL": "LNGC174", "SHIPCLASS": "DNV", "DOCK": "D3",
         "REGOWNER": "OWNER-A", "MAINHULLNUM": "SN2701", "WORKFINISH": dt(2028, 3, 1)},
        {"SHIPNUM": None, "TITLE": "빈 호선", "TYPEMODEL": "X", "SHIPCLASS": None, "DOCK": None,
         "REGOWNER": None, "MAINHULLNUM": None, "WORKFINISH": None},
    ]), folder / "pjtlist.parquet")
    pq.write_table(pa.Table.from_pylist([
        {"project": "SN2701", "PERFLC": dt(2026, 3, 2), "PROSLC": None, "PLANLC": dt(2026, 3, 1),
         "PERFSTFROM": None, "PROSSTFROM": dt(2026, 11, 3), "PLANSTFROM": dt(2026, 11, 1),
         "PERFSTTO": None, "PROSSTTO": dt(2026, 11, 8), "PLANSTTO": None,
         "PERFDL": None, "PROSDL": None, "PLANDL": dt(2027, 1, 15)},
        {"project": "SN2702", "PERFLC": None, "PROSLC": None, "PLANLC": dt(2026, 12, 1),
         "PERFSTFROM": None, "PROSSTFROM": None, "PLANSTFROM": None, "PERFSTTO": None, "PROSSTTO": None, "PLANSTTO": None,
         "PERFDL": None, "PROSDL": None, "PLANDL": None},
    ]), folder / "milestone.parquet")


def t_central(c) -> None:
    """pjtlist → 호선 동기화, 마일스톤 날짜(행별 실적 → 전망 → 계획), 파일 없을 때 None."""
    from datetime import date

    from app import models as m
    from app.db import SessionLocal
    from app.services import central
    folder = Path(os.environ["MEETING_CENTRAL_PARQUET"])
    check("pjtlist 파일 없음 → None + 사유(앱은 뜬다)",
          central.load_pjtlist() is None and "파일이 없습니다" in central._read("pjtlist")[1])
    r = c.get("/settings")
    check("설정 화면 — 못 읽음 표시", "못 읽음" in r.text)
    with SessionLocal() as s:
        rep_ = central.sync_hulls(s)
        check("파일 없으면 동기화 안 함", not rep_.ok and bool(rep_.reason))
        before = {h.id for h in s.query(m.Hull)}
    _write_central(folder)
    r = c.post("/settings/sync", follow_redirects=True)
    check("「지금 다시 읽기」 → 새로 2 (빈 SHIPNUM 행 제외, 「2702」 → SN2702)", "새로 2" in r.text)
    with SessionLocal() as s:
        h1, h2 = s.get(m.Hull, "SN2701"), s.get(m.Hull, "SN2702")
        ok = (h1 and h2 and h1.source == "pjtlist" and h1.title == "174K LNGC" and h1.dock == "D3" and h1.ship_class == "DNV"
              and h1.ship_type_id == "ST-LNGC174" and h1.owner_id == "OW-OWNER-A"
              and h1.sister_group_id == h2.sister_group_id == "SG-SN2701"
              and s.get(m.SisterGroup, "SG-SN2701").name == "SN2701 시리즈 (LNGC174)")
        check("동기화 — 선종·선주·자매선·프로젝트명·도크·선급", bool(ok))
        check("인도일 — milestone D/L(계획), 없으면 WORKFINISH", h1.delivery_date == date(2027, 1, 15)
              and h2.delivery_date == date(2028, 3, 1), repr((h1.delivery_date, h2.delivery_date)))
        check("pjtlist 에 없는 기존 호선은 지우지 않음", "SN2511" in before and before <= {h.id for h in s.query(m.Hull)})
    ev = {e["code"]: e for e in central.hull_events("SN2701")}
    check("행별 날짜 체인 — 실적 있으면 실적, 없으면 전망, 그다음 계획",
          ev["LC"]["date"] == date(2026, 3, 2) and ev["LC"]["src"] == "실적"
          and ev["ST"]["date"] == date(2026, 11, 3) and ev["ST"]["src"] == "전망" and ev["ST"]["end"] == date(2026, 11, 8)
          and ev["DL"]["src"] == "계획", repr(ev))
    hb = central.hull_brief("SN2701", today=date(2026, 10, 22))
    check("칩 — 다음 이벤트 S/T · D-12 · 인도일", hb["next"]["code"] == "ST" and hb["dday"] == 12
          and hb["delivery"]["date"] == date(2027, 1, 15))
    check("단계 — 실적 진수만 지남 → 진수 후", central.stage_of("SN2701", date(2026, 10, 22)) == "진수 후")
    check("milestone 없는 호선 → 칩 없음", central.hull_brief("SN2511") is None)
    late = central.hull_brief("SN2701", today=date(2027, 2, 1))
    check("인도 전망·계획 날짜만 지남 → 「인도 완료」 아님", late["next"] is None and not late["delivered"])
    check("이벤트는 날짜순", [e["date"] for e in central.hull_events("SN2701")] == sorted(e["date"] for e in central.hull_events("SN2701")))
    r = c.post("/settings/sync", follow_redirects=True)
    check("다시 읽기 — 바뀐 게 없으면 새로 0 · 갱신 0", "새로 0 · 갱신 0" in r.text)
    r = c.get("/settings")
    check("설정 화면 — 읽음·pjtlist 에 없는 호선 목록", "읽음" in r.text and "pjtlist 에 없는 호선" in r.text and "SN2511" in r.text)
    with SessionLocal() as s:                         # 작성 화면 이슈 카드의 호선 칩
        sb = s.query(m.SectionBlock).first()
        sec = s.get(m.Section, sb.section_id)
        s.add(m.BlockTag(block_id=sb.block_id, kind="hull", target_id="SN2701", raw_text="2701", confirmed=True))
        s.commit()
        url = f"/write/{sec.week_id}/{sec.department_id}?block={sb.block_id}"
    r = c.get(url)
    check("작성 화면 — 호선 태그 옆 마일스톤 칩(펼치면 이벤트 표)", 'class="ms-chip"' in r.text and "S/T 해상시운전" in r.text, url)


def t_m9(c) -> None:
    """M9 홈·이슈 원장 — 자동 저장·초안 완료·한 줄·종결 요청·일괄·확정 잠금·기존 DB 보강."""
    import sqlite3
    import tempfile as tf

    from sqlalchemy import create_engine, select

    from app import models as m
    from app.db import SessionLocal, _add_missing_columns
    from app.services import weeks

    r = c.get("/", follow_redirects=False)
    check("M9 — / 는 홈으로", r.status_code == 307 and r.headers["location"] == "/home", r.headers.get("location", ""))
    for role in ("w", "d", "p"):
        r = c.get(f"/home?role={role}&dept=D2")
        check(f"M9 — 홈 역할 {role} 200 · 메뉴 「홈」 현재", r.status_code == 200 and "이번 주 할 일" in r.text and 'href="/home" aria-current="page"' in r.text, f"status {r.status_code}")
    wk = weeks.current().id
    with SessionLocal() as ss:
        open_secs = {x.id for x in ss.scalars(select(m.Section).where(m.Section.status != "확정"))}
        cand = [b for b in ss.scalars(select(m.Block).where(m.Block.block_type.in_(("issue", "problem")), m.Block.status.in_(("신규", "진행"))).order_by(m.Block.id))
                if (sec := __import__("app.services.writing", fromlist=["x"]).block_section(ss, b.id)) is not None and sec.id in open_secs]
        ids = [b.id for b in cand[:3]]
        locked = ss.scalar(select(m.SectionBlock.block_id).join(m.Section, m.Section.id == m.SectionBlock.section_id).where(m.Section.status == "확정").limit(1))
    check("M9 — 시험용 열린 이슈 2건 이상", len(ids) >= 2, repr(ids))
    if len(ids) < 2:
        return
    a, b2 = ids[0], ids[1]
    with SessionLocal() as ss:
        owner_a = ss.get(m.Block, a).owner_department_id
    r = c.get(f"/issues?id={a}&dept=all")
    check("M9 — 이슈 작업대 200 · 원장·내용 칸·1차 초안", r.status_code == 200 and 'data-field="cause_text"' in r.text and "1차 초안" in r.text and f'value="{a}"' in r.text, f"status {r.status_code}")
    r = c.post(f"/api/issues/{a}/field", json={"field": "cause_text", "value": "흡입 스트레이너 막힘"})
    with SessionLocal() as ss:
        bb = ss.get(m.Block, a)
        log = ss.scalar(select(m.AiFieldLog).where(m.AiFieldLog.block_id == a, m.AiFieldLog.field == "cause_text").order_by(m.AiFieldLog.id.desc()))
        check("M9 — 자동 저장(원인) → 반영·초안 작성 중·사람 값 기록", r.json().get("ok") and bb.cause_text == "흡입 스트레이너 막힘" and bb.draft_state in ("wip", "ok") and log and log.human_value == "흡입 스트레이너 막힘", r.text[:200])
    r = c.post(f"/api/issues/{a}/field", json={"field": "owner_department_id", "value": "D1"})
    check("M9 — 고칠 수 없는 칸은 400 + 안내", r.status_code == 400 and "고칠 수 없는 항목" in r.json()["err"])
    r = c.post(f"/api/issues/{a}/field", json={"field": "title", "value": ""})
    check("M9 — 빈 제목 거부", r.status_code == 400 and "제목" in r.json()["err"])
    r = c.post(f"/api/issues/{a}/line", json={"text": ""})
    check("M9 — 빈 한 줄 거부 + 「변동 없음」 안내", r.status_code == 400 and "변동 없음" in r.json()["err"])
    r = c.post(f"/api/issues/{a}/line", json={"text": "스트레이너 청소 후 재측정"})
    with SessionLocal() as ss:
        row = __import__("app.services.carry_over", fromlist=["x"]).week_row(ss, a, wk)   # 이번 주 마지막 행(화면이 쓰는 것)
        check("M9 — 이번 주 한 줄 저장(이력 행)", r.json().get("ok") and row is not None and row.note == "스트레이너 청소 후 재측정", r.text[:200])
    c.post(f"/api/issues/{a}/field", json={"field": "body", "value": ""})
    r = c.post(f"/issues/{a}/draft-done", follow_redirects=True)
    check("M9 — 현상이 비면 초안 완료 거부", "「현상」 칸을 채워야" in r.text)
    c.post(f"/api/issues/{a}/field", json={"field": "body", "value": "토출압 ±0.4bar 변동"})
    r = c.post(f"/issues/{a}/draft-done", follow_redirects=False)
    with SessionLocal() as ss:
        ok = ss.get(m.Block, a).draft_state == "ok"
    loc = r.headers.get("location", "")
    check("M9 — 초안 완료 → 다음 초안으로(또는 남은 것 없음)", r.status_code == 303 and ok and ("done=1" in loc or (f"id={a}" not in loc and "id=" in loc)), loc)
    r = c.post(f"/issues/{b2}/close-request", data={"action_text": ""}, follow_redirects=True)
    with SessionLocal() as ss:
        before = ss.get(m.Block, b2).action_text
    if not (before or "").strip():
        check("M9 — 조치 없이 종결 요청 거부", "조치 내용을 적어야" in r.text)
    r = c.post(f"/issues/{b2}/close-request", data={"action_text": "씰 교체 후 4시간 무누유"}, follow_redirects=True)
    with SessionLocal() as ss:
        bb = ss.get(m.Block, b2)
        check("M9 — 종결 요청(조치 칸도 채움)", bb.status == "종결요청" and bb.action_text == "씰 교체 후 4시간 무누유" and "종결 요청" in r.text, bb.status)
    r = c.post("/issues/bulk", data={"ids": [], "action": "status", "value": "진행"}, follow_redirects=True)
    check("M9 — 일괄: 고른 것 없으면 안내", "고른 이슈가 없습니다" in r.text)
    r = c.post("/issues/bulk", data={"ids": [a], "action": "transfer", "value": "D-없음"}, follow_redirects=True)
    with SessionLocal() as ss:
        same = ss.get(m.Block, a).owner_department_id
    check("M9 — 일괄 이관 실패 → 아무것도 안 바뀜·안내", "아무것도 바뀌지 않았습니다" in r.text and same == owner_a, same)
    if locked:
        r = c.post(f"/api/issues/{locked}/field", json={"field": "cause_text", "value": "x"})
        check("M11 — 확정된 섹션의 이슈도 고침(사실 잠금 풀림)", r.status_code == 200 and r.json()["ok"], r.text[:200])
    with tf.TemporaryDirectory() as td:
        dbf = Path(td) / "old_block.db"
        con = sqlite3.connect(dbf)
        con.execute("CREATE TABLE block (id VARCHAR(24) PRIMARY KEY, block_type VARCHAR(16), title VARCHAR(256), body TEXT, status VARCHAR(16))")
        con.execute("INSERT INTO block VALUES ('ISS-1', 'issue', '옛 이슈', '본문', '진행')")
        con.commit()
        con.close()
        eng = create_engine(f"sqlite:///{dbf}")
        _add_missing_columns(eng)
        with eng.connect() as conn:
            cols = [x[1] for x in conn.exec_driver_sql("PRAGMA table_info(block)")]
            row = conn.exec_driver_sql("SELECT draft_state, cause_text, important FROM block").fetchone()
        eng.dispose()
        check("M9 — 기존 DB 보강: block 초안 상태·원인·조치·결정 필요·중요(옛 행 기본값)",
              {"draft_state", "cause_text", "action_text", "decision_needed", "important"} <= set(cols) and tuple(row) == ("none", "", 0), repr(row))


def t_m10(c) -> None:
    """M10 회의 · 스튜디오(시험 중) — 정기 회의 자동 생성, 시작(이어받기), 장 넣기·형태·한 줄·요약·빼기·되돌리기·순서·제출, 사실 반영, 원장에서 넣기."""
    import sqlite3
    import tempfile as tf

    from sqlalchemy import create_engine, func, select

    from app import models as m
    from app.db import SessionLocal, _add_missing_columns
    from app.services import weeks

    wk = weeks.current().id
    r = c.get("/meetings")
    check("M10·M11 — 회의 목록 200 · 「시험 중」 없음 · 공유회는 취합·발행으로", r.status_code == 200 and "시험 중" not in r.text and "취합·발행 →" in r.text, f"status {r.status_code}")
    c.get("/meetings")
    with SessionLocal() as ss:
        n_dept = ss.scalar(select(func.count()).select_from(m.Department))
        n_mt = ss.scalar(select(func.count()).select_from(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept"))
        n_share = ss.scalar(select(func.count()).select_from(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "share"))
        share = ss.scalar(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "share"))
        # 부서 자료에 쓸 부서 — 열린 이슈가 가장 많은 부서(장 2개 이상 필요)
        dept = ss.execute(select(m.Block.owner_department_id, func.count()).where(m.Block.block_type.in_(("issue", "problem")), m.Block.status != "종결")
                          .group_by(m.Block.owner_department_id).order_by(func.count().desc()).limit(1)).first()[0]
        mine = [b.id for b in ss.scalars(select(m.Block).where(m.Block.owner_department_id == dept, m.Block.block_type.in_(("issue", "problem")), m.Block.status != "종결"))]
        for bid in mine[:2]:
            ss.get(m.Block, bid).draft_state = "ok"
        ss.commit()
        dmt = ss.scalar(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept", m.Meeting.owner_dept_id == dept))
        mid, share_id = dmt.id, share.id
    check("M10 — 정기 회의: 부서 자료는 부서마다 하나, 두 번 열어도 중복 없음, 공유회 한 줄", n_mt == n_dept and n_share == 1, f"{n_mt}/{n_dept} share {n_share}")
    r = c.get(f"/studio/{share_id}", follow_redirects=False)
    check("M11 — 공유회도 스튜디오에서(옛 화면으로 보내지 않음)", r.status_code == 200 and 'id="stState"' in r.text, f"status {r.status_code}")
    r = c.get(f"/studio/{mid}")
    check("M10 — 부서 자료 스튜디오 200 · 상태 JSON · 제출 버튼", r.status_code == 200 and 'id="stState"' in r.text and ">제출</button>" in r.text, f"status {r.status_code}")
    r = c.post(f"/api/studio/{mid}/start", json={"mode": "carry"})
    j = r.json()
    check("M10 — 지난주 이어받기 → 초안 완료 이슈가 장으로(새 초안)", j.get("ok") and j["added"] >= 1 and all(it["src"] in ("지난주", "새 초안") for it in j["state"]["items"]), r.text[:200])
    r = c.post(f"/api/studio/{mid}/start", json={"mode": "blank"})
    check("M10 — 장이 있으면 시작 방식 다시 못 고름", r.status_code == 400)
    st = c.get(f"/api/studio/{mid}").json()["state"]
    in_ids = {b["id"] for it in st["items"] for b in it["blocks"]}
    extra = [x for x in mine if x not in in_ids]
    if extra:
        r = c.post(f"/api/studio/{mid}/items", json={"block_id": extra[0]})
        check("M10 — 후보에서 장 넣기", r.json().get("ok"), r.text[:200])
    r = c.post(f"/api/studio/{mid}/items", json={"block_id": mine[0]})
    check("M10 — 같은 이슈 두 번 넣기 거부", r.status_code == 400 and "이미" in r.json()["err"])
    st = c.get(f"/api/studio/{mid}").json()["state"]
    items = st["items"]
    check("M10 — 시험용 장 2개 이상", len(items) >= 2, str(len(items)))
    if len(items) < 2:
        return
    i0, i1 = items[0]["id"], items[1]["id"]
    r = c.post(f"/api/studio/items/{i0}", json={"field": "form", "value": "표"})
    check("M10 — 없는 형태 거부", r.status_code == 400)
    r = c.post(f"/api/studio/items/{i0}", json={"field": "form", "value": "detail"})
    check("M10 — 형태 바꾸기(상세 한 장)", r.json()["state"]["items"][0]["form"] == "detail")
    r = c.post(f"/api/studio/items/{i0}", json={"field": "line", "value": "가" * 400})
    check("M10 — 회의용 한 줄 300자 넘으면 거부", r.status_code == 400)
    c.post(f"/api/studio/items/{i0}", json={"field": "line", "value": "밸브 교체 일정 확정"})
    # ● 사실 — 확정 섹션에 든 이슈는 M12 까지 잠겨 있으니, 첫 장의 섹션을 잠시 연다(끝나면 되돌림)
    from app.services import writing as wr
    bid0 = items[0]["blocks"][0]["id"]
    with SessionLocal() as ss:
        sec = wr.block_section(ss, bid0)
        was = sec.status if sec else None
        if sec:
            sec.status = "작성중"
            ss.commit()
    rf = c.post(f"/api/issues/{bid0}/field", json={"field": "cause_text", "value": "분사밸브 노즐 마모"})
    st = c.get(f"/api/studio/{mid}").json()["state"]
    x0 = st["items"][0]
    check("M10 — ● 사실(원인)은 이슈에 반영되어 장에 보임 · 한 줄은 이 자료에만", x0["blocks"][0]["cause"] == "분사밸브 노즐 마모" and x0["line"] == "밸브 교체 일정 확정", rf.text[:120])
    if was:
        with SessionLocal() as ss:
            wr.block_section(ss, bid0).status = was
            ss.commit()
    r = c.post(f"/api/studio/{mid}/reorder", json={"ids": [i1]})
    check("M10 — 순서: 목록이 안 맞으면 거부", r.status_code == 400)
    ids = [it["id"] for it in st["items"]]
    r = c.post(f"/api/studio/{mid}/reorder", json={"ids": ids[::-1]})
    check("M10 — 순서 바꾸기", [it["id"] for it in r.json()["state"]["items"]] == ids[::-1])
    r = c.post(f"/api/studio/{mid}/summary", json={"ids": [i0]})
    check("M10 — 요약은 두 장 이상", r.status_code == 400)
    n_before = len(ids)
    r = c.post(f"/api/studio/{mid}/summary", json={"ids": [i0, i1]})
    j = r.json()
    summ = next(it for it in j["state"]["items"] if it["id"] == j["item_id"])
    with SessionLocal() as ss:
        still = all(ss.get(m.Block, b["id"]) is not None for b in summ["blocks"])
    check("M10 — 두 장 → 요약 한 장(이슈 2개 연결, 이슈는 그대로)", summ["kind"] == "summary" and len(summ["blocks"]) == 2 and len(j["state"]["items"]) == n_before - 1 and still)
    r = c.post(f"/api/studio/items/{summ['id']}/unsummary")
    check("M10 — 요약 풀기 → 다시 두 장", len(r.json()["state"]["items"]) == n_before)
    st = r.json()["state"]
    r = c.post(f"/api/studio/items/{st['items'][0]['id']}/remove")
    j = r.json()
    check("M10 — 장 빼기 → 되돌리기용 스냅숏", j.get("ok") and len(j["state"]["items"]) == n_before - 1 and j["snapshot"]["block_id"])
    r = c.post(f"/api/studio/{mid}/restore", json={"snapshot": j["snapshot"]})
    check("M10 — 되돌리기 → 장이 돌아옴", len(r.json()["state"]["items"]) == n_before)
    r = c.post(f"/api/studio/{mid}/submit")
    check("M10 — 제출 → 1판", r.json()["state"]["meeting"]["status"] == "제출" and r.json()["state"]["meeting"]["version"] == 1)
    r = c.post(f"/api/studio/items/{r.json()['state']['items'][0]['id']}", json={"field": "tag_on", "value": False})
    check("M10 — 제출 뒤 고치면 「수정됨」", r.json()["state"]["meeting"]["status"] == "수정됨")
    with SessionLocal() as ss:
        other = ss.scalar(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept", m.Meeting.id != mid))
        oid = other.id
    r = c.post(f"/api/studio/{oid}/submit")
    check("M10 — 빈 자료 제출 거부", r.status_code == 400 and "장이 없습니다" in r.json()["err"])
    r = c.post("/issues/bulk", data={"ids": [mine[0]], "action": "adopt", "value": str(oid)}, follow_redirects=True)
    with SessionLocal() as ss:
        n_o = ss.scalar(select(func.count()).select_from(m.ReportItem).where(m.ReportItem.meeting_id == oid))
    check("M10 — 이슈 원장에서 「회의자료에 넣기」", n_o == 1 and "회의자료에 넣기" in r.text, str(n_o))
    r = c.post(f"/meetings/{wk}/adhoc", data={"kind": "hull", "hull_id": ""}, follow_redirects=True)
    check("M10 — 수시 호선별 회의는 호선 필수", "호선을 골라주세요" in r.text)
    with tf.TemporaryDirectory() as td:
        dbf = Path(td) / "old_meeting.db"
        con = sqlite3.connect(dbf)
        con.execute("CREATE TABLE meeting (id INTEGER PRIMARY KEY, week_id VARCHAR(8), held_at DATETIME, chair_id INTEGER)")
        con.execute("INSERT INTO meeting (week_id) VALUES ('2026-W40')")
        con.commit()
        con.close()
        eng = create_engine(f"sqlite:///{dbf}")
        _add_missing_columns(eng)
        with eng.connect() as conn:
            row = conn.exec_driver_sql("SELECT kind, status, version, order_json FROM meeting").fetchone()
        eng.dispose()
        check("M10·M11 — 기존 DB 보강: 옛 주차 회의는 공유회·구성 중·0판·부서 순서 빈 값", tuple(row) == ("share", "구성 중", 0, ""), repr(row))


def t_f16_f21(c) -> None:
    """F16 지표 요약 장(스튜디오·판·PPT 차트) · F21 일정 경보(목표·D-n·해제·다시 켜짐·기한 지남·이슈별 일수·기본값·묶음·머리표·홈)."""
    import io as _io
    from datetime import date, timedelta

    from pptx import Presentation
    from sqlalchemy import select

    from app import models as m
    from app.db import SessionLocal
    from app.services import alerts as al
    from app.services import studio as st
    from app.services import weeks
    from app.services import writing as w

    wk = weeks.current().id
    today = weeks.today()          # MEETING_TODAY 고정값
    # ── F16 지표 요약 장 ──
    with SessionLocal() as s:
        st.ensure_week_meetings(s, wk)
        s.commit()
        dm = st.week_meeting(s, wk, "dept", "D3")
        mid = dm.id
        dm.status = "구성 중"                          # 앞 시험이 제출해 둔 자료여도 편집할 수 있게
        s.commit()
    r = c.post(f"/api/studio/{mid}/metric-item")
    j = r.json()
    it = next((x for x in j.get("state", {}).get("items", []) if x["kind"] == "metric"), None)
    check("F16 — 부서 자료에 「지표 요약」 장(지표·기간 표 합계)", j.get("ok") and it is not None and it["metric"]["dept"]
          and any(x["name"] == "시운전 항목 완료율" for x in it["metric"]["metrics"]) and any(t["name"] == "특근 인원" for t in it["metric"]["tables"]), r.text[:200])
    r = c.post(f"/api/studio/{mid}/metric-item")
    check("F16 — 지표 요약 장은 하나만", r.status_code == 400 and "이미" in r.json()["err"])
    with SessionLocal() as s:
        ex = st.week_meeting(s, wk, "exec")
    r = c.post(f"/api/studio/{ex.id}/metric-item")
    check("F16 — 지표 요약 장은 부서 자료에만", r.status_code == 400)
    flagged = it["metric"]["metrics"][0]
    check("F16 — 이탈·코멘트 있는 지표가 먼저", bool(flagged["flag"] or flagged["comment"]))
    r = c.get(f"/export/meeting/{mid}/pptx")
    shapes = [sh for sl in Presentation(_io.BytesIO(r.content)).slides for sh in sl.shapes]
    check("F16 — PPT 지표 요약 장: 표 + 편집 가능한 차트", any(sh.has_chart for sh in shapes) and any(sh.has_table for sh in shapes))
    # ── 기간 표 단독 장(2026-10-29) ──
    st0 = c.get(f"/api/studio/{mid}").json()["state"]
    pt = next((t for t in st0.get("ptables", []) if t["name"] == "특근 인원"), None)
    check("기간 표 장 — 스튜디오에 넣을 수 있는 표 목록", pt is not None, repr(st0.get("ptables")))
    r = c.post(f"/api/studio/{mid}/table-item", json={"table_id": pt["id"] if pt else 0})
    j = r.json()
    ti = next((x for x in j.get("state", {}).get("items", []) if x["kind"] == "table"), None)
    T = (ti or {}).get("table") or {}
    check("기간 표 장 — 그 주 날짜(월~금 5일)·행·기간 합계", j.get("ok") and len(T.get("days", [])) == 5 and T["days"][0].startswith("10/19")
          and [x["name"] for x in T["rows"]][:2] == ["1과", "2과"] and T["plan"] is not None, r.text[:300])
    check("기간 표 장 — 넣은 표는 목록에서 빠짐", all(t["name"] != "특근 인원" for t in j["state"]["ptables"]))
    r = c.post(f"/api/studio/{mid}/table-item", json={"table_id": pt["id"] if pt else 0})
    check("기간 표 장 — 표마다 한 장", r.status_code == 400 and "이미" in r.json()["err"])
    r = c.post(f"/api/studio/{ex.id}/table-item", json={"table_id": pt["id"] if pt else 0})
    check("기간 표 장 — 부서 자료에만", r.status_code == 400)
    r = c.post(f"/api/studio/{mid}/table-item", json={})
    check("기간 표 장 — 표를 안 고르면 안내", r.status_code == 400 and "골라주세요" in r.json()["err"])
    r = c.get(f"/export/meeting/{mid}/pptx")
    prs = Presentation(_io.BytesIO(r.content))
    tsl = [sl for sl in prs.slides if any(sh.has_text_frame and "[기간 표]" in sh.text_frame.text for sh in sl.shapes)]
    tb = next((sh.table for sl in tsl for sh in sl.shapes if sh.has_table), None)
    check("기간 표 장 — PPT 에 PowerPoint 표(행 × 날짜 + 합계)", tb is not None and tb.cell(0, 1).text.startswith("10/19")
          and tb.cell(len(tb.rows) - 1, 0).text == "합계", str(len(tsl)))
    # ── F21 일정 경보 ──
    with SessionLocal() as s:
        b = s.scalar(select(m.Block).where(m.Block.block_type == "issue", m.Block.status.in_(("신규", "진행")), m.Block.owner_department_id == "D3").order_by(m.Block.id))
        bid = b.id
        s.add(m.BlockTag(block_id=bid, kind="hull", target_id="SN2701", raw_text="2701", confirmed=True)) if w.block_hull(s, bid) is None else None
        s.commit()
        hull = w.block_hull(s, bid)
    r = c.post(f"/issues/{bid}/due", data={"event": "XX"})
    check("F21 — 없는 목표 거부", "골라주세요" in r.text)
    r = c.post(f"/issues/{bid}/due", data={"event": "DATE", "due": "내일"})
    check("F21 — 직접 날짜 형식 안내", "2026-11-05 처럼" in r.text)
    r = c.post(f"/issues/{bid}/due", data={"event": "DATE", "due": (today + timedelta(days=9)).isoformat()})
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        stt = al.state(s, b)
    check("F21 — 직접 날짜 D-9 → 임박(기본 14일) · 칩", stt["level"] == "임박" and stt["left"] == 9 and stt["chip"] == "목표일 전 D-9" and "목표일 전 D-9" in r.text, repr(stt))
    r = c.get("/issues", params={"dept": "D3", "f": "soon"})
    check("F21 — 이슈 원장 「일정 임박」에 이 이슈·칩", bid in r.text and "목표일 전 D-9" in r.text)
    r = c.get("/home", params={"role": "w", "dept": "D3"})
    check("F21 — 홈 할 일 「일정 임박」", "일정 임박" in r.text and bid in r.text and "일정 보기" in r.text)
    with SessionLocal() as s:
        cands = dict((g, [x.id for x in bs]) for g, bs in st.candidates(s, s.get(m.Meeting, mid)))
        tag = st.ptag(s, s.get(m.Block, bid), wk)
    in_deck = bid in {b_["id"] for it_ in c.get(f"/api/studio/{mid}").json()["state"]["items"] for b_ in it_["blocks"]}
    check("F21 — 부서 자료 후보 맨 앞 「일정 임박」 묶음(이미 장이면 후보에 없음)", in_deck or (list(cands)[0].startswith("일정 임박") and bid in list(cands.values())[0]), repr(list(cands)))
    check("F21 — 머리표에 일정(결정필요 다음)", "목표일 전 D-9" in tag, tag)
    r = c.post(f"/issues/{bid}/alert-off", data={"reason": ""})
    check("F21 — 해제 사유 없으면 거부", "사유를 한 줄" in r.text)
    c.post(f"/issues/{bid}/alert-off", data={"reason": "선주 합의로 인도 뒤 처리"})
    with SessionLocal() as s:
        stt = al.state(s, s.get(m.Block, bid))
        n_due = len(al.due_blocks(s, "D3"))
        ids_due = [x.id for x, _ in al.due_blocks(s, "D3")]
    check("F21 — 해제 → 「해제」·임박 묶음에서 빠짐", stt["level"] == "해제" and bid not in ids_due, repr(stt))
    with SessionLocal() as s:                      # 날짜가 당겨지면 다시 켜진다(같은 목표 유지)
        b = s.get(m.Block, bid)
        b.due_date = today + timedelta(days=5)
        s.commit()
        stt = al.state(s, b)
    check("F21 — 목표 날짜가 당겨지면 다시 켜짐", stt["level"] == "임박" and stt["left"] == 5, repr(stt))
    c.post(f"/issues/{bid}/alert-off", data={"reason": "다음 주 처리"})
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        b.due_date = today - timedelta(days=2)
        s.commit()
        stt = al.state(s, b)
    check("F21 — 날짜가 지나면 해제와 관계없이 「기한 지남」", stt["level"] == "기한 지남" and stt["chip"] == "목표일 전 기한 지남 D+2", repr(stt))
    c.post(f"/issues/{bid}/due", data={"event": "DATE", "due": (today + timedelta(days=20)).isoformat(), "days": "30"})
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        stt = al.state(s, b)
    check("F21 — 이슈별 경보 일수(30) · 목표를 바꾸면 해제가 풀림", stt["level"] == "임박" and stt["days"] == 30 and not b.alert_off_reason, repr(stt))
    c.post(f"/issues/{bid}/due", data={"event": "DATE", "due": (today + timedelta(days=20)).isoformat(), "days": ""})
    with SessionLocal() as s:
        stt = al.state(s, s.get(m.Block, bid))
    check("F21 — 이슈별 일수를 비우면 기본 14 → 경보 아님", stt["level"] == "" and stt["days"] == 14)
    r = c.post("/settings/alerts", data={"d_DATE": "21", "d_ST": "abc"})
    check("F21 — 설정 기본 일수: 숫자 아니면 거부", "숫자로" in r.text)
    c.post("/settings/alerts", data={"d_DATE": "21"})
    with SessionLocal() as s:
        stt = al.state(s, s.get(m.Block, bid))
        logs = [x.field for x in s.scalars(select(m.AiFieldLog).where(m.AiFieldLog.block_id == bid, m.AiFieldLog.field.in_(("due", "alert_off"))))]
    check("F21 — 설정 기본값(직접 날짜 21일) → 임박", stt["level"] == "임박" and stt["days"] == 21, repr(stt))
    check("F21 — 목표·해제 바꾼 이력(ai_field_log)", logs.count("due") >= 3 and logs.count("alert_off") >= 2, repr(logs))
    r = c.get("/settings")
    check("F21 — 설정 화면 「이벤트별 기본 경보 일수」", "기본 경보 일수" in r.text and 'name="d_ST"' in r.text and 'value="21"' in r.text)
    # 마일스톤 이벤트 목표(SN2701 S/T 전망 2026-11-03)
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        if hull != "SN2701":
            for t in w.block_tags(s, bid):
                if t.kind == "hull":
                    t.target_id = "SN2701"
        b.due_event, b.due_date, b.alert_days = "ST", None, None
        s.commit()
        stt = al.state(s, b, today=date(2026, 10, 25))
        sug = al.suggest(s, b)
    check("F21 — 마일스톤 목표: S/T 날짜는 milestone 체인(전망 11/03) · D-9", stt["target"]["date"] == date(2026, 11, 3) and stt["target"]["src"] == "전망"
          and stt["left"] == 9 and stt["chip"] == "S/T 전 D-9", repr(stt))
    with SessionLocal() as s:
        b = s.get(m.Block, bid)
        title0 = b.title
        b.title = "LNG 가스 공급 밸브 점검"
        sug_gas = al.suggest(s, b)
        b.title = "인도 전 도장 보수"
        sug_dl = al.suggest(s, b)
        s.rollback()
    check("F21 — 추천 목표: 가스 → G/T, 인도 → D/L, 아니면 호선 다음 이벤트", sug_gas == "GT" and sug_dl == "DL" and sug in ("ST", "DL", "") and title0, f"{sug_gas} {sug_dl} {sug}")
    r = c.get("/issues", params={"id": bid})
    check("F21 — 이슈 화면 「~전 해결」 칸·목표 날짜 설명", 'id="due"' in r.text and "~전 해결" in r.text and "2026-11-03(전망)" in r.text)


def t_m13(c) -> None:
    """M13 가져오기 — 메신저 머리줄 걷기(이름 미저장)·PPTX/HTML 조각·연결 후보(근거)·판정·반영·원본 보관·메일함 휴면·메일 조각·지표 화면."""
    import hashlib
    import io as _io
    import json as _json

    from PIL import Image
    from pptx import Presentation
    from pptx.util import Inches
    from sqlalchemy import func, select

    from config import paths as pc
    from app import models as m
    from app.db import SessionLocal
    from app.services import carry_over as co
    from app.services import importer as im
    from app.services import weeks

    wk = weeks.current().id
    llm = _offline_llm()
    r = c.get("/import")
    check("M13 — 가져오기 화면 200 · 입구 3개(메모·파일·메일함)", r.status_code == 200 and "메모 붙여넣기" in r.text and "PPT·HTML 올리기" in r.text and "메일함" in r.text)
    # 메신저 대화 — 시간·보낸 사람 걷기
    chat = "--------------- 2026년 10월 23일 금요일 ---------------\n[홍길동] [오후 3:12] 2514 카고펌프 씰 누유 재발\n[김철수] [오후 3:15] 사진을 보냈습니다\n[김철수] [오후 3:16] 내일 씰 교체 예정"
    cl = im.clean_messenger(chat)
    check("M13 — 메신저 머리줄·시스템 줄을 걷고 내용만", cl.messenger and "홍길동" not in cl.text and "김철수" not in cl.text
          and cl.text.splitlines() == ["2514 카고펌프 씰 누유 재발", "내일 씰 교체 예정"], repr(cl.text))
    check("M13 — 보통 메모(시간 한 줄)는 건드리지 않음", im.clean_messenger("- 10:30 DG2 점검\n- 펌프 교체").text == "- 10:30 DG2 점검\n- 펌프 교체")
    r = c.post("/import/memo", data={"dept_id": "D5", "raw_text": chat, "then": "save"})
    with SessionLocal() as s:
        mm = s.scalars(select(m.Memo).order_by(m.Memo.created_at.desc(), m.Memo.id.desc())).first()
    check("M13 — 메모 입구: 이름 없이 저장 · 메모 화면으로", "홍길동" not in mm.raw_text and "카고펌프 씰 누유 재발" in mm.raw_text
          and "메신저 머리줄" in r.text and 'class="memo-lines"' in r.text, mm.raw_text[:80])
    r = c.post("/import/memo", data={"dept_id": "", "raw_text": "x"})
    check("M13 — 메모 입구: 부서 없으면 안내", "부서를 골라주세요" in r.text)
    # PPTX — 장마다 조각, 연결 후보는 근거가 있는 것만(열린 이슈 하나를 ID·호선으로 가리킨다)
    from app.services import writing as w
    with SessionLocal() as s:
        tb = next(b for b in s.scalars(select(m.Block).where(m.Block.block_type == "issue", m.Block.status.in_(("신규", "진행"))).order_by(m.Block.id))
                  if w.block_hull(s, b.id))
        tid, thull = tb.id, w.block_hull(s, tb.id)
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = f"{tid} {thull} 발전기 배기온도"
    s1.placeholders[1].text = "3번 실린더 노즐 교체 후 편차 해소 확인"
    buf = _io.BytesIO()
    Image.new("RGB", (80, 60), (200, 40, 40)).save(buf, "PNG")
    buf.seek(0)
    s1.shapes.add_picture(buf, Inches(5), Inches(4))
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "선미관 씰 점검 필요"
    s2.placeholders[1].text = "SN2618 선미관 씰 오일 누유 흔적"
    s3 = prs.slides.add_slide(prs.slide_layouts[5])
    s3.shapes.title.text = "공지 — 안전 교육"
    out = _io.BytesIO()
    prs.save(out)
    data = out.getvalue()
    r = c.post("/import/file", files={"file": ("주간_외부자료.pptx", data, "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
               data={"dept_id": "D3"}, follow_redirects=False)
    jid = int(r.headers["location"].split("job=")[1].split("&")[0]) if "job=" in r.headers.get("location", "") else 0
    with SessionLocal() as s:
        job = s.get(m.ImportJob, jid)
        ps = list(s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == jid).order_by(m.ImportPiece.no)))
        orig = (pc.get_import_dir() / job.file_key).read_bytes() if job else b""
        c1 = _json.loads(ps[0].candidates_json) if ps else []
        imgs = _json.loads(ps[0].images_json) if ps else []
    check("M13 PPTX — 장 3개 → 조각 3개 · 원본 보관(sha256 같음) · 그림 보관", len(ps) == 3 and hashlib.sha256(orig).hexdigest() == job.sha256 == hashlib.sha256(data).hexdigest()
          and len(imgs) == 1 and (pc.get_import_dir() / imgs[0]).is_file(), f"{len(ps)} {imgs}")
    check("M13 — 연결 후보: 이슈 ID·호선 근거", c1 and c1[0]["id"] == tid and any("이슈 ID" in x for x in c1[0]["why"]) and any(f"호선 {thull}" in x for x in c1[0]["why"]), repr(c1[:1]))
    r = c.get("/import", params={"job": jid})
    check("M13 — 조각 판정 화면(상태 JSON·원본 링크)", r.status_code == 200 and 'id="imState"' in r.text and "주간_외부자료.pptx" in r.text)
    r = c.get(f"/import/files/{imgs[0]}") if imgs else None
    check("M13 — 조각 그림 보기", r is not None and r.status_code == 200 and r.headers["content-type"].startswith("image/"))
    r = c.get(f"/import/files/{jid}/..%2F..%2Fmeeting.db")
    check("M13 — 보관 폴더 밖 파일은 내주지 않음", r.status_code == 404)
    pid1, pid2, pid3 = ps[0].id, ps[1].id, ps[2].id
    r = c.post(f"/api/import/pieces/{pid1}/decide", json={"decision": "link", "block_id": ""})
    check("M13 — 붙이기는 대상 이슈 필수", r.status_code == 400 and "붙일 이슈" in r.json()["err"])
    c.post(f"/api/import/pieces/{pid1}/decide", json={"decision": "link", "block_id": tid, "line": "외부 PPT — 노즐 교체 후 편차 해소"})
    c.post(f"/api/import/pieces/{pid2}/decide", json={"decision": "new", "dept_id": "D3"})
    j = c.post(f"/api/import/pieces/{pid3}/decide", json={"decision": "skip"}).json()
    check("M13 — 판정 3개(붙이기·새 이슈·건너뛰기)", [p_["decision"] for p_ in j["state"]["pieces"]] == ["link", "new", "skip"])
    with SessionLocal() as s:
        n_ph0 = s.scalar(select(func.count()).select_from(m.PhotoLink).where(m.PhotoLink.block_id == tid))

    def fake(task, system, user, timeout):          # 새 이슈 — 조각 글 첫 줄을 근거로
        return _json.dumps({"blocks": [{"block_type": "problem", "title": "선미관 씰 오일 누유", "body": "SN2618 선미관 씰 오일 누유 흔적", "status": "신규",
                                        "tags": [], "evidence": [{"line": 1, "quote": "선미관 씰 점검 필요"}]}], "questions": []}, ensure_ascii=False), "fake"
    llm.PROVIDERS["fake"] = fake
    saved = list(llm.settings.LLM_CHAIN)
    llm.settings.LLM_CHAIN[:] = ["fake"]
    try:
        j = c.post(f"/api/import/{jid}/apply").json()
    finally:
        llm.settings.LLM_CHAIN[:] = saved
        llm.PROVIDERS.pop("fake")
    with SessionLocal() as s:
        row = co.week_row(s, tid, wk)
        n_ph1 = s.scalar(select(func.count()).select_from(m.PhotoLink).where(m.PhotoLink.block_id == tid))
        newb = s.get(m.Block, j["created"][0]) if j.get("created") else None
        st_ = s.get(m.ImportJob, jid).status
    check("M13 반영 — 붙이기: 이번 주 한 줄 + 그림 → 사진", j.get("ok") and j["linked"] == [tid] and row is not None
          and row.note == "외부 PPT — 노즐 교체 후 편차 해소" and n_ph1 == n_ph0 + 1, repr(j)[:200])
    check("M13 반영 — 새 이슈: 조각 글을 메모로 AI 정리(근거 있음)", newb is not None and newb.title == "선미관 씰 오일 누유" and newb.owner_department_id == "D3"
          and j["skipped"] == 1 and st_ == "반영함", repr((newb and (newb.title, newb.owner_department_id), j["skipped"], st_)))
    j2 = c.post(f"/api/import/{jid}/apply").json()
    check("M13 — 다시 반영해도 같은 조각은 한 번만", not j2["linked"] and not j2["created"] and j2["skipped"] == 0)
    r = c.get("/issues", params={"id": tid})
    check("M13 — 이슈 원장 「주차별 진행」에 외부 자료 반영", "외부 자료 PPT" in r.text and "노즐 교체 후 편차 해소" in r.text)
    r = c.get(f"/import/{jid}/original")
    check("M13 — 원본 내려받기 = 올린 파일 그대로", r.status_code == 200 and r.content == data)
    # HTML · 잘못된 파일
    html = "<html><body><h2>SN2511 DG2 점검</h2><p>배기온도 정상화</p><h2>공지</h2><ul><li>안전 교육</li></ul></body></html>".encode()
    r = c.post("/import/file", files={"file": ("report.html", html, "text/html")}, data={"dept_id": "D3"}, follow_redirects=False)
    hj = int(r.headers["location"].split("job=")[1].split("&")[0])
    with SessionLocal() as s:
        titles = [p_.title for p_ in s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == hj).order_by(m.ImportPiece.no))]
    check("M13 HTML — 제목마다 조각", titles == ["SN2511 DG2 점검", "공지"], repr(titles))
    r = c.post("/import/file", files={"file": ("x.xls", b"\xd0\xcf\x11\xe0", "application/vnd.ms-excel")}, data={"dept_id": "D3"})
    check("M13 — .xls 등은 .xlsx 로 저장 안내", ".xlsx 로 저장" in r.text)
    r = c.post("/import/file", files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")}, data={"dept_id": "D3"})
    check("PDF — 깨진 파일은 사유 안내", "PDF 파일을 읽지 못했습니다" in r.text)

    # PDF — 쪽마다 조각(첫 줄 = 제목). 글꼴 Helvetica 라 영문만
    def _pdf(pages: list[list[str]]) -> bytes:
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        kids = []
        for lines in pages:
            body = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
            objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
            kids.append(f"{len(objs)} 0 R")
        objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
        out, offs = b"%PDF-1.4\n", []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
        x = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
        return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF".encode()

    r = c.post("/import/file", files={"file": ("weekly.pdf", _pdf([["SN2511 DG2 exhaust temp high", "nozzle check planned"], ["Notice", "drill on Friday"]]), "application/pdf")},
               data={"dept_id": "D3"}, follow_redirects=False)
    pj = int(r.headers["location"].split("job=")[1].split("&")[0]) if "job=" in r.headers.get("location", "") else 0
    with SessionLocal() as s:
        pps = list(s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == pj).order_by(m.ImportPiece.no)))
        pjob = s.get(m.ImportJob, pj)
        pinfo = [(x.title, x.text, x.kind) for x in pps]
        pkind = pjob.kind if pjob else ""
    check("PDF — 쪽마다 조각·첫 줄이 제목", pkind == "pdf" and [t for t, _, _ in pinfo] == ["SN2511 DG2 exhaust temp high", "Notice"]
          and "nozzle check planned" in pinfo[0][1] and pinfo[0][2] == "page", repr(pinfo))

    # 엑셀 — 시트마다(60행씩), 숨긴 시트 제외, 날짜 서식은 날짜로
    import xlsxwriter
    from datetime import date as _d
    xb = _io.BytesIO()
    wb_ = xlsxwriter.Workbook(xb, {"in_memory": True})
    ws = wb_.add_worksheet("현안")
    ws.write_row(0, 0, ["호선", "장비", "내용", "기한"])
    ws.write_row(1, 0, ["SN2511", "DG2", "배기온도 편차"])
    ws.write_datetime(1, 3, _d(2026, 11, 5), wb_.add_format({"num_format": "yyyy-mm-dd"}))
    ws.write_row(2, 0, ["", "", ""])
    ws.write(3, 1, 42)
    big = wb_.add_worksheet("점검 목록")
    for i in range(70):
        big.write_row(i, 0, [f"항목 {i + 1}", "완료"])
    hid = wb_.add_worksheet("숨김")
    hid.write(0, 0, "비밀")
    hid.hide()
    wb_.close()
    r = c.post("/import/file", files={"file": ("현안.xlsx", xb.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
               data={"dept_id": "D3"}, follow_redirects=False)
    xj = int(r.headers["location"].split("job=")[1].split("&")[0]) if "job=" in r.headers.get("location", "") else 0
    with SessionLocal() as s:
        xps = [(x.title, x.text, x.kind) for x in s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == xj).order_by(m.ImportPiece.no))]
    check("엑셀 — 시트마다 조각, 60행 넘으면 나눔, 숨긴 시트 제외", [t for t, _, _ in xps] == ["현안", "점검 목록 · 1–60행", "점검 목록 · 61–70행"], repr([t for t, _, _ in xps]))
    check("엑셀 — 칸은 탭·날짜 서식은 날짜·빈 행 건너뜀", bool(xps) and xps[0][1].split("\n") == ["호선\t장비\t내용\t기한", "SN2511\tDG2\t배기온도 편차\t2026-11-05", "42"]
          and xps[0][2] == "sheet", repr(xps[:1]))
    # DRM 엑셀 — zip 이 아니면 Excel(COM)로 연다. 회귀에서는 Excel 을 띄우지 않고 drm_reader 를 갈아 끼운다
    from datetime import datetime as _dt
    from app import settings as _settings
    from app.services import drm_reader as _drm
    r = c.post("/import/file", files={"file": ("off.xlsx", b"DRM-ENCRYPTED-BLOB", "application/octet-stream")}, data={"dept_id": "D3"})
    check("결정③ — DRM 엑셀은 1차 판에서 열지 않고 안내", "1차 판에서 열지 않습니다" in r.text and "문서 보안을 해제" in r.text)
    _settings.COM_IMPORTS = True                       # 아래는 켰을 때(2차) 동작 — 코드는 유지
    _orig_read = _drm.read_sheets
    _drm.read_sheets = lambda data, suffix=".xlsx": [("보안 현안", [[None, None, None], [None, "호선", "기한"], [None, "SN2511", _dt(2026, 11, 5)],
                                                                  [None, 3.0, True], [None, None, None]])]
    r = c.post("/import/file", files={"file": ("보안.xlsx", b"DRM-ENCRYPTED-BLOB", "application/octet-stream")},
               data={"dept_id": "D3"}, follow_redirects=False)
    dj = int(r.headers["location"].split("job=")[1].split("&")[0]) if "job=" in r.headers.get("location", "") else 0
    with SessionLocal() as s:
        dps = [(x.title, x.text, x.kind) for x in s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == dj).order_by(m.ImportPiece.no))]
    check("DRM 엑셀 — Excel 로 연 값이 시트 조각으로(빈 행·앞 빈칸 걷음, 날짜·숫자·참)",
          dps == [("보안 현안", "호선\t기한\nSN2511\t2026-11-05\n3\t참", "sheet")], repr(dps))
    _drm.read_sheets = lambda data, suffix=".xlsx": None
    _drm._LAST_ERR = "테스트 사유"
    r = c.post("/import/file", files={"file": ("drm.xlsx", b"DRM-ENCRYPTED-BLOB", "application/octet-stream")}, data={"dept_id": "D3"})
    check("DRM 엑셀 — 못 열면 사유를 함께 안내", "DRM 복호 불가" in r.text and "테스트 사유" in r.text)
    _drm.read_sheets = _orig_read
    # 메일함 — 휴면 · 메일 조각
    r = c.post("/import/mail", data={"dept_id": "D3"})
    check("M13 메일함 — Outlook·폴더 설정이 없으면 휴면 안내(앱은 그대로)", r.status_code == 200 and ("MEETING_MAIL_FOLDER" in r.text or "pywin32" in r.text))
    _settings.COM_IMPORTS = False                      # 결정 ③ 기본값으로 되돌림
    r = c.post("/import/mail", data={"dept_id": "D3"})
    check("결정③ — 메일함은 1차 판에서 끔(안내: 메모 붙여넣기·파일 올리기)", r.status_code == 200 and "1차 판에서는 메일함 가져오기를 쓰지 않습니다" in r.text)
    check("결정③ — 가져오기 화면의 메일함 버튼 비활성 + 안내", "1차 판에서는 메일함" in c.get("/import?entry=mail").text)
    mail = {"message_id": "<m13-test@x>", "subject": "FW: 2514 카고펌프 현장 사진", "received_at": "2026-10-23 09:10",
            "html": "<p>[홍길동] [오후 3:12] 2514 카고펌프 씰 누유 재발</p><p>[김철수] [오후 3:16] 내일 씰 교체 예정</p>",
            "attachments": [("현장.png", buf.getvalue()), ("보고.pptx", data)]}
    with SessionLocal() as s:
        mj = im.import_mail(s, mail, "D5")
        again = im.import_mail(s, mail, "D5")
        mps = list(s.scalars(select(m.ImportPiece).where(m.ImportPiece.job_id == mj.id).order_by(m.ImportPiece.no)))
        body, n_img = mps[0].text, len(_json.loads(mps[0].images_json))
        s.commit()
    check("M13 메일 — 본문 한 조각(이름 걷음·그림 첨부) + 첨부 PPT 장마다", len(mps) == 4 and "홍길동" not in body and "카고펌프 씰 누유 재발" in body and n_img == 1
          and mps[1].title.startswith("보고.pptx · "), f"{len(mps)} {body[:60]}")
    check("M13 메일 — 같은 메일은 두 번 가져오지 않음", again is None)
    # 지표 화면 · 옛 주소
    r = c.get("/metrics", follow_redirects=False)
    check("M13 — /metrics → 첫 부서 지표", r.status_code == 307 and r.headers["location"].startswith("/metrics/"))
    r = c.get(f"/write/{wk}/D5?memo={mm.id}", follow_redirects=False)
    check("M13 — 옛 메모 주소 → 가져오기의 그 메모", r.status_code == 307 and r.headers["location"] == f"/import?memo={mm.id}")


def t_m12(c) -> None:
    """M12 회의 진행(기록하고 다음·결정·지시·종결 승인/되돌리기·마치기) · 지시사항 · 이슈에 쌓인 회의 기록 · 옛 섹션 이전."""
    import io as _io

    from pptx import Presentation
    from sqlalchemy import func, select

    from app import models as m
    from app.db import SessionLocal
    from app.services import migrate as mg
    from app.services import run as rn
    from app.services import studio as st
    from app.services import weeks

    wk = weeks.current().id
    nxt = rn.next_week(wk)
    with SessionLocal() as ss:
        sh = st.week_meeting(ss, wk, "share")
        ex = st.week_meeting(ss, wk, "exec")
        sid, eid = sh.id, ex.id
        d = st.version_deck(st.latest_version(ss, sh))
        ids = st.deck_block_ids(d)
        pend = [x for x in ids if ss.get(m.Block, x).status == "종결요청"]
        plain = next(x for x in ids if ss.get(m.Block, x).status in ("신규", "진행"))
        ss.get(m.Block, plain).decision_needed = "선주 협의로 일정 확정"
        ss.commit()
        held0 = ss.get(m.Meeting, sid).held_at
    # 발행 전이면 진행하지 않는다
    r = c.post(f"/meetings/{wk}/adhoc", data={"kind": "review"}, follow_redirects=False)
    aid = int(r.headers["location"].rsplit("/", 1)[1])
    r = c.get(f"/meetings/{aid}/run", follow_redirects=False)
    check("M12 — 발행 전 회의는 진행 화면 대신 보기로 + 안내", r.status_code == 303 and r.headers["location"].startswith(f"/meetings/{aid}?err="))
    r = c.get(f"/meetings/{sid}/run")
    with SessionLocal() as ss:
        held = ss.get(m.Meeting, sid).held_at
    check("M12 — 진행 화면 200 · 발표 화면 열기 · 기록하고 다음 · 회의 시작 시각", r.status_code == 200 and "발표 화면 열기" in r.text
          and "기록하고 다음" in r.text and held is not None, repr(held0))
    r = c.get(f"/meetings/{sid}/run", params={"view": "present"})
    check("M12 — 발표 화면(?view=present) 은 장만", r.status_code == 200 and "rn-present" in r.text and 'id="card"' not in r.text)
    # 코멘트 · 결정
    r = c.post(f"/api/run/{sid}/record", json={"block_id": plain, "comment": "도면 회신 대기", "decision": "다음 주 선주와 일정 확정"})
    j = r.json()
    with SessionLocal() as ss:
        b = ss.get(m.Block, plain)
        kinds = [x.kind for x in ss.scalars(select(m.MeetingComment).where(m.MeetingComment.meeting_id == sid, m.MeetingComment.block_id == plain))]
        hist_notes = [h.note for h in ss.scalars(select(m.BlockHistory).where(m.BlockHistory.block_id == plain))]
        log = ss.scalar(select(m.AiFieldLog).where(m.AiFieldLog.block_id == plain, m.AiFieldLog.field == "decision_needed").order_by(m.AiFieldLog.id.desc()))
    check("M12 — 코멘트·결정 기록 → 이슈의 「결정 필요」 칸 비움(이력 남김)", j.get("ok") and j["done"] == ["코멘트", "결정"] and b.decision_needed == ""
          and sorted(kinds) == ["comment", "decision"] and log is not None and log.human_value == "", r.text[:200])
    check("M12 — 회의 기록은 주간 한 줄(이력)에 섞지 않음", not any("도면 회신 대기" in (n or "") for n in hist_notes))
    rec = j["state"]["records"][plain]
    check("M12 — 진행 상태에 기록 표시(✓)", rec["comments"] == ["도면 회신 대기"] and rec["decision"].startswith("다음 주 선주와 일정 확정"))
    r = c.get("/issues", params={"id": plain})
    check("M12 — 이슈 원장 「주차별 진행」에 회의 결정·코멘트", "결정 — 다음 주 선주와 일정 확정" in r.text and "도면 회신 대기" in r.text)
    r = c.post(f"/api/run/{sid}/record", json={"block_id": "ISS-9999-0001", "comment": "x"})
    check("M12 — 안건이 아닌 이슈 기록 거부", r.status_code == 400 and "안건이 아닌" in r.json()["err"])
    # 지시 → 다음 주 담당 부서 회의자료 맨 위
    r = c.post(f"/api/run/{sid}/record", json={"block_id": plain, "directive": {"text": "선주 회신 받아 공유", "dept_id": "D3", "due": nxt}})
    with SessionLocal() as ss:
        dv = ss.scalar(select(m.Directive).where(m.Directive.meeting_id == sid))
        st.ensure_week_meetings(ss, nxt)
        ss.commit()
        dmn = st.week_meeting(ss, nxt, "dept", "D3")
        dmn_id, dv_id = dmn.id, dv.id
    check("M12 — 지시 기록(내용·부서·기한·이슈)", r.json()["done"] == ["지시"] and dv.dept_id == "D3" and dv.due_week_id == nxt and dv.block_id == plain)
    sj = c.get(f"/api/studio/{dmn_id}").json()["state"]
    check("M12 — 다음 주 담당 부서 회의자료 맨 위 「지난 지시사항」", [x["id"] for x in sj["directives"]] == [dv_id] and sj["directives"][0]["status"] == "열림")
    r = c.get("/home", params={"role": "d", "dept": "D3"})
    check("M12 — 홈(부서 편집자)에 지시사항 할 일", "선주 회신 받아 공유" in r.text and "완료 보고하러" in r.text)
    r = c.post(f"/api/directives/{dv_id}/done", json={"note": " "})
    check("M12 — 완료 보고 없으면 거부", r.status_code == 400 and "한 줄" in r.json()["err"])
    r = c.post(f"/api/directives/{dv_id}/done", json={"note": "선주 회신 10/28 공유 완료"})
    sj = c.get(f"/api/studio/{dmn_id}").json()["state"]
    check("M12 — 지시 완료 → 열린 지시에서 빠짐(이번 주 완료분만 회의자료에)", r.json()["directive"]["status"] == "완료"
          and all(x["id"] != dv_id or x["status"] == "완료" for x in sj["directives"]))
    c.post(f"/api/directives/{dv_id}/reopen")
    r = c.get(f"/export/meeting/{dmn_id}/pptx")
    texts = ["".join(sh_.text_frame.text for sh_ in sl.shapes if sh_.has_text_frame) for sl in Presentation(_io.BytesIO(r.content)).slides]
    check("M12 — 부서 자료 PPT 에 「지난 지시사항」 장(표지 다음)", len(texts) >= 2 and "지난 지시사항" in texts[1] and "선주 회신 받아 공유" in texts[1])
    with SessionLocal() as ss:
        nxt_share = st.week_meeting(ss, nxt, "share")
        dirs_next = rn.directives_for(ss, nxt_share)
    check("M12 — 다음 주 공유회 첫머리 「지난 지시 점검」", any(x["id"] == dv_id for x in dirs_next))
    # 종결 승인 · 되돌리기 · 보류
    if pend:
        bid = pend[0]
        r = c.post(f"/api/run/{eid}/record", json={"block_id": bid, "close": "ok", "cause": "씰 마모"})
        check("M12 — 종결 승인은 공유회에서만(팀장 정보회의 거부)", r.status_code == 400 and "공유회" in r.json()["err"])
        r = c.post(f"/api/run/{sid}/record", json={"block_id": bid, "close": "ok", "cause": "씰 마모"})
        with SessionLocal() as ss:
            n_card = ss.scalar(select(func.count()).select_from(m.CaseCard).where(m.CaseCard.block_id == bid))
            st_ = ss.get(m.Block, bid).status
        check("M12 — 진행 화면 종결 승인 → 사례 카드", r.json().get("ok") and n_card == 1 and st_ == "종결" and r.json()["state"]["records"][bid]["close"] == "승인", r.text[:200])
        r = c.post(f"/api/run/{sid}/undo-close", json={"block_id": bid})
        with SessionLocal() as ss:
            n_card = ss.scalar(select(func.count()).select_from(m.CaseCard).where(m.CaseCard.block_id == bid))
            st_ = ss.get(m.Block, bid).status
            dec = ss.scalar(select(m.Closure.decision).where(m.Closure.block_id == bid).order_by(m.Closure.id.desc()))
            # 결정 ⑩-a — 되돌리기는 결정 줄을 **지운다**. 쌓아 두면 회의자료의 「이번 주 종결」과
            # 종결 수가 되돌린 이슈를 계속 센다(`studio` 는 decision='승인' + decided_week_id 로 읽는다).
            left = ss.scalar(select(func.count()).select_from(m.Closure).where(
                m.Closure.block_id == bid, m.Closure.decision == "승인"))
        check("M12 — 되돌리기 → 사례 카드 지움·종결 요청 상태", n_card == 0 and st_ == "종결요청" and dec == "대기", f"{n_card} {st_} {dec}")
        check("S4 — 되돌리면 회의자료가 보는 승인 줄도 사라진다(「이번 주 종결」에 남지 않는다)", left == 0, repr(left))
        c.post(f"/api/run/{sid}/record", json={"block_id": bid, "close": "hold", "comment": "재시운전 결과 보고 뒤"})
        with SessionLocal() as ss:
            st_ = ss.get(m.Block, bid).status
        check("M12 — 보류 → 진행으로", st_ == "진행")
    else:
        check("M12 — 시험용 종결 요청 안건", False, "공유회 발행본에 종결 요청이 없음")
    # 마치기
    r = c.post(f"/api/run/{sid}/finish")
    check("M12 — 회의 마치기 → 종료", r.json()["state"]["meeting"]["status"] == "종료")
    r = c.post(f"/api/run/{sid}/record", json={"block_id": plain, "comment": "늦은 기록"})
    check("M12 — 끝난 회의엔 기록 거부", r.status_code == 400 and "끝난 회의" in r.json()["err"])
    r = c.post(f"/api/studio/{sid}/publish")
    check("M12 — 끝난 회의 자료는 고칠 수 없음", r.status_code == 400 and "끝난 회의" in r.json()["err"])
    r = c.get(f"/meetings/{sid}")
    check("M12 — 끝난 회의 보기 → 「회의 기록 보기」", "회의 기록 보기" in r.text)
    # 옛 섹션 이전(dry-run 성격: 같은 세션에서 두 번 → 두 번째는 건너뜀)
    with SessionLocal() as ss:
        sec = ss.scalar(select(m.Section).where(m.Section.week_id < wk, m.Section.status == "확정").order_by(m.Section.week_id))
        swk, sdept = (sec.week_id, sec.department_id) if sec else ("", "")
        rep1 = mg.migrate(ss, wk)
        ss.commit()
        rep2 = mg.migrate(ss, wk)
        ss.commit()
        dm = st.week_meeting(ss, swk, "dept", sdept) if sec else None
        n_items = len(st.items(ss, dm)) if dm else 0
        v = st.latest_version(ss, dm)
        shv = st.latest_version(ss, st.week_meeting(ss, swk, "share")) if sec else None
        mig = st.version_deck(v)["meeting"].get("migrated") if v else None
    check("M12 이전 — 확정 섹션 → 부서 자료(장)·제출 1판·공유회 발행 1판·이전 표시", sec is not None and n_items > 0 and v is not None and v.version == 1
          and shv is not None and mig is True, f"{swk} {sdept} {n_items} {rep1.dept_decks[:3]}")
    check("M12 이전 — 다시 실행해도 중복 없음", rep1.dept_decks and not rep2.dept_decks and not rep2.shares, f"{len(rep1.dept_decks)} {len(rep2.dept_decks)}")
    r = c.get(f"/meetings/{shv.meeting_id}") if shv else None
    check("M12 이전 — 지난 공유회도 「보기」로 열림", r is not None and r.status_code == 200 and "발행 1판" in r.text)


def t_m11(c) -> None:
    """M11 공유회 취합(참조)·종결 요청 자동·원장으로 채우기·부서 순서·발행 판 고정·변경 n·2판·팀장 정보회의·보기·PPT·옛 진행 화면 안건."""
    import io as _io

    from pptx import Presentation
    from sqlalchemy import func, select

    from app import models as m
    from app.db import SessionLocal
    from app.services import studio as st
    from app.services import weeks

    wk = weeks.current().id
    with SessionLocal() as ss:
        share = st.week_meeting(ss, wk, "share")
        exe = st.week_meeting(ss, wk, "exec")
        dm = ss.scalar(select(m.Meeting).where(m.Meeting.week_id == wk, m.Meeting.kind == "dept", m.Meeting.version >= 1).order_by(m.Meeting.id))
        sid, eid, did, ddept = share.id, exe.id, dm.id, dm.owner_dept_id
        other = ss.scalar(select(m.Department.id).where(m.Department.id != ddept, m.Department.id.in_(
            select(m.Block.owner_department_id).where(m.Block.block_type.in_(("issue", "problem")), m.Block.status.in_(("신규", "진행"))))).limit(1))
    # 1) 공유회 = 부서 제출판 참조
    sstate = c.get(f"/api/studio/{sid}").json()["state"]
    sec = next(x for x in sstate["sections"] if x["dept_id"] == ddept)
    refs = [it for it in sstate["items"] if it["ref"] == did]
    check("M11 — 공유회 부서 칸 = 그 부서 제출판(참조·읽기 전용)", sec["state"].startswith("제출 1판") and refs and all(it["ro"] for it in refs), repr(sec))
    check("M11 — 제출 뒤 부서가 고치면 공유회 칸에 「뒤에 수정됨」", "뒤에 수정됨" in sec["state"], sec["state"])
    sub_lines = [it["line"] for it in refs]
    dst = c.get(f"/api/studio/{did}").json()["state"]
    own0 = dst["items"][0]
    c.post(f"/api/studio/items/{own0['id']}", json={"field": "line", "value": "제출 뒤 고친 한 줄"})
    sstate = c.get(f"/api/studio/{sid}").json()["state"]
    check("M11 — 제출 뒤 고친 한 줄은 다시 제출 전까지 공유회에 안 보임(판 고정)",
          "제출 뒤 고친 한 줄" not in [it["line"] for it in sstate["items"] if it["ref"] == did] and [it["line"] for it in sstate["items"] if it["ref"] == did] == sub_lines)
    # 사실은 발행 전 자료까지 바로 따른다
    rb = refs[0]["blocks"][0]["id"]
    c.post(f"/api/issues/{rb}/field", json={"field": "action_text", "value": "M11 조치 반영"})
    sstate = c.get(f"/api/studio/{sid}").json()["state"]
    check("M11 — 이슈 사실(조치)은 발행 전 공유회 장에 바로 반영", any(b["act"] == "M11 조치 반영" for it in sstate["items"] for b in it["blocks"] if b["id"] == rb))
    # 2) 종결 요청 자동 채택
    in_deck = {b["id"] for it in sstate["items"] for b in it["blocks"]}
    with SessionLocal() as ss:
        cl = ss.scalar(select(m.Block).where(m.Block.block_type == "issue", m.Block.status.in_(("신규", "진행")), m.Block.id.not_in(in_deck)).order_by(m.Block.id.desc()))
        cl_id = cl.id
    c.post(f"/issues/{cl_id}/close-request", data={"action_text": "교체 완료"})
    sstate = c.get(f"/api/studio/{sid}").json()["state"]
    auto = [it for it in sstate["items"] if it["src"] == "종결 요청" and it["blocks"][0]["id"] == cl_id]
    check("M11 — 종결 요청 이슈는 공유회에 자동으로 들어감(머리표 종결승인 대기)", len(auto) == 1 and auto[0]["blocks"][0]["ptag"] == "종결승인 대기", repr([it["src"] for it in sstate["items"]]))
    c.get(f"/api/studio/{sid}")
    n_auto = len([it for it in c.get(f"/api/studio/{sid}").json()["state"]["items"] if it["src"] == "종결 요청" and it["blocks"][0]["id"] == cl_id])
    check("M11 — 자동 채택은 두 번 열어도 한 번만", n_auto == 1, str(n_auto))
    # 3) 원장으로 채우기 · 부서 순서
    r = c.post(f"/api/studio/{sid}/fill", json={"dept_id": ddept})
    check("M11 — 제출한 부서는 원장으로 채우기 거부", r.status_code == 400 and "이미 제출한" in r.json()["err"])
    if other:
        r = c.post(f"/api/studio/{sid}/fill", json={"dept_id": other})
        j = r.json()
        osec = next(x for x in j["state"]["sections"] if x["dept_id"] == other) if j.get("ok") else {}
        check("M11 — 미제출 부서 「원장으로 채우기」 → 한 줄 장 · 칸 상태", j.get("ok") and j["added"] >= 1 and "원장으로 채움" in osec.get("state", "")
              and all(it["form"] == "line" for it in j["state"]["items"] if it["src"] == "원장 채움"), r.text[:200])
    order0 = [x["dept_id"] for x in sstate["sections"]]
    r = c.post(f"/api/studio/{sid}/dept-move", json={"dept_id": order0[1], "step": -1})
    order1 = [x["dept_id"] for x in r.json()["state"]["sections"]]
    check("M11 — 부서 순서 위로", order1[:2] == [order0[1], order0[0]], repr(order1[:3]))
    r = c.post(f"/api/studio/{sid}/reorder", json={"ids": []})
    check("M11 — 공유회는 장 순서를 직접 못 바꿈(부서 자료에서)", r.status_code == 400)
    # 4) 발행 → 판 고정
    r = c.post(f"/api/studio/{sid}/publish")
    j = r.json()
    with SessionLocal() as ss:
        nv = ss.scalar(select(func.count()).select_from(m.MeetingVersion).where(m.MeetingVersion.meeting_id == sid))
    check("M11 — 공유회 발행 → 1판 · 판 기록", j.get("ok") and j["version"] == 1 and j["state"]["meeting"]["status"] == "발행" and nv == 1, r.text[:200])
    r = c.get(f"/meetings/{sid}")
    check("M11 — 회의자료 보기: 발행 1판 · 회의 시작 · PPT", r.status_code == 200 and "발행 1판" in r.text and "회의 시작" in r.text and f"/export/meeting/{sid}/pptx" in r.text)
    r = c.get(f"/meeting/{wk}")
    check("M12 — 옛 회의 주소 → 공유회 보기(발행 1판)", str(r.url).endswith(f"/meetings/{sid}") and "발행 1판" in r.text)
    with SessionLocal() as ss:
        pub = st.published_blocks(ss, wk)
        b_title = ss.get(m.Block, rb).title
    r = c.get(f"/meeting/{wk}/present", params={"d": ddept})
    check("M12 — 옛 발표 주소 → 새 진행 화면 · 안건 = 발행본", str(r.url).endswith(f"/meetings/{sid}/run") and pub is not None
          and rb in pub.get(ddept, []) and b_title in r.text and 'id="rnState0"' in r.text)
    # 5) 발행 뒤 사실 변경 → 「변경」, 발행본은 그대로
    c.post(f"/api/issues/{rb}/field", json={"field": "action_text", "value": "발행 뒤 바뀐 조치"})
    sj = c.get(f"/api/studio/{sid}").json()["state"]
    r = c.get(f"/meetings/{sid}")
    with SessionLocal() as ss:
        snap = st.version_deck(st.latest_version(ss, ss.get(m.Meeting, sid)))
    frozen = [b["act"] for sec_ in snap["sections"] for it in sec_["items"] for b in it["blocks"] if b["id"] == rb]
    check("M11 — 발행 뒤 사실이 바뀌면 「변경 n」 · 발행본은 그대로", sj["meeting"]["changes"] >= 1 and "발행 뒤 변경" not in r.text.split("mvState")[0] and "이슈 사실이 바뀐 장" in r.text
          and frozen == ["M11 조치 반영"], repr(frozen))
    with SessionLocal() as ss:
        ch = st.changes(ss, ss.get(m.Meeting, sid))
    check("M11 — 변경 목록에 무엇이 바뀌었는지(조치)", any(x["block_id"] == rb and "조치" in x["fields"] for x in ch), repr(ch[:2]))
    r = c.post(f"/api/studio/{sid}/publish")
    j = r.json()
    check("M11 — 다시 발행 → 2판 · 변경 0", j["version"] == 2 and j["state"]["meeting"]["changes"] == 0)
    r = c.post(f"/api/studio/{sid}/publish")
    check("M11 — 바뀐 것 없이 다시 발행하면 거부(판이 헛되이 오르지 않음)", r.status_code == 400 and "2판과 같습니다" in r.json()["err"])
    # 6) 팀장 정보회의
    ex = c.get(f"/api/studio/{eid}").json()["state"]
    groups = {g["group"]: [b["id"] for b in g["blocks"]] for g in ex["candidates"]}
    g0 = next((k for k in groups if k.startswith("공유회 자료(발행 2판)")), None)
    check("M11 — 팀장 정보회의 후보: 공유회 발행본·중요·장기 미결·이번 주 종결·원장 직접", g0 and rb in groups[g0]
          and set(groups) >= {"중요 표시", "장기 미결", "이번 주 종결", "원장 직접"}, repr(list(groups)))
    r = c.post(f"/api/studio/{eid}/items", json={"block_id": rb})
    check("M11 — 팀장 정보회의 장 기본 형태 = 한 줄", r.json()["state"]["items"][0]["form"] == "line")
    r = c.get(f"/export/meeting/{eid}/pptx")
    texts = ["".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in Presentation(_io.BytesIO(r.content)).slides]
    check("M11 — 발행 전 PPT 는 「구성 중」 · 표지 + 장", r.status_code == 200 and len(texts) == 2 and "구성 중" in texts[0] and "이번 주 종결" in texts[0], repr(len(texts)))
    r = c.post(f"/api/studio/{eid}/submit")
    check("M11 — 팀장 정보회의는 「제출」이 아니라 「발행」", r.status_code == 400 and "발행" in r.json()["err"])
    r = c.post(f"/api/studio/{eid}/publish")
    check("M11 — 팀장 정보회의 발행", r.json().get("ok") and r.json()["version"] == 1)
    # 7) 공유회 PPT — 발행본 그대로: 표지 + 부서 구분 장 + 장
    r = c.get(f"/export/meeting/{sid}/pptx")
    texts = ["".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in Presentation(_io.BytesIO(r.content)).slides]
    with SessionLocal() as ss:
        snap = st.version_deck(st.latest_version(ss, ss.get(m.Meeting, sid)))
    want = 1 + sum(1 + len(x["items"]) for x in snap["sections"])
    check("M11 — 공유회 PPT = 표지 + 부서 구분 장 + 장(발행본) · 「구성 중」 없음", len(texts) == want and not any("구성 중" in t for t in texts)
          and "부서 제출" in texts[0], f"{len(texts)}/{want}")
    # 8) 홈 · 목록
    r = c.get("/home", params={"role": "p"})
    check("M11 — 홈(기획): 공유회 자료 · 팀장 정보회의 자료 → 스튜디오", f"/studio/{sid}" in r.text and f"/studio/{eid}" in r.text and "부서 제출" in r.text)
    r = c.get("/meetings")
    check("M11 — 회의 목록: 발행한 회의는 「보기 →」", f'href="/meetings/{sid}"' in r.text and "보기 →" in r.text)
    r = c.get("/meetings/999999")
    check("M11 — 없는 회의 보기는 404", r.status_code == 404)


def t_events(c) -> None:
    """결정 ⑦ 첫 조각 — 사실 칸 변경은 block_event 에 이전→이후·어디서(작업대/부서/공유회/팀장)로 남는다."""
    from sqlalchemy import select
    from app import models as m
    from app.db import SessionLocal
    from app.services import events
    with SessionLocal() as s:
        b = s.scalar(select(m.Block).where(m.Block.block_type.in_(("issue", "problem"))).limit(1))
        mt = s.scalar(select(m.Meeting).where(m.Meeting.kind == "dept").limit(1))
        bid, mid = b.id, (mt.id if mt else None)
        n0 = len(s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid)).all())
    r = c.post(f"/api/issues/{bid}/field", json={"field": "cause_text", "value": "결정7 원인 A"})
    check("결정⑦ — 작업대에서 원인 저장", r.status_code == 200 and r.json().get("ok"), r.text[:120])
    r = c.post(f"/api/issues/{bid}/field", json={"field": "cause_text", "value": "결정7 원인 B", "meeting_id": mid})
    check("결정⑦ — 스튜디오 사실 칸에서 원인 저장", r.status_code == 200 and r.json().get("ok"), r.text[:120])
    c.post(f"/api/issues/{bid}/field", json={"field": "cause_text", "value": "결정7 원인 B", "meeting_id": mid})   # 같은 값
    with SessionLocal() as s:
        evs = s.scalars(select(m.BlockEvent).where(m.BlockEvent.block_id == bid).order_by(m.BlockEvent.id)).all()[n0:]
        check("결정⑦ — 바뀐 2번만 기록(같은 값은 기록 안 함)", len(evs) == 2, str(len(evs)))
        if len(evs) == 2:
            a, z = evs
            check("결정⑦ — 첫 기록: 작업대 · 사실변경 · 원인", (a.stage, a.kind, a.field) == ("작업대", "사실변경", "cause_text"), f"{a.stage} {a.kind} {a.field}")
            check("결정⑦ — 둘째 기록: 부서 단계 · 회의 id · 이전→이후", z.stage == ("부서" if mid else "작업대") and z.meeting_id == mid
                  and z.before == "결정7 원인 A" and z.after == "결정7 원인 B", f"{z.stage} {z.meeting_id} {z.before}→{z.after}")
        check("결정⑦ — 관계 값에 파생·합쳐짐", {"파생", "합쳐짐"} <= set(events.LINK_RELATIONS))
        try:
            events.record(s, bid, "엉뚱함"); ok = False
        except ValueError:
            ok = True
        check("결정⑦ — 모르는 기록 종류는 거부", ok)
        s.rollback()
    page = c.get(f"/issues?id={bid}").text
    check("결정⑦ — 이슈 화면 「흐름」에 보임(15-6 에서 주차 × 단계로 묶었다)",
          "흐름 — 주차 × 단계" in page and "결정7 원인 B" in page)


def t_storage(c) -> None:
    """결정 ① 4-a — NAS 위 SQLite 하나: DELETE 저널·busy_timeout(WAL 금지), 매일 첫 실행 백업 + 무결성 점검."""
    from datetime import date as _date
    from sqlalchemy import text
    from config import paths as pc
    from app import settings as _settings
    from app.db import engine
    from app.services import db_guard
    with engine.connect() as cn:
        jm = cn.execute(text("PRAGMA journal_mode")).scalar()
        bt = cn.execute(text("PRAGMA busy_timeout")).scalar()
    check("결정① — journal_mode = delete (WAL 아님)", str(jm).lower() == "delete", str(jm))
    check("결정① — busy_timeout = 설정값", int(bt) == _settings.DB_BUSY_TIMEOUT_MS, str(bt))
    bdir = pc.get_backup_dir()
    g = db_guard.daily(pc.db_path(), bdir, today=_date(2030, 1, 2))
    check("결정① — 오늘 첫 실행 백업 생성 + 무결성 ok", g["made"] and g["backup"].exists() and g["integrity"] == "ok", repr(g))
    g2 = db_guard.daily(pc.db_path(), bdir, today=_date(2030, 1, 2))
    check("결정① — 같은 날 두 번째는 아무것도 안 함", not g2["made"])
    for d in range(1, 20):                                   # 오래된 백업 정리 — KEEP 개만 남김
        (bdir / f"meeting-2029{d:04d}.db").write_bytes(b"x")
    db_guard.daily(pc.db_path(), bdir, today=_date(2030, 1, 3))
    left = sorted(p.name for p in bdir.glob("meeting-*.db"))
    check(f"결정① — 백업은 최근 {_settings.DB_BACKUP_KEEP}개만", len(left) == _settings.DB_BACKUP_KEEP and left[-1] == "meeting-20300103.db", f"{len(left)}")
    check("결정① — 반쯤 쓴 백업(.tmp) 남지 않음", not list(bdir.glob("*.tmp")))
    # 4-b 잠금 파일 — 쓰기 트랜잭션 동안만, 끝나면 없음
    import os as _os
    import time as _time
    from sqlalchemy import func, select
    from app import models as m
    from app.db import lock_path
    from app.services import nas_lock
    lp = lock_path()
    bid = None
    from app.db import SessionLocal
    with SessionLocal() as s:
        bid = s.scalar(select(m.Block.id).where(m.Block.block_type.in_(("issue", "problem"))).limit(1))
    r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "잠금 시험 조치"})
    check("결정① 4-b — 저장은 잠금을 잡았다 풀어 잠금 파일이 남지 않음", r.status_code == 200 and not lp.exists(), r.text[:120])
    lp.write_text("다른PC pid=1 2026-11-13 15:50:00", encoding="utf-8")       # 다른 PC 가 쓰는 중
    saved_wait = _settings.DB_LOCK_WAIT_SEC
    _settings.DB_LOCK_WAIT_SEC = 0
    try:
        r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "잠금 중 저장"})
        check("결정① 4-b — 다른 PC 가 잠금 중이면 503 + 누가 쓰는지 안내", r.status_code == 503 and "다른 PC 가 저장하는 중" in r.text and "다른PC" in r.text, r.text[:160])
        with SessionLocal() as s:
            check("결정① 4-b — 잠금 중 저장은 반영 안 됨", s.get(m.Block, bid).action_text == "잠금 시험 조치")
        old = _time.time() - _settings.DB_LOCK_STALE_SEC - 5                     # 오래된 잠금 → 정리하고 저장
        _os.utime(lp, (old, old))
        r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "주인 없는 잠금 정리 뒤 저장"})
        check("결정① 4-b — 주인 없는(오래된) 잠금은 정리하고 저장", r.status_code == 200 and not lp.exists(), r.text[:120])
    finally:
        _settings.DB_LOCK_WAIT_SEC = saved_wait
        nas_lock.release(lp)
    nas_lock.acquire(lp)
    try:
        nas_lock.acquire(lp, wait_sec=0.2)
        ok = False
    except nas_lock.LockBusy:
        ok = True
    nas_lock.release(lp)
    check("결정① 4-b — 같은 잠금을 두 번 잡을 수 없음(기다림 한도 뒤 LockBusy)", ok and not lp.exists())
    # 4-b AI 응답 대기 동안 잠금을 쥐지 않음 — 앞 단계 저장은 먼저 확정, 호출 로그는 끝에 한 번
    from modules import llm_client as _llm
    seen: list[bool] = []

    def _probe(task, system, user, timeout):
        seen.append(lp.exists())
        raise _llm.ProviderError("시험 실패")
    _llm.PROVIDERS["probe"] = _probe
    try:
        with SessionLocal() as s:
            b = s.get(m.Block, bid)
            b.action_text = "AI 앞 단계 저장"
            s.flush()                                              # 잠금 잡힘
            held = lp.exists()
            res = _llm.complete_json("probe", "s", "u", {"type": "object"}, session=s, chain=["probe", "probe"])
            mid_lock = lp.exists()
            s.commit()
        with SessionLocal() as s:
            kept = s.get(m.Block, bid).action_text
            logs = s.scalar(select(func.count()).select_from(m.LlmCallLog).where(m.LlmCallLog.task == "probe"))
    finally:
        _llm.PROVIDERS.pop("probe", None)
    check("결정① 4-b — AI 호출 전 잠금을 풀어 응답 대기 중 잠금 파일 없음",
          held and seen == [False, False] and not mid_lock and res.data is None, f"held={held} seen={seen} mid={mid_lock}")
    check("결정① 4-b — AI 가 실패해도 앞 단계 저장은 남고 호출 로그 2건 기록", kept == "AI 앞 단계 저장" and logs == 2 and not lp.exists(), f"{kept} {logs}")
    # 4-b 판 번호 — 화면이 본 판으로 저장, 그 사이 남이 고쳤으면 409
    with SessionLocal() as s:
        v0 = s.get(m.Block, bid).row_version or 0
    r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "판 번호 시험 1", "base_version": v0})
    check("결정① 판 번호 — 맞는 판으로 저장하면 +1 돌려줌", r.status_code == 200 and r.json().get("row_version") == v0 + 1, r.text[:120])
    r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "남이 본 옛 판으로 저장", "base_version": v0})
    check("결정① 판 번호 — 옛 판으로 저장하면 409 충돌 + 새로 불러오라는 안내", r.status_code == 409 and r.json().get("conflict")
          and "다른 사람이 먼저 고쳤습니다" in r.json().get("err", "") and r.json().get("row_version") == v0 + 1, r.text[:160])
    with SessionLocal() as s:
        check("결정① 판 번호 — 충돌한 저장은 반영 안 됨", s.get(m.Block, bid).action_text == "판 번호 시험 1")
    page = c.get(f"/issues?id={bid}").text
    check("결정① 판 번호 — 이슈 화면이 지금 판 번호를 들고 있음", f'data-ver="{v0 + 1}"' in page)
    from app.main import app as _app
    keep = getattr(_app.state, "db_guard", None)
    _app.state.db_guard = {"integrity": "*** in database main ***\nPage 3 is never used"}
    try:
        r = c.post(f"/api/issues/{bid}/field", json={"field": "action_text", "value": "깨진 DB 에 저장"})
        check("결정① 4-b — 무결성 실패면 읽기 전용(쓰기 503 + 백업으로 되돌리는 법)", r.status_code == 503 and "backups/" in r.text, r.text[:120])
        check("결정① 4-b — 읽기 전용이어도 화면은 열림", c.get("/home").status_code == 200)
    finally:
        _app.state.db_guard = keep


def t_store(c) -> None:
    """결정 ⑩ M17 S2 — 소유자별 파일 가르기 + 합쳐 보이는 읽기 뷰 (`modules/store.py`).

    single 모드(기본)는 지금 그대로여야 하고, split 모드에서는 파일이 갈리면서도
    **기존 쿼리가 수식 없이 그대로 도는지**를 본다. 발견 1(기준정보)·발견 3(report_item)도 여기서.
    """
    import sqlite3
    import tempfile as _tf

    from sqlalchemy import text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from app.services import central as _central
    from app.services import studio as _st
    from modules import store

    # ── ① 소유자 지도가 표를 빠짐없이·겹치지 않게 덮는다 ──
    all_t = set(appdb.Base.metadata.tables)
    split = set(store.SPLIT_TABLES)
    mapped = store.SHARED_ONLY | store.DEPT_ONLY | split
    dup = (store.SHARED_ONLY & store.DEPT_ONLY) | (store.SHARED_ONLY & split) | (store.DEPT_ONLY & split)
    check("S2 — 소유자 지도가 모든 표를 덮는다(빠진 표 없음)", mapped == all_t, repr(sorted(all_t ^ mapped)))
    check("S2 — 한 표는 소유자 한 묶음에만 든다", not dup, repr(sorted(dup)))

    # ── ② single 모드(기본) = 지금까지와 같다 ──
    check("S2 — MEETING_OWNER 가 없으면 single 모드이고 파일은 meeting.db 하나",
          store.mode() == "single" and paths.db_path().name == "meeting.db", f"{store.mode()} / {paths.db_path().name}")
    check("S2 — single 모드는 쓰기를 막지 않는다(한 PC 반입·지금 동작)",
          store.may_write_masters() and store.may_write("D3") and _st.may_edit(m.Meeting(kind="dept", owner_dept_id="D9")))

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_store_"))
    eng = None
    try:
        os.environ["MEETING_OWNER"] = "D3"          # 자재부 PC 라고 가정
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_DATA_PATH"] = str(tmp)
        paths.invalidate_cache()

        # ── ③ split 모드의 파일 구성 ──
        atts = store.attachments()
        check("S2 — MEETING_OWNER 를 주면 split 모드, 엔진은 빈 닻 파일을 연다",
              store.is_split() and paths.db_path().name == paths.STORE_MAIN_NAME, str(paths.db_path()))
        check("S2 — 평소 붙이는 파일은 2개(내 부서 + 공용, ATTACH 한도 10 안)",
              len(atts) == 2 and [s for s, _ in atts] == [store.SCHEMA_DP, store.SCHEMA_CO], repr(atts))

        store.prepare()
        dp_path, co_path = (p for _, p in atts)
        def names(p):
            return {r[0] for r in sqlite3.connect(p).execute("SELECT name FROM sqlite_master WHERE type='table'")}
        dp_t, co_t = names(dp_path), names(co_path)
        check("S2 — 부서 파일에는 부서 표 + 양쪽 표만 (공용 표 week 는 없다)",
              dp_t == set(store.DEPT_ONLY) | split, repr(sorted(dp_t ^ (set(store.DEPT_ONLY) | split))))
        check("S2 — 공용 파일에는 공용 표 + 양쪽 표만 (부서 표 block 은 없다)",
              co_t == set(store.SHARED_ONLY) | split, repr(sorted(co_t ^ (set(store.SHARED_ONLY) | split))))
        check("S2 — 닻 파일에는 표를 만들지 않는다(표가 생기면 수식 없는 이름이 거기로 간다)",
              not names(paths.db_path()), repr(names(paths.db_path())))

        # ── ④ 쓰기 라우팅 — 양쪽에 나뉘는 표만 내 파일로 수식한다 ──
        check("S2 — 양쪽 표에 쓰는 문장은 내 파일을 가리키게 고친다",
              store.route_write("INSERT INTO alias (text) VALUES (?)").startswith("INSERT INTO dp.alias")
              and store.route_write('UPDATE report_item SET line=? WHERE report_item.id = ?').startswith("UPDATE dp.report_item")
              and store.route_write("DELETE FROM report_item_block WHERE x=1").startswith("DELETE FROM dp.report_item_block"),
              store.route_write("INSERT INTO alias (text) VALUES (?)"))
        check("S5 — 소유자가 하나인 표도 그 소유자 파일로 수식한다(합본이 붙으면 모든 표에 뷰가 생긴다)",
              store.route_write("INSERT INTO block (id) VALUES (?)") == "INSERT INTO dp.block (id) VALUES (?)"
              and store.route_write("INSERT INTO week (id) VALUES (?)") == "INSERT INTO co.week (id) VALUES (?)")
        check("S2 — 읽기 문장과 이미 수식된 문장은 그대로 둔다",
              store.route_write("SELECT * FROM alias") == "SELECT * FROM alias"
              and store.route_write("INSERT INTO co.alias (text) VALUES (?)") == "INSERT INTO co.alias (text) VALUES (?)")
        odd = ""
        try:
            store.prepare_statement("WITH x AS (SELECT 1) INSERT INTO hull (id) VALUES ('SN1')")
        except store.StoreReadOnly as e:
            odd = str(e)
        check("S2 — 표 이름을 집지 못한 쓰기 문장은 가드를 비껴가지 못한다(닫고 알린다)",
              "쓰기 문장" in odd and store.prepare_statement("SELECT 1") == "SELECT 1", odd[:100])
        reads = ("SELECT * FROM block WHERE title = 'UPDATE 예정'",
                 "WITH x AS (SELECT 1) SELECT * FROM x",
                 "SELECT * FROM block ORDER BY id")
        check("S2 — 읽기 문장은 그 그물에 걸리지 않는다(본문에 UPDATE 라는 말이 있어도)",
              not any(store.looks_like_write(q) for q in reads)
              and all(store.prepare_statement(q) == q for q in reads))

        # ── ⑤ 수식 없는 기존 쿼리가 그대로 돈다 (읽기는 합침 뷰, 쓰기는 소유자 파일) ──
        eng = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(eng)
        with eng.begin() as cn:
            check("S2 — split 모드는 파일을 넘는 외래키 검사를 끈다(SQLite 가 못 본다)",
                  int(cn.execute(text("PRAGMA foreign_keys")).scalar()) == 0)
            cn.execute(text("INSERT INTO week (id, start_date, end_date) "
                            "VALUES ('2026-W43', '2026-10-19', '2026-10-25')"))
            cn.execute(text("INSERT INTO block (id, block_type, title, owner_department_id, created_week_id, status, "
                            "body, row_version, origin, draft_state, cause_text, action_text, decision_needed, "
                            "important, due_event, alert_off_reason) "
                            "VALUES ('ISS-S2-1', 'issue', '소유자 가르기 시험', 'D3', '2026-W43', '진행', "
                            "'', 0, 'memo', 'none', '', '', '', 0, '', '')"))
        check("S2 — 수식 없는 쓰기가 소유자 파일로 간다(week→공용 · block→부서)",
              sqlite3.connect(co_path).execute("SELECT count(*) FROM week").fetchone()[0] == 1
              and sqlite3.connect(dp_path).execute("SELECT count(*) FROM block").fetchone()[0] == 1)
        # 기준정보는 공용 PC 가 쓴 것을 읽을 뿐이다 — 공용 파일에 직접 넣어 둔다(게시된 판을 읽는 모양)
        sqlite3.connect(co_path).executescript(
            "INSERT INTO department (id, name, code, order_no) VALUES ('D3', '자재부', 'MAT', 30);")
        with eng.connect() as cn:
            joined = cn.execute(text("SELECT b.title, d.name FROM block b JOIN department d "
                                     "ON d.id = b.owner_department_id")).all()
        check("S2 — 파일을 넘는 조인이 수식 없이 된다(기존 SQL·화면이 그대로 돈다)",
              joined == [("소유자 가르기 시험", "자재부")], repr(joined))

        with _Session(eng) as s:                       # ORM 이 만든 INSERT 도 라우팅을 탄다
            s.add(m.Alias(text="DG2", target_kind="equipment", target_id="EQ-1"))
            s.commit()
        sqlite3.connect(co_path).executescript(                 # 공용 쪽이 더한 별칭(기획 PC 가 쓴 것)
            "INSERT INTO alias (id, text, target_kind, target_id, source) VALUES (1001, 'CP', 'equipment', 'EQ-2', 'seed');")
        check("S2 — 양쪽 표는 내 파일에 쌓인다(부서가 더한 별칭은 부서 파일로)",
              sqlite3.connect(dp_path).execute("SELECT count(*) FROM alias").fetchone()[0] == 1)
        with _Session(eng) as s:
            n = s.query(m.Alias).count()
            texts = sorted(x.text for x in s.query(m.Alias))
        check("S2 — 합침 뷰가 두 파일의 줄을 한 표처럼 보여 준다", n == 2 and texts == ["CP", "DG2"], f"{n} {texts}")
        # S4 — 새 정수 PK 는 **소유자마다 다른 띠**에서 뽑는다(파일마다 1 부터 늘어 겹치던 것, S2 인계)
        mine_id = sqlite3.connect(dp_path).execute("SELECT id FROM alias").fetchone()[0]
        check("S4 — 새 정수 PK 는 소유자 띠 안에서 받는다(두 PC 가 같은 번호를 쓰지 않는다)",
              store.pk_base() < mine_id < store.pk_base() + store.PK_BAND
              and store.band_index("D3") != store.band_index("D4") != store.band_index(store.SHARED)
              and store.PK_BAND > store.ID_BAND * 100, f"{mine_id} / 띠 {store.band_index('D3')}")
        # 옛 파일(S4 앞에 만든 것·S5 가 가른 것)에는 작은 id 가 남아 있다 — 합침 뷰의 밴드가 그 둘을 갈라 둔다
        sqlite3.connect(co_path).executescript(
            "INSERT INTO alias (id, text, target_kind, target_id, source) VALUES (1, 'DUP', 'equipment', 'EQ-3', 'seed');")
        with _Session(eng) as s:
            rows = {x.id: x.text for x in s.query(m.Alias)}
        check("S2 — 두 파일의 옛 id 가 겹쳐도 합침 뷰에서 갈라져 보인다(한 줄로 접히지 않는다)",
              len(rows) == 3 and rows.get(mine_id) == "DG2" and rows.get(1 + store.ID_BAND * 2) == "DUP", repr(rows))
        stale = ""
        try:                    # 남의 줄을 고치려 하면 내 줄을 덮지 않고 **쓰기 전에** 막힌다(S6 그물)
            with _Session(eng) as s:
                other = s.get(m.Alias, 1 + store.ID_BAND * 2)
                other.target_id = "덮어쓰기 시도"
                s.commit()
        except Exception as e:  # noqa: BLE001 — S2·S4 에서는 StaleDataError(0행), S6 부터 StoreReadOnly
            stale = f"{type(e).__name__}: {e}"
        check("S6 — 남의 파일 줄을 고치면 내 줄을 덮지 않고 **쓰기 전에** 한국어로 막힌다(옛 0행 StaleDataError 대신)",
              "읽기만" in stale and "다른 PC" in stale
              and sqlite3.connect(dp_path).execute(
                  f"SELECT target_id FROM alias WHERE id={mine_id}").fetchone()[0] == "EQ-1",
              stale)

        # ── ⑥ 발견 1 — 기준정보는 공용 소유자 PC 한 대만 ──
        with _Session(eng) as s:
            rep = _central.sync_hulls(s)
            hulls = s.execute(text("SELECT count(*) FROM hull")).scalar()
        check("S2 발견1 — 부서 PC 는 기준정보를 쓰지 않는다(동기화를 건너뛰고 「읽기만」 사유를 준다)",
              not rep.ok and "읽기만" in rep.reason and not rep.created and hulls == 0, repr(rep.reason))
        check("S2 발견1 — 설정 화면이 보는 상태에 읽기 가능 여부가 담긴다",
              _central.status()["writable"] is False and store.status()["mode"] == "split", repr(store.status()["owner"]))
        blocked = ""
        try:
            with eng.begin() as cn:
                cn.execute(text("INSERT INTO hull (id, stage) VALUES ('SN9999', '진수 전')"))
        except Exception as e:  # noqa: BLE001 — StoreReadOnly 가 드라이버 예외로 감싸진다
            blocked = str(e)
        check("S2 발견1 — 부서 PC 가 기준정보 표에 쓰려 하면 거기서 멈춘다(남의 공용 파일에 조용히 들어가지 않는다)",
              "읽기만" in blocked and not sqlite3.connect(co_path).execute(
                  "SELECT count(*) FROM hull").fetchone()[0], blocked[:140])
        with eng.begin() as cn:                                   # app_setting 은 부서 화면도 쓴다 — 막지 않는다
            cn.execute(text("INSERT INTO app_setting (key, value) VALUES ('metric_range_weeks:D3', '6')"))
        check("S6 — app_setting 은 키마다 주인이 갈려(㉰) 부서 값은 **내 파일**에 담긴다(막지 않는다)",
              sqlite3.connect(dp_path).execute("SELECT count(*) FROM app_setting").fetchone()[0] == 1
              and not sqlite3.connect(co_path).execute("SELECT count(*) FROM app_setting").fetchone()[0],
              repr(store.setting_owner("metric_range_weeks:D3")))

        # ── ⑦ 발견 3 — report_item 소유자 = 회의의 owner_dept_id ──
        dept_mt, share_mt = m.Meeting(kind="dept", owner_dept_id="D3"), m.Meeting(kind="share", owner_dept_id=None)
        other_mt = m.Meeting(kind="dept", owner_dept_id="D5", title="남의 부서 자료")
        check("S2 발견3 — 회의자료 줄의 소유자는 회의의 owner_dept_id (비면 공용)",
              _st.item_owner(dept_mt) == "D3" and _st.item_owner(share_mt) == store.SHARED
              and store.report_item_owner("  ") == store.SHARED)
        check("S2 발견3 — 내 부서 자료는 고치고, 공유회·남의 부서 자료는 고치지 않는다",
              _st.may_edit(dept_mt) and not _st.may_edit(share_mt) and not _st.may_edit(other_mt))
        try:
            _st._require_editable(other_mt)
            blocked = ""
        except _st.StudioError as e:
            blocked = str(e)
        check("S2 발견3 — 남의 자료를 고치려 하면 한국어 사유로 막는다(S4 에서 「요청」으로 안내)",
              "읽기만" in blocked and "남의 부서 자료" in blocked, blocked[:120])
        check("S2 — 공유회 자료 자동 채움은 소유자가 아닌 PC 에서 조용히 넘어간다(화면을 열 때 불린다)",
              _st.sync_share(_Session(eng), share_mt) == 0)

        # ── ⑧ 공용 소유자 PC 로 바꾸면 기준정보를 쓸 수 있다 ──
        os.environ["MEETING_OWNER"] = "공용"
        os.environ["MEETING_DEPT"] = "D3"
        check("S2 — 공용 소유자 PC 는 기준정보를 쓰고, 쓰는 파일이 공용 파일이다",
              store.may_write_masters() and store.own_schema() == store.SCHEMA_CO
              and store.dept_key() == "D3" and not store.may_write("D3"))
        check("S5 — 아직 받은 것이 없으면 합본을 붙이지 않는다(붙이는 것은 내 파일 둘뿐)",
              store.combined_attachment() is None and len(store.read_attachments()) == 2
              and paths.combined_db_path("20261130-120000").name == "_combined-20261130-120000.db")
        check("S2 — MEETING_DEPT 없는 공용 PC 도 부서 표가 있는 파일 하나는 붙인다(이름은 ASCII)",
              store.dept_file_name(store.SHARED) == "dept-none"
              and all(p.name.isascii() for _, p in store.attachments()), repr(store.attachments()))

        # ── ⑨ 결정 ⑩ 의 핵심 — 쓰는 파일은 **절대 NAS 가 아니다** ──
        os.environ["MEETING_DATA_PATH"] = "\\\\nas01\\공유\\meeting"
        paths.invalidate_cache()
        sd, how = paths.store_dir_choice()
        check("S2 — 데이터 폴더가 NAS 여도 소유자별 파일은 로컬에 둔다(NAS 위 DB 를 여럿이 열면 결정 ① 로 되돌아간다)",
              not paths.is_network_path(sd) and "로컬" in how, f"{sd} / {how}")
        os.environ["MEETING_STORE_PATH"] = str(tmp / "강제")
        paths.invalidate_cache()
        check("S2 — MEETING_STORE_PATH 로 쓰는 폴더를 못 박을 수 있다",
              paths.store_dir_choice()[0] == tmp / "강제")
        os.environ["MEETING_STORE_PATH"] = "\\\\nas01\\공유\\store"   # 못 박은 값이라도 NAS 면 따르지 않는다
        paths.invalidate_cache()
        sd2, how2 = paths.store_dir_choice()
        check("S2 — MEETING_STORE_PATH 가 네트워크 경로면 따르지 않고 로컬로 간다",
              not paths.is_network_path(sd2) and "MEETING_STORE_PATH" not in how2, f"{sd2} / {how2}")
        os.environ.pop("MEETING_STORE_PATH", None)

        # ── ⑩ import 순서에 걸리지 않는다(app.models 를 app.db 보다 먼저 불러도 뜬다) ──
        import subprocess
        env = dict(os.environ, MEETING_OWNER="D3", MEETING_DATA_PATH=str(tmp / "순서"),
                   PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-c", "import app.models; import app.db; app.db.init_db()"],
                           cwd=str(Path(__file__).resolve().parent), env=env, capture_output=True, text=True)
        check("S2 — split 모드에서 app.models 를 먼저 import 해도 죽지 않는다(합침 뷰는 첫 연결 때 만든다)",
              p.returncode == 0, (p.stderr or "")[-200:])
    finally:
        if eng is not None:
            eng.dispose()
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()


def t_publish(c) -> None:
    """결정 ⑩ M17 S3 — 게시(로컬 → 게시 폴더, `.tmp` → 이름 바꾸기 · 판 보관 · 끊김 내성)와
    `db_guard` 가 **진짜 소유자 파일**을 보는지(S2 인계: 빈 닻 파일을 보면 「무결성 ok」가 거짓 안심이다).

    판 보관 간격(시간당 한 판 + 날마다 한 판)은 S4 에서 사용자 결정으로 바뀌었다 — 여기서 함께 본다."""
    import sqlite3
    from datetime import datetime as _dt
    from datetime import timedelta as _td
    import tempfile as _tf
    from datetime import date as _date

    import config.paths as paths
    from app import settings as app_settings
    from app.services import db_guard
    from modules import store

    # ── ① single 모드(기본) — 게시할 것이 없다 ──
    check("S3 — single 모드는 게시하지 않는다(올릴 소유자 파일이 없다)",
          store.own_file() is None and store.publish(force=True)["skipped"] and "단독" in store.publish_status()["text"],
          repr(store.publish_status()["text"]))
    check("S3 — single 모드는 지금처럼 쓰기 잠금(결정 ① 4-b)을 쓴다", app_settings._db_lock_on())

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_pub_"))
    try:
        os.environ["MEETING_OWNER"] = "D3"                      # 자재부 PC
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_STORE_PATH"] = str(tmp / "local")   # 쓰는 폴더(로컬) — 끊김을 흉내 내도 안 움직인다
        os.environ["MEETING_DATA_PATH"] = str(tmp / "nas")      # 게시 폴더(사내망이면 NAS)
        paths.invalidate_cache()
        store.prepare()
        name, src = store.own_file()
        check("S3 — 게시 대상은 내 소유자 파일 하나뿐이다(부서 PC 는 공용 파일을 올리지 않는다)",
              name == "dept-D3" and src.exists()
              and {s for s, _ in store.attachments()} == {store.SCHEMA_DP, store.SCHEMA_CO}, name)
        check("S3 — split 모드는 쓰기 잠금을 쓰지 않는다(NAS 가 끊겨도 입력이 죽지 않게)",
              not app_settings._db_lock_on())
        check("S3 — split 모드 백업은 로컬 store 폴더 안이다(PC 마다 같은 이름으로 NAS 에 쌓으면 서로 덮는다)",
              not paths.is_network_path(paths.get_backup_dir())
              and paths.get_backup_dir().parent == paths.get_store_dir(), str(paths.get_backup_dir()))

        # ── ② 첫 게시 — 완결된 판만 보인다 ──
        r1 = store.publish()
        dst = paths.published_db_path(name)
        check("S3 — 저장한 것이 게시 폴더로 올라간다", r1["ok"] and r1["published"] == [name] and dst.exists(), repr(r1))
        check("S3 — 게시 중간 상태가 남지 않는다(.tmp → os.replace)",
              not list(dst.parent.glob("*.tmp")) and not list(src.parent.glob("*.publish.tmp")),
              repr([q.name for q in dst.parent.glob("*")]))
        con = sqlite3.connect(str(dst))
        integ = con.execute("PRAGMA integrity_check").fetchone()[0]
        ntab = con.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        con.close()
        check("S3 — 게시된 파일은 열어서 바로 읽히는 완결된 판이다", integ == "ok" and ntab > 10, f"{integ} / {ntab}")
        st1 = store.publish_status()
        check("S3 — 화면에 보여 줄 「마지막 게시 시각」이 있다",
              "마지막 게시" in st1["text"] and not st1["pending"] and st1["at"], repr(st1["text"]))

        r2 = store.publish()
        check("S3 — 바뀐 것이 없으면 다시 올리지 않는다", r2["ok"] and not r2["published"] and r2["skipped"], repr(r2))

        # ── ③ 판 보관 — 게시마다 직전 판이 쌓인다(이것이 백업 역할) ──
        def bump(n):
            os.utime(src, (src.stat().st_atime, src.stat().st_mtime + 60 * n))   # 다시 저장한 것처럼
        vdir = paths.get_publish_versions_dir()
        bump(1)
        r3 = store.publish()
        check("S3 — 게시할 때마다 직전 판이 쌓인다(판 보관 = 백업)",
              r3["ok"] and len(list(vdir.glob(f"{name}-*.db"))) == 1, repr([q.name for q in vdir.glob('*')]))
        # 판 보관은 개수가 아니라 **간격**이다(2026-11-30 사용자 결정) — 같은 시간대는 한 판, 같은 날은 한 판.
        # 올린 시각은 `when` 으로 준다(판 이름이 그것으로 정해진다).
        base = _dt(2026, 12, 25, 9, 0, 0)   # 오늘(11/30)보다 뒤 — 앞서 올린 판과 섞이지 않게
        for i in range(1, 5):                       # 같은 시간대(09시)에 네 번 더 올린다
            bump(10 + i)
            store.publish(when=base + _td(minutes=7 * i))
        same_hour = sorted(q.name for q in vdir.glob(f"{name}-20261225-09*.db"))
        check("S4 — 같은 시간에 여러 번 게시해도 그 시간대 판은 하나만 남는다(그 시간의 마지막 모습)",
              len(same_hour) == 1 and same_hour[0].endswith("-20261225-092800.db"), repr(same_hour))
        for h in (10, 11, 12):                      # 시간대를 넘기며 올린다
            bump(20 + h)
            store.publish(when=base.replace(hour=h))
        hourly = sorted(q.name for q in vdir.glob(f"{name}-20261225-*.db"))
        check("S4 — 시간대마다 한 판은 남는다(최근 시간대부터)", len(hourly) == 4, repr(hourly))
        bump(60)                                    # 시간대 둘만 남기면 그 앞은 날마다 한 판
        store.publish(when=base.replace(day=26, hour=9), hours=2, days=30)
        left = sorted(q.name for q in vdir.glob(f"{name}-*.db"))
        stamps = [x[-18:-3] for x in left]              # 이름 끝 「YYYYmmdd-HHMMSS」
        check("S4 — 시간대 수를 넘기면 그 앞은 날마다 한 판만 남는다(최근 시간대 둘 + 앞선 날 하나씩)",
              stamps[-2:] == ["20261225-120000", "20261226-090000"]
              and len({x[:8] for x in stamps}) == len(stamps) == 3, repr(left))
        bump(70)                                    # 날 수까지 넘기면 오래된 날이 빠진다
        store.publish(when=_dt(2026, 12, 27, 9, 0, 0), hours=1, days=1)
        left2 = sorted(q.name for q in vdir.glob(f"{name}-*.db"))
        check("S4 — 날 수를 넘기면 오래된 날 판이 빠진다", len(left2) == 1 and "20261227" in left2[0], repr(left2))
        keep_odd = vdir / "사람이둔파일.db"
        other = vdir / f"{name}-다른소유자-20261225-100000.db"     # 접두가 겹치는 남의 판
        keep_odd.write_bytes(b"x")
        other.write_bytes(b"x")
        store.prune_versions(name, 1, 1)
        check("S4 — 이름 모양을 모르는 파일과 접두가 겹치는 남의 판은 판 정리가 손대지 않는다",
              keep_odd.exists() and other.exists())
        keep_odd.unlink()
        other.unlink()
        before_all = sorted(q.name for q in vdir.glob(f"{name}-*.db"))
        check("S4 — 판 보관을 끄면(0+0) 새로 남기지 않을 뿐 **이미 있는 판은 지우지 않는다**",
              store.prune_versions(name, 0, 0) == []
              and sorted(q.name for q in vdir.glob(f"{name}-*.db")) == before_all, repr(before_all))
        yr = [Path(f"{name}-20261231-230000.db"), Path(f"{name}-20270101-000000.db"),
              Path(f"{name}-20270101-005900.db")]
        keeps, drops = store.versions_keep_drop(yr, 2, 1)
        check("S4 — 해가 바뀌어도 시간대·날 구분이 맞다(이름순 = 시간순)",
              [q.name for q in keeps] == [yr[2].name, yr[0].name] and [q.name for q in drops] == [yr[1].name],
              f"{[q.name for q in keeps]} / {[q.name for q in drops]}")
        check("S3 — 판 보관 폴더에도 반쯤 쓴 파일이 없다", not list(vdir.glob("*.tmp")))

        # ── ④ 끊김 — 죽지 않고 로컬에 남는다 ──
        (tmp / "blocker").write_text("파일이라서 폴더가 될 수 없다", encoding="utf-8")
        os.environ["MEETING_DATA_PATH"] = str(tmp / "blocker" / "meeting")      # NAS 가 안 보이는 상황
        paths.invalidate_cache()
        bump(9)
        r4 = store.publish()
        check("S3 — 게시 폴더가 안 보이면(끊김·권한) 죽지 않고 사유만 남긴다",
              not r4["ok"] and r4["failed"] and not r4["published"], repr(r4["failed"])[:140])
        check("S3 — 끊긴 동안에도 로컬 입력은 그대로다", src.exists() and src.stat().st_size > 0)
        st2 = store.publish_status()
        check("S3 — 밀려 있다는 것이 화면에 보인다",
              st2["pending"] and "밀려" in st2["text"] and st2["last_error"], repr(st2["text"])[:140])

        # ── ⑤ 다시 붙으면 밀린 것이 올라간다 ──
        os.environ["MEETING_DATA_PATH"] = str(tmp / "nas")
        paths.invalidate_cache()
        before = dst.stat().st_mtime_ns
        r5 = store.publish()
        check("S3 — 다시 붙이면 밀린 것이 올라간다",
              r5["ok"] and r5["published"] == [name] and dst.stat().st_mtime_ns != before, repr(r5)[:140])
        check("S3 — 올린 뒤에는 밀린 것이 없다", not store.publish_status()["pending"])

        # ── ⑥ 리뷰 지적 — 깨진 사본은 올리지 않는다(올리면 게시 폴더의 좋은 판이 밀려난다) ──
        keep_bytes = src.read_bytes()
        before_pub = dst.read_bytes()
        nver = len(list(vdir.glob(f"{name}-*.db")))
        src.write_bytes(b"this is not a database" * 50)
        r6 = store.publish(force=True)
        check("S3 — 로컬 파일이 깨졌으면 예외 없이 사유만 돌려주고 올리지 않는다(sqlite3 오류도 받는다)",
              not r6["ok"] and r6["failed"] and "깨져" in r6["failed"][0]["reason"], repr(r6["failed"])[:160])
        check("S3 — 깨진 것을 올리지 않으니 게시 폴더의 직전 판과 판 보관이 그대로다",
              dst.read_bytes() == before_pub and len(list(vdir.glob(f"{name}-*.db"))) == nver)
        check("S3 — 깨진 게시 뒤에도 사유가 화면에 남는다", "깨져" in store.publish_status()["last_error"])
        src.write_bytes(keep_bytes)

        # ── ⑦ 리뷰 지적 — 이름 바꾸기가 실패하면 판 보관에 같은 판이 쌓이지 않는다 ──
        nver = len(list(vdir.glob(f"{name}-*.db")))
        real_replace = store.os.replace
        def _no_replace(a, b):
            if str(a).endswith(".tmp") and ".db." in str(a):    # S4 에서 .tmp 이름에 차례 토큰이 붙었다
                raise OSError("이름 바꾸기 실패 흉내(남이 파일을 열고 있는 상황)")
            return real_replace(a, b)
        store.os.replace = _no_replace
        try:
            r7 = store.publish(force=True)
        finally:
            store.os.replace = real_replace
        check("S3 — 이름 바꾸기가 실패하면 방금 쌓은 판도 되돌린다(재시도마다 같은 판이 쌓이지 않게)",
              not r7["ok"] and len(list(vdir.glob(f"{name}-*.db"))) == nver
              and not list(dst.parent.glob("*.tmp")), repr(r7["failed"])[:120])

        # ── ⑧ 리뷰 지적 — 게시 폴더가 처음엔 없다가 나중에 생기면 저절로 복구된다 ──
        (tmp / "later").write_text("아직은 파일이라 폴더가 될 수 없다", encoding="utf-8")
        os.environ["MEETING_DATA_PATH"] = str(tmp / "later" / "meeting")
        paths.invalidate_cache()
        bump(11)
        check("S3 — 폴더를 못 만들면 게시만 밀린다", not store.publish()["ok"])
        (tmp / "later").unlink()                        # 같은 경로가 이제 쓸 수 있게 됐다(NAS 복귀)
        r8 = store.publish()
        check("S3 — 같은 경로가 쓸 수 있게 되면 다시 켜지 않아도 올라간다(실패한 mkdir 을 기억하지 않는다)",
              r8["ok"] and paths.published_db_path(name).exists(), repr(r8)[:140])
        os.environ["MEETING_DATA_PATH"] = str(tmp / "nas")
        paths.invalidate_cache()

        # ── ⑨ db_guard — 빈 닻 파일이 아니라 각 소유자 파일을 본다(S2 인계) ──
        guarded = db_guard.guarded_files()
        check("S3 — 백업·무결성 대상은 소유자 파일들이다(빈 닻 파일 _main.db 는 보지 않는다)",
              guarded == [q for _, q in store.attachments()]
              and all(q.name != paths.STORE_MAIN_NAME for q in guarded), repr([q.name for q in guarded]))
        bdir = paths.get_backup_dir()
        g = db_guard.daily_all(None, bdir, today=_date(2030, 1, 2))
        made = sorted(q.name for q in bdir.glob("*.db"))
        check("S3 — 소유자 파일마다 따로 백업한다(이름이 달라 서로 덮지 않는다)",
              g["integrity"] == "ok" and len(g["files"]) == 2
              and made == ["dept-D3-20300102.db", "shared-20300102.db"], repr(made))
        check("S3 — 같은 날 두 번째는 아무것도 안 한다", not db_guard.daily_all(None, bdir, today=_date(2030, 1, 2))["made"])
        broken = tmp / "local" / "dept-D9.db"
        broken.write_bytes(b"this is not a database" * 50)
        gb = db_guard.daily_all([broken], bdir, today=_date(2030, 1, 3))
        check("S3 — 깨진 소유자 파일은 「ok」로 넘어가지 않고 어느 파일인지 알려 준다(거짓 안심 금지)",
              gb["integrity"] != "ok" and "dept-D9" in gb["integrity"]
              and not list(bdir.glob("dept-D9-*.db")), repr(gb["integrity"])[:140])
        check("S3 — 깨진 파일을 백업에 덮어쓰지 않는다(되돌릴 판이 사라지지 않게)",
              not gb["made"] and not list(bdir.glob("*.tmp")))
    finally:
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()


def t_s4(c) -> None:
    """결정 ⑩ M17 S4 — ID 에 소유자 코드 · 남의 것은 「요청」 · 이관 대장 · 쓰기 차례 · 종결 승인 새 줄.

    single 모드(기본)에서 볼 것(이관 대장·설정 화면)을 먼저 보고, 나머지는 임시 폴더에 split 모드를
    차려 놓고 본다. 두 PC 는 **소유자를 바꿔 가며** 흉내 낸다 — 붙는 파일은 그대로고 쓰는 파일만 바뀐다.
    """
    import json
    import sqlite3
    import tempfile as _tf
    import time
    from datetime import datetime as _dt
    from datetime import timedelta as _td

    from sqlalchemy import select, text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app.db import SessionLocal
    from app import db as appdb
    from app import models as m
    from app.services import closure as cl
    from app.services import promotion as pr
    from app.services import writing as wr
    from modules import store

    # ── ① 이관 대장 — 행을 옮기지 않고 대장에 쌓는다(single 모드에서도 같다) ──
    with SessionLocal() as s:
        b = s.get(m.Block, "ISS-2026-0001")              # t_write_flow 에서 D3 → D5 로 이관한 블록
        led = wr.transfers(s, b.id)
        check("S4 이관 — 이관할 때 대장에 한 줄 쌓인다(쓰기 지점마다 부르지 않아도)",
              len(led) >= 1 and led[-1].to_dept_id == "D5" and led[-1].from_dept_id == "D3"
              and led[-1].block_id == "ISS-2026-0001", repr([(x.from_dept_id, x.to_dept_id) for x in led]))
        check("S4 이관 — ID 는 그대로이고 현재 담당은 대장의 최신값이다(원칙 8)",
              b.id == "ISS-2026-0001" and wr.current_dept(s, b) == "D5" == b.owner_department_id)
        s.add(m.BlockTransfer(block_id=b.id, from_dept_id="D5", to_dept_id="D7"))   # 남의 PC 가 올린 이관
        s.commit()
        check("S4 이관 — 블록 줄을 고치지 못해도(남의 파일) 대장의 최신값이 현재 담당이다",
              wr.current_dept(s, b) == "D7" and b.owner_department_id == "D5", wr.current_dept(s, b))
        s.delete(wr.transfers(s, b.id)[-1])              # 뒤 검사에 영향이 가지 않게 되돌린다
        s.commit()
        check("S4 이관 — 되돌리면 다시 블록 칸을 본다", wr.current_dept(s, b) == "D5")

    # ── ①-b 결정 ⑩-a **앞에 쌓인 한 줄**(요청 + 결정)을 되돌려도 조치 내용이 남는다 ──
    # 운영 DB·시연 데이터가 그 모양이다(승인이 요청 줄을 고쳐 썼다). 지우면 조치 내용·요청자가 사라지고
    # 블록이 갇힌다(다시 승인도, 다시 요청도 못 한다 — 2026-11-30 두 번째 리뷰 지적).
    from app.services import run as rn
    with SessionLocal() as s:
        old_row = m.Closure(block_id="ISS-2026-0001", action_text="옛 방식 조치", requested_week_id="2026-W43",
                            decision="승인", decided_week_id="2026-W43", decided_at=_dt.now(),
                            created_at=_dt.now() + _td(hours=1))
        s.add(old_row)
        s.commit()
        rn.undo_close(s, "ISS-2026-0001", "2026-W43")
        s.commit()
        back = cl.latest(s, "ISS-2026-0001")
        check("S4 종결 — 옛 한 줄(요청+결정)을 되돌리면 지우지 않고 「대기」로 되돌린다(조치 내용이 남는다)",
              back is not None and back.id == old_row.id and back.decision == "대기"
              and back.action_text == "옛 방식 조치" and back.decided_week_id is None
              and cl.pending(s, "ISS-2026-0001") is not None,
              repr(back and (back.decision, back.action_text)))
        s.delete(back)                      # 뒤 검사에 영향이 가지 않게 치운다
        s.get(m.Block, "ISS-2026-0001").status = "진행"
        s.commit()

    # ── ② 설정 화면에 마지막 게시 시각 한 줄 ──
    r = c.get("/settings")
    check("S4 — 설정 화면에 마지막 게시 시각이 보인다",
          r.status_code == 200 and "게시하지 않습니다" in r.text)

    # ── ③ 공용 소유 표를 누가 만드나 — 셋으로 갈랐다(할 일 6) ──
    kinds = store.DERIVED_SHARED | store.GUARDED_TABLES | store.OPEN_SHARED
    check("S4 — 공용 소유 표가 셋(파생·공용 PC 만·결정 대기) 중 하나에 빠짐없이 든다",
          store.SHARED_ONLY <= kinds and not (store.DERIVED_SHARED & store.OPEN_SHARED)
          and not (store.DERIVED_SHARED & store.GUARDED_TABLES)
          and not (store.GUARDED_TABLES & store.OPEN_SHARED),
          repr(sorted(store.SHARED_ONLY - kinds)))
    check("S4 — single 모드는 코드 없이 옛 ID 모양 그대로다(사내 반입 1차)",
          store.owner_code() == "" and store.pk_base() == 0 and store.mode() == "single")

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_s4_"))
    eng = None
    try:
        os.environ["MEETING_OWNER"] = "D3"
        os.environ["MEETING_DEPT"] = "D3"
        os.environ["MEETING_DATA_PATH"] = str(tmp)
        paths.invalidate_cache()
        store.FOREIGN_WRITES.clear()
        store.prepare()
        dp_path, co_path = (p for _, p in store.attachments())
        eng = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(eng)
        # 기준정보는 공용 PC 가 쓴 것을 읽을 뿐이다 — 공용 파일에 직접 넣어 둔다(게시된 판을 읽는 모양)
        sqlite3.connect(co_path).executescript(
            "INSERT INTO department (id, name, code, order_no) VALUES ('D3','자재부','MAT',3),"
            "('D5','시운전3부','CT3',5);")
        with eng.begin() as cn:
            cn.execute(text("INSERT INTO week (id, start_date, end_date) VALUES ('2026-W44','2026-10-26','2026-10-30')"))
            for bid, dept in (("ISS-S4-1", "D3"), ("ISS-S4-2", "D5")):
                cn.execute(text(
                    "INSERT INTO block (id, block_type, title, owner_department_id, created_week_id, status, body, "
                    "row_version, origin, draft_state, cause_text, action_text, decision_needed, important, "
                    "due_event, alert_off_reason) VALUES "
                    f"('{bid}', 'issue', '{bid} 시험', '{dept}', '2026-W44', '진행', '현상', 0, 'manual', "
                    "'none', '', '조치했다', '', 0, '', '')"))

        # ── ④ ID 에 소유자 코드 — 두 PC 가 같은 번호를 뽑지 않는다 ──
        with _Session(eng) as s:
            id_d3 = wr.new_block_id(s, "issue", 2026)
            os.environ["MEETING_OWNER"] = "D4"
            id_d4 = wr.new_block_id(s, "issue", 2026)
            os.environ["MEETING_OWNER"] = "공용"
            id_co = wr.new_block_id(s, "issue", 2026)
            os.environ["MEETING_OWNER"] = "D3"
            memo_id = wr._next_seq(s, m.Memo, "MEMO-2026-", 5)
        check("S4 ID — 소유자 코드가 들어간다(ISS-2026-D3-0001 · 공용은 CO)",
              id_d3 == "ISS-2026-D3-0001" and id_co == "ISS-2026-CO-0001"
              and memo_id == "MEMO-2026-D3-00001", f"{id_d3} / {id_co} / {memo_id}")
        check("S4 ID — 두 PC 가 같은 번호를 뽑지 않는다(코드가 다르면 겹칠 수 없다)",
              id_d3 != id_d4 and id_d4 == "ISS-2026-D4-0001"
              and len(id_d3) <= 24 and len(memo_id) <= 24, f"{id_d3} / {id_d4}")
        with _Session(eng) as s:
            keep = s.get(m.Block, "ISS-S4-1")
            check("S4 ID — 기존 ID 는 그대로 둔다(부서를 옮겨도 안 바뀐다 — 원칙 8)",
                  keep is not None and keep.id == "ISS-S4-1")
        with _Session(eng) as s:            # 한 번에 여러 줄(executemany) — DB 만 보면 같은 번호가 나온다
            s.add_all([m.MetricDef(department_id="D3", name=f"지표{i}", unit="건") for i in range(3)])
            s.commit()
            ids = sorted(x.id for x in s.query(m.MetricDef))
        check("S4 ID — 한 번에 여러 줄을 넣어도 번호가 겹치지 않는다(모두 띠 안에서 다른 번호)",
              len(set(ids)) == 3 and all(store.pk_base() < i < store.pk_base() + store.PK_BAND for i in ids),
              repr(ids))

        # ── ⑤ 남의 것을 고치려 할 때 「요청」으로 (조용히 0행이 되지 않는다) ──
        with _Session(eng) as s:
            mine, yours = s.get(m.Block, "ISS-S4-1"), s.get(m.Block, "ISS-S4-2")
            check("S4 요청 — 내 부서 이슈는 그대로 고친다", wr.update_block(s, mine, "title", "고친 제목"))
            err = ""
            try:
                wr.update_block(s, yours, "title", "남의 이슈를 고쳐 본다")
            except wr.WriteError as e:
                err = str(e)
            check("S4 요청 — 남의 부서 이슈를 고치려 하면 막고 누구에게 요청할지 말해 준다",
                  "요청" in err and "D5 부서" in err and "읽기만" in err
                  and s.get(m.Block, "ISS-S4-2").title == "ISS-S4-2 시험", err[:120])
            err2 = ""
            try:
                cl.request(s, yours, "2026-W44", "조치 끝")
            except wr.WriteError as e:
                err2 = str(e)
            check("S4 요청 — 남의 이슈 종결 요청도 같은 자리에서 막힌다", "요청" in err2 and "D5" in err2, err2[:120])
            s.rollback()
        blocked = {}
        for tbl, sql in (("case_card", "INSERT INTO case_card (id, block_id, symptom_text, cause_text, action_text, "
                                       "validity) VALUES ('CASE-X', 'ISS-S4-1', '증상', '원인', '조치', '유효')"),
                         ("meeting_comment", "INSERT INTO meeting_comment (meeting_id, block_id, text, kind) "
                                             "VALUES (1, 'ISS-S4-1', '코멘트', 'comment')")):
            try:
                with eng.begin() as cn:
                    cn.execute(text(sql))
                blocked[tbl] = ""
            except Exception as e:  # noqa: BLE001 — StoreReadOnly 가 드라이버 예외로 감싸진다
                blocked[tbl] = str(e)
        check("S4 요청 — 승격·회의 기록(case_card·meeting_comment)은 공용 PC 만 쓴다(원칙 7)",
              all("요청" in v for v in blocked.values()), repr(blocked)[:160])
        no_raise = ""
        try:                        # 지시사항 완료 보고는 **부서가** 한다(CLAUDE.md 9장) — 막으면 그 보고가 죽는다
            store.guard_write("UPDATE directive SET status='완료', done_note='했습니다' WHERE id=1")
        except store.StoreReadOnly as e:
            no_raise = str(e)
        check("S4 요청 — 지시사항 완료 보고(directive)는 부서 PC 도 쓴다(막으면 한 줄 보고가 죽는다)",
              not no_raise and "directive" not in store.FOREIGN_WRITES      # S6 — 소유자가 정해져 세지 않는다
              and store.owner_of("directive") == "양쪽", no_raise[:120])
        with eng.begin() as cn:                 # 파생 — 어느 PC 에서나 같은 값이라 로컬 생성을 허용한다
            cn.execute(text("INSERT INTO week (id, start_date, end_date) VALUES ('2026-W45','2026-11-02','2026-11-06')"))
            cn.execute(text("INSERT INTO meeting (week_id, kind, title, status, version, order_json) "
                            "VALUES ('2026-W44', 'dept', '시험 자료', '구성 중', 0, '')"))
        check("S4 할 일 6 — 파생(week)은 막지 않고 세지도 않는다(계산값이라 올리지 않아도 된다)",
              "week" not in store.FOREIGN_WRITES
              and sqlite3.connect(co_path).execute("SELECT count(*) FROM week").fetchone()[0] == 2)
        check("S6 할 일 1 — 부서 PC 가 만든 회의 줄은 **자기 파일**에 담긴다(결정 ⑩-b ㉯ — 게시로 올라간다)",
              sqlite3.connect(dp_path).execute("SELECT count(*) FROM meeting").fetchone()[0] == 1
              and not sqlite3.connect(co_path).execute("SELECT count(*) FROM meeting").fetchone()[0]
              and "meeting" not in store.FOREIGN_WRITES, repr(store.FOREIGN_WRITES))
        check("S6 — 「결정 대기」 표가 비었다(네 표의 소유자가 정해졌다 = 여러 PC 배포가 열린다)",
              not store.OPEN_SHARED and not store.status()["shared_writes"], repr(store.FOREIGN_WRITES))

        # ── ⑥ 종결 승인을 새 줄로 — 요청(부서 파일) + 승인(공용 파일)이 갈려도 사라지지 않는다 ──
        with _Session(eng) as s:
            req = cl.request(s, s.get(m.Block, "ISS-S4-1"), "2026-W44", "씰 교체")
            s.commit()
            req_id = req.id
        check("S4 종결 — 요청 줄은 부서 파일에 들어간다",
              sqlite3.connect(dp_path).execute("SELECT count(*) FROM closure").fetchone()[0] == 1
              and not sqlite3.connect(co_path).execute("SELECT count(*) FROM closure").fetchone()[0])
        os.environ["MEETING_OWNER"] = "공용"              # 여기서부터 공용(진행자) PC 가 하는 일
        with _Session(eng) as s:
            seen = cl.latest(s, "ISS-S4-1")
            check("S4 종결 — 공용 PC 도 부서 파일의 요청을 본다(합침 뷰)",
                  seen is not None and seen.decision == "대기" and cl.pending(s, "ISS-S4-1") is not None)
            card = pr.approve(s, seen, "2026-W44", "씰 면 손상")
            s.commit()
            card_id = card.id
        check("S4 종결 — 승인은 공용 파일에 **새 줄**로 들어간다(요청 줄은 부서 파일에 그대로)",
              sqlite3.connect(co_path).execute(
                  "SELECT count(*) FROM closure WHERE decision='승인'").fetchone()[0] == 1
              and sqlite3.connect(dp_path).execute(
                  "SELECT decision FROM closure").fetchone()[0] == "대기")
        with _Session(eng) as s:
            check("S4 종결 — 두 파일로 갈려도 승인이 사라지지 않는다(읽을 때 최신 결정)",
                  cl.decision_of(s, "ISS-S4-1") == "승인" and cl.pending(s, "ISS-S4-1") is None
                  and len(cl.rows(s, "ISS-S4-1")) == 2 and card_id.startswith("CASE-CO-"),
                  f"{cl.decision_of(s, 'ISS-S4-1')} / {card_id}")
            check("S4 종결 — 남의 부서 블록 줄은 못 고치지만 상태는 결정에서 읽어 낸다",
                  cl.effective_status(s, s.get(m.Block, "ISS-S4-1")) == "종결"
                  and not cl.open_requests(s))
            err3 = ""
            try:
                pr.approve(s, s.get(m.Closure, req_id), "2026-W44", "또 승인")
            except wr.WriteError as e:
                err3 = str(e)
            s.rollback()
        check("S4 종결 — 같은 요청을 두 번 승인하지 않는다(최신 줄을 본다)", "이미 승인" in err3, err3[:80])
        os.environ["MEETING_OWNER"] = "D3"

        # ── ⑥-b 리뷰 반영 — 공용 PC 가 보류한 뒤에는 부서가 **다시** 종결 요청할 수 있다 ──
        with _Session(eng) as s:
            s.add(m.Closure(block_id="ISS-S4-2", action_text="조치", requested_week_id="2026-W44",
                            decision="보류", decided_week_id="2026-W44", decided_at=_dt.now(),
                            created_at=_dt.now()))
            s.get(m.Block, "ISS-S4-2").status = "종결요청"     # 부서 파일 줄이 옛 상태로 남은 모양
            s.commit()
        os.environ["MEETING_OWNER"] = "D5"                     # 그 이슈의 부서 PC 가 되어 본다
        with _Session(eng) as s:
            again = ""
            try:
                cl.request(s, s.get(m.Block, "ISS-S4-2"), "2026-W45", "다시 조치")
            except wr.WriteError as e:
                again = str(e)
            s.rollback()
        check("S4 종결 — 보류 뒤에는 상태 칸이 옛 값이어도 다시 요청할 수 있다(결정 줄이 정본)",
              again == "", again[:120])
        os.environ["MEETING_OWNER"] = "D3"
        with _Session(eng) as s:        # PC 시계가 어긋나 앞 줄이 미래로 적힌 모양
            fut = s.scalar(select(m.Closure).where(m.Closure.block_id == "ISS-S4-2",
                                                   m.Closure.decision == "보류"))
            fut.created_at = _dt.now() + _td(minutes=30)
            s.commit()
            nxt = cl.next_at(s, "ISS-S4-2")
        check("S4 종결 — 줄 순서는 시계가 아니라 인과로 매긴다(앞 줄보다 반드시 늦게)",
              nxt > _dt.now() + _td(minutes=29), repr(nxt))

        # ── ⑥-c 리뷰 반영 — 남의 부서 자료를 내 파일에 만들지 않는다(이관이 그 길로 들어간다) ──
        with _Session(eng) as s:
            sec_err = ""
            try:
                wr.get_section(s, "2026-W44", "D5", create=True)
            except wr.WriteError as e:
                sec_err = str(e)
            s.rollback()
        check("S4 — 남의 부서 주간 자료를 내 파일에 만들지 않고 요청으로 안내한다",
              "요청" in sec_err and "D5" in sec_err, sec_err[:120])

        # ── ⑥-d 리뷰 반영 — 띠·ID 코드가 비슷한 소유자 이름에서도 갈린다 ──
        check("S4 — 띠는 공용·D숫자·그 밖 세 구간으로 갈려 겹치지 않는다",
              len({store.band_index(x) for x in (store.SHARED, "D0", "D1", "A3", "D3")}) == 5,
              repr([store.band_index(x) for x in (store.SHARED, "D0", "A3", "D3")]))
        os.environ["MEETING_OWNER"] = "DEPT1"
        c1 = store.owner_code()
        os.environ["MEETING_OWNER"] = "DEPT2"
        c2 = store.owner_code()
        os.environ["MEETING_OWNER"] = "D3"
        check("S4 — 긴 부서 이름도 ID 코드가 갈린다(넉 자로 줄이면 같아진다)",
              c1 != c2 and c1 == "DEPT1", f"{c1} / {c2}")

        # ── ⑦ 부서 안 「쓰기 차례」 — 같은 부서 두 PC 가 동시에 올려도 덮이지 않는다 ──
        name = store.own_name()
        tok = store.take_turn(name)
        check("S4 차례 — 차례를 잡으면 토큰이 나오고, 같은 파일은 둘이 잡지 못한다",
              bool(tok) and store.take_turn(name) == "" and store.turn_path(name).exists())
        out = store.publish()
        check("S4 차례 — 차례를 못 잡으면 올리지 않고 기다린다(한국어 사유)",
              out["waited"] and out["ok"] and any("다른 PC" in x for x in out["skipped"])
              and not out["published"], repr(out["skipped"])[:120])
        check("S4 차례 — 기다려도 로컬 입력은 그대로 남고 올릴 것으로 남아 있다",
              store.is_pending(name, paths.owner_db_path(name)) and paths.owner_db_path(name).exists())
        store.give_turn(name, tok)
        check("S4 차례 — 내 차례만 놓는다", not store.turn_path(name).exists())
        out2 = store.publish()
        check("S4 차례 — 차례를 잡으면 올라가고 차례는 다시 비어 있다",
              out2["published"] == [name] and not out2["waited"]
              and not store.turn_path(name).exists(), repr(out2)[:160])
        old = time.time() - store.TURN_STALE_SEC - 60
        store.turn_path(name).write_text(json.dumps({"at": old, "token": "죽은 PC"}), encoding="utf-8")
        os.utime(store.turn_path(name), (old, old))
        tok2 = store.take_turn(name)
        check("S4 차례 — 주인이 죽어 남은 낡은 차례는 가져온다(영구히 막히지 않는다)", bool(tok2))
        store.give_turn(name, tok2)
        pub = paths.published_db_path(name)
        before = pub.read_bytes()
        with open(pub, "ab") as f:                      # 같은 부서의 다른 PC 가 올린 판인 셈
            f.write(b"\x00")
        with eng.begin() as cn:
            cn.execute(text("UPDATE block SET title='내 입력' WHERE id='ISS-S4-1'"))
        out3 = store.publish()
        check("S4 차례 — 같은 부서의 다른 PC 가 올린 판을 덮지 않는다",
              not out3["ok"] and "덮지 않았습니다" in out3["failed"][0]["reason"]
              and pub.read_bytes() == before + b"\x00", repr(out3["failed"])[:160])
        out4 = store.publish(overwrite=True)
        check("S4 차례 — 사람이 합친 뒤에는 올릴 수 있다(overwrite)",
              out4["published"] == [name] and pub.read_bytes() != before + b"\x00", repr(out4)[:120])
        store.turn_path(name).write_text(json.dumps({"at": time.time() - store.TURN_STALE_SEC - 60,
                                                     "token": "살아 있는 PC"}), encoding="utf-8")
        check("S4 차례 — 적힌 시각이 낡아도 파일이 방금 바뀌었으면 빼앗지 않는다(PC 시계 어긋남)",
              store.take_turn(name) == "" and store.turn_path(name).exists())
        store.turn_path(name).unlink()
        # 기록이 없는데 게시 폴더에 판이 있으면 덮지 않는다 — 같은 부서 **두 번째 PC 의 첫 게시**
        store.publish_state_path().unlink(missing_ok=True)
        with eng.begin() as cn:
            cn.execute(text("UPDATE block SET title='두 번째 PC 의 입력' WHERE id='ISS-S4-1'"))
        keep_pub = pub.read_bytes()
        out5 = store.publish()
        check("S4 차례 — 올린 기록이 없는데 판이 있으면 덮지 않는다(두 번째 PC 의 첫 게시·재설치)",
              not out5["ok"] and "덮지 않았습니다" in out5["failed"][0]["reason"]
              and pub.read_bytes() == keep_pub, repr(out5["failed"])[:160])
        check("S4 차례 — 그래도 로컬 입력은 그대로 남는다(올리는 것만 막힌다)",
              store.is_pending(name, paths.owner_db_path(name))
              and "두 번째 PC" in sqlite3.connect(dp_path).execute(
                  "SELECT title FROM block WHERE id='ISS-S4-1'").fetchone()[0])
    finally:
        if eng is not None:
            eng.dispose()
        store.FOREIGN_WRITES.clear()
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()


def t_s5(c) -> None:
    """결정 ⑩ M17 S5 — 남의 게시본 받아오기 + 합본(읽기 전용) · 「마지막으로 받은 시각」.

    S4 까지 split 모드는 자기 로컬 파일만 읽어 **부서 간에 서로가 보이지 않았다**. 여기서 두 PC(자재부 D3 ·
    공용)를 임시 폴더에 차려 놓고, 한쪽이 게시한 것이 다른 쪽 화면에 보이는지를 본다.
    두 PC 는 **소유자·쓰는 폴더를 바꿔 가며** 흉내 내고 게시 폴더는 함께 쓴다.
    """
    import shutil
    import sqlite3
    import tempfile as _tf

    from sqlalchemy import text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from app.services import closure as cl
    from app.services import db_guard
    from app.services import settings_svc as sv
    from app.services import writing as wr
    from modules import store

    BC = ("id, block_type, title, owner_department_id, created_week_id, status, body, row_version, origin, "
          "draft_state, cause_text, action_text, decision_needed, important, due_event, alert_off_reason")

    def blk(bid, title, dept="D3"):
        return (f"INSERT INTO block ({BC}) VALUES ('{bid}','issue','{title}','{dept}','2026-W43','진행','',0,"
                "'memo','none','','','',0,'','')")

    # ── ① single 모드(기본) = 지금 그대로 — 받아오기·합본이 돌지 않는다 ──
    check("S5 — single 모드는 받아오지 않는다(합본도 없고 붙이는 파일도 없다)",
          store.fetch()["skipped"] and store.combined_attachment() is None
          and not store.read_attachments() and "단독" in store.fetch_status()["text"],
          repr(store.fetch_status()["text"]))
    check("S5 — single 모드는 받아오기 스레드를 띄우지 않고 「지금 다시 읽기」도 조용하다",
          store.start_fetcher() is False and sv.refetch_published() == "")
    r = c.get("/settings")
    check("S5 — 설정 화면에 「마지막으로 받은 시각」이 보인다(게시 시각 옆)",
          r.status_code == 200 and "받아옴" in r.text and store.fetch_status()["text"] in r.text,
          f"status {r.status_code}")

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_fetch_"))
    nas = tmp / "nas"                       # 게시 폴더(두 PC 가 함께 보는 곳)
    engines = []

    def be(owner, sub):
        """그 PC 가 된다 — 소유자와 **쓰는 폴더**만 바꾼다(게시 폴더는 공유)."""
        os.environ["MEETING_OWNER"] = owner
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_STORE_PATH"] = str(tmp / sub)
        os.environ["MEETING_DATA_PATH"] = str(nas)
        paths.invalidate_cache()
        store.prepare()

    def engine():
        e = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(e)
        engines.append(e)
        return e

    def other_published(name, bid, title, extra=""):
        """남의 PC 가 게시한 것처럼 게시 폴더에 판 하나를 놓는다(부서 파일 사본 + 블록 하나)."""
        q = paths.get_publish_dir() / f"{name}.db"
        shutil.copyfile(paths.get_publish_dir() / "dept-D3.db", q)
        con = sqlite3.connect(str(q))
        try:
            con.executescript(f"DELETE FROM block; DELETE FROM closure; {blk(bid, title)};{extra}")
            con.commit()
        finally:
            con.close()
        return q

    try:
        # ── ② 자재부(D3) PC — 자기 파일에 쓰고 게시한다 ──
        be("D3", "pcA")
        eA = engine()
        with eA.begin() as cn:
            cn.execute(text("INSERT INTO week (id, start_date, end_date) "
                            "VALUES ('2026-W43','2026-10-19','2026-10-25')"))
            cn.execute(text(blk("ISS-S5-D3", "자재부 이슈")))
            cn.execute(text("INSERT INTO closure (block_id, action_text, requested_week_id, decision, created_at)"
                            " VALUES ('ISS-S5-D3','교체했습니다','2026-W43','대기','2026-10-23T09:00:00')"))
        pub = store.publish(force=True)
        check("S5 — 자재부 PC 가 자기 판을 게시한다(S3 그대로)",
              pub["ok"] and pub["published"] == ["dept-D3"], repr(pub))

        # ── ③ 공용 PC — 받아오기 전에는 남의 블록이 보이지 않는다(S4 가 찾은 구멍) ──
        be("공용", "pcB")
        eB = engine()
        with eB.begin() as cn:
            cn.execute(text("INSERT INTO department (id,name,code,order_no) VALUES ('D3','자재부','MAT',30)"))
        with eB.connect() as cn:
            before = cn.execute(text("SELECT count(*) FROM block")).scalar()
        got = store.fetch()
        check("S5 — 게시 폴더에서 **남의** 판만 받는다(내 게시본은 받지 않는다 — 내 로컬 파일이 이긴다)",
              got["ok"] and got["fetched"] == ["dept-D3"] and got["sources"] == 1
              and [n for n, _ in store.published_others()] == ["dept-D3"], repr(got))
        check("S5 — 받은 판을 한 파일(합본)로 모은다",
              got["combined"] and got["gen"] and got["rows"] >= 2 and not got["dropped"]
              and paths.combined_db_path(got["gen"]).exists(), repr(got))
        check("S5 — 붙이는 파일은 늘 3개다(내 부서 + 공용 + 합본, ATTACH 한도 10)",
              len(store.read_attachments()) == 3
              and [s for s, _ in store.read_attachments()] == [store.SCHEMA_DP, store.SCHEMA_CO,
                                                               store.SCHEMA_MIX],
              repr(store.read_attachments()))
        with eB.connect() as cn:            # **이미 열려 있던** 엔진이 새 합본으로 갈아탄다(대출 때 다시 붙는다)
            joined = cn.execute(text("SELECT b.title, d.name FROM block b JOIN department d "
                                     "ON d.id = b.owner_department_id")).all()
        check("S5 — 한쪽에서 게시하면 다른 쪽 화면에 그 내용이 보인다(수식 없는 기존 SQL 그대로)",
              before == 0 and joined == [("자재부 이슈", "자재부")], f"{before} / {joined}")
        again = store.fetch()
        check("S5 — 바뀐 것만 받는다(크기·시각이 같으면 건너뛴다)",
              again["ok"] and again["skipped"] == ["dept-D3"] and not again["fetched"]
              and not again["combined"], repr(again))

        # ── ④ 종결 승인 — 요청은 부서 파일, 승인은 공용 파일(결정 ⑩-a)이 두 PC 사이에서 돈다 ──
        with _Session(eB) as s:
            pend = cl.rows(s, "ISS-S5-D3")
            check("S5 종결 — 공용 PC 가 남의 부서 종결 요청을 본다(합본으로 읽는다)",
                  len(pend) == 1 and pend[0].decision == "대기" and pend[0].action_text == "교체했습니다",
                  repr([(x.decision, x.action_text) for x in pend]))
        with eB.begin() as cn:              # 공용 PC 가 승인을 **새 줄**로 쌓고 이관 대장에도 적는다
            cn.execute(text("INSERT INTO closure (block_id, action_text, requested_week_id, decision,"
                            " decided_week_id, decided_at, created_at) VALUES ('ISS-S5-D3','교체했습니다',"
                            "'2026-W43','승인','2026-W43','2026-10-23T10:00:00','2026-10-23T10:00:00')"))
            cn.execute(text("INSERT INTO block_transfer (block_id, from_dept_id, to_dept_id, week_id, created_at)"
                            " VALUES ('ISS-S5-D3','D3','D7','2026-W43','2026-10-23T10:05:00')"))
        store.publish(force=True)
        be("D3", "pcA")                     # 다시 자재부 PC — 공용 판을 받아온다
        got3 = store.fetch()
        eA2 = engine()
        with _Session(eA2) as s:
            last = cl.latest(s, "ISS-S5-D3")
            seen = [x.decision for x in cl.rows(s, "ISS-S5-D3")]
            b = s.get(m.Block, "ISS-S5-D3")
            now_dept = wr.current_dept(s, b)
        check("S5 종결 — 승인이 두 소유자 사이에서 맞게 읽힌다(요청=부서 파일 · 승인=공용 파일, 최신 결정)",
              got3["fetched"] == ["shared"] and seen == ["대기", "승인"] and last.decision == "승인",
              f"{got3['fetched']} / {seen}")
        check("S5 이관 — 이관 대장이 두 소유자 사이에서 맞게 읽힌다(블록 칸은 그대로, 최신값이 현재 담당)",
              now_dept == "D7" and b.owner_department_id == "D3", f"{now_dept} / {b.owner_department_id}")

        # ── ④-b 밴드는 **둘 이상일 때 가르기 위한 것**이다(실측으로 잡은 두 가지) ──
        with _Session(eA2) as s:
            wk = s.get(m.Week, "2026-W43")
            wk_seen = (wk.id, wk.start_date.isoformat()) if wk is not None else None
            mt = m.Meeting(week_id="2026-W43", kind="dept", title="부서 회의자료", owner_dept_id="D3")
            s.add(mt)
            s.commit()
            mid = mt.id
            same = s.get(m.Meeting, mid)
            same.title = "고친 제목"
            s.commit()
        check("S5 — 글자 PK 에는 밴드를 더하지 않는다(week '2026-W43' 이 그대로 읽힌다)",
              wk_seen == ("2026-W43", "2026-10-19"), repr(wk_seen))
        check("S5 — 밴드 없는 표는 읽은 id 로 고칠 수 있다(S6: 부서 회의 줄은 **내 파일**에 담긴다)",
              sqlite3.connect(str(paths.owner_db_path("dept-D3"))).execute(
                  "SELECT title FROM meeting WHERE id=?", (mid,)).fetchone()[0] == "고친 제목",
              f"id {mid}")

        # ── ⑤ 합본은 읽기 전용이다 — 두 겹으로 막는다 ──
        routed = [store.route_write(f"INSERT INTO {t} (id) VALUES (1)")
                  for t in sorted(appdb.Base.metadata.tables)]
        check("S5 — 어떤 표에 쓰는 문장도 합본을 가리키지 않는다(수식은 내 소유자 파일로만)",
              not any(f"{store.SCHEMA_MIX}." in q for q in routed)
              and all(q.startswith(("INSERT INTO dp.", "INSERT INTO co.")) for q in routed),
              repr([q for q in routed if store.SCHEMA_MIX in q][:2]))
        ro = ""
        raw = eA2.raw_connection()
        try:                                # 가드를 비껴 드라이버로 직접 써 본다 — SQLite 가 막아야 한다
            raw.driver_connection.execute(f"INSERT INTO {store.SCHEMA_MIX}.week (id, start_date, end_date)"
                                          " VALUES ('X','2026-01-01','2026-01-02')")
        except Exception as e:  # noqa: BLE001 — sqlite3.OperationalError(readonly)
            ro = str(e)
        finally:
            raw.close()
        check("S5 — 합본에는 SQLite 가 쓰기를 막는다(file:…?mode=ro 로 붙인다)", "readonly" in ro, ro[:80])
        mix_before = paths.combined_db_path(store.current_gen()).stat().st_mtime_ns
        with eA2.begin() as cn:             # 쓰기는 내 파일로 간다 — 합본은 그대로다
            cn.execute(text(blk("ISS-S5-D3b", "자재부 이슈 둘")))
        check("S5 — 합본이 붙어 있어도 쓰기는 내 소유자 파일로 간다(합본은 그대로)",
              sqlite3.connect(str(paths.owner_db_path("dept-D3"))).execute(
                  "SELECT count(*) FROM block").fetchone()[0] == 2
              and paths.combined_db_path(store.current_gen()).stat().st_mtime_ns == mix_before)
        check("S5 — 백업·무결성 대상에는 합본이 들지 않는다(파생물이라 지켜야 할 것이 없다)",
              len(db_guard.guarded_files()) == 2
              and not any(p.name.startswith(paths.COMBINED_PREFIX) for p in db_guard.guarded_files()),
              repr([p.name for p in db_guard.guarded_files()]))

        # ── ⑥ 내 것이 이긴다 — 남이 내 블록의 낡은 사본을 올렸다 ──
        other_published("dept-D9", "ISS-S5-D3", "남의 낡은 사본")
        store.fetch()
        eA3 = engine()
        with eA3.connect() as cn:
            titles = dict(cn.execute(text("SELECT id, title FROM block")).all())
        check("S5 — 같은 줄이 내 파일과 합본에 다 있으면 **내 파일** 쪽을 쓴다(내가 소유자다)",
              titles.get("ISS-S5-D3") == "자재부 이슈", repr(titles))

        # ── ⑦ 소유자 파일이 12개 넘어도 ATTACH 한도에 걸리지 않는다(결정 ⑩-b 전제) ──
        for i in range(1, 13):
            other_published(f"dept-P{i:02d}", f"ISS-S5-P{i:02d}", f"남의 판 {i}")
        many = store.fetch()
        eA4 = engine()
        with eA4.connect() as cn:
            n_blk = cn.execute(text("SELECT count(*) FROM block")).scalar()
        check("S5 — 소유자 파일이 12개 이상이어도 합본 하나로 모아 ATTACH 3개로 읽는다",
              many["ok"] and many["sources"] >= 14 and len(store.read_attachments()) == 3 and n_blk >= 14,
              f"판 {many['sources']} · 붙임 {len(store.read_attachments())} · 블록 {n_blk}")

        # ── ⑧ 받다 끊기거나 깨진 판이 와도 **직전에 받은 것**으로 화면이 뜬다 ──
        gen_before = store.current_gen()
        (paths.get_publish_dir() / "dept-BAD.db").write_bytes(b"not a database at all")
        bad = store.fetch()
        with engine().connect() as cn:
            still = cn.execute(text("SELECT count(*) FROM block")).scalar()
        check("S5 — 깨진 게시본은 바꿔치지 않고 사유만 남긴다(직전에 받은 것으로 화면이 뜬다)",
              not bad["ok"] and bad["failed"][0]["name"] == "dept-BAD"
              and store.current_gen() == gen_before and still == n_blk
              and not paths.fetched_db_path("dept-BAD").exists(), repr(bad["failed"]))
        check("S5 — 실패한 판은 기록하지 않아 다음에 저절로 다시 받는다",
              "dept-BAD" not in (store.read_fetch_state().get("files") or {}))
        (paths.get_publish_dir() / "dept-BAD.db").unlink()
        os.environ["MEETING_DATA_PATH"] = str(tmp / "nas-끊김")      # 게시 폴더가 안 보인다
        paths.invalidate_cache()
        off = store.fetch()
        with engine().connect() as cn:
            offline = cn.execute(text("SELECT count(*) FROM block")).scalar()
        check("S5 — 게시 폴더에 못 붙어도 직전에 받은 합본으로 화면이 뜬다",
              off["ok"] and not off["fetched"] and off["sources"] >= 14 and offline == n_blk,
              f"{off['sources']} / {offline}")
        os.environ["MEETING_DATA_PATH"] = str(nas)
        paths.invalidate_cache()

        # ── ⑨ 화면에 보여 줄 「마지막으로 받은 시각」 · 옛 세대 치우기 ──
        st = store.fetch_status()
        check("S5 — 화면에 보여 줄 「마지막으로 받은 시각」이 있다(남의 판 개수와 함께)",
              "마지막으로 받음" in st["text"] and st["at"] and st["sources"] >= 14
              and st["gen"] == store.current_gen() and st["on"], repr(st["text"]))
        check("S5 — 설정 화면 「지금 다시 읽기」가 남의 판을 받아 한 줄로 알려 준다",
              "남의 판" in sv.refetch_published(), repr(sv.refetch_published()))
        check("S5 — 합본 세대는 하나만 남는다(옛 세대는 치운다 — 붙어 있으면 다음 기회에)",
              len([q for q in paths.combined_files() if q.suffix == ".db"]) <= len(engines) + 1
              and paths.combined_db_path(store.current_gen()).exists(),
              repr([q.name for q in paths.combined_files()]))
        dup = other_published("dept-Z9", "ISS-S5-P01", "번호 겹친 판")   # 남의 판끼리 번호가 겹쳤다
        check("S5 — 남의 판끼리 번호가 겹치면 센다(화면 한 줄에 함께 보여 준다)",
              store.fetch()["dropped"] >= 1 and "겹쳐" in store.fetch_status()["text"],
              repr(store.fetch_status()["text"]))
        dup.unlink()
        # 게시본이 사라져도 **받아 둔 사본은 남는다**(끊긴 것인지 지운 것인지 구분할 수 없어 옛 판을 계속 보여 준다).
        # 그래서 치울 때는 사본까지 지우고 다시 모은다.
        paths.fetched_db_path("dept-Z9").unlink()
        cleaned = store.fetch(force=True)
        check("S5 — 받아 둔 사본을 치우면 합본에서도 빠진다(게시본이 사라져도 사본은 남는다)",
              not cleaned["dropped"] and "dept-Z9" not in (store.read_fetch_state().get("files") or {}),
              repr(cleaned["drops"]))

        # ── ⑩ 리뷰 반영 — 누가 이기나·양쪽 표는 가리지 않는다·없는 세대·대소문자 ──
        # 부서 PC 의 로컬 `shared.db` 는 공용 표의 **정본이 아니다**(단독 모드 사본·시드·OPEN_SHARED 로 쓴 줄).
        # 그걸 「내 것」으로 보면 낡은 로컬 줄이 공용 PC 가 고친 줄을 가린다(store-reviewer 필수 1).
        sqlite3.connect(str(paths.owner_db_path("shared"))).executescript(
            "INSERT INTO department (id,name,code,order_no) VALUES ('D3','옛 이름','OLD',30);")
        ri = ("INSERT INTO report_item (id, meeting_id, kind, line, tag_on, form, order_no, src, created_at,"
              " free_on, objects_json, prev_json, free_rev) VALUES "
              "(7,1,'single','남의 장',1,'card',10,'','2026-10-23T09:00:00',0,'','',0);"
              "INSERT INTO report_item_block (item_id, block_id, order_no) VALUES (7,'ISS-S5-Y9',0);")
        other_published("dept-Y9", "ISS-S5-Y9", "남의 판 Y", extra=ri + (
            "INSERT INTO closure (id, block_id, action_text, requested_week_id, decision, created_at)"
            " VALUES (1,'ISS-S5-Y9','조치','2026-W43','대기','2026-10-23T09:00:00');"))
        rep = store.fetch()
        eA5 = engine()
        with eA5.connect() as cn:
            dname = cn.execute(text("SELECT name FROM department WHERE id='D3'")).scalar()
            n_cl = cn.execute(text("SELECT count(*) FROM closure")).scalar()
            pairs = cn.execute(text("SELECT i.line, b.block_id FROM report_item i "
                                    "JOIN report_item_block b ON b.item_id = i.id")).all()
        check("S5 — 내가 소유자가 **아닌** 표는 소유자의 게시본이 이긴다(낡은 로컬 줄이 가리지 않는다)",
              dname == "자재부" and not store.owns_table("department") and store.owns_table("block"),
              repr(dname))
        check("S5 — 양쪽에 나뉘는 표는 두 소유자 파일의 번호가 겹쳐도 **둘 다 보인다**(승인이 사라지지 않는다)",
              n_cl == 3 and not rep["dropped"], f"{n_cl}줄 / 가려진 {rep['dropped']} / {rep['drops']}")
        check("S5 — 합본의 회의자료 장과 그 장의 블록이 밴드와 함께 이어진다",
              ("남의 장", "ISS-S5-Y9") in pairs, repr(pairs))
        # 별칭은 양쪽이 더하고 읽을 때 접는다(docs/10 2장) — 호선 범위가 같은 중복은 합본에서 접히고,
        # 그것은 **경고가 아니다**(`folded`). 호선 범위가 빈 중복은 SQLite 가 NULL 을 서로 다르게 보아 둘 다 남는다.
        for n, t_ in (("dept-W1", "별칭 하나"), ("dept-W2", "별칭 둘")):
            other_published(n, f"ISS-S5-{n[-2:]}", t_, extra=(
                "INSERT INTO alias (id, text, target_kind, target_id, scope_hull_id, source)"
                " VALUES (5,'DG2','equipment','EQ-1','SN2501','seed');"))
        rep2 = store.fetch()
        check("S5 — 같은 별칭이 여러 파일에 있으면 설계대로 접힌다(가려진 줄 경고에 들지 않는다)",
              rep2["folded"] >= 1 and not rep2["dropped"], f"접힘 {rep2['folded']} / 가려짐 {rep2['dropped']}")
        missing = paths.combined_db_path("없는세대")
        raw2 = engine().raw_connection()
        try:
            ro_ok = store._attach_combined(raw2.driver_connection.cursor(), missing)
        finally:
            raw2.close()
        check("S5 — 없는 합본 세대는 **빈 파일을 만들지 않고** 그냥 넘어간다(연결이 빈 합본으로 굳지 않는다)",
              ro_ok is False and not missing.exists(), str(missing))
        check("S5 — 세대는 붙인 파일에서 뽑는다(받아오기와 경쟁해도 옛 세대를 최신으로 적지 않는다)",
              store.gen_of(paths.combined_db_path("20261130-120000")) == "20261130-120000"
              and store.gen_of(Path("other.db")) == "")
        odd = ""
        try:
            store.prepare_statement("INSERT INTO HULL (id) VALUES ('SN9999')")
        except store.StoreReadOnly as e:
            odd = str(e)
        check("S5 — 표 이름의 대소문자를 가리지 않는다(대문자로 써도 기준정보 보호가 걸린다)",
              "읽기만" in odd
              and store.route_write("INSERT INTO BLOCK (id) VALUES (1)") == "INSERT INTO dp.BLOCK (id) VALUES (1)",
              odd[:60])
        shutil.copyfile(paths.owner_db_path("dept-D3"), paths.fetched_db_path("dept-D3"))
        stale = store.read_fetch_state()
        stale.setdefault("files", {})["dept-D3"] = {"at": "2026-10-23T09:00:00", "stamp": []}
        store._write_fetch_state(stale)
        store.fetch()
        check("S5 — 소유자를 바꾼 PC 에 남은 **내 이름의 옛 사본**은 합본에 넣지 않는다",
              "dept-D3" not in (store.read_fetch_state().get("files") or {}),
              repr(sorted(store.read_fetch_state().get("files") or {})))
    finally:
        for e in engines:
            e.dispose()
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()


def t_s6(c) -> None:
    """결정 ⑩ M17 S6 — 소유 모델 마무리(⑩-b) · 파일·번호를 작성자 PC 단위로 · 게시 재시도.

    같은 부서의 **두 PC**(D3a·D3b)와 공용 PC 를 임시 폴더에 차려 놓고, ① 부서가 화면을 열어 생긴 회의 줄이
    자기 파일로 올라가는지 ② 공유회 줄은 기획만 만드는지 ③ 지시사항이 양쪽에서 합쳐 보이는지
    ④ 지표 범위는 부서마다·경보 날수는 공용 하나인지 ⑤ 두 사람이 서로 덮지 않는지를 본다.
    """
    import shutil
    import sqlite3
    import tempfile as _tf
    import threading

    from sqlalchemy import select, text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from app.services import alerts as al
    from app.services import metrics as me
    from app.services import run as rn
    from app.services import studio as stu
    from app.services import writing as wr
    from modules import store

    BC = ("id, block_type, title, owner_department_id, created_week_id, status, body, row_version, origin, "
          "draft_state, cause_text, action_text, decision_needed, important, due_event, alert_off_reason")

    def blk(bid, title, dept="D3"):
        return (f"INSERT INTO block ({BC}) VALUES ('{bid}','issue','{title}','{dept}','2026-W43','진행','',0,"
                "'memo','none','','','',0,'','')")

    # ── ① single 모드(기본) = 지금 그대로 ──
    check("S6 — single 모드는 지금과 똑같다(가르지 않고, 설정 키는 접미 없이, ID 에 코드가 없다)",
          store.mode() == "single" and store.view_sql() == [] and not store.read_attachments()
          and store.setting_key("metric_range_weeks") == "metric_range_weeks"
          and store.owner_code() == "" and store.pc_slot() == "" and store.may_write("D3"),
          repr(store.setting_key("metric_range_weeks")))
    check("S6 ㉯ — 회의·판·지시·설정이 「양쪽 표」가 되어 두 파일에 다 있다(소유는 줄마다 갈린다)",
          store.ROW_OWNED <= set(store.SPLIT_TABLES)
          and all(store.owner_of(t) == "양쪽" for t in store.ROW_OWNED)
          and all(t in store.tables_for(store.SCHEMA_DP) and t in store.tables_for(store.SCHEMA_CO)
                  for t in store.ROW_OWNED),
          repr(sorted(store.ROW_OWNED)))
    check("S6 ㉯ — 회의 줄의 소유자는 `owner_dept_id` 로 정한다(발견 3 과 같은 규칙)",
          store.meeting_owner("D3") == "D3" and store.meeting_owner(None) == store.SHARED
          and store.meeting_owner("  ") == store.SHARED)
    check("S6 ㉮ — 소유자 키에서 부서와 PC 자리를 가른다(D3a = D3 부서의 a PC)",
          (store.owner_dept("D3a"), store.pc_slot("D3a")) == ("D3", "a")
          and store.owner_dept("D3") == "D3" and store.pc_slot("D3") == ""
          and store.owner_dept(store.SHARED) == store.SHARED
          and store.dept_file_name("D3a") == "dept-D3a",
          repr((store.owner_dept("D3a"), store.pc_slot("D3a"))))
    bands = [store.band_index(x) for x in (store.SHARED, "D3", "D3a", "D3b", "D5a")]
    check("S6 ㉮ — 같은 부서의 두 PC 도 **다른 띠**에서 정수 PK 를 뽑는다(번호가 겹치지 않는다)",
          len(set(bands)) == 5 and store.band_index("D3a") != store.band_index("D3b"), repr(bands))
    check("S6 ㉰ — 설정 키의 주인: 경보 날수는 공용, 지표 평소 범위는 그 부서(팀 기본값은 공용)",
          store.setting_owner("alert_days:ST") == store.SHARED
          and store.setting_owner("metric_range_weeks") == store.SHARED
          and store.setting_owner("metric_range_weeks:D3") == "D3",
          repr(store.setting_owner("metric_range_weeks:D3")))

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_s6_"))
    nas = tmp / "nas"                       # 게시 폴더(PC 들이 함께 보는 곳)
    engines = []

    def be(owner, sub):
        """그 PC 가 된다 — 소유자와 **쓰는 폴더**만 바꾼다(게시 폴더는 공유)."""
        os.environ["MEETING_OWNER"] = owner
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_STORE_PATH"] = str(tmp / sub)
        os.environ["MEETING_DATA_PATH"] = str(nas)
        paths.invalidate_cache()
        store.prepare()

    def engine():
        e = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(e)
        engines.append(e)
        return e

    def seed_masters():
        """그 PC 의 로컬 공용 파일에 기준정보를 심는다(공용 PC 가 올린 판을 받은 모양)."""
        q = paths.owner_db_path("shared")
        con = sqlite3.connect(str(q))
        try:
            con.executescript(
                "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D3','자재부','MAT',30);"
                "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D5','전장부','ELE',50);"
                "INSERT OR IGNORE INTO week (id,start_date,end_date) "
                "VALUES ('2026-W43','2026-10-19','2026-10-25');")
            con.commit()
        finally:
            con.close()

    try:
        # ── ② 자재부 a PC — 화면을 열면 **내 부서 회의 줄만** 생긴다 ──
        be("D3a", "pcA")
        seed_masters()
        eA = engine()
        check("S6 ㉮ — 쓰는 파일·게시 대상·붙이는 파일이 **한 파일**을 가리킨다(dept-D3a)",
              store.own_name() == "dept-D3a" and store.dp_name() == "dept-D3a"
              and store.attachments()[0][1].name == "dept-D3a.db" and store.dept_key() == "D3"
              and store.owner_code() == "D3A", repr(store.own_name()))
        with _Session(eA) as s:
            stu.ensure_week_meetings(s, "2026-W43")
            s.commit()
            kinds = sorted((x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W43"))
        check("S6 완료기준 2 — 부서 PC 는 공유회·팀장 회의 줄을 만들지 않는다(기획만 만든다 — ㉯)",
              kinds == [("dept", "D3")], repr(kinds))
        dp_file = paths.owner_db_path("dept-D3a")
        check("S6 완료기준 1 — 화면을 열어 생긴 회의 줄이 **내 파일**에 담긴다(게시로 올라간다)",
              sqlite3.connect(str(dp_file)).execute(
                  "SELECT count(*) FROM meeting WHERE owner_dept_id='D3'").fetchone()[0] == 1
              and not sqlite3.connect(str(paths.owner_db_path("shared"))).execute(
                  "SELECT count(*) FROM meeting").fetchone()[0])
        err = ""
        try:
            stu.require_meeting_owner("share", None)
        except stu.StudioError as e:
            err = str(e)
        check("S6 완료기준 2 — 공유회 줄을 만들려 하면 **한국어로 안내한다**(누구에게 요청하나까지)",
              "읽기만" in err and "요청" in err and "공용" in err, err[:120])
        orm_err = ""
        with _Session(eA) as s:
            try:
                s.add(m.Meeting(week_id="2026-W43", kind="share", title="몰래 만든 공유회"))
                s.flush()
            except Exception as e:  # noqa: BLE001 — StoreReadOnly 가 드라이버 예외로 감싸질 수 있다
                orm_err = str(e)
            s.rollback()
        check("S6 — 어느 길로 와도 막힌다(ORM 마지막 그물 — 부서 파일에 공유회 줄이 생기지 않는다)",
              "읽기만" in orm_err and not sqlite3.connect(str(dp_file)).execute(
                  "SELECT count(*) FROM meeting WHERE kind='share'").fetchone()[0], orm_err[:120])
        with _Session(eA) as s:            # 지시사항도 진행자(공용)가 만든다
            dir_err = ""
            try:
                rn.add_directive(s, stu.week_meeting(s, "2026-W43", "dept", "D3"), "확인해주세요", "D3",
                                 "2026-W44")
            except rn.RunError as e:
                dir_err = str(e)
            s.rollback()
        check("S6 ㉯ — 지시사항을 만드는 것은 진행자(공용)다(부서 PC 는 요청으로 안내)",
              "읽기만" in dir_err and "공용" in dir_err, dir_err[:120])
        with _Session(eA) as s:            # 지표 평소 범위는 **내 부서 키**에 담긴다
            me.set_range_weeks(s, 6)
            s.commit()
            mine6 = me.range_weeks(s, "D3")
            al_err = ""
            try:
                al.set_defaults(s, {"d_ST": "20"})
            except al.AlertError as e:
                al_err = str(e)
            s.rollback()
        check("S6 ㉰ — 지표 평소 범위는 **부서 키**로 내 파일에 담긴다",
              mine6 == 6 and sqlite3.connect(str(dp_file)).execute(
                  "SELECT value FROM app_setting WHERE key='metric_range_weeks:D3'").fetchone()[0] == "6",
              repr(mine6))
        check("S6 ㉰ — 경보 날수는 **공용 하나**다(부서 PC 는 막고 누구에게 요청하나 알려 준다)",
              "읽기만" in al_err and "공용" in al_err, al_err[:120])
        pub = store.publish(force=True)
        check("S6 ㉮ — 게시는 내 PC 파일 하나다(dept-D3a)",
              pub["ok"] and pub["published"] == ["dept-D3a"] and pub["replace_tries"] == 1, repr(pub))
        with _Session(eA) as s:            # 1차 초안 하나 + 지난 주차에 실어 둔다(이어받기 후보가 되게)
            s.execute(text(blk("ISS-S6-A", "a PC 가 쓴 초안").replace("'진행'", "'신규'")))
            s.execute(text("INSERT INTO section (id, week_id, department_id, status) "
                           "VALUES (9001,'2026-W43','D3','작성중')"))
            s.execute(text("INSERT INTO section_block (section_id, block_id, order_no, carried_over) "
                           "VALUES (9001,'ISS-S6-A',0,0)"))
            s.commit()
        with _Session(eA) as s:            # 그 초안을 자기 회의자료에 한 장으로 넣는다(장은 각자 파일에 쌓인다)
            a_mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            a_item = stu.add_item(s, a_mt, "ISS-S6-A")
            s.commit()
            a_item_id = a_item.id
        store.publish(force=True)

        # ── ③ 공용(기획) PC — 공유회·팀장 회의 줄과 지시사항을 만든다 ──
        be("공용", "pcC")
        seed_masters()
        eC = engine()
        store.fetch()
        with _Session(eC) as s:
            stu.ensure_week_meetings(s, "2026-W43")
            s.commit()
            kinds_c = sorted((x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W43"))
            share = stu.week_meeting(s, "2026-W43", "share")
            dv = rn.add_directive(s, share, "밸브 재고를 확인해주세요", "D3", "2026-W44")
            s.commit()
            did = dv.id
        check("S6 완료기준 1 — 부서가 올린 회의 줄이 **다른 PC 에서 보인다**(합본으로 읽는다)",
              ("dept", "D3") in kinds_c and ("share", "") in kinds_c and ("exec", "") in kinds_c,
              repr(kinds_c))
        check("S6 — 기획 PC 는 부서 줄을 만들지 않는다(각 부서가 자기 줄을 만든다 — 덮지 않는다)",
              not sqlite3.connect(str(paths.owner_db_path("shared"))).execute(
                  "SELECT count(*) FROM meeting WHERE owner_dept_id IS NOT NULL").fetchone()[0])
        with _Session(eC) as s:
            al.set_defaults(s, {"d_ST": "20"})
            s.commit()
        store.publish(force=True)

        # ── ④ 다시 자재부 a PC — 완료 보고는 **내 파일에 새 줄**로 쌓인다 ──
        be("D3a", "pcA")
        store.fetch()
        eA2 = engine()
        with _Session(eA2) as s:
            dv = s.get(m.Directive, did)
            rn.complete_directive(s, dv, "재고 12개 확인했습니다", "2026-W43")
            s.commit()
            shown = rn.directive_json(s, s.get(m.Directive, did), "2026-W43")
            opens = rn.open_directives(s, "D3", "2026-W43")
            dept_mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            listed = rn.directives_for(s, dept_mt)
            days = al.default_days(s, "ST")
            rng = (me.range_weeks(s, "D3"), me.range_weeks(s, "D5"))
        check("S6 완료기준 3 — 진행자가 만든 지시에 부서가 완료 보고하면 **양쪽이 합쳐** 맞게 보인다",
              shown["status"] == "완료" and shown["done_note"] == "재고 12개 확인했습니다"
              and not opens and len(listed) == 1 and listed[0]["status"] == "완료",
              f"{shown['status']} / 열림 {len(opens)} / 목록 {len(listed)}")
        check("S6 ㉯ — 완료 보고는 **내 파일의 새 줄**이고 진행자 줄은 그대로다(파일을 넘는 UPDATE 0행 방지)",
              sqlite3.connect(str(paths.owner_db_path("dept-D3a"))).execute(
                  "SELECT count(*) FROM directive WHERE reports_id=?", (did,)).fetchone()[0] == 1
              and sqlite3.connect(str(paths.get_publish_dir() / "shared.db")).execute(
                  "SELECT status FROM directive WHERE id=?", (did,)).fetchone()[0] == "열림")
        check("S6 완료기준 4 — 경보 날수는 공용 하나로 돌고, 지표 범위는 부서마다 다르다",
              days == 20 and rng == (6, me.RANGE_WEEKS), f"{days} / {rng}")
        with _Session(eA2) as s:            # 되돌리기 — 보고한 부서가 **자기 줄을 지운다**(열림으로 돌아간다)
            rn.reopen_directive(s, s.get(m.Directive, did))
            s.commit()
            back = rn.directive_json(s, s.get(m.Directive, did), "2026-W43")
            rn.complete_directive(s, s.get(m.Directive, did), "재고 12개 확인했습니다", "2026-W43")
            s.commit()
        check("S6 ㉯ — 완료 보고 되돌리기는 **보고한 부서**가 자기 줄을 지우는 것이다(다시 보고할 수 있다)",
              back["status"] == "열림" and not back["done_note"], repr(back["status"]))
        store.publish(force=True)

        # ── ⑤ 같은 부서의 b PC — 서로 덮지 않고, 화면에는 한 부서로 묶여 보인다 ──
        be("D3b", "pcB")
        seed_masters()
        store.fetch()
        eB = engine()
        check("S6 ㉮ — 같은 부서의 둘째 PC 는 **다른 파일**을 쓴다(늦게 올려도 남의 입력을 덮지 않는다)",
              store.own_name() == "dept-D3b" and store.dept_key() == "D3"
              and store.may_write("D3") and store.owner_code() == "D3B",
              repr((store.own_name(), store.owner_code())))
        with _Session(eB) as s:
            a_blk = s.get(m.Block, "ISS-S6-A")
            mine = store.row_is_mine(s, "block", "id", "ISS-S6-A")
            editable = wr.may_edit_block(s, a_blk)
            row_err = ""
            try:
                wr.require_owner(s, a_blk, "이슈 ISS-S6-A")
            except wr.WriteError as e:
                row_err = str(e)
            s.execute(text(blk("ISS-S6-B", "b PC 가 쓴 초안")))
            me.set_range_weeks(s, 7)        # 같은 부서의 두 PC 가 같은 설정 키를 적는다(합본에서 접힌다)
            s.commit()
        # 리뷰 필수 1 — a PC 가 쓴 **신규** 블록을 받아온 뒤 화면을 열면 이어받기가 그 줄을 고치려 든다.
        # 내 파일에 없는 줄이라 0행이 되어 화면 전체가 StaleDataError 로 죽던 자리다.
        opened = ""
        try:
            with _Session(eB) as s:
                stu.ensure_week_meetings(s, "2026-W44")
                s.commit()
        except Exception as e:  # noqa: BLE001 — StaleDataError·StoreReadOnly 를 다 잡는다
            opened = f"{type(e).__name__}: {e}"
        check("S6 완료기준 5 — 남의 PC 가 쓴 블록을 받아온 뒤에도 **화면이 열린다**(이어받기가 남의 줄을 안 건드린다)",
              not opened and sqlite3.connect(str(paths.owner_db_path("dept-D3b"))).execute(
                  "SELECT count(*) FROM section_block WHERE block_id='ISS-S6-A'").fetchone()[0] == 0,
              opened[:160])
        with _Session(eB) as s:            # 리뷰 필수 2 — 받아온 뒤에는 회의 줄을 **또 만들지 않는다**
            stu.ensure_week_meetings(s, "2026-W43")
            s.commit()
            w43 = [(x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W43")]
        check("S6 완료기준 1 — 같은 부서 둘째 PC 는 그 주 회의 줄을 **또 만들지 않는다**(받아온 줄을 본다)",
              w43.count(("dept", "D3")) == 1
              and not sqlite3.connect(str(paths.owner_db_path("dept-D3b"))).execute(
                  "SELECT count(*) FROM meeting WHERE week_id='2026-W43'").fetchone()[0], repr(w43))
        # 리뷰 필수 2-b — **아직 받지 않은** 주차: a PC 가 방금 만들어 올린 줄을 b PC 가 모르는 상태에서
        # 화면을 연다. 만들기 직전에 한 번 받아오므로 둘째 줄이 생기지 않아야 한다.
        be("D3a", "pcA")
        eA6 = engine()
        with _Session(eA6) as s:
            stu.ensure_week_meetings(s, "2026-W45")
            s.commit()
        store.publish(force=True)
        be("D3b", "pcB")                    # 받아오지 않은 채 그 주 화면을 연다
        eB2 = engine()
        with _Session(eB2) as s:
            stu.ensure_week_meetings(s, "2026-W45")
            s.commit()
            w45 = [(x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W45")]
        check("S6 완료기준 1 — 아직 받지 않은 주차도 **만들기 직전에 받아와** 회의 줄이 하나다",
              w45.count(("dept", "D3")) == 1
              and not sqlite3.connect(str(paths.owner_db_path("dept-D3b"))).execute(
                  "SELECT count(*) FROM meeting WHERE week_id='2026-W45'").fetchone()[0], repr(w45))
        # 받아오지 못할 때(게시 폴더가 안 보인다 = NAS 끊김)는 **그냥 만든다** — 「끊겨도 자기 일은 계속」이
        # 결정 ⑩ 의 핵심이다(S3). 그래서 생길 수 있는 중복 줄은 자료를 잃지 않는다(양쪽 파일에 다 남는다).
        os.environ["MEETING_DATA_PATH"] = str(tmp / "없는나스")
        paths.invalidate_cache()
        eB3 = engine()
        with _Session(eB3) as s:
            stu.ensure_week_meetings(s, "2026-W46")
            s.commit()
            w46 = [(x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W46")]
        got_off = store.fetch_status()
        os.environ["MEETING_DATA_PATH"] = str(nas)
        paths.invalidate_cache()
        check("S6 — 받아오지 못해도(NAS 끊김) 그 주 자기 회의 줄은 만든다(끊겨도 자기 일은 계속한다)",
              w46.count(("dept", "D3")) == 1 and got_off["mode"] == "split", repr(w46))
        with _Session(eB) as s:            # 리뷰 필수 3 — 남의 PC 가 만든 **장**은 고치지도 지우지도 못한다
            b_mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            # 받아온 장은 **합본 밴드**가 더해진 id 로 보인다(양쪽 표 — S5) → 블록으로 찾는다
            a_it = next((x for x in stu.items(s, b_mt) if x.block_id == "ISS-S6-A"), None)
            a_seen_id = a_it.id if a_it is not None else None
            item_errs = []
            for fn in (lambda: stu.update_item(s, a_it, "line", "남의 장을 고친다"),
                       lambda: stu.remove_item(s, a_it),
                       lambda: stu.reorder(s, b_mt, [a_it.id])):
                try:
                    fn()
                except stu.StudioError as e:
                    item_errs.append(str(e))
                s.rollback()
            fin_err = ""
            try:
                rn.require_meeting_row(s, stu.week_meeting(s, "2026-W43", "share"), "종료")
            except rn.RunError as e:
                fin_err = str(e)
        check("S6 완료기준 5 — 남의 PC 가 만든 **장**을 고치기·빼기·순서 바꾸기가 모두 한국어로 막힌다",
              a_seen_id is not None and a_seen_id != a_item_id       # 합본 밴드가 더해진 남의 줄이다
              and len(item_errs) == 3 and all("다른 PC" in x for x in item_errs),
              repr(item_errs)[:200])
        check("S6 — 공유회 회의 줄은 부서 PC 가 닫지 못한다(진행 화면의 종료도 요청으로 안내)",
              "읽기만" in fin_err and "공용" in fin_err, fin_err[:140])
        check("S6 완료기준 5 — 같은 부서라도 **남의 PC 가 만든 줄**은 고치지 못하고 어디서 고치는지 알려 준다",
              not mine and not editable and "다른 PC" in row_err and "D3 부서" in row_err, row_err[:140])
        with _Session(eB) as s:            # 같은 부서면 남의 PC 가 쓴 보고도 되돌린다 — **지우지 않고 한 줄 더 쌓는다**
            rn.reopen_directive(s, s.get(m.Directive, did))
            s.commit()
            undone = rn.directive_json(s, s.get(m.Directive, did), "2026-W43")
            kept = [(x.status, x.done_note) for x in rn.reports(s, s.get(m.Directive, did))]
            s.rollback()
        check("S6 ㉯ — 되돌리기는 **지우지 않고 「열림」 줄을 쌓는다**(보고 이력이 남고 상태는 마지막 줄)",
              undone["status"] == "열림" and kept[-1][0] == "열림" and len(kept) >= 3
              and ("완료", "재고 12개 확인했습니다") in kept, repr(kept))
        store.publish(force=True)
        be("공용", "pcC")
        store.fetch()
        eC2 = engine()
        with _Session(eC2) as s:
            pair = sorted((b.id, wr.current_dept(s, b)) for b in s.scalars(
                select(m.Block).where(m.Block.id.in_(("ISS-S6-A", "ISS-S6-B")))))
            one_dept = {d for _, d in pair}
            done_err = ""           # 부서가 보고를 쌓아 둔 지시를 진행자가 완료로 바꾸려 하면
            try:
                rn.complete_directive(s, s.get(m.Directive, did), "진행자가 적는다", "2026-W43")
            except rn.RunError as e:
                done_err = str(e)
            s.rollback()
        check("S6 ㉯ — 보고 줄이 쌓인 뒤에는 진행자가 지시 줄을 고쳐도 소용없으므로 **막고 안내한다**",
              "읽기만" in done_err and "D3 부서" in done_err, done_err[:140])
        check("S6 완료기준 5 — 두 PC 의 입력이 다 남고 화면에는 **한 부서로 묶여** 보인다",
              [x for x, _ in pair] == ["ISS-S6-A", "ISS-S6-B"] and one_dept == {"D3"}, repr(pair))
        rep = store.fetch(force=True)
        check("S6 — 같은 부서 두 PC 가 같은 설정 키를 적으면 설계대로 접힌다(겹침 경고가 아니다)",
              rep["folded"] >= 1 and not rep["dropped"], f"접힘 {rep['folded']} / 가려짐 {rep['dropped']}")

        # ── ⑥ 소유자 파일이 12개를 넘어도 ATTACH 한도(10)에 걸리지 않는다 ──
        src = paths.get_publish_dir() / "dept-D3a.db"
        names = [f"dept-D{n}{s_}" for n in (4, 5, 6, 7, 8) for s_ in "abc"]      # 15개 더
        for i, n in enumerate(names):
            q = paths.get_publish_dir() / f"{n}.db"
            shutil.copyfile(src, q)
            con = sqlite3.connect(str(q))
            try:
                con.executescript(
                    "DELETE FROM block; DELETE FROM meeting; DELETE FROM app_setting; DELETE FROM directive;"
                    "DELETE FROM section; DELETE FROM section_block; DELETE FROM block_history;"
                    "DELETE FROM report_item; DELETE FROM report_item_block;"
                    + blk(f"ISS-S6-X{i}", f"{n} 이슈", "D5"))
                con.commit()
            finally:
                con.close()
        many = store.fetch()
        eM = engine()
        with eM.connect() as cn:
            n_blk = cn.execute(text("SELECT count(*) FROM block WHERE id LIKE 'ISS-S6-X%'")).scalar()
            att = [r[1] for r in cn.exec_driver_sql("PRAGMA database_list").fetchall()
                   if r[1] not in ("main", "temp")]
        check("S6 완료기준 6 — 소유자 파일이 12개 이상이어도 붙이는 것은 3개다(ATTACH 한도 10 안)",
              many["sources"] >= 12 and len(store.read_attachments()) == 3 and len(att) == 3
              and not many["dropped"], f"{many['sources']}개 / 붙임 {att} / 가려짐 {many['dropped']}")
        check("S6 — 파일이 늘어도 남의 판이 다 보인다(합본이 읽기를 흡수한다)",
              n_blk == len(names), f"{n_blk}/{len(names)}")

        # ── ⑦ 게시 재시도 — 받아오기가 읽는 중이면 Windows 는 덮어쓰지 못한다(S5 인계) ──
        def pair(n):
            a, b = tmp / f"re{n}.src", tmp / f"re{n}.dst"
            a.write_text("새 판", encoding="utf-8")
            b.write_text("옛 판", encoding="utf-8")
            return a, b

        src1, dst1 = pair(1)
        fh = open(dst1, "rb")                   # noqa: SIM115 — 남의 PC 의 받아오기가 읽는 중인 모양
        blocked_replace = ""
        try:
            store.replace_retry(src1, dst1, tries=2, wait_ms=10)
        except OSError as e:
            blocked_replace = type(e).__name__
        finally:
            fh.close()
        check("S6 — 끝까지 못 덮으면 **사유를 올려** 다음 주기로 미룬다(로컬 자료는 그대로 남는다)",
              blocked_replace == "PermissionError" and src1.exists()
              and dst1.read_text(encoding="utf-8") == "옛 판",
              f"{blocked_replace} / 원본 {src1.exists()}")
        src2, dst2 = pair(2)
        fh2 = open(dst2, "rb")                  # noqa: SIM115
        threading.Timer(0.3, fh2.close).start()                     # 받아오기의 복사가 끝나는 순간
        tries = store.replace_retry(src2, dst2, tries=30, wait_ms=100)
        check("S6 완료기준 7 — 받아오기와 겹쳐도 게시가 **재시도로 통과한다**(몇백 ms 뒤에 풀린다)",
              not src2.exists() and dst2.read_text(encoding="utf-8") == "새 판" and tries >= 2,
              f"{tries}번째에 성공")
    finally:
        for e in engines:
            e.dispose()
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()


def t_s7(c) -> None:
    """결정 ⑩ M17 S7 — 이전 스크립트(`scripts/split_store.py`): 지금 한 파일을 소유자별로 가른다.

    임시 폴더에 **single 모드 DB** 를 차려 자료를 넣고 가른 뒤 ① 계획이 소유자 지도와 같은지
    ② 합쳐 읽은 결과가 가르기 전과 행 수·내용이 같은지 ③ 한 줄이 두 파일에 없는지
    ④ 다시 돌려도 중복이 없는지 ⑤ id 가 그대로인지 ⑥ 가른 결과를 split 모드 앱이 읽는지를 본다.
    """
    import hashlib
    import shutil
    import sqlite3
    import tempfile as _tf
    from datetime import date as _date

    from sqlalchemy import text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from modules import store
    from scripts import split_store as ss

    missing_rule = [t for t in ss.all_tables() if not ss.owner_sql(t)[0]]
    check("S7 — 가르는 규칙이 소유자 지도의 표를 모두 덮는다(빠진 표가 없다)",
          not missing_rule and len(ss.all_tables()) == len(set(store.SHARED_ONLY) | set(store.DEPT_ONLY)
                                                          | set(store.SPLIT_TABLES)),
          repr(missing_rule))

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_s7_"))
    store_dir = tmp / "store"
    engines = []
    try:
        os.environ.pop("MEETING_OWNER", None)
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_DATA_PATH"] = str(tmp / "data")
        os.environ["MEETING_STORE_PATH"] = str(tmp / "single")
        paths.invalidate_cache()

        # ── 가르기 전: single 모드 DB 한 파일 ──
        src = tmp / "data" / "meeting.db"
        src.parent.mkdir(parents=True, exist_ok=True)
        e0 = appdb._make_engine(f"sqlite:///{src.as_posix()}")
        engines.append(e0)
        appdb.Base.metadata.create_all(e0)
        with _Session(e0) as s:
            s.add_all([m.Department(id="D3", name="자재부", code="MAT", order_no=30),
                       m.Department(id="D5", name="전장부", code="ELE", order_no=50),
                       m.Week(id="2026-W43", start_date=_date(2026, 10, 19),
                              end_date=_date(2026, 10, 25))])
            s.flush()
            sec3 = m.Section(week_id="2026-W43", department_id="D3")
            s.add_all([sec3, m.Section(week_id="2026-W43", department_id="D5")])
            s.flush()
            s.add_all([
                m.Block(id="ISS-2026-7001", block_type="issue", title="카고펌프 누유", status="진행",
                        owner_department_id="D3", created_week_id="2026-W43"),
                m.Block(id="ISS-2026-7002", block_type="issue", title="배전반 경보", status="진행",
                        owner_department_id="D5", created_week_id="2026-W43"),
                m.Memo(id="MEMO-S7-1", section_id=sec3.id, raw_text="원본 메모"),
                m.Alias(text="S7-DG2", target_kind="installed_equipment", target_id="EQ-1"),
                m.AppSetting(key="alert_days:GT", value="14"),
                m.AppSetting(key="metric_range_weeks", value="8"),
                m.AppSetting(key="metric_range_weeks:D3", value="6"),
                m.Photo(id="PH-S7-1", file_path="photos/s7.jpg", sha256="s7-sha"),
                m.Photo(id="PH-S7-2", file_path="photos/s7b.jpg", sha256="s7-sha-b"),  # 어디에도 안 붙은 사진
            ])
            s.flush()
            s.add_all([m.Closure(block_id="ISS-2026-7001", action_text="조치했다",
                                 requested_week_id="2026-W43", decision="승인"),
                       m.PhotoLink(photo_id="PH-S7-1", block_id="ISS-2026-7001")])
            mt3 = m.Meeting(week_id="2026-W43", kind="dept", title="자재부 자료", owner_dept_id="D3")
            share = m.Meeting(week_id="2026-W43", kind="share", title="공유회")
            s.add_all([mt3, share])
            s.flush()
            s.add(m.MeetingVersion(meeting_id=mt3.id, version=1, snapshot_json="{}"))
            d1 = m.Directive(meeting_id=share.id, dept_id="D3", text="확인해주세요",
                             due_week_id="2026-W44")
            s.add(d1)
            s.flush()
            s.add(m.Directive(meeting_id=share.id, dept_id="D3", text="확인했습니다",
                              due_week_id="2026-W44", status="완료", reports_id=d1.id))
            s.commit()
            meeting_ids = sorted(x[0] for x in s.execute(text("SELECT id FROM meeting")).all())
        e0.dispose()

        # ── ① dry-run 은 아무것도 쓰지 않는다 ──
        plan = ss.split(src, store_dir, apply=False)["plan"]
        check("S7 — dry-run 이 기본이다(아무 파일도 만들지 않고 무엇이 어디로 가는지만 보여 준다)",
              not store_dir.exists() or not list(store_dir.glob("*.db")),
              repr(sorted(q.name for q in store_dir.glob("*.db")) if store_dir.exists() else "폴더 없음"))
        rows = plan["rows"]
        check("S7 — 계획이 소유자 지도와 같다(부서 줄은 그 부서, 공유회 줄·팀 기본 설정은 공용)",
              rows.get(("block", "D3")) == 1 and rows.get(("block", "D5")) == 1
              and rows.get(("meeting", "D3")) == 1 and rows.get(("meeting", store.SHARED)) == 1
              and rows.get(("meeting_version", "D3")) == 1
              and rows.get(("app_setting", "D3")) == 1 and rows.get(("app_setting", store.SHARED)) == 2
              and rows.get(("directive", store.SHARED)) == 1 and rows.get(("directive", "D3")) == 1
              and rows.get(("closure", "D3")) == 1 and rows.get(("alias", store.SHARED)) == 1,
              repr(sorted((f"{t}/{o}", n) for (t, o), n in rows.items())))
        blocked = ""
        try:
            ss.split(src, store_dir, apply=True)
        except SystemExit as ex:
            blocked = str(ex)
        check("S7 — 주인을 알 수 없는 줄이 있으면 `--apply` 가 멈춘다(어디에 둘지 사람이 정한다)",
              "주인 미정" in blocked and plan["unassigned"].get("photo") == 1
              and (not store_dir.exists() or not list(store_dir.glob("*.db"))),
              f"{blocked[:90]} / 미정 {plan['unassigned']}")

        shared_err = ""
        try:
            ss.split(src, store_dir, apply=True, unassigned=store.SHARED)
        except SystemExit as ex:
            shared_err = str(ex)
        check("S7 — 미정 줄을 공용에 둘 수 없다(부서 표를 공용에 넣으면 주인 없는 파일이 생긴다)",
              "부서 ID" in shared_err and (not store_dir.exists()
                                           or not list(store_dir.glob("*.db"))), shared_err[:110])

        # ── ② 가른다 ──
        src_before = (src.stat().st_mtime_ns, src.stat().st_size,
                      hashlib.sha256(src.read_bytes()).hexdigest())
        rep = ss.split(src, store_dir, apply=True, unassigned="D3")
        v = rep["verify"]
        check("S7 — 원본 `meeting.db` 는 한 글자도 바뀌지 않는다(읽기 전용 — 원칙 1)",
              (src.stat().st_mtime_ns, src.stat().st_size,
               hashlib.sha256(src.read_bytes()).hexdigest()) == src_before, "해시·시각·크기 그대로")
        check("S7 완료기준 — 가른 뒤 **합쳐 읽은 결과**가 가르기 전과 행 수·내용이 같다",
              v["same"] and v["rows"] == rep["plan"]["total"] and v["rows"] > 20
              and not v["count_diff"] and not v["content_diff"],
              f"{v['rows']}행 / 계획 {rep['plan']['total']}행 / {v['count_diff']} {v['content_diff']}")
        check("S7 — 한 줄은 한 파일에만 있다(낡은 사본이 그 소유자의 게시본을 가리지 않게)",
              v["one_file_per_row"], repr(v["dupes"][:3]))
        names = sorted(q.name for q in store_dir.glob("*.db"))
        check("S7 — 소유자별 파일 + 빈 닻 파일이 생기고, 공용 표는 공용 파일에만 있다",
              names == ["_main.db", "dept-D3.db", "dept-D5.db", "shared.db"]
              and not sqlite3.connect(str(store_dir / "_main.db")).execute(
                  "SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
              and "department" in set(store.tables_for(store.SCHEMA_CO))
              and "department" not in set(store.tables_for(store.SCHEMA_DP)), repr(names))
        again_err = ""
        try:
            ss.split(src, store_dir, apply=True, unassigned="D3")
        except SystemExit as ex:
            again_err = str(ex)
        check("S7 — 이미 파일이 있는 작업 폴더에는 `--again` 없이 쓰지 않는다(섞이지 않게)",
              "--again" in again_err, again_err[:110])
        rep2 = ss.split(src, store_dir, apply=True, unassigned="D3", again=True)
        check("S7 — 다시 돌려도 중복이 없다(PK 가 같은 줄만 건너뛴다)",
              not rep2["moved"] and sum(rep2["already"].values()) == v["rows"]
              and rep2["verify"]["ok"], f"새로 {sum(rep2['moved'].values())} / 이미 "
              f"{sum(rep2['already'].values())}")
        con = sqlite3.connect(str(store_dir / "dept-D3.db"))
        try:
            kept = sorted(x[0] for x in con.execute("SELECT id FROM meeting"))
            kept_blk = [x[0] for x in con.execute("SELECT id FROM block")]
        finally:
            con.close()
        check("S7 — id 를 다시 매기지 않는다(옛 정수 id·ID 문자열 그대로 — 원칙 8)",
              kept and kept[0] in meeting_ids and kept_blk == ["ISS-2026-7001"],
              f"{kept} / {kept_blk}")
        pub_dir = paths.get_publish_dir()
        check("S7 — **게시 폴더는 건드리지 않는다**(올리는 일은 `store.publish()` 만 한다 — 남의 판을 "
              "덮지 않고 판 보관·쓰기 차례·게시 기록을 거친다)",
              not list(pub_dir.glob("*.db")) and not list(pub_dir.glob("*.tmp")),
              repr(sorted(q.name for q in pub_dir.iterdir())))

        # ── ③ 가른 결과를 각 PC 에 나눠 주고, **처음 켤 때 자기 파일이 올라가는지** 본다 ──
        def as_pc(owner, sub, *copy):
            """그 PC 가 된다 — 작업 폴더에서 **자기 파일만** 복사한다(남의 파일은 두지 않는다)."""
            d = tmp / sub
            d.mkdir(exist_ok=True)
            for nm in copy:
                shutil.copy2(store_dir / nm, d / nm)
            os.environ["MEETING_OWNER"] = owner
            os.environ["MEETING_STORE_PATH"] = str(d)
            paths.invalidate_cache()
            store.forget_cache()
            store.prepare()                  # 빈 공용 파일·닻 파일은 앱이 만든다
            return d

        as_pc(store.SHARED, "pc-plan", "shared.db")
        pub_plan = store.publish(force=True)
        as_pc("D5", "pc-D5", "dept-D5.db")
        pub_d5 = store.publish(force=True)
        check("S7 — 가른 뒤 각 PC 를 처음 켜면 **자기 파일이 그대로 게시된다**(첫 게시가 막히지 않는다)",
              pub_plan.get("published") == ["shared"] and pub_d5.get("published") == ["dept-D5"]
              and not pub_plan.get("failed") and not pub_d5.get("failed"),
              f"{pub_plan.get('published')} {pub_plan.get('skipped')} / {pub_d5.get('published')}")

        pc3 = as_pc("D3", "pc-D3", "dept-D3.db")
        e3 = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(e3)
        engines.append(e3)
        with _Session(e3) as s:
            mine = [x[0] for x in s.execute(text("SELECT id FROM block ORDER BY id")).all()]
            mine_meet = [x[0] for x in s.execute(
                text("SELECT title FROM meeting ORDER BY id")).all()]
        check("S7 — 가른 파일을 split 모드 앱이 **그대로 읽는다**(내 부서 자료가 보인다)",
              mine == ["ISS-2026-7001"] and mine_meet == ["자재부 자료"], f"{mine} / {mine_meet}")
        got = store.fetch(force=True)
        with _Session(e3) as s:
            allb = [x[0] for x in s.execute(text("SELECT id FROM block ORDER BY id")).all()]
            meets = sorted((x[0], x[1] or "") for x in s.execute(
                text("SELECT kind, owner_dept_id FROM meeting")).all())
            depts = s.execute(text("SELECT count(*) FROM department")).scalar()
            alert = store.setting_value(s, "alert_days:GT")
        check("S7 — 받아오기 뒤 남의 부서 자료·기준정보·공용 설정도 보인다(합본)",
              allb == ["ISS-2026-7001", "ISS-2026-7002"] and depts == 2 and alert == "14",
              f"{allb} / 부서 {depts} / 경보 {alert}")
        check("S7 — 회의 줄이 **둘로 보이지 않는다**(같은 PK 는 한 번만 — 내 파일이 이긴다)",
              meets == [("dept", "D3"), ("share", "")] and len(got.get("failed", [])) == 0,
              f"{meets} / {got.get('fetched')}")

        # ── ④ 운영 자료·NAS 를 건드리지 않는 받침 ──
        os.environ.pop("MEETING_DATA_PATH", None)
        paths.invalidate_cache()
        rc_nodata = ss.main(["--db", str(src), "--out", str(store_dir)])
        os.environ["MEETING_DATA_PATH"] = str(tmp / "data")
        paths.invalidate_cache()
        check("S7 — `MEETING_DATA_PATH` 없이 돌리면 멈춘다(기본값이 운영 폴더다)",
              rc_nodata == 2, f"종료 코드 {rc_nodata}")
        rc_unc = ss.main(["--db", str(src), "--out", r"\\\\nas\\share\\store"])
        check("S7 — 가른 파일을 네트워크 경로에 두지 않는다(결정 ⑩ — 로컬에서 쓰고 게시만 올린다)",
              rc_unc == 2, f"종료 코드 {rc_unc}")
        rc_unc_src = ss.main(["--db", r"\\\\nas\\share\\meeting.db", "--out", str(tmp / "x")])
        check("S7 — NAS 위 원본은 로컬로 복사해서 주라고 알려 준다(SQLite 가 UNC 를 URI 로 못 연다)",
              rc_unc_src == 2 and not (tmp / "x").exists(), f"종료 코드 {rc_unc_src}")
        live = paths.store_dir_choice()[0]
        rc_live = ss.main(["--db", str(src), "--out", str(live), "--apply"])
        check("S7 — 쓰는 store 폴더를 작업 폴더로 쓰지 않는다(남의 파일이 내 폴더에 쌓이지 않게)",
              rc_live == 2, f"종료 코드 {rc_live} / {live}")
        fresh = tmp / "dry"
        rc_dry = ss.main(["--db", str(src), "--out", str(fresh)])
        check("S7 — dry-run 은 **폴더조차 만들지 않는다**(아무것도 쓰지 않는다)",
              rc_dry == 0 and not fresh.exists(), f"종료 코드 {rc_dry} / 폴더 {fresh.exists()}")
    finally:
        for e in engines:
            e.dispose()
        for k, val in had.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = val
        paths.invalidate_cache()
        store.forget_cache()


def t_s8(c) -> None:
    """결정 ⑩ M17 S8 — S6·S7 이 보고만 하고 넘긴 **잔불 다섯**의 회귀 검사.

    자료를 잃는 것은 없었고, 셋은 화면이 한국어 안내 대신 500 이 되거나 조용히 넘어가던 것이다.
    ① 옛 화면의 `get_meeting()` 이 공유회 줄을 무조건 만들던 것 ② `StoreReadOnly` 처리기가 없어 500 이던 것
    ③ 사진 연결 떼기가 남의 줄을 조용히 0행으로 넘기던 것 ④ 외부 자료 붙이기가 새 ID 를 못 집던 것
    ⑤ 같은 회의 줄이 둘 생겼을 때 아무도 모르던 것.
    """
    import shutil
    import sqlite3
    import tempfile as _tf
    from datetime import date as _date

    from sqlalchemy import text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from app.services import importer as imp
    from app.services import meeting as mtg
    from app.services import photos as ph
    from app.services import studio as stu
    from app.services import writing as wr
    from modules import store

    # ── ④ 외부 자료 붙이기 — ID 에 소유자 코드가 들어간 꼴도 집는다(S4·S6) ──
    found = imp._ID_RE.findall(
        "지난주 ISS-2026-0142 와 ISS-2026-D3A-0007, PRB-2026-D5-0012 를 함께 봤습니다")
    check("S8 잔불 4 — 외부 자료 붙이기가 **소유자 코드가 든 ID** 도 집는다(옛 ID 도 그대로)",
          found == ["ISS-2026-0142", "ISS-2026-D3A-0007", "PRB-2026-D5-0012"], repr(found))

    # ── ② StoreReadOnly 처리기 — 500 이 아니라 한국어 안내(막는 것은 그대로) ──
    import asyncio

    from starlette.requests import Request as _Req

    from app.main import app as _app
    h = _app.exception_handlers.get(store.StoreReadOnly)
    msg = store.readonly_reason("D5", "이슈 ISS-2026-0001")
    api = asyncio.run(h(_Req({"type": "http", "path": "/api/x", "method": "POST", "headers": []}),
                        store.StoreReadOnly(msg))) if h else None
    page = asyncio.run(h(_Req({"type": "http", "path": "/issues", "method": "POST", "headers": []}),
                         store.StoreReadOnly(msg))) if h else None
    import json as _json
    keys = sorted(_json.loads(api.body).keys()) if api is not None else []
    check("S8 잔불 2 — 남의 파일에 쓰려 한 요청은 **403 + 한국어 안내**다(처리기가 없어 500 이던 것)",
          api is not None and api.status_code == 403 and page.status_code == 403
          and "요청" in msg and b"\xec\x9d\xbd" in page.body,   # 「읽기만」의 첫 글자
          f"{getattr(api, 'status_code', None)} / {msg[:40]}")
    check("S8 잔불 2 — 화면 스크립트가 보는 **세 키 모두**에 안내가 담긴다(「HTTP 403」만 보이지 않게)",
          keys == ["detail", "err", "error", "ok"] and _json.loads(api.body)["detail"] == msg, repr(keys))

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_s8_"))
    engines = []
    try:
        os.environ.pop("MEETING_OWNER", None)
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_DATA_PATH"] = str(tmp / "data")
        os.environ["MEETING_STORE_PATH"] = str(tmp / "single")
        paths.invalidate_cache()
        store.forget_cache()

        # ── ⑤ 중복 회의 줄 감지 — single 모드에서 일부러 둘을 만들어 본다 ──
        src = tmp / "data" / "meeting.db"
        src.parent.mkdir(parents=True, exist_ok=True)
        e0 = appdb._make_engine(f"sqlite:///{src.as_posix()}")
        engines.append(e0)
        appdb.Base.metadata.create_all(e0)
        with _Session(e0) as s:
            s.add_all([m.Department(id="D3", name="자재부", code="MAT", order_no=30),
                       m.Department(id="D5", name="전장부", code="ELE", order_no=50),
                       m.Week(id="2026-W44", start_date=_date(2026, 10, 26),
                              end_date=_date(2026, 11, 1))])
            s.flush()
            s.add_all([m.Meeting(week_id="2026-W44", kind="dept", title="자재부 자료", owner_dept_id="D3"),
                       m.Meeting(week_id="2026-W44", kind="share", title="공유회")])
            s.commit()
            none_yet = stu.duplicate_meetings(s)
            s.add(m.Meeting(week_id="2026-W44", kind="dept", title="자재부 자료(둘째 PC)",
                            owner_dept_id="D3"))
            s.commit()
            dups = stu.duplicate_meetings(s)
        check("S8 잔불 5 — 같은 (주차·갈래·부서)에 회의 줄이 둘이면 **설정 화면에 띄울 수 있게 찾아낸다**",
              not none_yet and len(dups) == 1 and "2026-W44" in dups[0] and "D3" in dups[0]
              and "2개" in dups[0], f"{none_yet} → {dups}")
        with _Session(e0) as s:
            stu.create_adhoc(s, "2026-W44", "hull", hull_id="SN2511")
            stu.create_adhoc(s, "2026-W44", "hull", hull_id="SN2512")
            stu.create_adhoc(s, "2026-W44", "review")
            stu.create_adhoc(s, "2026-W44", "review")
            s.commit()
            still = stu.duplicate_meetings(s)
        check("S8 잔불 5 — 한 주에 여럿이 **정상인 갈래**(호선별·리뷰)는 중복으로 세지 않는다(거짓 경고 금지)",
              still == dups, f"{still}")

        # ── ③ 사진 연결 떼기 — 내 이슈는 떼지고, 남의 부서 것은 막고 안내한다 ──
        with _Session(e0) as s:
            sec = m.Section(week_id="2026-W44", department_id="D3")
            s.add(sec)
            s.flush()
            s.add_all([
                m.Block(id="ISS-2026-8001", block_type="issue", title="내 이슈", status="진행",
                        owner_department_id="D3", created_week_id="2026-W44"),
                m.Block(id="ISS-2026-8002", block_type="issue", title="남의 부서 이슈", status="진행",
                        owner_department_id="D5", created_week_id="2026-W44"),
                m.Photo(id="PH-S8-1", file_path="photos/s8.jpg", sha256="s8-sha"),
            ])
            s.flush()
            s.add_all([m.PhotoLink(photo_id="PH-S8-1", block_id="ISS-2026-8001"),
                       m.PhotoLink(photo_id="PH-S8-1", block_id="ISS-2026-8002")])
            s.commit()
            ph.unlink(s, "PH-S8-1", "ISS-2026-8001", "main")
            s.commit()
            left = s.scalar(text("SELECT COUNT(*) FROM photo_link WHERE photo_id='PH-S8-1'").columns())
        check("S8 잔불 3 — single 모드(사내 반입 1차)의 사진 연결 떼기는 **지금 동작 그대로**다",
              left == 1 and (tmp / "data" / "meeting.db").exists(), f"남은 연결 {left}")

        # ── split 모드: D3 PC 를 차려 ①·③ 을 본다 ──
        def as_pc(owner, sub):
            d = tmp / sub
            d.mkdir(exist_ok=True)
            os.environ["MEETING_OWNER"] = owner
            os.environ["MEETING_STORE_PATH"] = str(d)
            paths.invalidate_cache()
            store.forget_cache()
            store.prepare()
            e = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
            store.install(e)
            engines.append(e)
            return e

        def seed_shared():
            """그 PC 의 로컬 공용 파일에 기준정보를 심는다(공용 PC 가 올린 판을 받은 모양 — t_s6 와 같다)."""
            con = sqlite3.connect(str(paths.owner_db_path("shared")))
            try:
                con.executescript(
                    "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D3','자재부','MAT',30);"
                    "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D5','전장부','ELE',50);"
                    "INSERT OR IGNORE INTO week (id,start_date,end_date) "
                    "VALUES ('2026-W45','2026-11-02','2026-11-08');")
                con.commit()
            finally:
                con.close()

        e3 = as_pc("D3", "pc-D3")
        seed_shared()
        with _Session(e3) as s:
            old_err = ""
            try:
                mtg.get_meeting(s, "2026-W45")       # 옛 화면 경로
            except stu.StudioError as ex:
                old_err = str(ex)
            s.rollback()
            made = sqlite3.connect(str(paths.owner_db_path("dept-D3"))).execute(
                "SELECT COUNT(*) FROM meeting WHERE kind='share'").fetchone()[0]
        check("S8 잔불 1 — 옛 화면도 공유회 줄을 몰래 만들지 않는다(500 이 아니라 **한국어 안내**, ㉯)",
              "읽기만" in old_err and "공용" in old_err and not made, f"{old_err[:90]} / {made}개")
        with _Session(e3) as s:
            s.add_all([
                m.Block(id="ISS-2026-8101", block_type="issue", title="내 이슈", status="진행",
                        owner_department_id="D3", created_week_id="2026-W45"),
                m.Block(id="ISS-2026-8102", block_type="issue", title="남의 부서 이슈", status="진행",
                        owner_department_id="D5", created_week_id="2026-W45"),
                m.Photo(id="PH-S8-2", file_path="photos/s8b.jpg", sha256="s8-sha-2"),
            ])
            s.flush()
            s.add_all([m.PhotoLink(photo_id="PH-S8-2", block_id="ISS-2026-8101"),
                       m.PhotoLink(photo_id="PH-S8-2", block_id="ISS-2026-8102")])
            s.commit()
            unlink_err = ""
            try:
                ph.unlink(s, "PH-S8-2", "ISS-2026-8102", "main")   # 남의 부서 이슈의 연결
                s.commit()
            except wr.WriteError as ex:
                unlink_err = str(ex)
                s.rollback()
            kept = s.scalar(text("SELECT COUNT(*) FROM photo_link WHERE photo_id='PH-S8-2'").columns())
        check("S8 잔불 3 — 남의 부서 사진 연결은 **조용히 0행이 되지 않고** 요청으로 안내한다",
              "읽기만" in unlink_err and "요청" in unlink_err and kept == 2,
              f"{unlink_err[:80]} / 남은 연결 {kept}")
        with _Session(e3) as s:
            link_err = ""
            try:                        # 남의 이슈에 **붙이는** 자리에서 미리 막는다(떼지 못하는 연결이 생기지 않게)
                ph.link(s, s.get(m.Photo, "PH-S8-2"), s.get(m.Block, "ISS-2026-8102"), "before")
                s.commit()
            except wr.WriteError as ex:
                link_err = str(ex)
                s.rollback()
            ann_err = ""
            try:
                ph.save_annotation(s, s.get(m.Photo, "PH-S8-2"), s.get(m.Block, "ISS-2026-8102"),
                                   {"shapes": [], "markers": []})
                s.commit()
            except wr.WriteError as ex:
                ann_err = str(ex)
                s.rollback()
            n_link = s.scalar(text("SELECT COUNT(*) FROM photo_link WHERE photo_id='PH-S8-2'").columns())
        check("S8 잔불 3 — 사진 연결·마킹은 **그 이슈가 있는 파일**에만 생긴다(붙이는 자리에서 막는다)",
              "읽기만" in link_err and "읽기만" in ann_err and n_link == 2,
              f"{link_err[:60]} / {ann_err[:60]} / 연결 {n_link}")
        with _Session(e3) as s:     # 외부 자료 「붙이기」를 남의 이슈에 적용하면 조용히 넘어가지 않는다
            job = m.ImportJob(kind="pptx", title="외부 자료.pptx", week_id="2026-W45", dept_id="D3")
            s.add(job)
            s.flush()
            s.add(m.ImportPiece(job_id=job.id, no=1, kind="slide", title="남의 이슈에 붙이기",
                                text="내용", decision="link", block_id="ISS-2026-8102",
                                line="이번 주 한 줄"))
            s.flush()
            rep = imp.apply(s, job)
            left = s.scalar(text("SELECT COUNT(*) FROM import_piece WHERE applied=0").columns())
            s.rollback()
        check("S8 — 외부 자료 「붙이기」가 **남의 PC 이슈**면 사유를 돌려주고 조각을 남긴다(조용히 넘기지 않는다)",
              not rep.linked and len(rep.errors) == 1 and "읽기만" in rep.errors[0] and left == 1,
              f"{rep.errors[:1]} / 남은 조각 {left}")

        # ── 기획 PC 가 받아온 뒤 회의 줄이 한 번씩만 보인다(합본 중복 없음 — S7 리뷰가 넘긴 시험) ──
        with _Session(e3) as s:
            stu.ensure_week_meetings(s, "2026-W45")  # 부서 PC 가 화면을 열어 자기 회의 줄을 만든다
            s.commit()
        store.publish(force=True)                    # D3 PC 가 자기 파일을 올린다
        ep = as_pc(store.SHARED, "pc-plan")
        seed_shared()
        with _Session(ep) as s:
            s.add(m.Meeting(week_id="2026-W45", kind="share", title="공유회"))
            s.commit()
        got = store.fetch(force=True)
        with _Session(ep) as s:
            seen = sorted((x.kind, x.owner_dept_id or "") for x in stu.week_meetings(s, "2026-W45"))
            warn = stu.duplicate_meetings(s)
        check("S8 — 기획 PC 가 받아온 뒤에도 회의 줄이 **한 번씩만** 보인다(합본이 겹쳐 보이지 않는다)",
              seen == [("dept", "D3"), ("share", "")] and not warn,
              f"{seen} / 경고 {warn} / 받음 {got.get('fetched')}")
    finally:
        for e in engines:
            e.dispose()
        for k, val in had.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = val
        paths.invalidate_cache()
        store.forget_cache()


def t_s9(c) -> None:
    """결정 ⑩ M17 S9 — 부서 자료의 **제출 상태를 추가 전용 줄로**(결정 ⑩-c, 2026-11-30).

    그 주 부서 회의 줄은 **먼저 화면을 연 PC 의 파일**에 있어(㉯) 제출(상태·판 번호를 고치는 일)이
    그 PC 에서만 됐다. 상태를 새 줄로 쌓아 **부서의 어느 PC 에서나** 제출되게 한 것을 본다.
    ① 같은 부서 둘째 PC 에서 제출 ② 기획 PC 의 제출 현황·참조 판 ③ 옛 자료(줄 없음)
    ④ 「수정됨」이 새 줄로 쌓이고 다시 제출하면 다음 판 ⑤ single 모드는 지금 동작 그대로.
    """
    import sqlite3
    import tempfile as _tf
    from datetime import date as _date

    from sqlalchemy import text
    from sqlalchemy.orm import Session as _Session

    import config.paths as paths
    from app import db as appdb
    from app import models as m
    from app.services import studio as stu
    from modules import store
    from scripts import split_store as sps

    BC = ("id, block_type, title, owner_department_id, created_week_id, status, body, row_version, origin, "
          "draft_state, cause_text, action_text, decision_needed, important, due_event, alert_off_reason")

    def blk(bid, title, dept="D3"):
        return (f"INSERT INTO block ({BC}) VALUES ('{bid}','issue','{title}','{dept}','2026-W43','진행','',0,"
                "'memo','none','','','',0,'','')")

    # ── 새 표가 **양쪽에** 등록됐나 (빠뜨리면 이전 스크립트가 멈춘다) ──
    check("S9 — 제출 상태 표가 **소유자 지도와 이전 스크립트 양쪽에** 등록됐다(한쪽만이면 S7 이 멈춘다)",
          "meeting_status" in store.SPLIT_TABLES and store.owner_of("meeting_status") == "양쪽"
          and "meeting_status" in store.tables_for(store.SCHEMA_DP)
          and "meeting_status" in store.tables_for(store.SCHEMA_CO)
          and bool(sps.owner_sql("meeting_status")[0]) and "meeting_status" in sps.all_tables())
    check("S9 — 제출 상태 줄은 **덧붙이는 기록**이라 가리지 않는다(`ROW_OWNED` 가 아니다 — 둘 다 보인다)",
          "meeting_status" not in store.ROW_OWNED and "meeting_status" not in store.FOLD_TABLES)

    had = {k: os.environ.get(k) for k in ("MEETING_OWNER", "MEETING_DEPT", "MEETING_DATA_PATH",
                                          "MEETING_STORE_PATH")}
    tmp = Path(_tf.mkdtemp(prefix="meeting_s9_"))
    nas = tmp / "nas"                       # 게시 폴더(PC 들이 함께 보는 곳)
    engines = []

    def be(owner, sub):
        """그 PC 가 된다 — 소유자와 쓰는 폴더만 바꾼다(게시 폴더는 공유)."""
        os.environ["MEETING_OWNER"] = owner
        os.environ.pop("MEETING_DEPT", None)
        os.environ["MEETING_STORE_PATH"] = str(tmp / sub)
        os.environ["MEETING_DATA_PATH"] = str(nas)
        paths.invalidate_cache()
        store.prepare()

    def engine():
        e = appdb._make_engine(f"sqlite:///{paths.db_path().as_posix()}")
        store.install(e)
        engines.append(e)
        return e

    def seed_masters():
        """그 PC 의 로컬 공용 파일에 기준정보를 심는다(공용 PC 가 올린 판을 받은 모양)."""
        con = sqlite3.connect(str(paths.owner_db_path("shared")))
        try:
            con.executescript(
                "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D3','자재부','MAT',30);"
                "INSERT OR IGNORE INTO department (id,name,code,order_no) VALUES ('D5','전장부','ELE',50);"
                "INSERT OR IGNORE INTO week (id,start_date,end_date) "
                "VALUES ('2026-W43','2026-10-19','2026-10-25');"
                "INSERT OR IGNORE INTO week (id,start_date,end_date) "
                "VALUES ('2026-W40','2026-09-28','2026-10-04');")
            con.commit()
        finally:
            con.close()

    def one(path, sql, args=()):
        con = sqlite3.connect(str(path))
        try:
            return con.execute(sql, args).fetchone()
        finally:
            con.close()

    try:
        # ── ① 자재부 a PC — 그 주 회의 줄을 만들고 장 하나를 넣어 올린다 ──
        be("D3a", "pcA")
        seed_masters()
        eA = engine()
        with _Session(eA) as s:
            stu.ensure_week_meetings(s, "2026-W43")
            s.commit()
            s.execute(text(blk("ISS-S9-A", "a PC 가 쓴 초안")))
            s.commit()
            mtA = stu.week_meeting(s, "2026-W43", "dept", "D3")
            a_mid = mtA.id
            stu.add_item(s, mtA, "ISS-S9-A")
            s.commit()
        store.publish(force=True)

        # ── ② 같은 부서 b PC — **남의 파일에 있는 회의 줄**인데 제출이 된다(이 조각의 완료 기준) ──
        be("D3b", "pcB")
        seed_masters()
        store.fetch()
        eB = engine()
        dpB = paths.owner_db_path("dept-D3b")
        with _Session(eB) as s:
            mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            mt_id = mt.id if mt is not None else None
            row_mine = store.row_is_mine(s, "meeting", "id", mt.id)
            row_editable = stu.may_edit_row(s, mt)
            s.execute(text(blk("ISS-S9-B", "b PC 가 쓴 초안")))
            s.commit()
            itB = stu.add_item(s, mt, "ISS-S9-B")
            v1 = stu.submit(s, mt)
            s.commit()
            st1, n_items, v1_ver, itB_id = stu.meeting_status(s, mt), len(stu.items(s, mt)), v1.version, itB.id
        check("S9 완료기준 — 같은 부서 **둘째 PC** 에서 제출이 된다(그 주 회의 줄은 첫째 PC 파일에 있다)",
              mt_id == a_mid and not row_mine and not row_editable
              and st1 == ("제출", 1) and v1_ver == 1 and n_items == 2,
              f"{st1} / 내 줄 {row_mine} / 줄 편집 {row_editable} / 장 {n_items}")
        check("S9 — 제출은 **내 파일의 새 줄**이고 남의 회의 줄은 그대로다(파일을 넘는 UPDATE 0행 방지)",
              one(dpB, "SELECT status, version, by_owner FROM meeting_status WHERE meeting_id=?",
                  (a_mid,)) == ("제출", 1, "D3b")
              and one(paths.get_publish_dir() / "dept-D3a.db",
                      "SELECT status, version FROM meeting WHERE id=?", (a_mid,)) == ("구성 중", 0)
              and one(dpB, "SELECT version FROM meeting_version WHERE meeting_id=?", (a_mid,)) == (1,))

        # ── ③ 제출 뒤 고치면 「수정됨」이 새 줄로 · 다시 제출하면 **다음 판** ──
        with _Session(eB) as s:
            mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            stu.update_item(s, s.get(m.ReportItem, itB_id), "line", "b PC 가 한 줄을 고친다")
            s.commit()
            st2 = stu.meeting_status(s, mt)
            v2 = stu.submit(s, mt)
            s.commit()
            st3 = stu.meeting_status(s, mt)
            rows = [(r.status, r.version, r.by_owner) for r in stu.status_rows(s, mt)]
            ats = [r.created_at for r in stu.status_rows(s, mt)]
            lv = stu.latest_version(s, mt)
            v2_ver = v2.version
            lv_same = lv is not None and lv.id == v2.id and lv.version == 2
        check("S9 — 제출 뒤 자료를 고치면 「수정됨」이 **새 줄로** 쌓인다(판 번호는 그대로)",
              st2 == ("수정됨", 1) and rows[:2] == [("제출", 1, "D3b"), ("수정됨", 1, "D3b")], repr(rows))
        check("S9 — 다시 제출하면 **다음 판**이고, 참조 판은 최신 상태 줄이 가리키는 판이다",
              st3 == ("제출", 2) and v2_ver == 2 and lv_same and len(rows) == 3, f"{st3} / {rows}")
        check("S9 — 상태 줄의 시각은 **앞 줄보다 늦다**(PC 시계가 어긋나도 순서가 뒤집히지 않는다)",
              all(a <= b for a, b in zip(ats, ats[1:])), repr([str(x) for x in ats]))
        store.publish(force=True)

        # ── ④ 기획(공용) PC — 공유회의 제출 현황·참조 판이 맞게 보인다(받아오기 뒤 합본으로) ──
        be("공용", "pcC")
        seed_masters()
        store.fetch()
        eC = engine()
        with _Session(eC) as s:
            stu.ensure_week_meetings(s, "2026-W43")
            s.commit()
            share = stu.week_meeting(s, "2026-W43", "share")
            dm = stu.week_meeting(s, "2026-W43", "dept", "D3")
            cst = stu.meeting_status(s, dm)
            cver = stu.latest_version(s, dm)
            cver_ver = cver.version if cver is not None else None
            d = stu.deck(s, share)
            sec = next(x for x in d["sections"] if x["dept_id"] == "D3")
            refs = [it for it in sec["items"] if it["ref"] == dm.id]
            ref_ids = sorted({b["id"] for it in refs for b in it["blocks"]})
            submit = d["cover"]["submit"]
            from app import main as appmain
            tiles = {x["id"]: (x["state"], x["done"]) for x in appmain._dept_submissions(s, "2026-W43")}
            sub_err = ""                        # 「제출은 부서」 — 기획 PC 는 남의 부서 자료를 제출하지 않는다
            try:
                stu.submit(s, dm)
            except stu.StudioError as e:
                sub_err = str(e)
            s.rollback()
            n_after = len(stu.status_rows(s, dm))
        check("S9 완료기준 — 기획 PC 의 **공유회 제출 현황**이 맞게 보인다(둘째 PC 가 낸 판이다)",
              cst == ("제출", 2) and sec["state"] == "제출 2판" and submit == "1/2"
              and tiles.get("D3") == ("제출 2판", True), f"{cst} / {sec['state']} / {submit} / {tiles}")
        check("S9 완료기준 — 공유회가 **그 판을 참조로** 싣는다(두 PC 의 장이 다 보인다)",
              cver_ver == 2 and refs and ref_ids == ["ISS-S9-A", "ISS-S9-B"], f"{cver_ver} / {ref_ids}")
        check("S9 — 「제출은 부서」 — 기획 PC 가 부서 자료를 제출하려 하면 막고 상태 줄도 생기지 않는다",
              "읽기만" in sub_err and n_after == 3, f"{sub_err[:80]} / 줄 {n_after}")

        # ── 받아오기 전에 **두 PC 가 각자 제출**하면 — 둘 다 남고 번호는 되돌아가지 않는다 ──
        be("D3a", "pcA")
        eA2 = engine()                      # a PC 는 b PC 의 게시본을 아직 받지 않았다
        with _Session(eA2) as s:
            mt = stu.week_meeting(s, "2026-W43", "dept", "D3")
            blind = stu.meeting_status(s, mt)
            vA = stu.submit(s, mt)
            s.commit()
            vA_ver = vA.version
        store.publish(force=True)
        be("공용", "pcC")
        store.fetch(force=True)
        eC2 = engine()
        with _Session(eC2) as s:
            dm = stu.week_meeting(s, "2026-W43", "dept", "D3")
            both = [(r.status, r.version, r.by_owner) for r in stu.status_rows(s, dm)]
            now_st = stu.meeting_status(s, dm)
            lv2 = stu.latest_version(s, dm)
            lv2_ver = lv2.version if lv2 is not None else None
            nxt = stu.submitted_max(s, dm) + 1
        check("S9 — 서로 못 받은 두 PC 가 각자 제출해도 **두 판·두 줄이 다 남는다**(자료가 사라지지 않는다)",
              blind == ("구성 중", 0) and vA_ver == 1 and len(both) == 4
              and sorted(r for r in both if r[1] == 1) == [("수정됨", 1, "D3b"), ("제출", 1, "D3a"),
                                                           ("제출", 1, "D3b")],
              f"{blind} / {both}")
        check("S9 — 같은 번호가 둘이어도 **번호가 되돌아가지 않는다**(판 번호가 순서를 정한다 — 다음은 3판)",
              now_st == ("제출", 2) and lv2_ver == 2 and nxt == 3,
              f"{now_st} / 참조 {lv2_ver} / 다음 {nxt}")

        # ── ⑤ 옛 자료 — 상태 줄이 없고 `meeting.status` 만 있는 회의는 **지금과 똑같이** 보인다 ──
        be("D3b", "pcB")
        eB2 = engine()
        con = sqlite3.connect(str(dpB))
        try:
            con.execute("INSERT INTO meeting (id, week_id, kind, title, owner_dept_id, status, version, "
                        "order_json) VALUES (70001,'2026-W40','dept','옛 자재부 자료','D3','제출',3,'')")
            con.execute("INSERT INTO meeting_version (id, meeting_id, version, published_at, snapshot_json) "
                        "VALUES (70002,70001,3,'2026-10-01 09:00:00',?)",
                        ('{"meeting": {"week": "2026-W40"}, "sections": [], "cover": {}}',))
            con.commit()
        finally:
            con.close()
        with _Session(eB2) as s:
            old = s.get(m.Meeting, 70001)
            o1 = stu.meeting_status(s, old)
            ov = stu.latest_version(s, old)
            ov_ver = ov.version if ov is not None else None
            stu.add_item(s, old, "ISS-S9-B")        # 옛 판 뒤에 고치면 「수정됨」이 **새 줄로** 이어진다
            s.commit()
            o2 = stu.meeting_status(s, old)
            o_rows = [(r.status, r.version) for r in stu.status_rows(s, old)]
        check("S9 완료기준 — 옛 자료(상태 줄 없음)는 **옛 `meeting.status`·판 번호**를 그대로 보여 준다",
              o1 == ("제출", 3) and ov_ver == 3, f"{o1} / {ov_ver}")
        check("S9 — 옛 자료에도 새 줄이 이어진다(옛 칸은 건드리지 않는다 — 원본은 바꾸지 않는다)",
              o2 == ("수정됨", 3) and o_rows == [("수정됨", 3)]
              and one(dpB, "SELECT status, version FROM meeting WHERE id=70001") == ("제출", 3),
              f"{o2} / {o_rows}")

        # ── ⑥ single 모드(사내 반입 1차) — 제출·수정됨·발행이 **지금 동작 그대로**다 ──
        os.environ.pop("MEETING_OWNER", None)
        os.environ["MEETING_DATA_PATH"] = str(tmp / "solo")
        os.environ["MEETING_STORE_PATH"] = str(tmp / "solo")
        paths.invalidate_cache()
        store.forget_cache()
        src = tmp / "solo" / "meeting.db"
        src.parent.mkdir(parents=True, exist_ok=True)
        e0 = appdb._make_engine(f"sqlite:///{src.as_posix()}")
        engines.append(e0)
        appdb.Base.metadata.create_all(e0)
        with _Session(e0) as s:
            s.add_all([m.Department(id="D3", name="자재부", code="MAT", order_no=30),
                       m.Week(id="2026-W43", start_date=_date(2026, 10, 19), end_date=_date(2026, 10, 25))])
            s.flush()
            dept = m.Meeting(week_id="2026-W43", kind="dept", title="자재부 자료", owner_dept_id="D3")
            sh = m.Meeting(week_id="2026-W43", kind="share", title="공유회")
            s.add_all([dept, sh])
            s.execute(text(blk("ISS-S9-S1", "단독 초안 1")))
            s.execute(text(blk("ISS-S9-S2", "단독 초안 2")))
            s.execute(text(blk("ISS-S9-S3", "단독 초안 3")))
            s.commit()
            stacks = stu.stacks_status(dept)
            stu.add_item(s, dept, "ISS-S9-S1")
            stu.submit(s, dept)
            s.commit()
            col1 = (dept.status, dept.version)
            fn1 = stu.meeting_status(s, dept)
            n_rows = len(stu.status_rows(s, dept))
            stu.add_item(s, dept, "ISS-S9-S2")
            s.commit()
            col2 = (dept.status, dept.version)
            stu.add_item(s, sh, "ISS-S9-S3")
            stu.publish(s, sh)
            s.commit()
            col3 = (sh.status, sh.version)
        check("S9 — single 모드는 **쌓지 않고** 지금처럼 회의 줄의 칸을 고친다(사내 반입 1차 그대로)",
              not stacks and col1 == ("제출", 1) and n_rows == 0 and col2 == ("수정됨", 1),
              f"{col1} / 줄 {n_rows} / {col2}")
        check("S9 — single 모드에서 읽는 함수가 **칸과 같은 값**을 돌려주고 발행도 그대로다",
              fn1 == col1 and col3 == ("발행", 1), f"{fn1} / {col3}")

        # ── 이전 스크립트가 상태 줄을 **그 회의의 부서 파일**로 가른다(가르는 규칙 글귀를 실제 SQL 로 본다) ──
        con = sqlite3.connect(str(src))
        try:
            con.execute("INSERT INTO meeting_status (meeting_id, status, version, by_owner, note, created_at) "
                        "SELECT id, '제출', 1, '', '', '2026-10-23 09:00:00' FROM meeting WHERE kind='dept'")
            con.execute("INSERT INTO meeting_status (meeting_id, status, version, by_owner, note, created_at) "
                        "SELECT id, '발행', 1, '', '', '2026-10-23 10:00:00' FROM meeting WHERE kind='share'")
            con.commit()
        finally:
            con.close()
        srccon = sps.open_src(src)
        try:
            owners = sorted(x[0] for x in srccon.execute(
                f"SELECT {sps.owner_expr('meeting_status')} FROM src.meeting_status t").fetchall())
            files = sorted({sps.file_for("meeting_status", o) for o in owners})
        finally:
            srccon.close()
        check("S9 — 이전 스크립트가 상태 줄을 **그 회의의 주인**에게 가른다(부서 자료 → 부서 파일)",
              owners == sorted(["D3", store.SHARED]) and files == ["dept-D3", "shared"],
              f"{owners} / {files}")
    finally:
        for e in engines:
            e.dispose()
        for k, v in had.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        paths.invalidate_cache()
        store.forget_cache()


def t_llm_c(c) -> None:
    t_llm()


# 묶음 순서 = 실행 순서. 앞 묶음이 만든 데이터를 뒤 묶음이 쓴다. tests/test_NN_*.py 도 이 순서를 따른다
GROUPS = (t_masters_api, t_hub, t_llm_c, t_write_flow, t_carry, t_photos, t_metrics, t_meeting, t_export,
          t_knowledge, t_save_and_extract,          # 블록 ID 를 새로 쓰므로 뒤쪽에
          t_unregistered, t_dashboard_report, t_settings, t_central, t_m9, t_m10, t_m11, t_m12, t_m13, t_f16_f21, t_events, t_storage, t_nas, t_free, t_free_link, t_free_scope, t_free_merge, t_free_adopt, t_edit_lock, t_free_ppt,
          t_store, t_publish, t_s4, t_s5, t_s6, t_s7, t_s8, t_s9)   # M17 S2~S9 — 임시 폴더에 제 파일을 만들어 쓰므로 맨 뒤에


def main() -> int:
    for fn in (t_paths, t_switch, t_tokens, t_weeks, t_sn, t_app):
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — 한 묶음이 죽어도 나머지는 돌린다
            import traceback; traceback.print_exc()
            check(f"{fn.__name__} 실행", False, repr(e))
    n_fail = sum(1 for ok, _ in _results if not ok)
    print("-" * 64)
    print(f"{'[FAIL]' if n_fail else '[PASS]'} {len(_results) - n_fail}/{len(_results)} 통과")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
