"""결정 ⑩ M17 S4 — ID 에 소유자 코드 · 「요청」 안내 · 이관 대장 · 쓰기 차례 · 종결 승인 새 줄."""
import _smoke as sm


def test_s4(client, run):
    run(sm.t_s4, client)
