# report-chart 스키마 참고

최신 JSON Schema: `uv run python -m vizkit schema chart`

## 지원 `chart_type`
- `bar`: 세로 막대(다중 계열 지원)
- `stacked_bar`: 누적 막대
- `barh`: 가로 막대(긴 한글 라벨에 적합)
- `line`: 추이 꺾은선
- `pie` / `donut`: 구성 비율(도넛은 중앙 합계 자동 표시)
- `sparkline`: KPI 옆에 붙이는 얇은 추이 그래프
- `heatmap`: `categories`(X열), `y_labels`(Y행), `matrix`(2차원 배열) 사용 — 5×5 리스크 매트릭스용
- `waterfall`: 증감 요인 분해(마지막 항목명이 `합계`/`총계`/`최종`/`Total`이면 총계 막대로 표시)

## `size_preset`
`full`(1920×1080), `half`(960×1080), `third`(640×1080), `wide_banner`, `square`
