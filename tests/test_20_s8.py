"""결정 ⑩ M17 S8 — S6·S7 이 넘긴 잔불 다섯의 회귀 검사."""
import _smoke as sm


def test_s8(client, run):
    run(sm.t_s8, client)
