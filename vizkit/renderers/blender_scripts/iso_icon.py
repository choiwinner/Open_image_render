"""아이소메트릭 3D 보고서 아이콘 렌더러(shield / lock / document / scale / server)."""

from __future__ import annotations

import math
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


def _add_bevel(obj: bpy.types.Object, width: float = 0.04) -> None:
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = 3


def build_icon(icon_kind: str, primary: str, accent: str) -> None:
    """컴플라이언스·IT 보고서용 3D 아이콘 지오메트리를 생성한다."""
    mat_primary = make_principled_material("PrimaryMat", primary, metallic=0.25, roughness=0.28)
    mat_accent = make_principled_material("AccentMat", accent, metallic=0.35, roughness=0.22)
    mat_white = make_principled_material("WhiteMat", "#F8FAFC", metallic=0.05, roughness=0.35)

    # 공통 받침 원판
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.25, depth=0.14, location=(0, 0, 0.07))
    base = bpy.context.active_object
    _add_bevel(base, 0.03)
    base.data.materials.append(mat_white)

    if icon_kind == "lock":
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.65))
        body = bpy.context.active_object
        body.scale = (0.72, 0.42, 0.56)
        _add_bevel(body, 0.08)
        body.data.materials.append(mat_primary)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.42,
            minor_radius=0.09,
            location=(0, 0, 1.25),
            rotation=(math.radians(90), 0, 0),
        )
        shackle = bpy.context.active_object
        shackle.data.materials.append(mat_accent)

    elif icon_kind == "document":
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.85))
        page = bpy.context.active_object
        page.scale = (0.65, 0.12, 0.85)
        _add_bevel(page, 0.04)
        page.data.materials.append(mat_white)
        for i, z in enumerate((1.2, 0.9, 0.6)):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.14, z))
            bar = bpy.context.active_object
            bar.scale = (0.45 - i * 0.06, 0.04, 0.06)
            bar.data.materials.append(mat_primary if i == 0 else mat_accent)

    elif icon_kind == "scale":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=1.35, location=(0, 0, 0.82))
        pillar = bpy.context.active_object
        pillar.data.materials.append(mat_primary)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.45))
        beam = bpy.context.active_object
        beam.scale = (0.95, 0.08, 0.07)
        beam.data.materials.append(mat_accent)
        for sx in (-0.8, 0.8):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.32, depth=0.08, location=(sx, 0, 0.95))
            pan = bpy.context.active_object
            pan.data.materials.append(mat_accent)

    elif icon_kind == "server":
        for i, z in enumerate((0.42, 0.92, 1.42)):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
            box = bpy.context.active_object
            box.scale = (0.78, 0.56, 0.18)
            _add_bevel(box, 0.03)
            box.data.materials.append(mat_primary if i != 1 else mat_accent)

    else:  # shield (기본값)
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.82, depth=0.22, location=(0, 0, 0.95))
        shield = bpy.context.active_object
        shield.rotation_euler = (math.radians(90), 0, 0)
        shield.scale = (0.9, 1.05, 1.0)
        _add_bevel(shield, 0.05)
        shield.data.materials.append(mat_primary)

        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.52, depth=0.26, location=(0, -0.04, 0.95))
        inner = bpy.context.active_object
        inner.rotation_euler = (math.radians(90), 0, 0)
        inner.scale = (0.9, 1.05, 1.0)
        _add_bevel(inner, 0.03)
        inner.data.materials.append(mat_accent)


if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))
    build_icon(
        icon_kind=str(params.get("icon", "shield")),
        primary=str(params.get("primary_color", "#1F3A5F")),
        accent=str(params.get("accent_color", "#2E86AB")),
    )
    setup_isometric_camera(target=(0.0, 0.0, 0.85), ortho_scale=3.4)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
