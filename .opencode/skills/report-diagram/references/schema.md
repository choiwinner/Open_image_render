# report-diagram 스키마 참고

최신 JSON Schema: `uv run python -m vizkit schema diagram`

## 내장 프리셋 (`preset`)
- `approval_flow`: 기안 → 실무 검토 → 적합성 판단 → 팀장 승인 → 준법감시인 결재 → 이행
- `internal_control`: 정책 수립 → 상시 모니터링 → 이상 탐지 → 시정조치 → 이행 점검
- `org_chart`: 이사회 → 준법감시인(CCO) → 규제대응/내부통제/정보보호팀
- `raci`: 점검 단계별 R/A/C/I 역할 흐름

## Mermaid 작성 팁 (오픈소스 LLM용)
- 특수문자(`(`, `)`, `/`, `:`)가 포함된 한글 라벨은 반드시 큰따옴표로 감싼다: `A["개인정보 (민감) 점검"]`
- 줄바꿈은 `<br/>` 사용
