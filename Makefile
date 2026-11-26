UV ?= ./.tools/uv
UV_CACHE_DIR ?= .uv-cache
export UV_CACHE_DIR

.PHONY: bootstrap-uv lock sync export test type lint format-check sdd-check ci compose-config compose-up

bootstrap-uv:
	bash scripts/setup/bootstrap_uv.sh

lock:
	$(UV) lock --check

sync:
	$(UV) sync --all-groups

export:
	$(UV) export --no-dev --output-file app/requirements.txt

test:
	$(UV) run pytest

type:
	$(UV) run basedpyright

lint:
	$(UV) run ruff check .

format-check:
	$(UV) run ruff format --check .

sdd-check:
	$(UV) run --script scripts/verification/validate_sdd.py
	$(UV) run --script scripts/verification/validate_traceability.py

ci: lint format-check type test sdd-check

compose-config:
	docker compose config

compose-up:
	docker compose up -d
