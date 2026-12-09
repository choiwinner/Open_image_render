"""표지·요약용 3D 막대 그래프 렌더러(kpi_bars_3d)."""

from __future__ import annotations

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_lighting import (  # noqa: E402
    configure_render,
    make_principled_material,
    parse_cli_args,
    reset_scene,
    setup_isometric_camera,
    setup_studio_lighting,
)


def build_kpi_bars(values: list[float], colors: list[str]) -> None:
    """수치 목록을 아이소메트릭 3D 막대와 받침 플랫폼으로 구성한다."""
    if not values:
        values = [62, 78, 86, 94]
    max_v = max(max(values), 1.0)
    n = len(values)
    spacing = 0.72
    total_w = (n - 1) * spacing

    # 받침 판
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.06))
    plate = bpy.context.active_object
    plate.scale = (total_w / 2.0 + 0.85, 0.9, 0.06)
    plate.data.materials.append(make_principled_material("PlateMat", "#E2E8F0", 0.05, 0.4))

    for i, val in enumerate(values):
        h = max((val / max_v) * 2.1, 0.15)
        x = -total_w / 2.0 + i * spacing
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, 0, 0.12 + h / 2.0))
        bar = bpy.context.active_object
        bar.scale = (0.24, 0.24, h / 2.0)
        bev = bar.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.025
        bev.segments = 3
        col = colors[i % len(colors)]
        bar.data.materials.append(make_principled_material(f"BarMat_{i}", col, 0.2, 0.25))


if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))
    default_colors = ["#1F3A5F", "#2E86AB", "#4A90A4", "#3BA55C"]
    build_kpi_bars(
        values=[float(v) for v in params.get("values", [62, 78, 86, 94])],
        colors=params.get("colors", default_colors),
    )
    setup_isometric_camera(target=(0.0, 0.0, 0.9), ortho_scale=4.2)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
