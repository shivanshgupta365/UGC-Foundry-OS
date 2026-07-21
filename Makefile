SHELL := /bin/sh

.PHONY: setup dev api web worker scheduler codegen comfyui comfyui-install stop migrate seed test lint format build backup restore diagnostics render-smoke-test models desktop-dev desktop-mac desktop-windows

setup:
	pnpm install
	cd apps/api && python3 -m venv .venv && .venv/bin/python -m pip install -e '.[dev,local-media]'
	docker compose up -d postgres redis
	$(MAKE) migrate
	$(MAKE) seed

models:
	./scripts/setup/download-models.sh

comfyui-install:
	./scripts/setup/install-comfyui.sh

comfyui:
	./scripts/setup/start-comfyui.sh

dev:
	docker compose up -d postgres redis
	pnpm dev

api:
	cd apps/api && .venv/bin/uvicorn ugc_foundry.main:app --reload --host 127.0.0.1 --port 8000

web:
	pnpm --filter @ugc-foundry/web dev

worker:
	pnpm --filter @ugc-foundry/render-worker dev

scheduler:
	pnpm --filter @ugc-foundry/scheduler dev

codegen:
	./scripts/codegen/generate.sh

stop:
	docker compose stop

migrate:
	cd apps/api && .venv/bin/alembic upgrade head

seed:
	cd apps/api && .venv/bin/python -m ugc_foundry.seed

test:
	cd apps/api && .venv/bin/pytest
	pnpm test

lint:
	cd apps/api && .venv/bin/ruff check src tests
	pnpm lint

format:
	cd apps/api && .venv/bin/ruff format src tests
	pnpm format

build:
	pnpm build
	cd apps/api && .venv/bin/python -m compileall src

backup:
	./scripts/backup/backup.sh

restore:
	./scripts/backup/restore.sh "$(BACKUP)"

diagnostics:
	./scripts/diagnostics/check.sh

render-smoke-test:
	pnpm render:smoke

desktop-dev:
	pnpm desktop:dev

desktop-mac:
	pnpm desktop:mac

desktop-windows:
	pnpm desktop:windows
