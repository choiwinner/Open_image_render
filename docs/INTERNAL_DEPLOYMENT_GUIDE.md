# 보고서·PPT 비주얼 생성 스킬 팩 사내 배포 및 활용 가이드

> **대상 독자**: 사내 임직원(보고서·PPT 작성자), OpenCode 사내 에이전트 운영자, IT·보안 담당자
> **지원 환경**: OpenCode + 사내 오픈소스 LLM (Windows / Linux / macOS, 오프라인·폐쇄망 대응)
> **최종 갱신일**: 2026-12-09 · 라이선스 검토 내역: [LICENSES.md](LICENSES.md)

---

## 1. 개요 및 도입 효과

이 스킬 팩은 **PPT 슬라이드**와 **Confluence 주간 보고서**에 들어가는 표·차트·일정·다이어그램·인포그래픽·스크린샷 가공·3D 아이콘을 OpenCode 채팅창의 자연어 요청만으로 생성하는 사내 표준 도구입니다.

| 구분 | 기존 수작업 | 스킬 팩 도입 후 |
|---|---|---|
| **Confluence 주간 보고서** | 엑셀·파워포인트 캡처 후 붙여넣기 | Pretendard 한글 폰트가 적용된 고해상도 PNG 즉시 생성 |
| **PPT 슬라이드 작성** | 매주 표·간트·KPI 카드를 새로 배치 | **100% PowerPoint 네이티브 편집 가능 `.pptx`** 자동 조립(텍스트·수치·막대 직접 수정) |
| **증빙 스크린샷 정리** | 그림판/포토샵으로 개인정보 모자이크·화살표 추가 | `inspect → redact → annotate → mockup` 명령으로 마스킹·콜아웃·노트북 목업 일괄 처리 |
| **저작권·보안 관리** | 출처 누락·비상업 모델 오용 위험 | 상업용 오픈소스만 허용(금지 모델 코드 차단) + `manifest.json` 출처·라이선스 자동 기록 |

### 설계 원칙 (사내 오픈소스 LLM 최적화)
- **LLM은 JSON 명세만 작성**: 에이전트가 파이썬 렌더링 코드를 즉석 작성하지 않고, 검증된 CLI(`uv run python -m vizkit ...`)만 호출하므로 모델 크기가 작아도 품질이 일정합니다.
- **우아한 대체(Graceful Degradation)**: GPU·Blender·외부 인터넷이 없는 PC에서도 표·차트·일정·다이어그램·인포그래픽·사용자 이미지 CPU 가공·편집 가능 PPTX 등 핵심 기능 전체가 정상 동작합니다.

---

## 2. 설치 및 사내 환경 구성

### 2.1 일반 설치 (온라인 PC, 약 10~15분)

```powershell
# 1. 저장소 폴더로 이동
cd c:\python\Open_image_render

# 2. uv 가상환경(.venv, Python 3.12) 생성 및 기본 패키지 설치
uv venv --python 3.12 .venv
uv sync --extra dev

# 3. HTML→PNG 렌더링용 Chromium 브라우저 설치
uv run playwright install chromium

# 4. 오프라인 대비 정적 자산(Pretendard 폰트 3종 + mermaid.min.js) 사전 내려받기
uv run python scripts/prefetch_assets.py

# 5. 사내 설정 파일 생성 (필요 항목 수정)
Copy-Item settings.example.yaml settings.yaml

# 6. 환경 점검
uv run python -m vizkit doctor --no-network
```

> **선택 확장 패키지 (인프라가 갖춰진 PC에만 설치)**
> - 한국어 OCR 검수 및 표 자동 추출: `uv sync --extra ocr`
> - 로컬 GPU AI 이미지 생성·편집(VRAM 12GB+ 권장): `uv sync --extra ai`
> - 사내 이미지 라이브러리 의미 검색 확장: `uv sync --extra search`

### 2.2 OpenCode 에이전트 연동

#### ① 프로젝트 폴더 단위 사용 (권장, 즉시 적용)
저장소 루트에서 OpenCode를 실행하면 `.opencode/skills/`의 11종 스킬과 `opencode.json`이 자동으로 로드됩니다.
```powershell
cd c:\python\Open_image_render
opencode
```

#### ② 전사 전역 설치 (어느 폴더에서나 스킬 호출 가능)
```powershell
# Windows PowerShell
.\scripts\install_skills.ps1

# Linux / macOS
bash scripts/install_skills.sh
```
실행 시 `~/.config/opencode/skills/`로 11종 스킬이 복사됩니다.

#### ③ `opencode.json` 권한 및 Blender MCP 설정
저장소 루트의 `opencode.json`에는 아래 두 가지가 사전 정의되어 있습니다.
- `permission.bash`: `uv run python -m vizkit *` 자동 실행 허용(매번 승인 클릭 생략)
- `mcp.blender`: `blender-mcp` 로컬 등록(외부 상용 서비스 Hyper3D·Sketchfab 비활성 환경변수 포함)

### 2.3 폐쇄망(오프라인) 사내 배포 절차
1. 인터넷이 되는 빌드 PC에서 2.1절 1~4단계를 완료합니다.
2. 아래 자산이 채워졌는지 확인합니다:
   - `vizkit/theme/fonts/Pretendard-*.woff2`
   - `vizkit/templates/assets/mermaid.min.js`
   - `%LOCALAPPDATA%\ms-playwright\` (Playwright Chromium 캐시)
3. 사내 배포 패키지(저장소 + `.venv` 또는 사내 PyPI 미러 + Playwright 캐시)를 내부망 PC로 복사합니다.
4. `settings.yaml`에서 `search.enabled: false`로 설정하고, 회사가 보유한 승인 이미지를 `library/` 폴더에 넣은 뒤 `uv run python -m vizkit library index`를 실행합니다.
5. (외부 이미지 검색을 예외적으로 허용할 경우) IT 보안팀에 아래 도메인 허용을 요청할 수 있습니다:
   `api.openverse.org`, `commons.wikimedia.org`, `upload.wikimedia.org`

### 2.4 사내 맞춤화 (`settings.yaml`)
- **사내 CI 색상 적용**: `vizkit/theme/themes/compliance.yaml`을 복사해 회사 브랜드 컬러로 수정한 뒤 `general.default_theme`에 경로 지정 (또는 회사 로고에서 `vizkit img extract-palette inputs\logo.png --save-theme`으로 자동 생성)
- **사내 표준 PPT 템플릿**: `general.default_pptx_template: "assets/company_master.pptx"` 지정
- **기밀 검색어 차단**: `search.blocked_terms`에 고객사명·프로젝트 코드명·사건명 추가
- **사내 민감정보 마스킹**: `redaction.custom_patterns`에 사번 정규식(예: `employee_id: "\\bEMP-\\d{5,6}\\b"`) 등록

---

## 3. 보안 및 라이선스 준수 정책

1. **상업 이용 가능 오픈소스만 허용**: 모든 기본 라이브러리·폰트·아이콘·AI 모델은 MIT / Apache-2.0 / BSD-3 / SIL OFL-1.1 등 상업 배포 가능한 라이선스만 채택했습니다([LICENSES.md](LICENSES.md)).
2. **금지 모델 코드 수준 차단 (`vizkit/license_guard.py`)**:
   - **Hunyuan3D / HunyuanImage**: 대한민국 지역 제외 라이선스 → 차단
   - **BRIA RMBG-2.0 / FLUX.1 [dev] / Depth Anything V2 Base·Large·Giant**: 비상업(NC) → 차단
   - **Stable Diffusion 3.x / SF3D / SV3D**: 매출 기준 제한 라이선스 → 차단
3. **사용자 이미지 사내 격리**: `inputs/`의 사용자 이미지는 어떤 경우에도 외부 API나 웹 검색으로 업로드되지 않으며, 처리 시 EXIF·위치정보를 자동 제거합니다. 실존 인물 얼굴 변형(딥페이크·성형) 요청은 차단됩니다.
4. **감사 추적(`manifest.json`)**: 모든 산출물 폴더(`outputs/<YYYYMMDD>/`)에 사용 렌더러·테마·출처·라이선스·출처 문구(`attribution_text`)·QA 결과가 자동 기록됩니다.

---

## 4. 스킬별 사용 예시 및 실제 결과물

아래 예시는 **2026-12-09 기준 실제 `vizkit` 엔진으로 렌더링한 결과물**입니다.

### 시나리오 1. 주간 컴플라이언스 보고서 패키지 (5종 PNG + 편집 가능 PPTX)
- **사용 스킬**: `report-visuals` (라우터) → `report-infographic`, `report-table`, `report-schedule`, `report-pptx`
- **OpenCode 자연어 요청 예시**:
  > *"이번 주 컴플라이언스 주간 보고서 패키지 만들어줘. 점검 이행률 94.2%, 고위험 이슈 2건, 준법교육 88.5%, 신규 규제 5건이고, 점검 현황표·이슈 목록·차주 일정·규제 동향까지 편집 가능한 PPT랑 컨플루언스용 이미지로 한 번에 뽑아줘."*
- **실행 명령**:
  ```powershell
  uv run python -m vizkit weekly --spec .opencode\skills\report-visuals\references\examples\weekly_compliance.json
  ```
- **산출물**:
  - **PowerPoint 편집 가능 네이티브 덱**: [weekly_report_editable.pptx](examples/weekly_report_editable.pptx)
    *(총 6슬라이드, 이미지 0개 — 모든 KPI 카드·표·간트 막대·타임라인을 PowerPoint에서 직접 클릭해 수정 가능)*
  - **Confluence 첨부용 PNG 4종 미리보기**:

#### ① 금주 핵심 지표 요약 KPI 카드
![주간 보고서 KPI 카드](examples/01_kpi_cards.png)

#### ② 금주 컴플라이언스 점검 현황표 (RAG 상태 배지 자동 적용)
![컴플라이언스 점검 현황표](examples/02_table_compliance.png)

#### ③ 차주 주요 점검·보고 간트 일정 (ISO 주차·오늘 기준선·지연 자동 강조·한국 공휴일)
![차주 일정 간트 차트](examples/03_schedule_gantt.png)

#### ④ 주요 법령·규제 동향 타임라인
![규제 동향 타임라인](examples/04_schedule_timeline.png)

---

### 시나리오 2. 수치 추이 및 5×5 리스크 매트릭스 차트 (`report-chart`)
- **OpenCode 자연어 요청 예시**:
  > *"하반기 월별 컴플라이언스 정기점검 이행률을 막대 그래프로 그려주고, 90% 사내 기준선을 빨간 점선으로 넣어줘. 그리고 발생 가능성×영향도 5×5 리스크 매트릭스 히트맵도 만들어줘."*
- **실행 명령**:
  ```powershell
  uv run python -m vizkit chart --spec .opencode\skills\report-chart\references\examples\monthly_bar.json --editable
  uv run python -m vizkit chart --spec .opencode\skills\report-chart\references\examples\risk_heatmap.json --editable
  ```
- **실제 결과물**:

![월별 정기점검 이행률 막대 차트](examples/05_chart_monthly_bar.png)

![5x5 리스크 매트릭스 히트맵](examples/06_chart_risk_heatmap.png)

---

### 시나리오 3. 승인 결재·내부통제 프로세스 다이어그램 (`report-diagram`)
- **OpenCode 자연어 요청 예시**:
  > *"기안 부서 → 실무 검토 → 법규 적합성 판단 → 팀장 승인 → 준법감시인 결재 → 이행으로 이어지는 승인 결재 흐름도 그려줘. 보완 필요하면 기안 부서로 되돌아가게 해줘."*
- **실행 명령**:
  ```powershell
  uv run python -m vizkit diagram --spec .opencode\skills\report-diagram\references\examples\approval_flow.json
  ```
  *(오프라인 번들 `mermaid.min.js` + Playwright로 인터넷 없이 자동 렌더링)*
- **실제 결과물**:

![컴플라이언스 승인 결재 흐름도](examples/07_diagram_approval_flow.png)

---

### 시나리오 4. 개선 전/후(Before & After) 인포그래픽 (`report-infographic`)
- **OpenCode 자연어 요청 예시**:
  > *"수탁사 보안점검 프로세스를 수기 점검(평균 14일)에서 포털 자동화(평균 4일)로 개선한 Before/After 비교 인포그래픽 만들어줘."*
- **실행 명령**:
  ```powershell
  uv run python -m vizkit infographic --spec .opencode\skills\report-infographic\references\examples\comparison.json --editable
  ```
- **실제 결과물**:

![수탁사 보안점검 개선 전후 비교 인포그래픽](examples/08_infographic_comparison.png)

---

### 시나리오 5. 사용자 스크린샷 민감정보 마스킹·주석·노트북 목업 (`report-image-input`)
- **OpenCode 자연어 요청 예시**:
  > *"inputs/portal_screen.png 증빙 화면에서 연락처 열을 블러로 가리고, 퇴직자 DB 권한 미회수 항목에 빨간 박스와 화살표, 1번 콜아웃을 달아줘. 그다음 보고서 표지에 넣을 노트북 목업으로도 만들어줘."*
- **실행 명령**:
  ```powershell
  uv run python -m vizkit img inspect inputs\portal_screen.png
  uv run python -m vizkit img redact inputs\portal_screen.png --boxes "[[280,210,185,250]]" --style blur
  uv run python -m vizkit img annotate outputs\...\redacted_portal_screen_001.png --spec annotations.json
  uv run python -m vizkit img mockup outputs\...\annotated_portal_screen_001.png --device laptop --title "사내 접근권한 점검 증빙 화면"
  ```
- **실제 결과물**:

#### ① 연락처 블러 마스킹 + 강조 박스·화살표·번호 콜아웃 적용
![민감정보 마스킹 및 주석 적용 화면](examples/09_user_img_redact_annotate.png)

#### ② 보고서용 노트북 디바이스 목업 합성
![노트북 목업 합성 화면](examples/10_user_img_laptop_mockup.png)

---

### 시나리오 6. Blender 3D 아이콘 및 사용자 로고 3D 입체화 (`report-3d-blender` + `report-image-input`)
- **OpenCode 자연어 요청 예시**:
  > *"보고서 표지용 아이소메트릭 3D 보안 방패 아이콘을 투명 배경 PNG로 뽑아주고, 내가 준 회사 로고 이미지(inputs/company_logo.png)도 SVG로 변환해서 3D 입체 로고로 렌더링해줘."*
- **실행 명령**:
  ```powershell
  # 기본 3D 아이콘 템플릿 (shield / lock / document / scale / server / kpi_bars_3d 등 8종)
  uv run python -m vizkit blender render --spec .opencode\skills\report-3d-blender\references\examples\iso_shield.json

  # 사용자 로고 PNG -> SVG 벡터화 -> Blender 3D 입체 돌출 (GPU 불필요)
  uv run python -m vizkit img to3d inputs\company_logo.png --mode svg_extrude
  ```
- **실제 결과물** *(투명 배경 PNG — PPT 표지 배경 위에 바로 올려 사용)*:

| 아이소메트릭 3D 보안 방패 아이콘 | 사용자 로고 PNG → SVG → 3D 입체 돌출 |
| :---: | :---: |
| ![Blender 3D 보안 방패 아이콘](examples/11_blender_3d_shield.png) | ![Blender 3D 사용자 로고 돌출](examples/12_blender_3d_logo_extrude.png) |

---

### 시나리오 7. 사내 이미지 라이브러리 검색 & 로컬 AI 이미지 (`report-image-search`, `report-ai-image`)
- **이미지 소스 자동 우선순위**: ① 사용자 제공 이미지 → ② 사내 라이브러리(`library/`) → ③ 웹 검색(인터넷 허용 시) → ④ 로컬 AI 생성(GPU 12GB+ 시) → ⑤ 아이콘 인포그래픽(항상 가능)
- **사내 이미지 라이브러리 활용 (폐쇄망 권장)**:
  ```powershell
  # 1. 회사가 구매/승인한 이미지를 library/ 폴더에 배치 (+ 선택적 .yaml 태그 파일)
  # 2. 오프라인 색인 및 검색 -> 썸네일 콘택트시트 PNG 생성
  uv run python -m vizkit library index
  uv run python -m vizkit library search --query "보안" --n 12
  uv run python -m vizkit library fetch --id 1
  ```
- **로컬 AI 이미지 생성 (GPU 서버·워크스테이션 환경)**:
  ```powershell
  # 텍스트는 AI 이미지 안에 그리지 않고 후처리 한글 오버레이(Pretendard)로 합성
  uv run python -m vizkit aiimg generate --spec .opencode\skills\report-ai-image\references\examples\cover_bg.json
  ```

---

## 5. 사내 도입 전 시험(QA) 체크리스트 및 FAQ

### 5.1 설치 직후 5분 점검
1. `uv run python -m vizkit doctor --no-network` 실행 → `ok: true`, 한글 폰트 감지, 사용 가능한 기능 목록 확인
2. `uv run pytest -v` 실행 → 전체 단위·라이선스 가드·렌더러 테스트 통과 확인
3. `uv run python -m vizkit weekly --spec .opencode\skills\report-visuals\references\examples\weekly_compliance.json` 실행 → 생성된 `.pptx`를 PowerPoint로 열어 텍스트·표·간트 막대가 직접 수정되는지 확인

### 5.2 사내 오픈소스 LLM 품질 평가
OpenCode에 사내 오픈소스 LLM을 연결한 뒤 [tests/e2e_prompts.yaml](../tests/e2e_prompts.yaml)의 대표 프롬프트 20개를 순서대로 입력하여 아래 기준을 확인합니다.
- **목표 기준**: 올바른 스킬 선택률 **90% 이상**, 1회 내 정상 렌더링 성공률 **80% 이상**
- 만약 LLM이 JSON 스키마 필드를 자주 틀리면, OpenCode 시스템 프롬프트에 *"명세 작성 전 반드시 `uv run python -m vizkit schema <유형>`을 조회할 것"*을 강조합니다.

### 5.3 자주 묻는 질문 (FAQ)
- **Q. PowerPoint에서 열었는데 편집이 안 되는 슬라이드가 있나요?**
  - 표·차트·KPI 인포그래픽·간트/타임라인/캘린더/로드맵은 `native_*` 레이아웃(및 `vizkit weekly` 기본값, `--editable`)을 사용하면 **100% 네이티브 편집 가능**합니다. 다이어그램(Mermaid), Blender 3D, 스크린샷 목업처럼 그래픽 자체인 항목만 고해상도 PNG로 들어갑니다.
- **Q. 회사 PC에 GPU나 Blender가 없는데 쓸 수 있나요?**
  - 네. 표·차트·일정·다이어그램·인포그래픽·사용자 이미지 정리/마스킹/주석/목업/SVG 벡터화·사내 라이브러리·편집 가능 PPTX는 **CPU만으로 100% 동작**합니다.
- **Q. 사내 방화벽 때문에 외부 이미지 검색이 막힙니다.**
  - 정상입니다. `vizkit doctor`가 접속 불가 상태를 자동 감지해 웹 검색 단계를 건너뛰며, `library/` 사내 이미지 폴더 또는 번들 아이콘 인포그래픽으로 자동 대체합니다.
- **Q. `Pretendard` 폰트가 설치되지 않은 다른 직원 PC에서 PPTX를 열면 깨지나요?**
  - 한글이 깨지지 않고 Windows 기본 `맑은 고딕`으로 자연스럽게 대체됩니다. 사내 공통 배포 시 Pretendard TTF/OTF(SIL OFL-1.1, 무료 상업용)를 함께 배포하면 PNG와 PPTX의 글꼴이 완전히 일치합니다.
