"""사용자 스크린샷을 3D 모니터 프레임 화면에 매핑하는 렌더러(screen_mockup)."""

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

if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))

    image_path = Path(params.get("image_path", ""))
    if not image_path.exists():
        raise FileNotFoundError(f"스크린샷 이미지를 찾을 수 없습니다: {image_path}")

    body_mat = make_principled_material("MonitorBody", "#1E293B", metallic=0.4, roughness=0.3)
    stand_mat = make_principled_material("MonitorStand", "#94A3B8", metallic=0.6, roughness=0.25)

    # 모니터 베젤 본체
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.06, 1.15))
    bezel = bpy.context.active_object
    bezel.scale = (1.55, 0.05, 0.92)
    bev = bezel.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.03
    bev.segments = 3
    bezel.data.materials.append(body_mat)

    # 스탠드 기둥 및 바닥
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.14, 0.45))
    neck = bpy.context.active_object
    neck.scale = (0.14, 0.04, 0.45)
    neck.data.materials.append(stand_mat)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.02, 0.03))
    foot = bpy.context.active_object
    foot.scale = (0.55, 0.35, 0.03)
    foot.data.materials.append(stand_mat)

    # 스크린 평면 (사용자 이미지 텍스처 + Emission 살짝 적용해 선명하게 표시)
    bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, -0.01, 1.15))
    screen = bpy.context.active_object
    screen.scale = (1.46, 0.84, 1.0)
    screen.rotation_euler = (math.radians(90), 0, 0)

    img = bpy.data.images.load(str(image_path))
    s_mat = bpy.data.materials.new("ScreenMat")
    s_mat.use_nodes = True
    nt = s_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    if bsdf:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if "Emission Color" in bsdf.inputs:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.35
        bsdf.inputs["Roughness"].default_value = 0.2
    screen.data.materials.append(s_mat)

    setup_isometric_camera(target=(0.0, 0.0, 1.0), ortho_scale=3.8)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
