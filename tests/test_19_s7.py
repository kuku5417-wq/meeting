"""결정 ⑩ M17 S7 — 이전 스크립트: 지금 meeting.db 를 소유자별 파일로 가른다."""
import _smoke as sm


def test_s7(client, run):
    run(sm.t_s7, client)
