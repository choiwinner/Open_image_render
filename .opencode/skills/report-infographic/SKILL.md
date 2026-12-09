---
name: report-infographic
description: 보고서·PPT용 인포그래픽(KPI 요약 카드, 아이콘 3~4단 설명, 단계 화살표, Before/After 비교, 핵심 메시지 배너, 체크 포인트 리스트)을 만든다. 인포그래픽, KPI 카드, 핵심 지표, 요약 카드, 단계도, 비교표, 배너 요청 시 사용. infographic, kpi cards, summary banner, comparison.
compatibility: opencode
license: MIT
---

## 언제 사용하나
핵심 수치(KPI) 요약, 아이콘+문구 3~4단 구성, 단계별 진행 요약, 개선 전/후(Before/After) 비교, 강조 배너, 체크 포인트 카드를 GPU나 인터넷 없이 깔끔하게 만들 때 사용한다.

## 절차
1. 스키마 전체를 외우지 말고 필요 시 조회한다:
   ```bash
   uv run python -m vizkit schema infographic
   ```
2. 적절한 아이콘을 찾으려면 한/영 키워드로 번들 아이콘을 검색한다:
   ```bash
   uv run python -m vizkit icons search "보안"
   ```
3. `layout`(`kpi_cards`, `icon_columns`, `steps`, `comparison`, `banner`, `checklist`)을 고르고 JSON 명세를 작성한다. 투명 배경이 필요하면 `"transparent": true`, 인쇄용 고해상도는 `"scale": 3.0`.
4. 아래 명령을 실행하고 결과를 보고한다.

## JSON 명세 (최소 예시)
```json
{
  "title": "금주 컴플라이언스 핵심 지표",
  "layout": "kpi_cards",
  "items": [
    {"title": "점검 이행률", "value": "94.2%", "delta": "+2.4%p", "icon": "보안점검", "status": "green"},
    {"title": "미결 고위험 이슈", "value": "2건", "delta": "-1건", "icon": "위험", "status": "red"}
  ]
}
```

## 실행 명령
```bash
uv run python -m vizkit infographic --spec <spec.json 경로> --theme compliance
```
PowerPoint에서 카드 텍스트·수치·색상을 직접 편집할 수 있는 네이티브 PPTX 슬라이드를 함께 만들려면 `--editable`을 추가한다.

## 하지 말 것
- 외부 CDN 아이콘 URL을 넣지 말 것(반드시 번들 아이콘 이름 또는 한글 키워드 사용)
