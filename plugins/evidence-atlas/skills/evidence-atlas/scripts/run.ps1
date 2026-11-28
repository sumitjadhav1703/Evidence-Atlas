# Run eatlas from PATH, else from uv's tool bin directory, else from uv's default location.
$Target = $null
$Found = Get-Command eatlas -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($Found) {
    $Target = $Found.Source
}
$Names = @('eatlas.exe', 'eatlas')
if (-not $Target) {
    $Uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Uv) {
        # Capture all output first. Stopping a native pipeline early can change $LASTEXITCODE.
        $Output = @(& $Uv.Source tool dir --bin 2>$null)
        $Code = $LASTEXITCODE
        $Bin = if ($Output.Count -gt 0) { [string]$Output[0] } else { '' }
        if ($Code -eq 0 -and $Bin) {
            foreach ($Name in $Names) {
                $Candidate = Join-Path $Bin.Trim() $Name
                if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
                    $Target = $Candidate
                    break
                }
            }
        }
    }
}
if (-not $Target) {
    $UserHome = if ($env:USERPROFILE) { $env:USERPROFILE } else { $env:HOME }
    $Dirs = @()
    if ($env:XDG_BIN_HOME) { $Dirs += $env:XDG_BIN_HOME }
    if ($UserHome) { $Dirs += (Join-Path (Join-Path $UserHome '.local') 'bin') }
    foreach ($Dir in $Dirs) {
        foreach ($Name in $Names) {
            $Candidate = Join-Path $Dir $Name
            if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
                $Target = $Candidate
                break
            }
        }
        if ($Target) { break }
    }
}
if ($Target) {
    & $Target @args
    exit $LASTEXITCODE
}
[Console]::Error.WriteLine('{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"next_action":"Install the supplied wheel with uv tool install ./evidence_atlas-0.1.0-py3-none-any.whl, or approve uvx --from evidence-atlas==0.1.0 eatlas."}')
exit 5
