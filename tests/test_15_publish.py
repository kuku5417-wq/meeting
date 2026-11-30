"""결정 ⑩ M17 S3 — 게시(`.tmp` → 이름 바꾸기 · 판 보관 · 끊김 내성)와 `db_guard` 가 보는 파일."""
import _smoke as sm


def test_publish(client, run):
    run(sm.t_publish, client)
