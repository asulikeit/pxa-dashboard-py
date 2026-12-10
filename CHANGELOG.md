# 변경 이력

**버전 정책**: 0.133.0 부터 pxa-dashboard-py 의 버전은 지원하는 fastapi 버전과 같습니다 (pxa-common 과 동일한 정책).
fastapi 를 올리면 같은 번호로 새로 발행하며, 같은 fastapi 버전 안에서 고칠 것이 생기면 그 번호를 쓸 수 없으므로 fastapi 의 다음 패치 번호에 맞춰 발행합니다.
이전의 0.1.x 체계는 폐지되었습니다.

## 0.133.2 - 2026-12-11

모든 화면 요소를 프레임워크 컴포넌트로 제공. 이제 페이지 `<style>` 에는 토큰만 둡니다. Python API 와 의존성은 그대로입니다.

- `dashboard.css` 3부 (복합 컴포넌트) 추가
  - 식별 셀, 게이지: `swatch-cell`, `swatch`, `ident`, `gauge`
  - 범례: `legend`(계열 켜고 끄기 버튼), `legend key`(기호 설명)
  - 시계열 차트: `figure.chart`, `plot`, `tip`
  - 펼치는 행 표: `expand-table`, `tr.item`, `expander`, `caret`, `item-name`, `cell-main`, `td.metric`, `metric-line`, `spark`,
    `tr.detail`, `detail-grid`, `inner`, `events`, 좁은 화면 카드 배치
  - 매트릭스 표와 칩: `table.matrix`(`th.col`, `td.cell`, `td.alert-col`), `chip`(`fill`, `dashed`, `warn`, `warn-out`, `crit`)
- 2부 추가: `.sub.inline`, `.tag.light`
- 토큰 추가: `--head-align`, `--err-max-w`, `--gauge-min-w`, `--expand-min-w`
- 주의: 일반적인 이름(`legend`, `chart`, `plot`, `tip`, `chip`, `item`, `detail`, `inner`, `events`, `matrix`)을 쓰므로,
  0.133.1 이하 기반 페이지가 같은 이름을 다른 뜻으로 쓰고 있었다면 모양이 섞일 수 있습니다. 올린 뒤 화면을 확인하세요.

## 0.133.1 - 2026-12-10

화면 컴포넌트 공통화. Python API 와 의존성은 0.133.0 과 같습니다.

- `dashboard.css` 에 본문 컴포넌트 추가: 섹션 제목, 표(`table-wrap`, `wide`, `num`, `detail`, `down`, `empty-row`, `cap`),
  상태(`status`, `dot`, `lv-*`), `addr`, `tag`(`strong`), `err`, 사용률 막대(`meter`), `toggle`, `filters`,
  `panel`, `grid-2`, 가로 막대 목록(`hbars`, `track`), 접는 섹션(`fold`)
- 밀도 토큰 추가: `--section-gap`, `--cell-py`, `--cell-px-sm`, `--sub-lh`
- `PxaDashboard.ui` 추가: `status`, `meter`, `tag`, `sub`, `emptyRow`, `WORD`
- 새 페이지 뼈대(`templates/page.html`)가 공통 컴포넌트와 `ui` 를 쓰도록 변경 (페이지 `<style>` 비움, 접는 섹션 예시)
- 참고: 페이지가 같은 클래스 이름을 자기 `<style>` 에 정의하고 있었다면 그 규칙이 공통 규칙을 덮어씁니다 (페이지가 나중에 로드됨).
  공통과 다른 모양이 필요할 때만 남기세요.

## 0.133.0 - 2026-12-09

보안 업데이트이자 버전 정책 변경 (0.1.0 → 0.133.0). API 변경은 없습니다.

- 의존성: `pxa-common` 0.1.1 → **0.133.0**, `fastapi` 0.128.* → **0.133.0**, `starlette` **1.3.1 이상** 명시
- 기존 0.1.0 이 설치하던 starlette 0.52.1 의 알려진 취약점 5건 해소
  - CVE-2026-48710 (GHSA-86qp-5c8j-p5mr) Host 헤더 미검증으로 `request.url.path` 오염 — 1.0.1 에서 수정
  - CVE-2026-48817 (GHSA-x746-7m8f-x49c) `HTTPEndpoint` 임의 메서드 호출 — 1.1.0
  - CVE-2026-48818 (GHSA-wqp7-x3pw-xc5r) Windows `StaticFiles` UNC 경로 SSRF — 1.1.0
  - CVE-2026-54282 (GHSA-jp82-jpqv-5vv3) `request.url.hostname` 오염 — 1.3.0
  - CVE-2026-54283 (GHSA-82w8-qh3p-5jfq) url-encoded 폼 제한 무시로 DoS — 1.3.1
- 0.1.0 은 쓰지 마세요.

## 0.1.0 - 2026-12-09

PyPI 첫 배포.

- `Dashboard`: 페이지 등록(등록 순서 = 탭 순서), FastAPI 앱 조립, `run()`
- `Page`, `PageConfig`: 페이지 확장 지점 (`collect`, `enabled`, `setup`, `close`, `boot`, `template_vars`)
- `PageRunner`: 페이지별 주기 수집 루프. 수집 실패 시 마지막 스냅샷 유지
- 경로: `/`, `/<key>`, `/api/<key>/snapshot`, `/healthz`, `/_pxa/static/*`
- 화면 공통 키트 `dashboard.css`, `dashboard.js`: 탭, 갱신 주기(`?refresh=`), 상태 밴드, 폴링, 색상 토큰과 다크 모드
- 새 페이지용 HTML 뼈대 `templates/page.html`, 예제 HTTP 점검 페이지(sdist 의 `examples/`)
- 도우미: `env_secret`, `resolve_refresh`
- 지원: Python 3.10 ~ 3.13, FastAPI 0.128, pxa-common 0.1.1
