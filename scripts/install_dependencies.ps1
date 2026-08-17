$ErrorActionPreference = "Stop"

$pythonPath = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw "No compatible Python runtime was found. Install Python 3.12 or newer first."
    }
    $pythonPath = $pythonCommand.Source
}

& $pythonPath -m pip install "pdfplumber>=0.11,<0.12" "pypdf>=6,<7"
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed with exit code $LASTEXITCODE."
}

[PSCustomObject]@{
    python = $pythonPath
    installed = @("pdfplumber>=0.11,<0.12", "pypdf>=6,<7")
} | ConvertTo-Json -Compress
