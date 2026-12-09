"""표(Table) 렌더러: HTML/Playwright PNG, 프리셋, CSV/XLSX 입력, RAG 조건부 서식, 페이지 분할."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import openpyxl

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import OverflowReport, render_template_to_png
from vizkit.schemas.specs import TableColumn, TableSpec
from vizkit.theme.loader import Theme, load_theme

# 컴플라이언스/주간 보고서 기본 열 프리셋
TABLE_PRESETS: dict[str, list[TableColumn]] = {
    "compliance_status": [
        TableColumn(key="item", label="점검 항목", align="left", width="26%"),
        TableColumn(key="owner", label="담당 부서", align="center", width="14%"),
        TableColumn(key="due_date", label="기한", align="center", width="13%"),
        TableColumn(key="status", label="상태", align="center", width="13%", format="rag"),
        TableColumn(key="note", label="비고 / 조치 내용", align="left", width="34%"),
    ],
    "issue_tracker": [
        TableColumn(key="id", label="이슈 ID", align="center", width="10%"),
        TableColumn(key="issue", label="이슈 내용", align="left", width="28%"),
        TableColumn(key="severity", label="심각도", align="center", width="11%", format="rag"),
        TableColumn(key="owner", label="담당자", align="center", width="12%"),
        TableColumn(key="due_date", label="조치 기한", align="center", width="13%"),
        TableColumn(key="action", label="조치 현황", align="left", width="26%"),
    ],
    "risk_register": [
        TableColumn(key="area", label="리스크 영역", align="left", width="18%"),
        TableColumn(key="description", label="리스크 설명", align="left", width="30%"),
        TableColumn(key="level", label="등급", align="center", width="11%", format="rag"),
        TableColumn(key="mitigation", label="완화 대책", align="left", width="28%"),
        TableColumn(key="owner", label="책임 부서", align="center", width="13%"),
    ],
    "checklist": [
        TableColumn(key="no", label="번호", align="center", width="8%"),
        TableColumn(key="category", label="구분", align="center", width="16%"),
        TableColumn(key="requirement", label="필수 확인 항목", align="left", width="44%"),
        TableColumn(key="result", label="점검 결과", align="center", width="14%", format="rag"),
        TableColumn(key="evidence", label="증빙", align="left", width="18%"),
    ],
}

RAG_GREEN_TOKENS = {"🟢", "green", "정상", "완료", "양호", "준수", "통과", "적합", "pass", "ok", "low", "낮음"}
RAG_AMBER_TOKENS = {"🟡", "amber", "yellow", "주의", "진행중", "검토중", "보통", "보완", "경고", "medium", "중간", "지연우려"}
RAG_RED_TOKENS = {"🔴", "red", "위험", "지연", "미흡", "위반", "긴급", "부적합", "심각", "fail", "high", "높음", "초과"}


def _detect_rag_color(value: Any, force_rag: bool = False) -> tuple[str | None, str]:
    """셀 값에서 RAG 신호등 색상(green/amber/red/gray)과 정리된 표시 텍스트를 판별한다."""
    raw = "" if value is None else str(value).strip()
    clean = raw.replace("🔴", "").replace("🟡", "").replace("🟢", "").replace("⚪", "").strip()
    lowered = raw.lower()

    if "🔴" in raw or any(tok == lowered or tok in lowered for tok in RAG_RED_TOKENS):
        return "red", clean or "위험"
    if "🟡" in raw or any(tok == lowered or tok in lowered for tok in RAG_AMBER_TOKENS):
        return "amber", clean or "주의"
    if "🟢" in raw or any(tok == lowered or tok in lowered for tok in RAG_GREEN_TOKENS):
        return "green", clean or "정상"
    if force_rag:
        return "gray", clean or "-"
    return None, raw


def _format_cell(value: Any, col: TableColumn) -> dict[str, Any]:
    """열 서식 설정에 맞춰 셀 텍스트와 배지 클래스를 생성한다."""
    if value is None or value == "":
        return {"text": "-", "align": col.align, "badge": None}

    if col.format == "rag":
        badge, text = _detect_rag_color(value, force_rag=True)
        return {"text": text, "align": col.align, "badge": badge}

    if col.format == "badge":
        badge, text = _detect_rag_color(value, force_rag=True)
        return {"text": text, "align": col.align, "badge": badge}

    # 일반 텍스트 열이라도 신호등 이모지가 들어있으면 자동 배지 처리
    if isinstance(value, str) and any(em in value for em in ("🔴", "🟡", "🟢")):
        badge, text = _detect_rag_color(value, force_rag=False)
        if badge:
            return {"text": text, "align": col.align, "badge": badge}

    if col.format == "number":
        try:
            num = float(value)
            text = f"{int(num):,}" if num.is_integer() else f"{num:,.2f}"
            return {"text": text, "align": col.align, "badge": None}
        except (TypeError, ValueError):
            pass

    if col.format == "percent":
        try:
            num = float(value)
            # 0~1 사이 소수면 백분율로 변환하지 않고 숫자 그대로 % 표기(혼동 방지)
            text = f"{num:.1f}%"
            return {"text": text, "align": col.align, "badge": None}
        except (TypeError, ValueError):
            pass

    if col.format == "currency":
        try:
            num = float(value)
            text = f"{int(num):,}원" if num.is_integer() else f"{num:,.1f}원"
            return {"text": text, "align": col.align, "badge": None}
        except (TypeError, ValueError):
            pass

    return {"text": str(value), "align": col.align, "badge": None}


def load_rows_from_file(path: Path) -> tuple[list[TableColumn], list[dict[str, Any]]]:
    """CSV 또는 XLSX 파일에서 열 정의와 행 목록을 로드한다."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fp:
            reader = csv.DictReader(fp)
            headers = reader.fieldnames or []
            rows = [dict(r) for r in reader]
        cols = [TableColumn(key=h, label=h) for h in headers]
        return cols, rows

    if suffix in {".xlsx", ".xlsm"}:
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return [], []
        headers = [str(h) if h is not None else f"col_{i}" for i, h in enumerate(all_rows[0])]
        rows = [
            {headers[i]: (r[i] if i < len(r) else None) for i in range(len(headers))}
            for r in all_rows[1:]
            if any(v is not None for v in r)
        ]
        cols = [TableColumn(key=h, label=h) for h in headers]
        return cols, rows

    raise ValueError(f"지원하지 않는 표 입력 파일 형식입니다: {suffix} (CSV/XLSX 지원)")


def _build_group_headers(columns: list[TableColumn]) -> tuple[bool, list[dict[str, Any]]]:
    """연속된 동일 group을 병합 헤더(colspan) 구조로 변환한다."""
    if not any(col.group for col in columns):
        return False, []
    groups: list[dict[str, Any]] = []
    for col in columns:
        label = col.group or ""
        if groups and groups[-1]["label"] == label:
            groups[-1]["span"] += 1
        else:
            groups.append({"label": label, "span": 1})
    return True, groups


def resolve_table_data(spec: TableSpec) -> tuple[list[TableColumn], list[dict[str, Any]]]:
    """프리셋, 외부 파일, 명시된 컬럼/행 정보를 종합해 최종 컬럼·행 목록을 확정한다."""
    columns = list(spec.columns)
    rows = list(spec.rows)

    if spec.source_file:
        src = Path(spec.source_file)
        file_cols, file_rows = load_rows_from_file(src)
        if not columns:
            columns = file_cols
        if not rows:
            rows = file_rows

    if not columns and spec.preset != "custom" and spec.preset in TABLE_PRESETS:
        columns = list(TABLE_PRESETS[spec.preset])

    if not columns and rows:
        columns = [TableColumn(key=k, label=k) for k in rows[0].keys()]

    if not columns:
        raise ValueError("표 열(columns) 또는 데이터 행(rows)이 비어 있습니다.")

    return columns, rows


def render_table(
    spec: TableSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[list[Path], OverflowReport]:
    """TableSpec을 1개 이상(페이지 분할 시)의 PNG 이미지로 렌더링한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    columns, rows = resolve_table_data(spec)
    has_groups, group_headers = _build_group_headers(columns)

    page_size = spec.rows_per_page if spec.rows_per_page else max(len(rows), 1)
    total_pages = max(1, math.ceil(len(rows) / page_size))

    output_files: list[Path] = []
    combined_report = OverflowReport()

    for page_idx in range(total_pages):
        chunk = rows[page_idx * page_size : (page_idx + 1) * page_size]
        formatted_rows = [
            [_format_cell(r.get(col.key), col) for col in columns]
            for r in chunk
        ]
        page_label = f"{page_idx + 1} / {total_pages}" if total_pages > 1 else None
        slug = f"table_{spec.title}" + (f"_p{page_idx + 1}" if total_pages > 1 else "")
        out_path = allocate_output_path(slug, "png", output_dir=output_dir, settings=cfg)

        report = render_template_to_png(
            template_name="table.html",
            context={
                "title": spec.title,
                "subtitle": spec.subtitle,
                "footnote": spec.footnote,
                "page_label": page_label,
                "columns": columns,
                "has_groups": has_groups,
                "group_headers": group_headers,
                "formatted_rows": formatted_rows,
                "striped": spec.striped,
            },
            theme=th,
            output_path=out_path,
            width=spec.width,
            check_overflow=cfg.qa.check_overflow,
        )
        output_files.append(out_path)
        if report.overflow_detected:
            combined_report.overflow_detected = True
            combined_report.elements.extend(report.elements)
            if not report.resolved:
                combined_report.resolved = False
        combined_report.final_scale = min(combined_report.final_scale, report.final_scale)
        combined_report.attempts = max(combined_report.attempts, report.attempts)

    return output_files, combined_report
