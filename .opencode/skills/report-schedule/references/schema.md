# report-schedule 스키마 참고

최신 JSON Schema: `uv run python -m vizkit schema schedule`

- `schedule_type`: `gantt` | `timeline` | `calendar` | `roadmap`
- `tasks[].status`: `normal` | `delayed` | `done` | `milestone` | `risk`
  - `highlight_delayed: true`일 때 `end < today`이고 `progress < 100`이면 자동으로 빨간색 지연 표시
- `show_kr_holidays`: 대한민국 공휴일 자동 음영(`holidays` 패키지)
- `show_iso_week`: 상단 헤더에 ISO 주차(`W50`, `W51` 등) 표기
