.PHONY: help install install-dev test test-unit test-property test-replay test-e2e lint format typecheck clean docker-up docker-down db-migrate db-rollback seed run-sim run-live notebook

help:
	@echo "Available targets:"
	@echo "  install        - Install production dependencies"
	@echo "  install-dev    - Install with all dev dependencies"
	@echo "  test           - Run all tests"
	@echo "  test-unit      - Run unit tests only"
	@echo "  test-property  - Run property-based tests"
	@echo "  test-replay    - Run replay tests"
	@echo "  test-e2e       - Run end-to-end tests"
	@echo "  lint           - Run ruff linter"
	@echo "  format         - Run ruff formatter"
	@echo "  typecheck      - Run mypy type checker"
	@echo "  clean          - Clean build artifacts"
	@echo "  docker-up      - Start Docker services"
	@echo "  docker-down    - Stop Docker services"
	@echo "  db-migrate     - Run database migrations"
	@echo "  db-rollback    - Rollback database migrations"
	@echo "  seed           - Seed database with initial data"
	@echo "  run-sim        - Run simulation mode"
	@echo "  run-live       - Run live mode"
	@echo "  notebook       - Start Jupyter notebook"

install:
	pip install -e .

install-dev:
	pip install -e ".[all]"
	pre-commit install

test:
	pytest

test-unit:
	pytest tests/unit -v

test-property:
	pytest tests/property -v -m property

test-replay:
	pytest tests/replay -v -m replay

test-e2e:
	pytest tests/e2e -v -m e2e

lint:
	ruff check src tests

format:
	ruff format src tests

typecheck:
	mypy src

clean:
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf __pycache__/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

db-migrate:
	alembic upgrade head

db-rollback:
	alembic downgrade -1

seed:
	python -m agentmarket.seed

run-sim:
	python -m agentmarket.sim.run --config configs/default.yaml

run-live:
	python -m agentmarket.api.main --mode live

notebook:
	jupyter notebook --ip=0.0.0.0 --port=8888 --no-browser --allow-root
