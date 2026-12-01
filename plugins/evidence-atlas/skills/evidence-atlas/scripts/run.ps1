# Run eatlas from PATH, else from uv's tool bin directory, else from uv's default location.
# Windows runs only eatlas.exe. An extensionless file there is not a program.
$OnWindows = [System.Environment]::OSVersion.Platform -eq 'Win32NT'
$Name = if ($OnWindows) { 'eatlas.exe' } else { 'eatlas' }
$Target = $null
$Found = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($Found) {
    $Target = $Found.Source
}
if (-not $Target) {
    $Uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Uv) {
        # Capture all output first. Stopping a native pipeline early can change $LASTEXITCODE.
        $Output = @(& $Uv.Source tool dir --bin 2>$null)
        $Code = $LASTEXITCODE
        # Trim first: a blank answer must not become a rooted path such as \eatlas.exe.
        $Bin = if ($Output.Count -gt 0) { ([string]$Output[0]).Trim() } else { '' }
        if ($Code -eq 0 -and $Bin) {
            $Candidate = Join-Path $Bin $Name
            if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
                $Target = $Candidate
            }
        }
    }
}
if (-not $Target) {
    $UserHome = if ($env:USERPROFILE) { $env:USERPROFILE } else { $env:HOME }
    $Dirs = @()
    $XdgBin = if ($env:XDG_BIN_HOME) { $env:XDG_BIN_HOME.Trim() } else { '' }
    if ($XdgBin) { $Dirs += $XdgBin }
    if ($UserHome) { $Dirs += (Join-Path (Join-Path $UserHome '.local') 'bin') }
    foreach ($Dir in $Dirs) {
        $Candidate = Join-Path $Dir $Name
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
            $Target = $Candidate
            break
        }
    }
}
if ($Target) {
    & $Target @args
    exit $LASTEXITCODE
}
[Console]::Error.WriteLine('{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"details":null,"next_action":"Install the CLI with uv tool install evidence-atlas==0.1.0, then retry."}')
exit 5
