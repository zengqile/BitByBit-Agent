# 一键启动 v1-memory：后端 :8001 + 前端 :5174
# 第一次跑会自动建 .venv、装依赖；之后是秒开。
$ErrorActionPreference = "Stop"

$here = $PSScriptRoot
$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$fe = Join-Path $here "frontend"

if (-not (Test-Path $py)) {
  Write-Host "==> 创建虚拟环境 .venv" -ForegroundColor Cyan
  python -m venv $venv
  & $py -m pip install --disable-pip-version-check -q -r (Join-Path $here "backend\requirements.txt")
}

if (-not (Test-Path (Join-Path $fe "node_modules"))) {
  Write-Host "==> 安装前端依赖" -ForegroundColor Cyan
  Push-Location $fe
  npm install --no-audit --no-fund
  Pop-Location
}

Write-Host "==> 后端 http://127.0.0.1:8001" -ForegroundColor Green
Write-Host "==> 前端 http://127.0.0.1:5174" -ForegroundColor Green

Start-Process -FilePath $py `
  -ArgumentList "-m", "uvicorn", "main:app", "--reload", "--port", "8001" `
  -WorkingDirectory (Join-Path $here "backend")

Start-Sleep -Seconds 2
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $fe
Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5174"
