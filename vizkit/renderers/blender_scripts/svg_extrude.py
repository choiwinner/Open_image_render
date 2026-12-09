"""사용자 로고/아이콘 SVG → Blender 커브 임포트·돌출(Extrude)·베벨 입체 로고 렌더러(svg_extrude)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_lighting import (  # noqa: E402
    configure_render,
    make_principled_material,
    normalize_objects,
    parse_cli_args,
    reset_scene,
    setup_isometric_camera,
    setup_studio_lighting,
)


def _bbox_xy_area(obj: bpy.types.Object) -> float:
    coords = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    dx = max(c.x for c in coords) - min(c.x for c in coords)
    dy = max(c.y for c in coords) - min(c.y for c in coords)
    return dx * dy


if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))

    svg_path = params.get("svg_path", "")
    if not svg_path or not Path(svg_path).exists():
        raise FileNotFoundError(f"SVG 파일을 찾을 수 없습니다: {svg_path}")

    extrude_depth = float(params.get("extrude_depth", 0.012))
    bevel_depth = float(params.get("bevel_depth", 0.002))
    override_color = params.get("color")
    drop_bg_rect = bool(params.get("drop_background_rect", True))

    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=str(svg_path))
    curves = [obj for obj in bpy.data.objects if obj not in before and obj.type == "CURVE"]

    # vtracer가 흰 배경 전체를 사각형 커브로 생성한 경우 배경 커브를 자동 제거
    if drop_bg_rect and len(curves) >= 2:
        bpy.context.view_layer.update()
        areas = sorted(((c, _bbox_xy_area(c)) for c in curves), key=lambda pair: pair[1], reverse=True)
        largest, largest_area = areas[0]
        second_area = areas[1][1]
        # 가장 큰 커브가 꼭짓점 4~5개 사각형이면서 두 번째보다 면적이 크게 크면 배경으로 판정
        pts_cnt = sum(len(sp.bezier_points) + len(sp.points) for sp in largest.data.splines)
        if pts_cnt <= 5 and largest_area > second_area * 1.35:
            bpy.data.objects.remove(largest, do_unlink=True)
            curves = [c for c in curves if c != largest]

    override_mat = (
        make_principled_material("LogoMat", override_color, metallic=0.35, roughness=0.24)
        if override_color
        else None
    )

    # 면적이 큰 커브부터 뒤→앞 순서로 살짝 층을 주어 다색 로고가 입체적으로 구분되게 배치
    bpy.context.view_layer.update()
    curves.sort(key=_bbox_xy_area, reverse=True)
    for idx, c_obj in enumerate(curves):
        c_obj.data.dimensions = "2D"
        c_obj.data.fill_mode = "BOTH"
        c_obj.data.extrude = extrude_depth
        c_obj.data.bevel_depth = bevel_depth
        c_obj.rotation_euler = (math.radians(90), 0, 0)
        c_obj.location.y -= idx * (extrude_depth * 0.85)
        if override_mat:
            c_obj.data.materials.clear()
            c_obj.data.materials.append(override_mat)

    normalize_objects(curves, target_size=2.2)
    setup_isometric_camera(target=(0.0, 0.0, 1.0), ortho_scale=3.2)

    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
