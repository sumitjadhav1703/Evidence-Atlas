#!/bin/sh
# Run eatlas from PATH, else from uv's tool bin directory, else from uv's default location.
if command -v eatlas >/dev/null 2>&1; then
    exec eatlas "$@"
fi
if command -v uv >/dev/null 2>&1; then
    # Use the answer only when uv succeeded and printed a directory.
    if bin=$(uv tool dir --bin 2>/dev/null) && [ -n "$bin" ] && [ -f "$bin/eatlas" ] && [ -x "$bin/eatlas" ]; then
        exec "$bin/eatlas" "$@"
    fi
fi
for bin in "${XDG_BIN_HOME:-}" "${HOME:+$HOME/.local/bin}"; do
    if [ -n "$bin" ] && [ -f "$bin/eatlas" ] && [ -x "$bin/eatlas" ]; then
        exec "$bin/eatlas" "$@"
    fi
done
printf '%s\n' '{"code":"CLI_MISSING","message":"The eatlas executable was not found.","retryable":false,"details":null,"next_action":"Install the CLI with uv tool install evidence-atlas==0.1.0, then retry."}' >&2
exit 5
