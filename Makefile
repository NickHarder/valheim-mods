# Valheim Party Mods — Workspace Makefile
# Complete 5-Mod Valheim 1.0 Party Suite (Suite v1.1.0):
#   ValheimPartyHub (v1.1.0) | ValheimPropHunt (v1.7.0) | ValheimTTT (v3.6.0) | ValheimFlood (v1.2.0) | ValheimDeathrun (v1.2.0)
# Wraps scripts/party-mods.sh for one-command setup, build, test, package,
# friend bundle generation, 5-mod coexistence audit, macOS modded launch, and dedicated server staging.

SHELL := /usr/bin/env bash
PARTY_CLI := ./scripts/party-mods.sh

MOD ?= all
TARGET ?= ./server-config/bepinex
FORCE ?=
BUILD ?=
REFRESH ?=
DRY_RUN ?=
ARCH ?=
LOCAL_MANAGED_DIR ?=
EXTRA_ARGS ?=

.PHONY: help setup build test package bundle-party-pack verify-coexistence publish-thunderstore launch-macos stage-server

help:
	@echo "Valheim Party Mods — 5-Mod Suite Workspace Targets (Suite v1.1.0)"
	@echo "  Mods: ValheimPartyHub v1.1.0 | ValheimPropHunt v1.7.0 | ValheimTTT v3.6.0 | ValheimFlood v1.2.0 | ValheimDeathrun v1.2.0"
	@echo ""
	@echo "  make setup                 Fetch Valheim 1.0 Managed DLLs (FORCE=1, LOCAL_MANAGED_DIR=/path)"
	@echo "  make build                 Build Release binaries (MOD=all|prophunt|ttt|flood|deathrun|partyhub, default: all)"
	@echo "  make test                  Run Release tests + Cecil audits + 5-mod integration harness (MOD=all|prophunt|ttt|flood|deathrun|partyhub)"
	@echo "  make package               Build verified Thunderstore zips (MOD=all|prophunt|ttt|flood|deathrun|partyhub)"
	@echo "  make bundle-party-pack     Build 5-mod friend bundles (dist/ValheimPartySuite-AllInOne-1.1.0.zip + .r2z profile)"
	@echo "  make verify-coexistence    Run 5-mod parity audit (31 unique hotkeys, 5 mods, 4 quadrants + 0-ZDO Hub, RPCs/ZDOs/zips & friend bundles)"
	@echo "  make publish-thunderstore  Publish to Thunderstore via tcli (MOD=all|prophunt|ttt|flood|deathrun|partyhub, DRY_RUN=1)"
	@echo "  make launch-macos          Launch non-destructive macOS profile (MOD=all|prophunt|ttt|flood|deathrun|partyhub,"
	@echo "                             BUILD=1, REFRESH=1, DRY_RUN=1, ARCH=auto|native|x86_64|arm64)"
	@echo "  make stage-server          Stage dedicated server BepInEx plugins & starter configs"
	@echo "                             (TARGET=./server-config/bepinex, MOD=all|prophunt|ttt|flood|deathrun|partyhub, FORCE=1)"
	@echo ""
	@echo "Examples:"
	@echo "  make setup"
	@echo "  make build test package bundle-party-pack verify-coexistence"
	@echo "  make build MOD=partyhub"
	@echo "  make bundle-party-pack"
	@echo "  make publish-thunderstore MOD=all DRY_RUN=1"
	@echo "  make launch-macos MOD=all DRY_RUN=1"
	@echo "  make stage-server TARGET=./server-config/bepinex MOD=all"

setup:
	@$(PARTY_CLI) setup $(if $(FORCE),--force) $(LOCAL_MANAGED_DIR)

build:
	@$(PARTY_CLI) build --mod "$(MOD)"

test:
	@$(PARTY_CLI) test --mod "$(MOD)"

package:
	@$(PARTY_CLI) package --mod "$(MOD)"

bundle-party-pack:
	@$(PARTY_CLI) bundle-party-pack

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
