"""테마 YAML 로드, 폰트 탐색 및 CSS 토큰 생성."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from vizkit.config import PROJECT_ROOT, Settings, load_settings

THEMES_DIR = Path(__file__).resolve().parent / "themes"
FONTS_DIR = Path(__file__).resolve().parent / "fonts"


class ThemeFont(BaseModel):
    """테마 폰트 설정."""

    family: str = "Pretendard"
    fallback: list[str] = Field(
        default_factory=lambda: ["Noto Sans KR", "Malgun Gothic", "sans-serif"]
    )
    base_size: int = 14


class StatusColors(BaseModel):
    """RAG(Red/Amber/Green/Gray) 상태 색상 토큰."""

    red: str = "#D64545"
    red_bg: str = "#FDECEC"
    amber: str = "#D9822B"
    amber_bg: str = "#FEF5E7"
    green: str = "#2E8B57"
    green_bg: str = "#EAF7EF"
    gray: str = "#6B7280"
    gray_bg: str = "#F3F4F6"


class ThemeColors(BaseModel):
    """테마 색상 팔레트."""

    primary: str = "#1F3A5F"
    primary_light: str = "#EBF1F8"
    accent: str = "#2E86AB"
    accent_soft: str = "#E4F2F7"
    text: str = "#1F2937"
    muted: str = "#6B7280"
    border: str = "#D1D9E6"
    surface: str = "#F8FAFC"
    bg: str = "#FFFFFF"
    palette: list[str] = Field(
        default_factory=lambda: [
            "#1F3A5F",
            "#2E86AB",
            "#4A90A4",
            "#F2A541",
            "#3BA55C",
            "#D64545",
            "#7C6FA6",
            "#6B7280",
        ]
    )
    status: StatusColors = Field(default_factory=StatusColors)


class Theme(BaseModel):
    """렌더러 전반에 주입하는 디자인 토큰 묶음."""

    name: str = "compliance"
    description: str = ""
    font: ThemeFont = Field(default_factory=ThemeFont)
    colors: ThemeColors = Field(default_factory=ThemeColors)
    radius: int = 10
    slide_sizes: dict[str, list[int]] = Field(
        default_factory=lambda: {
            "full": [1920, 1080],
            "half": [960, 1080],
            "third": [640, 1080],
            "wide_banner": [1920, 540],
            "square": [1080, 1080],
        }
    )

    def font_stack_css(self) -> str:
        """CSS font-family 문자열을 생성한다."""
        families = [self.font.family, *self.font.fallback]
        formatted = [
            f'"{f}"' if " " in f and not f.startswith('"') else f
            for f in families
        ]
        return ", ".join(formatted)

    def css_variables(self, font_scale: float = 1.0) -> str:
        """HTML 템플릿에 주입할 :root CSS 변수 및 @font-face 블록을 생성한다."""
        font_face_blocks: list[str] = []
        if FONTS_DIR.exists():
            for font_file in sorted(FONTS_DIR.glob("*")):
                if font_file.suffix.lower() not in {".ttf", ".otf", ".woff2"}:
                    continue
                uri = font_file.resolve().as_uri()
                stem = font_file.stem.lower()
                family = "Pretendard" if "pretendard" in stem else "Noto Sans KR"
                weight = "700" if "bold" in stem else ("500" if "medium" in stem else "400")
                fmt = "woff2" if font_file.suffix.lower() == ".woff2" else (
                    "opentype" if font_file.suffix.lower() == ".otf" else "truetype"
                )
                font_face_blocks.append(
                    f'@font-face {{ font-family: "{family}"; '
                    f'src: url("{uri}") format("{fmt}"); '
                    f'font-weight: {weight}; font-style: normal; font-display: swap; }}'
                )

        # 번들 폰트가 없는 경우 Windows 시스템 NotoSansKR 또는 맑은 고딕을 보조로 등록
        if not font_face_blocks:
            sys_noto = Path("C:/Windows/Fonts/NotoSansKR-VF.ttf")
            if sys_noto.exists():
                font_face_blocks.append(
                    f'@font-face {{ font-family: "Noto Sans KR"; '
                    f'src: url("{sys_noto.resolve().as_uri()}") format("truetype"); '
                    f'font-weight: 100 900; font-style: normal; }}'
                )

        base_px = round(self.font.base_size * font_scale, 2)
        c = self.colors
        s = c.status
        vars_block = f"""
:root {{
  --font-family: {self.font_stack_css()};
  --font-size-base: {base_px}px;
  --color-primary: {c.primary};
  --color-primary-light: {c.primary_light};
  --color-accent: {c.accent};
  --color-accent-soft: {c.accent_soft};
  --color-text: {c.text};
  --color-muted: {c.muted};
  --color-border: {c.border};
  --color-surface: {c.surface};
  --color-bg: {c.bg};
  --status-red: {s.red};
  --status-red-bg: {s.red_bg};
  --status-amber: {s.amber};
  --status-amber-bg: {s.amber_bg};
  --status-green: {s.green};
  --status-green-bg: {s.green_bg};
  --status-gray: {s.gray};
  --status-gray-bg: {s.gray_bg};
  --radius: {self.radius}px;
}}
"""
        return "\n".join(font_face_blocks) + "\n" + vars_block


def list_available_themes(settings: Settings | None = None) -> list[str]:
    """사용 가능한 기본·사용자 정의 테마 이름 목록을 반환한다."""
    cfg = settings or load_settings()
    names: set[str] = set()
    for d in _theme_search_dirs(cfg):
        if d.exists():
            for fp in d.glob("*.yaml"):
                names.add(fp.stem)
            for fp in d.glob("*.yml"):
                names.add(fp.stem)
    return sorted(names)


def _theme_search_dirs(settings: Settings) -> list[Path]:
    dirs: list[Path] = []
    if settings.general.custom_themes_dir:
        dirs.append(settings.resolve_path(settings.general.custom_themes_dir))
    dirs.append(THEMES_DIR)
    return dirs


def load_theme(theme_name_or_path: str | None = None, settings: Settings | None = None) -> Theme:
    """테마 이름 또는 YAML 경로에서 Theme 객체를 로드한다."""
    cfg = settings or load_settings()
    target = theme_name_or_path or cfg.general.default_theme

    # 직접 파일 경로인 경우
    direct_path = Path(target)
    if direct_path.exists() and direct_path.is_file():
        return _read_theme_yaml(direct_path)
    rel_path = PROJECT_ROOT / target
    if rel_path.exists() and rel_path.is_file():
        return _read_theme_yaml(rel_path)

    # 디렉터리 탐색
    for search_dir in _theme_search_dirs(cfg):
        for ext in (".yaml", ".yml"):
            candidate = search_dir / f"{target}{ext}"
            if candidate.exists():
                return _read_theme_yaml(candidate)

    available = ", ".join(list_available_themes(cfg))
    raise FileNotFoundError(
        f"테마 '{target}'을(를) 찾을 수 없습니다. 사용 가능한 테마: {available}"
    )


def _read_theme_yaml(path: Path) -> Theme:
    with path.open("r", encoding="utf-8") as fp:
        data: dict[str, Any] = yaml.safe_load(fp) or {}
    return Theme.model_validate(data)


def find_korean_ttf_path() -> Path | None:
    """Pillow·오버레이용으로 사용할 수 있는 로컬 한글 TTF/OTF 폰트 파일 경로를 반환한다."""
    candidates: list[Path] = []
    if FONTS_DIR.exists():
        for pattern in ("*Pretendard*Bold*", "*Pretendard*Regular*", "*Pretendard*", "*.ttf", "*.otf"):
            candidates.extend(sorted(FONTS_DIR.glob(pattern)))
    # Windows 시스템 폰트 폴백
    for win_font in (
        Path("C:/Windows/Fonts/malgunbd.ttf"),
        Path("C:/Windows/Fonts/malgun.ttf"),
        Path("C:/Windows/Fonts/NotoSansKR-VF.ttf"),
    ):
        if win_font.exists():
            candidates.append(win_font)

    for c in candidates:
        if c.exists() and c.suffix.lower() in {".ttf", ".otf"}:
            return c
    return None
