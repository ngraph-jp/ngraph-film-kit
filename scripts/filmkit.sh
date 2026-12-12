#!/usr/bin/env bash
# Runs the filmkit command line with its own Python environment, kept outside the plugin folder
# so it survives plugin updates.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export UV_PROJECT_ENVIRONMENT="${FILMKIT_VENV:-$HOME/.cache/ngraph-film-kit/venv}"
# FILMKIT_EXTRA=beats adds librosa (measuring the music's beats); maps adds numpy (`map`).
exec uv run --quiet --project "$ROOT" ${FILMKIT_EXTRA:+--extra "$FILMKIT_EXTRA"} python -m filmkit "$@"
