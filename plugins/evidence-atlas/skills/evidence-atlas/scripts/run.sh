#!/bin/sh
if command -v eatlas >/dev/null 2>&1; then
    exec eatlas "$@"
fi
printf '%s\n' '{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"next_action":"Use the supplied wheel or approve uvx --from evidence-atlas==0.1.0 eatlas."}' >&2
exit 5
