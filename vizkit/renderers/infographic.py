"""인포그래픽(Infographic) 렌더러: KPI 카드, 아이콘 컬럼, 단계, 비교, 배너, 체크리스트."""

from __future__ import annotations

from pathlib import Path

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import OverflowReport, render_template_to_png
from vizkit.schemas.specs import InfographicSpec
from vizkit.theme.loader import Theme, load_theme


def _resolve_columns(spec: InfographicSpec) -> int:
    if spec.columns is not None:
        return spec.columns
    count = len(spec.items)
    if spec.layout == "comparison":
        return min(max(count, 2), 3)
    if spec.layout == "checklist":
        return 2 if count >= 4 else 1
    if count <= 4:
        return count
    return 4


def render_infographic(
    spec: InfographicSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, OverflowReport]:
    """InfographicSpec을 고해상도 PNG로 렌더링한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    cols = _resolve_columns(spec)

    out_path = allocate_output_path(
        f"infographic_{spec.layout}_{spec.title}",
        "png",
        output_dir=output_dir,
        settings=cfg,
    )
    report = render_template_to_png(
        template_name="infographic.html",
        context={
            "title": spec.title,
            "subtitle": spec.subtitle,
            "footnote": spec.footnote,
            "layout": spec.layout,
            "items": spec.items,
            "cols": cols,
        },
        theme=th,
        output_path=out_path,
        width=spec.width,
        device_scale_factor=spec.scale,
        transparent=spec.transparent,
        check_overflow=cfg.qa.check_overflow,
    )
    return out_path, report
