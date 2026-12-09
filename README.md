# Open_image_render (`vizkit` + OpenCode 보고서 비주얼 스킬 팩)

PPT 슬라이드 및 컴플라이언스 주간 보고서에 붙일 **표, 차트, 일정(간트/타임라인/캘린더/로드맵), 다이어그램, 인포그래픽, 사용자 제공 이미지 가공·마스킹·주석·목업·3D화, 사내/웹 이미지 검색, 로컬 AI 이미지, Blender 3D, PPTX 조립**을 OpenCode + 사내 오픈소스 LLM 환경에서 자연어 요청만으로 생성할 수 있게 해주는 스킬 팩 및 Python 렌더링 엔진입니다.

상세 사내 배포·활용 가이드(실제 스킬 예시 및 결과 이미지 포함)는 [docs/INTERNAL_DEPLOYMENT_GUIDE.md](docs/INTERNAL_DEPLOYMENT_GUIDE.md), 아키텍처 계획서는 [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md), 오픈소스 라이선스 검토 결과는 [docs/LICENSES.md](docs/LICENSES.md)를 참고하세요.

---

## 1. 빠른 시작 (새 PC 30분 설치 가이드)

### 사전 요구사항
- Python 3.11 ~ 3.13 및 `uv` (`https://docs.astral.sh/uv/`)
- (선택) Blender 4.x / 5.x — 3D 아이콘·로고 돌출·부조·3D 모니터 목업용
- (선택) NVIDIA GPU (12GB+ VRAM 권장) — 로컬 AI 이미지 생성·편집용

### 설치 절차
```powershell
# 1. 저장소 루트에서 가상환경(.venv) 및 기본 의존성 설치
uv venv --python 3.12 .venv
uv sync --extra dev

# 2. Playwright Chromium 브라우저 설치 (표·일정·인포그래픽·다이어그램용)
uv run playwright install chromium

# 3. (권장) 오프라인 대비 Pretendard 폰트 + mermaid.min.js 사전 다운로드
uv run python scripts/prefetch_assets.py

# 4. 환경 설정 복사 (필요 시 사내 CI·프록시·금칙어 편집)
Copy-Item settings.example.yaml settings.yaml

# 5. 환경 진단 실행
uv run python -m vizkit doctor --no-network
```

### 선택 기능 확장 설치
```powershell
uv sync --extra ocr      # 한국어 PaddleOCR 검수 및 표/민감정보 자동 추출
uv sync --extra ai       # 로컬 GPU AI 이미지 생성·편집 (diffusers, torch)
uv sync --extra search   # 사내 라이브러리 의미 검색 확장
```

### OpenCode 전역 스킬 설치
프로젝트 내부에서는 `.opencode/skills/`가 자동 인식됩니다. 다른 폴더에서도 전사 공통으로 쓰려면 설치 스크립트를 실행하세요.
```powershell
# Windows
.\scripts\install_skills.ps1

# Linux / macOS
bash scripts/install_skills.sh
```

---

## 2. 포함된 OpenCode 스킬 11종

| 스킬 이름 | 역할 | 주요 CLI 명령 |
|---|---|---|
| `report-visuals` | 진입점 라우터 & 주간 보고서 5종 패키지 | `vizkit doctor`, `vizkit weekly` |
| `report-table` | RAG 상태표, 헤더 병합, CSV/XLSX, 자동 페이지 분할 | `vizkit table --spec ... [--editable]` |
| `report-chart` | 막대·선·도넛·5×5 리스크 히트맵·워터폴(한글 폰트 내장) | `vizkit chart --spec ... [--editable]` |
| `report-schedule` | 간트·타임라인·월간 캘린더·로드맵(한국 공휴일/ISO 주차) | `vizkit schedule --spec ... [--editable]` |
| `report-diagram` | Mermaid(mmdc/Playwright 자동 폴백)·Graphviz·D2 | `vizkit diagram --spec ...` |
| `report-infographic` | KPI 카드·아이콘 컬럼·단계·비교·배너·체크리스트 | `vizkit infographic --spec ... [--editable]` |
| `report-image-input` | 사용자 이미지 분석·마스킹·주석·팔레트·SVG·목업·3D | `vizkit img inspect/redact/annotate/vectorize/mockup/to3d` |
| `report-image-search` | 사내 라이브러리(오프라인) & 상업용 웹 검색(선택) | `vizkit library ...`, `vizkit search ...` |
| `report-ai-image` | Z-Image-Turbo/FLUX schnell + 한글 오버레이 후처리 | `vizkit aiimg generate/overlay` |
| `report-3d-blender` | Blender MCP / 헤드리스 검증 템플릿 8종 | `vizkit blender render/mcp-script` |
| `report-pptx` | 16:9 편집 가능 네이티브(표·차트·KPI·일정) 및 이미지 슬라이드 조립 | `vizkit pptx --spec ...` |

> **편집 가능 PPTX 기본 지원**: `vizkit weekly`는 컨플루언스 첨부용 PNG 5장과 함께 **모든 본문 슬라이드가 PowerPoint 네이티브 도형·표로 편집 가능한 `.pptx`**를 기본 생성합니다(이미지 슬라이드가 필요할 때만 `--image-slides`).

---

## 3. 바로 실행해 보기

```powershell
# 주간 컴플라이언스 보고서 5종 비주얼 + PPTX 한 번에 생성
uv run python -m vizkit weekly --spec .opencode/skills/report-visuals/references/examples/weekly_compliance.json

# 표·차트·일정·다이어그램·인포그래픽 개별 실행
uv run python -m vizkit table --spec .opencode/skills/report-table/references/examples/compliance_status.json --editable
uv run python -m vizkit chart --spec .opencode/skills/report-chart/references/examples/risk_heatmap.json
uv run python -m vizkit schedule --spec .opencode/skills/report-schedule/references/examples/weekly_gantt.json
uv run python -m vizkit diagram --spec .opencode/skills/report-diagram/references/examples/approval_flow.json
uv run python -m vizkit infographic --spec .opencode/skills/report-infographic/references/examples/kpi_cards.json

# Blender 3D 아이콘 투명 PNG 헤드리스 렌더
uv run python -m vizkit blender render --spec .opencode/skills/report-3d-blender/references/examples/iso_shield.json
```

모든 산출물은 `outputs/<YYYYMMDD>/`에 저장되며, 출처·라이선스·QA 결과가 동일 폴더의 `manifest.json`에 자동 기록됩니다.

---

## 4. 테스트 실행
```powershell
uv run pytest
```
