"""사용자 이미지 + 깊이맵 → 2.5D 변위 부조(Displacement Relief) 렌더러(depth_relief)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_lighting import (  # noqa: E402
    configure_render,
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
    depth_path = Path(params.get("depth_path", ""))
    if not image_path.exists() or not depth_path.exists():
        raise FileNotFoundError("depth_relief에는 image_path와 depth_path가 모두 필요합니다.")

    strength = float(params.get("strength", 0.28))

    img_color = bpy.data.images.load(str(image_path))
    img_depth = bpy.data.images.load(str(depth_path))
    w, h = img_color.size
    aspect = w / max(h, 1)

    bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 1.0))
    plane = bpy.context.active_object
    plane.scale = (aspect, 1.0, 1.0)
    plane.rotation_euler = (math.radians(78), 0, 0)

    # 세분화 + 변위 모디파이어
    sub = plane.modifiers.new("Subsurf", "SUBSURF")
    sub.subdivision_type = "SIMPLE"
    sub.levels = 5
    sub.render_levels = 6

    disp_tex = bpy.data.textures.new("DepthTex", type="IMAGE")
    disp_tex.image = img_depth
    disp = plane.modifiers.new("Displace", "DISPLACE")
    disp.texture = disp_tex
    disp.texture_coords = "UV"
    disp.strength = strength

    # 원본 컬러 이미지 텍스처 매핑
    mat = bpy.data.materials.new("ReliefMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = img_color
    if bsdf:
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.45
    plane.data.materials.append(mat)

    setup_isometric_camera(target=(0.0, 0.0, 1.0), ortho_scale=max(2.6, 2.2 * aspect))
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
