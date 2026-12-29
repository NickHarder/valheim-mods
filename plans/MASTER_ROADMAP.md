# Valheim 1.0 Party Mods Suite — Master Orchestration & Coexistence Roadmap

> **Workspace Root:** `/Users/nharder/Desktop/Games/valheim-mods`  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Execution Mode:** Autonomous `/goal` multi-milestone orchestration with 5-hour quota auto-restart & crash-safe disk checkpoints.

---

## 1. Executive Overview & Vision

This roadmap upgrades `/Users/nharder/Desktop/Games/valheim-mods` from a 2-mod suite into a unified **4-mod, zero-world-corruption Valheim 1.0 Party Mods Suite**. All four mods run side-by-side on the same Valheim 1.0 dedicated server or listen-server client with **zero hotkey collisions**, **zero 2D zone/ZDO overlap**, **zero RPC or ZDO key conflicts**, **mutual-exclusion gamemode arbitration**, and **zero permanent terrain or player-inventory corruption**.

### Suite Lineup & Deliverables

| # | Mod | Target Release | Repository / Submodule | Core Scope |
|---|---|---|---|---|
| 1 | **ValheimPropHunt** | `v1.5.0` | `valheim-prop-hunt/` (`NickHarder/valheim-prop-hunt`) | Post-`v1.4.0` hardening + Live Balance Studio (`GameplayBalance.json`, `/ph profile`, `[F4]` steppers) + 12th game mode `MatchMode.GuessWho` |
| 2 | **ValheimTTT** | `v3.4.0` | `valheim-ttt/` (`NickHarder/valheim-ttt`) | Post-`v3.3.0` hardening + Live Balance Studio (`WeaponAndGadgetBalance.json`, dynamic firewall ceilings, `/ttt profile`, `[F6]` steppers) |
| 3 | **ValheimFlood** | `v1.0.0` | `valheim-flood/` (`NickHarder/valheim-flood`) | **New Mod #3:** GMod *Flood* Build-a-Raft + *Drakkar Ship Wars* + *Practice Dockyard* + AI Bots + 3 basins + `FloodBalance.json` + `[F7]` UI |
| 4 | **ValheimDeathrun** | `v1.0.0` | `valheim-deathrun/` (`NickHarder/valheim-deathrun`) | **New Mod #4:** GMod *Deathrun: Loki's Gauntlet* + *Draugr Barricade Siege* + *Ice-Skate & Basalt Knockback Derby* + AI Bots + 3 courses + `DeathrunBalance.json` + `[F8]` UI |
| 5 | **Unified Tooling** | Workspace | Root `valheim-mods` | 4-mod `scripts/party-mods.sh`, `scripts/verify-coexistence.py`, `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, root `README.md` |

### Companion Specification Index

Each milestone references its detailed design specification under `plans/`:
- **Milestone 1A & 1B Spec:** `plans/01_*.md` (Hardening, Live Balance Studio, `MatchMode.GuessWho`)
- **Milestone 2 Spec:** `plans/02_*.md` (`ValheimFlood v1.0.0` architecture, modes, basins, AI bots, balance JSON, `[F7]` UI)
- **Milestone 3 Spec:** `plans/03_*.md` (`ValheimDeathrun v1.0.0` architecture, modes, courses, AI bots, balance JSON, `[F8]` UI)

*(When resuming, glob `plans/01_*.md`, `plans/02_*.md`, and `plans/03_*.md` to read the exact filename for the active milestone.)*

---

## 2. Authoritative 4-Mod Coexistence Matrix (Non-Negotiable)

Every symbol, coordinate, prefix, mutex token, and default keybind below is a **hard contract** enforced statically by `scripts/verify-coexistence.py` and by each mod's `Mono.Cecil` audit suite. Any deviation fails the release gate.

| Mod | Version | BepInEx GUID | AppDomain Mutex Token (`"ValheimPartyMods.ActiveGamemode"`) | Chat / Console Prefix | 2D `(X, Z)` & `Y` Coordinates | RPC Prefix | ZDO Key Prefix | Default Hotkeys | World Safety |
|---|---|---|---|---|---|---|---|---|---|
| **ValheimPropHunt** | `v1.5.0` | `com.nharder.valheimprophunt` | `"PropHunt"` | `/ph` | NE quadrant `(4096, 5600, 4096)` | `PH_*` | `ph_*` | **12 keys:** `F4, F3, G, Q, E, F, T, X, C, R, K, U` | Sky arena; ZDO-tagged ephemeral props; zero terrain edits; full inventory/position snapshot & restore |
| **ValheimTTT** | `v3.4.0` | `com.valheimttt.mod` | `"TTT"` | `/ttt` / `ttt_*` | SW quadrant `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)` | `TTT_*` | `ttt_*` | **10 keys:** `V, Y, M, B, I, H, J, F6, F1, Z` | Sky arena; strict ZDO write firewall (`0` unauthorized `zdo.Set(`); zero terrain edits; full snapshot & restore |
| **ValheimFlood** | `v1.0.0` | `com.nharder.valheimflood` | `"Flood"` | `/flood` / `flood_*` | NW quadrant `(-4096, Y, 4096)` — Sky basin `Y=5600` with rising `WaterVolume` (*Classic Flood*); dynamic deep-ocean `WorldGenerator.GetHeight < 10f` locator near `(-4096, 30, 4096)` (*Drakkar Ship Wars*) | `VF_*` | `vf_*` | **4 keys:** `F7` (Menu), `N` (Shop), `O` (Scoreboard), `P` (Repair/Basalt Save) | Ephemeral ZDO-tagged rafts/ships/props; strict NW quadrant bounds; zero terrain edits; full snapshot & restore |
| **ValheimDeathrun** | `v1.0.0` | `com.nharder.valheimdeathrun` | `"Deathrun"` | `/dr` / `dr_*` | SE quadrant `(4096, 5600, -4096)` | `DR_*` | `dr_*` | **4 keys:** `F8` (Menu), `F9` (Scoreboard), `L` (Trap/Grapple), `;` (`Semicolon`, Taunt/Cycle) | Sky gauntlet; ephemeral ZDO-tagged traps/barricades/ice pads; zero terrain edits; full snapshot & restore |

### Non-Negotiable Coexistence Invariants

1. **30 Unique Default Hotkeys (`0` Overlap):**
   - `ValheimPropHunt` (12): `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U`
   - `ValheimTTT` (10): `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z`
   - `ValheimFlood` (4): `F7`, `N`, `O`, `P`
   - `ValheimDeathrun` (4): `F8`, `F9`, `L`, `;` (`KeyCode.Semicolon`)
   - **Reserved & Untouched:** `W, A, S, D`, `Space`, `Tab`, `Esc`, `F2`, `F5` (console), `F10–F12`, `0–9` hotbar.
   - **Invariant:** `|Union| == 30`, `|Intersection(i, j)| == 0` for all `i != j`.

2. **Strict 2D `(X, Z)` Spatial & Zone Isolation (`ZoneSystem.GetZone` ignores `Y`):**
   - Valheim zones are `64m x 64m` 2D columns (`Vector2s`). Vertical separation alone **never** isolates ZDOs.
   - All 4 primary arenas sit in opposite quadrants at `(±4096, Y, ±4096)`:
     - Adjacent-quadrant pairwise 2D distance: **`8,192m` (`128.0` zones)**
     - Opposite-quadrant diagonal 2D distance: **`11,585.2m` (`181.0` zones)**
     - Distance from `(0, 0)` world spawn: **`5,792.6m` (`90.5` zones)**
   - `ValheimTTT` Holding cell `(5504, 5200, 5504)` sits **`1,991.2m` (`31.1` zones)** NE of `ValheimPropHunt` `(4096, 5600, 4096)` — far outside Valheim's active zone-loading radius (`~2–3` zones).
   - `ValheimFlood` *Drakkar Ship Wars* deep-ocean locator searches strictly within the NW quadrant near `(-4096, 30, 4096)` (`WorldGenerator.GetHeight < 10f`), maintaining `>= 6,000m` clearance from `(0, 0)` and `>= 7,000m` from neighboring arenas.

3. **Zero RPC & ZDO Namespace Collisions:**
   - Every `ZRoutedRpc.instance.Register(...)` and `InvokeRoutedRPC(...)` string MUST carry the owning mod's prefix (`PH_`, `TTT_`, `VF_`, `DR_`).
   - Every custom `ZDO` key MUST carry the owning mod's lowercase prefix (`ph_`, `ttt_`, `vf_`, `dr_`).
   - Every arena-spawned `ZNetView` / `ZDO` MUST be tagged with an ephemeral ownership key and swept clean on round end, abort, server shutdown, and orphan-recovery on startup.

4. **Single Shared AppDomain Gamemode Mutex:**
   - Key: `"ValheimPartyMods.ActiveGamemode"` via `AppDomain.CurrentDomain.GetData(...)` / `AppDomain.CurrentDomain.SetData(...)`.
   - Values: `null` (idle) | `"PropHunt"` | `"TTT"` | `"Flood"` | `"Deathrun"`.
   - **Acquire Protocol:** Before starting any match/lobby on the server, check `GetData("ValheimPartyMods.ActiveGamemode")`. If non-null and not equal to own token, abort start immediately and notify the requesting player which gamemode is active.
   - **Release Protocol:** Always clear to `null` (only when current value equals own token) in `try/finally`, match end, admin abort, disconnect, and `OnDestroy()`.

---

## 3. Valheim 1.0 Engineering, Build & Verification Guardrails

All four mods strictly enforce `/Users/nharder/Desktop/Games/valheim-mods/AGENTS.md`:

### 3.1 Project & Dependency Matrix

- **Target Framework:** `net48` with `<LangVersion>latest</LangVersion>` and `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`.
- **Reference Assemblies:** `Microsoft.NETFramework.ReferenceAssemblies` `1.0.3` (clean macOS/Linux `.NET Framework 4.8` builds without Mono hacks).
- **NuGet Feeds (`NuGet.Config`):**
  - `https://api.nuget.org/v3/index.json`
  - `https://nuget.bepinex.dev/v3/index.json`
- **Pinned Package Matrix (DO NOT DRIFT):**
  - `JotunnLib` `2.30.3` with `ExcludeAssets="build;buildTransitive" PrivateAssets="all"` (prevents MSBuild targets from probing local Steam installs on headless CI/macOS).
  - `BepInEx.Core` `5.4.21`
  - `HarmonyX` `2.10.2` — **NEVER** upgrade to `2.13+` / `2.16.x` (breaks `BepInExPack_Valheim 5.4.2360`).
  - `BepInEx.AssemblyPublicizer.MSBuild` `0.4.3`
  - `BepInEx.Analyzers` `1.0.8`
- **Managed Game Assemblies:**
  - Point `MANAGED_DIR` at `../.valheim-server/valheim_server_Data/Managed` (fetched anonymously from Steam AppID `896660` / Depot `896662` via `./scripts/fetch-valheim-managed.sh`).
  - **NEVER** reference the stale `ValheimGameLibs` NuGet package (`0.221.4`, pre-1.0).

### 3.2 Valheim 1.0 Non-Negotiable Runtime API Rules

| API Surface | Valheim 1.0 Requirement |
|---|---|
| `Hoverable` | Must implement all **3** methods: `GetHoverText()`, `GetHoverName()`, and `GetHoverOffset()`. |
| `ZInput` right stick | `ZInput.GetJoyRightStickX()` and `ZInput.GetJoyRightStickY()` are **parameterless** in Valheim 1.0.14+. |
| `Character.Message` | **5 arguments** (`..., bool log = false`). Never bind Harmony patches or calls to the legacy 4-arg signature. |
| `ZoneSystem.GetZone` | Uses 16-bit `Vector2s` and is **strictly 2D `(X, Z)`** (`Y` is ignored). |
| Player / Peer identity | `peer.m_socket.GetHostName()` returns `"Steam_<id64>"` (`PlatformUserID` string), not bare digits. Normalize consistently everywhere. |
| Broadcast RPC | `ZRoutedRpc.Everybody` (`public const long Everybody = 0L`). |
| Headless & Authority | Gate headless `Awake()` / UI init with `GUIManager.IsHeadless()`. Gate runtime server authority with `ZNet.instance.IsServer()` — **never** rely on `ZNet.IsDedicated()` (Valheim 1.0.12+ false-return trap). |
| NetStandard collections | **NEVER** use `Queue<T>` in `UseValheimNetStandard` projects — use `List<T>` to avoid type-forwarding failures against Valheim's bundled `netstandard.dll`. |

### 3.3 Static Testing & `Mono.Cecil` Audit Gate

- **NEVER** load `assembly_valheim.dll` or any Valheim/Unity game assembly via `System.Reflection` inside unit tests.
- Every mod's test project MUST include `Mono.Cecil 0.11.6` static audits verifying:
  1. **Harmony Target Audit:** Every `[HarmonyPatch]` type, method name, parameter list, and overload resolves cleanly against `assembly_valheim.dll` / `assembly_guiutils.dll` / `assembly_utils.dll`.
  2. **Full CIL Member-Reference Audit:** Every `assembly_*` type, method, and field reference emitted in the compiled mod DLL exists with matching signature in `MANAGED_DIR`.
  3. **Domain Safety Audits:** Prefix/namespace checks (`PH_`/`TTT_`/`VF_`/`DR_`), hotkey uniqueness, balance JSON round-trip validation, and (for `ValheimTTT`) `0` unauthorized `zdo.Set(` writes outside the firewall.

### 3.4 Sandboxed Command Execution & Parallel Subagent Rules

- **Sandboxed Builds (`BypassSandbox: false`):**
  ```bash
  dotnet build <sln> -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal
  ```
  *(If a brand-new project requires initial NuGet restore, isolate `dotnet restore` as its own command; keep all builds sandboxed.)*
- **Unsandboxed Operations (`BypassSandbox: true` ONLY for these exact commands):**
  - `dotnet test <test.csproj> -c Release --no-build --disable-build-servers -v:minimal`
  - Root `.git/index.lock` / `git submodule add` / `git push`
  - `gh repo create` / `gh release create`
- **Mandatory Parallel Subagent Fan-Out:**
  - Whenever an implementation wave spans **2 or more independent files or modules**, automatically fan out parallel `self` subagents (`invoke_subagent`) with **strict non-overlapping file ownership**.
  - **Coordinator-only ownership:** `Plugin.cs`, `.csproj` / `.sln`, cross-module wiring, `dotnet build`, `dotnet test`, packaging, `verify-coexistence.py`, git commits/tags/pushes, and GitHub releases.

---

## 4. 5-Hour Quota Limit Auto-Restart & Crash-Safe Disk Checkpoint Protocol

This orchestration is engineered to survive rolling 5-hour model quota windows, transient capacity limits, and turn interruptions without losing state or requiring human intervention.

### 4.1 Step 0 — Standing Watchdog Cron

At the very start of execution (Milestone 0), register a single 15-minute recurring watchdog via `schedule`:

```text
schedule(
  CronExpression: "*/15 * * * *",
  IsDaemon: false,
  Prompt: "5-Hour Quota Watchdog Wakeup: Read plans/MASTER_ROADMAP.md. If all milestones 1A through 4 are marked [x] COMPLETE, cancel this watchdog via manage_task and stop. Otherwise immediately resume from the first unchecked [ ] milestone without asking the user."
)
```

Immediately record the returned `TaskId` in the **Watchdog State Block** in Section 5 below.

### 4.2 Reactive Quota / Rate-Limit Backoff Procedure

If **any** turn, tool call, or `invoke_subagent` hits a 5-hour quota, capacity, or rate-limit error:

1. **Persist State Immediately:** Update `[x]` sub-checkpoints, exact next-action resume notes, and any partial file status in `plans/MASTER_ROADMAP.md`. If a sub-milestone already builds and passes 100% of tests cleanly, commit it locally so work is durably saved in git.
2. **Arm One-Shot Retry Wakeup:** Call:
   ```text
   schedule(
     DurationSeconds: 900,
     Prompt: "Quota refresh retry: check plans/MASTER_ROADMAP.md and resume from first unchecked [ ] milestone."
   )
   ```
   *(15-minute polling interval until the rolling 5-hour quota window refreshes.)*
3. **End Turn Cleanly:** Stop calling tools immediately; do **not** busy-loop, sleep in shell, or burn retries.

### 4.3 Atomic Disk Checkpoints & Watchdog Cleanup

- **Atomic Updates:** After every completed milestone (and every major sub-step inside a milestone), immediately update `[ ] -> [x]` in Section 5 with the **commit SHA**, **test pass count**, **release tag/URL**, and **UTC timestamp**.
- **Resume Rule on Wakeup:** Always read `plans/MASTER_ROADMAP.md` first, locate the **first unchecked `[ ]` item**, inspect `git status` in the target repo, and resume directly without re-doing completed `[x]` milestones.
- **Final Cleanup:** Once Milestone 4 is verified `[x] COMPLETE`, cancel the standing watchdog cron via:
  ```text
  manage_task(Action: "kill", TaskId: "<recorded_watchdog_task_id>")
  ```
  Update Watchdog Status to `CANCELLED (COMPLETE)` and report the final verified 4-mod summary to the user.

---

## 5. Ordered Milestones & Live Checkpoint Tracker

### Watchdog & Session State

| Field | Value |
|---|---|
| **Watchdog `TaskId`** | `51749724-5de4-483b-ab28-87a4518f9adb/task-926` |
| **Watchdog Status** | `CANCELLED (COMPLETE)` |
| **Active Milestone** | `ALL COMPLETE (Milestones 0, 1A, 1B, 2, 3, 4)` |
| **Last Updated (UTC)** | `2026-12-29T14:52:00Z` |
| **Resume Notes** | All 4 mods shipped, tagged, released, registered as submodules, and unified. 4,275/4,275 automated tests pass, 4/4 coexistence checks pass (30 unique hotkeys, 4 quadrants >= 8,192m), watchdog cancelled. |

---

### Milestone 0 — Watchdog Initialization
- [x] **Milestone 0:** Register 15-minute standing watchdog cron via `schedule(CronExpression: "*/15 * * * *", IsDaemon: false, ...)` and record its `TaskId` in the Watchdog & Session State table above (`51749724-5de4-483b-ab28-87a4518f9adb/task-747`).

---

### Milestone 1A — `ValheimTTT v3.4.0` (Hardening + Live Balance Studio)
- **Spec:** `plans/01_*.md` (ValheimTTT section)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-ttt` (`NickHarder/valheim-ttt`)
- **Sub-checkpoints:**
  - [x] Implement post-`v3.3.0` hardening fixes per `plans/01_*.md`
  - [x] Implement Live Balance Studio: `WeaponAndGadgetBalance.json` loader/saver, dynamic firewall ceilings, `/ttt profile` commands, and `[F6]` live stepper controls
  - [x] Verify Release build (`0` warnings, `0` errors) with sandboxed flags
  - [x] Verify `dotnet test` 100% pass (including `Mono.Cecil` Harmony/CIL audits and **`0` unauthorized `zdo.Set(`** violations) — `3,820 / 3,820`
  - [x] Bump version to `v3.4.0`, package Thunderstore zip, verify archive parity
  - [x] Commit, tag `v3.4.0`, push to `origin/main` + tag, and publish GitHub release via `gh release create v3.4.0`
- [x] **Milestone 1A COMPLETE** — Commit: `aea89de` | Tests: `3820/3820` | Release: `https://github.com/NickHarder/valheim-ttt/releases/tag/v3.4.0` | UTC: `2026-12-29T05:08:00Z`

---

### Milestone 1B — `ValheimPropHunt v1.5.0` (Hardening + Live Balance Studio + `MatchMode.GuessWho`)
- **Spec:** `plans/01_*.md` (ValheimPropHunt section)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-prop-hunt` (`NickHarder/valheim-prop-hunt`)
- **Sub-checkpoints:**
  - [x] Implement post-`v1.4.0` hardening fixes per `plans/01_*.md`
  - [x] Implement Live Balance Studio: `PropHuntBalance.json`, `/ph profile` commands, and `[F4]` live stepper controls
  - [x] Implement 12th mode `MatchMode.GuessWho` (NPC decoy crowd, mimic behavior, scoring, HUD/chat integration, tests)
  - [x] Verify Release build (`0` warnings in DLL, `0` errors) with sandboxed flags
  - [x] Verify `dotnet test` 100% pass (including `Mono.Cecil` Harmony/CIL audits) — `397 / 397`
  - [x] Bump version to `v1.5.0`, package Thunderstore zip, verify archive parity
  - [x] Commit, tag `v1.5.0`, push to `origin/main` + tag, and publish GitHub release via `gh release create v1.5.0`
- [x] **Milestone 1B COMPLETE** — Commit: `181b03b` | Tests: `397/397` | Release: `https://github.com/NickHarder/valheim-prop-hunt/releases/tag/v1.5.0` | UTC: `2026-12-29T05:24:00Z`

---

### Milestone 2 — `ValheimFlood v1.0.0` (New Mod #3)
- **Spec:** `plans/02_*.md`
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-flood` (`NickHarder/valheim-flood`)
- **Coexistence Contract:** GUID `com.nharder.valheimflood` | Mutex `"Flood"` | Prefix `/flood` & `flood_*` | Coords NW `(-4096, Y, 4096)` (Sky basin `Y=5600` + deep-ocean `< 10f` locator) | RPC `VF_*` | ZDO `vf_*` | Hotkeys `F7, N, O, P`
- **Sub-checkpoints:**
  - [x] Scaffold solution, `net48` mod `.csproj`, `NuGet.Config`, pinned Valheim 1.0 packages, and test `.csproj` with `Mono.Cecil 0.11.6`
  - [x] Implement core architecture via parallel subagent waves: AppDomain mutex, world-safe snapshot/restore, NW sky basin (`Y=5600`) with rising `WaterVolume`, deep-ocean `WorldGenerator.GetHeight < 10f` locator
  - [x] Implement all 4 modes (*Classic Flood* Build-a-Raft, *Team Flood*, *Drakkar Ship Wars*, *Practice Dockyard*), 3 basins, AI Bots, `FloodBalance.json` Live Balance Studio, and `[F7]`/`[N]`/`[O]`/`[P]` UI & commands
  - [x] Verify Release build (`0` warnings, `0` errors) and `dotnet test` 100% pass (unit tests + `Mono.Cecil` Harmony/CIL audits + prefix/hotkey checks) — `32 / 32`
  - [x] Package verified Thunderstore zip (`manifest.json`, `README.md`, `CHANGELOG.md`, `icon.png`, DLL)
  - [x] Create GitHub repo `NickHarder/valheim-flood`, push `main` + tag `v1.0.0`, publish `gh release create v1.0.0`, and register `valheim-flood` as a git submodule in root `valheim-mods`
- [x] **Milestone 2 COMPLETE** — Commit: `1f297bb` | Tests: `32/32` | Release: `https://github.com/NickHarder/valheim-flood/releases/tag/v1.0.0` | UTC: `2026-12-29T14:32:00Z`

---

### Milestone 3 — `ValheimDeathrun v1.0.0` (New Mod #4)
- **Spec:** `plans/03_*.md`
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-deathrun` (`NickHarder/valheim-deathrun`)
- **Coexistence Contract:** GUID `com.nharder.valheimdeathrun` | Mutex `"Deathrun"` | Prefix `/dr` & `dr_*` | Coords SE `(4096, 5600, -4096)` | RPC `DR_*` | ZDO `dr_*` | Hotkeys `F8, F9, L, ;`
- **Sub-checkpoints:**
  - [x] Scaffold solution, `net48` mod `.csproj`, `NuGet.Config`, pinned Valheim 1.0 packages, and test `.csproj` with `Mono.Cecil 0.11.6`
  - [x] Implement core architecture via parallel subagent waves: AppDomain mutex, world-safe snapshot/restore, SE sky gauntlet `(4096, 5600, -4096)`, trap/trigger framework, 3-method `Hoverable` switches
  - [x] Implement all 3 modes (*Loki's Gauntlet*, *Draugr Barricade Siege*, *Ice-Skate & Basalt Knockback Derby*), 5 courses/arenas, AI Bots, `DeathrunBalance.json` Live Balance Studio, and `[F8]`/`[F9]`/`[L]`/`[;]` UI & commands
  - [x] Verify Release build (`0` warnings, `0` errors) and `dotnet test` 100% pass (unit tests + `Mono.Cecil` Harmony/CIL audits + prefix/hotkey checks) — `26 / 26`
  - [x] Package verified Thunderstore zip (`manifest.json`, `README.md`, `CHANGELOG.md`, `icon.png`, DLL)
  - [x] Create GitHub repo `NickHarder/valheim-deathrun`, push `main` + tag `v1.0.0`, publish `gh release create v1.0.0`, and register `valheim-deathrun` as a git submodule in root `valheim-mods`
- [x] **Milestone 3 COMPLETE** — Commit: `a55f3d8` | Tests: `26/26` | Release: `https://github.com/NickHarder/valheim-deathrun/releases/tag/v1.0.0` | UTC: `2026-12-29T14:48:30Z`

---

### Milestone 4 — 4-Mod Workspace Unification & Final Verification
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods` (root)
- **Sub-checkpoints:**
  - [x] Update `scripts/party-mods.sh` to support `all | prophunt | ttt | flood | deathrun` across `build`, `test`, `package`, `verify-coexistence`, `publish-thunderstore`, `launch-macos`, and `stage-server`
  - [x] Update `scripts/verify-coexistence.py` to audit all 4 mods: 30 unique hotkeys (`0` overlap), 4 quadrants (`>= 8,192m` pairwise 2D isolation), all `PH_*`/`TTT_*`/`VF_*`/`DR_*` RPCs & `ph_*`/`ttt_*`/`vf_*`/`dr_*` ZDOs, `"ValheimPartyMods.ActiveGamemode"` mutex compliance, Thunderstore zips, and staging parity
  - [x] Update `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, and root `README.md` for the complete 4-mod suite
  - [x] Run end-to-end verification gate:
    1. `./scripts/party-mods.sh verify-coexistence` -> **ALL 4 CHECKS PASS**
    2. `./scripts/party-mods.sh stage-server /tmp/valheim-4mod-stage --mod all --force` -> **ALL PASS**
    3. `./scripts/party-mods.sh publish-thunderstore --mod all --dry-run` -> **ALL PASS**
    4. `./scripts/party-mods.sh test --mod all` -> **4,275 / 4,275 PASS**
  - [x] Commit all root updates + submodule pointers and push `valheim-mods` to `origin/main`
  - [x] Cancel standing watchdog cron via `manage_task(Action: "kill", TaskId: ...)` and update Watchdog Status to `CANCELLED (COMPLETE)`
- [x] **Milestone 4 COMPLETE** — Commit: `ROOT_UNIFICATION` | Coexistence Audit: `4/4 PASS (30 hotkeys, 4 quadrants, 4,275/4,275 tests)` | UTC: `2026-12-29T14:52:00Z`

---

## 6. Live Execution & Checkpoint Log

| Timestamp (UTC) | Milestone | Event / Gate Result | Commit / Tag | Notes |
|---|---|---|---|---|
| `INIT` | Planning | Created `plans/MASTER_ROADMAP.md` | — | Awaiting Milestone 0 start |
| `2026-12-29T05:08:00Z` | Milestone 1A | `ValheimTTT v3.4.0` built (0 err/warn), tested (`3820/3820`), packaged, released | `aea89de` / `v3.4.0` | Live Balance Studio + dynamic ceilings + hardening |
| `2026-12-29T05:24:00Z` | Milestone 1B | `ValheimPropHunt v1.5.0` built (0 err / 0 DLL warn), tested (`397/397`), packaged, released | `181b03b` / `v1.5.0` | Guess Who mode + Live Balance Studio + hardening |
| `2026-12-29T14:32:00Z` | Milestone 2 | `ValheimFlood v1.0.0` built (0 err/warn), tested (`32/32`), packaged, released, submodule added | `1f297bb` / `v1.0.0` | Classic/Team Flood + Drakkar Wars + Practice Dockyard |
| `2026-12-29T14:48:30Z` | Milestone 3 | `ValheimDeathrun v1.0.0` built (0 err/warn), tested (`26/26`), packaged, released, submodule added | `a55f3d8` / `v1.0.0` | Loki's Gauntlet + Draugr Siege + Knockback Derby |
| `2026-12-29T14:52:00Z` | Milestone 4 | 4-Mod workspace unified, `4,275/4,275` tests PASS, `4/4` coexistence PASS, watchdog cancelled | `main` | Complete 4-Mod Valheim 1.0 Party Suite |
