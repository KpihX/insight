.DEFAULT_GOAL := help
SHELL := /bin/zsh

DC := docker compose
ROOT := $(shell pwd)

.PHONY: help init setup config build up down logs api-logs ps seed demo-seed demo-reset smoke check api-dev frontend-dev push

help:  ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

init:  ## Create local .env and compose override from the templates (never commits secrets)
	@test -f .env || cp .env.example .env
	@test -f docker-compose.override.yml || cp docker-compose.override.example.yml docker-compose.override.yml
	@echo "OK local templates ready - fill NVIDIA_API_KEY and mail credentials in .env"

setup: init  ## Install backend and frontend dependencies locally
	@cd backend && uv sync
	@cd frontend && npm install
	@echo "OK dependencies installed"

config:  ## Validate the composed configuration
	@$(DC) config -q
	@echo "OK docker compose config valid"

build:  ## Build the API and frontend images
	@$(DC) build api frontend

up:  ## Build and start the full production-shaped stack
	@$(DC) up -d --build

down:  ## Stop the full stack
	@$(DC) down

logs:  ## Follow API logs
	@$(DC) logs -f api

api-logs:  ## Follow API logs (alias)
	@$(DC) logs -f api

ps:  ## Show stack status
	@$(DC) ps

seed:  ## Seed the deterministic demo baseline
	@$(DC) exec -T api curl -fsS -X POST http://127.0.0.1:8000/demo/seed

demo-seed:  ## Seed the deterministic demo baseline (alias)
	@$(MAKE) seed

demo-reset:  ## Reset demo data to the deterministic baseline
	@$(DC) exec -T api curl -fsS -X POST http://127.0.0.1:8000/demo/reset

smoke:  ## Run the published-API smoke script against the local stack
	@BASE_URL=http://localhost:8000 ./backend/scripts/api_smoke_test.sh

check:  ## Run backend unit tests and the frontend typecheck
	@cd backend && uv run pytest -q
	@cd frontend && npm run lint

api-dev:  ## Run the FastAPI backend locally with reload (port 8000)
	@cd backend && SAPIENT_DB_DRIVER=mongo uv run uvicorn sapient_api.api.main:app --reload --port 8000

frontend-dev:  ## Run the Vite frontend locally with HMR (port 3000)
	@cd frontend && npm run dev

dev:  ## Run backend and frontend together in this terminal
	@trap 'kill 0' EXIT; \
	  (cd backend && SAPIENT_DB_DRIVER=mongo uv run uvicorn sapient_api.api.main:app --reload --port 8000) & \
	  (cd frontend && npm run dev) & \
	  wait

push:  ## Push the current branch to every configured remote (never automatic)
	@branch="$$(git branch --show-current)"; \
	for remote in $$(git remote); do \
		echo "==> pushing $$branch to $$remote"; \
		git push "$$remote" "$$branch"; \
	done
