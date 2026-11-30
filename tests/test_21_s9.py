"""결정 ⑩ M17 S9 — 부서 자료의 제출 상태를 추가 전용 줄로(결정 ⑩-c)."""
import _smoke as sm


def test_s9(client, run):
    run(sm.t_s9, client)
