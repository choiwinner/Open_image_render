"""사용자 로고·아이콘·손그림 래스터 이미지를 SVG로 벡터화(vtracer, MIT)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import vtracer

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path


def vectorize_image(
    image_path: Path,
    colormode: Literal["color", "binary"] = "color",
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """vtracer(1.x / 0.6.x 모두 호환)를 사용해 래스터 이미지를 SVG 벡터 파일로 변환한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    out_path = allocate_output_path(f"vector_{image_path.stem}", "svg", output_dir=output_dir, settings=cfg)

    # vtracer 1.x API
    if hasattr(vtracer, "convert_file") and hasattr(vtracer, "Config"):
        vcfg = vtracer.Config.bw() if colormode == "binary" else vtracer.Config(
            hierarchical="stacked",
            mode="spline",
            filter_speckle=4,
            color_precision=6,
            layer_difference=16,
            corner_threshold=60,
            length_threshold=4.0,
            splice_threshold=45,
        )
        vtracer.convert_file(str(image_path), str(out_path), config=vcfg)
        return out_path

    # vtracer 0.6.x 하위 호환 API
    vtracer.convert_image_to_svg_py(
        str(image_path),
        str(out_path),
        colormode=colormode,
        hierarchical="stacked",
        mode="spline",
        filter_speckle=4,
        color_precision=6,
        layer_difference=16,
        corner_threshold=60,
        length_threshold=4.0,
        splice_threshold=45,
    )
    return out_path
