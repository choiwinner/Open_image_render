"""사내 승인 이미지 라이브러리(library/) 오프라인 색인·검색·콘택트시트 생성."""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw, ImageFont

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.theme.loader import find_korean_ttf_path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def build_contact_sheet(
    items: list[dict[str, Any]],
    output_path: Path,
    thumb_size: tuple[int, int] = (280, 200),
    cols: int = 4,
) -> Path:
    """후보 이미지 목록을 번호가 붙은 썸네일 콘택트시트 PNG로 합성한다."""
    if not items:
        raise ValueError("콘택트시트를 생성할 후보 이미지가 없습니다.")

    n = len(items)
    rows = math.ceil(n / cols)
    pad = 16
    caption_h = 42
    tw, th = thumb_size
    sheet_w = pad + cols * (tw + pad)
    sheet_h = pad + rows * (th + caption_h + pad)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (248, 250, 252))
    draw = ImageDraw.Draw(sheet)
    ttf = find_korean_ttf_path()
    font = ImageFont.truetype(str(ttf), 14) if ttf else ImageFont.load_default()

    for idx, item in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = pad + r * (th + caption_h + pad)

        draw.rounded_rectangle(
            [x - 2, y - 2, x + tw + 2, y + th + caption_h + 2],
            radius=8,
            fill=(255, 255, 255),
            outline=(209, 217, 230),
            width=1,
        )

        img_path = item.get("thumb_local_path") or item.get("path")
        if img_path and Path(img_path).exists():
            try:
                with Image.open(img_path) as raw:
                    im = raw.convert("RGB")
                    im.thumbnail((tw, th), Image.Resampling.LANCZOS)
                    ox = x + (tw - im.width) // 2
                    oy = y + (th - im.height) // 2
                    sheet.paste(im, (ox, oy))
            except Exception:
                draw.rectangle([x, y, x + tw, y + th], fill=(226, 232, 240))
        else:
            draw.rectangle([x, y, x + tw, y + th], fill=(226, 232, 240))

        # 번호 배지
        num_str = f"#{idx + 1}"
        draw.rounded_rectangle([x + 6, y + 6, x + 46, y + 30], radius=6, fill=(31, 58, 95))
        draw.text((x + 12, y + 10), num_str, fill=(255, 255, 255), font=font)

        # 하단 라벨(제목 + 라이선스)
        title = str(item.get("title") or Path(str(img_path or "")).stem)[:22]
        lic = str(item.get("license") or "internal")[:18]
        draw.text((x + 8, y + th + 4), title, fill=(31, 41, 55), font=font)
        draw.text((x + 8, y + th + 22), f"[{lic}]", fill=(107, 114, 128), font=font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="PNG")
    return output_path


def index_library(settings: Settings | None = None) -> dict[str, Any]:
    """library/ 폴더의 이미지와 *.yaml 사이드카를 스캔해 .vizkit_index.json을 생성한다."""
    cfg = settings or load_settings()
    lib_dir = cfg.resolve_path(cfg.search.local_library)
    lib_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for img_path in sorted(lib_dir.rglob("*")):
        if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_EXTS:
            continue
        sidecar = img_path.with_suffix(".yaml")
        meta: dict[str, Any] = {}
        if sidecar.exists():
            try:
                loaded = yaml.safe_load(sidecar.read_text(encoding="utf-8")) or {}
                if isinstance(loaded, dict):
                    meta = loaded
            except Exception:
                meta = {}

        tags = [str(t) for t in meta.get("tags", [])]
        rel = str(img_path.relative_to(lib_dir)).replace("\\", "/")
        records.append(
            {
                "id": len(records) + 1,
                "rel_path": rel,
                "path": str(img_path.resolve()),
                "title": str(meta.get("title") or img_path.stem),
                "description": str(meta.get("description") or ""),
                "tags": tags,
                "license": str(meta.get("license") or "internal-approved"),
                "owner": str(meta.get("owner") or "사내 승인 라이브러리"),
                "allowed_use": str(meta.get("allowed_use") or "사내 보고서·PPT"),
            }
        )

    index_path = lib_dir / ".vizkit_index.json"
    index_path.write_text(
        json.dumps({"schema_version": "1.0", "count": len(records), "items": records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"index_path": str(index_path), "count": len(records)}


def search_library(
    query: str,
    limit: int = 12,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """색인된 사내 이미지 라이브러리에서 키워드 매칭으로 후보를 찾고 콘택트시트를 만든다."""
    cfg = settings or load_settings()
    lib_dir = cfg.resolve_path(cfg.search.local_library)
    index_path = lib_dir / ".vizkit_index.json"
    if not index_path.exists():
        index_library(cfg)

    data = json.loads(index_path.read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = data.get("items", [])
    if not items:
        return {"count": 0, "items": [], "contact_sheet": None}

    tokens = [tok for tok in query.strip().lower().replace(",", " ").split() if tok]
    scored: list[tuple[int, dict[str, Any]]] = []
    for rec in items:
        haystack = " ".join(
            [rec.get("title", ""), rec.get("description", ""), rec.get("rel_path", ""), " ".join(rec.get("tags", []))]
        ).lower()
        score = sum(3 if tok in rec.get("tags", []) else (2 if tok in haystack else 0) for tok in tokens)
        if not tokens or score > 0:
            scored.append((max(score, 1), rec))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    selected = [rec for _, rec in scored[:limit]]

    sheet_path: Path | None = None
    if selected:
        sheet_path = allocate_output_path(
            f"library_sheet_{query or 'all'}", "png", output_dir=output_dir, settings=cfg
        )
        build_contact_sheet(selected, sheet_path)

    return {
        "count": len(selected),
        "items": selected,
        "contact_sheet": str(sheet_path) if sheet_path else None,
    }


def fetch_library_item(
    item_id: int,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, dict[str, Any]]:
    """선택한 사내 라이브러리 이미지를 outputs/로 복사하고 메타데이터를 반환한다."""
    cfg = settings or load_settings()
    lib_dir = cfg.resolve_path(cfg.search.local_library)
    index_path = lib_dir / ".vizkit_index.json"
    if not index_path.exists():
        raise FileNotFoundError("사내 라이브러리 색인이 없습니다. `vizkit library index`를 먼저 실행하세요.")

    data = json.loads(index_path.read_text(encoding="utf-8"))
    match = next((it for it in data.get("items", []) if int(it["id"]) == item_id), None)
    if not match:
        raise KeyError(f"라이브러리 ID {item_id}를 찾을 수 없습니다.")

    src = Path(match["path"])
    out_path = allocate_output_path(f"lib_{src.stem}", src.suffix.lstrip("."), output_dir=output_dir, settings=cfg)
    shutil.copy2(src, out_path)
    return out_path, match
