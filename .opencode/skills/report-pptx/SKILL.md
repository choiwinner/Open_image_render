---
name: report-pptx
description: 편집 가능한 PowerPoint 네이티브 슬라이드(표, 차트, KPI 인포그래픽 카드, 간트/타임라인/캘린더/로드맵) 및 이미지 슬라이드를 16:9 PowerPoint(.pptx) 덱으로 조립한다. 사내 템플릿 마스터, 출처 문구, 발표자 노트 지원. PPT 만들기, 슬라이드 조립, 편집 가능한 파워포인트 생성 요청 시 사용. pptx, powerpoint, editable slides, native table, native chart.
compatibility: opencode
license: MIT
---

## 언제 사용하나
여러 비주얼을 하나의 16:9 `.pptx` 보고서 파일로 묶을 때 사용한다.

## 핵심 규칙 (텍스트 포함 오브젝트는 100% 편집 가능 우선)
- **텍스트가 들어가는 모든 비주얼은 PNG 캡처가 아닌 PowerPoint 네이티브 레이아웃을 기본으로 사용한다** (PowerPoint에서 텍스트·수치·노드·화살표·콜아웃을 직접 클릭해 편집 가능):
  - 표 → `layout: "native_table"` + `table_spec` (헤더 병합·열 너비·RAG 색상·`rows_per_page` 자동 분할 반영)
  - 차트 → `layout: "native_chart"` + `chart_spec` (단위·축 제목·목표선·워터폴·파이 색상·5×5 히트맵 컬러 표 반영)
  - 인포그래픽(KPI/단계/비교/배너/체크리스트) → `layout: "native_infographic"` + `infographic_spec`
  - 일정(간트/타임라인/캘린더/로드맵) → `layout: "native_schedule"` + `schedule_spec`
  - 다이어그램(결재선/조직도/흐름도/내부통제/RACI) → `layout: "native_diagram"` + `diagram_spec` (도형·화살표·텍스트 모두 네이티브 변환)
  - Three.js 3D(계층 아키텍처/3D KPI/3D 흐름/텍스트 기반 3D) → `layout: "native_three"` + `three_spec` (순수 3D 배경 PNG + 편집 가능 네이티브 텍스트·콜아웃·지시선 분리)
  - 스크린샷 주석 · Blender 3D 콜아웃 → `layout: "annotated_image"` + `images` + `annotations` (`rect`/`arrow`/`callout` 및 2D 투영 좌표 기반 좌우 지시선 카드 `leader_callout` 지원 — 원본 그래픽 + 편집 가능 네이티브 도형·텍스트)
  - 이미지 위 제목·부제 → 표지는 `cover_image`, 본문은 `layout: "image_overlay"` + `overlay` (배경 이미지 + 편집 가능 네이티브 텍스트)
  - 좌측 그래픽(3D/목업/이미지) + 우측 요약·표·차트 → `layout: "split_content"`
- 텍스트가 없는 순수 사진·배경·3D 아이콘만 `single` / `two_column` / `grid_2x2` 이미지 레이아웃을 사용한다.

## 절차
1. 스키마 전체를 외우지 말고 필요 시 조회한다:
   ```bash
   uv run python -m vizkit schema pptx
   ```
2. 슬라이드별 네이티브 `*_spec` 또는 이미지 경로, `attribution`(출처 문구), `notes`를 채운 JSON을 작성한다.
3. 사내 표준 `.pptx` 마스터 파일이 있으면 `template_path`에 지정한다.
4. 아래 명령을 실행하고 생성된 `.pptx` 경로를 보고한다.

## JSON 명세 (편집 가능 네이티브 예시)
```json
{
  "title": "컴플라이언스 주간 보고",
  "subtitle": "2026년 12월 2주차 · 컴플라이언스팀",
  "slides": [
    {
      "title": "1. 금주 핵심 KPI",
      "layout": "native_infographic",
      "infographic_spec": {
        "title": "핵심 지표",
        "layout": "kpi_cards",
        "items": [
          {"title": "점검 이행률", "value": "94.2%", "delta": "+2.4%p", "icon": "보안점검", "status": "green"}
        ]
      }
    },
    {
      "title": "2. 금주 점검 현황",
      "layout": "native_table",
      "table_spec": {
        "title": "점검 현황",
        "preset": "compliance_status",
        "rows": [{"item": "접근권한 점검", "owner": "정보보호팀", "due_date": "2026-12-11", "status": "🟢 정상", "note": "완료"}]
      }
    }
  ]
}
```

## 실행 명령
```bash
uv run python -m vizkit pptx --spec <spec.json 경로> --theme compliance
```

## 하지 말 것
- 사용자가 "이미지로 넣어줘"라고 명시하지 않았는데 표·차트·KPI·일정·다이어그램·주석·텍스트 오버레이·라벨 포함 3D를 PNG 이미지 한 장으로 구워서 넣지 말 것
- 존재하지 않는 이미지 경로를 넣지 말 것
