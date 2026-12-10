#!/usr/bin/env bash
# OpenCode 전역 스킬 경로(~/.config/opencode/skills)로 보고서 비주얼 스킬 12종을 설치한다.
# 사용법: bash scripts/install_skills.sh [대상_디렉터리] [--install-tool]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SRC_DIR="${REPO_ROOT}/.opencode/skills"
TARGET_DIR="${HOME}/.config/opencode/skills"
INSTALL_TOOL=false

for arg in "$@"; do
  if [ "${arg}" = "--install-tool" ]; then
    INSTALL_TOOL=true
  else
    TARGET_DIR="${arg}"
  fi
done

mkdir -p "${TARGET_DIR}"

count=0
for skill_path in "${SRC_DIR}"/*; do
  [ -d "${skill_path}" ] || continue
  skill_name="$(basename "${skill_path}")"
  rm -rf "${TARGET_DIR:?}/${skill_name}"
  cp -R "${skill_path}" "${TARGET_DIR}/${skill_name}"
  echo "[설치 완료] ${skill_name} -> ${TARGET_DIR}/${skill_name}"
  count=$((count + 1))
done

if [ "${INSTALL_TOOL}" = true ]; then
  echo ""
  echo "[엔진 전역 등록] uv tool install --editable ${REPO_ROOT} ..."
  uv tool install --editable "${REPO_ROOT}"
  echo "[엔진 등록 완료] 이제 어느 폴더에서나 'vizkit ...' 명령을 실행할 수 있습니다."
fi

echo ""
echo "총 ${count}개 OpenCode 스킬을 설치했습니다."
echo "주의: 스킬(SKILL.md)은 지침서이며 실제 렌더링은 Python 엔진(vizkit)이 수행합니다."
if [ "${INSTALL_TOOL}" = false ]; then
  echo "  - 프로젝트 폴더(${REPO_ROOT}) 안에서 OpenCode 실행: 'uv sync' 후 바로 사용 가능"
  echo "  - 다른 작업 폴더에서도 전역 사용하려면 '--install-tool' 옵션을 붙이거나 아래 명령을 실행하세요:"
  echo "    uv tool install --editable \"${REPO_ROOT}\""
fi
