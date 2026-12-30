SHELL := /bin/bash
.SHELLFLAGS := -o pipefail -c

PYTHON ?= python3
STYLUA ?= stylua
LUACHECK ?= luacheck
RUFF ?= ruff
TYPOS ?= typos

lib-sources := base.lua set.lua config.lua job.lua queue.lua recurring.lua worker.lua resource.lua
source-sha = `git log -1 --format=%H -- $(lib-sources) api.lua`
test-filter := $(if $(strip $(filter)),-k '$(filter)')

.DEFAULT_GOAL := help

# The scripts are built up over several commands, so a failure part way through would otherwise leave a truncated but up-to-date file.
.DELETE_ON_ERROR:

.PHONY: help
help: ## Print help for targets with comments.
	@echo "Usage: make [target...] [VAR=foo VAR2=bar...]"
	@echo ""
	@grep -Eh '^[a-zA-Z0-9._-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

.PHONY: deps
deps: .venv/bin/activate ## Install dependencies.

.venv/bin/activate: requirements.txt
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	touch $@

.PHONY: outdated
outdated: deps ## List outdated dependencies.
	.venv/bin/pip list --outdated --not-required --exclude pip --disable-pip-version-check

.PHONY: generate
generate: qless.lua qless-lib.lua ## Generate the combined Lua scripts.

qless.lua: qless-lib.lua api.lua
	echo "-- Current SHA: $(source-sha)" > $@
	echo "-- This is a generated file" >> $@
	# Strip all the comments from the source
	cat $^ | grep -Ev '^[[:space:]]*--[^\[]' | grep -Ev '^--$$' >> $@

qless-lib.lua: $(lib-sources)
	echo "-- Current SHA: $(source-sha)" > $@
	echo "-- This is a generated file" >> $@
	cat $^ >> $@

.PHONY: format
format: ## Apply lint and code style fixes.
	$(STYLUA) .
	$(RUFF) check --fix .
	$(RUFF) format .

.PHONY: check
check: ## Check all code.
	$(LUACHECK) .
	$(RUFF) check .
	$(RUFF) format --check --diff .
	$(STYLUA) --check .
	$(TYPOS)

.PHONY: test
test: qless.lua deps ## Run tests. [filter=<pattern>] [REDIS_VERSION=<image tag>] [REDIS_HOST=<host>] [REDIS_PORT=<port>] [REDIS_DB=<number>]
	.venv/bin/python -m unittest discover -s test -p 'test_*.py' -v $(test-filter)

.PHONY: clean
clean: ## Remove generated scripts.
	rm -f qless.lua qless-lib.lua
