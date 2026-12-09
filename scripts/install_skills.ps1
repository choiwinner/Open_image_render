# OpenCode 전역 스킬 경로(~/.config/opencode/skills)로 보고서 비주얼 스킬 11종을 복사 설치한다.
param(
    [string]$TargetDir = (Join-Path $HOME ".config\opencode\skills")
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SourceDir = Join-Path $RepoRoot ".opencode\skills"

if (-not (Test-Path $SourceDir)) {
    throw "스킬 소스 폴더를 찾을 수 없습니다: $SourceDir"
}

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

$skills = Get-ChildItem -Path $SourceDir -Directory
foreach ($skill in $skills) {
    $dest = Join-Path $TargetDir $skill.Name
    if (Test-Path $dest) {
        Remove-Item -Recurse -Force $dest
    }
    Copy-Item -Recurse -Force $skill.FullName $dest
    Write-Host "[설치 완료] $($skill.Name) -> $dest"
}

Write-Host ""
Write-Host "총 $($skills.Count)개 OpenCode 스킬을 설치했습니다."
Write-Host "참고: 프로젝트 루트($RepoRoot)에서 'uv sync'가 완료되어 있어야 스킬 명령(vizkit)이 동작합니다."
