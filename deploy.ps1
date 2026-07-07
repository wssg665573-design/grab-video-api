# One-shot deploy script for grab-video-api
# Run this in PowerShell from the api/ directory after creating the GitHub repo

$ErrorActionPreference = "Stop"

# Get the GitHub URL from user
$repoUrl = Read-Host "Enter your GitHub repo URL (e.g. https://github.com/USER/grab-video-api.git)"

# Validate URL
if ($repoUrl -notmatch "^https://github\.com/[^/]+/[^/]+\.git$") {
  Write-Host "❌ Invalid URL format" -ForegroundColor Red
  exit 1
}

# Init and commit
Write-Host ""
Write-Host "→ Initializing git..." -ForegroundColor Cyan
git init
git add .
git commit -m "Initial: video-grabber download API"

# Set main branch and remote
git branch -M main
Write-Host "→ Setting remote: $repoUrl" -ForegroundColor Cyan
git remote add origin $repoUrl

# Push
Write-Host ""
Write-Host "→ Pushing to GitHub (will prompt for credentials if needed)..." -ForegroundColor Cyan
git push -u origin main

if ($LASTEXITCODE -eq 0) {
  Write-Host ""
  Write-Host "✓ Pushed successfully!" -ForegroundColor Green
  Write-Host ""
  Write-Host "Next steps:" -ForegroundColor Yellow
  Write-Host "  1. Go to https://render.com"
  Write-Host "  2. New Web Service → Connect your repo"
  Write-Host "  3. Render auto-detects render.yaml"
  Write-Host "  4. Click Apply and wait 3-5 min"
  Write-Host "  5. Send the URL (https://grab-video-api-xxxx.onrender.com) to me"
} else {
  Write-Host "✗ Push failed. Check your GitHub credentials and try again." -ForegroundColor Red
}
