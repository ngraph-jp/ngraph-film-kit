#!/usr/bin/env bash
# Runs the filmkit command line with its own Python environment, kept outside the plugin folder
# so it survives plugin updates.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export UV_PROJECT_ENVIRONMENT="${FILMKIT_VENV:-$HOME/.cache/ngraph-film-kit/venv}"
exec uv run --quiet --project "$ROOT" python -m filmkit "$@"
