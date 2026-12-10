# PyPI 배포 절차

`pxa-dashboard-py` 를 PyPI 에 올리는 방법입니다. 배포 이력은 [CHANGELOG.md](CHANGELOG.md) 에 있습니다.

새 버전을 낼 때 순서: 코드 수정 → `__version__` 과 `dashboard.js` 의 version 올리기 → CHANGELOG 에 항목 추가 → 아래 2~7 단계. 명령은 저장소 루트(이 파일이 있는 폴더)에서 실행합니다.
Windows 는 `python` 대신 `py` 를 써도 됩니다.

## 0. 한 번만 준비

1. [pypi.org](https://pypi.org/account/register/) 계정을 만들고 2단계 인증을 켭니다 (PyPI 는 2단계 인증이 필수입니다).
2. 업로드용 API 토큰을 만듭니다: Account settings > API tokens > Add API token.
   첫 업로드 전에는 프로젝트가 없으므로 범위를 **Entire account** 로 만들고, 첫 업로드 후에는
   범위를 이 프로젝트로 좁힌 토큰을 새로 만들어 바꾸는 것을 권장합니다.
3. (선택) 연습용 [test.pypi.org](https://test.pypi.org/account/register/) 계정과 토큰도 같은 방법으로 만듭니다. PyPI 와 계정이 따로입니다.
4. 도구 설치:

   ```bash
   python -m pip install --upgrade build twine
   ```

토큰은 명령줄에 직접 적지 말고 환경변수나 `~/.pypirc` 로 넘깁니다.

```bash
# Linux / macOS
export TWINE_USERNAME=__token__
export TWINE_PASSWORD='pypi-...'          # 발급받은 토큰 전체
```

```powershell
# Windows PowerShell
$env:TWINE_USERNAME = "__token__"
$env:TWINE_PASSWORD = "pypi-..."
```

## 1. 버전 확인

버전은 `src/pxa_dashboard/__init__.py` 의 `__version__` 한 곳에서 정합니다 (`pyproject.toml` 은 이 값을 읽습니다).
`src/pxa_dashboard/static/dashboard.js` 끝의 `version: "..."` 도 같은 값이어야 하며, 테스트가 이를 확인합니다.

**PyPI 는 같은 버전을 다시 올릴 수 없습니다.** 이미 올라간 버전은 CHANGELOG 에서 확인하세요. 지운 뒤에도 같은 파일 이름은 다시 쓸 수 없으므로, 고칠 것이 생기면 버전을 올려서 다시 배포합니다. 버전은 지원하는 fastapi 버전과 같게 맞춥니다 (CHANGELOG 의 버전 정책).

## 2. 테스트

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

## 3. 빌드

이전 빌드 결과가 섞이지 않게 `dist/` 를 비우고 빌드합니다.

```bash
# Linux / macOS
rm -rf dist build src/*.egg-info
python -m build
```

```powershell
# Windows PowerShell
Remove-Item -Recurse -Force dist, build, src\*.egg-info -ErrorAction SilentlyContinue
python -m build
```

`dist/` 에 두 파일이 생깁니다.

```
pxa_dashboard_py-0.133.1-py3-none-any.whl
pxa_dashboard_py-0.133.1.tar.gz
```

## 4. 검사

```bash
python -m twine check --strict dist/*
```

`PASSED` 가 두 번 나와야 합니다. README 가 PyPI 에서 제대로 보이는지도 이 단계에서 검사됩니다.

## 5. (선택) TestPyPI 에 먼저 올려 보기

```bash
python -m twine upload --repository testpypi dist/*
```

TestPyPI 토큰을 쓰려면 `TWINE_PASSWORD` 를 TestPyPI 토큰으로 바꿔 둡니다.
설치 확인 (의존성은 TestPyPI 에 없으므로 PyPI 에서 받게 합니다):

```bash
python -m venv /tmp/try && /tmp/try/bin/pip install \
  --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ \
  pxa-dashboard-py==0.133.1
```

## 6. PyPI 에 올리기

```bash
python -m twine upload dist/*
```

완료되면 https://pypi.org/project/pxa-dashboard-py/ 에서 확인할 수 있습니다.

## 7. 설치 확인

```bash
python -m venv .venv-check
# Linux / macOS: . .venv-check/bin/activate     Windows: .venv-check\Scripts\activate
pip install pxa-dashboard-py==0.133.1
python -c "import pxa_dashboard; print(pxa_dashboard.__version__)"
```

## 참고

- **빌드 위치**: Windows 에서 빌드하면 메타데이터(PKG-INFO, METADATA)의 줄바꿈이 CRLF 가 됩니다. 동작과 PyPI 화면에는 영향이 없습니다.

- **저장소 링크**: 저장소가 생기면 `pyproject.toml` 의 `[project.urls]` 주석을 풀어 주소를 넣으세요. PyPI 페이지에 링크가 표시됩니다.
  README 에 스크린샷(`docs/images/example.png`)을 다시 넣으려면 상대 경로가 아니라 저장소의 절대 URL 을 써야 PyPI 에서도 보입니다.
- **의존성 고정**: `pxa-common==0.133.0`, `fastapi==0.133.0` 으로 고정하고 `starlette>=1.3.1` 로 취약 버전을 막습니다. pxa-common 은 버전 번호가 fastapi 버전을 따르므로, fastapi 를 올릴 때는 같은 번호의 pxa-common 이 먼저 배포되어 있어야 합니다.
- **보안 점검**: 빌드 전에 `pip-audit` (또는 PyPI 의 vulnerabilities 정보)로 설치되는 의존성에 알려진 취약점이 없는지 확인하세요.
- **사내 Nexus 와 함께 쓸 때**: 같은 이름이 공개 PyPI 와 사내 저장소에 모두 있게 됩니다. pip 가 둘 중 높은 버전을 고르므로,
  사내 전용 수정본을 따로 올리는 일은 피하고 공개 PyPI 를 기준으로 버전을 관리하세요.
