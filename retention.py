"""오래된 녹음을 지운다.

녹음 원본은 전사가 틀렸을 때 다시 듣거나 회의록을 다시 만들 때 쓰려고 남겨 두지만,
회의 한 번에 수백 MB 라서 그대로 두면 계속 쌓인다. 그래서 정해진 날수가 지난 것만 지운다.
회의록 md(output_dir)는 건드리지 않는다.

지우는 대상은 recordings/ 안에서 이름이 "2026-11-30_150550." 처럼 시작 시각으로 시작하는 것뿐이다.
이 도구가 만든 파일만 그런 이름을 가지므로, 사용자가 그 폴더에 따로 넣어 둔 파일은 지워지지 않는다.
날짜는 파일 수정 시각이 아니라 이름에 적힌 녹음 시각으로 판단한다(복사·백업으로 수정 시각이 바뀌어도 맞다).
"""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta

import config

_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{6})\.")


def delete_old_recordings(now: datetime | None = None) -> int:
    """보관 기간이 지난 녹음을 지우고, 지운 회의 수를 돌려준다. 보관 기간이 0 이면 아무것도 지우지 않는다."""
    if config.KEEP_RECORDINGS_DAYS <= 0 or not config.RECORDINGS_DIR.exists():
        return 0
    cutoff = (now or datetime.now()) - timedelta(days=config.KEEP_RECORDINGS_DAYS)
    deleted = set()
    for entry in config.RECORDINGS_DIR.iterdir():
        match = _NAME.match(entry.name)
        if not match:
            continue
        if datetime.strptime(match.group(1), "%Y-%m-%d_%H%M%S") >= cutoff:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        deleted.add(match.group(1))
    return len(deleted)
