"""결정 ⑩ M17 S2 — 소유자별 파일 가르기 + 합쳐 보이는 읽기 뷰(`modules/store.py`)."""
import _smoke as sm


def test_store(client, run):
    run(sm.t_store, client)
