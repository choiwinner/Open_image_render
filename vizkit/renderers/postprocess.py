"""이미지 후처리: AI 이미지 한글 오버레이(Pretendard/한글 TTF), 크롭, 배경제거·업스케일 연계."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.schemas.specs import TextOverlaySpec
from vizkit.theme.loader import find_korean_ttf_path


def _load_ko_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    ttf = find_korean_ttf_path()
    if ttf:
        try:
            return ImageFont.truetype(str(ttf), size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def overlay_text(
    image_path: Path,
    overlay: TextOverlaySpec,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """이미지에 한글 제목·부제를 반투명 배경 박스와 함께 깔끔하게 합성한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    with Image.open(image_path) as raw:
        base = raw.convert("RGBA")

    w, h = base.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    title_size = max(28, min(58, w // 22))
    sub_size = max(18, min(32, w // 38))
    title_font = _load_ko_font(title_size)
    sub_font = _load_ko_font(sub_size)

    tb = draw.textbbox((0, 0), overlay.title, font=title_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]

    sw, sh = 0, 0
    if overlay.subtitle:
        sb = draw.textbbox((0, 0), overlay.subtitle, font=sub_font)
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]

    pad_x = 32
    pad_y = 22
    gap = 12 if overlay.subtitle else 0
    box_w = min(w - 48, max(tw, sw) + pad_x * 2)
    box_h = th + sh + gap + pad_y * 2

    if overlay.position == "top":
        bx, by = (w - box_w) // 2, 32
    elif overlay.position == "center":
        bx, by = (w - box_w) // 2, (h - box_h) // 2
    elif overlay.position == "bottom":
        bx, by = (w - box_w) // 2, h - box_h - 36
    else:  # bottom_left
        bx, by = 36, h - box_h - 36

    alpha = int(max(0.0, min(1.0, overlay.backdrop_opacity)) * 255)
    draw.rounded_rectangle(
        [bx, by, bx + box_w, by + box_h],
        radius=14,
        fill=(15, 23, 42, alpha),
    )

    draw.text((bx + pad_x, by + pad_y), overlay.title, fill=(255, 255, 255, 255), font=title_font)
    if overlay.subtitle:
        draw.text(
            (bx + pad_x, by + pad_y + th + gap),
            overlay.subtitle,
            fill=(226, 232, 240, 245),
            font=sub_font,
        )

    composed = Image.alpha_composite(base, layer).convert("RGB")
    out_path = allocate_output_path(f"overlay_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    composed.save(out_path, format="PNG")
    return out_path
