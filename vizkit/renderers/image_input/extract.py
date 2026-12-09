"""사용자 이미지 추출(extract): 대표 색상 팔레트(+테마 YAML 생성) 및 표 구조 추출."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image
from sklearn.cluster import KMeans

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.image_input.inspect import _optional_ocr


def extract_palette(
    image_path: Path,
    n_colors: int = 5,
    save_theme_yaml: bool = False,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """KMeans 클러스터링으로 로고/이미지에서 대표 HEX 색상 팔레트를 추출한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    with Image.open(image_path) as raw:
        rgba = raw.convert("RGBA").resize((160, 160))
        arr = np.asarray(rgba).reshape(-1, 4)
        # 투명 픽셀 및 완전 흰색/완전 검은색 배경 제외
        opaque = arr[arr[:, 3] > 128][:, :3]
        if len(opaque) == 0:
            opaque = arr[:, :3]
        non_bg = opaque[
            ~((opaque[:, 0] > 245) & (opaque[:, 1] > 245) & (opaque[:, 2] > 245))
        ]
        sample = non_bg if len(non_bg) >= n_colors else opaque

    k = min(n_colors, max(len(np.unique(sample, axis=0)), 1))
    km = KMeans(n_clusters=k, n_init=10, random_state=42)
    labels = km.fit_predict(sample)
    counts = np.bincount(labels)
    order = np.argsort(-counts)

    hex_colors: list[str] = []
    ratios: list[float] = []
    total = float(len(labels))
    for idx in order:
        r, g, b = [int(round(v)) for v in km.cluster_centers_[idx]]
        hex_colors.append(f"#{r:02X}{g:02X}{b:02X}")
        ratios.append(round(float(counts[idx]) / total, 3))

    theme_path: Path | None = None
    if save_theme_yaml and hex_colors:
        primary = hex_colors[0]
        accent = hex_colors[1] if len(hex_colors) > 1 else primary
        theme_dict = {
            "name": f"extracted_{image_path.stem}",
            "description": f"{image_path.name}에서 자동 추출된 커스텀 테마",
            "font": {"family": "Pretendard", "fallback": ["Noto Sans KR", "Malgun Gothic", "sans-serif"], "base_size": 14},
            "colors": {
                "primary": primary,
                "primary_light": "#F1F5F9",
                "accent": accent,
                "accent_soft": "#EBF4F8",
                "text": "#1F2937",
                "muted": "#6B7280",
                "border": "#D1D9E6",
                "surface": "#F8FAFC",
                "bg": "#FFFFFF",
                "palette": hex_colors + ["#6B7280"],
                "status": {
                    "red": "#D64545",
                    "red_bg": "#FDECEC",
                    "amber": "#D9822B",
                    "amber_bg": "#FEF5E7",
                    "green": "#2E8B57",
                    "green_bg": "#EAF7EF",
                    "gray": "#6B7280",
                    "gray_bg": "#F3F4F6",
                },
            },
            "radius": 10,
        }
        theme_path = allocate_output_path(
            f"theme_{image_path.stem}", "yaml", output_dir=output_dir, settings=cfg
        )
        theme_path.write_text(yaml.safe_dump(theme_dict, allow_unicode=True, sort_keys=False), encoding="utf-8")

    return {
        "colors": [{"hex": c, "ratio": r} for c, r in zip(hex_colors, ratios)],
        "theme_yaml": str(theme_path) if theme_path else None,
    }


def extract_table_from_image(image_path: Path) -> dict[str, Any]:
    """표 이미지에서 OCR 좌표 클러스터링을 통해 TableSpec 호환 JSON 구조를 추출한다."""
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    ocr_items = _optional_ocr(image_path)
    if not ocr_items:
        return {
            "extracted": False,
            "reason": "PaddleOCR이 미설치되었거나 텍스트를 감지하지 못했습니다(`uv sync --extra ocr` 필요).",
            "table_spec": None,
        }

    # Y좌표 기준으로 행(row) 그룹핑
    sorted_items = sorted(ocr_items, key=lambda it: (it["bbox"][1], it["bbox"][0]))
    rows_raw: list[list[dict[str, Any]]] = []
    for item in sorted_items:
        cy = item["bbox"][1] + item["bbox"][3] / 2
        if not rows_raw:
            rows_raw.append([item])
            continue
        last_cy = rows_raw[-1][0]["bbox"][1] + rows_raw[-1][0]["bbox"][3] / 2
        tol = max(14, rows_raw[-1][0]["bbox"][3] * 0.65)
        if abs(cy - last_cy) <= tol:
            rows_raw[-1].append(item)
        else:
            rows_raw.append([item])

    table_matrix: list[list[str]] = []
    for row in rows_raw:
        row.sort(key=lambda it: it["bbox"][0])
        table_matrix.append([it["text"] for it in row])

    headers = table_matrix[0]
    col_defs = [{"key": f"col_{i}", "label": h} for i, h in enumerate(headers)]
    data_rows = []
    for row in table_matrix[1:]:
        padded = row + [""] * max(0, len(headers) - len(row))
        data_rows.append({f"col_{i}": padded[i] for i in range(len(headers))})

    return {
        "extracted": True,
        "row_count": len(data_rows),
        "table_spec": {
            "title": f"{image_path.stem} 추출 표",
            "columns": col_defs,
            "rows": data_rows,
        },
    }
