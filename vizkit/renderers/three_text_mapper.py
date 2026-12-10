"""자연어 텍스트를 분석해 Three.js 3D 씬(ThreeSpec)을 자동 합성하는 매퍼.

오프라인·무GPU 환경에서도 한국어/영문 보고서 문구만 넣으면
계층 아키텍처(layered_arch), 3D KPI 막대(kpi_bars_3d), 3D 프로세스 흐름(flow_3d),
컨셉 일러스트(concept_scene), 아이소메트릭 아이콘(iso_icon)을 자동 구성한다.
"""

from __future__ import annotations

import re
from typing import Any

from vizkit.schemas.specs import (
    ThreeBarItem,
    ThreeLayerItem,
    ThreeSceneNode,
    ThreeSpec,
)

# 지원 3D 아이콘별 한/영 키워드 매핑 (우선순위 순)
ICON_KEYWORD_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("shield", ("보안", "방패", "보호", "방어", "통제", "컴플라이언스", "준법", "security", "shield", "compliance", "zero trust", "제로트러스트", "방화벽")),
    ("lock", ("암호", "잠금", "인증", "접근", "권한", "비밀", "개인정보", "privacy", "lock", "encrypt", "auth", "vault", "key")),
    ("scale", ("법규", "법령", "규제", "정책", "윤리", "거버넌스", "법률", "심의", "위원회", "law", "legal", "regulation", "governance", "policy", "scale")),
    ("search", ("감사", "점검", "모니터링", "탐지", "검증", "조사", "추적", "진단", "audit", "inspect", "monitor", "detect", "search", "review")),
    ("cloud", ("클라우드", "saas", "aws", "azure", "gcp", "외부망", "연계", "cloud", "hybrid", "edge")),
    ("database", ("데이터", "db", "저장", "백업", "로그", "아카이브", "파기", "수집", "database", "data", "storage", "backup", "log")),
    ("server", ("서버", "인프라", "시스템", "플랫폼", "네트워크", "운영", "엔진", "온프레미스", "server", "infra", "system", "platform", "network")),
    ("alert", ("위험", "리스크", "이슈", "경고", "사고", "위반", "장애", "취약", "risk", "alert", "issue", "incident", "threat", "warning")),
    ("document", ("문서", "보고", "증빙", "결재", "계약", "체크리스트", "가이드", "매뉴얼", "승인", "report", "document", "contract", "approval", "evidence")),
    ("users", ("조직", "부서", "현업", "임직원", "사용자", "고객", "교육", "수탁사", "팀", "인력", "user", "team", "org", "people", "training", "partner")),
    ("globe", ("글로벌", "해외", "전사", "생태계", "연결", "표준", "iso", "gdpr", "global", "world", "enterprise", "ecosystem")),
    ("cube_core", ("ai", "인공지능", "모델", "llm", "자동화", "분석", "혁신", "디지털", "모듈", "코어", "핵심", "automation", "analytics", "core", "digital")),
]

# 컨셉 씬에서 텍스트에 하위 항목이 부족할 때 도메인별 보조 노드 프리셋
DOMAIN_DEFAULT_NODES: dict[str, list[tuple[str, str, str]]] = {
    "shield": [
        ("사전 예방", "정책·접근통제 강화", "lock"),
        ("상시 모니터링", "이상징후 실시간 탐지", "search"),
        ("이행 점검", "증빙 및 정기 보고", "document"),
    ],
    "lock": [
        ("데이터 암호화", "전송·저장 구간 보호", "database"),
        ("접근 권한 관리", "최소 권한 원칙 적용", "users"),
        ("보안 감사", "접근 로그 상시 검증", "search"),
    ],
    "scale": [
        ("규제 모니터링", "신규 법령·가이드 추적", "search"),
        ("내부 정책 반영", "사규 및 절차 현행화", "document"),
        ("준수 이행 점검", "부서별 준법 점검", "shield"),
    ],
    "cloud": [
        ("클라우드 인프라", "안전한 자원 분리", "server"),
        ("데이터 파이프라인", "암호화 전송·저장", "database"),
        ("보안 거버넌스", "정책 기반 자동 통제", "shield"),
    ],
    "database": [
        ("수집·정제", "데이터 품질 검증", "cube_core"),
        ("암호화 저장", "접근통제·백업 관리", "lock"),
        ("분석·활용", "컴플라이언스 리포팅", "document"),
    ],
    "cube_core": [
        ("데이터 입력", "정형·비정형 소스 연계", "database"),
        ("안전한 추론", "보안·라이선스 가드", "shield"),
        ("자동 리포팅", "시각화 및 의사결정", "document"),
    ],
}

LAYER_HINT_WORDS = ("계층", "레이어", "layer", "티어", "tier", "스택", "stack", "선 방어", "3선", "아키텍처", "architecture", "구조도", "방어 체계")
FLOW_HINT_WORDS = ("단계", "절차", "프로세스", "흐름", "워크플로", "파이프라인", "로드맵", "step", "flow", "pipeline", "process", "workflow")
ICON_HINT_WORDS = ("아이콘", "icon", "심볼", "symbol", "배지", "emblem", "로고 스타일")


def infer_icon_from_text(text: str, default: str = "shield") -> str:
    """텍스트에서 가장 잘 어울리는 3D 아이콘 이름을 추론한다."""
    lowered = text.lower()
    best_icon = default
    best_hits = 0
    for icon_name, keywords in ICON_KEYWORD_RULES:
        hits = sum(1 for kw in keywords if kw in lowered)
        if hits > best_hits:
            best_hits = hits
            best_icon = icon_name
    return best_icon


def _split_title_and_body(text: str) -> tuple[str, str]:
    """'제목: 본문' 또는 첫 줄/나머지 줄 구조에서 제목과 본문을 분리한다."""
    cleaned = text.strip()
    if "\n" in cleaned:
        lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
        if len(lines) >= 2 and len(lines[0]) <= 42 and not re.search(r"[→\->]|^\d+[\.)]", lines[0]):
            return lines[0].rstrip(":"), "\n".join(lines[1:])
    m = re.match(r"^([^:：\n]{2,42})\s*[:：]\s*(.+)$", cleaned, flags=re.DOTALL)
    if m:
        left, right = m.group(1).strip(), m.group(2).strip()
        # '9월: 86%' 같은 단일 데이터 쌍은 제목으로 분리하지 않음
        if not re.match(r"^[\d.,]+\s*[%건개원명점억만]?$", right):
            return left, right
    short_title = re.split(r"[→\n,，;·]", cleaned)[0].strip()[:34]
    return short_title or "3D 비주얼", cleaned


def _parse_numeric_bars(text: str) -> tuple[list[ThreeBarItem], str, float | None]:
    """텍스트에서 (라벨, 수치) 쌍과 단위, 목표 기준선을 추출한다."""
    target_val: float | None = None
    target_match = re.search(
        r"\(?\s*(?:목표|기준|target)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:%|건|점|개|억원|억|만원|명|배)?\s*\)?",
        text,
        flags=re.IGNORECASE,
    )
    work_text = text
    if target_match:
        target_val = float(target_match.group(1))
        work_text = text[: target_match.start()] + " " + text[target_match.end() :]

    # 구분자(, ; \n /) 단위로 먼저 나눈 뒤 각 항목 끝의 수치를 정확히 분리
    segments = [seg.strip(" -•·()") for seg in re.split(r"[,，;\n/]+", work_text) if seg.strip()]
    item_pat = re.compile(
        r"^(.+?)\s*[:=\s]\s*(\d+(?:\.\d+)?)\s*(%|건|점|개|억원|억|만원|명|배)?$"
    )
    bars: list[ThreeBarItem] = []
    units: list[str] = []
    seen: set[str] = set()
    for seg in segments:
        m = item_pat.match(seg)
        if not m:
            continue
        lbl = m.group(1).strip(" -•·[]():")
        if not lbl or lbl.lower() in {"목표", "기준", "target", "step"} or re.fullmatch(r"\d+", lbl):
            continue
        if lbl in seen:
            continue
        seen.add(lbl)
        val = float(m.group(2))
        unit = m.group(3) or ""
        if unit:
            units.append(unit)
        bars.append(ThreeBarItem(label=lbl[:16], value=val))

    dominant_unit = units[0] if units else ""
    return bars[:8], dominant_unit, target_val


def _parse_item_chunks(body: str) -> list[tuple[str, str, str]]:
    """화살표·줄바꿈·번호·쉼표로 구분된 항목들을 (배지, 제목, 설명) 리스트로 파싱한다."""
    raw_items: list[str]
    if any(sep in body for sep in ("→", "->", "=>", "▶")):
        raw_items = re.split(r"\s*(?:→|->|=>|▶)\s*", body)
    elif "\n" in body:
        raw_items = [ln.strip() for ln in body.splitlines() if ln.strip()]
    elif re.search(r"(?:^|\s)\d+[\.)]\s*", body):
        raw_items = [seg.strip() for seg in re.split(r"(?:^|\s)\d+[\.)]\s*", body) if seg.strip()]
    else:
        raw_items = [seg.strip() for seg in re.split(r"\s*[,，;/|]\s*", body) if seg.strip()]

    parsed: list[tuple[str, str, str]] = []
    for raw in raw_items:
        item = raw.strip(" -•·")
        if not item:
            continue
        badge = ""
        # '1선 현업 부서(자율 점검)' 또는 '[L1] 인프라 - 설명' 패턴 분리
        b_match = re.match(r"^(?:\[([^\]]+)\]|(\d+선|\d+단계|L\d+|Tier\s*\d+|Layer\s*\d+|STEP\s*\d+))\s*[:·-]?\s*(.+)$", item, flags=re.IGNORECASE)
        if b_match:
            badge = (b_match.group(1) or b_match.group(2) or "").strip()
            item = b_match.group(3).strip()

        sub = ""
        p_match = re.match(r"^(.+?)\s*\(([^()]{2,60})\)\s*$", item)
        if p_match:
            item = p_match.group(1).strip()
            sub = p_match.group(2).strip()
        elif " - " in item:
            parts = item.split(" - ", 1)
            item, sub = parts[0].strip(), parts[1].strip()
        elif ":" in item or "：" in item:
            parts = re.split(r"[:：]", item, maxsplit=1)
            item, sub = parts[0].strip(), parts[1].strip()

        if item:
            parsed.append((badge, item[:28], sub[:54]))
    return parsed[:6]


def resolve_three_spec(spec: ThreeSpec) -> ThreeSpec:
    """ThreeSpec의 `template='auto'` 또는 `text` 자연어 입력을 완전한 3D 씬 명세로 해석·보강한다."""
    data = spec.model_dump()
    text = (spec.text or "").strip()
    template = spec.template

    # 1. 명시적 데이터 필드 기반 template 자동 결정 (text 없이 구조화 데이터만 넣은 경우)
    if template == "auto":
        if spec.svg_path or spec.params.get("svg_path"):
            template = "svg_extrude"
        elif spec.image_path or spec.params.get("image_path"):
            template = "screen_mockup"
        elif spec.layers:
            template = "layered_arch"
        elif spec.bars or spec.params.get("values"):
            template = "kpi_bars_3d"
        elif spec.nodes:
            template = "flow_3d" if any("step" in n.badge.lower() for n in spec.nodes) else "concept_scene"
        elif spec.focal_icon and not text:
            template = "iso_icon"

    # 2. 자연어 텍스트가 있을 때 분석하여 템플릿 선택 및 요소 자동 생성
    if text:
        inferred_title, body = _split_title_and_body(text)
        if data["title"] in {"3D 비주얼", ""}:
            data["title"] = inferred_title

        lowered = text.lower()
        bars, unit, target_val = _parse_numeric_bars(body)
        chunks = _parse_item_chunks(body)
        has_arrows = any(sep in body for sep in ("→", "->", "=>", "▶"))
        has_layer_hint = any(w in lowered for w in LAYER_HINT_WORDS)
        has_flow_hint = has_arrows or any(w in lowered for w in FLOW_HINT_WORDS)
        has_icon_hint = any(w in lowered for w in ICON_HINT_WORDS)

        if template == "auto":
            if len(bars) >= 2:
                template = "kpi_bars_3d"
            elif has_layer_hint and len(chunks) >= 2:
                template = "layered_arch"
            elif has_flow_hint and len(chunks) >= 2:
                template = "flow_3d"
            elif has_icon_hint and len(chunks) <= 1:
                template = "iso_icon"
            else:
                template = "concept_scene"

        # 선택된 템플릿별 누락 데이터 채우기
        if template == "kpi_bars_3d" and not data["bars"]:
            if bars:
                data["bars"] = [b.model_dump() for b in bars]
                if not data["unit"] and unit:
                    data["unit"] = unit
                if data["target_line"] is None and target_val is not None:
                    data["target_line"] = target_val
            else:
                # 텍스트만 있고 수치가 없으면 항목 기반 예시 가중치 막대 구성
                fallback_chunks = chunks or [("", inferred_title, "")]
                data["bars"] = [
                    ThreeBarItem(label=t, value=float(70 + i * 8)).model_dump()
                    for i, (_, t, _) in enumerate(fallback_chunks[:5])
                ]

        elif template == "layered_arch" and not data["layers"]:
            layer_chunks = chunks if len(chunks) >= 2 else [
                ("L3", "거버넌스 · 감사", "독립 검증 및 이사회 보고"),
                ("L2", "컴플라이언스 · 통제", "정책 수립 및 상시 모니터링"),
                ("L1", "현업 운영 · 인프라", "1차 자율 점검 및 데이터 보호"),
            ]
            data["layers"] = [
                ThreeLayerItem(
                    title=title,
                    subtitle=sub,
                    icon=infer_icon_from_text(f"{title} {sub}", default="shield"),
                    badge=badge or f"LAYER {idx + 1}",
                ).model_dump()
                for idx, (badge, title, sub) in enumerate(layer_chunks[:5])
            ]

        elif template == "flow_3d" and not data["nodes"]:
            flow_chunks = chunks if len(chunks) >= 2 else [
                ("STEP 01", "현황 진단", "리스크 식별"),
                ("STEP 02", "통제 실행", "보안·절차 적용"),
                ("STEP 03", "상시 검증", "모니터링·보고"),
            ]
            data["nodes"] = [
                ThreeSceneNode(
                    title=title,
                    subtitle=sub,
                    icon=infer_icon_from_text(f"{title} {sub}", default="cube_core"),
                    badge=badge or f"STEP {idx + 1:02d}",
                ).model_dump()
                for idx, (badge, title, sub) in enumerate(flow_chunks[:5])
            ]

        elif template == "iso_icon":
            if not data["focal_icon"]:
                data["focal_icon"] = infer_icon_from_text(text, default="shield")

        elif template == "concept_scene":
            focal = data["focal_icon"] or infer_icon_from_text(text, default="shield")
            data["focal_icon"] = focal
            if not data["nodes"]:
                if len(chunks) >= 2:
                    data["nodes"] = [
                        ThreeSceneNode(
                            title=title,
                            subtitle=sub,
                            icon=infer_icon_from_text(f"{title} {sub}", default=focal),
                            badge=badge or f"0{idx + 1}",
                        ).model_dump()
                        for idx, (badge, title, sub) in enumerate(chunks[:5])
                    ]
                else:
                    # 단일 문장에서 관련 키워드 여러 개 추출 또는 도메인 기본 위성 노드 배치
                    matched_icons: list[str] = []
                    for icon_name, kws in ICON_KEYWORD_RULES:
                        if icon_name != focal and any(kw in lowered for kw in kws):
                            matched_icons.append(icon_name)
                    defaults = DOMAIN_DEFAULT_NODES.get(focal, DOMAIN_DEFAULT_NODES["shield"])
                    nodes: list[dict[str, Any]] = []
                    for idx, (nt, ns, ni) in enumerate(defaults):
                        chosen_icon = matched_icons[idx] if idx < len(matched_icons) else ni
                        nodes.append(
                            ThreeSceneNode(
                                title=nt,
                                subtitle=ns,
                                icon=chosen_icon,
                                badge=f"0{idx + 1}",
                            ).model_dump()
                        )
                    data["nodes"] = nodes

    # 3. 텍스트 없이 기본값 보완
    if template == "auto":
        template = "iso_icon"

    if template == "iso_icon" and not data["focal_icon"]:
        data["focal_icon"] = str(data["params"].get("icon") or "shield")

    if template == "kpi_bars_3d" and not data["bars"]:
        raw_vals = data["params"].get("values") or [68, 79, 88, 95]
        raw_labels = data["params"].get("labels") or [f"항목 {i + 1}" for i in range(len(raw_vals))]
        data["bars"] = [
            ThreeBarItem(label=str(raw_labels[i] if i < len(raw_labels) else f"#{i+1}"), value=float(v)).model_dump()
            for i, v in enumerate(raw_vals)
        ]

    if template == "layered_arch" and not data["layers"]:
        data["layers"] = [
            ThreeLayerItem(title="3선 · 내부감사", subtitle="독립적 적정성 검증", icon="search", badge="3RD").model_dump(),
            ThreeLayerItem(title="2선 · 컴플라이언스", subtitle="정책·상시 모니터링", icon="shield", badge="2ND").model_dump(),
            ThreeLayerItem(title="1선 · 현업 부서", subtitle="업무 수행 및 자율 점검", icon="users", badge="1ST").model_dump(),
        ]

    if template == "concept_scene" and not data["focal_icon"]:
        data["focal_icon"] = "shield"

    data["template"] = template
    return ThreeSpec.model_validate(data)


def build_three_spec_from_text(
    text: str,
    title: str | None = None,
    subtitle: str | None = None,
    template: str = "auto",
    transparent: bool = False,
    export_html: bool = False,
    editable_pptx: bool = False,
    camera_preset: str = "isometric",
) -> ThreeSpec:
    """자연어 텍스트 문자열로부터 완성된 ThreeSpec을 생성한다."""
    raw = ThreeSpec(
        title=title or "3D 비주얼",
        subtitle=subtitle,
        template=template,  # type: ignore[arg-type]
        text=text,
        transparent=transparent,
        export_html=export_html,
        editable_pptx=editable_pptx,
        camera_preset=camera_preset,  # type: ignore[arg-type]
    )
    return resolve_three_spec(raw)
