"""검사 수 확인 — _smoke.py 와 같은 수를 돌았는지(빠진 묶음이 없는지)."""
import _smoke as sm

EXPECTED_MIN_CHECKS = 730   # 2026-11-24 단계 2(13)+5(11)+11(7)+⑦15-2(12)+15-3(11)+15-4(14)+15-5(16)+15-6(12)+15-7(11)+15-8(6)+bat(2) → 456 → 571
                            # 2026-11-30 결정 ⑩ M17 S2 소유자별 파일·읽기 뷰·발견1·발견3·id 밴드·로컬 고정(35) → 606
                            # 2026-11-30 결정 ⑩ M17 S3 게시·판 보관·끊김·db_guard(23) + 편집 잠금 파일화(4) → 633
                            #            + S3 리뷰 반영(깨진 사본·이름 바꾸기 실패·폴더 복구·잠금 경쟁 9) → 642
                            # 2026-11-30 결정 ⑩ M17 S4 ID 코드·요청 안내·이관 대장·쓰기 차례·종결 승인 새 줄(34) → 676
                            #            + S4 리뷰 반영(되돌리기·재요청·인과 순서·남의 섹션·띠·차례·덮어쓰기 10) → 686
                            #            + S4 2차 리뷰(옛 한 줄 되돌리기 1) → 687
                            #            + 판 보관 간격(시간당 1판 + 날마다 1판, 사용자 결정 4 + 리뷰 2) → 693
                            # 2026-11-30 결정 ⑩ M17 S5 남의 게시본 받아오기·합본·읽기 전용·끊김·12개 이상·밴드 실측 2(27 + 수식 1) → 721
                            #            + S5 리뷰 반영(소유자 쪽이 이긴다·양쪽 표 겹침·별칭 접힘·없는 세대·대소문자 9) → 730


def test_check_count():
    n = len(sm._results)
    assert n >= EXPECTED_MIN_CHECKS, f"검사 수 {n} < {EXPECTED_MIN_CHECKS} — 빠진 묶음이 있다"


def test_all_groups_have_a_file():
    """_smoke.GROUPS 의 묶음이 모두 tests/ 어딘가에서 불린다."""
    from pathlib import Path
    text = "".join(p.read_text(encoding="utf-8") for p in Path(__file__).parent.glob("test_*.py"))
    missing = [g.__name__ for g in sm.GROUPS if f"sm.{g.__name__}" not in text]
    assert not missing, f"파일이 없는 묶음: {missing}"
