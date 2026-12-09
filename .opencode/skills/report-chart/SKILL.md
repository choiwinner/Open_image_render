---
name: report-chart
description: 보고서·PPT용 차트와 그래프를 만든다. 막대 그래프, 누적 막대, 꺾은선, 추이, 파이, 도넛, 스파크라인, 히트맵, 5x5 리스크 매트릭스, 워터폴 차트 요청 시 사용. chart, bar, line, pie, donut, heatmap, risk matrix, waterfall.
compatibility: opencode
license: MIT
---

## 언제 사용하나
수치 비교, 월별/주별 추이, 구성 비율, 5×5 리스크 매트릭스(히트맵), 증감 분해(워터폴)를 고해상도 PNG 또는 편집 가능한 PPTX 네이티브 차트로 생성할 때 사용한다.

## 절차
1. 스키마 전체를 외우지 말고 필요 시 조회한다:
   ```bash
   uv run python -m vizkit schema chart
   ```
2. 데이터 성격에 맞는 `chart_type`(`bar`, `stacked_bar`, `barh`, `line`, `pie`, `donut`, `sparkline`, `heatmap`, `waterfall`)과 슬라이드 크기(`full`, `half`, `third`)를 고른다.
3. JSON 명세 파일을 작성한다.
4. 아래 명령을 실행한다(기본 엔진은 `matplotlib` + `koreanize-matplotlib`, 필요 시 `"engine": "plotly"`).
5. 마지막 줄 JSON의 `ok`, `files`, `warnings`를 확인하고 보고한다.

## JSON 명세 (최소 예시)
전체 참고: `references/schema.md`, 상세 예시: `references/examples/`
```json
{
  "title": "월별 컴플라이언스 점검 이행률 추이",
  "chart_type": "bar",
  "categories": ["9월", "10월", "11월", "12월"],
  "series": [{"name": "이행률", "values": [86.5, 89.0, 91.8, 94.2]}],
  "unit": "%",
  "target_line": 90.0,
  "target_label": "목표선"
}
```

## 실행 명령
```bash
uv run python -m vizkit chart --spec <spec.json 경로> --theme compliance
```
PPT에서 숫자를 직접 편집해야 하면 `--editable`을 붙인다.

## 결과 확인 및 사용자 보고 형식
- 생성된 PNG(및 PPTX) 경로와 적용된 차트 유형·테마를 알린다.
- 경고가 있으면 내용을 공유하고 라벨 축약 또는 `size_preset` 변경을 제안한다.

## 하지 말 것
- seaborn 스타일 설정을 절대 사용하지 말 것
- 차트 파이썬 코드를 즉석 작성하지 말고 `vizkit chart`를 사용할 것
