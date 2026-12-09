"""일정(Schedule) 렌더러: 간트·타임라인·월간 캘린더·로드맵 (한국 공휴일, ISO 주차, 지연 강조)."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import holidays

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import OverflowReport, render_template_to_png
from vizkit.schemas.specs import ScheduleSpec, ScheduleTask
from vizkit.theme.loader import Theme, load_theme


def parse_iso_date(value: str) -> date:
    """YYYY-MM-DD 문자열을 date 객체로 파싱한다."""
    return date.fromisoformat(value.strip())


def get_kr_holidays(years: set[int]) -> dict[date, str]:
    """지정 연도 집합에 대한 대한민국 공휴일 사전을 반환한다."""
    kr = holidays.country_holidays("KR", years=sorted(years), language="ko")
    return {d: str(name) for d, name in kr.items()}


def iso_week_label(d: date) -> str:
    """ISO 주차 문자열(예: W50)을 반환한다."""
    _, week_num, _ = d.isocalendar()
    return f"W{week_num:02d}"


def resolve_effective_status(task: ScheduleTask, today: date, highlight_delayed: bool) -> str:
    """작업의 실제 표시 상태(지연 자동 감지 포함)를 결정한다."""
    if task.status in {"done", "milestone", "delayed", "risk"}:
        return task.status
    if task.progress >= 100:
        return "done"
    end_dt = parse_iso_date(task.end)
    if highlight_delayed and end_dt < today and task.progress < 100:
        return "delayed"
    return "normal"


def _build_gantt_context(spec: ScheduleSpec, today: date) -> dict[str, Any]:
    if not spec.tasks:
        raise ValueError("간트 차트(gantt)에는 최소 1개의 작업(tasks)이 필요합니다.")

    parsed = [(t, parse_iso_date(t.start), parse_iso_date(t.end)) for t in spec.tasks]
    min_dt = min(s for _, s, _ in parsed)
    max_dt = max(e for _, _, e in parsed)
    if max_dt < min_dt:
        max_dt = min_dt
    total_days = max((max_dt - min_dt).days + 1, 1)

    years = {min_dt.year, max_dt.year, today.year}
    kr_hols = get_kr_holidays(years) if spec.show_kr_holidays else {}

    days_list: list[dict[str, Any]] = []
    week_spans: list[dict[str, Any]] = []
    for offset in range(total_days):
        cur = min_dt + timedelta(days=offset)
        wk = iso_week_label(cur)
        if week_spans and week_spans[-1]["label"] == wk:
            week_spans[-1]["span"] += 1
        else:
            week_spans.append({"label": wk, "span": 1})

        days_list.append(
            {
                "date": cur.isoformat(),
                "label": str(cur.day) if total_days <= 35 else (f"{cur.month}/{cur.day}" if cur.day == 1 or offset % 3 == 0 else ""),
                "is_weekend": cur.weekday() >= 5,
                "is_holiday": cur in kr_hols,
            }
        )

    today_pct: float | None = None
    if min_dt <= today <= max_dt:
        today_pct = round(((today - min_dt).days + 0.5) / total_days * 100.0, 2)

    gantt_rows: list[dict[str, Any]] = []
    for task, s_dt, e_dt in parsed:
        eff_status = resolve_effective_status(task, today, spec.highlight_delayed)
        start_idx = (s_dt - min_dt).days
        span_days = max((e_dt - s_dt).days + 1, 1)
        left_pct = round(start_idx / total_days * 100.0, 2)
        width_pct = round(max(span_days / total_days * 100.0, 2.5), 2)
        gantt_rows.append(
            {
                "name": task.name,
                "owner": task.owner,
                "start": task.start,
                "end": task.end,
                "progress": task.progress,
                "status": task.status,
                "effective_status": eff_status,
                "left_pct": left_pct,
                "width_pct": min(width_pct, 100.0 - left_pct),
                "bar_label": f"{task.progress}%" if eff_status != "delayed" else f"지연 ({task.progress}%)",
            }
        )

    return {
        "days": days_list,
        "total_days": total_days,
        "week_spans": week_spans,
        "today_pct": today_pct,
        "today_str": today.isoformat(),
        "gantt_rows": gantt_rows,
    }


def _build_timeline_context(spec: ScheduleSpec) -> dict[str, Any]:
    if not spec.events:
        raise ValueError("타임라인(timeline)에는 최소 1개의 이벤트(events)가 필요합니다.")
    sorted_events = sorted(spec.events, key=lambda ev: ev.date)
    items = []
    for ev in sorted_events:
        dt = parse_iso_date(ev.date)
        items.append(
            {
                "date": ev.date,
                "iso_week": iso_week_label(dt) if spec.show_iso_week else "",
                "title": ev.title,
                "description": ev.description,
                "category": ev.category,
                "status": ev.status,
            }
        )
    return {"timeline_events": items}


def _build_calendar_context(spec: ScheduleSpec, today: date) -> dict[str, Any]:
    if spec.year_month:
        y_str, m_str = spec.year_month.split("-")
        year, month = int(y_str), int(m_str)
    elif spec.events:
        first = parse_iso_date(spec.events[0].date)
        year, month = first.year, first.month
    else:
        year, month = today.year, today.month

    kr_hols = get_kr_holidays({year - 1, year, year + 1}) if spec.show_kr_holidays else {}
    events_by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in spec.events:
        events_by_date[ev.date].append({"title": ev.title, "status": ev.status})

    cal = calendar.Calendar(firstweekday=0)
    cells = []
    for d in cal.itermonthdates(year, month):
        cells.append(
            {
                "day": d.day,
                "in_month": d.month == month,
                "holiday": kr_hols.get(d, ""),
                "is_today": d == today,
                "events": events_by_date.get(d.isoformat(), []),
            }
        )
    return {"calendar_cells": cells}


def _build_roadmap_context(spec: ScheduleSpec, today: date) -> dict[str, Any]:
    if not spec.tasks:
        raise ValueError("로드맵(roadmap)에는 최소 1개의 작업(tasks)이 필요합니다.")
    status_map = {
        "done": ("완료", "green"),
        "delayed": ("지연", "red"),
        "risk": ("주의", "amber"),
        "milestone": ("마일스톤", "amber"),
        "normal": ("진행중", "gray"),
    }
    lanes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for task in spec.tasks:
        eff = resolve_effective_status(task, today, spec.highlight_delayed)
        label, badge = status_map.get(eff, ("진행중", "gray"))
        lanes[task.group or "기본"].append(
            {
                "name": task.name,
                "owner": task.owner,
                "start": task.start,
                "end": task.end,
                "progress": task.progress,
                "effective_status": eff,
                "status_label": label,
                "badge_color": badge,
            }
        )
    return {"roadmap_lanes": [{"group": g, "tasks": ts} for g, ts in lanes.items()]}


def render_schedule(
    spec: ScheduleSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, OverflowReport]:
    """ScheduleSpec을 PNG 일정 이미지로 렌더링한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    today = parse_iso_date(spec.today) if spec.today else date.today()

    extra: dict[str, Any]
    if spec.schedule_type == "gantt":
        extra = _build_gantt_context(spec, today)
    elif spec.schedule_type == "timeline":
        extra = _build_timeline_context(spec)
    elif spec.schedule_type == "calendar":
        extra = _build_calendar_context(spec, today)
    elif spec.schedule_type == "roadmap":
        extra = _build_roadmap_context(spec, today)
    else:
        raise ValueError(f"지원하지 않는 일정 유형입니다: {spec.schedule_type}")

    out_path = allocate_output_path(
        f"schedule_{spec.schedule_type}_{spec.title}",
        "png",
        output_dir=output_dir,
        settings=cfg,
    )
    report = render_template_to_png(
        template_name="schedule.html",
        context={
            "title": spec.title,
            "subtitle": spec.subtitle,
            "footnote": spec.footnote,
            "schedule_type": spec.schedule_type,
            "show_kr_holidays": spec.show_kr_holidays,
            "show_iso_week": spec.show_iso_week,
            **extra,
        },
        theme=th,
        output_path=out_path,
        width=spec.width,
        check_overflow=cfg.qa.check_overflow,
    )
    return out_path, report
