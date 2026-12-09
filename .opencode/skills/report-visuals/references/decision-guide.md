# 보고서 비주얼 라우팅 판단 가이드

## 1. 요청 유형별 하위 스킬 선택

| 사용자 발화 예시 | 선택 스킬 | 비고 |
|---|---|---|
| "금주 컴플라이언스 점검 현황표 만들어줘" | `report-table` | `preset: compliance_status` |
| "부서별 교육 이수율 막대 그래프 그려줘" | `report-chart` | `chart_type: bar`, `target_line` 활용 |
| "차주 점검 일정 간트 차트로 뽑아줘" | `report-schedule` | `schedule_type: gantt`, 한국 공휴일 자동 반영 |
| "개인정보 파기 승인 결재 흐름도 그려줘" | `report-diagram` | `engine: mermaid` |
| "핵심 지표 4개 KPI 카드로 요약해줘" | `report-infographic` | `layout: kpi_cards` |
| "이 스크린샷에서 주민번호 가리고 빨간 박스 쳐줘" | `report-image-input` | `inspect` → `redact` → `annotate` |
| "회사 로고 PNG를 입체 3D로 만들어줘" | `report-image-input` + `report-3d-blender` | `img to3d --mode svg_extrude` |
| "정보보호 개념 표지 배경 찾아줘" | `report-image-search` → 대안 `report-ai-image` / `report-infographic` | `doctor` 결과에 따라 우선순위 폴백 |
| "만든 이미지 5장을 주간 보고 PPT로 묶어줘" | `report-pptx` | 16:9 슬라이드 자동 조립 |

## 2. 인프라 제약 시 우아한 대체 경로
- **인터넷 차단**: 웹 검색 생략 → `vizkit library search`(사내 이미지 폴더) → `report-infographic`
- **GPU 없음(또는 VRAM < 8GB)**: 로컬 AI 이미지·TRELLIS 생략 → 아이콘 인포그래픽 / SVG 돌출 3D / 깊이 부조 2.5D
- **Blender 없음**: 3D 템플릿 생략 → HTML 목업(`img mockup`) 또는 아이콘 인포그래픽
- **사내 LLM이 멀티모달 미지원**: 사용자 이미지 처리 전 항상 `vizkit img inspect <경로>`로 텍스트 메타 JSON을 받아 판단
