"""pxa-dashboard 프레임워크 테스트: 등록, 탭, 라우팅, 수집 루프, 템플릿, 정적 파일."""
import asyncio
import json
import re
import sys
from pathlib import Path

import pytest

import pxa_dashboard
from pxa_common.fastapi import Field
from starlette.testclient import TestClient

from pxa_dashboard import Dashboard, Page, PageConfig, PageRunner, env_secret, resolve_refresh

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "src" / "pxa_dashboard" / "templates" / "page.html"
sys.path.insert(0, str(ROOT / "examples"))


# --------------------------------------------------------------------- 테스트용 페이지
class DemoConfig(PageConfig):
    targets: list[str] = Field(default_factory=list)
    label: str = "demo"

    @property
    def enabled(self) -> bool:
        return bool(self.targets)


def make_page(key, title=None, **attrs):
    async def collect(self):
        self.calls = getattr(self, "calls", 0) + 1
        return {"collected_at": 1.0, "verdict": {"level": "ok", "title": "정상", "summary": key, "issues": []},
                "targets": self.config.targets}

    ns = {"key": key, "title": title or key.upper(), "template": TEMPLATE, "config_model": DemoConfig,
          "collect": collect, **attrs}
    return type(f"{key.title()}Page", (Page,), ns)


def write_config(tmp_path, body: str) -> Path:
    cfg = tmp_path / "config" / "config.yaml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("logging: { dir: ./logs }\n" + body, encoding="utf-8")
    return cfg


def client(dashboard: Dashboard) -> TestClient:
    return TestClient(dashboard.create_app(), follow_redirects=False)


def boot(html: str) -> dict:
    return json.loads(re.search(r"const BOOT = (\{.*?\});\n", html, re.S).group(1))


CFG = """
alpha: { targets: [a1] }
beta:  { targets: [b1, b2], label: "<b>" }
gamma: { targets: [] }
"""


# --------------------------------------------------------------------- 등록과 탭
def test_tabs_follow_registration_order_and_skip_disabled(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    for key in ("beta", "gamma", "alpha"):
        d.register(make_page(key)())
    c = client(d)
    assert c.get("/?refresh=30s").headers["location"].endswith("/beta?refresh=30s")
    b = boot(c.get("/beta?refresh=30s").text)
    assert [t["key"] for t in b["tabs"]] == ["beta", "alpha"]                  # gamma 는 대상이 없어 꺼짐
    assert b["tabs"][1]["href"].endswith("/alpha?refresh=30s")
    assert b["refreshSeconds"] == 30 and b["title"] == "BETA" and b["key"] == "beta"
    assert b["snapshotUrl"].endswith("/api/beta/snapshot")
    assert c.get("/gamma").headers["location"].endswith("/beta")
    body = c.get("/api/gamma/snapshot").json()
    assert body["success"] is False and body["code"] == "pxa-20004" and "gamma" in body["message"]


def test_config_section_loaded_into_page(tmp_path):
    write_config(tmp_path, CFG + "custom: { targets: [x], label: from-section }\n")
    d = Dashboard(base_dir=tmp_path)
    page = d.register(make_page("delta", section="custom")())
    client(d)
    assert page.config.targets == ["x"] and page.config.label == "from-section"


def test_explicit_config_is_kept(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    page = d.register(make_page("alpha")(DemoConfig(targets=["given"])))
    client(d)
    assert page.config.targets == ["given"]


@pytest.mark.parametrize("key, error", [
    ("Bad", "소문자"), ("api", "프레임워크"), ("healthz", "프레임워크"), ("", "소문자"),
])
def test_invalid_keys(key, error):
    with pytest.raises(ValueError, match=error):
        Dashboard().register(make_page(key, title="x")())


def test_duplicate_key_missing_template_and_collect():
    d = Dashboard()
    d.register(make_page("one")())
    with pytest.raises(ValueError, match="이미 등록"):
        d.register(make_page("one")())
    with pytest.raises(ValueError, match="template"):
        Dashboard().register(make_page("two", template=Path("/nope.html"))())
    with pytest.raises(ValueError, match="collect"):
        Dashboard().register(type("NoCollect", (Page,), {"key": "x", "title": "X", "template": TEMPLATE})())
    with pytest.raises(TypeError):
        Dashboard().register(object())


def test_no_enabled_page_fails_at_startup(tmp_path):
    write_config(tmp_path, "gamma: { targets: [] }\n")
    d = Dashboard(base_dir=tmp_path)
    d.register(make_page("gamma")())
    with pytest.raises(ValueError, match="켜진 페이지가 없습니다"):
        d.create_app()
    with pytest.raises(ValueError, match="등록된 페이지가 없습니다"):
        Dashboard(base_dir=tmp_path).create_app()


def test_setup_error_stops_startup(tmp_path):
    write_config(tmp_path, CFG)

    def setup(self):
        env_secret("PXA_TEST_SURELY_MISSING", "alpha")

    d = Dashboard(base_dir=tmp_path)
    d.register(make_page("alpha", setup=setup)())
    with pytest.raises(ValueError, match="PXA_TEST_SURELY_MISSING"):
        d.create_app()


# --------------------------------------------------------------------- 화면과 스냅샷
def test_template_injection_and_escaping(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    d.register(make_page(
        "beta",
        boot=lambda self: {"label": "</script><b>", "windowSeconds": 600},
        template_vars=lambda self: {"<title>Dashboard</title>": self.config.label},
    )())
    html = client(d).get("/beta").text
    assert "__PXA_HEAD__" not in html and "__PXA_SCRIPT__" not in html and "__BOOT_JSON__" not in html
    v = pxa_dashboard.__version__
    assert f'<link rel="stylesheet" href="http://testserver/_pxa/static/dashboard.css?v={v}">' in html
    assert f'<script src="http://testserver/_pxa/static/dashboard.js?v={v}"></script>' in html
    assert "&lt;b&gt;" in html                                   # template_vars 는 이스케이프된다
    assert "</script><b>" not in html and "<\\/script><b>" in html   # BOOT 의 </ 는 막힌다
    assert boot(html)["windowSeconds"] == 600


def test_invalid_refresh_notice(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    d.register(make_page("alpha")())
    b = boot(client(d).get("/alpha?refresh=abc").text)
    assert b["refreshSeconds"] == 10 and "abc" in b["notice"]


def test_snapshot_lifecycle_through_lifespan(tmp_path):
    write_config(tmp_path, "alpha: { targets: [a1], collect_interval_seconds: 1 }\n")
    d = Dashboard(base_dir=tmp_path)
    page = d.register(make_page("alpha")())
    app = d.create_app()
    with TestClient(app) as c:                      # lifespan: 수집 루프 시작
        for _ in range(50):
            body = c.get("/api/alpha/snapshot").json()
            if body["result"] is not None:
                break
            asyncio.run(asyncio.sleep(0.05))
        assert body["success"] and body["result"]["targets"] == ["a1"]
        health = c.get("/healthz").json()["result"]
        assert health["pages"] == [{"key": "alpha", "title": "ALPHA", "collected": True, "last_error": None}]
    assert page.calls >= 1


def test_warming_message_before_first_collect(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    d.register(make_page("alpha")())
    body = client(d).get("/api/alpha/snapshot").json()       # lifespan 없이: 아직 수집 전
    assert body["success"] and body["result"] is None and "첫 수집" in body["message"]


def test_static_assets(tmp_path):
    write_config(tmp_path, CFG)
    d = Dashboard(base_dir=tmp_path)
    d.register(make_page("alpha")())
    c = client(d)
    css, js = c.get("/_pxa/static/dashboard.css"), c.get("/_pxa/static/dashboard.js")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css") and "--page-width" in css.text
    assert js.status_code == 200 and "PxaDashboard" in js.text
    assert c.get("/_pxa/static/secret.py").json()["code"] == "pxa-20004"


# --------------------------------------------------------------------- 수집 루프
def test_runner_keeps_last_snapshot_on_error():
    state = {"n": 0}

    class Flaky(Page):
        key, title, template = "flaky", "F", TEMPLATE

        async def collect(self):
            state["n"] += 1
            if state["n"] == 2:
                raise RuntimeError("boom")
            if state["n"] == 3:
                return ["not", "a", "dict"]
            return {"n": state["n"]}

    r = PageRunner(Flaky(PageConfig()))

    async def go():
        await r.collect_once()
        assert r.snapshot == {"n": 1}
        await r.collect_once()
        assert r.snapshot == {"n": 1} and "boom" in r.last_error
        await r.collect_once()
        assert r.snapshot == {"n": 1} and "dict" in r.last_error
        await r.collect_once()
        assert r.snapshot == {"n": 4} and r.last_error is None

    asyncio.run(go())


def test_runner_loop_respects_interval_and_stop_calls_close():
    closed = []

    class Fast(Page):
        key, title, template = "fast", "F", TEMPLATE
        calls = 0

        async def collect(self):
            type(self).calls += 1
            return {}

        async def close(self):
            closed.append(True)

    async def go():
        r = PageRunner(Fast(PageConfig(collect_interval_seconds=1)))
        r.start()
        await asyncio.sleep(1.5)
        await r.stop()

    asyncio.run(go())
    assert Fast.calls == 2 and closed == [True]


# --------------------------------------------------------------------- 도우미
def test_refresh_and_env_secret():
    assert resolve_refresh("30s", "10s").seconds == 30
    assert resolve_refresh("1m", "10s").seconds == 60
    assert resolve_refresh(None, "30s").seconds == 30
    assert resolve_refresh("3600s", "10s").seconds == 600
    assert env_secret(None) is None
    assert env_secret("X", environ={"X": "pw"}) == "pw"
    with pytest.raises(ValueError, match="redis-set-01: 환경변수 Y"):
        env_secret("Y", "redis-set-01", environ={})


# --------------------------------------------------------------------- 예제 페이지 (확장 예시)
def test_example_http_check_page(tmp_path):
    from http_check import HttpCheckPage

    write_config(tmp_path, "http_check: { targets: [{ name: self, url: 'http://127.0.0.1:9/' }] }\n")
    d = Dashboard(base_dir=tmp_path)
    page = d.register(HttpCheckPage())
    c = client(d)
    html = c.get("/http").text
    assert boot(html)["title"] == "HTTP 점검"
    snap = asyncio.run(page.collect())
    assert snap["verdict"]["level"] == "crit" and snap["rows"][0]["value"] == "응답 없음"


# --------------------------------------------------------------------- 배포
def test_version_is_single_sourced():
    """버전은 src/pxa_dashboard/__init__.py 한 곳. 배포 메타데이터와 JS 키트의 표기가 같아야 한다."""
    import importlib.metadata as md

    from pxa_dashboard import __version__
    assert md.version("pxa-dashboard-py") == __version__
    js = (Path(__file__).resolve().parent.parent / "src" / "pxa_dashboard" / "static" / "dashboard.js").read_text(encoding="utf-8")
    assert f'version: "{__version__}"' in js


def test_package_data_is_installed():
    """wheel 에 화면 파일과 문구가 들어 있어야 한다 (설치본으로 테스트할 때 의미가 있다)."""
    from importlib import resources
    root = resources.files("pxa_dashboard")
    for name in ("static/dashboard.css", "static/dashboard.js", "templates/page.html", "messages.yaml", "py.typed"):
        assert (root / name).is_file(), name


def test_component_kit_is_shipped():
    """페이지가 기대는 공통 컴포넌트 클래스와 ui 조각이 패키지에 들어 있어야 한다."""
    from importlib import resources
    static = resources.files("pxa_dashboard") / "static"
    css = (static / "dashboard.css").read_text(encoding="utf-8")
    for sel in (".table-wrap", "table.wide", "td.detail", "tr.down > td", ".empty-row", ".status[data-s=\"ok\"]",
                ".status.neutral", ".dot", ".lv-warn", ".tag.strong", ".addr", ".err", ".meter", ".meter.sm",
                ".toggle", ".filters", ".grid-2", ".panel-head", ".hbars", ".track .mean", "details.fold-box",
                "--section-gap", "--cell-py", "--cell-px-sm", "--sub-lh",
                # 3부 복합 컴포넌트
                ".swatch-cell", ".ident", ".gauge .top", ".legend button", ".legend.key", "figure.chart", ".plot svg",
                ".tip .row", "table.expand-table", ".expander .caret", ".item-name", ".metric-line .meter",
                "tr.detail > td", ".detail-grid", ".inner th", ".events li", "table.matrix td.alert-col",
                ".chip.fill", ".chip.warn-out", ".chip.crit", ".sub.inline", ".tag.light",
                "--head-align", "--err-max-w", "--gauge-min-w", "--expand-min-w"):
        assert sel in css, sel
    js = (static / "dashboard.js").read_text(encoding="utf-8")
    for name in ("status:", "meter:", "tag:", "sub:", "emptyRow:", "WORD"):
        assert name in js, name
    page = (resources.files("pxa_dashboard") / "templates" / "page.html").read_text(encoding="utf-8")
    assert "ui.status(" in page and 'class="fold"' in page
