"""python-pptx 기반 16:9 슬라이드 조립 및 편집 가능한 네이티브 표·차트·인포그래픽·일정·다이어그램·3D·주석 생성기."""

from __future__ import annotations

import calendar as pycal
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.diagram import extract_diagram_layout, render_diagram
from vizkit.renderers.schedule import (
    get_kr_holidays,
    iso_week_label,
    parse_iso_date,
    resolve_effective_status,
)
from vizkit.renderers.table import (
    _build_group_headers,
    _format_cell,
    resolve_table_data,
)
from vizkit.renderers.threejs import ThreeRenderResult, render_three
from vizkit.schemas.specs import (
    ChartSpec,
    DiagramSpec,
    InfographicSpec,
    PptxSpec,
    ScheduleSpec,
    SlideItem,
    TableSpec,
    TextOverlaySpec,
    ThreeSpec,
)
from vizkit.theme.loader import Theme, load_theme

# 16:9 와이드스크린 표준 크기 (인치)
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
CONTENT_LEFT = 0.55
CONTENT_WIDTH = 12.23

# 인포그래픽/상태 아이콘 텍스트 심볼 (외부 폰트 의존 없는 유니코드 기본 기호)
ICON_SYMBOL_MAP: dict[str, str] = {
    "보안": "🛡",
    "보안점검": "✓",
    "shield": "🛡",
    "shield-check": "✓",
    "위험": "!",
    "경고": "!",
    "shield-alert": "!",
    "alert-triangle": "!",
    "법규": "§",
    "규제": "§",
    "scale": "§",
    "교육": "★",
    "user-check": "★",
    "users": "●",
    "일정": "▦",
    "calendar": "▦",
    "조사": "◎",
    "search": "◎",
    "프로세스": "⚙",
    "settings": "⚙",
    "서버": "▣",
    "server": "▣",
    "완료": "✓",
    "check-circle": "✓",
}


def _hex_to_rgb(hex_color: str) -> RGBColor:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _tone_colors(tone: str, theme: Theme) -> tuple[str, str]:
    """상태/톤 이름에 대응하는 (전경색 HEX, 연한 배경색 HEX) 튜플을 반환한다."""
    c = theme.colors
    s = c.status
    mapping = {
        "primary": (c.primary, c.primary_light),
        "accent": (c.accent, c.accent_soft),
        "green": (s.green, s.green_bg),
        "amber": (s.amber, s.amber_bg),
        "red": (s.red, s.red_bg),
        "gray": (s.gray, s.gray_bg),
    }
    return mapping.get(tone, (c.primary, c.primary_light))


def _new_presentation(template_path: str | None) -> Presentation:
    if template_path and Path(template_path).exists():
        prs = Presentation(template_path)
    else:
        prs = Presentation()
        prs.slide_width = SLIDE_W
        prs.slide_height = SLIDE_H
    return prs


def _blank_layout(prs: Presentation):
    if len(prs.slide_layouts) > 6:
        return prs.slide_layouts[6]
    return prs.slide_layouts[-1]


def _set_text(
    shape: Any,
    text: str,
    font_name: str,
    size_pt: float,
    color_hex: str,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
) -> None:
    """도형 또는 텍스트박스의 기본 문단 서식을 설정한다."""
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    p.font.name = font_name
    p.font.size = Pt(size_pt)
    p.font.bold = bold
    p.font.color.rgb = _hex_to_rgb(color_hex)


def _add_slide_header(slide, title: str, subtitle: str | None, theme: Theme) -> None:
    """슬라이드 상단 제목·부제와 구분선을 배치한다."""
    font_name = theme.font.family
    title_box = slide.shapes.add_textbox(Inches(CONTENT_LEFT), Inches(0.28), Inches(CONTENT_WIDTH), Inches(0.5))
    _set_text(title_box, title, font_name, 23, theme.colors.primary, bold=True)

    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(CONTENT_LEFT), Inches(0.78), Inches(CONTENT_WIDTH), Inches(0.32))
        _set_text(sub_box, subtitle, font_name, 11.5, theme.colors.muted)

    line_y = Inches(1.14 if subtitle else 0.88)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(CONTENT_LEFT), line_y, Inches(CONTENT_WIDTH), Inches(0.03))
    bar.fill.solid()
    bar.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary)
    bar.line.fill.background()


def _add_attribution_footer(slide, attribution: str | None, theme: Theme) -> None:
    if not attribution:
        return
    box = slide.shapes.add_textbox(Inches(CONTENT_LEFT), Inches(7.05), Inches(CONTENT_WIDTH), Inches(0.3))
    _set_text(box, attribution, theme.font.family, 9.5, theme.colors.muted)


def _set_fill_opacity(shape: Any, opacity: float) -> None:
    """도형의 solidFill에 OOXML 투명도(a:alpha)를 설정한다 (0.0 투명 ~ 1.0 불투명)."""
    alpha_val = int(max(0.0, min(1.0, opacity)) * 100000)
    sp_pr = shape._element.spPr
    solid_fill = sp_pr.find(qn("a:solidFill"))
    if solid_fill is None or len(solid_fill) == 0:
        return
    color_el = solid_fill[0]
    for existing in color_el.findall(qn("a:alpha")):
        color_el.remove(existing)
    alpha_el = OxmlElement("a:alpha")
    alpha_el.set("val", str(alpha_val))
    color_el.append(alpha_el)


def _add_connector(
    slide: Any,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color_hex: str,
    width_pt: float = 1.75,
    dashed: bool = False,
    arrow_end: bool = False,
) -> Any:
    """편집 가능한 PowerPoint 네이티브 직선/화살표 커넥터를 추가한다."""
    conn = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Inches(x1),
        Inches(y1),
        Inches(x2),
        Inches(y2),
    )
    conn.line.color.rgb = _hex_to_rgb(color_hex)
    conn.line.width = Pt(width_pt)
    if dashed:
        conn.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    if arrow_end:
        ln = conn._element.spPr.find(qn("a:ln"))
        if ln is None:
            ln = OxmlElement("a:ln")
            conn._element.spPr.append(ln)
        for old in ln.findall(qn("a:tailEnd")):
            ln.remove(old)
        tail = OxmlElement("a:tailEnd")
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
        ln.append(tail)
    return conn


def _add_picture_fit(
    slide, image_path: Path, left: float, top: float, max_w: float, max_h: float
) -> tuple[float, float, float, float]:
    """이미지 원본 비율을 유지하면서 지정 박스 중앙에 맞춰 삽입하고 실제 배치 사각형(인치)을 반환한다."""
    with Image.open(image_path) as im:
        img_w, img_h = im.size
    aspect = img_w / max(img_h, 1)
    box_aspect = max_w / max(max_h, 0.01)

    if aspect >= box_aspect:
        target_w = max_w
        target_h = max_w / aspect
    else:
        target_h = max_h
        target_w = max_h * aspect

    offset_x = left + (max_w - target_w) / 2
    offset_y = top + (max_h - target_h) / 2
    slide.shapes.add_picture(
        str(image_path),
        Inches(offset_x),
        Inches(offset_y),
        width=Inches(target_w),
        height=Inches(target_h),
    )
    return offset_x, offset_y, target_w, target_h


# ============================================================
# 1. 네이티브 표 (편집 가능, 병합 헤더·열 너비·RAG 배지 지원)
# ============================================================
def _parse_col_widths(columns: list[Any], total_in: float) -> list[float]:
    """columns[].width('%' 또는 미지정)를 인치 단위 너비 목록으로 환산한다."""
    raw_weights: list[float | None] = []
    for col in columns:
        w = col.width
        if isinstance(w, str) and w.strip().endswith("%"):
            try:
                raw_weights.append(float(w.strip().rstrip("%")))
                continue
            except ValueError:
                pass
        raw_weights.append(None)

    known_sum = sum(v for v in raw_weights if v is not None)
    unknown_cnt = sum(1 for v in raw_weights if v is None)
    default_each = max(100.0 - known_sum, 10.0 * unknown_cnt) / max(unknown_cnt, 1) if unknown_cnt else 0.0
    weights = [v if v is not None else default_each for v in raw_weights]
    w_sum = sum(weights) or 1.0
    return [total_in * (w / w_sum) for w in weights]


def _style_table_cell(
    cell: Any,
    text: str,
    font_name: str,
    size_pt: float,
    fg_hex: str,
    bg_hex: str,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = _hex_to_rgb(bg_hex)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.10)
    cell.margin_right = Inches(0.10)
    cell.margin_top = Inches(0.06)
    cell.margin_bottom = Inches(0.06)
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    p.font.name = font_name
    p.font.size = Pt(size_pt)
    p.font.bold = bold
    p.font.color.rgb = _hex_to_rgb(fg_hex)


def _add_native_table(
    slide,
    spec: TableSpec,
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
    rows_override: list[dict[str, Any]] | None = None,
) -> None:
    """편집 가능한 PowerPoint 네이티브 표를 슬라이드에 추가한다."""
    columns, all_rows = resolve_table_data(spec)
    rows = rows_override if rows_override is not None else all_rows
    has_groups, group_headers = _build_group_headers(columns)
    header_rows = 2 if has_groups else 1
    n_rows = len(rows) + header_rows
    n_cols = len(columns)

    max_table_h = 5.45
    est_h = min(max_table_h, 0.46 * header_rows + 0.56 * max(len(rows), 1))
    shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(left_in),
        Inches(top_in),
        Inches(width_in),
        Inches(est_h),
    )
    table = shape.table
    font_name = theme.font.family

    # 열 너비 적용
    for idx, col_w in enumerate(_parse_col_widths(columns, width_in)):
        table.columns[idx].width = Inches(col_w)

    # 상위 병합 헤더 행 (있는 경우)
    col_header_row = 0
    if has_groups:
        cursor = 0
        for grp in group_headers:
            span = int(grp["span"])
            cell = table.cell(0, cursor)
            if span > 1:
                cell.merge(table.cell(0, cursor + span - 1))
            _style_table_cell(
                cell,
                str(grp["label"]),
                font_name,
                10.5,
                "#FFFFFF",
                theme.colors.accent,
                bold=True,
                align=PP_ALIGN.CENTER,
            )
            cursor += span
        col_header_row = 1

    # 기본 열 헤더 행
    align_map = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
    for c_idx, col in enumerate(columns):
        _style_table_cell(
            table.cell(col_header_row, c_idx),
            col.label,
            font_name,
            11.0,
            "#FFFFFF",
            theme.colors.primary,
            bold=True,
            align=align_map.get(col.align, PP_ALIGN.CENTER),
        )

    # 본문 행 (긴 표일 때 폰트 자동 축소)
    body_font = 10.5 if len(rows) <= 8 else (9.5 if len(rows) <= 12 else 8.5)
    for r_offset, row in enumerate(rows):
        r_idx = header_rows + r_offset
        for c_idx, col in enumerate(columns):
            formatted = _format_cell(row.get(col.key), col)
            badge = formatted.get("badge")
            cell_align = align_map.get(col.align, PP_ALIGN.LEFT)

            if badge:
                fg_hex, bg_hex = _tone_colors(badge, theme)
                display_txt = f"● {formatted['text']}"
                _style_table_cell(
                    table.cell(r_idx, c_idx),
                    display_txt,
                    font_name,
                    body_font,
                    fg_hex,
                    bg_hex,
                    bold=True,
                    align=PP_ALIGN.CENTER,
                )
            else:
                bg_hex = theme.colors.surface if (spec.striped and r_offset % 2 == 1) else theme.colors.bg
                _style_table_cell(
                    table.cell(r_idx, c_idx),
                    formatted["text"],
                    font_name,
                    body_font,
                    theme.colors.text,
                    bg_hex,
                    bold=False,
                    align=cell_align,
                )


# ============================================================
# 2. 네이티브 차트 (편집 가능, 히트맵은 네이티브 컬러 표로 변환)
# ============================================================
def _add_native_heatmap_table(
    slide,
    spec: ChartSpec,
    theme: Theme,
    top_in: float,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
) -> None:
    """5×5 리스크 매트릭스 등 히트맵을 편집 가능한 PowerPoint 컬러 표로 생성한다."""
    n_rows = len(spec.y_labels) + 1
    n_cols = len(spec.categories) + 1
    tbl_w = min(width_in, 9.8)
    tbl_x = left_in + (width_in - tbl_w) / 2.0
    shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(tbl_x),
        Inches(top_in + 0.1),
        Inches(tbl_w),
        Inches(5.0),
    )
    table = shape.table
    font_name = theme.font.family

    flat = [v for row in spec.matrix for v in row]
    v_min = min(flat) if flat else 0.0
    v_max = max(flat) if flat else 1.0
    span = max(v_max - v_min, 1e-6)

    corner_label = f"{spec.y_label or '영향도'} \\ {spec.x_label or '가능성'}"
    _style_table_cell(table.cell(0, 0), corner_label, font_name, 10, "#FFFFFF", theme.colors.primary, True, PP_ALIGN.CENTER)
    for c_i, cat in enumerate(spec.categories, start=1):
        _style_table_cell(table.cell(0, c_i), cat, font_name, 10.5, "#FFFFFF", theme.colors.primary, True, PP_ALIGN.CENTER)

    # 5단계 리스크 색상 팔레트 (낮음→높음)
    heat_stops = ["#EAF7EF", "#FEF9C3", "#FDE68A", "#FDBA74", "#FCA5A5"]
    for r_i, y_lbl in enumerate(spec.y_labels, start=1):
        _style_table_cell(
            table.cell(r_i, 0), y_lbl, font_name, 10.5, theme.colors.primary, theme.colors.primary_light, True, PP_ALIGN.CENTER
        )
        row_vals = spec.matrix[r_i - 1] if r_i - 1 < len(spec.matrix) else []
        for c_i in range(len(spec.categories)):
            val = row_vals[c_i] if c_i < len(row_vals) else 0
            ratio = (val - v_min) / span
            stop_idx = min(int(ratio * len(heat_stops)), len(heat_stops) - 1)
            txt = f"{int(val)}{spec.unit}" if float(val).is_integer() else f"{val:.1f}{spec.unit}"
            _style_table_cell(
                table.cell(r_i, c_i + 1),
                txt,
                font_name,
                12,
                theme.colors.text,
                heat_stops[stop_idx],
                bold=True,
                align=PP_ALIGN.CENTER,
            )


def _excel_unit_format(unit: str, has_decimals: bool) -> str:
    base = "#,##0.0" if has_decimals else "#,##0"
    if not unit:
        return base
    safe_unit = unit.replace('"', "")
    return f'{base}"{safe_unit}"'


def _add_native_chart(
    slide,
    spec: ChartSpec,
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
) -> None:
    """편집 가능한 PowerPoint 네이티브 차트를 슬라이드에 추가한다.

    단위(unit), 축 제목(x_label/y_label), 파이/도넛 테마 색상, 워터폴 계단형 누적 막대,
    목표 기준선(target_line)까지 편집 가능하게 반영한다.
    """
    if spec.chart_type == "heatmap":
        _add_native_heatmap_table(slide, spec, theme, top_in=top_in, left_in=left_in, width_in=width_in)
        return

    chart_x = left_in + 0.08
    chart_w = max(width_in - 0.16, 3.0)
    chart_h = 5.35

    chart_data = CategoryChartData()
    chart_data.categories = spec.categories

    all_vals = [v for s in spec.series for v in s.values]
    has_decimals = any(not float(v).is_integer() for v in all_vals)
    num_fmt = _excel_unit_format(spec.unit, has_decimals)

    is_waterfall = spec.chart_type == "waterfall" and len(spec.series) >= 1
    if is_waterfall:
        # PowerPoint 네이티브 누적 막대 기반 워터폴(투명 기준 + 증가/합계 + 감소)
        vals = list(spec.series[0].values)
        base_vals: list[float] = []
        pos_vals: list[float] = []
        neg_vals: list[float] = []
        running = 0.0
        for idx_v, v in enumerate(vals):
            if idx_v == 0 or idx_v == len(vals) - 1:
                base_vals.append(0.0)
                pos_vals.append(max(v, 0.0))
                neg_vals.append(abs(v) if v < 0 else 0.0)
                running = v
            elif v >= 0:
                base_vals.append(max(running, 0.0))
                pos_vals.append(v)
                neg_vals.append(0.0)
                running += v
            else:
                running += v
                base_vals.append(max(running, 0.0))
                pos_vals.append(0.0)
                neg_vals.append(abs(v))
        chart_data.add_series("기준(투명)", base_vals)
        chart_data.add_series("증가/합계", pos_vals)
        chart_data.add_series("감소", neg_vals)
        xl_type = XL_CHART_TYPE.COLUMN_STACKED
    else:
        for s in spec.series:
            chart_data.add_series(s.name, s.values)
        type_map = {
            "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
            "stacked_bar": XL_CHART_TYPE.COLUMN_STACKED,
            "barh": XL_CHART_TYPE.BAR_CLUSTERED,
            "line": XL_CHART_TYPE.LINE_MARKERS,
            "sparkline": XL_CHART_TYPE.LINE,
            "pie": XL_CHART_TYPE.PIE,
            "donut": XL_CHART_TYPE.DOUGHNUT,
            "waterfall": XL_CHART_TYPE.COLUMN_STACKED,
        }
        xl_type = type_map.get(spec.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)

    chart_shape = slide.shapes.add_chart(
        xl_type,
        Inches(chart_x),
        Inches(top_in),
        Inches(chart_w),
        Inches(chart_h),
        chart_data,
    )
    chart = chart_shape.chart
    chart.font.name = theme.font.family
    chart.font.size = Pt(11)
    chart.has_legend = (len(spec.series) > 1 or spec.chart_type in {"pie", "donut"}) and not is_waterfall
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False

    plot = chart.plots[0]
    plot.has_data_labels = spec.show_values and not is_waterfall
    if plot.has_data_labels:
        dl = plot.data_labels
        dl.font.name = theme.font.family
        dl.font.size = Pt(10)
        dl.font.bold = True
        if spec.unit:
            dl.number_format = num_fmt
            dl.number_format_is_linked = False

    if is_waterfall:
        # 0번 기준 시리즈 투명 처리, 1번 증가/합계, 2번 감소 색상 적용
        s_base, s_pos, s_neg = chart.series[0], chart.series[1], chart.series[2]
        s_base.format.fill.background()
        s_base.format.line.fill.background()
        s_pos.format.fill.solid()
        s_pos.format.fill.fore_color.rgb = _hex_to_rgb(theme.colors.accent)
        # 첫 막대(기초)와 마지막 막대(합계)는 primary 색상 강조
        n_pts = len(s_pos.points)
        if n_pts >= 1:
            s_pos.points[0].format.fill.solid()
            s_pos.points[0].format.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary)
            s_pos.points[n_pts - 1].format.fill.solid()
            s_pos.points[n_pts - 1].format.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary)
        s_neg.format.fill.solid()
        s_neg.format.fill.fore_color.rgb = _hex_to_rgb(theme.colors.status.red)
        if spec.show_values:
            for sr in (s_pos, s_neg):
                sr.has_data_labels = True
                sr.data_labels.font.name = theme.font.family
                sr.data_labels.font.size = Pt(10)
                sr.data_labels.font.bold = True
                if spec.unit:
                    sr.data_labels.number_format = num_fmt
                    sr.data_labels.number_format_is_linked = False
    elif spec.chart_type in {"pie", "donut"}:
        # 파이/도넛 슬라이스별 테마 팔레트 색상 적용
        if len(chart.series) > 0:
            for p_idx, point in enumerate(chart.series[0].points):
                point.format.fill.solid()
                point.format.fill.fore_color.rgb = _hex_to_rgb(
                    theme.colors.palette[p_idx % len(theme.colors.palette)]
                )
    else:
        for idx, series in enumerate(chart.series):
            color_hex = (
                spec.series[idx].color
                if idx < len(spec.series) and spec.series[idx].color
                else theme.colors.palette[idx % len(theme.colors.palette)]
            )
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = _hex_to_rgb(color_hex)

    # 축 제목 및 값 축 단위 포맷 (파이/도넛 제외)
    if spec.chart_type not in {"pie", "donut"}:
        if spec.x_label:
            chart.category_axis.has_title = True
            t_frame = chart.category_axis.axis_title.text_frame
            t_frame.text = spec.x_label
            t_frame.paragraphs[0].font.name = theme.font.family
            t_frame.paragraphs[0].font.size = Pt(10)
            t_frame.paragraphs[0].font.color.rgb = _hex_to_rgb(theme.colors.muted)
        if spec.y_label:
            chart.value_axis.has_title = True
            t_frame = chart.value_axis.axis_title.text_frame
            t_frame.text = spec.y_label
            t_frame.paragraphs[0].font.name = theme.font.family
            t_frame.paragraphs[0].font.size = Pt(10)
            t_frame.paragraphs[0].font.color.rgb = _hex_to_rgb(theme.colors.muted)
        if spec.unit:
            chart.value_axis.tick_labels.number_format = num_fmt
            chart.value_axis.tick_labels.number_format_is_linked = False

    # 목표 기준선 (편집 가능한 점선 커넥터 + 라벨 배지)
    if spec.target_line is not None and spec.chart_type in {"bar", "stacked_bar", "line"} and all_vals:
        y_max = max(max(all_vals), spec.target_line) * 1.15
        y_min = min(min(all_vals), 0.0)
        span = max(y_max - y_min, 1e-6)
        chart.value_axis.minimum_scale = y_min
        chart.value_axis.maximum_scale = y_max

        # 플롯 영역 근사 상하 좌표 (범례·축 여백 고려)
        plot_top = top_in + (0.68 if chart.has_legend else 0.32)
        plot_bottom = top_in + chart_h - (0.85 if spec.x_label else 0.58)
        ratio = max(0.0, min(1.0, (spec.target_line - y_min) / span))
        line_y = plot_bottom - ratio * (plot_bottom - plot_top)
        line_x1 = chart_x + 0.72
        line_x2 = chart_x + chart_w - 0.18
        _add_connector(
            slide,
            line_x1,
            line_y,
            line_x2,
            line_y,
            theme.colors.status.red,
            width_pt=1.5,
            dashed=True,
        )
        t_txt = f"{spec.target_label}: {spec.target_line:g}{spec.unit}"
        pill_w = min(2.1, max(1.15, len(t_txt) * 0.11 + 0.35))
        tpill = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(line_x2 - pill_w),
            Inches(max(top_in, line_y - 0.30)),
            Inches(pill_w),
            Inches(0.26),
        )
        tpill.adjustments[0] = 0.5
        tpill.fill.solid()
        tpill.fill.fore_color.rgb = _hex_to_rgb(theme.colors.status.red_bg)
        tpill.line.color.rgb = _hex_to_rgb(theme.colors.status.red)
        tpill.line.width = Pt(1.0)
        _set_text(
            tpill,
            t_txt,
            theme.font.family,
            8.5,
            theme.colors.status.red,
            bold=True,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
        )


# ============================================================
# 3. 네이티브 인포그래픽 (편집 가능한 도형 + 텍스트 카드)
# ============================================================
def _add_card_shell(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    tone_hex: str,
    theme: Theme,
    top_bar: bool = True,
) -> None:
    """둥근 사각형 카드 배경과 상단 컬러 액센트 바를 그린다."""
    card = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    card.adjustments[0] = 0.06
    card.fill.solid()
    card.fill.fore_color.rgb = _hex_to_rgb(theme.colors.surface)
    card.line.color.rgb = _hex_to_rgb(theme.colors.border)
    card.line.width = Pt(1.0)

    if top_bar:
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(left + 0.08), Inches(top), Inches(width - 0.16), Inches(0.08)
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = _hex_to_rgb(tone_hex)
        bar.line.fill.background()


def _add_native_infographic(slide, spec: InfographicSpec, theme: Theme, top_in: float = 1.38) -> None:
    """인포그래픽 6종 레이아웃을 PowerPoint 편집 가능 네이티브 도형·텍스트로 생성한다."""
    font_name = theme.font.family
    items = spec.items
    n = len(items)
    avail_h = 5.35

    if spec.layout in {"kpi_cards", "icon_columns"}:
        cols = spec.columns or min(max(n, 1), 4)
        rows_cnt = (n + cols - 1) // cols
        gap_x = 0.24
        gap_y = 0.24
        card_w = (CONTENT_WIDTH - gap_x * (cols - 1)) / cols
        card_h = min(3.4, (avail_h - gap_y * (rows_cnt - 1)) / rows_cnt)
        start_y = top_in + max(0.0, (avail_h - (card_h * rows_cnt + gap_y * (rows_cnt - 1))) / 2.5)

        for idx, item in enumerate(items):
            r, c = divmod(idx, cols)
            x = CONTENT_LEFT + c * (card_w + gap_x)
            y = start_y + r * (card_h + gap_y)
            tone_fg, tone_bg = _tone_colors(item.status, theme)

            _add_card_shell(slide, x, y, card_w, card_h, tone_fg, theme, top_bar=True)

            # 아이콘 배지 도형
            sym = ICON_SYMBOL_MAP.get(item.icon.lower(), "◆")
            icon_box = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x + card_w - 0.68), Inches(y + 0.22), Inches(0.46), Inches(0.46)
            )
            icon_box.adjustments[0] = 0.22
            icon_box.fill.solid()
            icon_box.fill.fore_color.rgb = _hex_to_rgb(tone_bg)
            icon_box.line.fill.background()
            _set_text(icon_box, sym, font_name, 16, tone_fg, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

            # 제목
            tb_title = slide.shapes.add_textbox(Inches(x + 0.20), Inches(y + 0.24), Inches(card_w - 0.95), Inches(0.42))
            _set_text(tb_title, item.title, font_name, 12.5, theme.colors.muted, bold=True)

            # 핵심 수치
            if item.value:
                tb_val = slide.shapes.add_textbox(Inches(x + 0.20), Inches(y + 0.85), Inches(card_w - 0.40), Inches(0.75))
                _set_text(tb_val, item.value, font_name, 30 if cols <= 4 else 24, tone_fg, bold=True)

            # 증감 배지(Pill)
            cur_y = y + 1.72
            if item.delta:
                pill_w = min(card_w - 0.40, max(1.3, len(item.delta) * 0.13 + 0.4))
                pill = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x + 0.20), Inches(cur_y), Inches(pill_w), Inches(0.34)
                )
                pill.adjustments[0] = 0.5
                pill.fill.solid()
                pill.fill.fore_color.rgb = _hex_to_rgb(tone_bg)
                pill.line.fill.background()
                _set_text(pill, item.delta, font_name, 10, tone_fg, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
                cur_y += 0.48

            # 하단 설명
            if item.description:
                tb_desc = slide.shapes.add_textbox(
                    Inches(x + 0.20), Inches(cur_y), Inches(card_w - 0.40), Inches(max(0.6, y + card_h - cur_y - 0.14))
                )
                _set_text(tb_desc, item.description, font_name, 10.5, theme.colors.muted)

    elif spec.layout == "steps":
        arrow_w = 0.32
        gap = 0.10
        card_w = (CONTENT_WIDTH - (n - 1) * (arrow_w + gap * 2)) / max(n, 1)
        card_h = 3.6
        y = top_in + 0.55

        for idx, item in enumerate(items):
            x = CONTENT_LEFT + idx * (card_w + arrow_w + gap * 2)
            tone_fg, _ = _tone_colors(item.status, theme)
            _add_card_shell(slide, x, y, card_w, card_h, tone_fg, theme, top_bar=True)

            tb_step = slide.shapes.add_textbox(Inches(x + 0.16), Inches(y + 0.2), Inches(card_w - 0.32), Inches(0.3))
            _set_text(tb_step, f"STEP {idx + 1:02d}", font_name, 10.5, tone_fg, bold=True)

            tb_t = slide.shapes.add_textbox(Inches(x + 0.16), Inches(y + 0.58), Inches(card_w - 0.32), Inches(0.5))
            _set_text(tb_t, item.title, font_name, 14, theme.colors.text, bold=True)

            if item.value:
                tb_v = slide.shapes.add_textbox(Inches(x + 0.16), Inches(y + 1.15), Inches(card_w - 0.32), Inches(0.4))
                _set_text(tb_v, item.value, font_name, 12.5, tone_fg, bold=True)

            if item.description:
                tb_d = slide.shapes.add_textbox(Inches(x + 0.16), Inches(y + 1.65), Inches(card_w - 0.32), Inches(1.75))
                _set_text(tb_d, item.description, font_name, 11, theme.colors.muted)

            if idx < n - 1:
                arr = slide.shapes.add_shape(
                    MSO_SHAPE.RIGHT_ARROW,
                    Inches(x + card_w + gap),
                    Inches(y + card_h / 2 - 0.18),
                    Inches(arrow_w),
                    Inches(0.36),
                )
                arr.fill.solid()
                arr.fill.fore_color.rgb = _hex_to_rgb(theme.colors.border)
                arr.line.fill.background()

    elif spec.layout == "comparison":
        cols = min(max(n, 2), 3)
        gap = 0.30
        card_w = (CONTENT_WIDTH - gap * (cols - 1)) / cols
        card_h = 4.95
        y = top_in + 0.15

        for idx, item in enumerate(items[:cols]):
            x = CONTENT_LEFT + idx * (card_w + gap)
            tone_fg, _ = _tone_colors(item.status, theme)

            # 카드 외곽
            box = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(card_w), Inches(card_h)
            )
            box.adjustments[0] = 0.04
            box.fill.solid()
            box.fill.fore_color.rgb = _hex_to_rgb(theme.colors.bg)
            box.line.color.rgb = _hex_to_rgb(theme.colors.border)

            # 상단 컬러 헤더
            head = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(card_w), Inches(0.64)
            )
            head.fill.solid()
            head.fill.fore_color.rgb = _hex_to_rgb(tone_fg)
            head.line.fill.background()
            head_txt = f"{item.title}   ({item.value})" if item.value else item.title
            _set_text(head, head_txt, font_name, 14, "#FFFFFF", bold=True, anchor=MSO_ANCHOR.MIDDLE)

            # 설명 + 불릿
            body = slide.shapes.add_textbox(Inches(x + 0.24), Inches(y + 0.84), Inches(card_w - 0.48), Inches(card_h - 1.0))
            tf = body.text_frame
            tf.word_wrap = True
            first = True
            if item.description:
                p = tf.paragraphs[0]
                p.text = item.description
                p.font.name = font_name
                p.font.size = Pt(12)
                p.font.bold = True
                p.font.color.rgb = _hex_to_rgb(theme.colors.text)
                p.space_after = Pt(10)
                first = False

            for b in item.bullets:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                p.text = f"•  {b}"
                p.font.name = font_name
                p.font.size = Pt(11.5)
                p.font.color.rgb = _hex_to_rgb(theme.colors.text)
                p.space_after = Pt(8)

    else:  # banner / checklist
        cols = 1 if spec.layout == "banner" else (2 if n >= 4 else 1)
        rows_cnt = (n + cols - 1) // cols
        gap_x = 0.24
        gap_y = 0.18
        card_w = (CONTENT_WIDTH - gap_x * (cols - 1)) / cols
        card_h = min(1.55, (avail_h - gap_y * (rows_cnt - 1)) / max(rows_cnt, 1))

        for idx, item in enumerate(items):
            r, c = divmod(idx, cols)
            x = CONTENT_LEFT + c * (card_w + gap_x)
            y = top_in + 0.15 + r * (card_h + gap_y)
            tone_fg, tone_bg = _tone_colors(item.status, theme)

            box = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(card_w), Inches(card_h)
            )
            box.adjustments[0] = 0.08
            box.fill.solid()
            box.fill.fore_color.rgb = _hex_to_rgb(tone_bg if spec.layout == "banner" else theme.colors.surface)
            box.line.color.rgb = _hex_to_rgb(theme.colors.border)

            # 좌측 강조 바
            lbar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + 0.06), Inches(0.10), Inches(card_h - 0.12))
            lbar.fill.solid()
            lbar.fill.fore_color.rgb = _hex_to_rgb(tone_fg)
            lbar.line.fill.background()

            title_str = f"{item.title}  ·  {item.value}" if item.value else item.title
            tb = slide.shapes.add_textbox(Inches(x + 0.26), Inches(y + 0.16), Inches(card_w - 0.42), Inches(card_h - 0.28))
            tf = tb.text_frame
            tf.word_wrap = True
            p1 = tf.paragraphs[0]
            p1.text = title_str
            p1.font.name = font_name
            p1.font.size = Pt(13.5)
            p1.font.bold = True
            p1.font.color.rgb = _hex_to_rgb(tone_fg)
            if item.description:
                p2 = tf.add_paragraph()
                p2.text = item.description
                p2.font.name = font_name
                p2.font.size = Pt(11)
                p2.font.color.rgb = _hex_to_rgb(theme.colors.text)
                p2.space_before = Pt(4)


# ============================================================
# 4. 네이티브 일정 (간트·타임라인·캘린더·로드맵 100% 편집 가능)
# ============================================================
def _add_native_gantt(slide, spec: ScheduleSpec, theme: Theme, top_in: float) -> None:
    """네이티브 표(주차·일자·공휴일 음영) + 편집 가능 간트 바 도형·마일스톤·오늘 기준선을 그린다."""
    font_name = theme.font.family
    today = parse_iso_date(spec.today) if spec.today else date.today()
    parsed = [(t, parse_iso_date(t.start), parse_iso_date(t.end)) for t in spec.tasks]
    min_dt = min(s for _, s, _ in parsed)
    max_dt = max(max(e for _, _, e in parsed), min_dt)
    total_days = max((max_dt - min_dt).days + 1, 1)

    kr_hols = get_kr_holidays({min_dt.year, max_dt.year, today.year}) if spec.show_kr_holidays else {}

    # 날짜 컬럼이 너무 많으면(24일 초과) 최대 20개 버킷으로 균등 분할해 표 가독성 유지
    show_day_cols = min(total_days, 20)
    days_per_col = total_days / show_day_cols

    n_rows = len(parsed) + 2  # 주차 행 + 일자 행 + 작업 행
    n_cols = 1 + show_day_cols
    label_col_w = 3.35
    track_w = CONTENT_WIDTH - label_col_w
    day_col_w = track_w / show_day_cols

    header_h = 0.34
    row_h = min(0.76, (4.70 - header_h * 2) / max(len(parsed), 1))
    table_h = header_h * 2 + row_h * len(parsed)

    tbl_shape = slide.shapes.add_table(
        n_rows, n_cols, Inches(CONTENT_LEFT), Inches(top_in), Inches(CONTENT_WIDTH), Inches(table_h)
    )
    table = tbl_shape.table
    table.columns[0].width = Inches(label_col_w)
    for c_i in range(1, n_cols):
        table.columns[c_i].width = Inches(day_col_w)
    table.rows[0].height = Inches(header_h)
    table.rows[1].height = Inches(header_h)
    for r_i in range(2, n_rows):
        table.rows[r_i].height = Inches(row_h)

    # 좌상단 헤더 병합
    table.cell(0, 0).merge(table.cell(1, 0))
    _style_table_cell(
        table.cell(0, 0),
        f"작업명 / 담당  (기준: {today.isoformat()})",
        font_name,
        10.5,
        "#FFFFFF",
        theme.colors.primary,
        bold=True,
        align=PP_ALIGN.LEFT,
    )

    # 주차 헤더 및 일자 헤더
    col_dates: list[date] = [min_dt + timedelta(days=int(i * days_per_col)) for i in range(show_day_cols)]
    week_groups: list[tuple[str, int, int]] = []
    for idx_c, d in enumerate(col_dates):
        wk = iso_week_label(d) if spec.show_iso_week else f"{d.month}월"
        if week_groups and week_groups[-1][0] == wk:
            prev = week_groups[-1]
            week_groups[-1] = (prev[0], prev[1], idx_c)
        else:
            week_groups.append((wk, idx_c, idx_c))

    for wk_lbl, c_start, c_end in week_groups:
        cell = table.cell(0, 1 + c_start)
        if c_end > c_start:
            cell.merge(table.cell(0, 1 + c_end))
        _style_table_cell(cell, wk_lbl, font_name, 9.5, "#FFFFFF", theme.colors.primary, True, PP_ALIGN.CENTER)

    for idx_c, d in enumerate(col_dates):
        is_hol = d in kr_hols
        is_wknd = d.weekday() >= 5
        bg = theme.colors.status.red if is_hol else (theme.colors.accent if not is_wknd else "#475569")
        lbl = f"{d.month}/{d.day}" if (idx_c == 0 or d.day == 1 or show_day_cols < total_days) else str(d.day)
        _style_table_cell(table.cell(1, 1 + idx_c), lbl, font_name, 8.5, "#FFFFFF", bg, True, PP_ALIGN.CENTER)

    # 본문 행(좌측 작업명·담당 + 우측 주말/공휴일 음영)
    for idx_t, (task, _, _) in enumerate(parsed):
        r_i = 2 + idx_t
        row_bg = theme.colors.surface if idx_t % 2 == 1 else theme.colors.bg
        label_cell = table.cell(r_i, 0)
        label_cell.fill.solid()
        label_cell.fill.fore_color.rgb = _hex_to_rgb(row_bg)
        label_cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        label_cell.margin_left = Inches(0.08)
        label_cell.margin_right = Inches(0.06)
        label_cell.margin_top = Inches(0.04)
        label_cell.margin_bottom = Inches(0.04)
        tf = label_cell.text_frame
        tf.word_wrap = True
        p1 = tf.paragraphs[0]
        p1.text = task.name
        p1.font.name = font_name
        p1.font.size = Pt(10)
        p1.font.bold = True
        p1.font.color.rgb = _hex_to_rgb(theme.colors.text)
        p2 = tf.add_paragraph()
        meta = f"{task.owner} · {task.start}~{task.end}" if task.owner else f"{task.start}~{task.end}"
        p2.text = meta
        p2.font.name = font_name
        p2.font.size = Pt(8)
        p2.font.color.rgb = _hex_to_rgb(theme.colors.muted)

        for idx_c, d in enumerate(col_dates):
            cell_bg = theme.colors.status.red_bg if d in kr_hols else ("#EEF2F6" if d.weekday() >= 5 else row_bg)
            _style_table_cell(table.cell(r_i, 1 + idx_c), "", font_name, 8, theme.colors.text, cell_bg)

    # 편집 가능한 간트 막대 도형 & 마일스톤 다이아몬드 오버레이
    track_left = CONTENT_LEFT + label_col_w
    status_hex = {
        "normal": theme.colors.accent,
        "done": theme.colors.status.green,
        "delayed": theme.colors.status.red,
        "risk": theme.colors.status.amber,
        "milestone": theme.colors.status.amber,
    }
    for idx_t, (task, s_dt, e_dt) in enumerate(parsed):
        eff = resolve_effective_status(task, today, spec.highlight_delayed)
        start_ratio = (s_dt - min_dt).days / total_days
        span_ratio = max(((e_dt - s_dt).days + 1) / total_days, 0.04)
        bar_y = top_in + header_h * 2 + idx_t * row_h + (row_h - 0.34) / 2.0

        if task.status == "milestone":
            mx = track_left + min(start_ratio + 0.5 / total_days, 0.98) * track_w
            dm = slide.shapes.add_shape(
                MSO_SHAPE.DIAMOND, Inches(mx - 0.14), Inches(bar_y + 0.03), Inches(0.28), Inches(0.28)
            )
            dm.fill.solid()
            dm.fill.fore_color.rgb = _hex_to_rgb(theme.colors.status.amber)
            dm.line.color.rgb = RGBColor(255, 255, 255)
        else:
            bx = track_left + start_ratio * track_w + 0.03
            bw = max(min(span_ratio * track_w - 0.06, track_left + track_w - bx - 0.03), 0.45)
            bar = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(bx), Inches(bar_y), Inches(bw), Inches(0.34)
            )
            bar.adjustments[0] = 0.25
            bar.fill.solid()
            bar.fill.fore_color.rgb = _hex_to_rgb(status_hex.get(eff, theme.colors.accent))
            bar.line.fill.background()
            txt = f"지연 ({task.progress}%)" if eff == "delayed" else f"{task.progress}%"
            _set_text(bar, txt, font_name, 9, "#FFFFFF", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # 오늘 기준선(빨간 세로 바)
    if min_dt <= today <= max_dt:
        t_ratio = ((today - min_dt).days + 0.5) / total_days
        tx = track_left + t_ratio * track_w
        tline = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(tx),
            Inches(top_in + header_h * 2),
            Inches(0.03),
            Inches(row_h * len(parsed)),
        )
        tline.fill.solid()
        tline.fill.fore_color.rgb = _hex_to_rgb(theme.colors.status.red)
        tline.line.fill.background()

    # 하단 컬러 스와치 범례 (단색 텍스트 대신 실제 상태 색상·모양의 네이티브 도형 + 편집 가능 라벨)
    legend_items: list[tuple[str, str, str | None, str]] = [
        ("rect", theme.colors.accent, None, "진행중"),
        ("rect", theme.colors.status.green, None, "완료"),
        ("rect", theme.colors.status.amber, None, "주의"),
        ("diamond", theme.colors.status.amber, "#FFFFFF", "마일스톤"),
        ("rect", theme.colors.status.red, None, "지연 / 오늘 기준선"),
    ]
    if spec.show_kr_holidays:
        legend_items.append(("rect", theme.colors.status.red_bg, theme.colors.status.red, "공휴일"))
    legend_items.append(("rect", "#EEF2F6", theme.colors.border, "주말"))

    leg_y = min(top_in + table_h + 0.16, 6.64)
    cur_x = CONTENT_LEFT
    for kind, fill_hex, border_hex, label_txt in legend_items:
        sw_size = 0.16
        if kind == "diamond":
            swatch = slide.shapes.add_shape(
                MSO_SHAPE.DIAMOND, Inches(cur_x), Inches(leg_y + 0.04), Inches(sw_size), Inches(sw_size)
            )
        else:
            swatch = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cur_x), Inches(leg_y + 0.04), Inches(sw_size), Inches(sw_size)
            )
            swatch.adjustments[0] = 0.25
        swatch.fill.solid()
        swatch.fill.fore_color.rgb = _hex_to_rgb(fill_hex)
        if border_hex:
            swatch.line.color.rgb = _hex_to_rgb(border_hex)
            swatch.line.width = Pt(1.0)
        else:
            swatch.line.fill.background()

        lbl_w = max(0.68, len(label_txt) * 0.125 + 0.22)
        lbl_box = slide.shapes.add_textbox(
            Inches(cur_x + sw_size + 0.07), Inches(leg_y), Inches(lbl_w), Inches(0.26)
        )
        _set_text(lbl_box, label_txt, font_name, 9.5, theme.colors.text, bold=False, anchor=MSO_ANCHOR.MIDDLE)
        cur_x += sw_size + 0.07 + lbl_w + 0.22


def _add_native_timeline(slide, spec: ScheduleSpec, theme: Theme, top_in: float) -> None:
    """편집 가능한 네이티브 타임라인 카드 목록을 그린다."""
    font_name = theme.font.family
    events = sorted(spec.events, key=lambda ev: ev.date)
    n = max(len(events), 1)
    gap = 0.20
    card_h = min(1.38, (5.2 - gap * (n - 1)) / n)

    # 좌측 수직 연결선
    spine = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(CONTENT_LEFT + 0.18),
        Inches(top_in + 0.3),
        Inches(0.04),
        Inches(max(0.4, n * card_h + (n - 1) * gap - 0.6)),
    )
    spine.fill.solid()
    spine.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary_light)
    spine.line.fill.background()

    for idx, ev in enumerate(events):
        y = top_in + idx * (card_h + gap)
        tone_fg, tone_bg = _tone_colors(ev.status, theme)

        # 노드 원형
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(CONTENT_LEFT + 0.10), Inches(y + card_h / 2 - 0.10), Inches(0.20), Inches(0.20))
        dot.fill.solid()
        dot.fill.fore_color.rgb = _hex_to_rgb(tone_fg)
        dot.line.color.rgb = RGBColor(255, 255, 255)
        dot.line.width = Pt(1.5)

        # 카드 박스
        cx = CONTENT_LEFT + 0.48
        cw = CONTENT_WIDTH - 0.48
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx), Inches(y), Inches(cw), Inches(card_h))
        card.adjustments[0] = 0.08
        card.fill.solid()
        card.fill.fore_color.rgb = _hex_to_rgb(theme.colors.surface)
        card.line.color.rgb = _hex_to_rgb(theme.colors.border)

        lbar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(cx), Inches(y + 0.04), Inches(0.08), Inches(card_h - 0.08))
        lbar.fill.solid()
        lbar.fill.fore_color.rgb = _hex_to_rgb(tone_fg)
        lbar.line.fill.background()

        # 날짜 + ISO 주차 + 카테고리 배지
        dt = parse_iso_date(ev.date)
        date_tb = slide.shapes.add_textbox(Inches(cx + 0.24), Inches(y + 0.14), Inches(1.85), Inches(0.55))
        date_lbl = f"{ev.date}\n{iso_week_label(dt)}" if spec.show_iso_week else ev.date
        _set_text(date_tb, date_lbl, font_name, 11, theme.colors.primary, bold=True)

        pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx + 0.24), Inches(y + 0.78), Inches(1.15), Inches(0.30))
        pill.adjustments[0] = 0.5
        pill.fill.solid()
        pill.fill.fore_color.rgb = _hex_to_rgb(tone_bg)
        pill.line.fill.background()
        _set_text(pill, ev.category, font_name, 9.5, tone_fg, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

        # 제목 + 설명
        body_tb = slide.shapes.add_textbox(Inches(cx + 2.25), Inches(y + 0.16), Inches(cw - 2.45), Inches(card_h - 0.26))
        tf = body_tb.text_frame
        tf.word_wrap = True
        p1 = tf.paragraphs[0]
        p1.text = ev.title
        p1.font.name = font_name
        p1.font.size = Pt(13)
        p1.font.bold = True
        p1.font.color.rgb = _hex_to_rgb(theme.colors.text)
        if ev.description:
            p2 = tf.add_paragraph()
            p2.text = ev.description
            p2.font.name = font_name
            p2.font.size = Pt(10.5)
            p2.font.color.rgb = _hex_to_rgb(theme.colors.muted)
            p2.space_before = Pt(4)


def _add_native_calendar(slide, spec: ScheduleSpec, theme: Theme, top_in: float) -> None:
    """월간 캘린더를 편집 가능한 7열 PowerPoint 네이티브 표로 그린다."""
    font_name = theme.font.family
    today = parse_iso_date(spec.today) if spec.today else date.today()
    if spec.year_month:
        y_s, m_s = spec.year_month.split("-")
        year, month = int(y_s), int(m_s)
    else:
        year, month = today.year, today.month

    kr_hols = get_kr_holidays({year - 1, year, year + 1}) if spec.show_kr_holidays else {}
    ev_map: dict[str, list[str]] = defaultdict(list)
    for ev in spec.events:
        ev_map[ev.date].append(f"• {ev.title}")

    weeks = pycal.Calendar(firstweekday=0).monthdatescalendar(year, month)
    tbl_shape = slide.shapes.add_table(
        len(weeks) + 1, 7, Inches(CONTENT_LEFT), Inches(top_in), Inches(CONTENT_WIDTH), Inches(5.35)
    )
    table = tbl_shape.table
    for i, dow in enumerate(["월", "화", "수", "목", "금", "토", "일"]):
        _style_table_cell(table.cell(0, i), dow, font_name, 10.5, "#FFFFFF", theme.colors.primary, True, PP_ALIGN.CENTER)

    for w_i, week in enumerate(weeks, start=1):
        for d_i, d in enumerate(week):
            in_m = d.month == month
            hol = kr_hols.get(d, "")
            bg = theme.colors.status.red_bg if hol else (theme.colors.bg if in_m else theme.colors.surface)
            fg = theme.colors.status.red if hol else (theme.colors.text if in_m else theme.colors.muted)
            lines = [f"{d.day} {hol}".strip()] + ev_map.get(d.isoformat(), [])
            cell = table.cell(w_i, d_i)
            _style_table_cell(cell, "\n".join(lines), font_name, 8.5, fg, bg, bold=bool(hol), align=PP_ALIGN.LEFT)
            cell.vertical_anchor = MSO_ANCHOR.TOP


def _add_native_roadmap(slide, spec: ScheduleSpec, theme: Theme, top_in: float) -> None:
    """스윔레인 로드맵을 편집 가능한 도형 카드로 그린다."""
    font_name = theme.font.family
    today = parse_iso_date(spec.today) if spec.today else date.today()
    lanes: dict[str, list[Any]] = defaultdict(list)
    for t in spec.tasks:
        lanes[t.group or "기본"].append(t)

    lane_list = list(lanes.items())
    lane_h = min(1.75, (5.2 - 0.16 * max(len(lane_list) - 1, 0)) / max(len(lane_list), 1))
    for l_i, (grp, tasks) in enumerate(lane_list):
        y = top_in + l_i * (lane_h + 0.16)
        head = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(CONTENT_LEFT), Inches(y), Inches(1.85), Inches(lane_h))
        head.fill.solid()
        head.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary_light)
        head.line.color.rgb = _hex_to_rgb(theme.colors.border)
        _set_text(head, f"{grp}\n({len(tasks)}건)", font_name, 11, theme.colors.primary, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)

        area_x = CONTENT_LEFT + 2.00
        area_w = CONTENT_WIDTH - 2.00
        cw = (area_w - 0.14 * max(len(tasks) - 1, 0)) / max(len(tasks), 1)
        for t_i, t in enumerate(tasks):
            eff = resolve_effective_status(t, today, spec.highlight_delayed)
            tone_key = {"done": "green", "delayed": "red", "risk": "amber", "milestone": "amber"}.get(eff, "accent")
            tone_fg, _ = _tone_colors(tone_key, theme)
            cx = area_x + t_i * (cw + 0.14)
            _add_card_shell(slide, cx, y, cw, lane_h, tone_fg, theme, top_bar=True)
            tb = slide.shapes.add_textbox(Inches(cx + 0.12), Inches(y + 0.18), Inches(cw - 0.24), Inches(lane_h - 0.24))
            _set_text(tb, f"{t.name}\n{t.start}~{t.end} ({t.progress}%)", font_name, 9.5, theme.colors.text, bold=True)


def _add_native_schedule(slide, spec: ScheduleSpec, theme: Theme, top_in: float = 1.32) -> None:
    if spec.schedule_type == "gantt":
        _add_native_gantt(slide, spec, theme, top_in=top_in)
    elif spec.schedule_type == "timeline":
        _add_native_timeline(slide, spec, theme, top_in=top_in)
    elif spec.schedule_type == "calendar":
        _add_native_calendar(slide, spec, theme, top_in=top_in)
    elif spec.schedule_type == "roadmap":
        _add_native_roadmap(slide, spec, theme, top_in=top_in)


# ============================================================
# 5. 네이티브 다이어그램 (SVG 좌표 추출 → 편집 가능 도형·화살표·텍스트)
# ============================================================
def _add_native_diagram(
    slide,
    spec: DiagramSpec,
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
    avail_h: float = 5.45,
    settings: Settings | None = None,
) -> None:
    """Mermaid/Graphviz/D2 SVG에서 추출한 좌표로 편집 가능한 PowerPoint 도형·화살표 다이어그램을 생성한다."""
    font_name = theme.font.family
    layout = extract_diagram_layout(spec, theme=theme, settings=settings)
    nodes = layout.get("nodes") or []
    clusters = layout.get("clusters") or []
    edges = layout.get("edges") or []
    edge_labels = layout.get("edge_labels") or []

    # 노드 추출 불가한 특수 다이어그램 유형은 안전 폴백으로 PNG 삽입
    if not nodes:
        png_path, _ = render_diagram(spec, theme=theme, settings=settings)
        _add_picture_fit(slide, png_path, left_in, top_in, width_in, avail_h)
        return

    svg_aspect = max(float(layout.get("aspect") or 1.6), 0.35)
    box_aspect = width_in / max(avail_h, 0.5)
    if svg_aspect >= box_aspect:
        draw_w = width_in
        draw_h = width_in / svg_aspect
    else:
        draw_h = avail_h
        draw_w = avail_h * svg_aspect

    ox = left_in + (width_in - draw_w) / 2.0
    oy = top_in + (avail_h - draw_h) / 2.0

    # 1) 서브그래프 클러스터 배경 박스
    for cl in clusters:
        cx = ox + float(cl["x"]) * draw_w
        cy = oy + float(cl["y"]) * draw_h
        cw = max(float(cl["w"]) * draw_w, 0.6)
        ch = max(float(cl["h"]) * draw_h, 0.5)
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx), Inches(cy), Inches(cw), Inches(ch))
        box.adjustments[0] = 0.04
        box.fill.solid()
        box.fill.fore_color.rgb = _hex_to_rgb(theme.colors.surface)
        box.line.color.rgb = _hex_to_rgb(theme.colors.accent)
        box.line.width = Pt(1.25)
        box.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        if cl.get("title"):
            tb = slide.shapes.add_textbox(Inches(cx + 0.14), Inches(cy + 0.06), Inches(max(cw - 0.28, 1.0)), Inches(0.32))
            _set_text(tb, str(cl["title"]), font_name, 10.5, theme.colors.primary, bold=True)

    # 2) 연결선 / 화살표 (편집 가능 직선 커넥터 세그먼트)
    for edge in edges:
        pts = edge.get("points") or []
        if len(pts) < 2:
            continue
        stroke_hex = edge.get("stroke") or theme.colors.accent
        if stroke_hex.lower() in {"#000000", "#333333"}:
            stroke_hex = theme.colors.accent
        dashed = bool(edge.get("dashed"))
        arrow_end = bool(edge.get("arrow_end", True))
        for i in range(len(pts) - 1):
            x1 = ox + float(pts[i][0]) * draw_w
            y1 = oy + float(pts[i][1]) * draw_h
            x2 = ox + float(pts[i + 1][0]) * draw_w
            y2 = oy + float(pts[i + 1][1]) * draw_h
            if math.hypot(x2 - x1, y2 - y1) < 0.03:
                continue
            _add_connector(
                slide,
                x1,
                y1,
                x2,
                y2,
                color_hex=stroke_hex,
                width_pt=1.75,
                dashed=dashed,
                arrow_end=(arrow_end and i == len(pts) - 2),
            )

    # 3) 노드 도형 + 편집 가능 텍스트
    shape_map = {
        "diamond": MSO_SHAPE.DIAMOND,
        "oval": MSO_SHAPE.OVAL,
        "rect": MSO_SHAPE.RECTANGLE,
        "rounded_rect": MSO_SHAPE.ROUNDED_RECTANGLE,
    }
    for nd in nodes:
        nx = ox + float(nd["x"]) * draw_w
        ny = oy + float(nd["y"]) * draw_h
        nw = max(float(nd["w"]) * draw_w, 0.85)
        nh = max(float(nd["h"]) * draw_h, 0.42)
        shape_kind = str(nd.get("shape", "rounded_rect"))
        mso_shape = shape_map.get(shape_kind, MSO_SHAPE.ROUNDED_RECTANGLE)

        shp = slide.shapes.add_shape(mso_shape, Inches(nx), Inches(ny), Inches(nw), Inches(nh))
        if mso_shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            shp.adjustments[0] = 0.14

        is_decision = shape_kind == "diamond"
        fill_hex = theme.colors.status.amber_bg if is_decision else theme.colors.primary_light
        line_hex = theme.colors.status.amber if is_decision else theme.colors.primary
        txt_hex = theme.colors.text if is_decision else theme.colors.primary

        shp.fill.solid()
        shp.fill.fore_color.rgb = _hex_to_rgb(fill_hex)
        shp.line.color.rgb = _hex_to_rgb(line_hex)
        shp.line.width = Pt(1.5)

        label = str(nd.get("text") or "").strip()
        if label:
            max_line = max((len(ln) for ln in label.splitlines()), default=1)
            font_pt = 10.5 if (nw >= 1.5 and max_line <= 14) else (9.2 if nw >= 1.1 else 8.2)
            tf = shp.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = Inches(0.06)
            tf.margin_right = Inches(0.06)
            tf.margin_top = Inches(0.04)
            tf.margin_bottom = Inches(0.04)
            lines = label.splitlines()
            for l_i, line_txt in enumerate(lines):
                p = tf.paragraphs[0] if l_i == 0 else tf.add_paragraph()
                p.text = line_txt
                p.alignment = PP_ALIGN.CENTER
                p.font.name = font_name
                p.font.size = Pt(font_pt if l_i == 0 else max(font_pt - 1.0, 7.5))
                p.font.bold = l_i == 0
                p.font.color.rgb = _hex_to_rgb(txt_hex if l_i == 0 else theme.colors.muted)

    # 4) 엣지 라벨 배지 (편집 가능 텍스트)
    for el in edge_labels:
        lbl = str(el.get("text") or "").strip()
        if not lbl:
            continue
        lw = max(float(el["w"]) * draw_w + 0.18, min(1.3, len(lbl) * 0.12 + 0.24))
        lh = max(float(el["h"]) * draw_h + 0.06, 0.26)
        cx = ox + (float(el["x"]) + float(el["w"]) / 2.0) * draw_w - lw / 2.0
        cy = oy + (float(el["y"]) + float(el["h"]) / 2.0) * draw_h - lh / 2.0
        pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx), Inches(cy), Inches(lw), Inches(lh))
        pill.adjustments[0] = 0.45
        pill.fill.solid()
        pill.fill.fore_color.rgb = _hex_to_rgb("#FFFFFF")
        pill.line.color.rgb = _hex_to_rgb(theme.colors.border)
        pill.line.width = Pt(0.9)
        _set_text(pill, lbl, font_name, 8.5, theme.colors.text, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


# ============================================================
# 6. 텍스트 분리형 Three.js 3D 슬라이드 (순수 3D PNG + 네이티브 텍스트·콜아웃)
# ============================================================
def _add_native_three(
    slide,
    spec: ThreeSpec,
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
    avail_h: float = 5.45,
    output_dir: Path | None = None,
    settings: Settings | None = None,
    pre_rendered: ThreeRenderResult | None = None,
) -> None:
    """텍스트가 없는 순수 3D 투명 PNG 위에 Three.js 2D 투영 좌표 기반으로 편집 가능 네이티브 텍스트를 배치한다."""
    font_name = theme.font.family
    res = pre_rendered
    if res is None or res.clean_png_path is None:
        res = render_three(
            spec,
            theme=theme,
            output_dir=output_dir,
            settings=settings,
            capture_full_png=False,
            capture_clean=True,
        )
    assert res.clean_png_path is not None

    img_x, img_y, img_w, img_h = _add_picture_fit(slide, res.clean_png_path, left_in, top_in, width_in, avail_h)

    for anc in res.anchors:
        kind = str(anc.get("kind", "callout"))
        col_hex = str(anc.get("color") or theme.colors.primary)
        ax = img_x + float(anc.get("anchor_x", 0.5)) * img_w
        ay = img_y + float(anc.get("anchor_y", 0.5)) * img_h
        bx_n = float(anc.get("box_x", 0.5))
        by_n = float(anc.get("box_y", 0.5))
        bw_n = float(anc.get("box_w", 0.22))
        bh_n = float(anc.get("box_h", 0.11))
        title_txt = str(anc.get("title") or "")
        sub_txt = str(anc.get("subtitle") or "")
        badge_txt = str(anc.get("badge") or "")

        if kind == "callout":
            side = str(anc.get("side", "right"))
            cw = max(bw_n * img_w, 2.95)
            ch = max(bh_n * img_h, 0.92 if sub_txt else 0.60)
            cx = img_x + bx_n * img_w
            cy = max(top_in + 0.04, min(top_in + avail_h - ch - 0.04, img_y + by_n * img_h - ch / 2.0))
            if cx + cw > left_in + width_in:
                cx = left_in + width_in - cw
            if cx < left_in:
                cx = left_in

            # 3D 지점 앵커 점 + 점선 지시선
            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(ax - 0.06), Inches(ay - 0.06), Inches(0.12), Inches(0.12))
            dot.fill.solid()
            dot.fill.fore_color.rgb = _hex_to_rgb(col_hex)
            dot.line.color.rgb = RGBColor(255, 255, 255)
            dot.line.width = Pt(1.2)

            edge_x = cx if side == "right" else (cx + cw)
            edge_y = cy + ch / 2.0
            _add_connector(slide, ax, ay, edge_x, edge_y, col_hex, width_pt=1.35, dashed=True)

            # 편집 가능한 콜아웃 카드 도형
            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx), Inches(cy), Inches(cw), Inches(ch))
            card.adjustments[0] = 0.12
            card.fill.solid()
            card.fill.fore_color.rgb = _hex_to_rgb("#FFFFFF")
            card.line.color.rgb = _hex_to_rgb(theme.colors.border)
            card.line.width = Pt(1.0)

            accent_x = cx if side == "right" else (cx + cw - 0.08)
            abar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(accent_x), Inches(cy + 0.04), Inches(0.08), Inches(ch - 0.08))
            abar.fill.solid()
            abar.fill.fore_color.rgb = _hex_to_rgb(col_hex)
            abar.line.fill.background()

            tb = slide.shapes.add_textbox(
                Inches(cx + (0.16 if side == "right" else 0.10)),
                Inches(cy + 0.06),
                Inches(cw - 0.26),
                Inches(ch - 0.12),
            )
            tf = tb.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            align = PP_ALIGN.LEFT if side == "right" else PP_ALIGN.RIGHT
            first = True
            if badge_txt:
                p = tf.paragraphs[0]
                p.text = badge_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(8.0)
                p.font.bold = True
                p.font.color.rgb = _hex_to_rgb(col_hex)
                first = False
            if title_txt:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                p.text = title_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(11.0)
                p.font.bold = True
                p.font.color.rgb = _hex_to_rgb(theme.colors.text)
            if sub_txt:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                p.text = sub_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(9.0)
                p.font.color.rgb = _hex_to_rgb(theme.colors.muted)

        elif kind == "bar_value":
            pw = max(1.05, min(1.75, len(title_txt) * 0.13 + 0.42))
            ph = 0.46 if sub_txt else 0.32
            px = max(left_in, min(left_in + width_in - pw, img_x + bx_n * img_w - pw / 2.0))
            py = max(top_in, img_y + by_n * img_h - ph)
            pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(px), Inches(py), Inches(pw), Inches(ph))
            pill.adjustments[0] = 0.45
            pill.fill.solid()
            pill.fill.fore_color.rgb = _hex_to_rgb(col_hex)
            pill.line.fill.background()
            txt = f"{title_txt}\n{sub_txt}" if sub_txt else title_txt
            _set_text(pill, txt, font_name, 10.5, "#FFFFFF", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

        elif kind == "bar_category":
            pw = max(0.95, min(1.85, len(title_txt) * 0.12 + 0.36))
            ph = 0.32
            px = max(left_in, min(left_in + width_in - pw, img_x + bx_n * img_w - pw / 2.0))
            py = min(top_in + avail_h - ph, img_y + by_n * img_h)
            box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(px), Inches(py), Inches(pw), Inches(ph))
            box.adjustments[0] = 0.25
            box.fill.solid()
            box.fill.fore_color.rgb = _hex_to_rgb("#FFFFFF")
            box.line.color.rgb = _hex_to_rgb(theme.colors.border)
            box.line.width = Pt(0.9)
            _set_text(box, title_txt, font_name, 10.0, theme.colors.text, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

        elif kind == "target":
            pw = max(1.15, len(title_txt) * 0.11 + 0.36)
            ph = 0.30
            px = min(left_in + width_in - pw, img_x + bx_n * img_w)
            py = max(top_in, min(top_in + avail_h - ph, img_y + by_n * img_h - ph / 2.0))
            tpill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(px), Inches(py), Inches(pw), Inches(ph))
            tpill.adjustments[0] = 0.5
            tpill.fill.solid()
            tpill.fill.fore_color.rgb = _hex_to_rgb(theme.colors.status.red_bg)
            tpill.line.color.rgb = _hex_to_rgb(theme.colors.status.red)
            tpill.line.width = Pt(1.2)
            _set_text(tpill, title_txt, font_name, 9.0, theme.colors.status.red, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

        elif kind == "step":
            cw = max(bw_n * img_w, 1.55)
            ch = 0.86 if sub_txt else 0.62
            cx = max(left_in, min(left_in + width_in - cw, img_x + bx_n * img_w - cw / 2.0))
            cy = min(top_in + avail_h - ch, img_y + by_n * img_h)
            _add_card_shell(slide, cx, cy, cw, ch, col_hex, theme, top_bar=True)
            tb = slide.shapes.add_textbox(Inches(cx + 0.08), Inches(cy + 0.12), Inches(cw - 0.16), Inches(ch - 0.16))
            tf = tb.text_frame
            tf.word_wrap = True
            p1 = tf.paragraphs[0]
            p1.text = f"{badge_txt}  {title_txt}".strip()
            p1.alignment = PP_ALIGN.CENTER
            p1.font.name = font_name
            p1.font.size = Pt(9.5)
            p1.font.bold = True
            p1.font.color.rgb = _hex_to_rgb(theme.colors.text)
            if sub_txt:
                p2 = tf.add_paragraph()
                p2.text = sub_txt
                p2.alignment = PP_ALIGN.CENTER
                p2.font.name = font_name
                p2.font.size = Pt(8.5)
                p2.font.color.rgb = _hex_to_rgb(theme.colors.muted)


# ============================================================
# 7. 네이티브 주석 · 오버레이 · 복합 2단 슬라이드 (텍스트 100% 편집 가능)
# ============================================================
def _add_annotated_image(
    slide,
    image_path: Path,
    annotations: list[dict[str, Any]],
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
    avail_h: float = 5.45,
) -> None:
    """배경 스크린샷·3D 렌더만 이미지로 삽입하고 강조 박스·화살표·번호 콜아웃·지시선 카드는 편집 가능한 네이티브 도형으로 얹는다."""
    font_name = theme.font.family
    with Image.open(image_path) as im:
        px_w, px_h = im.size
    has_side_leaders = any(str(a.get("type", "")).lower() == "leader_callout" for a in annotations)
    if has_side_leaders:
        # 좌/우 편집 가능 콜아웃 카드 여백을 확보해 중앙에 3D/도면 이미지를 배치
        card_col_w = 2.85
        img_box_left = left_in + card_col_w + 0.16
        img_box_w = max(width_in - (card_col_w + 0.16) * 2, 4.2)
        ox, oy, tw, th = _add_picture_fit(slide, image_path, img_box_left, top_in, img_box_w, avail_h)
    else:
        ox, oy, tw, th = _add_picture_fit(slide, image_path, left_in, top_in, width_in, avail_h)
    sx = tw / max(px_w, 1)
    sy = th / max(px_h, 1)

    for idx, ann in enumerate(annotations, start=1):
        kind = str(ann.get("type", "rect")).lower()
        color = str(ann.get("color", theme.colors.status.red))

        if kind == "leader_callout":
            ax = ox + float(ann.get("anchor_x", 0.5)) * tw
            ay = oy + float(ann.get("anchor_y", 0.5)) * th
            side = str(ann.get("side", "right"))
            cw = float(ann.get("box_w", 2.82))
            ch = float(ann.get("box_h", 1.18))
            cx = left_in if side == "left" else (left_in + width_in - cw)
            cy_center = top_in + float(ann.get("box_y_pct", 0.5)) * avail_h
            cy = max(top_in + 0.04, min(top_in + avail_h - ch - 0.04, cy_center - ch / 2.0))

            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(ax - 0.06), Inches(ay - 0.06), Inches(0.12), Inches(0.12))
            dot.fill.solid()
            dot.fill.fore_color.rgb = _hex_to_rgb(color)
            dot.line.color.rgb = RGBColor(255, 255, 255)
            dot.line.width = Pt(1.2)

            edge_x = (cx + cw) if side == "left" else cx
            edge_y = cy + ch / 2.0
            _add_connector(slide, ax, ay, edge_x, edge_y, color, width_pt=1.5, dashed=True)

            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(cx), Inches(cy), Inches(cw), Inches(ch))
            card.adjustments[0] = 0.10
            card.fill.solid()
            card.fill.fore_color.rgb = _hex_to_rgb("#FFFFFF")
            card.line.color.rgb = _hex_to_rgb(theme.colors.border)
            card.line.width = Pt(1.0)

            accent_x = (cx + cw - 0.08) if side == "left" else cx
            abar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(accent_x), Inches(cy + 0.04), Inches(0.08), Inches(ch - 0.08))
            abar.fill.solid()
            abar.fill.fore_color.rgb = _hex_to_rgb(color)
            abar.line.fill.background()

            tb = slide.shapes.add_textbox(
                Inches(cx + (0.10 if side == "left" else 0.16)),
                Inches(cy + 0.06),
                Inches(cw - 0.26),
                Inches(ch - 0.12),
            )
            tf = tb.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            align = PP_ALIGN.RIGHT if side == "left" else PP_ALIGN.LEFT
            first = True
            badge_txt = str(ann.get("badge") or "")
            title_txt = str(ann.get("title") or "")
            sub_txt = str(ann.get("subtitle") or "")
            if badge_txt:
                p = tf.paragraphs[0]
                p.text = badge_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(8.0)
                p.font.bold = True
                p.font.color.rgb = _hex_to_rgb(color)
                first = False
            if title_txt:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                p.text = title_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(11.0)
                p.font.bold = True
                p.font.color.rgb = _hex_to_rgb(theme.colors.text)
            if sub_txt:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                p.text = sub_txt
                p.alignment = align
                p.font.name = font_name
                p.font.size = Pt(8.8)
                p.font.color.rgb = _hex_to_rgb(theme.colors.muted)
            continue

        if kind == "rect" and "bbox" in ann:
            x, y, w, h = [float(v) for v in ann["bbox"]]
            rx, ry, rw, rh = ox + x * sx, oy + y * sy, max(w * sx, 0.15), max(h * sy, 0.15)
            rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(rx), Inches(ry), Inches(rw), Inches(rh))
            rect.fill.background()
            rect.line.color.rgb = _hex_to_rgb(color)
            rect.line.width = Pt(2.25)

            label = ann.get("label")
            if label:
                lbl_s = str(label)
                lw = max(1.0, min(3.2, len(lbl_s) * 0.13 + 0.36))
                lh = 0.30
                ly = max(top_in, ry - lh - 0.04)
                pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(rx), Inches(ly), Inches(lw), Inches(lh))
                pill.adjustments[0] = 0.25
                pill.fill.solid()
                pill.fill.fore_color.rgb = _hex_to_rgb(color)
                pill.line.fill.background()
                _set_text(pill, lbl_s, font_name, 9.5, "#FFFFFF", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

        elif kind == "arrow" and "from" in ann and "to" in ann:
            x1 = ox + float(ann["from"][0]) * sx
            y1 = oy + float(ann["from"][1]) * sy
            x2 = ox + float(ann["to"][0]) * sx
            y2 = oy + float(ann["to"][1]) * sy
            _add_connector(slide, x1, y1, x2, y2, color_hex=color, width_pt=2.5, arrow_end=True)

        elif kind == "callout" and "pos" in ann:
            cx = ox + float(ann["pos"][0]) * sx
            cy = oy + float(ann["pos"][1]) * sy
            num = str(ann.get("number", idx))
            r = 0.18
            badge = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - r), Inches(cy - r), Inches(r * 2), Inches(r * 2))
            badge.fill.solid()
            badge.fill.fore_color.rgb = _hex_to_rgb(color)
            badge.line.color.rgb = RGBColor(255, 255, 255)
            badge.line.width = Pt(1.5)
            _set_text(badge, num, font_name, 10.5, "#FFFFFF", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

            text = ann.get("text")
            if text:
                txt_s = str(text)
                bw = max(1.4, min(3.4, len(txt_s) * 0.12 + 0.45))
                bh = 0.38 if len(txt_s) <= 22 else 0.62
                bx = min(cx + r + 0.08, left_in + width_in - bw)
                by = max(top_in, min(top_in + avail_h - bh, cy - bh / 2.0))
                box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(bx), Inches(by), Inches(bw), Inches(bh))
                box.adjustments[0] = 0.18
                box.fill.solid()
                box.fill.fore_color.rgb = _hex_to_rgb("#FFFFFF")
                box.line.color.rgb = _hex_to_rgb(color)
                box.line.width = Pt(1.25)
                _set_text(box, txt_s, font_name, 9.5, theme.colors.text, bold=True, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)


def _add_image_overlay(
    slide,
    image_path: Path,
    overlay: TextOverlaySpec,
    theme: Theme,
    top_in: float = 1.32,
    left_in: float = CONTENT_LEFT,
    width_in: float = CONTENT_WIDTH,
    avail_h: float = 5.45,
) -> None:
    """배경 이미지 위에 편집 가능한 반투명 도형과 네이티브 제목·부제 텍스트박스를 얹는다."""
    ox, oy, tw, th = _add_picture_fit(slide, image_path, left_in, top_in, width_in, avail_h)
    box_w = min(tw - 0.5, max(5.2, tw * 0.62))
    box_h = 1.35 if overlay.subtitle else 0.88

    if overlay.position == "top":
        bx, by = ox + (tw - box_w) / 2.0, oy + 0.28
    elif overlay.position == "center":
        bx, by = ox + (tw - box_w) / 2.0, oy + (th - box_h) / 2.0
    elif overlay.position == "bottom":
        bx, by = ox + (tw - box_w) / 2.0, oy + th - box_h - 0.28
    else:  # bottom_left
        bx, by = ox + 0.30, oy + th - box_h - 0.30

    scrim = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(bx), Inches(by), Inches(box_w), Inches(box_h))
    scrim.adjustments[0] = 0.12
    scrim.fill.solid()
    scrim.fill.fore_color.rgb = RGBColor(15, 23, 42)
    _set_fill_opacity(scrim, overlay.backdrop_opacity)
    scrim.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(bx + 0.26), Inches(by + 0.14), Inches(box_w - 0.52), Inches(box_h - 0.24))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p1 = tf.paragraphs[0]
    p1.text = overlay.title
    p1.font.name = theme.font.family
    p1.font.size = Pt(22)
    p1.font.bold = True
    p1.font.color.rgb = RGBColor(255, 255, 255)
    if overlay.subtitle:
        p2 = tf.add_paragraph()
        p2.text = overlay.subtitle
        p2.font.name = theme.font.family
        p2.font.size = Pt(13)
        p2.font.color.rgb = RGBColor(226, 232, 240)
        p2.space_before = Pt(6)


def _add_bullets_panel(
    slide,
    title: str | None,
    bullets: list[str],
    theme: Theme,
    left_in: float,
    top_in: float,
    width_in: float,
    height_in: float,
) -> None:
    """편집 가능한 불릿 요약 카드 패널을 생성한다."""
    _add_card_shell(slide, left_in, top_in, width_in, height_in, theme.colors.primary, theme, top_bar=True)
    cur_y = top_in + 0.24
    if title:
        tbox = slide.shapes.add_textbox(Inches(left_in + 0.24), Inches(cur_y), Inches(width_in - 0.48), Inches(0.45))
        _set_text(tbox, title, theme.font.family, 15, theme.colors.primary, bold=True)
        cur_y += 0.52

    body = slide.shapes.add_textbox(
        Inches(left_in + 0.24), Inches(cur_y), Inches(width_in - 0.48), Inches(max(1.0, top_in + height_in - cur_y - 0.20))
    )
    tf = body.text_frame
    tf.word_wrap = True
    for idx, b in enumerate(bullets):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = f"▪  {b}"
        p.font.name = theme.font.family
        p.font.size = Pt(12.5 if len(bullets) <= 6 else 11.0)
        p.font.color.rgb = _hex_to_rgb(theme.colors.text)
        p.space_after = Pt(10)


def _add_split_content(
    slide,
    item: SlideItem,
    theme: Theme,
    top_in: float,
    avail_h: float,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> None:
    """좌측 시각 요소(3D/다이어그램/이미지) + 우측 편집 가능 콘텐츠(표/차트/불릿) 2단 슬라이드를 생성한다."""
    left_x, left_w = CONTENT_LEFT, 5.90
    right_x, right_w = CONTENT_LEFT + 6.20, CONTENT_WIDTH - 6.20

    # 좌측 영역
    if item.three_spec is not None:
        _add_native_three(
            slide, item.three_spec, theme, top_in=top_in, left_in=left_x, width_in=left_w, avail_h=avail_h, output_dir=output_dir, settings=settings
        )
    elif item.diagram_spec is not None:
        _add_native_diagram(
            slide, item.diagram_spec, theme, top_in=top_in, left_in=left_x, width_in=left_w, avail_h=avail_h, settings=settings
        )
    elif item.images:
        img_p = Path(item.images[0])
        if img_p.exists():
            cap_h = 0.36 if item.captions else 0.0
            _add_picture_fit(slide, img_p, left_x, top_in, left_w, avail_h - cap_h)
            if item.captions and item.captions[0]:
                cbox = slide.shapes.add_textbox(Inches(left_x), Inches(top_in + avail_h - 0.32), Inches(left_w), Inches(0.30))
                _set_text(cbox, item.captions[0], theme.font.family, 10, theme.colors.muted, align=PP_ALIGN.CENTER)

    # 우측 영역 (반드시 편집 가능 네이티브 객체)
    if item.table_spec is not None:
        _add_native_table(slide, item.table_spec, theme, top_in=top_in, left_in=right_x, width_in=right_w)
    elif item.chart_spec is not None:
        _add_native_chart(slide, item.chart_spec, theme, top_in=top_in, left_in=right_x, width_in=right_w)
    elif item.bullets or item.right_title:
        _add_bullets_panel(slide, item.right_title, item.bullets, theme, right_x, top_in, right_w, avail_h)


# ============================================================
# 8. 표지·본문 슬라이드 조립 및 단건 빌더
# ============================================================
def _add_cover_slide(
    prs: Presentation,
    title: str,
    subtitle: str | None,
    theme: Theme,
    cover_image: str | None = None,
    cover_overlay_opacity: float = 0.52,
) -> None:
    slide = prs.slides.add_slide(_blank_layout(prs))
    has_bg = bool(cover_image and Path(cover_image).exists())

    if has_bg and cover_image:
        # 풀블리드 배경 이미지 + 반투명 스크림 (제목·부제는 100% 편집 가능 네이티브 텍스트)
        slide.shapes.add_picture(str(Path(cover_image)), Inches(0), Inches(0), width=SLIDE_W, height=SLIDE_H)
        scrim = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), SLIDE_W, SLIDE_H)
        scrim.fill.solid()
        scrim.fill.fore_color.rgb = RGBColor(15, 23, 42)
        _set_fill_opacity(scrim, cover_overlay_opacity)
        scrim.line.fill.background()

    accent_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.45), SLIDE_H)
    accent_bar.fill.solid()
    accent_bar.fill.fore_color.rgb = _hex_to_rgb(theme.colors.accent if has_bg else theme.colors.primary)
    accent_bar.line.fill.background()

    title_color = "#FFFFFF" if has_bg else theme.colors.primary
    sub_color = "#E2E8F0" if has_bg else theme.colors.muted

    title_box = slide.shapes.add_textbox(Inches(1.1), Inches(2.5), Inches(11.4), Inches(1.4))
    _set_text(title_box, title, theme.font.family, 36, title_color, bold=True)

    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(1.1), Inches(4.05), Inches(11.4), Inches(0.8))
        _set_text(sub_box, subtitle, theme.font.family, 18, sub_color)


def _add_content_slide(
    prs: Presentation,
    item: SlideItem,
    theme: Theme,
    output_dir: Path | None = None,
    settings: Settings | None = None,
    three_pre_rendered: ThreeRenderResult | None = None,
) -> None:
    # 긴 네이티브 표는 rows_per_page에 맞춰 여러 슬라이드로 자동 분할
    if item.layout == "native_table" and item.table_spec is not None and item.table_spec.rows_per_page:
        _, all_rows = resolve_table_data(item.table_spec)
        rpp = item.table_spec.rows_per_page
        if len(all_rows) > rpp:
            total_pages = math.ceil(len(all_rows) / rpp)
            for p_idx in range(total_pages):
                chunk = all_rows[p_idx * rpp : (p_idx + 1) * rpp]
                slide = prs.slides.add_slide(_blank_layout(prs))
                page_title = f"{item.title} ({p_idx + 1}/{total_pages})"
                _add_slide_header(slide, page_title, item.subtitle, theme)
                top_y = 1.34 if item.subtitle else 1.08
                _add_native_table(slide, item.table_spec, theme, top_in=top_y, rows_override=chunk)
                _add_attribution_footer(slide, item.attribution, theme)
                if item.notes:
                    slide.notes_slide.notes_text_frame.text = item.notes
            return

    slide = prs.slides.add_slide(_blank_layout(prs))
    _add_slide_header(slide, item.title, item.subtitle, theme)

    top_y = 1.34 if item.subtitle else 1.08
    avail_h = 5.55 if item.attribution else 5.85

    if item.layout == "native_table" and item.table_spec is not None:
        _add_native_table(slide, item.table_spec, theme, top_in=top_y)
    elif item.layout == "native_chart" and item.chart_spec is not None:
        _add_native_chart(slide, item.chart_spec, theme, top_in=top_y)
    elif item.layout == "native_infographic" and item.infographic_spec is not None:
        _add_native_infographic(slide, item.infographic_spec, theme, top_in=top_y)
    elif item.layout == "native_schedule" and item.schedule_spec is not None:
        _add_native_schedule(slide, item.schedule_spec, theme, top_in=top_y)
    elif item.layout == "native_diagram" and item.diagram_spec is not None:
        _add_native_diagram(slide, item.diagram_spec, theme, top_in=top_y, avail_h=avail_h, settings=settings)
    elif item.layout == "native_three" and item.three_spec is not None:
        _add_native_three(
            slide,
            item.three_spec,
            theme,
            top_in=top_y,
            avail_h=avail_h,
            output_dir=output_dir,
            settings=settings,
            pre_rendered=three_pre_rendered,
        )
    elif item.layout == "annotated_image" and item.images:
        img_p = Path(item.images[0])
        if img_p.exists():
            _add_annotated_image(slide, img_p, item.annotations, theme, top_in=top_y, avail_h=avail_h)
    elif item.layout == "image_overlay" and item.images and item.overlay is not None:
        img_p = Path(item.images[0])
        if img_p.exists():
            _add_image_overlay(slide, img_p, item.overlay, theme, top_in=top_y, avail_h=avail_h)
    elif item.layout == "split_content":
        _add_split_content(slide, item, theme, top_in=top_y, avail_h=avail_h, output_dir=output_dir, settings=settings)
    elif item.layout == "title_only" and item.bullets:
        _add_bullets_panel(slide, item.right_title, item.bullets, theme, CONTENT_LEFT, top_y, CONTENT_WIDTH, avail_h)
    elif item.layout == "single" and item.images:
        img_p = Path(item.images[0])
        if img_p.exists():
            cap_h = 0.36 if item.captions else 0.0
            _add_picture_fit(slide, img_p, CONTENT_LEFT, top_y, CONTENT_WIDTH, avail_h - cap_h)
            if item.captions and item.captions[0]:
                cbox = slide.shapes.add_textbox(Inches(CONTENT_LEFT), Inches(top_y + avail_h - 0.32), Inches(CONTENT_WIDTH), Inches(0.30))
                _set_text(cbox, item.captions[0], theme.font.family, 10.5, theme.colors.muted, align=PP_ALIGN.CENTER)
    elif item.layout == "two_column" and item.images:
        boxes = [(CONTENT_LEFT, top_y, 5.95, avail_h), (6.83, top_y, 5.95, avail_h)]
        for idx, img_str in enumerate(item.images[:2]):
            img_p = Path(img_str)
            if img_p.exists():
                left_in, top_in, w, h = boxes[idx]
                _add_picture_fit(slide, img_p, left_in, top_in, w, h - (0.35 if idx < len(item.captions) else 0))
                if idx < len(item.captions) and item.captions[idx]:
                    cbox = slide.shapes.add_textbox(Inches(left_in), Inches(top_in + h - 0.32), Inches(w), Inches(0.3))
                    _set_text(cbox, item.captions[idx], theme.font.family, 10.5, theme.colors.muted, align=PP_ALIGN.CENTER)
    elif item.layout == "grid_2x2" and item.images:
        half_h = (avail_h - 0.25) / 2
        boxes = [
            (CONTENT_LEFT, top_y, 5.95, half_h),
            (6.83, top_y, 5.95, half_h),
            (CONTENT_LEFT, top_y + half_h + 0.25, 5.95, half_h),
            (6.83, top_y + half_h + 0.25, 5.95, half_h),
        ]
        for idx, img_str in enumerate(item.images[:4]):
            img_p = Path(img_str)
            if img_p.exists():
                _add_picture_fit(slide, img_p, *boxes[idx])

    _add_attribution_footer(slide, item.attribution, theme)

    if item.notes:
        notes_slide = slide.notes_slide
        notes_slide.notes_text_frame.text = item.notes


def build_pptx(
    spec: PptxSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """PptxSpec으로 완성된 16:9 PPTX 파일을 생성한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    template = spec.template_path or cfg.general.default_pptx_template
    prs = _new_presentation(template)

    _add_cover_slide(
        prs,
        spec.title,
        spec.subtitle,
        th,
        cover_image=spec.cover_image,
        cover_overlay_opacity=spec.cover_overlay_opacity,
    )
    for item in spec.slides:
        _add_content_slide(prs, item, th, output_dir=output_dir, settings=cfg)

    out_path = allocate_output_path(f"slides_{spec.title}", "pptx", output_dir=output_dir, settings=cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path


def build_single_table_pptx(
    spec: TableSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """단일(또는 페이지 분할된) 네이티브 표가 담긴 편집 가능 PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=spec.title,
        subtitle=spec.subtitle,
        slides=[
            SlideItem(
                title=spec.title,
                subtitle=spec.subtitle,
                layout="native_table",
                table_spec=spec,
                attribution=spec.footnote,
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_single_chart_pptx(
    spec: ChartSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """단일 네이티브 차트가 담긴 편집 가능 PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=spec.title,
        subtitle=spec.subtitle,
        slides=[
            SlideItem(
                title=spec.title,
                subtitle=spec.subtitle,
                layout="native_chart",
                chart_spec=spec,
                attribution=spec.footnote,
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_single_infographic_pptx(
    spec: InfographicSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """단일 네이티브 인포그래픽 도형 슬라이드가 담긴 편집 가능 PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=spec.title,
        subtitle=spec.subtitle,
        slides=[
            SlideItem(
                title=spec.title,
                subtitle=spec.subtitle,
                layout="native_infographic",
                infographic_spec=spec,
                attribution=spec.footnote,
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_single_schedule_pptx(
    spec: ScheduleSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """단일 네이티브 일정 슬라이드가 담긴 편집 가능 PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=spec.title,
        subtitle=spec.subtitle,
        slides=[
            SlideItem(
                title=spec.title,
                subtitle=spec.subtitle,
                layout="native_schedule",
                schedule_spec=spec,
                attribution=spec.footnote,
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_single_diagram_pptx(
    spec: DiagramSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """단일 네이티브 다이어그램(도형·커넥터·텍스트) 슬라이드가 담긴 편집 가능 PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=spec.title,
        subtitle=spec.subtitle,
        slides=[
            SlideItem(
                title=spec.title,
                subtitle=spec.subtitle,
                layout="native_diagram",
                diagram_spec=spec,
                attribution=spec.footnote,
                notes="편집 가능한 PowerPoint 네이티브 다이어그램 (도형·화살표·텍스트 직접 수정 가능)",
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_single_three_pptx(
    spec: ThreeSpec,
    render_result: ThreeRenderResult | None = None,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """텍스트 분리형 Three.js 3D(순수 3D PNG + 편집 가능 네이티브 텍스트·콜아웃) PPTX를 생성한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    prs = _new_presentation(cfg.general.default_pptx_template)
    resolved_spec = render_result.spec if render_result is not None else spec

    _add_cover_slide(prs, resolved_spec.title, resolved_spec.subtitle, th)
    _add_content_slide(
        prs,
        SlideItem(
            title=resolved_spec.title,
            subtitle=resolved_spec.subtitle,
            layout="native_three",
            three_spec=resolved_spec,
            attribution=resolved_spec.footnote,
            notes="3D 배경(투명 PNG)과 편집 가능한 네이티브 텍스트/콜아웃이 분리된 슬라이드",
        ),
        th,
        output_dir=output_dir,
        settings=cfg,
        three_pre_rendered=render_result,
    )
    out_path = allocate_output_path(f"slides_three_{resolved_spec.title}", "pptx", output_dir=output_dir, settings=cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path


def build_annotated_image_pptx(
    image_path: Path,
    annotations: list[dict[str, Any]],
    title: str = "스크린샷 주석",
    subtitle: str | None = None,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """원본 스크린샷 + 편집 가능한 네이티브 주석 도형(박스·화살표·콜아웃) PPTX를 생성한다."""
    pptx_spec = PptxSpec(
        title=title,
        subtitle=subtitle,
        slides=[
            SlideItem(
                title=title,
                subtitle=subtitle,
                layout="annotated_image",
                images=[str(image_path)],
                annotations=annotations,
                notes="배경 스크린샷 위의 강조 박스·화살표·콜아웃 문구를 PowerPoint에서 직접 편집 가능",
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_overlay_image_pptx(
    image_path: Path,
    overlay: TextOverlaySpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """배경 이미지 + 편집 가능한 네이티브 제목·부제 오버레이 PPTX(표지 포함)를 생성한다."""
    pptx_spec = PptxSpec(
        title=overlay.title,
        subtitle=overlay.subtitle,
        cover_image=str(image_path),
        cover_overlay_opacity=overlay.backdrop_opacity,
        slides=[
            SlideItem(
                title=overlay.title,
                subtitle=overlay.subtitle,
                layout="image_overlay",
                images=[str(image_path)],
                overlay=overlay,
                notes="배경 이미지와 제목·부제 텍스트박스가 분리되어 PowerPoint에서 직접 수정 가능",
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)


def build_mockup_pptx(
    mockup_image_path: Path,
    title: str | None = None,
    subtitle: str | None = None,
    caption: str | None = None,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """텍스트 없는 목업 이미지 + 편집 가능한 네이티브 제목·캡션 PPTX를 생성한다."""
    slide_title = title or "화면 목업"
    pptx_spec = PptxSpec(
        title=slide_title,
        subtitle=subtitle,
        slides=[
            SlideItem(
                title=slide_title,
                subtitle=subtitle,
                layout="single",
                images=[str(mockup_image_path)],
                captions=[caption] if caption else [],
                notes="목업 프레임 이미지와 제목·캡션 텍스트가 분리된 편집 가능 슬라이드",
            )
        ],
    )
    return build_pptx(pptx_spec, theme=theme, output_dir=output_dir, settings=settings)
