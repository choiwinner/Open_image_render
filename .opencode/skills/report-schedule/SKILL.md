---
name: report-schedule
description: 보고서·PPT용 일정 비주얼(간트 차트, 타임라인, 월간 캘린더, 분기 로드맵)을 만든다. 일정, 스케줄, 간트, 마일스톤, 주간 계획, 차주 일정, 규제 시행일, 로드맵 요청 시 사용. schedule, gantt, timeline, calendar, roadmap.
compatibility: opencode
license: MIT
---

## 언제 사용하나
프로젝트/점검 간트 차트, 규제 동향·시행일 타임라인, 월간 캘린더(한국 공휴일 표시), 스윔레인 로드맵을 만들 때 사용한다.

## 절차
1. 스키마 전체를 외우지 말고 필요 시 조회한다:
   ```bash
   uv run python -m vizkit schema schedule
   ```
2. `schedule_type`(`gantt`, `timeline`, `calendar`, `roadmap`)을 고른다.
   - `gantt` / `roadmap` → `tasks` 배열 작성 (`start`, `end`는 `YYYY-MM-DD`)
   - `timeline` / `calendar` → `events` 배열 작성 (`date`는 `YYYY-MM-DD`)
3. 작업 상태(`status`)와 자동 색상·범례 규칙을 활용한다:
   - `normal`(진행중·파랑), `done`(완료·초록), `risk`(주의·주황), `milestone`(마일스톤·주황 다이아몬드), `delayed`(지연·빨강, `highlight_delayed: true` 시 `end < today`이고 진척률 100% 미만이면 자동 감지)
   - 대한민국 공휴일 음영(`show_kr_holidays: true`, 연분홍), 주말 음영(연회색), ISO 주차(`show_iso_week: true`), 오늘 기준선(`today`, 빨간 세로선)을 필요에 맞게 설정한다.
4. PPT 보고서용이면 `--editable`을 붙여 네이티브 표·편집 가능 간트 막대·**실제 상태 색상이 적용된 개별 컬러 스와치 범례**가 포함된 PPTX를 함께 생성한다.

## JSON 명세 (최소 예시)
```json
{
  "title": "차주 컴플라이언스 점검 일정",
  "schedule_type": "gantt",
  "today": "2026-12-09",
  "tasks": [
    {"id": "T1", "name": "수탁사 현장 점검", "owner": "컴플라이언스팀", "start": "2026-12-10", "end": "2026-12-14", "progress": 40},
    {"id": "T2", "name": "위원회 보고서 제출", "owner": "컴플라이언스팀", "start": "2026-12-16", "end": "2026-12-16", "progress": 100, "status": "milestone"}
  ]
}
```

## 실행 명령
```bash
uv run python -m vizkit schedule --spec <spec.json 경로> --theme compliance --editable
```
PowerPoint에서 막대·날짜·컬러 스와치 범례·텍스트를 직접 편집할 수 있는 네이티브 PPTX 슬라이드를 함께 만들려면 `--editable`을 사용한다(PPT 보고서용 기본 권장).

## 결과 확인 및 사용자 보고 형식
- 생성된 PNG(및 PPTX) 경로와 기간, 자동 감지된 지연 작업·공휴일 반영 여부, 컬러 범례 적용 상태를 보고한다.

## 하지 말 것
- 날짜 형식을 `2026.12.9`처럼 비표준으로 쓰지 말 것(반드시 `YYYY-MM-DD`)
- PPTX 일정 슬라이드 범례를 단색 텍스트 기호(`■`)로만 표기하지 말 것(네이티브 컬러 스와치 도형으로 자동 렌더링됨)
