---
name: report-diagram
description: 보고서·PPT용 다이어그램(플로우차트, 시퀀스, 결재 흐름도, 내부통제 프로세스, 조직도, RACI, 아키텍처 관계도)을 만든다. 흐름도, 절차도, 조직도, 시퀀스, 구조도, mermaid, graphviz, d2 요청 시 사용. diagram, flowchart, sequence, org chart, architecture.
compatibility: opencode
license: MIT
---

## 언제 사용하나
업무 절차, 승인 결재선, 내부통제 프로세스, 조직 체계, 시스템 구성도, RACI 역할을 다이어그램 PNG로 렌더링할 때 사용한다.

## 절차
1. 엔진 선택 규칙:
   - 일반 흐름·시퀀스·조직도 → `mermaid` (기본값, mmdc 또는 Playwright 내장 폴백 자동 동작)
   - 복잡한 다대다 관계 그래프 → `graphviz` (`dot` 설치 시) 또는 `d2` (`d2` 설치 시)
2. 컴플라이언스 기본 프리셋(`approval_flow`, `internal_control`, `org_chart`, `raci`)을 쓰거나, Mermaid 텍스트(`.mmd`) / JSON 명세를 직접 작성한다.
3. 아래 명령을 실행한다.
4. **문법 오류 복구 규칙**: CLI가 문법 오류(`ok: false`)를 반환하면 에러 메시지를 그대로 읽어 소스를 수정한 뒤 최대 3회까지 재시도한다.
5. 성공 시 생성 파일 경로와 사용된 렌더러를 보고한다.

## JSON 명세 (최소 예시)
```json
{
  "title": "개인정보 파기 승인 흐름도",
  "engine": "mermaid",
  "source": "flowchart LR\n  A[\"파기 대상 추출\"] --> B[\"담당팀 검토\"] --> C{\"준법감시인 승인\"}\n  C -->|\"승인\"| D[\"파기 실행 및 증빙\"]\n  C -->|\"반려\"| A"
}
```

## 실행 명령
```bash
uv run python -m vizkit diagram --spec <spec.json 경로> --theme compliance --editable
```
PowerPoint에서 노드·화살표·텍스트를 직접 수정할 수 있는 네이티브 PPTX를 함께 만들려면 `--editable`을 붙인다(PPT 보고서용 기본 권장).
또는 Mermaid 파일/프리셋으로 바로 실행:
```bash
uv run python -m vizkit diagram --engine mermaid --src flow.mmd --title "결재 흐름도" --editable
uv run python -m vizkit diagram --preset approval_flow --title "승인 결재 프로세스" --editable
```

## 하지 말 것
- 노드 라벨에 따옴표 없이 괄호·특수문자를 넣지 말 것(Mermaid 문법 오류 예방: `id["라벨 (설명)"]` 형태 사용)
