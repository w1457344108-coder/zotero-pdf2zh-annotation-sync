param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]] $SyncArguments
)

$pythonPath = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw "No compatible Python runtime was found."
    }
    $pythonPath = $pythonCommand.Source
}

$syncScript = Join-Path $PSScriptRoot "sync.py"
& $pythonPath $syncScript @SyncArguments
exit $LASTEXITCODE
