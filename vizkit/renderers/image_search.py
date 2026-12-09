"""선택적 웹 이미지 검색(Openverse / Wikimedia Commons): 금칙어 차단, 상업 라이선스 필터, 출처 자동 생성."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import httpx

from vizkit.config import IT_ALLOWLIST_DOMAINS, Settings, load_settings
from vizkit.license_guard import is_commercial_image_license
from vizkit.manifest import allocate_output_path
from vizkit.renderers.library_search import build_contact_sheet

# 로고·인물(초상권)·상표 관련 기본 제외 키워드
EXCLUDED_META_WORDS = ("logo", "trademark", "portrait", "selfie", "celebrity", "watermark")


class SensitiveQueryError(ValueError):
    """검색어에 사내 금칙어(기밀·고객명 등)가 포함된 경우 발생하는 예외."""


def sanitize_search_query(query: str, settings: Settings) -> str:
    """검색어에서 금칙어를 점검하고 일반 개념어 검색만 허용한다."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("검색어가 비어 있습니다.")
    lowered = cleaned.lower()
    for term in settings.search.blocked_terms:
        if term and term.strip().lower() in lowered:
            raise SensitiveQueryError(
                f"검색어에 사내 금칙어('{term}')가 포함되어 외부 검색을 차단했습니다. "
                "고객명·사건명·내부 코드명을 제거하고 일반 개념어(예: 'office security concept')로 변환해 주세요."
            )
    return cleaned


def _http_client(settings: Settings, timeout: float = 12.0) -> httpx.Client:
    proxy = settings.network.https_proxy or os.environ.get("HTTPS_PROXY")
    kwargs: dict[str, Any] = {
        "timeout": timeout,
        "follow_redirects": True,
        "headers": {"User-Agent": "vizkit/0.1 (compliance-report-visuals; commercial-only)"},
    }
    if proxy:
        kwargs["proxy"] = proxy
    return httpx.Client(**kwargs)


def _search_openverse(client: httpx.Client, query: str, limit: int) -> list[dict[str, Any]]:
    resp = client.get(
        "https://api.openverse.org/v1/images/",
        params={
            "q": query,
            "license_type": "commercial,modification",
            "page_size": min(limit, 20),
            "mature": "false",
        },
    )
    resp.raise_for_status()
    results = resp.json().get("results", [])
    out: list[dict[str, Any]] = []
    for item in results:
        lic = str(item.get("license", "")).lower()
        if not is_commercial_image_license(lic):
            continue
        title = str(item.get("title") or "openverse_image")
        if any(bad in title.lower() for bad in EXCLUDED_META_WORDS):
            continue
        author = str(item.get("creator") or "Unknown")
        lic_ver = str(item.get("license_version") or "")
        lic_label = f"CC {lic.upper()} {lic_ver}".strip() if lic != "cc0" else "CC0 1.0"
        out.append(
            {
                "source": "openverse",
                "title": title,
                "author": author,
                "license": lic_label,
                "license_url": item.get("license_url") or "",
                "source_url": item.get("foreign_landing_url") or item.get("url") or "",
                "image_url": item.get("url") or "",
                "thumb_url": item.get("thumbnail") or item.get("url") or "",
                "attribution_text": (
                    f'"{title}" by {author} ({lic_label}) via Openverse'
                    if lic != "cc0"
                    else f'"{title}" (CC0) via Openverse'
                ),
            }
        )
    return out


def _search_wikimedia(client: httpx.Client, query: str, limit: int) -> list[dict[str, Any]]:
    resp = client.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": query,
            "gsrlimit": min(limit, 15),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": "320",
            "format": "json",
        },
    )
    resp.raise_for_status()
    pages = resp.json().get("query", {}).get("pages", {})
    out: list[dict[str, Any]] = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        ext = info.get("extmetadata") or {}
        lic_short = str(ext.get("LicenseShortName", {}).get("value", ""))
        if not is_commercial_image_license(lic_short):
            continue
        title = str(page.get("title", "")).replace("File:", "")
        if any(bad in title.lower() for bad in EXCLUDED_META_WORDS):
            continue
        author = str(ext.get("Artist", {}).get("value", "Wikimedia Contributor"))
        # HTML 태그 간단 제거
        import re

        author_clean = re.sub(r"<[^>]+>", "", author).strip() or "Wikimedia Contributor"
        out.append(
            {
                "source": "wikimedia",
                "title": title,
                "author": author_clean,
                "license": lic_short,
                "license_url": str(ext.get("LicenseUrl", {}).get("value", "")),
                "source_url": info.get("descriptionurl") or "",
                "image_url": info.get("url") or "",
                "thumb_url": info.get("thumburl") or info.get("url") or "",
                "attribution_text": f'"{title}" by {author_clean} ({lic_short}), via Wikimedia Commons',
            }
        )
    return out


def search_web_images(
    query: str,
    limit: int = 12,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """상업 이용 가능한 웹 이미지를 검색하고 콘택트시트 PNG와 후보 캐시를 생성한다."""
    cfg = settings or load_settings()
    if cfg.search.enabled is False:
        raise RuntimeError(
            "웹 이미지 검색이 설정(`search.enabled: false`)에서 비활성화되어 있습니다. "
            "사내 라이브러리(`vizkit library search`) 또는 아이콘 인포그래픽을 사용해 주세요."
        )

    safe_query = sanitize_search_query(query, cfg)
    candidates: list[dict[str, Any]] = []
    errors: list[str] = []

    with _http_client(cfg) as client:
        if cfg.search.sources.get("openverse") and cfg.search.sources["openverse"].enabled:
            try:
                candidates.extend(_search_openverse(client, safe_query, limit))
            except Exception as exc:
                errors.append(f"openverse 실패: {exc.__class__.__name__}")

        if len(candidates) < limit and cfg.search.sources.get("wikimedia") and cfg.search.sources["wikimedia"].enabled:
            try:
                candidates.extend(_search_wikimedia(client, safe_query, limit - len(candidates)))
            except Exception as exc:
                errors.append(f"wikimedia 실패: {exc.__class__.__name__}")

        selected = candidates[:limit]
        if not selected:
            raise RuntimeError(
                f"웹 이미지 검색 결과를 가져오지 못했습니다({'; '.join(errors) or '검색 결과 없음'}). "
                f"사내 방화벽 허용 요청 도메인: {', '.join(IT_ALLOWLIST_DOMAINS)}. "
                "대안: 사내 이미지 라이브러리(`vizkit library search`) 또는 `report-infographic` 사용."
            )

        # 썸네일 임시 다운로드 후 콘택트시트 생성
        sheet_path = allocate_output_path(
            f"search_sheet_{safe_query}", "png", output_dir=output_dir, settings=cfg
        )
        cache_path = sheet_path.parent / ".search_cache.json"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for idx, item in enumerate(selected, start=1):
                item["id"] = idx
                thumb_file = tmp_dir / f"thumb_{idx}.jpg"
                try:
                    t_resp = client.get(item["thumb_url"], timeout=8.0)
                    if t_resp.status_code == 200:
                        thumb_file.write_bytes(t_resp.content)
                        item["thumb_local_path"] = str(thumb_file)
                except Exception:
                    pass
            build_contact_sheet(selected, sheet_path)

        # 로컬 임시 경로 제거 후 캐시 저장
        for item in selected:
            item.pop("thumb_local_path", None)
        cache_path.write_text(
            json.dumps({"query": safe_query, "items": selected}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "query": safe_query,
        "count": len(selected),
        "contact_sheet": str(sheet_path),
        "cache_path": str(cache_path),
        "items": selected,
        "warnings": errors,
    }


def fetch_web_image(
    candidate_id: int,
    cache_path: Path,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, dict[str, Any]]:
    """콘택트시트에서 사용자가 고른 번호의 원본 이미지를 다운로드하고 라이선스 메타를 반환한다."""
    cfg = settings or load_settings()
    if not cache_path.exists():
        raise FileNotFoundError(f"검색 후보 캐시를 찾을 수 없습니다: {cache_path}")

    cached = json.loads(cache_path.read_text(encoding="utf-8"))
    item = next((it for it in cached.get("items", []) if int(it["id"]) == candidate_id), None)
    if not item:
        raise KeyError(f"후보 번호 #{candidate_id}를 찾을 수 없습니다.")

    with _http_client(cfg, timeout=30.0) as client:
        resp = client.get(item["image_url"])
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        ext = "png" if "png" in content_type else ("webp" if "webp" in content_type else "jpg")
        out_path = allocate_output_path(
            f"web_{item['source']}_{candidate_id}", ext, output_dir=output_dir, settings=cfg
        )
        out_path.write_bytes(resp.content)
    return out_path, item
