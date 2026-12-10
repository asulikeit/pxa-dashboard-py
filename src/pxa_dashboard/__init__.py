"""pxa-dashboard — 단일 서버 모니터링 대시보드 프레임워크.

페이지(`Page`)를 만들어 `Dashboard.register()` 로 등록하면, 페이지마다 탭 하나가 생긴다.
프레임워크는 수집 루프, 라우팅, 탭, 화면 갱신 주기, 상태 밴드, 폴링을 제공하고
페이지는 '무엇을 모아서 어떻게 보여줄지' 만 구현한다.

    from pxa_dashboard import Dashboard
    dashboard = Dashboard(base_dir=...)
    dashboard.register(MyPage())
    app = dashboard.create_app()
"""
__version__ = "0.133.2"

from .app import Dashboard  # noqa: E402
from .page import Page, PageConfig  # noqa: E402
from .refresh import Refresh, parse_duration, resolve_refresh  # noqa: E402
from .runner import PageRunner  # noqa: E402
from .settings import ServerConfig, env_secret, get_server_config  # noqa: E402

__all__ = [
    "Dashboard",
    "Page",
    "PageConfig",
    "PageRunner",
    "Refresh",
    "ServerConfig",
    "env_secret",
    "get_server_config",
    "parse_duration",
    "resolve_refresh",
    "__version__",
]
