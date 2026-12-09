---
name: report-table
description: 보고서·PPT용 표 이미지를 만든다. 표, 테이블, 현황표, 점검표, 이슈 목록, 리스크 레지스터, RAG 상태표, 체크리스트, 비교표, CSV/엑셀 표 변환 요청 시 사용. table, status table, compliance checklist, issue tracker.
compatibility: opencode
license: MIT
---

## 언제 사용하나
행과 열로 구성된 데이터, 컴플라이언스 점검 현황(RAG 신호등), 이슈 목록, 체크리스트, 비교표를 깔끔한 고해상도 PNG 또는 편집 가능한 PPTX 네이티브 표로 만들 때 사용한다.

## 절차
1. 스키마 전체를 외우지 말고 필요 시 런타임 조회한다:
   ```bash
   uv run python -m vizkit schema table
   ```
2. 프리셋(`compliance_status`, `issue_tracker`, `risk_register`, `checklist`)에 맞으면 `preset`을 지정해 `columns` 작성을 생략할 수 있다. CSV/XLSX 경로가 있으면 `source_file`에 넣는다.
3. `outputs/spec_table.json` 등 임시 JSON 파일을 작성한다. 긴 표는 `rows_per_page`(예: 10)를 지정해 자동 분할한다.
4. 아래 명령을 실행한다.
5. 마지막 줄 JSON의 `ok`, `files`, `warnings`를 확인하고 사용자에게 보고한다.

## JSON 명세 (최소 예시)
전체 스키마는 `references/schema.md`, 상세 예시는 `references/examples/` 참고.
```json
{
  "title": "금주 컴플라이언스 점검 현황",
  "subtitle": "기준일: 2026-12-09",
  "preset": "compliance_status",
  "rows": [
    {"item": "개인정보 접근권한 점검", "owner": "정보보호팀", "due_date": "2026-12-11", "status": "🟢 정상", "note": "퇴사자 권한 회수 완료"},
    {"item": "로그 백업 이관 검증", "owner": "IT운영팀", "due_date": "2026-12-08", "status": "🔴 지연", "note": "12/12 완료 예정"}
  ],
  "footnote": "상태: 🟢 정상 · 🟡 주의 · 🔴 지연"
}
```

## 실행 명령
```bash
uv run python -m vizkit table --spec <spec.json 경로> --theme compliance
```
편집 가능한 PPTX 표를 함께 만들려면 `--editable` 옵션을 추가한다.

## 결과 확인 및 사용자 보고 형식
- 생성된 PNG(및 PPTX) 경로와 페이지 수를 보고한다.
- 오버플로 자동 축소나 경고가 있으면 사용자에게 알리고 열 너비(`width`) 또는 텍스트 축약 수정을 제안한다.

## 하지 말 것
- HTML/CSS나 matplotlib 표 코드를 직접 짜지 말 것
- 한 셀에 지나치게 긴 문단(100자 이상)을 넣지 말 것
