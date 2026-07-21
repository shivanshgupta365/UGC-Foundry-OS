$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$Destination = Join-Path $RepoRoot "tools/ComfyUI"
if (-not (Test-Path (Join-Path $Destination ".git"))) { git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git $Destination }
python -m venv (Join-Path $Destination ".venv")
$FilteredRequirements = [System.IO.Path]::GetTempFileName()
try {
  Get-Content (Join-Path $Destination "requirements.txt") |
    Where-Object { -not $_.StartsWith("comfyui-workflow-templates==") } |
    Set-Content $FilteredRequirements
  & (Join-Path $Destination ".venv/Scripts/pip.exe") install --timeout 300 --retries 10 -r $FilteredRequirements
} finally {
  Remove-Item $FilteredRequirements -Force -ErrorAction SilentlyContinue
}
Copy-Item (Join-Path $RepoRoot "infrastructure/comfyui/extra_model_paths.yaml") (Join-Path $Destination "extra_model_paths.yaml") -Force
Write-Host "ComfyUI installed."
