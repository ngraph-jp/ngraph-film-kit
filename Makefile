.PHONY: test lint fmt typecheck check cov

test:
	uv run pytest -q

lint:
	uv run ruff check --fix .

fmt:
	uv run ruff format .

typecheck:
	uv run pyright

cov:
	uv run pytest -q --cov=filmkit --cov-report=term-missing

check: fmt lint typecheck test
