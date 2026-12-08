# build-images.ps1 - rebuild backend/worker images and restart containers
# NOTE: Docker Desktop is configured with a system proxy (http.docker.internal:3128)
# which breaks apt/pip large downloads. The build MUST clear proxy args.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "==> Building backend image (proxy cleared) ..."
docker build --build-arg HTTP_PROXY= --build-arg HTTPS_PROXY= --build-arg ALL_PROXY= --build-arg "NO_PROXY=*" -t sola-backend:latest backend/
if ($LASTEXITCODE -ne 0) {
    Write-Host "!! BUILD FAILED - containers NOT restarted" -ForegroundColor Red
    exit 1
}

Write-Host "==> Tagging worker image ..."
docker tag sola-backend:latest sola-worker:latest

Write-Host "==> Restarting backend / worker containers ..."
docker compose up -d --force-recreate backend worker

Write-Host "==> Container status:"
docker compose ps
Write-Host "DONE" -ForegroundColor Green
