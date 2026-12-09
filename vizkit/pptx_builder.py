"""python-pptx 기반 16:9 슬라이드 조립 및 편집 가능한 네이티브 표·차트·인포그래픽·일정 생성기."""

from __future__ import annotations

import calendar as pycal
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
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
from vizkit.schemas.specs import (
    ChartSpec,
    InfographicSpec,
    PptxSpec,
    ScheduleSpec,
    SlideItem,
    TableSpec,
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


def _add_picture_fit(slide, image_path: Path, left: float, top: float, max_w: float, max_h: float) -> None:
    """이미지 원본 비율을 유지하면서 지정 박스 중앙에 맞춰 삽입한다."""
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


def _add_native_table(slide, spec: TableSpec, theme: Theme, top_in: float = 1.32) -> None:
    """편집 가능한 PowerPoint 네이티브 표를 슬라이드에 추가한다."""
    columns, rows = resolve_table_data(spec)
    has_groups, group_headers = _build_group_headers(columns)
    header_rows = 2 if has_groups else 1
    n_rows = len(rows) + header_rows
    n_cols = len(columns)

    max_table_h = 5.45
    est_h = min(max_table_h, 0.46 * header_rows + 0.56 * max(len(rows), 1))
    shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(CONTENT_LEFT),
        Inches(top_in),
        Inches(CONTENT_WIDTH),
        Inches(est_h),
    )
    table = shape.table
    font_name = theme.font.family

    # 열 너비 적용
    for idx, col_w in enumerate(_parse_col_widths(columns, CONTENT_WIDTH)):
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
def _add_native_heatmap_table(slide, spec: ChartSpec, theme: Theme, top_in: float) -> None:
    """5×5 리스크 매트릭스 등 히트맵을 편집 가능한 PowerPoint 컬러 표로 생성한다."""
    n_rows = len(spec.y_labels) + 1
    n_cols = len(spec.categories) + 1
    shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(CONTENT_LEFT + 1.2),
        Inches(top_in + 0.1),
        Inches(9.8),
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


def _add_native_chart(slide, spec: ChartSpec, theme: Theme, top_in: float = 1.32) -> None:
    """편집 가능한 PowerPoint 네이티브 차트를 슬라이드에 추가한다."""
    if spec.chart_type == "heatmap":
        _add_native_heatmap_table(slide, spec, theme, top_in=top_in)
        return

    chart_data = CategoryChartData()
    chart_data.categories = spec.categories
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
        "waterfall": XL_CHART_TYPE.COLUMN_CLUSTERED,
    }
    xl_type = type_map.get(spec.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)

    chart_shape = slide.shapes.add_chart(
        xl_type,
        Inches(CONTENT_LEFT + 0.1),
        Inches(top_in),
        Inches(CONTENT_WIDTH - 0.2),
        Inches(5.35),
        chart_data,
    )
    chart = chart_shape.chart
    chart.font.name = theme.font.family
    chart.font.size = Pt(11)
    chart.has_legend = len(spec.series) > 1 or spec.chart_type in {"pie", "donut"}
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False

    plot = chart.plots[0]
    plot.has_data_labels = spec.show_values
    if spec.show_values:
        dl = plot.data_labels
        dl.font.name = theme.font.family
        dl.font.size = Pt(10)
        dl.font.bold = True

    for idx, series in enumerate(chart.series):
        color_hex = (
            spec.series[idx].color
            if idx < len(spec.series) and spec.series[idx].color
            else theme.colors.palette[idx % len(theme.colors.palette)]
        )
        if spec.chart_type not in {"pie", "donut"}:
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = _hex_to_rgb(color_hex)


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

    # 하단 범례 텍스트
    leg_box = slide.shapes.add_textbox(Inches(CONTENT_LEFT), Inches(top_in + table_h + 0.14), Inches(CONTENT_WIDTH), Inches(0.3))
    _set_text(
        leg_box,
        "■ 진행중(파랑)   ■ 완료(초록)   ■ 주의·마일스톤(주황)   ■ 지연·오늘 기준선(빨강)   ■ 공휴일(연분홍)",
        font_name,
        9.5,
        theme.colors.muted,
    )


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
# 5. 표지·본문 슬라이드 조립 및 단건 빌더
# ============================================================
def _add_cover_slide(prs: Presentation, title: str, subtitle: str | None, theme: Theme) -> None:
    slide = prs.slides.add_slide(_blank_layout(prs))
    accent_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.45), SLIDE_H)
    accent_bar.fill.solid()
    accent_bar.fill.fore_color.rgb = _hex_to_rgb(theme.colors.primary)
    accent_bar.line.fill.background()

    title_box = slide.shapes.add_textbox(Inches(1.1), Inches(2.5), Inches(11.4), Inches(1.4))
    _set_text(title_box, title, theme.font.family, 36, theme.colors.primary, bold=True)

    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(1.1), Inches(4.05), Inches(11.4), Inches(0.8))
        _set_text(sub_box, subtitle, theme.font.family, 18, theme.colors.muted)


def _add_content_slide(prs: Presentation, item: SlideItem, theme: Theme) -> None:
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
    elif item.layout == "single" and item.images:
        img_p = Path(item.images[0])
        if img_p.exists():
            _add_picture_fit(slide, img_p, CONTENT_LEFT, top_y, CONTENT_WIDTH, avail_h)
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

    _add_cover_slide(prs, spec.title, spec.subtitle, th)
    for item in spec.slides:
        _add_content_slide(prs, item, th)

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
    """단일 네이티브 표가 담긴 편집 가능 PPTX를 생성한다."""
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
