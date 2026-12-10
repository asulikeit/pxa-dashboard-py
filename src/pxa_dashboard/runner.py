"""페이지별 주기 수집 루프.

페이지의 collect() 를 collect_interval_seconds 마다 호출하고 마지막 결과를 보관한다.
화면 요청은 보관된 스냅샷만 읽으므로, 접속자 수나 화면 갱신 주기와 상관없이
모니터링 대상에 가는 요청 수는 일정하다.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

from .page import Page

logger = logging.getLogger("pxa.dashboard")


class PageRunner:
    def __init__(self, page: Page):
        self.page = page
        self.snapshot: Optional[dict] = None
        self.last_error: Optional[str] = None
        self.last_duration_ms: Optional[float] = None
        self._task: Optional[asyncio.Task] = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name=f"pxa-page-{self.page.key}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        try:
            await self.page.close()
        except Exception:
            logger.exception("[%s] close() 중 오류", self.page.key)

    async def collect_once(self) -> Optional[dict]:
        started = time.monotonic()
        try:
            snapshot = await self.page.collect()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            # 수집이 한 번 실패해도 루프는 계속 돈다. 화면은 마지막 스냅샷을 그대로 보여준다.
            self.last_error = f"{type(e).__name__}: {e}"
            logger.exception("[%s] 수집 중 예기치 않은 오류", self.page.key)
            return None
        finally:
            self.last_duration_ms = (time.monotonic() - started) * 1000
        if not isinstance(snapshot, dict):
            self.last_error = f"collect() 는 dict 를 돌려줘야 합니다 (받은 값: {type(snapshot).__name__})"
            logger.error("[%s] %s", self.page.key, self.last_error)
            return None
        self.snapshot = snapshot
        self.last_error = None
        return snapshot

    async def _loop(self) -> None:
        interval = self.page.interval
        while True:
            started = time.monotonic()
            await self.collect_once()
            await asyncio.sleep(max(0.0, interval - (time.monotonic() - started)))
