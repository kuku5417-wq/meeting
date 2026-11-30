"""결정 ⑩ M17 S5 — 남의 게시본 받아오기 + 합본(읽기 전용) · 「마지막으로 받은 시각」."""
import _smoke as sm


def test_s5(client, run):
    run(sm.t_s5, client)
