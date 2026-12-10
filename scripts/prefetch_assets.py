"""폐쇄망·오프라인 환경 대비 정적 자산(Pretendard 폰트, mermaid.min.js) 사전 다운로드 스크립트.

사용법:
    uv run python scripts/prefetch_assets.py
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = PROJECT_ROOT / "vizkit" / "theme" / "fonts"
ASSETS_DIR = PROJECT_ROOT / "vizkit" / "templates" / "assets"

ASSETS: list[tuple[str, Path, str]] = [
    (
        "mermaid.min.js (MIT)",
        ASSETS_DIR / "mermaid.min.js",
        "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js",
    ),
    (
        "Pretendard-Regular.woff2 (SIL OFL-1.1)",
        FONTS_DIR / "Pretendard-Regular.woff2",
        "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/packages/pretendard/dist/web/static/woff2/Pretendard-Regular.woff2",
    ),
    (
        "Pretendard-Medium.woff2 (SIL OFL-1.1)",
        FONTS_DIR / "Pretendard-Medium.woff2",
        "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/packages/pretendard/dist/web/static/woff2/Pretendard-Medium.woff2",
    ),
    (
        "Pretendard-Bold.woff2 (SIL OFL-1.1)",
        FONTS_DIR / "Pretendard-Bold.woff2",
        "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/packages/pretendard/dist/web/static/woff2/Pretendard-Bold.woff2",
    ),
]


def main() -> None:
    proxy = os.environ.get("HTTPS_PROXY")
    kwargs = {"timeout": 30.0, "follow_redirects": True}
    if proxy:
        kwargs["proxy"] = proxy

    with httpx.Client(**kwargs) as client:
        for label, dest, url in ASSETS:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and dest.stat().st_size > 1000:
                print(f"[건너뜀] 이미 존재: {label} ({dest})")
                continue
            print(f"[다운로드] {label} ...")
            try:
                resp = client.get(url)
                resp.raise_for_status()
                dest.write_bytes(resp.content)
                print(f"  -> 완료 ({len(resp.content):,} bytes): {dest}")
            except Exception as exc:
                print(f"  -> 실패({label}): {exc}")


    three_bundle = ASSETS_DIR / "three.bundle.min.js"
    if three_bundle.exists() and three_bundle.stat().st_size > 100_000:
        print(f"[확인됨] Three.js 오프라인 번들 존재 ({three_bundle.stat().st_size:,} bytes): {three_bundle}")
    else:
        print(
            "[안내] Three.js 오프라인 번들(vizkit/templates/assets/three.bundle.min.js)이 없습니다. "
            "저장소 번들을 복원하거나 esbuild로 three + addons를 번들링해 주세요."
        )


if __name__ == "__main__":
    main()
