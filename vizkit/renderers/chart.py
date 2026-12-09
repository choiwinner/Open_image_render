"""차트(Chart) 렌더러: matplotlib + koreanize-matplotlib (seaborn 스타일 금지) 및 plotly+kaleido."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

# 헤드리스 PNG 렌더링을 위해 Agg 백엔드 고정
matplotlib.use("Agg")

import koreanize_matplotlib  # noqa: E402, F401 - 사용자 규칙: matplotlib 한글 폰트 설정 필수
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from vizkit.config import Settings, load_settings  # noqa: E402
from vizkit.manifest import allocate_output_path  # noqa: E402
from vizkit.schemas.specs import ChartSpec  # noqa: E402
from vizkit.theme.loader import Theme, load_theme  # noqa: E402


def _series_colors(spec: ChartSpec, theme: Theme) -> list[str]:
    palette = theme.colors.palette
    colors: list[str] = []
    for idx, s in enumerate(spec.series):
        colors.append(s.color if s.color else palette[idx % len(palette)])
    return colors


def _format_val(val: float, unit: str) -> str:
    txt = f"{int(val):,}" if float(val).is_integer() else f"{val:,.1f}"
    return f"{txt}{unit}"


def _render_matplotlib(spec: ChartSpec, theme: Theme, output_path: Path) -> Path:
    """matplotlib + koreanize-matplotlib 기반 고해상도 차트 렌더링(seaborn 미사용)."""
    px_w, px_h = theme.slide_sizes.get(spec.size_preset, [1920, 1080])
    dpi = 150
    fig_w = max(px_w / dpi, 5.5)
    fig_h = max(px_h / dpi, 3.8)
    if spec.chart_type == "sparkline":
        fig_h = max(fig_h * 0.45, 2.4)

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)
    fig.patch.set_facecolor(theme.colors.bg)
    ax.set_facecolor(theme.colors.bg)

    text_color = theme.colors.text
    muted_color = theme.colors.muted
    border_color = theme.colors.border
    colors = _series_colors(spec, theme)

    # 기본 스파인/눈금 정리 (seaborn 스타일 미사용, 순수 matplotlib API만 사용)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(border_color)
    ax.spines["bottom"].set_color(border_color)
    ax.tick_params(colors=text_color, labelsize=11)

    ctype = spec.chart_type
    cats = spec.categories

    if ctype == "bar":
        x = np.arange(len(cats))
        n_series = max(len(spec.series), 1)
        bar_w = min(0.72 / n_series, 0.42)
        for i, s in enumerate(spec.series):
            offset = (i - (n_series - 1) / 2) * bar_w
            bars = ax.bar(x + offset, s.values, width=bar_w * 0.92, label=s.name, color=colors[i], zorder=3)
            if spec.show_values:
                for b in bars:
                    h = b.get_height()
                    ax.text(
                        b.get_x() + b.get_width() / 2,
                        h,
                        _format_val(h, spec.unit),
                        ha="center",
                        va="bottom",
                        fontsize=10,
                        color=text_color,
                        fontweight="bold",
                    )
        ax.set_xticks(x)
        ax.set_xticklabels(cats)
        ax.grid(axis="y", color=border_color, linestyle="--", alpha=0.55, zorder=0)

    elif ctype == "stacked_bar":
        x = np.arange(len(cats))
        bottom = np.zeros(len(cats))
        for i, s in enumerate(spec.series):
            vals = np.array(s.values, dtype=float)
            bars = ax.bar(x, vals, bottom=bottom, width=0.55, label=s.name, color=colors[i], zorder=3)
            if spec.show_values:
                for idx_b, b in enumerate(bars):
                    if vals[idx_b] > 0:
                        ax.text(
                            b.get_x() + b.get_width() / 2,
                            bottom[idx_b] + vals[idx_b] / 2,
                            _format_val(vals[idx_b], spec.unit),
                            ha="center",
                            va="center",
                            fontsize=9.5,
                            color="#FFFFFF",
                            fontweight="bold",
                        )
            bottom += vals
        ax.set_xticks(x)
        ax.set_xticklabels(cats)
        ax.grid(axis="y", color=border_color, linestyle="--", alpha=0.55, zorder=0)

    elif ctype == "barh":
        y = np.arange(len(cats))
        n_series = max(len(spec.series), 1)
        bar_h = min(0.72 / n_series, 0.42)
        for i, s in enumerate(spec.series):
            offset = (i - (n_series - 1) / 2) * bar_h
            bars = ax.barh(y + offset, s.values, height=bar_h * 0.9, label=s.name, color=colors[i], zorder=3)
            if spec.show_values:
                for b in bars:
                    w = b.get_width()
                    ax.text(
                        w,
                        b.get_y() + b.get_height() / 2,
                        f" {_format_val(w, spec.unit)}",
                        ha="left",
                        va="center",
                        fontsize=10,
                        color=text_color,
                        fontweight="bold",
                    )
        ax.set_yticks(y)
        ax.set_yticklabels(cats)
        ax.invert_yaxis()
        ax.grid(axis="x", color=border_color, linestyle="--", alpha=0.55, zorder=0)

    elif ctype in {"line", "sparkline"}:
        x = np.arange(len(cats))
        for i, s in enumerate(spec.series):
            ax.plot(
                x,
                s.values,
                marker="o",
                linewidth=2.8 if ctype == "line" else 3.2,
                markersize=6 if ctype == "line" else 5,
                label=s.name,
                color=colors[i],
                zorder=3,
            )
            if ctype == "sparkline":
                ax.fill_between(x, s.values, color=colors[i], alpha=0.14)
            if spec.show_values:
                for xi, yi in zip(x, s.values):
                    ax.annotate(
                        _format_val(yi, spec.unit),
                        (xi, yi),
                        textcoords="offset points",
                        xytext=(0, 8),
                        ha="center",
                        fontsize=9.5,
                        color=text_color,
                        fontweight="bold",
                    )
        ax.set_xticks(x)
        ax.set_xticklabels(cats)
        ax.grid(axis="y", color=border_color, linestyle="--", alpha=0.55, zorder=0)
        if ctype == "sparkline":
            ax.spines["left"].set_visible(False)
            ax.set_yticks([])

    elif ctype in {"pie", "donut"}:
        if not spec.series:
            raise ValueError("pie/donut 차트에는 최소 1개의 series가 필요합니다.")
        vals = spec.series[0].values
        wedge_colors = [theme.colors.palette[i % len(theme.colors.palette)] for i in range(len(vals))]
        wedgeprops: dict[str, Any] = {"edgecolor": theme.colors.bg, "linewidth": 2}
        if ctype == "donut":
            wedgeprops["width"] = 0.44
        wedges, texts, autotexts = ax.pie(
            vals,
            labels=cats,
            colors=wedge_colors,
            autopct="%1.1f%%" if spec.show_values else None,
            startangle=90,
            counterclock=False,
            wedgeprops=wedgeprops,
            pctdistance=0.76 if ctype == "donut" else 0.62,
            textprops={"color": text_color, "fontsize": 11},
        )
        for at in autotexts:
            at.set_color("#FFFFFF")
            at.set_fontweight("bold")
        if ctype == "donut":
            total = sum(vals)
            ax.text(
                0,
                0,
                f"합계\n{_format_val(total, spec.unit)}",
                ha="center",
                va="center",
                fontsize=14,
                fontweight="bold",
                color=theme.colors.primary,
            )
        ax.axis("equal")

    elif ctype == "heatmap":
        mat = np.array(spec.matrix, dtype=float)
        if mat.ndim != 2:
            raise ValueError("heatmap 차트는 2차원 matrix 필드가 필요합니다.")
        im = ax.imshow(mat, cmap="YlOrRd", aspect="auto")
        ax.set_xticks(np.arange(len(cats)))
        ax.set_xticklabels(cats)
        ax.set_yticks(np.arange(len(spec.y_labels)))
        ax.set_yticklabels(spec.y_labels)
        if spec.show_values:
            threshold = (mat.max() + mat.min()) / 2.0
            for r in range(mat.shape[0]):
                for c in range(mat.shape[1]):
                    v = mat[r, c]
                    ax.text(
                        c,
                        r,
                        _format_val(v, spec.unit),
                        ha="center",
                        va="center",
                        color="#FFFFFF" if v > threshold else text_color,
                        fontsize=11,
                        fontweight="bold",
                    )
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.ax.tick_params(colors=text_color)

    elif ctype == "waterfall":
        if not spec.series:
            raise ValueError("waterfall 차트에는 최소 1개의 series가 필요합니다.")
        vals = spec.series[0].values
        x = np.arange(len(cats))
        running = 0.0
        bottoms: list[float] = []
        bar_colors: list[str] = []
        for idx_w, v in enumerate(vals):
            is_last_total = idx_w == len(vals) - 1 and cats[idx_w] in {"합계", "총계", "최종", "Total"}
            if is_last_total:
                bottoms.append(0.0)
                bar_colors.append(theme.colors.primary)
            else:
                bottoms.append(running if v >= 0 else running + v)
                running += v
                bar_colors.append(
                    theme.colors.status.green if v >= 0 else theme.colors.status.red
                )
        heights = [abs(v) for v in vals]
        bars = ax.bar(x, heights, bottom=bottoms, color=bar_colors, width=0.55, zorder=3)
        if spec.show_values:
            for b, raw_v in zip(bars, vals):
                top_y = b.get_y() + b.get_height()
                sign = "+" if raw_v > 0 else ""
                ax.text(
                    b.get_x() + b.get_width() / 2,
                    top_y,
                    f"{sign}{_format_val(raw_v, spec.unit)}",
                    ha="center",
                    va="bottom",
                    fontsize=10,
                    fontweight="bold",
                    color=text_color,
                )
        ax.set_xticks(x)
        ax.set_xticklabels(cats)
        ax.axhline(0, color=border_color, linewidth=1)
        ax.grid(axis="y", color=border_color, linestyle="--", alpha=0.55, zorder=0)

    # 목표 기준선
    if spec.target_line is not None and ctype in {"bar", "stacked_bar", "line", "waterfall"}:
        ax.axhline(
            spec.target_line,
            color=theme.colors.status.red,
            linestyle="--",
            linewidth=1.8,
            label=f"{spec.target_label} ({_format_val(spec.target_line, spec.unit)})",
            zorder=4,
        )

    if spec.x_label:
        ax.set_xlabel(spec.x_label, fontsize=11, color=text_color, labelpad=8)
    if spec.y_label:
        ax.set_ylabel(spec.y_label, fontsize=11, color=text_color, labelpad=8)

    if len(spec.series) > 1 or spec.target_line is not None:
        if ctype not in {"pie", "donut", "heatmap"}:
            leg = ax.legend(
                frameon=False,
                loc="lower right",
                bbox_to_anchor=(1.0, 1.02),
                ncol=min(len(spec.series) + (1 if spec.target_line is not None else 0), 4),
                fontsize=10,
            )
            for txt in leg.get_texts():
                txt.set_color(text_color)

    if ctype in {"bar", "stacked_bar", "line", "waterfall"}:
        ax.margins(y=0.14)

    # 제목·부제·각주
    fig.suptitle(
        spec.title,
        x=0.04,
        y=0.96,
        ha="left",
        fontsize=17,
        fontweight="bold",
        color=theme.colors.primary,
    )
    if spec.subtitle:
        fig.text(0.04, 0.90, spec.subtitle, ha="left", fontsize=11, color=muted_color)
    if spec.footnote:
        fig.text(0.04, 0.02, spec.footnote, ha="left", fontsize=9, color=muted_color)

    top_margin = 0.84 if spec.subtitle else 0.88
    bottom_margin = 0.14 if spec.footnote else 0.10
    left_margin = 0.16 if ctype in {"heatmap", "barh"} else 0.09
    fig.subplots_adjust(left=left_margin, right=0.96, top=top_margin, bottom=bottom_margin)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=dpi, facecolor=theme.colors.bg)
    plt.close(fig)
    return output_path


def _render_plotly(spec: ChartSpec, theme: Theme, output_path: Path) -> Path:
    """plotly + kaleido 기반 정적 PNG 차트 렌더링."""
    import plotly.graph_objects as go

    px_w, px_h = theme.slide_sizes.get(spec.size_preset, [1920, 1080])
    colors = _series_colors(spec, theme)
    fig = go.Figure()

    if spec.chart_type in {"bar", "stacked_bar"}:
        for i, s in enumerate(spec.series):
            fig.add_trace(
                go.Bar(
                    name=s.name,
                    x=spec.categories,
                    y=s.values,
                    marker_color=colors[i],
                    text=[_format_val(v, spec.unit) for v in s.values] if spec.show_values else None,
                    textposition="outside" if spec.chart_type == "bar" else "inside",
                )
            )
        if spec.chart_type == "stacked_bar":
            fig.update_layout(barmode="stack")
    elif spec.chart_type == "barh":
        for i, s in enumerate(spec.series):
            fig.add_trace(
                go.Bar(
                    name=s.name,
                    x=s.values,
                    y=spec.categories,
                    orientation="h",
                    marker_color=colors[i],
                )
            )
    elif spec.chart_type in {"line", "sparkline"}:
        for i, s in enumerate(spec.series):
            fig.add_trace(
                go.Scatter(
                    name=s.name,
                    x=spec.categories,
                    y=s.values,
                    mode="lines+markers+text" if spec.show_values else "lines+markers",
                    line={"color": colors[i], "width": 3},
                    text=[_format_val(v, spec.unit) for v in s.values] if spec.show_values else None,
                    textposition="top center",
                )
            )
    elif spec.chart_type in {"pie", "donut"}:
        vals = spec.series[0].values
        fig.add_trace(
            go.Pie(
                labels=spec.categories,
                values=vals,
                hole=0.45 if spec.chart_type == "donut" else 0.0,
                marker={"colors": theme.colors.palette},
            )
        )
    elif spec.chart_type == "heatmap":
        fig.add_trace(
            go.Heatmap(
                z=spec.matrix,
                x=spec.categories,
                y=spec.y_labels,
                colorscale="YlOrRd",
                texttemplate="%{z}" + spec.unit,
            )
        )
    elif spec.chart_type == "waterfall":
        vals = spec.series[0].values
        measures = [
            "total" if (i == len(vals) - 1 and spec.categories[i] in {"합계", "총계", "최종", "Total"}) else "relative"
            for i in range(len(vals))
        ]
        fig.add_trace(
            go.Waterfall(
                x=spec.categories,
                y=vals,
                measure=measures,
                increasing={"marker": {"color": theme.colors.status.green}},
                decreasing={"marker": {"color": theme.colors.status.red}},
                totals={"marker": {"color": theme.colors.primary}},
            )
        )

    if spec.target_line is not None and spec.chart_type in {"bar", "stacked_bar", "line"}:
        fig.add_hline(
            y=spec.target_line,
            line_dash="dash",
            line_color=theme.colors.status.red,
            annotation_text=f"{spec.target_label} ({_format_val(spec.target_line, spec.unit)})",
        )

    title_text = spec.title + (f"<br><sup>{spec.subtitle}</sup>" if spec.subtitle else "")
    fig.update_layout(
        title={"text": title_text, "font": {"size": 22, "color": theme.colors.primary}},
        font={"family": f"{theme.font.family}, Malgun Gothic, sans-serif", "color": theme.colors.text},
        paper_bgcolor=theme.colors.bg,
        plot_bgcolor=theme.colors.bg,
        width=int(px_w * 0.75),
        height=int(px_h * 0.75),
        margin={"l": 70, "r": 40, "t": 95, "b": 70},
        xaxis_title=spec.x_label,
        yaxis_title=spec.y_label,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_image(str(output_path), scale=2)
    return output_path


def render_chart(
    spec: ChartSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """ChartSpec을 PNG 차트 이미지로 렌더링한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    out_path = allocate_output_path(f"chart_{spec.title}", "png", output_dir=output_dir, settings=cfg)

    if spec.engine == "plotly":
        return _render_plotly(spec, th, out_path)
    return _render_matplotlib(spec, th, out_path)
