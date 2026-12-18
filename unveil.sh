#!/usr/bin/env bash
export PYTHONPATH="$HOME/.local/share/unveil${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m unveil "$@"
