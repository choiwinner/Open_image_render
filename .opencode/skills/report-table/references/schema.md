# report-table 스키마 참고

최신 JSON Schema는 항상 `uv run python -m vizkit schema table`로 확인한다.

## 프리셋별 행 키
- `compliance_status`: `item`, `owner`, `due_date`, `status`(RAG), `note`
- `issue_tracker`: `id`, `issue`, `severity`(RAG), `owner`, `due_date`, `action`
- `risk_register`: `area`, `description`, `level`(RAG), `mitigation`, `owner`
- `checklist`: `no`, `category`, `requirement`, `result`(RAG), `evidence`

## 열 서식(`columns[].format`)
- `text`: 일반 문자열
- `number`: 천단위 콤마
- `percent`: `%` 표기
- `currency`: 천단위 콤마 + `원`
- `rag`: 🔴/🟡/🟢 또는 정상·완료·주의·진행중·지연·위험·높음·보통·낮음 키워드를 색상 배지로 자동 변환
- `group`: 연속된 열에 같은 `group` 문자열을 넣으면 2단 병합 헤더 자동 생성
