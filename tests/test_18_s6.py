"""결정 ⑩ M17 S6 — 소유 모델 마무리(⑩-b) · 파일·번호를 작성자 PC 단위로 · 게시 재시도."""
import _smoke as sm


def test_s6(client, run):
    run(sm.t_s6, client)
