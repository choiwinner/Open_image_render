"""산출물 경로 관리, manifest.json 기록 및 CLI 표준 JSON 출력."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from vizkit.config import Settings, load_settings


def slugify(text: str, default: str = "visual") -> str:
    """파일명에 안전한 슬러그를 생성한다(한글·영문·숫자·하이픈 허용)."""
    cleaned = re.sub(r"[^\w가-힣-]+", "_", text.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return (cleaned[:48] or default).lower()


def allocate_output_path(
    slug: str,
    ext: str,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """outputs/<YYYYMMDD>/<slug>_<seq>.<ext> 형식의 고유 출력 경로를 발급한다."""
    cfg = settings or load_settings()
    base = output_dir if output_dir is not None else cfg.resolve_path(cfg.general.output_dir)
    day_dir = base / datetime.now().strftime("%Y%m%d")
    day_dir.mkdir(parents=True, exist_ok=True)

    safe_slug = slugify(slug)
    clean_ext = ext.lstrip(".")
    seq = 1
    while True:
        candidate = day_dir / f"{safe_slug}_{seq:03d}.{clean_ext}"
        if not candidate.exists():
            return candidate
        seq += 1


def record_manifest(
    output_files: list[Path],
    item_type: str,
    renderer: str,
    theme: str | None = None,
    spec_path: Path | None = None,
    sources: list[dict[str, Any]] | None = None,
    licenses: list[str] | None = None,
    attribution_text: str | None = None,
    model_info: dict[str, Any] | None = None,
    qa_info: dict[str, Any] | None = None,
) -> Path:
    """산출물과 동일 폴더의 manifest.json에 출처·라이선스·QA 정보를 누적 기록한다."""
    if not output_files:
        raise ValueError("manifest를 기록할 산출물 파일이 없습니다.")

    day_dir = output_files[0].parent
    day_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = day_dir / "manifest.json"

    entries: list[dict[str, Any]] = []
    if manifest_path.exists():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
                entries = loaded["items"]
        except Exception:
            entries = []

    entry: dict[str, Any] = {
        "id": f"{item_type}_{len(entries) + 1:03d}",
        "type": item_type,
        "files": [str(p.resolve()) for p in output_files],
        "spec_path": str(spec_path.resolve()) if spec_path else None,
        "renderer": renderer,
        "theme": theme,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sources": sources or [],
        "licenses": sorted(set(licenses or [])),
        "attribution_text": attribution_text,
        "model": model_info,
        "qa": qa_info or {"ocr_ok": None, "overflow_ok": None, "notes": []},
    }
    entries.append(entry)

    payload = {
        "schema_version": "1.0",
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "items": entries,
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def format_cli_json(
    ok: bool,
    files: list[str | Path] | None = None,
    warnings: list[str] | None = None,
    data: dict[str, Any] | None = None,
    error: str | None = None,
    manifest: str | Path | None = None,
) -> str:
    """CLI 표준 출력의 마지막 줄에 찍는 단일 행 JSON 문자열을 생성한다."""
    payload: dict[str, Any] = {
        "ok": ok,
        "files": [str(f) for f in (files or [])],
        "warnings": warnings or [],
    }
    if manifest is not None:
        payload["manifest"] = str(manifest)
    if data is not None:
        payload["data"] = data
    if error is not None:
        payload["error"] = error
    return json.dumps(payload, ensure_ascii=False)
