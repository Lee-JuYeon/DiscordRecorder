"""전사본을 AI 에이전트에 넘겨 회의록으로 정리한다.

어떤 에이전트를 쓸지는 config.json 의 minutes_command 가 정한다. 이 도구는 에이전트를 내장하지 않고,
쓰는 사람 컴퓨터에 설치·로그인돼 있는 에이전트 명령을 그대로 부른다. 그래서 비용과 계정은 각자의 것이다.

명령이 지켜야 할 약속: 지시문 전체를 표준 입력으로 받고, 회의록 마크다운을 표준 출력으로 낸다.
"""
from __future__ import annotations

import subprocess

import config


class MinutesError(RuntimeError):
    pass


def _speaker_note() -> str:
    """전사본의 화자 표시를 얼마나 믿어도 되는지 에이전트에게 알려 주는 문장."""
    if not config.SPEAKERS:
        return (f'- "{config.OTHERS_NAME}"는 나머지 참석자 전원이 섞인 것이라 누가 말했는지 알 수 없다.')
    names = ", ".join(f'"{name}"' for name in config.SPEAKERS)
    return (f"- {names}은(는) 목소리를 견본과 비교해 자동으로 붙인 이름이다. 대부분 맞지만 틀릴 수 있다. "
            "특히 짧은 말과 두 사람이 겹쳐 말한 곳이 그렇다. 앞뒤 흐름상 분명히 어긋나면 그 점을 적는다.\n"
            f'- "{config.OTHERS_NAME}"는 누구 목소리인지 판단하지 못한 발언이다.')


def write_minutes(transcript_markdown: str) -> str:
    # 양식 파일에 마크다운 중괄호가 있어도 깨지지 않게 format 대신 replace 를 쓴다.
    prompt = (config.MINUTES_PROMPT.read_text()
              .replace("{my_name}", config.MY_NAME)
              .replace("{speaker_note}", _speaker_note())
              .replace("{others_name}", config.OTHERS_NAME)
              .replace("{transcript}", transcript_markdown))
    if not config.MINUTES_TOOL:
        raise MinutesError("회의록 작성 에이전트 명령을 찾지 못했습니다. config.json 의 minutes_command 를 확인하세요.")
    try:
        result = subprocess.run(
            [config.MINUTES_TOOL, *config.MINUTES_COMMAND[1:]],
            input=prompt, capture_output=True, text=True,
            timeout=config.MINUTES_TIMEOUT_SEC,
            cwd=config.STATE_DIR)  # 에이전트가 프로젝트 폴더의 지침 파일을 읽어 섞지 않도록 빈 폴더에서 실행
    except subprocess.TimeoutExpired as error:
        raise MinutesError("회의록 작성이 제한 시간 안에 끝나지 않았습니다.") from error
    if result.returncode != 0 or not result.stdout.strip():
        raise MinutesError(result.stderr.strip() or "회의록 작성 결과가 비어 있습니다.")
    return result.stdout.strip()
