#!/bin/sh
# Run eatlas from PATH, else from uv's tool bin directory, else from uv's default location.
if command -v eatlas >/dev/null 2>&1; then
    exec eatlas "$@"
fi
if command -v uv >/dev/null 2>&1; then
    bin=$(uv tool dir --bin 2>/dev/null)
    if [ -n "$bin" ] && [ -f "$bin/eatlas" ] && [ -x "$bin/eatlas" ]; then
        exec "$bin/eatlas" "$@"
    fi
fi
for bin in "${XDG_BIN_HOME:-}" "${HOME:+$HOME/.local/bin}"; do
    if [ -n "$bin" ] && [ -f "$bin/eatlas" ] && [ -x "$bin/eatlas" ]; then
        exec "$bin/eatlas" "$@"
    fi
done
printf '%s\n' '{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"next_action":"Install the supplied wheel with uv tool install ./evidence_atlas-0.1.0-py3-none-any.whl, or approve uvx --from evidence-atlas==0.1.0 eatlas."}' >&2
exit 5
