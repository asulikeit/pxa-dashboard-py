# pxa-dashboard-py

[PyPI](https://pypi.org/project/pxa-dashboard-py/) · `pip install pxa-dashboard-py`

Single-server monitoring dashboard framework built on FastAPI and pxa-common.
Register a page, and you get a tab with periodic collection, polling, refresh control and a status band.

단일 서버(포트 1개) 모니터링 대시보드 프레임워크입니다.
페이지(`Page`)를 만들어 등록하면 페이지마다 화면 상단에 탭이 하나 생기고, 등록한 순서대로 탭이 놓입니다.

프레임워크가 하는 일과 페이지가 하는 일이 나뉩니다.

| 프레임워크 (pxa-dashboard-py) | 페이지 (`Page` 구현) |
|-------------------------------|----------------------|
| FastAPI 앱 조립, 로깅, 예외 처리, 요청 로그 (pxa-common) | 설정 모델 (`PageConfig` 상속) |
| config.yaml 섹션을 읽어 페이지에 전달 | `collect()`: 대상에서 정보를 모아 화면용 dict 반환 |
| 페이지별 주기 수집 루프, 마지막 스냅샷 보관 | 화면 HTML (본문 영역) |
| 라우팅: `/<key>`, `/api/<key>/snapshot`, `/`, `/healthz` | (선택) 기동 검증, 종료 정리, BOOT 추가 값 |
| 화면 공통 키트: 탭, 갱신 주기(`?refresh=`), 상태 밴드, 폴링, 색상 토큰 | |

- 인증 없음, 조회 전용입니다.
- DB 를 쓰지 않습니다. 스냅샷은 메모리에만 있습니다.
- 외부 CDN, 폰트를 쓰지 않아 폐쇄망에서 그대로 동작합니다.

## 요구 사항

| 항목 | 버전 |
|------|------|
| Python | 3.10 이상 (3.13 에서 확인) |
| FastAPI | 0.133.0 |
| pxa-common | 0.133.0 |
| Starlette | 1.3.1 이상 (pxa-common 0.133.0 이 1.3.1 로 고정) |

**버전 정책**: pxa-common 과 같이, 0.133.0 부터 pxa-dashboard-py 의 버전은 지원하는 fastapi 버전과 같습니다.
(이전의 0.1.x 체계는 폐지. 0.1.0 은 취약한 starlette 를 설치하므로 쓰지 마세요.)
| uvicorn | 0.30 이상 |

## 설치

```bash
pip install pxa-dashboard-py          # fastapi, pxa-common, uvicorn 이 함께 설치된다
```

폐쇄망에서는 인터넷이 되는 곳에서 의존성까지 wheel 로 받아 옮긴 뒤 설치합니다.

```bash
pip download pxa-dashboard-py -d wheels          # 인터넷이 되는 곳
pip install --no-index --find-links wheels pxa-dashboard-py   # 폐쇄망
```

소스에서 빌드:

```bash
python -m build                       # dist/ 에 wheel 과 sdist
```

## 빠른 시작: 페이지 하나 만들기

소스 배포본(sdist)의 `examples/` 에 동작하는 예제(HTTP 점검 페이지)가 있습니다. 아래는 그 요약입니다.

**1. 페이지 (`http_check.py`)**

```python
import time
from pathlib import Path
from pxa_common.fastapi import Field
from pxa_dashboard import Page, PageConfig

class HttpCheckConfig(PageConfig):            # collect_interval_seconds, default_refresh 를 물려받는다
    targets: list[dict] = Field(default_factory=list)

    @property
    def enabled(self) -> bool:                # 대상이 없으면 탭을 만들지 않는다
        return bool(self.targets)

class HttpCheckPage(Page):
    key = "http"                              # URL /http, API /api/http/snapshot
    title = "HTTP 점검"                        # 탭 이름
    section = "http_check"                    # config.yaml 섹션 (생략하면 key)
    config_model = HttpCheckConfig
    template = Path(__file__).with_name("http_check.html")

    async def collect(self) -> dict:
        rows = ...                            # 동기 I/O 는 asyncio.to_thread 로
        return {
            "collected_at": time.time(),
            "verdict": {"level": "ok", "title": "모두 정상", "summary": "대상 3개 중 정상 3개", "issues": []},
            "rows": rows,
        }
```

**2. 화면 (`http_check.html`)**

`pxa_dashboard/templates/page.html` 을 복사해 본문 부분만 고칩니다. 상단 탭, 상태 밴드, 갱신 주기, 폴링은 공통 키트가 그립니다.

```html
__PXA_HEAD__                                   <!-- 공통 CSS -->
<style> /* 본문 스타일 */ </style>
...
<main> <table><tbody id="rows"></tbody></table> </main>
__PXA_SCRIPT__                                 <!-- 공통 JS -->
<script>
const BOOT = __BOOT_JSON__;
const state = { snap: null };
function render(st) { /* st.snap.rows 로 본문 그리기 */ }
PxaDashboard.start({ boot: BOOT, state, render });
</script>
```

**3. 등록 (`main.py`)**

```python
from pathlib import Path
from pxa_dashboard import Dashboard

dashboard = Dashboard(base_dir=Path(__file__).resolve().parent)
dashboard.register(HttpCheckPage())          # 등록 순서 = 탭 순서
app = dashboard.create_app()                 # uvicorn main:app

if __name__ == "__main__":
    dashboard.run()                          # config 의 server.host / server.port
```

**4. 설정 (`config/config.yaml`)**

```yaml
server: { host: 0.0.0.0, port: 8080 }
http_check:
  collect_interval_seconds: 10
  default_refresh: 10s
  targets:
    - { name: 사내 포털, url: "https://portal.example.local/health" }
```

## Page API

| 클래스 속성 | 설명 |
|-------------|------|
| `key` | URL 경로와 config 섹션 기본값. 영문 소문자로 시작, 소문자·숫자·`-`·`_` 32자 이내. `api`, `healthz`, `_pxa`, `static`, `docs` 는 쓸 수 없음 |
| `title` | 탭 이름 |
| `template` | 화면 HTML 경로 |
| `config_model` | 설정 모델. `PageConfig` 를 상속 |
| `section` | config.yaml 섹션 이름. 생략하면 `key` |
| `refresh_choices` | 갱신 주기 선택지 `[(초, 쿼리 값, 표시 이름), ...]`. 생략하면 5초, 10초, 30초, 1분 |

| 메서드 | 호출 시점 | 설명 |
|--------|-----------|------|
| `async collect() -> dict` | 수집 주기마다 | **필수.** 화면용 스냅샷. JSON 직렬화 가능해야 함 |
| `enabled() -> bool` | 기동 시 | False 면 탭을 만들지 않음. 기본: 설정 모델의 `enabled` 속성 (없으면 True) |
| `setup()` | 기동 시 (enabled 인 페이지만) | 설정 검증, 클라이언트 생성. 예외를 던지면 서버가 기동하지 않음 |
| `async close()` | 종료 시 | 커넥션 정리 |
| `boot() -> dict` | 화면 요청마다 | 화면 `BOOT` 에 더할 값 |
| `template_vars() -> dict` | 화면 요청마다 | HTML 자리표시자 치환. 값은 HTML 이스케이프됨 |

`self.config` 에는 프레임워크가 config.yaml 섹션을 읽어 넣습니다. 테스트에서는 `MyPage(MyConfig(...))` 처럼 직접 줄 수 있습니다.

`PageConfig` 공통 필드:

| 키 | 기본값 | 설명 |
|----|--------|------|
| `collect_interval_seconds` | `10` | 서버 수집 주기 (1~3600). 하위 모델에서 기본값과 범위를 바꿀 수 있음 |
| `default_refresh` | `10s` | 화면 기본 갱신 주기 |

`collect()` 가 예외를 던지거나 dict 가 아닌 값을 돌려주면 로그를 남기고 다음 주기에 다시 시도합니다. 화면은 마지막 스냅샷을 계속 보여줍니다.

### 스냅샷 규약

공통 키트는 스냅샷의 아래 키로 상단 상태 밴드를 그립니다. 나머지 키는 페이지가 자유롭게 정합니다.

```json
{
  "collected_at": 1796721400.5,
  "verdict": {
    "level": "ok | warn | crit | unknown",
    "title": "클러스터 정상",
    "summary": "노드 6/6 응답",
    "issues": [{ "level": "warn", "text": "..." }]
  }
}
```

`level` 대신 `status`, `crit` 대신 `fail` 도 받습니다.

### 도우미

| 이름 | 설명 |
|------|------|
| `env_secret(var, owner)` | 비밀번호를 '환경변수 이름' 으로 받아 읽음. 환경변수가 없으면 ValueError (기동 실패) |
| `resolve_refresh(value, default)` | `?refresh=` 해석 (`30s`, `30`, `1m`, 1초~10분) |

## 화면 공통 키트

### 자리표시자

| 자리표시자 | 치환 값 |
|------------|---------|
| `__PXA_HEAD__` | `<link rel="stylesheet" href=".../_pxa/static/dashboard.css?v=0.133.2">` |
| `__PXA_SCRIPT__` | `<script src=".../_pxa/static/dashboard.js?v=0.133.2"></script>` |
| `__BOOT_JSON__` | `key`, `title`, `refreshSeconds`, `refreshChoices`, `notice`, `snapshotUrl`, `tabs` 와 `Page.boot()` 의 값 |

### `PxaDashboard.start(options)`

| 옵션 | 설명 |
|------|------|
| `boot` | **필수.** `BOOT` |
| `state` | 페이지 상태 객체. 키트가 `snap`, `fetchError`, `warming` 을 채움 |
| `render(state)` | 본문 그리기. 상태 밴드를 그린 뒤 호출됨 |
| `name` | 브라우저 탭 제목. 생략하면 탭 이름 (`[정상] 이름` 형식) |
| `documentTitle(level, snap)` | 브라우저 탭 제목을 직접 만들 때 |
| `issue(i, snap)` | 원인 한 줄의 HTML 을 직접 만들 때 (링크 등) |
| `refreshChoices` | 갱신 주기 선택지. 생략하면 `Page.refresh_choices` |

돌려받는 객체의 `renderAll()` 로 다시 그릴 수 있습니다 (필터 변경 등).
유틸리티: `PxaDashboard.$`, `esc`, `fmtInt`, `fmtTime`, `fmtBytes`, `fmtAge`, `TITLE_TAG`, `ui` (아래 컴포넌트 HTML 조각).

필요한 DOM id: `tabs`, `band`, `verdict-title`, `verdict-summary`, `issues`, `collected-at`, `refresh-choices`, `notice`, `countdown`, `favicon` (뼈대 템플릿에 모두 있음).

### CSS

색상 토큰(`--bg`, `--paper`, `--ink`, `--muted`, `--rule`, `--grid`, `--ok`, `--warn`, `--crit`, `--unknown` 과 `-tint`)과 다크 모드가 정의되어 있습니다.
페이지 `<style>` 의 `:root` 에서 바꿀 수 있는 값:

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `--page-width` | `1440px` | 본문과 탭의 최대 너비 |
| `--issues-width` | `90ch` | 상단 원인 목록 최대 너비 |
| `--section-gap` | `36px` | 섹션 사이 간격 |
| `--cell-py` | `10px` | 표 칸 위아래 여백 |
| `--cell-px-sm` | `10px` | 좁은 화면(640px 이하)의 표 칸 좌우 여백 |
| `--sub-lh` | `1.45` | `.sub` 보조 문구 줄 간격 |
| `--head-align` | `center` | 섹션 제목 줄 세로 정렬 (`baseline` 등) |
| `--err-max-w` | `none` | `.err` 오류 문구 최대 너비 |
| `--gauge-min-w` | `128px` | `.gauge` 최소 너비 |
| `--expand-min-w` | `1080px` | 펼치는 행 표 최소 너비 |

### 본문 컴포넌트

표, 상태, 막대 같은 본문 요소는 `dashboard.css` 에 컴포넌트로 들어 있습니다.
**페이지 `<style>` 에는 그 페이지에만 있는 요소만 적습니다.** 같은 모양을 페이지마다 다시 정의하지 않습니다.

| 컴포넌트 | 마크업 | JS 조각 (`PxaDashboard.ui`) |
|----------|--------|------------------------------|
| 섹션 제목 | `<div class="section-head"><h2>…</h2><p class="aside">…</p></div>` | |
| 표 | `<div class="table-wrap"><table class="wide">…</table><div class="cap"></div></div>`, `td.num`, `td.detail`, `tr.down`, `.empty-row` | `ui.emptyRow(colspan, text)` |
| 보조 줄, 주소, 오류 | `<span class="sub">`, `<span class="addr">`, `<span class="sub err">` | `ui.sub(text)` |
| 상태 | `<span class="status" data-s="warn">주의</span>`, `.status.neutral`, `<span class="dot" data-s="ok">`, `.lv-warn` | `ui.status(level, text?)`, `ui.WORD` |
| 태그 | `<span class="tag">replica</span>`, `<span class="tag strong">master</span>` | `ui.tag(text, strong?)` |
| 사용률 막대 | `<div class="meter"><i data-s="warn" style="width:72%"></i><b style="left:80%"></b></div>`, `.meter.sm` | `ui.meter(pct, level, [기준선%...])` |
| 버튼, 필터 | `<button class="toggle" aria-pressed>`, `<div class="filters">` 안의 `input[type=search]`, `select`, `.count` | |
| 패널, 2열 | `<div class="grid-2"><div class="panel"><div class="panel-head"><strong>…</strong><span>…</span></div>…</div></div>` | |
| 가로 막대 목록 | `<div class="hbars">` 안에 `.name`, `.track > i (+ .mean)`, `.val` 를 반복 | |
| 접는 섹션 | `<section class="fold"><details class="fold-box"><summary class="section-head"><h2>…</h2><span class="fold-hint"></span></summary>…</details></section>` | (JS 불필요) |
| 식별 셀, 게이지 | `.swatch-cell` + `.swatch`(`--c` 색), `.ident`(점 + 글자), `.gauge` + `.top` + `.meter` | |
| 범례 | `<ul class="legend">` 안의 `button[aria-pressed]` (계열 켜고 끄기), `<ul class="legend key">` (기호 설명) | |
| 시계열 차트 | `<figure class="chart"><figcaption>…</figcaption><div class="plot"><svg>…</svg><div class="tip">…</div></div></figure>` (SVG 는 페이지가 그림) | |
| 펼치는 행 표 | `<table class="expand-table">` 의 `tr.item[data-level]` + `button.expander > .caret`, `.item-name`, `td.level-cell`, `td.metric[data-label]` > `.metric-line` (`.cell-main`, `.meter.sm`, `svg.spark`), 상세 `tr.detail` > `.detail-grid` > `.inner`, `.events`. 720px 이하에서 2열 카드 | |
| 매트릭스 표와 칩 | `<table class="matrix">` 의 `th.col`, `td.cell`, `td.alert-col` / `.chip` + `.fill` `.dashed` `.warn` `.warn-out` `.crit` | |

상태 값은 `ok`, `warn`, `crit`, `unknown` (`fail` 은 `crit` 별칭). 예시는 `templates/page.html` 과 `dashboard.css` 2부·3부 주석에 있습니다.

페이지 `<style>` 에는 토큰(`:root { --page-width: …; }`)만 둡니다. 새 모양이 필요하면 페이지에 규칙을 쌓기보다
범용 이름으로 이 프레임워크에 컴포넌트를 추가하는 것을 먼저 검토하세요.

## 경로

| 경로 | 설명 |
|------|------|
| `GET /` | 켜져 있는 첫 번째 탭으로 이동 (`?refresh=` 유지) |
| `GET /<key>` | 페이지 화면. 꺼진 페이지 주소는 첫 번째 탭으로 이동 |
| `GET /api/<key>/snapshot` | 마지막 스냅샷 (pxa-common 표준 응답). 첫 수집 전에는 `result: null` 과 안내 문구, 꺼진 페이지는 `pxa-20004` |
| `GET /healthz` | 버전, 켜진 페이지 목록, 페이지별 수집 여부와 마지막 오류 |
| `GET /_pxa/static/dashboard.css`, `dashboard.js` | 공통 CSS / JS |

## 설정

설정 파일은 `Dashboard(config_path=...)`, 환경변수 `PXA_CONFIG`, `base_dir/config/config.yaml` 순서로 찾습니다.
값의 우선순위는 pxa-common 규칙대로 **환경변수(`PXA_*`) > config.yaml > 기본값** 입니다.

| 섹션 | 쓰는 곳 |
|------|---------|
| `app` | `name`, `debug` (pxa-common) |
| `logging` | `dir`, `level`, `filename`, `backup_count` (pxa-common). 상대 경로는 `base_dir` 기준 |
| `messages` | `files`: 화면 안내 문구 덮어쓰기 YAML (상대 경로는 `base_dir` 기준) |
| `server` | `host`, `port` (`dashboard.run()`) |
| 페이지별 | 페이지의 `section` (기본 `key`) |

안내 문구 key: `dashboard.warming_up`, `dashboard.refresh_invalid`, `dashboard.refresh_clamped`, `dashboard.page_disabled`.

## 테스트

```bash
pip install -e ".[dev]"
pytest -q
```
