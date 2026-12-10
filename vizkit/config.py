"""환경 설정 로드 및 로컬 실행 환경 진단(doctor)."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, Field

from vizkit.license_guard import assert_model_allowed

# 프로젝트 루트 디렉터리
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 외부 검색 접속 확인에 사용하는 기본 도메인 목록
SEARCH_PROBE_ENDPOINTS: dict[str, str] = {
    "openverse": "https://api.openverse.org/v1/images/?q=office&page_size=1",
    "wikimedia": "https://commons.wikimedia.org/w/api.php?action=query&meta=siteinfo&format=json",
}

IT_ALLOWLIST_DOMAINS: list[str] = [
    "api.openverse.org",
    "commons.wikimedia.org",
    "upload.wikimedia.org",
    "api.pexels.com",
    "pixabay.com",
]


class GeneralSettings(BaseModel):
    """일반 경로 및 기본값 설정."""

    default_theme: str = "compliance"
    custom_themes_dir: str | None = None
    output_dir: str = "outputs"
    input_dir: str = "inputs"
    default_pptx_template: str | None = None


class NetworkSettings(BaseModel):
    """네트워크 및 프록시 설정."""

    https_proxy: str | None = None
    probe_timeout_sec: float = 3.0
    hf_endpoint: str | None = None


class SearchSourceToggle(BaseModel):
    """개별 검색 소스 활성화 및 키 설정."""

    enabled: bool = True
    api_key: str | None = None


class SearchSettings(BaseModel):
    """이미지 검색 및 사내 라이브러리 설정."""

    enabled: str | bool = "auto"
    local_library: str = "library"
    blocked_terms: list[str] = Field(
        default_factory=lambda: ["기밀", "대외비", "confidential", "internal-only"]
    )
    sources: dict[str, SearchSourceToggle] = Field(
        default_factory=lambda: {
            "openverse": SearchSourceToggle(enabled=True),
            "wikimedia": SearchSourceToggle(enabled=True),
            "pexels": SearchSourceToggle(enabled=False),
            "pixabay": SearchSourceToggle(enabled=False),
        }
    )


class DiagramSettings(BaseModel):
    """다이어그램 외부 바이너리 경로 설정."""

    mmdc_path: str | None = None
    dot_path: str | None = None
    d2_path: str | None = None


class AIImageSettings(BaseModel):
    """로컬 AI 이미지 생성·편집·3D 모델 설정."""

    backend: str | bool = "auto"
    default_model: str = "Tongyi-MAI/Z-Image-Turbo"
    fallback_model: str = "black-forest-labs/FLUX.1-schnell"
    edit_model: str = "Qwen/Qwen-Image-Edit"
    segment_model: str = "facebook/sam2.1-hiera-small"
    rembg_model: str = "ZhengPeng7/BiRefNet"
    depth_model: str = "depth-anything/Depth-Anything-V2-Small-hf"
    to3d_model: str = "microsoft/TRELLIS-image-large"
    comfyui_url: str = "http://127.0.0.1:8188"
    local_model_dir: str | None = None

    def validate_licenses(self) -> None:
        """설정된 모든 모델 ID가 금지 목록에 포함되지 않았는지 검증한다."""
        for model_id in (
            self.default_model,
            self.fallback_model,
            self.edit_model,
            self.segment_model,
            self.rembg_model,
            self.depth_model,
            self.to3d_model,
        ):
            assert_model_allowed(model_id)


class BlenderSettings(BaseModel):
    """Blender 연동 및 렌더링 설정."""

    executable: str | None = None
    default_engine: str = "BLENDER_EEVEE_NEXT"
    polyhaven_cache_dir: str | None = None
    disable_hyper3d: bool = True
    disable_sketchfab: bool = True


class QASettings(BaseModel):
    """품질 검수(오버플로·OCR·VLM) 설정."""

    check_overflow: bool = True
    check_ocr: str | bool = "auto"
    vlm_endpoint: str | None = None
    vlm_model: str | None = None
    vlm_api_key: str | None = None


class RedactionSettings(BaseModel):
    """민감정보 마스킹 설정."""

    custom_patterns: dict[str, str] = Field(default_factory=dict)
    blur_faces: bool = True
    default_style: str = "blur"


class Settings(BaseModel):
    """전체 vizkit 설정 루트."""

    general: GeneralSettings = Field(default_factory=GeneralSettings)
    network: NetworkSettings = Field(default_factory=NetworkSettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    diagram: DiagramSettings = Field(default_factory=DiagramSettings)
    ai_image: AIImageSettings = Field(default_factory=AIImageSettings)
    blender: BlenderSettings = Field(default_factory=BlenderSettings)
    qa: QASettings = Field(default_factory=QASettings)
    redaction: RedactionSettings = Field(default_factory=RedactionSettings)

    def resolve_path(self, rel_or_abs: str) -> Path:
        """상대 경로를 프로젝트 루트 기준 절대 경로로 변환한다."""
        path = Path(rel_or_abs)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_settings(config_path: Path | None = None) -> Settings:
    """settings.yaml(없으면 settings.example.yaml)을 읽어 Settings 객체를 반환한다."""
    candidates: list[Path] = []
    if config_path:
        candidates.append(config_path)
    else:
        env_path = os.environ.get("VIZKIT_CONFIG")
        if env_path:
            candidates.append(Path(env_path))
        candidates.append(PROJECT_ROOT / "settings.yaml")
        candidates.append(PROJECT_ROOT / "settings.example.yaml")

    raw: dict[str, Any] = {}
    for candidate in candidates:
        if candidate.exists():
            with candidate.open("r", encoding="utf-8") as fp:
                loaded = yaml.safe_load(fp) or {}
                if isinstance(loaded, dict):
                    raw = loaded
            break

    settings = Settings.model_validate(raw)
    settings.ai_image.validate_licenses()
    return settings


def detect_gpu() -> dict[str, Any]:
    """nvidia-smi를 통해 NVIDIA GPU 및 VRAM 용량을 확인한다."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return {"available": False, "name": None, "vram_mb": 0}
    try:
        proc = subprocess.run(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            first_line = proc.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first_line.split(",")]
            name = parts[0]
            vram_mb = int(float(parts[1])) if len(parts) > 1 and parts[1].isdigit() else 0
            return {"available": True, "name": name, "vram_mb": vram_mb}
    except Exception:
        pass
    return {"available": False, "name": None, "vram_mb": 0}


def find_blender_executable(configured: str | None = None) -> str | None:
    """설정 경로, PATH, 기본 설치 디렉터리 순으로 Blender 실행 파일을 찾는다."""
    if configured and Path(configured).exists():
        return str(Path(configured).resolve())
    in_path = shutil.which("blender")
    if in_path:
        return in_path

    # Windows 기본 설치 경로 자동 탐색 (최신 버전 우선)
    win_root = Path("C:/Program Files/Blender Foundation")
    if win_root.exists():
        found = sorted(win_root.glob("Blender */blender.exe"), reverse=True)
        if found:
            return str(found[0])

    # macOS 기본 설치 경로
    mac_path = Path("/Applications/Blender.app/Contents/MacOS/Blender")
    if mac_path.exists():
        return str(mac_path)
    return None


def detect_korean_fonts() -> list[str]:
    """번들 폰트와 시스템 한글 폰트를 탐색한다."""
    found: list[str] = []
    bundle_dir = PROJECT_ROOT / "vizkit" / "theme" / "fonts"
    if bundle_dir.exists():
        for ext in ("*.ttf", "*.otf", "*.woff2"):
            for font_file in sorted(bundle_dir.glob(ext)):
                found.append(str(font_file))

    win_fonts = Path("C:/Windows/Fonts")
    if win_fonts.exists():
        for pattern in ("*Pretendard*", "*NotoSansKR*", "*malgun*"):
            for font_file in sorted(win_fonts.glob(pattern)):
                found.append(str(font_file))
    return found


def probe_search_endpoints(settings: Settings) -> dict[str, Any]:
    """온라인 이미지 검색 엔드포인트 접속 가능 여부를 확인한다."""
    if settings.search.enabled is False:
        return {
            "mode": "disabled",
            "online_available": False,
            "reachable_sources": [],
            "allowlist_domains": IT_ALLOWLIST_DOMAINS,
        }

    proxy = settings.network.https_proxy or os.environ.get("HTTPS_PROXY")
    timeout = settings.network.probe_timeout_sec
    reachable: list[str] = []
    errors: dict[str, str] = {}

    client_kwargs: dict[str, Any] = {"timeout": timeout, "follow_redirects": True}
    if proxy:
        client_kwargs["proxy"] = proxy

    try:
        with httpx.Client(**client_kwargs) as client:
            for source_name, url in SEARCH_PROBE_ENDPOINTS.items():
                toggle = settings.search.sources.get(source_name)
                if toggle and not toggle.enabled:
                    continue
                try:
                    resp = client.get(
                        url,
                        headers={"User-Agent": "vizkit/0.1 (compliance-report-visuals)"},
                    )
                    if resp.status_code < 500:
                        reachable.append(source_name)
                    else:
                        errors[source_name] = f"HTTP {resp.status_code}"
                except Exception as exc:
                    errors[source_name] = exc.__class__.__name__
    except Exception as exc:
        errors["client"] = str(exc)

    return {
        "mode": str(settings.search.enabled),
        "online_available": len(reachable) > 0,
        "reachable_sources": reachable,
        "errors": errors,
        "allowlist_domains": IT_ALLOWLIST_DOMAINS,
    }


def _module_installed(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def detect_environment(
    settings: Settings | None = None,
    probe_network: bool = True,
) -> dict[str, Any]:
    """전체 로컬 환경(GPU, Blender, 브라우저, 폰트, 검색, 라이브러리, 선택 패키지)을 진단한다."""
    cfg = settings or load_settings()
    gpu = detect_gpu()
    blender_exe = find_blender_executable(cfg.blender.executable)
    fonts = detect_korean_fonts()

    # 다이어그램 외부 CLI 확인
    mmdc = cfg.diagram.mmdc_path or shutil.which("mmdc")
    dot = cfg.diagram.dot_path or shutil.which("dot")
    d2 = cfg.diagram.d2_path or shutil.which("d2")

    # 사내 라이브러리 색인 확인
    lib_dir = cfg.resolve_path(cfg.search.local_library)
    lib_index = lib_dir / ".vizkit_index.json"
    lib_images = (
        [
            p
            for p in lib_dir.rglob("*")
            if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".svg"}
        ]
        if lib_dir.exists()
        else []
    )

    # 네트워크 검색 프로브
    if probe_network:
        search_probe = probe_search_endpoints(cfg)
    else:
        search_probe = {
            "mode": str(cfg.search.enabled),
            "online_available": False,
            "reachable_sources": [],
            "skipped": True,
            "allowlist_domains": IT_ALLOWLIST_DOMAINS,
        }

    # 선택 패키지
    optional_pkgs = {
        "playwright": _module_installed("playwright"),
        "koreanize_matplotlib": _module_installed("koreanize_matplotlib"),
        "plotly": _module_installed("plotly"),
        "vtracer": _module_installed("vtracer"),
        "cv2": _module_installed("cv2"),
        "paddleocr": _module_installed("paddleocr"),
        "torch": _module_installed("torch"),
        "diffusers": _module_installed("diffusers"),
        "transformers": _module_installed("transformers"),
    }

    # AI 이미지 백엔드 가용성
    ai_available = False
    ai_reason = "GPU 또는 diffusers 미설치"
    if cfg.ai_image.backend is False:
        ai_reason = "설정에서 비활성화됨"
    elif cfg.ai_image.backend == "comfyui":
        ai_available = True
        ai_reason = f"ComfyUI 서버({cfg.ai_image.comfyui_url}) 설정됨"
    elif gpu["available"] and optional_pkgs["diffusers"] and optional_pkgs["torch"]:
        ai_available = True
        ai_reason = f"{gpu['name']} ({gpu['vram_mb']}MB VRAM)"
    elif gpu["available"]:
        ai_reason = (
            f"GPU({gpu['name']}, {gpu['vram_mb']}MB) 감지되었으나 "
            "`uv sync --extra ai` 미설치"
        )

    # 이미지 소스 우선순위 계산 (계획서 §4.1)
    image_source_priority = [
        {"order": 1, "source": "user_image", "skill": "report-image-input", "available": True},
        {
            "order": 2,
            "source": "local_library",
            "skill": "report-image-search",
            "available": len(lib_images) > 0,
        },
        {
            "order": 3,
            "source": "web_search",
            "skill": "report-image-search",
            "available": bool(search_probe.get("online_available")),
        },
        {
            "order": 4,
            "source": "ai_image",
            "skill": "report-ai-image",
            "available": ai_available,
        },
        {
            "order": 5,
            "source": "infographic_icons",
            "skill": "report-infographic",
            "available": True,
        },
    ]

    # Three.js 오프라인 번들 확인
    three_bundle = PROJECT_ROOT / "vizkit" / "templates" / "assets" / "three.bundle.min.js"
    three_available = optional_pkgs["playwright"] and three_bundle.exists()

    # 대안 안내 목록
    recommendations: list[str] = []
    if not search_probe.get("online_available"):
        recommendations.append(
            "외부 이미지 검색 불가: 사내 이미지 라이브러리(library/) 또는 아이콘 인포그래픽을 사용하세요."
        )
    if not ai_available:
        recommendations.append(f"로컬 AI 이미지 생성 비활성({ai_reason}): 아이콘 인포그래픽/사용자 이미지 활용 권장.")
    if not blender_exe and three_available:
        recommendations.append(
            "Blender 미감지: 무설치 Three.js 경량 3D(`vizkit three`, `report-3d-three`)가 자동 폴백으로 사용 가능합니다."
        )
    elif not blender_exe:
        recommendations.append("Blender 미감지: 3D 렌더 대신 HTML 인포그래픽 또는 SVG를 사용하세요.")
    if not fonts:
        recommendations.append("한글 폰트 미감지: `scripts/prefetch_assets.py`로 Pretendard 폰트를 내려받으세요.")

    return {
        "gpu": gpu,
        "blender": {"available": blender_exe is not None, "executable": blender_exe},
        "threejs": {
            "available": three_available,
            "bundle_path": str(three_bundle) if three_bundle.exists() else None,
            "playwright_installed": optional_pkgs["playwright"],
        },
        "fonts": {"available": len(fonts) > 0, "count": len(fonts), "paths": fonts[:6]},
        "diagram_tools": {
            "mmdc": mmdc,
            "mermaid_playwright_fallback": optional_pkgs["playwright"],
            "graphviz_dot": dot,
            "d2": d2,
        },
        "local_library": {
            "path": str(lib_dir),
            "image_count": len(lib_images),
            "indexed": lib_index.exists(),
        },
        "web_search": search_probe,
        "ai_image": {"available": ai_available, "reason": ai_reason},
        "packages": optional_pkgs,
        "image_source_priority": image_source_priority,
        "recommendations": recommendations,
    }
