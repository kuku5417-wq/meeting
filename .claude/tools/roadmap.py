"""ROADMAP.md 진행율 관리.

사용법
  python roadmap.py update [ROADMAP.md 경로]   진행율 표를 체크박스 기준으로 다시 계산해 파일에 반영
  python roadmap.py brief                      세션 시작 훅: 진행율·현재 단계·다음 할 일을 출력 (Claude 맥락에 들어감)
  python roadmap.py check                      종료 훅: 작업 파일이 바뀌었는데 ROADMAP.md가 그대로면
                                               한 번 막고 갱신을 요청. 커밋 안 한 변경이 없으면
                                               마지막 커밋(git show HEAD)을 같은 기준으로 본다

ROADMAP.md 형식
  ### P1. 단계 이름           단계 제목
  - [x] 작업                  완료
  - [ ] 작업                  남음
  - [~] 작업                  진행 중 (남음으로 계산)
  - [!] 작업                  막힘 (남음으로 계산)
  - [-] 작업                  취소 (계산에서 제외)
  <!-- progress:start --> ... <!-- progress:end -->   이 사이를 스크립트가 다시 쓴다
  ## 다음 할 일                이 섹션의 내용을 세션 시작 때 보여준다

정본은 shi 플러그인의 `plugins/shi/tools/` 다. 프로젝트 `.claude/tools/` 에 있는 것은 **사본**이니
거기서 고치지 않는다 — shi_dev 에서 고치고 `/shi:init` 으로 다시 맞춘다(init 이 판을 보고 덮는다).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SHI_TOOL_VERSION = "0.7.0"   # /shi:init 이 이 줄을 보고 프로젝트 사본을 갱신한다

ROADMAP_NAME = "ROADMAP.md"
START, END = "<!-- progress:start -->", "<!-- progress:end -->"
PHASE_RE = re.compile(r"^###\s+(P\d+)\.\s*(.+?)\s*$")
TASK_RE = re.compile(r"^\s*-\s\[(.)\]\s+(.+)$")
BAR_WIDTH = 10
NEXT_HEADING = "## 다음 할 일"
HANDOFF_NAME = "사내망_이전.md"
IGNORED_FOR_CHECK = {ROADMAP_NAME, "workinglog.md", HANDOFF_NAME}
PATH_ARG_INDEX = 2


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def parse(text: str) -> list[dict]:
    phases, current = [], None
    for line in text.splitlines():
        m = PHASE_RE.match(line)
        if m:
            current = {"id": m.group(1), "name": m.group(2), "done": 0, "total": 0, "open": []}
            phases.append(current)
            continue
        t = TASK_RE.match(line)
        if t and current is not None:
            mark, title = t.group(1), t.group(2).strip()
            if mark == "-":
                continue
            current["total"] += 1
            if mark.lower() == "x":
                current["done"] += 1
            else:
                current["open"].append(title)
    return phases


def pct(done: int, total: int) -> int:
    return round(done * 100 / total) if total else 0


def bar(p: int) -> str:
    filled = round(p * BAR_WIDTH / 100)
    return "█" * filled + "░" * (BAR_WIDTH - filled)


def summary(phases: list[dict]) -> tuple[int, str]:
    done = sum(p["done"] for p in phases)
    total = sum(p["total"] for p in phases)
    overall = pct(done, total)
    current = next((p for p in phases if p["done"] < p["total"]), None)
    rows = [
        f"**전체 진행율 {overall}%** ({done}/{total}) {bar(overall)}",
        f"현재 단계: {current['id']}. {current['name']}" if current else "현재 단계: 모든 단계 완료",
        "",
        "| 단계 | 진행 | 진행율 | 막대 |",
        "|---|---|---|---|",
    ]
    for p in phases:
        pp = pct(p["done"], p["total"])
        rows.append(f"| {p['id']}. {p['name']} | {p['done']}/{p['total']} | {pp}% | {bar(pp)} |")
    return overall, "\n".join(rows)


def update(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print(f"{path.name}: {START} / {END} 표시가 없어 갱신하지 못함", file=sys.stderr)
        return 1
    overall, table = summary(parse(text))
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    path.write_text(f"{head}{START}\n{table}\n{END}{tail}", encoding="utf-8")
    print(f"{path.name} 갱신: 전체 {overall}%")
    return 0


def next_section(text: str) -> str:
    if NEXT_HEADING not in text:
        return ""
    body = text.split(NEXT_HEADING, 1)[1]
    body = re.split(r"\n## ", body, maxsplit=1)[0]
    return body.strip()


def net_note() -> str:
    """사내망 고정본이고 인계 문서가 있으면 그것부터 읽으라는 한 줄."""
    try:
        net = json.loads((project_dir() / ".claude" / "shi.json").read_text(encoding="utf-8")).get("net")
    except (OSError, ValueError):
        return ""
    if net == "internal" and (project_dir() / HANDOFF_NAME).exists():
        return f"[사내망] {HANDOFF_NAME}부터 읽고 A(점검) → B(이어 하기) 순서로 진행한다. /shi:migrate-net"
    return ""


def brief() -> int:
    note = net_note()
    if note:
        print(note)
    path = project_dir() / ROADMAP_NAME
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8")
    phases = parse(text)
    overall, _ = summary(phases)
    current = next((p for p in phases if p["done"] < p["total"]), None)
    lines = [f"[ROADMAP] {path.parent.name} 전체 진행율 {overall}%"]
    if current:
        lines.append(f"현재 단계: {current['id']}. {current['name']} ({current['done']}/{current['total']})")
    nxt = next_section(text)
    if nxt:
        lines += ["다음 할 일:", nxt]
    elif current:
        lines += ["다음 할 일 (미완료 작업 앞 3개):"] + [f"- {t}" for t in current["open"][:3]]
    branch = git_out(["git", "branch", "--show-current"])
    changed = changed_files()
    if branch:
        listed = f" ({', '.join(changed[:5])})" if changed else ""
        lines.append(f"브랜치: {branch} / 커밋 안 한 변경 {len(changed)}개{listed}")
    lines.append("작업을 마치면 ROADMAP.md의 체크박스와 '다음 할 일'을 고치고 roadmap.py update로 진행율을 갱신한다.")
    print("\n".join(lines))
    return 0


def git_out(args: list[str], keep_indent: bool = False) -> str:
    """git 출력. keep_indent=True 면 **왼쪽 공백을 지킨다**(status --porcelain 의 상태 두 칸)."""
    try:
        out = subprocess.run(args, cwd=project_dir(), capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return ""
    return out.rstrip("\n") if keep_indent else out.strip()


def changed_files() -> list[str]:
    """커밋 안 한 변경 파일 목록.

    `status --porcelain` 의 앞 두 칸은 상태 기호이고 **스테이지 안 한 변경은 첫 칸이 공백**이다
    (` M ROADMAP.md`). 출력 전체를 strip 하면 첫 줄의 그 공백이 날아가 `line[3:]` 이 파일명의
    첫 글자를 먹는다(`OADMAP.md`) — 로드맵을 고쳤는데도 종료 훅이 막는 헛경보가 됐다(2026-12-07 실측).
    `ROADMAP.md` 는 대문자라 git 정렬에서 거의 늘 첫 줄이어서 하필 가장 흔한 경우에 터졌다.
    """
    out = git_out(["git", "-c", "core.quotepath=false", "status", "--porcelain"], keep_indent=True)
    return [line[3:].strip().strip('"') for line in out.splitlines() if line.strip()]


def last_commit_files() -> list[str]:
    """마지막 커밋에 들어간 파일 목록. 커밋이 없거나 git이 아니면 빈 목록(조용히 통과)."""
    out = git_out(["git", "-c", "core.quotepath=false", "show", "--name-only", "--pretty=format:", "HEAD"])
    return [line.strip().strip('"') for line in out.splitlines() if line.strip()]


def missing_roadmap(paths: list[str]) -> bool:
    """작업 파일은 있는데 ROADMAP.md는 없는가. 두 경로(커밋 전·마지막 커밋)에 같게 쓴다."""
    work = [f for f in paths if Path(f).name not in IGNORED_FOR_CHECK]
    return bool(work) and ROADMAP_NAME not in {Path(f).name for f in paths}


def check() -> int:
    data = json.load(sys.stdin) if not sys.stdin.isatty() else {}
    if data.get("stop_hook_active"):
        return 0  # 이미 한 번 요청했으면 다시 막지 않는다 (무한 반복 방지)
    if not (project_dir() / ROADMAP_NAME).exists():
        return 0
    # 커밋 안 한 변경이 있으면 그것으로 판단한다.
    # 깨끗하면 마지막 커밋을 본다 — /shi:relay 는 작업 세션에 "통과하면 커밋"을 지시하므로
    # 성실하게 커밋한 세션일수록 작업 트리가 깨끗해 예전 판은 그냥 침묵했다.
    changed = changed_files()
    if changed:
        target, where = changed, "작업 파일이 바뀌었는데"
    else:
        target, where = last_commit_files(), "마지막 커밋에 작업 파일이 들어 있는데"
    if missing_roadmap(target):
        print(
            f"{where} ROADMAP.md가 갱신되지 않았다. "
            "완료한 작업을 [x]로 바꾸고 '다음 할 일'을 고친 뒤 "
            "python -X utf8 .claude/tools/roadmap.py update 로 진행율을 갱신하라. "
            "로드맵에 해당하는 작업이 아니면 그 이유를 한 줄로 말하고 끝내도 된다.",
            file=sys.stderr,
        )
        return 2
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows 기본 인코딩(cp949)에서 깨지지 않게
    cmd = sys.argv[1] if len(sys.argv) > 1 else "brief"
    if cmd == "update":
        path = Path(sys.argv[PATH_ARG_INDEX]) if len(sys.argv) > PATH_ARG_INDEX else project_dir() / ROADMAP_NAME
        return update(path)
    if cmd == "brief":
        return brief()
    if cmd == "check":
        return check()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
