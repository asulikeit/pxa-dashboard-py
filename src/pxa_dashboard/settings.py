"""프레임워크 설정과 페이지 작성용 도우미."""
from __future__ import annotations

import os
from typing import Mapping, Optional

from pxa_common import load_section
from pxa_common.fastapi import BaseModel


class ServerConfig(BaseModel):
    """config.yaml 의 `server` 섹션."""

    host: str = "0.0.0.0"
    port: int = 8080


def get_server_config() -> ServerConfig:
    return load_section("server", ServerConfig)


def env_secret(var: Optional[str], owner: str = "", environ: Optional[Mapping[str, str]] = None) -> Optional[str]:
    """비밀번호처럼 config 에 직접 쓰면 안 되는 값을 '환경변수 이름' 으로 받아 읽는다.

    var 가 비어 있으면 None. 지정했는데 환경변수가 없으면 ValueError (기동 시점에 실패시키기 위해).
    """
    if not var:
        return None
    env = os.environ if environ is None else environ
    value = env.get(var)
    if value is None:
        where = f"{owner}: " if owner else ""
        raise ValueError(f"{where}환경변수 {var} 가 설정되어 있지 않습니다.")
    return value
