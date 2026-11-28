$Eatlas = Get-Command eatlas -CommandType Application -ErrorAction SilentlyContinue
if ($Eatlas) {
    & $Eatlas.Source @args
    exit $LASTEXITCODE
}
[Console]::Error.WriteLine('{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"next_action":"Use the supplied wheel or approve uvx --from evidence-atlas==0.1.0 eatlas."}')
exit 5
