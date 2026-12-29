param(
    [string]$NodeExe = $env:CHARGENEST_NODE
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "未找到项目虚拟环境。请先执行：python -m venv .venv"
    exit 2
}
if ($NodeExe) {
    $env:CHARGENEST_NODE = $NodeExe
}

& $python (Join-Path $root "verifier\run_backend.py")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $python (Join-Path $root "verifier\run_frontend.py")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Output "后端 verifier 与前端 verifier 全部通过。"
