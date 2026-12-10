"""예제 페이지: 등록한 URL 들의 HTTP 응답 상태와 응답 시간을 점검한다.

새 모니터링 화면을 만드는 최소 예시다. 화면은 프레임워크의 뼈대 템플릿(templates/page.html)을 그대로 쓴다.

    config.yaml
        http_check:
          collect_interval_seconds: 10
          default_refresh: 10s
          slow_ms: 1000
          targets:
            - { name: 사내 포털, url: "https://portal.example.local/health" }
"""
from __future__ import annotations

import asyncio
import time
import urllib.error
import urllib.request
from importlib import resources
from pathlib import Path

from pxa_common.fastapi import BaseModel, Field

from pxa_dashboard import Page, PageConfig


class Target(BaseModel):
    name: str
    url: str


class HttpCheckConfig(PageConfig):
    targets: list[Target] = Field(default_factory=list)
    timeout_seconds: float = 3.0
    slow_ms: int = 1000

    @property
    def enabled(self) -> bool:
        return bool(self.targets)          # 대상이 없으면 탭을 만들지 않는다


class HttpCheckPage(Page):
    key = "http"
    title = "HTTP 점검"
    section = "http_check"
    config_model = HttpCheckConfig
    template = Path(str(resources.files("pxa_dashboard") / "templates" / "page.html"))

    def setup(self) -> None:
        # 환경변수 프록시를 거치지 않고 대상에 직접 접속한다
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _probe(self, t: Target) -> dict:
        started = time.monotonic()
        try:
            with self._opener.open(t.url, timeout=self.config.timeout_seconds) as resp:
                code = resp.status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception as e:
            return {"name": t.name, "level": "crit", "value": "응답 없음", "detail": f"{t.url} ({e})"}
        ms = (time.monotonic() - started) * 1000
        if code >= 500:
            level = "crit"
        elif code >= 400 or ms >= self.config.slow_ms:
            level = "warn"
        else:
            level = "ok"
        return {"name": t.name, "level": level, "value": f"HTTP {code}, {ms:.0f} ms", "detail": t.url,
                "pct": min(100.0, ms / self.config.slow_ms * 100)}   # 느림 기준 대비 응답 시간 (막대로 표시)

    async def collect(self) -> dict:
        rows = await asyncio.gather(*(asyncio.to_thread(self._probe, t) for t in self.config.targets))
        bad = [r for r in rows if r["level"] != "ok"]
        level = "crit" if any(r["level"] == "crit" for r in rows) else ("warn" if bad else "ok")
        return {
            "collected_at": time.time(),
            "verdict": {
                "level": level,
                "title": {"ok": "모두 정상", "warn": "확인이 필요합니다", "crit": "응답 이상"}[level],
                "summary": f"대상 {len(rows)}개 중 정상 {len(rows) - len(bad)}개",
                "issues": [{"level": r["level"], "text": f"{r['name']}: {r['value']}"} for r in bad],
            },
            "rows": list(rows),
        }
