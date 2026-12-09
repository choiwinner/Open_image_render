# 보고서용 비주얼 생성 스킬 팩 — 구현 계획서

> 대상 구현자: **neon** (구현 담당 AI) / 실행 환경: **opencode + 사내 오픈소스 LLM**
> 작업 경로: `c:\python\Open_image_render` (현재 빈 git 저장소)

> [!NOTE]
> **개정 이력 (v2)**
> - 이미지 검색: 사내 인터넷 가능 여부가 불확실 → **기본 비활성 + 자동 감지되는 선택 기능**으로 격하, 오프라인 대안(사내 이미지 라이브러리 + 로컬 의미 검색) 추가
> - **사용자 제공 이미지 활용** 신규 스킬 `report-image-input` 추가 (정리·마스킹·편집·표 추출·벡터화·3D 모델링·목업 합성)
> - 이미지 소스 우선순위(사용자 이미지 → 사내 라이브러리 → 웹 검색 → AI 생성 → 아이콘) 정의

---

## 0. 목표와 설계 원칙

**목표**: PPT 슬라이드·컴플라이언스 주간 보고서에 붙일 **표, 차트, 일정(간트/타임라인), 다이어그램, 인포그래픽, AI 생성 이미지, 3D 일러스트, 웹 검색 이미지**를 사내 에이전트가 자연어 요청만으로 만들어 내게 하는 opencode 스킬 묶음.

| 원칙 | 내용 | 이유 |
|---|---|---|
| **LLM은 "명세(JSON)"만 쓴다** | LLM은 정해진 JSON 스키마를 채우고, 실제 렌더링은 결정적(deterministic) Python 스크립트가 수행 | 사내 오픈소스 LLM은 툴 호출/긴 코드 생성이 불안정할 수 있음. 스키마 기반이면 품질이 일정함 |
| **CLI 단일 진입점** | 모든 기능은 `uv run python -m vizkit <명령> --spec spec.json` 형태 | 워크플로 API가 없으므로 opencode의 bash 툴만으로 구동 가능해야 함 |
| **상업 이용 가능 라이선스만** | 모델·라이브러리·폰트·아이콘·이미지 모두 상업 이용 가능한 것만 사용, 출처를 매니페스트에 자동 기록 | 사내 문서 배포 리스크 제거 |
| **점진적 공개** | `SKILL.md`는 짧게, 세부 스키마·예시는 `references/`로 분리 | 오픈소스 LLM의 컨텍스트 절약 |
| **선택적 기능의 우아한 실패** | GPU·Blender·인터넷이 없으면 해당 기능만 비활성화하고 대안을 안내 | 사내 환경 편차 대응 |
| **한글 우선** | 모든 렌더러에 한글 폰트(Pretendard/Noto Sans KR) 강제, AI 이미지에는 글자를 그리지 않고 후처리로 한글 오버레이 | 오픈 모델의 한글 텍스트 렌더링 품질 불량 |

---

## 1. 전체 아키텍처

```mermaid
flowchart TD
    U["사용자 요청 (자연어)"] --> R["report-visuals 라우터 스킬"]
    R -->|유형 판단| S1["report-table"]
    R --> S2["report-chart"]
    R --> S3["report-schedule"]
    R --> S4["report-diagram"]
    R --> S5["report-infographic"]
    R --> S6["report-ai-image"]
    R --> S7["report-3d-blender"]
    R --> S8["report-image-search (선택)"]
    R --> S9["report-image-input (사용자 이미지)"]
    UI["사용자 제공 이미지 inputs/"] --> S9
    S9 -->|"누끼·SVG·.glb"| S7
    S9 -->|"정리된 이미지"| S5
    S9 -->|"추출한 표 데이터"| S1
    S1 & S2 & S3 & S4 & S5 & S6 & S7 & S8 & S9 --> CORE["vizkit 공통 엔진 (Python CLI)"]
    CORE --> TH["테마/폰트/아이콘"]
    CORE --> QA["QA: OCR·VLM 자가검수"]
    CORE --> OUT["outputs/ PNG·SVG·PPTX + manifest.json"]
    OUT --> P["report-pptx 조립 스킬 (선택)"]
```

- **스킬 계층(Markdown)**: opencode가 읽는 지시서. "언제 쓰는지 / 어떤 JSON을 쓰는지 / 어떤 명령을 실행하는지"만 기술.
- **엔진 계층(Python 패키지 `vizkit`)**: 실제 렌더링. 스킬과 분리해 단위 테스트 가능하게.
- **외부 리소스 계층**: Blender MCP, 로컬 이미지 생성 모델, 이미지 검색 API — 모두 선택 사항.

---

## 2. 저장소 구조 (neon이 생성할 최종 형태)

```text
Open_image_render/
├── pyproject.toml                 # uv 프로젝트, .venv 사용
├── opencode.json                  # MCP(blender) 등록 예시
├── .opencode/
│   └── skills/
│       ├── report-visuals/        # 라우터 (진입점)
│       │   ├── SKILL.md
│       │   └── references/decision-guide.md
│       ├── report-table/
│       │   ├── SKILL.md
│       │   └── references/{schema.md, examples/*.json}
│       ├── report-chart/
│       ├── report-schedule/
│       ├── report-diagram/
│       ├── report-infographic/
│       ├── report-ai-image/
│       ├── report-3d-blender/
│       ├── report-image-search/   # 선택 기능 (인터넷/사내 라이브러리)
│       ├── report-image-input/    # 사용자 제공 이미지 활용 (신규)
│       └── report-pptx/
├── vizkit/                        # 공통 엔진
│   ├── __main__.py                # CLI (typer)
│   ├── config.py                  # 환경 감지(GPU/Blender/인터넷) + settings.yaml 로드
│   ├── theme/                     # 테마 토큰, 폰트, 아이콘
│   │   ├── themes/{corporate.yaml, compliance.yaml, dark.yaml}
│   │   ├── fonts/                 # Pretendard, Noto Sans KR (OFL)
│   │   └── icons/                 # Lucide/Tabler SVG (ISC/MIT)
│   ├── schemas/                   # pydantic 모델 → JSON Schema 자동 출력
│   ├── renderers/
│   │   ├── html_render.py         # Jinja2 + Playwright 스크린샷 (표/인포그래픽 핵심)
│   │   ├── table.py
│   │   ├── chart.py               # matplotlib + koreanize-matplotlib / plotly+kaleido
│   │   ├── schedule.py            # 간트·타임라인·월간 캘린더
│   │   ├── diagram.py             # mermaid-cli / graphviz / d2
│   │   ├── ai_image.py            # diffusers 로컬 추론 or ComfyUI 서버 호출
│   │   ├── postprocess.py         # 배경제거·업스케일·한글 오버레이·리사이즈
│   │   ├── blender_scripts/       # Blender MCP로 보낼 bpy 스크립트 템플릿
│   │   ├── image_search.py        # Openverse / Wikimedia Commons (선택)
│   │   ├── library_search.py      # 사내 이미지 라이브러리 로컬 검색 (SigLIP 임베딩)
│   │   └── image_input/           # 사용자 이미지 파이프라인 (신규)
│   │       ├── inspect.py         # 메타정보·EXIF·OCR·캡션
│   │       ├── clean.py           # 크롭·리사이즈·배경제거·업스케일·EXIF 제거
│   │       ├── redact.py          # 개인정보/기밀 마스킹
│   │       ├── annotate.py        # 화살표·박스·번호 콜아웃
│   │       ├── edit.py            # Qwen-Image-Edit 지시 편집
│   │       ├── extract.py         # 표/텍스트/색상 팔레트 추출
│   │       ├── vectorize.py       # 로고·아이콘 → SVG (vtracer)
│   │       └── to3d.py            # TRELLIS 이미지→3D, 깊이 기반 부조
│   ├── templates/                 # Jinja2 HTML 템플릿 (표, KPI 카드, 주간보고 섹션)
│   ├── pptx_builder.py            # python-pptx 조립/네이티브 표·차트
│   ├── qa.py                      # OCR 검증, 오버플로 검사, VLM 검수(선택)
│   └── manifest.py                # 산출물·출처·라이선스 기록
├── settings.example.yaml          # 모델 경로, API 키, 프록시, 기능 on/off
├── inputs/                        # 사용자 제공 이미지 투입 폴더 (gitignore)
├── library/                       # 사내 승인 이미지 라이브러리 (선택, gitignore)
├── outputs/                       # 산출물 (gitignore)
└── tests/
```

> [!NOTE]
> opencode는 `.opencode/skills/<name>/SKILL.md`(프로젝트) 및 `~/.config/opencode/skills/`(전역)를 탐색합니다. `name`은 소문자·하이픈만 허용(`^[a-z0-9]+(-[a-z0-9]+)*$`), `description`에 트리거 키워드를 풍부하게 넣어야 자동 로딩됩니다. 배포 시에는 전역 경로에 복사하는 설치 스크립트(`scripts/install_skills.ps1`, `.sh`)도 제공.

---

## 3. 오픈소스 구성요소 선정 (상업 이용 가능)

> [!IMPORTANT]
> 아래 라이선스는 계획 시점 기준입니다. neon은 구현 시 각 모델 카드/저장소의 LICENSE를 **재확인**하고 `docs/LICENSES.md`에 버전·URL·확인일을 기록해야 합니다.

### 3.1 렌더링 / 문서

| 용도 | 구성요소 | 라이선스 | 비고 |
|---|---|---|---|
| HTML→PNG/PDF | Playwright (Chromium) | Apache-2.0 | 표·인포그래픽의 주 렌더러 |
| 템플릿 | Jinja2 | BSD-3 | |
| 차트 | matplotlib + **koreanize-matplotlib** | PSF 계열 / MIT | **seaborn 스타일 사용 금지** (사용자 규칙) |
| 차트(대안) | plotly + kaleido | MIT | 정적 PNG/SVG 출력 |
| 표(대안) | great_tables | MIT | |
| 다이어그램 | mermaid-cli (`mmdc`) | MIT | 플로우·시퀀스·간트·조직도 |
| 다이어그램 | Graphviz / D2 | EPL-1.0 / MPL-2.0 | 복잡한 관계도용 (출력물은 제약 없음) |
| PPT | python-pptx | MIT | 네이티브 표/차트(편집 가능) 삽입 |
| 이미지 처리 | Pillow, OpenCV | HPND / Apache-2.0 | |
| 폰트 | Pretendard, Noto Sans KR | SIL OFL-1.1 | 저장소에 번들 |
| 아이콘 | Lucide, Tabler Icons, Material Symbols | ISC / MIT / Apache-2.0 | 오프라인 번들 |

### 3.2 AI 모델 (로컬 추론)

| 용도 | 1순위 | 대안 | 라이선스 | 최소 VRAM(대략) |
|---|---|---|---|---|
| 텍스트→이미지 | **Z-Image-Turbo** (6B, 빠름) | **FLUX.1 [schnell]** | Apache-2.0 / Apache-2.0 | 12~16GB / 16~24GB(fp8 시 감소) |
| 텍스트 포함 이미지/편집 | **Qwen-Image / Qwen-Image-Edit** | — | Apache-2.0 | 24GB+ (양자화 시 감소) |
| 저사양 대안 | SDXL base | — | CreativeML OpenRAIL++-M (사용 제한 조항 준수 시 상업 가능) | 8GB |
| 배경 제거 | **BiRefNet** | rembg(u2net) | MIT / MIT·Apache-2.0 | CPU 가능 |
| 업스케일 | **Real-ESRGAN** | — | BSD-3 | CPU 가능(느림) |
| 이미지→3D | **TRELLIS** / TRELLIS.2 (Microsoft) | — | MIT (구현 시 재확인) | 16GB+ |
| 지시 기반 이미지 편집 | **Qwen-Image-Edit** | — | Apache-2.0 | 24GB+ (양자화 시 감소) |
| 객체 선택/분할 | **SAM 2** (Meta) | — | Apache-2.0 | CPU 가능(느림) / 8GB |
| 깊이 추정(부조·패럴랙스) | **Depth Anything V2 Small** | — | Apache-2.0 | CPU 가능 |
| 표 구조 인식 | **PaddleOCR PP-Structure** | — | Apache-2.0 | CPU 가능 |
| 래스터→벡터 | **vtracer** | — | MIT | CPU |
| 이미지 의미 검색(사내 라이브러리) | **SigLIP** (Google) | — | Apache-2.0 | CPU 가능 |
| OCR 검수 | **PaddleOCR** (한국어) | — | Apache-2.0 | CPU 가능 |
| VLM 자가검수(선택) | **Qwen2.5-VL-7B** 또는 Qwen3-VL 계열 Apache 버전 | — | Apache-2.0 | 16GB |

> [!WARNING]
> **사용 금지 목록** (상업 불가 또는 지역 제한) — 코드·문서에 명시하고 `config.py`에서 차단:
> - **Hunyuan3D / HunyuanImage 계열**: Tencent 라이선스가 **대한민국·EU·UK를 적용 지역에서 제외** → 국내 사용 불가
> - **RMBG-2.0 (BRIA)**: CC BY-NC 4.0 (비상업)
> - **FLUX.1 [dev]/Kontext [dev]**: 비상업 라이선스
> - **Stable Diffusion 3.x / Stable Fast 3D / SV3D**: Stability Community License(매출 기준 제한) → 회사 규모에 따라 불가, 기본 제외
> - Qwen2.5-VL **3B·72B**: Apache가 아닌 별도 라이선스 → 7B만 사용
> - **Depth Anything V2 Base/Large/Giant**: CC BY-NC 4.0 → **Small만 사용**
> - potrace: GPL → 번들하지 않고 vtracer(MIT) 사용

### 3.3 Blender

| 구성요소 | 라이선스 | 역할 |
|---|---|---|
| Blender 4.x | GPL (산출 이미지는 사용자 소유, 제약 없음) | 3D 아이콘, 아이소메트릭 일러스트, 제품/장비 목업 렌더 |
| **blender-mcp** (ahujasid) | MIT | opencode ↔ Blender 연결 (MCP) |
| Poly Haven 에셋 | CC0 | HDRI·텍스처·모델 (사전 다운로드해 사내 캐시) |

> blender-mcp의 Hyper3D Rodin·Sketchfab 연동은 외부 상용 서비스/개별 라이선스이므로 **기본 비활성화**. 3D 생성은 로컬 TRELLIS로 대체.

### 3.4 이미지 검색 (선택 기능 — 사내 인터넷 가능 여부 미확정)

> [!IMPORTANT]
> 이미지 검색은 **필수 기능이 아님**. 기본값 `search.enabled: auto` → `vizkit doctor`가 아래 엔드포인트에 3초 타임아웃으로 접속 시험 후 가능한 소스만 활성화. 모두 실패하면 스킬은 웹 검색 단계를 건너뛰고 **사내 라이브러리 → AI 생성 → 아이콘 인포그래픽** 순으로 자동 대체. 프록시(`HTTPS_PROXY`)·사내 허용목록 등록이 필요하면 doctor가 필요한 도메인 목록(`api.openverse.org`, `commons.wikimedia.org`, `upload.wikimedia.org` 등)을 출력해 IT 부서에 요청할 수 있게 함.

**오프라인 대안: 사내 이미지 라이브러리 (`library/`)**
- 회사가 구매/승인한 이미지·과거 보고서 이미지를 폴더에 넣으면 `vizkit library index`가 SigLIP 임베딩 + 파일명/태그(`*.yaml` 사이드카)를 색인.
- 한국어 질의는 LLM이 영문 키워드로 변환 후 의미 검색 → 콘택트시트로 후보 제시.
- 사이드카에 `license`, `owner`, `allowed_use` 기록 → manifest에 자동 반영.

**온라인 소스 (허용 시)**

| 소스 | 라이선스 필터 | 비고 |
|---|---|---|
| **Openverse API** | `license_type=commercial,modification` | 키 없이 사용 가능(레이트 제한), CC 계열 메타데이터 제공 |
| **Wikimedia Commons API** | CC0/CC BY/CC BY-SA/PD만 허용 | 저작자 표시 의무 기록 |
| Pexels / Pixabay API | 각 사이트 라이선스(상업 가능, 표시 불필요) | API 키 필요 → settings에서 선택 |

- 결과는 **썸네일 미리보기 → 사용자 선택 → 원본 다운로드** 순서.
- `manifest.json`에 `source_url, author, license, license_url, attribution_text` 자동 기록. CC BY 계열이면 슬라이드 하단에 넣을 **출처 문구 자동 생성**.

> [!CAUTION]
> 사내 기밀 보호: 검색어에 고객명·사건명·내부 코드명이 들어가지 않도록 `image_search.py`에 **검색어 정제 단계**(금칙어 목록 `settings.yaml: blocked_terms` + LLM에게 "일반 개념어로 변환" 지시)를 둡니다. 로고·인물 사진(초상권)·상표는 기본 필터링.

---

## 4. 스킬별 상세 명세

모든 스킬의 `SKILL.md` 공통 골격:

```markdown
---
name: report-table
description: 보고서/PPT용 표 이미지를 만든다. 표, 테이블, 현황표, 점검표, 이슈 목록, RAG 상태표, 체크리스트, 비교표 요청 시 사용. table, status table, compliance checklist.
compatibility: opencode
license: MIT
---
## 언제 사용하나
## 절차 (1~5단계, 짧게)
## JSON 명세 (최소 예시 1개, 전체 스키마는 references/schema.md)
## 실행 명령
## 결과 확인 및 사용자 보고 형식
## 하지 말 것
```

> [!TIP]
> 오픈소스 LLM 대응: `description`에 **한/영 트리거 키워드**를 모두 넣고, 본문은 200줄 이내, 명령은 복사해 쓸 수 있는 완성형으로 제시. "스키마 전체를 외우지 말고 `uv run python -m vizkit schema table`로 확인하라"는 지시를 넣어 스키마를 런타임 조회하게 함.

### 4.1 `report-visuals` (라우터)
- 요청을 분석해 아래 결정표로 하위 스킬을 고른다.

| 요청 신호 | 하위 스킬 |
|---|---|
| 행/열 데이터, 현황, 체크리스트 | report-table |
| 추이, 비율, 비교 수치 | report-chart |
| 일정, 마일스톤, 기한, 주간 계획 | report-schedule |
| 절차, 흐름, 조직, 관계, 승인 프로세스 | report-diagram |
| KPI 요약, 핵심 메시지, 아이콘+문구 | report-infographic |
| 분위기/개념 이미지, 표지 배경 | 이미지 소스 우선순위(아래) 적용 |
| 사용자가 이미지/스크린샷/사진/로고를 첨부·경로 제시 | **report-image-input** |
| 입체감 있는 아이콘·장비·건물 일러스트 | report-3d-blender |
| 여러 산출물을 슬라이드로 | report-pptx |

- **이미지 소스 우선순위**: ① 사용자 제공 이미지 → ② 사내 라이브러리 → ③ 웹 검색(가능할 때만) → ④ AI 생성(GPU 있을 때) → ⑤ 아이콘 기반 인포그래픽(항상 가능). 라우터는 doctor 결과를 보고 불가능한 단계를 건너뜀.
- 환경 점검 명령: `uv run python -m vizkit doctor` → GPU/Blender/인터넷/폰트 가용성 출력, 불가 기능은 대안 안내.
- **"주간 컴플라이언스 보고서 패키지" 프리셋**: 한 번에 ① 이번 주 요약 KPI 카드 ② 점검 현황표(RAG) ③ 이슈/조치 목록 ④ 차주 일정 간트 ⑤ 규제 동향 타임라인을 생성.

### 4.2 `report-table`
- 렌더러: Jinja2 HTML + Playwright (기본), `--editable` 시 python-pptx 네이티브 표.
- 기능: 헤더 병합, 열 정렬/너비, 숫자 서식(천단위, %), **조건부 서식**(RAG 신호등 🔴🟡🟢 → 색 배지로 렌더), 줄무늬, 각주, 긴 표 자동 분할(페이지당 N행).
- 입력: JSON / CSV / XLSX 경로 모두 허용.
- 프리셋: `compliance_status`(항목·담당·기한·상태·비고), `issue_tracker`, `risk_register`, `checklist`.

### 4.3 `report-chart`
- 렌더러: matplotlib + `koreanize-matplotlib` (seaborn 스타일 금지), 옵션으로 plotly+kaleido.
- 유형: bar/stacked bar/line/pie·donut/KPI 스파크라인/히트맵(리스크 매트릭스 5×5)/워터폴.
- 테마 토큰에서 색상·폰트 크기 주입, 16:9 슬라이드 기준 크기 프리셋(`full`, `half`, `third`).
- `--editable`: python-pptx 네이티브 차트(PPT에서 데이터 편집 가능).

### 4.4 `report-schedule`
- 유형: **간트**(작업·담당·시작·종료·진척률·마일스톤·의존), **타임라인**(규제 시행일 등 이벤트), **월간/주간 캘린더**, **로드맵(분기 스윔레인)**.
- 렌더러: 간트/로드맵은 HTML+CSS Grid 템플릿(가장 미려), 대안으로 matplotlib `broken_barh`, mermaid gantt.
- 기능: 오늘 기준선, 지연 작업 강조, 한국 공휴일 음영(`holidays` 패키지, MIT), 주차 표기(ISO 주).

### 4.5 `report-diagram`
- 엔진 선택 규칙: 일반 흐름/시퀀스 → mermaid, 복잡한 그래프/조직도 → graphviz 또는 D2.
- LLM은 **mermaid/D2 텍스트를 직접 작성**(LLM이 잘하는 형식) → `vizkit diagram --engine mermaid --src flow.mmd`.
- 자동 처리: 한글 폰트 주입(mermaid config `fontFamily`), 테마 색 적용, 문법 오류 시 에러 메시지를 그대로 반환해 LLM이 최대 3회 수정하도록 SKILL.md에 지시.
- 프리셋: 승인 결재 흐름, 내부통제 프로세스, 보고 체계 조직도, RACI.

### 4.6 `report-infographic`
- HTML 템플릿 기반 레이아웃: KPI 카드 그리드, 아이콘+숫자+설명 3/4단, 단계(스텝) 화살표, 비교(Before/After), 핵심 메시지 배너, 체크 포인트 리스트.
- 아이콘은 번들 SVG에서 키워드 검색(`vizkit icons search "보안"` → 한/영 동의어 사전 `icons/aliases.yaml`).
- 출력: PNG(2x/3x), SVG, 투명 배경 옵션.

### 4.7 `report-ai-image`
- 백엔드 2종(설정으로 선택):
  1. **diffusers 직접 추론** (`vizkit aiimg generate`) — 단순, 서버 불필요
  2. **ComfyUI 로컬 서버 호출** — 사내에 GPU 서버가 있을 때. 워크플로 JSON을 `assets/comfy_workflows/`에 저장해 HTTP로 큐 등록
- 프롬프트 처리: 한국어 요청 → LLM이 영문 프롬프트로 변환, **스타일 프리셋**(flat corporate illustration, isometric, minimal line art, photo-realistic office 등)과 **네거티브 규칙**(텍스트·로고·실존 인물 금지) 자동 결합.
- **글자는 이미지에 그리지 않음** → `postprocess.overlay_text()`로 Pretendard 한글을 합성.
- 후처리 파이프: 생성(4장 후보) → 사용자/VLM 선택 → BiRefNet 배경제거(선택) → Real-ESRGAN 업스케일(선택) → 슬라이드 비율 크롭.
- 재현성: seed·모델·프롬프트를 manifest에 기록.

### 4.8 `report-3d-blender`
- 연결: `opencode.json`에 blender-mcp 등록(예시는 §6). Blender에서 애드온 실행 필요.
- LLM이 bpy 코드를 처음부터 쓰지 않도록 **검증된 스크립트 템플릿**을 제공하고 파라미터만 채우게 함:
  - `iso_icon.py`: 기본 도형/텍스트 3D 아이콘(방패=보안, 문서, 저울=법규, 자물쇠 등) 아이소메트릭 렌더
  - `kpi_bars_3d.py`: 3D 막대 그래프 표지용
  - `product_mockup.py`: 가져온 모델(.glb) + 스튜디오 조명 + 투명 배경 렌더
  - `scene_lighting.py`: 3점 조명/HDRI(Poly Haven 캐시) 프리셋
- 렌더 설정: EEVEE 기본(빠름), 고품질 시 Cycles, `film_transparent=True`, 1920×1080 또는 정사각.
- 이미지→3D: AI 이미지 → TRELLIS로 .glb 생성 → Blender 임포트 → 렌더 (GPU 있을 때만).
- **MCP 미사용 대안**: `blender -b -P script.py -- --args` 헤드리스 실행 모드도 지원(MCP 연결 불가 환경 대비).
- **사용자 이미지 연계 템플릿 (신규)**:
  - `svg_extrude.py`: report-image-input의 SVG → 입체 로고/아이콘
  - `glb_showcase.py`: TRELLIS .glb 또는 사용자가 준 .glb/.obj/.fbx → 자동 스케일·중심 정렬·스튜디오 조명·턴테이블
  - `depth_relief.py`: 이미지+깊이맵 → 변위 평면 부조
  - `screen_mockup.py`: 스크린샷을 모니터/노트북 화면 텍스처로 매핑

### 4.9 `report-image-search` (선택)
- 활성 조건: doctor가 온라인 소스 또는 `library/` 색인 존재를 확인한 경우에만 SKILL.md가 실행 명령을 안내. 둘 다 없으면 "검색 불가, 대안 경로"를 사용자에게 알리고 라우터로 반환.
- `vizkit search --query "data security concept" --license commercial --n 12` → 썸네일 콘택트시트 PNG 생성 → 사용자에게 번호로 선택 받기 → `vizkit search fetch --id 3`.
- 위 §3.4 출처 기록·검색어 정제·인물/로고 필터 적용.
- 인터넷 차단 환경: 사내 승인 이미지 폴더(`settings.yaml: local_library`)를 태그 기반 검색하는 폴백.

### 4.10 `report-image-input` (사용자 제공 이미지 활용, 신규)

**입력 방법**: 사용자가 `inputs/`에 파일을 넣거나 경로를 알려줌(PNG/JPG/WEBP/HEIC/PDF 페이지/SVG). 사내 LLM이 멀티모달이 아닐 수 있으므로 **첫 단계는 항상 `vizkit img inspect`** → 해상도, 투명도, EXIF, OCR 텍스트, (가능 시) VLM 캡션, 추정 유형(사진/스크린샷/로고/문서/표/손그림)을 JSON으로 반환 → LLM은 이 텍스트를 근거로 다음 작업을 고름.

**작업 메뉴 (유형별 추천을 inspect가 함께 제시)**

| 작업 | 명령 | 사용 모델/도구 | GPU | 활용 예 |
|---|---|---|---|---|
| 정리 | `img clean` | Pillow, BiRefNet, Real-ESRGAN | 불필요 | 슬라이드 비율 크롭, 누끼, 저해상도 업스케일, **EXIF·위치정보 제거** |
| **민감정보 마스킹** | `img redact` | PaddleOCR + 정규식(주민번호·전화·이메일·계좌·사번) + 얼굴 검출(OpenCV YuNet, Apache-2.0) | 불필요 | 시스템 화면·증빙 스크린샷을 보고서에 넣기 전 블러/박스 처리, 마스킹 목록 확인 후 확정 |
| 주석 | `img annotate` | Pillow/HTML 오버레이 | 불필요 | 스크린샷에 빨간 박스·화살표·번호 콜아웃·설명 말풍선 (점검 절차 가이드, 위반 사례 설명) |
| 표/텍스트 추출 | `img extract table` | PP-Structure | 불필요 | 표 사진·캡처 → JSON/CSV → **report-table로 깔끔하게 재렌더** 또는 편집 가능한 PPT 표 |
| 색상 팔레트 | `img extract palette` | k-means (scikit-learn) | 불필요 | 고객/부서 로고에서 색 추출 → 임시 테마 YAML 생성 |
| 벡터화 | `img vectorize` | vtracer | 불필요 | 로고·아이콘·손그림 → SVG (확대해도 선명, Blender 입체화 재료) |
| 객체 선택 | `img segment` | SAM 2 (점/박스 프롬프트) | 권장 | 사진 속 특정 장비·제품만 분리 |
| 지시 편집 | `img edit` | Qwen-Image-Edit | 필요 | "배경을 사무실로", "플랫 일러스트 스타일로", 불필요한 물체 제거 |
| 스타일 변환 | `img restyle` | Z-Image/FLUX img2img | 필요 | 사진을 보고서 톤(플랫/아이소메트릭)으로 통일 |
| 합성/목업 | `img mockup` | HTML 템플릿 또는 Blender | 불필요/선택 | 스크린샷을 노트북·모니터·휴대폰 프레임에 넣기 |
| **3D 모델링** | `img to3d` | 아래 3가지 경로 | 경로별 상이 | §4.8 Blender로 연결 |

**이미지 → 3D 모델링 경로 (GPU 유무로 자동 선택)**

```mermaid
flowchart LR
    A["사용자 이미지"] --> B{"유형"}
    B -->|"로고·아이콘·도형"| C["vtracer SVG"] --> D["Blender 커브 임포트 + 돌출(Extrude)"]
    B -->|"사진 속 단일 물체"| E["BiRefNet/SAM2 누끼"] --> F["TRELLIS 이미지→3D .glb"] --> G["Blender 임포트·재질·조명"]
    B -->|"평면 사진·스크린샷"| H["Depth Anything V2 Small 깊이맵"] --> I["Blender 변위(Displacement) 부조 / 텍스처 평면"]
    D & G & I --> J["투명 PNG 렌더 / 턴테이블 GIF·MP4"]
```

1. **로고 입체화 (GPU 불필요, 품질 안정적 — 1순위)**: SVG → Blender 커브 → 두께·베벨 → 금속/유광 재질 → 아이소메트릭 렌더. 표지·섹션 간지용.
2. **사진 속 물체 3D화 (GPU 16GB+)**: TRELLIS로 .glb 생성 → 회전 렌더, 다른 3D 아이콘과 한 장면 구성. 단일 물체·정면·깨끗한 배경일 때만 품질 보장 → inspect가 적합도 경고.
3. **2.5D 부조/패럴랙스 (CPU 가능)**: 깊이맵으로 입체감 있는 카드·간단한 카메라 이동 영상.
4. **텍스처 활용 (항상 가능)**: 사용자 이미지를 3D 모니터·현수막·문서 오브젝트의 텍스처로 매핑.

**보안·권리 규칙 (SKILL.md에 명시)**
- 사용자 이미지는 **외부 전송 금지**(웹 검색·외부 API에 업로드하지 않음), 처리 결과는 로컬 `outputs/`에만 저장.
- 처리 전 권리 확인 문구 1회 표시("사용 권한이 있는 이미지인지 확인"), manifest에 `source: user_provided, owner` 기록.
- 스크린샷·증빙 이미지는 inspect 단계에서 민감정보 패턴이 검출되면 **redact를 먼저 권고**.
- 실존 인물 얼굴을 편집/생성 변형하는 작업은 거부(초상권·딥페이크 위험).

### 4.11 `report-pptx` (조립)
- 산출물을 16:9 슬라이드 레이아웃(제목+이미지, 2단, 4분할)에 배치, 사내 템플릿 `.pptx`를 마스터로 사용 가능.
- 표/차트는 이미지 또는 네이티브(편집 가능) 중 선택, 출처 문구 자동 삽입, 슬라이드 노트에 manifest 요약.

---

## 5. 공통 엔진 사항

### 5.1 테마 토큰 (`theme/themes/compliance.yaml` 예)
```yaml
name: compliance
font: { family: "Pretendard", fallback: ["Noto Sans KR"], base_size: 14 }
colors:
  primary: "#1F3A5F"
  accent: "#2E86AB"
  text: "#222222"
  muted: "#6B7280"
  bg: "#FFFFFF"
  status: { red: "#D64545", amber: "#F2A541", green: "#3BA55C", gray: "#9CA3AF" }
radius: 8
slide_sizes: { full: [1920, 1080], half: [960, 1080], third: [640, 1080] }
```
- 사내 CI 색상으로 교체할 수 있게 `--theme` 옵션 + 사용자 정의 테마 디렉터리 지원.

### 5.2 산출물 규칙
- 경로: `outputs/<YYYYMMDD>/<slug>_<seq>.{png,svg,pptx}` + 동일 폴더 `manifest.json`.
- manifest 항목: `type, spec_path, renderer, theme, created_at, sources[], licenses[], model{name,version,seed}, qa{ocr_ok, overflow_ok, notes}`.
- CLI 표준 출력은 **마지막 줄에 JSON 한 줄**(`{"ok":true,"files":[...],"warnings":[...]}`)로 고정 → LLM이 파싱하기 쉬움.

### 5.3 QA (자가 검수)
1. **스키마 검증**: pydantic 오류를 사람이 읽을 수 있는 한국어 메시지로 반환.
2. **텍스트 오버플로 검사**: HTML 렌더 시 JS로 `scrollWidth > clientWidth` 요소 탐지 → 폰트 축소/줄바꿈 자동 재시도.
3. **OCR 검증**: PaddleOCR로 렌더 결과에서 핵심 텍스트(제목, 수치) 재인식 → 누락·깨짐(□ 두부 문자) 탐지.
4. **VLM 검수(선택)**: 사내 VLM에 "가독성, 겹침, 잘림" 체크리스트 질의.
5. 실패 시 경고를 JSON에 포함하고 SKILL.md에서 "경고가 있으면 사용자에게 알리고 수정 제안" 지시.

### 5.4 환경 설정
- `uv` + `.venv` (사용자 규칙). 무거운 의존성은 extras로 분리:
  - `uv sync` (기본: 표·차트·일정·다이어그램·인포그래픽)
  - `uv sync --extra ai` (torch, diffusers, BiRefNet, Real-ESRGAN)
  - `uv sync --extra ocr` (PaddleOCR)
  - `uv sync --extra search`
- Node 도구(mermaid-cli)는 `npm i -g @mermaid-js/mermaid-cli` 또는 Playwright 내장 Chromium 재사용; D2·Graphviz는 바이너리 경로 설정.
- 폐쇄망 대비: 모델 가중치·폰트·아이콘·Chromium을 **오프라인 번들**로 받는 `scripts/prefetch_assets.py`와 사내 HF 미러 경로(`HF_ENDPOINT`) 지원.

---

## 6. opencode 연동 설정 예

```jsonc
// opencode.json (프로젝트 루트)
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "blender": {
      "type": "local",
      "command": ["uvx", "blender-mcp"],
      "enabled": true
    }
  },
  "permission": {
    "bash": { "uv run python -m vizkit *": "allow" }
  }
}
```
- neon은 opencode 최신 문서로 키 이름(`mcp`, `permission`)을 재확인할 것.
- 사내 LLM 모델 설정(provider, baseURL)은 기존 사내 설정을 그대로 사용하며 이 저장소는 건드리지 않음.

---

## 7. 단계별 구현 로드맵

| 단계 | 범위 | 완료 기준 (Acceptance) |
|---|---|---|
| **P0 기반** | uv 프로젝트, `vizkit` CLI 골격, 테마/폰트, `doctor`, manifest, HTML 렌더러 | `vizkit doctor` 동작, 한글 테스트 HTML이 깨짐 없이 PNG로 렌더 |
| **P1 핵심 4종** | report-table / chart / schedule / diagram + 라우터 스킬 | 각 3개 이상 예시 JSON이 렌더되고 골든 이미지 테스트 통과, opencode에서 자연어로 호출 성공 |
| **P2 인포그래픽·PPT** | report-infographic, report-pptx, 주간 보고서 프리셋 | "이번 주 컴플라이언스 보고서 비주얼 만들어줘" 한 문장 → 5종 산출물 + PPTX 생성 |
| **P3 QA** | 오버플로 자동수정, OCR 검증 | 의도적으로 긴 텍스트 넣은 케이스에서 자동 축소/경고 발생 |
| **P4 사용자 이미지 (CPU)** | `img inspect/clean/redact/annotate/extract/vectorize/mockup(HTML)` | 스크린샷 1장에서 민감정보 마스킹 + 콜아웃 주석 완료, 표 사진 → 재렌더된 표, 로고 → SVG |
| **P4.5 이미지 검색 (선택)** | doctor 연결 감지, 사내 라이브러리 색인·검색, (가능 시) Openverse/Wikimedia | 오프라인에서 라이브러리 검색 동작·웹 단계 자동 생략, 온라인 시 상업 가능 라이선스만 반환 |
| **P5 AI 이미지·편집** | diffusers 백엔드(Z-Image-Turbo/FLUX schnell), 한글 오버레이, `img edit/restyle/segment`(Qwen-Image-Edit, SAM 2), ComfyUI 백엔드(선택) | GPU 환경에서 4장 후보 생성·지시 편집 성공, GPU 없으면 명확한 안내 |
| **P6 Blender·3D** | blender-mcp 연동, 기본 템플릿 4종 + 사용자 이미지 연계 템플릿 4종, 헤드리스 모드, `img to3d`(SVG 돌출 → 깊이 부조 → TRELLIS 순) | 사용자 로고로 입체 로고 투명 PNG, 사진 물체 → .glb → 턴테이블 렌더 (MCP·헤드리스 둘 다) |
| **P7 패키징** | 설치 스크립트, 오프라인 번들, `docs/LICENSES.md`, 사용자 가이드 | 새 PC에서 가이드대로 30분 내 설치 완료 |

> [!TIP]
> P0~P2만으로도 실무 가치의 대부분(표·차트·일정·다이어그램·PPT)을 얻습니다. GPU/Blender가 필요한 P5~P6는 사내 인프라 확인 후 진행해도 됩니다.

---

## 8. 테스트 전략
- **단위**: 스키마 검증, 테마 로딩, 날짜/주차 계산, 라이선스 필터.
- **골든 이미지**: 예시 JSON 렌더 결과를 기준 PNG와 픽셀 차이(SSIM ≥ 0.98)로 비교.
- **스킬 E2E**: 사내 LLM으로 대표 프롬프트 20개 실행(`tests/e2e_prompts.yaml`) → 올바른 스킬 선택률·성공률 측정. 목표: 선택 정확도 90%+, 1회 내 렌더 성공 80%+.
- **라이선스 가드 테스트**: 금지 모델 ID를 설정하면 실행이 거부되는지 확인.

---

## 9. 리스크와 대응

| 리스크 | 대응 |
|---|---|
| 오픈소스 LLM이 긴 JSON을 틀리게 작성 | 스키마를 단순·평탄하게, 기본값 최대화, 오류 메시지에 수정 예시 포함, 프리셋으로 입력량 최소화 |
| GPU 부재 | AI 이미지/3D 비활성화 → 이미지 검색·아이콘 인포그래픽으로 대체 |
| 폐쇄망 | 오프라인 번들, 사내 미러, 로컬 이미지 라이브러리 폴백 |
| 라이선스 변경 | `LICENSES.md` 확인일 기록, 금지 목록 코드 차단, 분기별 재점검 체크리스트 |
| 기밀 유출(검색어) | 검색어 정제·금칙어, 검색 기능 기본 auto 감지·관리자 off 가능 |
| 이미지 검색 불가 환경 | 사내 라이브러리 + AI 생성 + 아이콘으로 자동 대체, 검색 미사용으로도 전 기능 테스트 통과하도록 설계 |
| 사용자 이미지 내 개인정보·기밀 | inspect 단계 자동 탐지 → redact 권고, 외부 전송 금지, EXIF 제거 |
| 사용자 이미지 권리 불명확 | 권리 확인 문구, manifest에 출처 기록, 인물 얼굴 변형 거부 |
| 이미지→3D 품질 편차 | inspect 적합도 점수로 사전 경고, GPU 불필요한 SVG 돌출·부조 경로를 기본 제시 |
| 사내 LLM이 이미지를 못 봄 | inspect가 OCR·캡션·유형을 텍스트로 제공, 로컬 VLM은 선택 |
| 한글 깨짐 | 폰트 번들 + OCR 두부문자 검사 |

---

## 10. 사용자 확인이 필요한 사항 (구현 전 결정)
1. 사내 GPU 사양(VRAM)과 Blender 설치 가능 여부 → P5·P6 범위 결정
2. ~~인터넷 허용 범위~~ → 미확정이어도 진행 가능(자동 감지). 대신 **사내 승인 이미지 라이브러리**(구매 스톡, 과거 보고서 이미지)를 제공할 수 있는지
6. 사용자 제공 이미지의 주 유형: 시스템 스크린샷/증빙 사진/로고/제품·장비 사진/손그림 중 무엇이 많은지 → P4 우선순위 조정
7. 사내 에이전트 LLM이 **멀티모달(이미지 입력)**을 지원하는지, 별도 VLM을 띄울 수 있는지
8. 마스킹 대상 민감정보 패턴(사번 형식, 내부 시스템 식별자 등) 목록
3. 사내 CI 색상·폰트 및 표준 PPT 템플릿 파일 제공 여부
4. 주간 컴플라이언스 보고서의 실제 양식(섹션 구성) 샘플 → 프리셋 정확도 향상
5. 스킬 설치 위치: 프로젝트(`.opencode/skills`) vs 전사 전역(`~/.config/opencode/skills`)
