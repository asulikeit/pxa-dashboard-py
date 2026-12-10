"""예제 실행: HTTP 점검 페이지 하나를 등록한 대시보드.

    cd examples
    python main.py            # examples/config/config.yaml 사용, http://localhost:8080/
"""
from pathlib import Path

from http_check import HttpCheckPage

from pxa_dashboard import Dashboard

dashboard = Dashboard(base_dir=Path(__file__).resolve().parent)
dashboard.register(HttpCheckPage())          # 등록 순서 = 탭 순서
app = dashboard.create_app()

if __name__ == "__main__":
    dashboard.run()
