# Open_image_render (`vizkit` + OpenCode 보고서 비주얼 스킬 팩 12종)

PPT 슬라이드 및 컴플라이언스·업무 보고서에 들어가는 **표, 차트, 일정(간트/타임라인/캘린더/로드맵), 다이어그램, 인포그래픽, 사용자 제공 이미지 가공·마스킹·주석·목업·3D화, 사내/웹 이미지 검색, 로컬 AI 이미지, 무설치 Three.js 3D(텍스트→3D·인터랙티브 HTML), Blender 3D, 16:9 편집 가능 PPTX 조립**을 OpenCode + 사내 오픈소스 LLM 환경에서 자연어 요청만으로 생성하는 Python 렌더링 엔진(`vizkit`) 및 OpenCode 스킬 팩입니다.

> **텍스트 100% 편집 가능 원칙**
> PPT 슬라이드에 들어가는 표·차트·일정·인포그래픽뿐만 아니라 **다이어그램(도형·화살표·텍스트), Three.js 3D(순수 3D PNG + 네이티브 콜아웃·지시선), 스크린샷 주석·오버레이·표지 배경**까지 PowerPoint에서 직접 클릭해 수정할 수 있는 네이티브 객체로 생성합니다.

상세 사내 배포 가이드는 [docs/INTERNAL_DEPLOYMENT_GUIDE.md](docs/INTERNAL_DEPLOYMENT_GUIDE.md), 아키텍처 계획서는 [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md), 전체 라이선스 검토 내역은 [docs/LICENSES.md](docs/LICENSES.md)를 참고하세요.

---

## 목차
1. [사내 상업 이용 가능 여부 & 방화벽·CDN 차단 환경 검토](#1-사내-상업-이용-가능-여부--방화벽cdn-차단-환경-검토)
2. [스킬만 이식해도 되나요? (OpenCode 연동 구조)](#2-스킬만-이식해도-되나요-opencode-연동-구조)
3. [설치 가이드 (일반 PC / 방화벽·CDN 차단 회사 PC / 전역 이식)](#3-설치-가이드)
4. [실행 가이드 (OpenCode 채팅 / CLI 직접 실행 / 설정 커스터마이징)](#4-실행-가이드)
5. [12종 스킬별 상세 사용 가이드 및 예시](#5-12종-스킬별-상세-사용-가이드-및-예시)
6. [테스트 및 문제 해결](#6-테스트-및-문제-해결)

---

## 1. 사내 상업 이용 가능 여부 & 방화벽·CDN 차단 환경 검토

### 1.1 기업·상업적 이용 가능 여부: **예 (기본 구성 100% 상업 이용 가능)**
- **기본 의존성 67개 전수 점검 완료**: GPL / LGPL / AGPL / 비상업(NC) 패키지 **0건**. 모두 MIT, Apache-2.0, BSD-2/3-Clause, PSF-2.0, ISC, MPL-2.0 등 상업 이용이 자유로운 라이선스만 사용합니다.
- **내장 정적 자산**:
  - `three.bundle.min.js` (Three.js `0.170.0` + Addons): **MIT**
  - `mermaid.min.js` (Mermaid 11): **MIT**
  - `Pretendard-{Regular,Medium,Bold}.woff2`: **SIL OFL-1.1** (상업 이용·배포·임베딩 허용)
  - 번들 SVG 아이콘 30종 (`vizkit/theme/icons/catalog.py`): **MIT**
- **선택 기능 이용 시 사내 컴플라이언스 유의사항**:
  - **로컬 AI 이미지(`report-ai-image`)**: [`vizkit/license_guard.py`](vizkit/license_guard.py)가 국내 지역 제한 모델(Hunyuan)과 비상업·매출 제한 모델(FLUX.1-dev, BRIA RMBG-2.0, SD3, Depth-Anything-V2 Base+, potrace 등)을 **코드 레벨에서 차단**하고 Apache-2.0/MIT 모델만 허용합니다.
  - **웹 이미지 검색(`report-image-search`)**: NC/ND 라이선스를 자동 제외하지만 CC-BY/CC-BY-SA 이미지는 출처 표기가 필요합니다. 보수적인 사내 정책이라면 `settings.yaml`에서 `search.enabled: false`로 두고 **사내 승인 라이브러리(`library/`)**만 사용하는 것을 권장합니다.
  - **Blender(`report-3d-blender`)**: Blender 자체는 GPL-3.0이나 **렌더링된 PNG 산출물의 저작권·상업 이용에는 제한이 없습니다.** (미설치 시에도 Three.js로 자동 폴백됩니다.)

### 1.2 방화벽 및 외부 CDN 차단 회사 환경: **실행 시 외부 CDN 0건 (정상 동작)**

| 시점 / 기능 | 외부 CDN 필요 여부 | 방화벽·CDN 차단 사내 PC 동작 방식 |
|---|---|---|
| **런타임 렌더링 전체** (표·차트·일정·다이어그램·인포그래픽·Three.js 3D·목업·PPTX) | **불필요 (0회)** | `Pretendard` 폰트, `mermaid.min.js`, `three.bundle.min.js`, SVG 아이콘 30종이 **이미 Git 저장소에 오프라인 번들**되어 있어 외부 CDN을 호출하지 않습니다. |
| **인터랙티브 3D HTML (`--html`)** | **불필요 (0회)** | `three.bundle.min.js`가 HTML 내부에 인라인 삽입되어 사내 PC에서 더블클릭만으로 오프라인 회전·확대가 가능합니다. |
| **브라우저 엔진 (Playwright)** | 설치 시 CDN 차단 가능 | `playwright install chromium`이 방화벽에 막혀도 **Windows 기본 Edge(`msedge`) 및 Chrome으로 자동 폴백**하므로 추가 다운로드 없이 동작합니다. |
| **정적 자산 스크립트 (`prefetch_assets.py`)** | CDN 필요 | 저장소에 이미 번들 파일이 포함되어 있으므로 **실행할 필요 없음(생략 가능)**. |
| **웹 이미지 검색 (`vizkit search`)** | 외부 API 필요 | 방화벽 차단 시 `settings.yaml`에서 `search.enabled: false` 설정 후 사내 `library/` 또는 Three.js/인포그래픽을 사용합니다. |
| **Python 패키지 설치 (`uv sync`)** | PyPI 필요 | 회사 프록시(`HTTPS_PROXY`) 또는 사내 PyPI 미러(`UV_INDEX_URL`)를 사용하세요. |

---

## 2. 스킬만 이식해도 되나요? (OpenCode 연동 구조)

**아니요 — `.opencode/skills/`(스킬 문서)만 복사해서는 동작하지 않습니다.**

- `.opencode/skills/*/SKILL.md`는 OpenCode의 LLM이 어떤 JSON을 만들고 어떤 명령을 호출해야 하는지 알려주는 **지침서(레시피)**입니다.
- 실제 PPTX 네이티브 조립·Three.js WebGL·Mermaid SVG 좌표 추출·표/차트/일정 렌더링은 **Python 엔진(`vizkit`)과 저장소 내 번들 자산**이 수행합니다.
- 따라서 Git에서 저장소를 클론한 뒤 아래 **두 가지 방법 중 하나**로 설치하면 OpenCode에서 이 프로젝트와 완전히 동일한 수준의 편집 가능 PPT를 만들 수 있습니다:
  1. **방법 A (가장 간단, 권장)**: `Open_image_render` 폴더에서 `uv sync` 후 그 폴더에서 `opencode` 실행 → `.opencode/skills/`와 `opencode.json`이 자동 인식됩니다.
  2. **방법 B (다른 작업 폴더에서도 전역 사용)**: 스킬 복사 + `vizkit` 엔진 전역 등록을 함께 실행합니다:
     ```powershell
     # Windows: 12종 스킬 복사 + vizkit 전역 CLI 등록을 한 번에 실행
     .\scripts\install_skills.ps1 -InstallTool

     # Linux / macOS
     bash scripts/install_skills.sh --install-tool
     ```
     이후 어떤 프로젝트 폴더에서 OpenCode를 열어도 `vizkit ...` 명령으로 동일한 수준의 PPT와 3D 비주얼을 만들 수 있습니다.

---

## 3. 설치 가이드

### 사전 요구사항
- **Python 3.11 ~ 3.13** 및 **`uv`** (`https://docs.astral.sh/uv/`)
- **브라우저**: Windows 기본 **Microsoft Edge** 또는 Chrome (또는 `playwright install chromium`)
- *(선택)* Blender 4.x/5.x — 고품질 PBR·Cycles·2.5D 부조용 (미설치 시 Three.js로 자동 폴백)
- *(선택)* NVIDIA GPU 12GB+ VRAM — 로컬 AI 이미지 생성(`--extra ai`)용

### 3.1 일반 PC 설치 (약 5~10분)
```powershell
# 1. 저장소 클론 및 이동
git clone <저장소_URL> Open_image_render
cd Open_image_render

# 2. Python 3.12 가상환경(.venv) 생성 및 기본 의존성 설치
uv venv --python 3.12 .venv
uv sync --extra dev

# 3. Playwright Chromium 설치 (Edge/Chrome이 있으면 생략 가능)
uv run playwright install chromium

# 4. 사내 환경 설정 복사 (필요 시 테마·프록시·금칙어 편집)
Copy-Item settings.example.yaml settings.yaml

# 5. 환경 진단 실행 (외부 접속 없이 점검)
uv run python -m vizkit doctor --no-network
```

### 3.2 방화벽·외부 CDN 차단 회사 PC 설치
```powershell
# 1. (필요 시) 사내 프록시 또는 사내 PyPI 미러 지정
$env:HTTPS_PROXY = "http://proxy.company.internal:8080"
# $env:UV_INDEX_URL = "https://pypi.company.internal/simple"

# 2. 가상환경 생성 및 패키지 설치
uv venv --python 3.12 .venv
uv sync --extra dev

# 3. Chromium 다운로드(playwright install) 및 prefetch_assets.py는 생략 가능!
#    - 브라우저: Windows 기본 Microsoft Edge / Chrome으로 자동 폴백
#    - 폰트·Mermaid·Three.js: 저장소(vizkit/theme/fonts, vizkit/templates/assets)에 이미 내장됨

# 4. settings.yaml 생성 후 외부 웹 검색 비활성화
Copy-Item settings.example.yaml settings.yaml
# settings.yaml 내부에서 search.enabled: false 로 변경 권장

# 5. 오프라인 진단 확인 (threejs.available: true, fonts.available: true 확인)
uv run python -m vizkit doctor --no-network
```

### 3.3 선택 확장 패키지 (필요 시)
```powershell
uv sync --extra ocr      # 한국어 PaddleOCR 검수 및 표·민감정보 자동 추출
uv sync --extra ai       # 로컬 GPU AI 이미지 생성·편집 (torch, diffusers)
uv sync --extra search   # 사내 라이브러리 의미 검색 확장
```

### 3.4 OpenCode 전역 이식 (다른 폴더에서도 사용)
```powershell
# Windows (스킬 12종을 ~/.config/opencode/skills에 복사 + vizkit 전역 CLI 등록)
.\scripts\install_skills.ps1 -InstallTool

# Linux / macOS
bash scripts/install_skills.sh --install-tool
```
전역 등록 후 다른 폴더에서 OpenCode가 매번 bash 승인 팝업을 띄우지 않게 하려면 전역 OpenCode 설정(`~/.config/opencode/opencode.json`)의 `permission.bash`에 `"vizkit *": "allow"`를 추가하세요.

---

## 4. 실행 가이드

### 4.1 OpenCode 채팅에서 자연어로 실행 (권장)
1. 프로젝트 폴더(또는 전역 이식 후 원하는 폴더)에서 `opencode`를 실행합니다.
2. 아래처럼 한국어 자연어로 요청하면 OpenCode가 `report-visuals` 라우터를 통해 알맞은 스킬을 자동 선택해 JSON 작성 → `vizkit` 실행 → 산출물 경로 보고까지 처리합니다:
   > *"2026년 12월 2주차 컴플라이언스 주간 보고서 패키지 만들어줘. 편집 가능한 PPTX로 뽑아줘."*
   > *"개인정보 보호 4단계(수집 암호화 → 접근 통제 → 상시 모니터링 → 안전 파기)를 3D로 만들고 PPT에서 글자 수정할 수 있게 해줘."*

### 4.2 CLI로 직접 실행하기
모든 CLI 명령은 마지막 줄에 표준 JSON(`{"ok": true, "files": [...], "warnings": [...], "manifest": "..."}`)을 출력합니다.
- 저장소 폴더 안: `uv run python -m vizkit <명령>`
- 전역 설치 후 아무 폴더에서: `vizkit <명령> -o ./outputs`

```powershell
# 사용 가능한 테마·아이콘·스키마 확인
uv run python -m vizkit themes
uv run python -m vizkit icons search "보안"
uv run python -m vizkit schema three
```

### 4.3 산출물 저장 위치 및 감사 추적
- 모든 산출물은 `outputs/<YYYYMMDD>/`에 순번(`_001`, `_002`, ...)으로 자동 저장됩니다(`-o <경로>`로 변경 가능).
- 동일 폴더의 `manifest.json`에 생성 시각, 렌더러, 테마, 출처, 라이선스, QA 결과가 자동 누적됩니다.
- 회사 브랜드 색상·사내 PPT 마스터 템플릿(`default_pptx_template`)·기밀 금칙어(`blocked_terms`)는 `settings.yaml`에서 커스터마이징할 수 있습니다.

---

## 5. 12종 스킬별 상세 사용 가이드 및 예시

| # | 스킬 이름 | 핵심 역할 | PPTX 편집 가능 방식 |
|---|---|---|---|
| 1 | `report-visuals` | 진입점 라우터 & 주간 보고서 5종 일괄 생성 | 기본값으로 5장 전체 네이티브 PPTX 생성 |
| 2 | `report-table` | RAG 상태표, 2단 병합 헤더, CSV/XLSX, 페이지 분할 | `native_table` (`--editable`) |
| 3 | `report-chart` | 막대·선·도넛·5×5 리스크 히트맵·워터폴 9종 | `native_chart` (`--editable`, 우클릭 데이터 편집) |
| 4 | `report-schedule` | 간트·타임라인·캘린더·로드맵(한국 공휴일/ISO 주차) | `native_schedule` (`--editable`, 컬러 스와치 범례) |
| 5 | `report-diagram` | Mermaid·Graphviz·D2 프로세스·결재·조직도 | `native_diagram` (`--editable`, 도형·화살표 변환) |
| 6 | `report-infographic` | KPI 카드·아이콘 컬럼·단계·비교·배너·체크리스트 | `native_infographic` (`--editable`) |
| 7 | `report-image-input` | 스크린샷 분석·마스킹·주석·목업·팔레트·SVG·3D | `annotated_image` / 목업 텍스트 분리 (`--editable`) |
| 8 | `report-image-search` | 오프라인 사내 라이브러리 & 상업용 웹 검색 | `split_content` + `attribution` 출처 자동 기록 |
| 9 | `report-ai-image` | 로컬 AI 이미지(Apache-2.0) & 한글 오버레이 | `cover_image` / `image_overlay` (`--editable`) |
| 10 | `report-3d-three` | 무설치 Three.js 3D·텍스트→3D·인터랙티브 HTML | `native_three` (`--editable`, 3D PNG + 네이티브 텍스트) |
| 11 | `report-3d-blender` | Blender 8종 템플릿·MCP (미설치 시 Three.js 폴백) | 순수 3D 투명 PNG + `split_content` 결합 |
| 12 | `report-pptx` | 모든 비주얼을 16:9 편집 가능 PPTX 덱으로 조립 | 13종 레이아웃·표지 배경·사내 마스터 템플릿 |

---

### ① `report-visuals` — 진입점 라우터 & 주간 보고서 패키지
- **언제 쓰나요?** 어떤 스킬을 써야 할지 모르거나, 주간 보고서 5종(KPI·점검현황표·이슈목록·차주일정·규제타임라인) + PPTX를 한 번에 만들고 싶을 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"이번 주 컴플라이언스 주간 보고서 만들어줘. 점검 이행률 94.2%, 고위험 이슈 2건, 교육 88.5%이고 점검표·이슈·차주 일정·규제 동향까지 컨플루언스용 PNG랑 편집 가능한 PPT로 한 번에 뽑아줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit doctor --no-network
  uv run python -m vizkit weekly --spec .opencode/skills/report-visuals/references/examples/weekly_compliance.json
  ```
- **결과**: 고해상도 PNG 5장 + 6장짜리 100% 네이티브 편집 가능 `.pptx` 동시 생성.

---

### ② `report-table` — 표 · RAG 상태표 · 병합 헤더 · CSV/XLSX
- **언제 쓰나요?** 현황표, 점검 체크리스트, 이슈 목록, 비교표, 엑셀/CSV 데이터를 깔끔한 표로 만들 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"개인정보 접근권한 점검(정상), 로그 백업 검증(지연), 수탁사 교육(진행중) 항목으로 컴플라이언스 현황표 만들어줘. PPT에서 수정 가능하게 뽑아줘."*
  > *"`inputs/audit.xlsx` 파일을 8행씩 페이지 분할해서 편집 가능한 PPT 표로 만들어줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit table --spec .opencode/skills/report-table/references/examples/compliance_status.json --editable
  uv run python -m vizkit table --spec .opencode/skills/report-table/references/examples/merged_header.json --editable
  ```
- **포인트**: `preset`(`compliance_status`, `issue_tracker`, `risk_register`, `checklist`)을 쓰면 열 정의를 생략할 수 있으며, `rows_per_page` 지정 시 긴 표가 여러 슬라이드(`(1/N)`)로 자동 분할됩니다.

---

### ③ `report-chart` — 차트 9종 · 5×5 리스크 히트맵 · 워터폴
- **언제 쓰나요?** 월별 추이, 부서 비교, 구성 비율(파이/도넛), 5×5 리스크 매트릭스, 증감 분해(워터폴)를 그릴 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"9~12월 점검 이행률(86.5%, 89.0%, 91.8%, 94.2%) 막대 차트를 목표선 90%와 함께 PPT에서 숫자 수정 가능하게 만들어줘."*
  > *"영향도×가능성 5×5 리스크 히트맵을 편집 가능한 컬러 표 PPT로 뽑아줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit chart --spec .opencode/skills/report-chart/references/examples/monthly_bar.json --editable
  uv run python -m vizkit chart --spec .opencode/skills/report-chart/references/examples/risk_heatmap.json --editable
  uv run python -m vizkit chart --spec .opencode/skills/report-chart/references/examples/issue_donut.json --editable
  ```
- **포인트**: `--editable` 시 PowerPoint에서 차트 우클릭 → **데이터 편집**으로 수치를 고칠 수 있으며, 단위(`%`, `건`), 축 제목, 목표선, 워터폴 계단, 히트맵 컬러표가 모두 반영됩니다.

---

### ④ `report-schedule` — 간트 · 타임라인 · 월간 캘린더 · 로드맵
- **언제 쓰나요?** 주간/프로젝트 간트 차트, 규제 시행일 타임라인, 한국 공휴일이 표시된 월간 캘린더, 부서별 스윔레인 로드맵을 만들 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"다음 주 수탁사 현장 점검(12/10~12/14, 40%)과 위원회 보고 마감(12/16, 마일스톤) 간트 차트를 한국 공휴일·ISO 주차 포함해서 편집 가능한 PPT로 만들어줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit schedule --spec .opencode/skills/report-schedule/references/examples/weekly_gantt.json --editable
  uv run python -m vizkit schedule --spec .opencode/skills/report-schedule/references/examples/regulatory_timeline.json --editable
  uv run python -m vizkit schedule --spec .opencode/skills/report-schedule/references/examples/monthly_calendar.json --editable
  ```
- **포인트**: 마감일이 오늘(`today`)보다 지난 미완료 작업은 빨간색 지연 상태로 자동 강조되며, PPTX 하단에 상태별 **개별 컬러 도형 스와치 범례**(진행중·완료·주의·마일스톤 다이아몬드·지연/오늘선·공휴일·주말)가 생성됩니다.

---

### ⑤ `report-diagram` — Mermaid · Graphviz · D2 네이티브 다이어그램
- **언제 쓰나요?** 결재 흐름도, 내부통제 프로세스, 조직도, RACI 역할도, 시스템 구성도를 그릴 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"개인정보 파기 승인 흐름도(추출 → 담당팀 검토 → 준법감시인 승인/반려 → 파기 실행)를 PowerPoint에서 도형이랑 글자 수정할 수 있게 그려줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit diagram --preset approval_flow --title "승인 결재 흐름도" --editable
  uv run python -m vizkit diagram --spec .opencode/skills/report-diagram/references/examples/internal_control.json --editable
  ```
- **포인트**: `--editable`을 붙이면 오프라인 Mermaid SVG에서 노드·서브그래프·화살표·엣지 라벨 좌표를 자동 추출해 **PowerPoint 네이티브 도형·화살표 커넥터·편집 가능 텍스트**로 변환합니다.

---

### ⑥ `report-infographic` — KPI 카드 · 아이콘 컬럼 · 단계 · 비교 · 배너 · 체크리스트
- **언제 쓰나요?** 임원 요약용 KPI 카드, 3~4단 핵심 메시지, 절차 화살표, Before/After 비교, 강조 배너를 만들 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"기존 수작업 방식(Before)과 자동화 도입 후(After)를 2단 비교 인포그래픽으로 만들고 편집 가능한 PPT로 뽑아줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit infographic --spec .opencode/skills/report-infographic/references/examples/kpi_cards.json --editable
  uv run python -m vizkit infographic --spec .opencode/skills/report-infographic/references/examples/comparison.json --editable
  uv run python -m vizkit infographic --spec .opencode/skills/report-infographic/references/examples/steps.json --editable
  ```
- **포인트**: 번들 SVG 아이콘 30종을 한글 키워드(`"보안"`, `"위험"`, `"법규"`, `"교육"`)로 자동 매칭하며, 텍스트가 넘치면 폰트를 최대 3회 자동 축소합니다.

---

### ⑦ `report-image-input` — 사용자 이미지 분석·마스킹·주석·목업·벡터화·3D
- **언제 쓰나요?** `inputs/`에 넣은 스크린샷·증빙 사진·회사 로고를 보고서에 맞게 마스킹·주석·노트북 목업·SVG 변환·3D화할 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"`inputs/evidence.png`를 먼저 분석해서 개인정보랑 얼굴은 블러 처리하고, 우측 상단 버튼에 빨간 박스랑 1번 콜아웃을 달아서 PPT에서 주석 글자 수정할 수 있게 만들어줘."*
  > *"`inputs/dashboard.png`를 노트북 목업에 넣고 편집 가능한 PPT로 뽑아줘."*
- **CLI 직접 실행**:
  ```powershell
  # 1) 분석 (EXIF·민감정보·유형 JSON 진단)
  uv run python -m vizkit img inspect inputs/evidence.png

  # 2) 개인정보·얼굴 자동 마스킹
  uv run python -m vizkit img redact inputs/evidence.png --style blur

  # 3) 주석 (PPT용 --editable 시 원본 이미지 + 네이티브 박스·화살표·콜아웃 분리)
  uv run python -m vizkit img annotate inputs/evidence.png --spec .opencode/skills/report-image-input/references/examples/annotations.json --editable

  # 4) 노트북/모니터/휴대폰 목업 (PPT용 --editable 시 제목·캡션 분리)
  uv run python -m vizkit img mockup inputs/dashboard.png --device laptop --title "점검 대시보드" --caption "실시간 모니터링 화면" --editable

  # 5) 로고 SVG 벡터화 및 색상 팔레트 → 커스텀 테마 YAML 추출
  uv run python -m vizkit img vectorize inputs/logo.png
  uv run python -m vizkit img extract-palette inputs/logo.png --save-theme
  ```

---

### ⑧ `report-image-search` — 사내 승인 라이브러리 & 상업용 웹 검색
- **언제 쓰나요?** 회사가 사전에 승인해 `library/`에 모아둔 이미지나, (인터넷 허용 시) 상업 이용 가능한 스톡 이미지를 찾아 출처를 자동 기록할 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"사내 이미지 라이브러리에서 '보안' 관련 이미지 찾아서 썸네일 시트 보여줘. 마음에 드는 번호 고를게."*
- **CLI 직접 실행**:
  ```powershell
  # 오프라인 사내 라이브러리 색인 → 콘택트시트 검색 → 선택 번호 가져오기
  uv run python -m vizkit library index
  uv run python -m vizkit library search --query "보안" --n 12
  uv run python -m vizkit library fetch --id 1

  # (외부망 허용 시에만) 상업용 웹 검색 — 기밀어·NC/ND 자동 차단
  uv run python -m vizkit search query --query "modern office security concept" --n 12
  uv run python -m vizkit search fetch --id 2 --cache outputs/<YYYYMMDD>/.search_cache.json
  ```

---

### ⑨ `report-ai-image` — 로컬 AI 이미지 생성 & 한글 오버레이
- **언제 쓰나요?** 표지 배경이나 추상 컨셉 일러스트가 필요하고 NVIDIA GPU(12GB+ VRAM) 또는 사내 ComfyUI 서버가 연결되어 있을 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"컴플라이언스 4분기 보고서 표지 배경을 생성하고, 한글 제목·부제는 PPT에서 나중에 바꿀 수 있게 분리해서 만들어줘."*
- **CLI 직접 실행**:
  ```powershell
  # GPU 환경에서 로컬 AI 이미지 생성 (Apache-2.0 모델만 허용)
  uv run python -m vizkit aiimg generate --spec .opencode/skills/report-ai-image/references/examples/cover_bg.json

  # 기존 배경 이미지에 한글 제목·부제 오버레이 (--editable 시 표지+본문 네이티브 텍스트 분리)
  uv run python -m vizkit aiimg overlay inputs/bg.png --title "2026년 4분기 보고" --subtitle "정보보호 및 내부통제 현황" --editable
  ```

---

### ⑩ `report-3d-three` — 무설치 Three.js 3D · 텍스트→3D · 인터랙티브 HTML
- **언제 쓰나요?** **Blender나 GPU 없이** 3D 계층 아키텍처, 3D KPI 막대, 3D 단계 흐름도, 자연어 텍스트에 맞는 3D 컨셉 일러스트, SVG 로고 돌출, 회전 가능한 인터랙티브 3D HTML을 만들고 싶을 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"컴플라이언스 3선 방어 체계(1선 현업, 2선 컴플라이언스, 3선 내부감사)를 3D 계층 아키텍처로 만들고, 마우스로 돌려볼 수 있는 HTML이랑 PPT에서 텍스트 수정할 수 있는 슬라이드를 같이 뽑아줘."*
  > *"'개인정보 보호 4단계: 수집 암호화 → 접근 통제 → 상시 모니터링 → 안전 파기' 내용에 맞는 3D 이미지를 만들어줘."*
- **CLI 직접 실행**:
  ```powershell
  # 1) 3D 계층 아키텍처 (PNG + 인터랙티브 HTML + 텍스트 분리 편집 가능 PPTX)
  uv run python -m vizkit three render --spec .opencode/skills/report-3d-three/references/examples/layered_arch.json --editable --html

  # 2) 자연어 텍스트만으로 내용에 맞는 3D 씬 자동 합성 (계층·KPI·흐름·컨셉·아이콘 자동 판별)
  uv run python -m vizkit three from-text --text "개인정보 보호 4단계: 수집 암호화 → 접근 통제 → 상시 모니터링 → 안전 파기" --editable --html
  uv run python -m vizkit three from-text --text "월별 이행률: 9월 84%, 10월 88%, 11월 92%, 12월 96% (목표 90%)" --editable

  # 3) 사용 가능한 Three.js 템플릿 7종 확인
  uv run python -m vizkit three list-templates
  ```
- **포인트**: `--editable`을 주면 텍스트가 없는 순수 3D 투명 PNG와 Three.js `Vector3.project(camera)` 2D 좌표를 조합해 PowerPoint에 **편집 가능한 네이티브 콜아웃·수치 배지·지시선**을 정확히 배치합니다.

---

### ⑪ `report-3d-blender` — Blender 3D 템플릿 8종 & MCP (자동 폴백 지원)
- **언제 쓰나요?** 고품질 스튜디오 PBR·Cycles 레이트레이싱, 2.5D 깊이 부조(`depth_relief`), `.glb` 쇼케이스, 또는 Blender MCP 대화형 3D 씬 편집이 필요할 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"표지에 쓸 투명 배경 3D 보안 방패 아이콘 만들어줘."*
  > *"`inputs/logo.png`를 SVG로 변환해서 3D 입체 로고로 돌출 렌더해줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit blender list-templates
  uv run python -m vizkit blender render --spec .opencode/skills/report-3d-blender/references/examples/iso_shield.json
  uv run python -m vizkit img to3d inputs/logo.png --mode svg_extrude
  ```
- **포인트**: PC에 Blender가 설치되어 있지 않아도 호환 템플릿 4종(`iso_icon`, `kpi_bars_3d`, `svg_extrude`, `screen_mockup`)은 **Three.js 경량 3D 엔진으로 자동 폴백**되어 중단 없이 렌더링됩니다.

---

### ⑫ `report-pptx` — 16:9 편집 가능 PPTX 통합 조립
- **언제 쓰나요?** 여러 스킬의 비주얼과 표지 배경(`cover_image`), 사내 표준 마스터 템플릿(`template_path`), 복합 2단 슬라이드(`split_content`)를 하나의 완성된 16:9 `.pptx` 보고서 덱으로 묶을 때 사용합니다.
- **OpenCode 요청 예시**:
  > *"표지에는 3D 배경을 깔고, 1페이지 KPI 카드, 2페이지 점검 현황표, 3페이지 월별 추이 차트, 4페이지 결재 흐름도, 5페이지 3D 아키텍처로 전부 파워포인트에서 글자 수정 가능하게 덱을 묶어줘."*
- **CLI 직접 실행**:
  ```powershell
  uv run python -m vizkit pptx --spec .opencode/skills/report-pptx/references/examples/weekly_deck.json --theme compliance
  ```
- **지원 네이티브 레이아웃**: `native_table`, `native_chart`, `native_infographic`, `native_schedule`, `native_diagram`, `native_three`, `annotated_image`, `image_overlay`, `split_content`, `title_only` + 순수 그래픽용 `single` / `two_column` / `grid_2x2`.

---

## 6. 테스트 및 문제 해결

```powershell
# 전체 단위·라이선스·렌더러·Three.js·PPTX 편집성 통합 테스트 실행
uv run pytest -v

# 코드 스타일(lint) 점검
uv run ruff check vizkit tests scripts
```

- **Playwright Chromium 다운로드가 회사 방화벽에서 실패할 때**: 다운로드 명령을 생략해도 Windows 기본 Edge/Chrome으로 자동 폴백됩니다.
- **한글 폰트가 깨져 보일 때**: 저장소의 `vizkit/theme/fonts/Pretendard-*.woff2` 3종이 정상 존재하는지 확인하세요 (`uv run python -m vizkit doctor --no-network`).
- **다른 폴더에서 OpenCode가 `vizkit`을 못 찾을 때**: `.\scripts\install_skills.ps1 -InstallTool`(또는 `uv tool install --editable <저장소 경로>`)을 실행해 전역 CLI를 등록하세요.
