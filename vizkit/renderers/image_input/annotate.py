"""사용자 이미지 주석(annotate): 강조 박스·화살표·번호 콜아웃·말풍선 오버레이."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.theme.loader import find_korean_ttf_path


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    ttf = find_korean_ttf_path()
    if ttf:
        try:
            return ImageFont.truetype(str(ttf), size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: str,
    width: int = 5,
) -> None:
    draw.line([start, end], fill=color, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    head_len = max(16, width * 3.5)
    p1 = (
        end[0] - head_len * math.cos(angle - math.pi / 6),
        end[1] - head_len * math.sin(angle - math.pi / 6),
    )
    p2 = (
        end[0] - head_len * math.cos(angle + math.pi / 6),
        end[1] - head_len * math.sin(angle + math.pi / 6),
    )
    draw.polygon([end, p1, p2], fill=color)


def annotate_image(
    image_path: Path,
    annotations: list[dict[str, Any]],
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """스크린샷/이미지에 박스(rect), 화살표(arrow), 번호 콜아웃(callout) 주석을 추가한다.

    지원 항목 예시:
    - {"type": "rect", "bbox": [x, y, w, h], "color": "#D64545", "label": "점검 대상"}
    - {"type": "arrow", "from": [x1, y1], "to": [x2, y2], "color": "#D64545"}
    - {"type": "callout", "pos": [x, y], "number": 1, "text": "승인 버튼 클릭", "color": "#1F3A5F"}
    """
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    with Image.open(image_path) as raw:
        im = raw.convert("RGBA")

    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _load_font(size=max(16, min(28, im.width // 55)))
    num_font = _load_font(size=max(18, min(30, im.width // 50)))

    for idx, ann in enumerate(annotations, start=1):
        kind = str(ann.get("type", "rect")).lower()
        color = str(ann.get("color", "#D64545"))
        thickness = int(ann.get("width", 4))

        if kind == "rect":
            x, y, w, h = [int(v) for v in ann["bbox"]]
            draw.rectangle([x, y, x + w, y + h], outline=color, width=thickness)
            label = ann.get("label")
            if label:
                tb = draw.textbbox((0, 0), str(label), font=font)
                tw, th = tb[2] - tb[0], tb[3] - tb[1]
                ly = max(0, y - th - 14)
                draw.rounded_rectangle([x, ly, x + tw + 16, ly + th + 10], radius=6, fill=color)
                draw.text((x + 8, ly + 4), str(label), fill="#FFFFFF", font=font)

        elif kind == "arrow":
            start = (int(ann["from"][0]), int(ann["from"][1]))
            end = (int(ann["to"][0]), int(ann["to"][1]))
            _draw_arrow(draw, start, end, color=color, width=thickness)

        elif kind == "callout":
            cx, cy = int(ann["pos"][0]), int(ann["pos"][1])
            num = str(ann.get("number", idx))
            r = 18
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color, outline="#FFFFFF", width=3)
            nb = draw.textbbox((0, 0), num, font=num_font)
            nw, nh = nb[2] - nb[0], nb[3] - nb[1]
            draw.text((cx - nw / 2, cy - nh / 2 - 2), num, fill="#FFFFFF", font=num_font)

            text = ann.get("text")
            if text:
                tb = draw.textbbox((0, 0), str(text), font=font)
                tw, th = tb[2] - tb[0], tb[3] - tb[1]
                bx = min(cx + r + 10, max(10, im.width - tw - 26))
                by = max(10, cy - th // 2 - 6)
                draw.rounded_rectangle(
                    [bx, by, bx + tw + 20, by + th + 14],
                    radius=8,
                    fill=(255, 255, 255, 238),
                    outline=color,
                    width=2,
                )
                draw.text((bx + 10, by + 6), str(text), fill="#1F2937", font=font)

    composed = Image.alpha_composite(im, overlay).convert("RGB")
    out_path = allocate_output_path(f"annotated_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    composed.save(out_path, format="PNG")
    return out_path
