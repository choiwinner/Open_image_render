"""사용자 스크린샷을 노트북·모니터·휴대폰·브라우저 프레임에 합성하는 HTML 목업 렌더러."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Literal

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import render_template_to_png
from vizkit.theme.loader import Theme, load_theme


def render_device_mockup(
    image_path: Path,
    device: Literal["laptop", "monitor", "phone", "browser"] = "laptop",
    title: str | None = None,
    subtitle: str | None = None,
    caption: str | None = None,
    url_label: str = "https://compliance.internal/dashboard",
    transparent: bool = False,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """스크린샷 이미지를 디바이스 프레임에 넣어 고해상도 PNG 목업을 생성한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    ext = image_path.suffix.lower().lstrip(".")
    mime = "jpeg" if ext in {"jpg", "jpeg"} else ("webp" if ext == "webp" else "png")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    data_uri = f"data:image/{mime};base64,{b64}"

    out_path = allocate_output_path(
        f"mockup_{device}_{image_path.stem}",
        "png",
        output_dir=output_dir,
        settings=cfg,
    )
    render_template_to_png(
        template_name="mockup.html",
        context={
            "title": title or "",
            "subtitle": subtitle,
            "footnote": None,
            "device": device,
            "image_data_uri": data_uri,
            "caption": caption,
            "url_label": url_label,
        },
        theme=th,
        output_path=out_path,
        width=1280 if device != "phone" else 720,
        transparent=transparent,
        check_overflow=False,
    )
    return out_path
