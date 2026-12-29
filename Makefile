# Valheim Party Mods — Workspace Makefile
# Wraps scripts/party-mods.sh for one-command setup, build, test, package,
# macOS modded launch, and dedicated server staging.

SHELL := /usr/bin/env bash
PARTY_CLI := ./scripts/party-mods.sh

MOD ?= all
TARGET ?= ./server-data/BepInEx
FORCE ?=
BUILD ?=
REFRESH ?=
DRY_RUN ?=
ARCH ?=
LOCAL_MANAGED_DIR ?=
EXTRA_ARGS ?=

.PHONY: help setup build test package verify-coexistence publish-thunderstore launch-macos stage-server

help:
	@echo "Valheim Party Mods — Workspace Targets"
	@echo ""
	@echo "  make setup                 Fetch Valheim 1.0 Managed DLLs (FORCE=1, LOCAL_MANAGED_DIR=/path)"
	@echo "  make build                 Build Release binaries (MOD=all|prophunt|ttt, default: all)"
	@echo "  make test                  Run Release tests + Cecil audits (MOD=all|prophunt|ttt)"
	@echo "  make package               Build verified Thunderstore zips (MOD=all|prophunt|ttt)"
	@echo "  make verify-coexistence    Run dual-mod hotkey/spatial/RPC/ZDO/archive parity audit"
	@echo "  make publish-thunderstore  Publish to Thunderstore via tcli (MOD=all|prophunt|ttt, DRY_RUN=1)"
	@echo "  make launch-macos          Launch non-destructive macOS profile (MOD=all|prophunt|ttt,"
	@echo "                             BUILD=1, REFRESH=1, DRY_RUN=1, ARCH=auto|native|x86_64|arm64)"
	@echo "  make stage-server          Stage dedicated server BepInEx plugins & starter configs"
	@echo "                             (TARGET=./server-data/BepInEx, MOD=all|prophunt|ttt, FORCE=1)"
	@echo ""
	@echo "Examples:"
	@echo "  make setup"
	@echo "  make build test package verify-coexistence"
	@echo "  make publish-thunderstore MOD=all DRY_RUN=1"
	@echo "  make launch-macos MOD=all DRY_RUN=1"
	@echo "  make stage-server TARGET=./server-data/BepInEx MOD=all"

setup:
	@$(PARTY_CLI) setup $(if $(FORCE),--force) $(LOCAL_MANAGED_DIR)

build:
	@$(PARTY_CLI) build --mod "$(MOD)"

test:
	@$(PARTY_CLI) test --mod "$(MOD)"

package:
	@$(PARTY_CLI) package --mod "$(MOD)"

verify-coexistence:
	@$(PARTY_CLI) verify-coexistence

publish-thunderstore:
	@$(PARTY_CLI) publish-thunderstore --mod "$(MOD)" $(if $(DRY_RUN),--dry-run)

launch-macos:
	@$(PARTY_CLI) launch-macos \
		--mod "$(MOD)" \
		$(if $(BUILD),--build) \
		$(if $(REFRESH),--refresh) \
		$(if $(DRY_RUN),--dry-run) \
		$(if $(ARCH),--arch "$(ARCH)") \
		$(if $(EXTRA_ARGS),-- $(EXTRA_ARGS))

stage-server:
	@$(PARTY_CLI) stage-server "$(TARGET)" --mod "$(MOD)" $(if $(FORCE),--force)
