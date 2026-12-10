"""Dashboard: 등록된 페이지로 FastAPI 앱 하나(포트 1개)를 만든다.

    dashboard = Dashboard(base_dir=Path(__file__).resolve().parent.parent)
    dashboard.register(ClusterPage())       # 등록 순서 = 탭 순서
    dashboard.register(OpenSearchPage())
    app = dashboard.create_app()            # uvicorn app.main:app
    dashboard.run()                         # 또는 config 의 server.host/port 로 직접 기동

경로
    GET /                        켜져 있는 첫 번째 탭으로 이동
    GET /<key>                   페이지 화면
    GET /api/<key>/snapshot      페이지 수집 결과 (pxa-common 표준 응답)
    GET /healthz                 헬스 체크와 켜진 페이지 목록
    GET /_pxa/static/<file>      공통 CSS/JS (dashboard.css, dashboard.js)
"""
from __future__ import annotations

import html
import json
import logging
import os
from contextlib import asynccontextmanager
from importlib import resources
from pathlib import Path
from typing import Optional

from pxa_common import (
    ApiResponse,
    NotFoundError,
    RequestLoggingMiddleware,
    get_app_config,
    get_logging_config,
    get_messages_config,
    load_message_files,
    load_section,
    msg,
    register_exception_handlers,
    reload_config,
    setup_logging,
)
from pxa_common.fastapi import FastAPI, FileResponse, HTMLResponse, Query, RedirectResponse, Request

from . import __version__
from .page import Page
from .refresh import resolve_refresh
from .runner import PageRunner
from .settings import get_server_config

logger = logging.getLogger("pxa.dashboard")

_STATIC_DIR = resources.files("pxa_dashboard") / "static"
_STATIC_FILES = {"dashboard.css": "text/css", "dashboard.js": "text/javascript"}


class Dashboard:
    def __init__(self, base_dir: str | Path = ".", config_path: Optional[str | Path] = None):
        """base_dir: 애플리케이션 루트. config/config.yaml 과 상대 경로(logs 등)의 기준이 된다.
        config_path: 설정 파일. 생략하면 환경변수 PXA_CONFIG, 그것도 없으면 base_dir/config/config.yaml.
        """
        self.base_dir = Path(base_dir).resolve()
        self.config_path = config_path
        self.pages: list[Page] = []
        self.runners: dict[str, PageRunner] = {}
        self._app: Optional[FastAPI] = None

    # ------------------------------------------------------------------ 등록
    def register(self, page: Page) -> Page:
        """페이지를 등록한다. 등록한 순서대로 탭이 놓인다."""
        if not isinstance(page, Page):
            raise TypeError(f"Page 인스턴스만 등록할 수 있습니다: {page!r}")
        type(page).validate_class()
        if any(p.key == page.key for p in self.pages):
            raise ValueError(f"같은 key 의 페이지가 이미 등록되어 있습니다: {page.key}")
        if self._app is not None:
            raise RuntimeError("create_app() 이후에는 페이지를 등록할 수 없습니다.")
        self.pages.append(page)
        return page

    # ------------------------------------------------------------------ 앱
    def _path(self, p: str) -> str:
        path = Path(p)
        return str(path if path.is_absolute() else self.base_dir / path)

    def _load_config(self) -> None:
        # 우선순위: Dashboard(config_path=...) > 환경변수 PXA_CONFIG > base_dir/config/config.yaml
        # 환경변수에 다시 써 두지 않는다 (한 프로세스에서 대시보드를 여러 번 만들 때 이전 경로가 남지 않도록)
        path = self.config_path or os.environ.get("PXA_CONFIG") or self.base_dir / "config" / "config.yaml"
        self.loaded_config_path = Path(path)
        reload_config(str(path))

    def create_app(self) -> FastAPI:
        if self._app is not None:
            return self._app
        if not self.pages:
            raise ValueError("등록된 페이지가 없습니다. Dashboard.register() 로 페이지를 등록하세요.")
        self._load_config()

        log_cfg = get_logging_config()
        log_cfg.dir = self._path(log_cfg.dir)
        setup_logging(log_cfg)
        load_message_files([str(resources.files("pxa_dashboard") / "messages.yaml")])
        load_message_files(self._path(f) for f in get_messages_config().files)

        for page in self.pages:
            if page.config is None:
                page.config = load_section(page.section_name, page.config_model)
            if page.enabled():
                page.setup()                      # 설정 오류는 여기서 기동 실패로 드러난다
                self.runners[page.key] = PageRunner(page)
                logger.info("페이지 등록: /%s (%s) interval=%ss", page.key, page.title, page.interval)
            else:
                logger.info("페이지 꺼짐: /%s (%s) config 의 %s 섹션에 대상이 없음",
                            page.key, page.title, page.section_name)
        if not self.runners:
            sections = ", ".join(p.section_name for p in self.pages)
            raise ValueError(f"켜진 페이지가 없습니다. config 의 {sections} 중 하나 이상에 대상을 등록하세요.")

        runners = self.runners

        @asynccontextmanager
        async def lifespan(app: FastAPI):
            for runner in runners.values():
                runner.start()
            logger.info("수집 시작: %s", ", ".join(runners))
            try:
                yield
            finally:
                for runner in runners.values():
                    await runner.stop()
                logger.info("수집 종료")

        app_cfg = get_app_config()
        app = FastAPI(title=app_cfg.name, debug=app_cfg.debug, lifespan=lifespan,
                      docs_url=None, redoc_url=None, openapi_url=None)
        app.state.dashboard = self
        app.add_middleware(RequestLoggingMiddleware)
        register_exception_handlers(app)
        self._add_routes(app)
        self._app = app
        return app

    def run(self) -> None:
        """config 의 server.host / server.port 로 기동한다."""
        import uvicorn

        app = self.create_app()
        server = get_server_config()
        uvicorn.run(app, host=server.host, port=server.port, log_level="warning")

    # ------------------------------------------------------------------ 라우팅
    def _enabled_pages(self) -> list[Page]:
        return [p for p in self.pages if p.key in self.runners]

    def _add_routes(self, app: FastAPI) -> None:
        dashboard = self
        templates = {p.key: Path(p.template).read_text(encoding="utf-8") for p in self.pages}

        def first_tab(request: Request) -> RedirectResponse:
            first = dashboard._enabled_pages()[0]
            query = f"?{request.url.query}" if request.url.query else ""
            return RedirectResponse(str(request.url_for(f"{first.key}_page")) + query)

        def tabs(request: Request, active: str) -> list[dict]:
            query = f"?{request.url.query}" if request.url.query else ""   # ?refresh= 는 다른 탭으로 가져간다
            return [{"key": p.key, "label": p.title, "href": str(request.url_for(f"{p.key}_page")) + query,
                     "active": p.key == active} for p in dashboard._enabled_pages()]

        def runner_of(page: Page) -> PageRunner:
            runner = dashboard.runners.get(page.key)
            if runner is None:
                raise NotFoundError(msg("dashboard.page_disabled", title=page.title, section=page.section_name))
            return runner

        def make_page_route(page: Page):
            async def page_view(request: Request, refresh: Optional[str] = Query(None, description="갱신 주기. 예: 10s, 30s, 1m")):
                if page.key not in dashboard.runners:        # 꺼진 페이지 주소는 켜진 탭으로
                    return first_tab(request)
                r = resolve_refresh(refresh, page.default_refresh)
                static = str(request.url_for("pxa_static", name="dashboard.css")).rsplit("/", 1)[0]
                boot = {
                    "key": page.key,
                    "title": page.title,
                    "refreshSeconds": r.seconds,
                    "refreshChoices": page.refresh_choices,
                    "notice": r.notice,
                    "snapshotUrl": str(request.url_for(f"{page.key}_snapshot")),
                    "tabs": tabs(request, page.key),
                    **page.boot(),
                }
                boot_json = json.dumps(boot, ensure_ascii=False).replace("</", "<\\/")   # </script> 조기 종료 방지
                text = templates[page.key]
                for key, value in page.template_vars().items():
                    text = text.replace(key, html.escape(str(value)))
                text = (text.replace("__BOOT_JSON__", boot_json)
                        .replace("__PXA_HEAD__", f'<link rel="stylesheet" href="{static}/dashboard.css?v={__version__}">')
                        .replace("__PXA_SCRIPT__", f'<script src="{static}/dashboard.js?v={__version__}"></script>'))
                return HTMLResponse(text, headers={"Cache-Control": "no-store"})

            async def snapshot(request: Request) -> ApiResponse:
                runner = runner_of(page)
                if runner.snapshot is None:
                    return ApiResponse.ok(result=None, message=msg("dashboard.warming_up", interval=page.interval))
                return ApiResponse.ok(result=runner.snapshot)

            app.add_api_route(f"/{page.key}", page_view, methods=["GET"], name=f"{page.key}_page",
                              response_class=HTMLResponse, include_in_schema=False)
            app.add_api_route(f"/api/{page.key}/snapshot", snapshot, methods=["GET"], name=f"{page.key}_snapshot")

        async def index(request: Request) -> RedirectResponse:
            return first_tab(request)

        async def healthz() -> ApiResponse:
            return ApiResponse.ok(result={
                "status": "up",
                "version": __version__,
                "pages": [{"key": p.key, "title": p.title,
                           "collected": dashboard.runners[p.key].snapshot is not None,
                           "last_error": dashboard.runners[p.key].last_error}
                          for p in dashboard._enabled_pages()],
            })

        async def pxa_static(name: str):
            if name not in _STATIC_FILES:
                raise NotFoundError(f"없는 파일입니다: {name}")
            with resources.as_file(_STATIC_DIR / name) as path:
                return FileResponse(path, media_type=_STATIC_FILES[name],
                                    headers={"Cache-Control": "public, max-age=86400"})

        app.add_api_route("/", index, methods=["GET"], include_in_schema=False)
        app.add_api_route("/healthz", healthz, methods=["GET"], include_in_schema=False)
        app.add_api_route("/_pxa/static/{name}", pxa_static, methods=["GET"], name="pxa_static",
                          include_in_schema=False)
        for page in self.pages:
            make_page_route(page)
