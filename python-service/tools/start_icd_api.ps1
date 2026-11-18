$ErrorActionPreference = "Stop"

$composePath = Join-Path (Resolve-Path ".").Path "docker-compose.yml"

if (-not (Test-Path $composePath)) {
    throw "docker-compose.yml not found. Run this script from the project root."
}

docker compose up -d icd-api

Write-Host ""
Write-Host "ICD-API local service is starting."
Write-Host "Swagger:     http://localhost:8000/swagger/index.html"
Write-Host "Coding Tool: http://localhost:8000/ct11"
Write-Host "Browser:     http://localhost:8000/browse11"
Write-Host ""
Write-Host "The first run may take a while because the container downloads ICD-11 data."
