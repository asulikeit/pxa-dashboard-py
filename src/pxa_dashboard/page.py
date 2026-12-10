"""페이지(탭) 확장 지점.

새 모니터링 화면은 `Page` 를 상속해 만들고 `Dashboard.register()` 로 등록한다.
프레임워크가 해 주는 것:
    - config.yaml 의 `section` 을 `config_model` 로 읽어 `self.config` 에 넣는다
    - `collect()` 를 `config.collect_interval_seconds` 마다 호출하고 결과(스냅샷)를 보관한다
    - GET /<key>                 : `template` HTML 에 BOOT 값을 넣어 응답 (탭 하나)
    - GET /api/<key>/snapshot    : 마지막 스냅샷을 pxa-common 표준 응답으로
    - 화면 상단 탭, 갱신 주기(?refresh=), 상태 밴드, 폴링 (static/dashboard.js)

페이지가 할 것:
    - key, title, template, config_model 지정
    - collect(): 대상에서 정보를 모아 화면용 dict 를 돌려준다 (동기 I/O 는 asyncio.to_thread 로)
    - 필요하면 enabled(), setup(), close(), boot(), template_vars() 재정의
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, ClassVar, Optional

from pxa_common.fastapi import BaseModel, Field

KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
RESERVED_KEYS = {"api", "healthz", "_pxa", "static", "docs"}


class PageConfig(BaseModel):
    """모든 페이지 설정의 공통 필드. 페이지 설정 모델은 이 클래스를 상속한다."""

    collect_interval_seconds: int = Field(10, ge=1, le=3600)   # 서버 측 수집 주기
    default_refresh: str = "10s"                                 # 화면 기본 갱신 주기 (?refresh= 로 변경)


class Page:
    """대시보드 탭 하나. 하위 클래스가 클래스 속성과 collect() 를 채운다."""

    #: URL 경로(/<key>, /api/<key>/snapshot)와 config 섹션 이름의 기본값. 소문자, 숫자, -, _
    key: ClassVar[str] = ""
    #: 탭에 표시할 이름
    title: ClassVar[str] = ""
    #: 화면 HTML 파일 경로. 보통 Path(__file__).with_name("<key>.html")
    template: ClassVar[Optional[Path]] = None
    #: 설정 모델 (PageConfig 하위 클래스)
    config_model: ClassVar[type[PageConfig]] = PageConfig
    #: config.yaml 섹션 이름. 비우면 key
    section: ClassVar[Optional[str]] = None
    #: ?refresh= 선택지 [(초, 쿼리 값, 표시 이름)]. 비우면 화면 기본값(5초, 10초, 30초, 1분)
    refresh_choices: ClassVar[Optional[list[tuple[int, str, str]]]] = None

    def __init__(self, config: Optional[PageConfig] = None):
        # config 를 주지 않으면 Dashboard.create_app() 이 config.yaml 에서 읽어 넣는다
        self.config: Any = config

    # ------------------------------------------------------------------ 재정의 지점
    def enabled(self) -> bool:
        """False 면 탭을 만들지 않는다 (예: 모니터링 대상이 비어 있을 때).

        기본: 설정 모델에 `enabled` 속성이 있으면 그 값, 없으면 True.
        """
        return bool(getattr(self.config, "enabled", True))

    def setup(self) -> None:
        """기동 직전에 한 번 호출된다. 설정 검증, 클라이언트 생성 등.

        여기서 예외를 던지면 서버가 기동하지 않는다 (비밀번호 환경변수 누락 등을 일찍 알리기 위해).
        """

    async def collect(self) -> dict:
        """한 번 수집해 화면용 스냅샷을 돌려준다. 반환값은 JSON 으로 직렬화 가능해야 한다.

        화면 공통 키트(dashboard.js)는 스냅샷의 아래 키를 읽어 상단 상태 밴드를 그린다.
            collected_at : 수집 시각 (epoch 초)
            verdict      : {"level": ok|warn|crit|unknown, "title": str, "summary": str,
                            "issues": [{"level": ..., "text": str}, ...]}
        """
        raise NotImplementedError

    async def close(self) -> None:
        """서버 종료 시 호출된다. 커넥션 정리 등."""

    def boot(self) -> dict:
        """화면 BOOT 객체에 더할 페이지 전용 값."""
        return {}

    def template_vars(self) -> dict[str, str]:
        """HTML 안의 자리표시자 치환. 값은 프레임워크가 HTML 이스케이프한다.

        예: {"__CLUSTER_NAME__": self.config.cluster_name}
        """
        return {}

    # ------------------------------------------------------------------ 프레임워크용
    @property
    def section_name(self) -> str:
        return self.section or self.key

    @property
    def interval(self) -> int:
        return int(getattr(self.config, "collect_interval_seconds", 10))

    @property
    def default_refresh(self) -> str:
        return str(getattr(self.config, "default_refresh", "10s"))

    @classmethod
    def validate_class(cls) -> None:
        if not KEY_PATTERN.match(cls.key or ""):
            raise ValueError(f"{cls.__name__}.key 는 소문자로 시작하는 영문 소문자/숫자/-/_ 32자 이내여야 합니다: {cls.key!r}")
        if cls.key in RESERVED_KEYS:
            raise ValueError(f"{cls.__name__}.key '{cls.key}' 는 프레임워크가 쓰는 경로라 사용할 수 없습니다.")
        if not cls.title:
            raise ValueError(f"{cls.__name__}.title 을 지정해야 합니다.")
        if cls.template is None or not Path(cls.template).is_file():
            raise ValueError(f"{cls.__name__}.template 파일이 없습니다: {cls.template}")
        if not issubclass(cls.config_model, PageConfig):
            raise ValueError(f"{cls.__name__}.config_model 은 PageConfig 를 상속해야 합니다.")
        if cls.collect is Page.collect:
            raise ValueError(f"{cls.__name__}.collect() 를 구현해야 합니다.")
