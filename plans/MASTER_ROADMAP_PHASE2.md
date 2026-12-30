# Valheim 1.0 Party Mods Suite — Phase-2 Master Orchestration & Coexistence Roadmap

> **Workspace Root:** `/Users/nharder/Desktop/Games/valheim-mods`  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Baseline:** Phase-1 4-Mod Suite (`ValheimPropHunt v1.5.0`, `ValheimTTT v3.4.0`, `ValheimFlood v1.0.0`, `ValheimDeathrun v1.0.0`; `4,275/4,275` tests passing)  
> **Execution Mode:** Autonomous `/goal` multi-milestone orchestration with 5-hour quota auto-resume & atomic disk checkpoints (`.overnight-goal-state.md` + `plans/MASTER_ROADMAP_PHASE2.md`).

---

## 1. Executive Overview & Phase-2 Vision

Phase 2 elevates `/Users/nharder/Desktop/Games/valheim-mods` from a verified 4-mod suite into a **battle-hardened, party-night-ready 5-mod Valheim 1.0 Party Suite** with one-click friend distribution. All **5 tracks** are delivered across **6 cohesive per-mod release milestones (`M1..M6`)** so each mod ships cleanly, independently, and with zero cross-mod compile-time coupling:

- **Track 1 — Multiplayer Hardening & Bugfix Sweep (`plans/04`):** Dedicated & listen-server desync hardening, `Minimap.UpdateExplore` isolation across all 4 gamemode mods, `zdo.Persistent = false` ephemeral guarantees, `SavedUtcTicks` staleness-guarded snapshots, `Game.SavePlayerProfile(bool, bool)` 2-arg safety, reconnect/disconnect cleanup, and zero-leak arena teardown.
- **Track 2 — AI 2.0: `VisEquipment` + Sky NavMesh + Tactical Brains (`plans/05`):** Authentic Viking-geared bots (`VisEquipment` armor/weapons/shields/capes), lightweight grid/waypoint Sky NavMesh pathing above `Y=5600` (where Unity terrain NavMesh does not exist), and role-aware tactical brains across Prop Hunt, TTT, Flood, and Deathrun.
- **Track 3 — Audio, Music, Capture, Camera & Radar Polish (`plans/06`):** Procedural/vanilla SFX & tense round stingers, smooth spectator/kill-cam/cinematic transitions, proximity/objective radar polish, and streamlined highlight/HUD capture presentation.
- **Track 4 — Authentic Valheim 1.0 Twists (`plans/06`):** Distinct Norse/Valheim 1.0 gameplay mechanics per mod (weather/biome hazards, Viking gear interactions, rune/Forsaken-flavored events, Ashlands/Mistlands/Ocean-authentic props and traps) without touching survival world state.
- **Track 5 — `ValheimPartyHub v1.0.0` (`[F2]`) & Friend Bundler (`plans/07`):** A new 5th zero-ZDO coordinator mod providing the `[F2]` Party Night Playlist, cross-mod scoreboard/session stats, `10s` Bifrost Intermission snapshot-restore barrier between playlist legs, and one-click `AllInOne.zip` + Thunderstore/r2modman `.r2z` friend bundles.

### Suite Lineup & Target Releases

| Milestone | Mod / Deliverable | Baseline -> Target | Repository / Submodule | Core Phase-2 Scope |
|---|---|---|---|---|
| **M1** | **ValheimPropHunt** | `v1.5.0` (`181b03b`) -> **`v1.6.0`** | `valheim-prop-hunt/` (`NickHarder/valheim-prop-hunt`) | Track 1 hardening (`Minimap.UpdateExplore`, `zdo.Persistent=false`, `SavedUtcTicks` snapshot guard) + Track 2 AI 2.0 (`VisEquipment` + Sky NavMesh + Prop/Hunter/GuessWho brains) + Track 3 Audio/Camera/Radar/Capture polish + Track 4 Valheim 1.0 twists + `AppDomain` PartyHub provider & `OnRoundCompleted` hook |
| **M2** | **ValheimTTT** | `v3.4.0` (`aea89de`) -> **`v3.5.0`** | `valheim-ttt/` (`NickHarder/valheim-ttt`) | Track 1 hardening (`Minimap.UpdateExplore`, `zdo.Persistent=false`, `SavedUtcTicks` guard, `0` unauthorized `zdo.Set(`) + Track 2 AI 2.0 (`VisEquipment` + Sky NavMesh + Traitor/Detective/Innocent deduction brains) + Track 3 Audio/Camera/Radar/Capture polish + Track 4 Valheim 1.0 twists + `AppDomain` PartyHub provider & `OnRoundCompleted` hook |
| **M3** | **ValheimFlood** | `v1.0.0` (`1f297bb`) -> **`v1.1.0`** | `valheim-flood/` (`NickHarder/valheim-flood`) | Track 1 hardening (`Minimap.UpdateExplore`, `zdo.Persistent=false`, `SavedUtcTicks` guard, ocean/basin cleanup) + Track 2 AI 2.0 (`VisEquipment` + Sky/Raft NavMesh + Builder/Boarder/Repairer brains) + Track 3 Audio/Camera/Radar/Capture polish + Track 4 Valheim 1.0 twists + `AppDomain` PartyHub provider & `OnRoundCompleted` hook |
| **M4** | **ValheimDeathrun** | `v1.0.0` (`a55f3d8`) -> **`v1.1.0`** | `valheim-deathrun/` (`NickHarder/valheim-deathrun`) | Track 1 hardening (`Minimap.UpdateExplore`, `zdo.Persistent=false`, `SavedUtcTicks` guard, trap/trigger sync) + Track 2 AI 2.0 (`VisEquipment` + Sky Gauntlet NavMesh + Runner/Death/Siege brains) + Track 3 Audio/Camera/Radar/Capture polish + Track 4 Valheim 1.0 twists + `AppDomain` PartyHub provider & `OnRoundCompleted` hook |
| **M5** | **ValheimPartyHub** | *(New 5th Mod)* -> **`v1.0.0`** | `valheim-party-hub/` (`NickHarder/valheim-party-hub`) | Zero-ZDO `[F2]` Party Night Playlist UI (`[Shift+F2]` vanilla `ConnectPanel.Update` pass-through), `/party` & `party_*` commands, `PHUB_*` RPCs, pure-BCL `AppDomain` provider discovery, `10s` Bifrost Intermission snapshot-restore barrier, cross-mod podium & session history |
| **M6** | **5-Mod Unification & Friend Bundler** | 4-Mod -> **5-Mod Suite** | Root `valheim-mods` | Register `valheim-party-hub` submodule; upgrade `scripts/party-mods.sh`, `scripts/verify-coexistence.py` (31 hotkeys, 5 mods, `AppDomain` bus), `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, root `README.md`; build & verify `AllInOne.zip` + `.r2z` r2modman/Gale friend bundles |

### Companion Plan Index

Read the exact companion spec(s) before starting each milestone wave:

1. **Track 1 — Multiplayer Hardening & Bugfix Sweep:** [`plans/04_MULTIPLAYER_HARDENING_AND_BUGFIX_SWEEP.md`](file:///Users/nharder/Desktop/Games/valheim-mods/plans/04_MULTIPLAYER_HARDENING_AND_BUGFIX_SWEEP.md)
2. **Track 2 — AI 2.0 (`VisEquipment`, Sky NavMesh & Tactical Brains):** [`plans/05_AI_2_0_VISEQUIPMENT_SKY_NAVMESH_AND_BRAINS.md`](file:///Users/nharder/Desktop/Games/valheim-mods/plans/05_AI_2_0_VISEQUIPMENT_SKY_NAVMESH_AND_BRAINS.md)
3. **Tracks 3 & 4 — Audio, Music, Capture, Camera, Radar & Valheim 1.0 Twists:** [`plans/06_POLISH_AUDIO_CAPTURE_AND_VALHEIM_TWISTS.md`](file:///Users/nharder/Desktop/Games/valheim-mods/plans/06_POLISH_AUDIO_CAPTURE_AND_VALHEIM_TWISTS.md)
4. **Track 5 — `ValheimPartyHub` (`[F2]`) & Friend Bundler (`AllInOne.zip` + `.r2z`):** [`plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md`](file:///Users/nharder/Desktop/Games/valheim-mods/plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md)

---

## 2. Authoritative 5-Mod Coexistence Matrix (Non-Negotiable)

Every GUID, mutex token, coordinate, RPC/ZDO prefix, `AppDomain` bus key, and default hotkey below is a **hard contract** enforced statically by `scripts/verify-coexistence.py` and each mod's `Mono.Cecil` audit suite. Any drift fails the release gate.

| Mod | Version | BepInEx GUID | Mutex Token (`ActiveGamemode`) | Chat / Console Prefix | 2D `(X, Z)` & `Y` Coordinates | RPC Prefix | ZDO Key Prefix | Default Hotkeys | World Safety |
|---|---|---|---|---|---|---|---|---|---|
| **ValheimPropHunt** | `v1.6.0` | `com.nharder.valheimprophunt` | `"PropHunt"` | `/ph` | NE quadrant `(4096, 5600, 4096)` | `PH_*` | `ph_*` | **12 keys:** `F4, F3, G, Q, E, F, T, X, C, R, K, U` | `Minimap.UpdateExplore` blocked while active; `zdo.Persistent = false`; `SavedUtcTicks` snapshot guard; zero terrain edits |
| **ValheimTTT** | `v3.5.0` | `com.valheimttt.mod` | `"TTT"` | `/ttt` / `ttt_*` | SW quadrant `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)` | `TTT_*` | `ttt_*` | **10 keys:** `V, Y, M, B, I, H, J, F6, F1, Z` | `Minimap.UpdateExplore` blocked while active; `zdo.Persistent = false`; `SavedUtcTicks` guard; **`0` unauthorized `zdo.Set(`** |
| **ValheimFlood** | `v1.1.0` | `com.nharder.valheimflood` | `"Flood"` | `/flood` / `flood_*` | NW quadrant `(-4096, Y, 4096)` — Sky basin `Y=5600` + deep-ocean `WorldGenerator.GetHeight < 10f` near `(-4096, 30, 4096)` | `VF_*` | `vf_*` | **4 keys:** `F7, N, O, P` | `Minimap.UpdateExplore` blocked while active; `zdo.Persistent = false`; `SavedUtcTicks` guard; strict NW bounds; zero terrain edits |
| **ValheimDeathrun** | `v1.1.0` | `com.nharder.valheimdeathrun` | `"Deathrun"` | `/dr` / `dr_*` | SE quadrant `(4096, 5600, -4096)` | `DR_*` | `dr_*` | **4 keys:** `F8, F9, L, Semicolon` (`;`) | `Minimap.UpdateExplore` blocked while active; `zdo.Persistent = false`; `SavedUtcTicks` guard; zero terrain edits |
| **ValheimPartyHub** | `v1.0.0` | `com.nharder.valheimpartyhub` | Coordinator *(reads/writes via providers)* | `/party` / `party_*` | **`0` ZDOs** *(UI + RPC coordinator only)* | `PHUB_*` | **`0` ZDO keys** | **1 key:** **`F2`** *(`[Shift+F2]` passes through to vanilla `ConnectPanel.Update`!)* | Zero world objects, zero ZDO mutations, zero terrain edits; enforces `10s` Bifrost Intermission snapshot-restore barrier between playlist legs |

### 2.1 31 Unique Default Hotkeys (`0` Overlap)

- **ValheimPropHunt (12):** `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U`
- **ValheimTTT (10):** `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z`
- **ValheimFlood (4):** `F7`, `N`, `O`, `P`
- **ValheimDeathrun (4):** `F8`, `F9`, `L`, `Semicolon` (`;`)
- **ValheimPartyHub (1):** `F2` (plain `F2` toggles Party Hub; `LeftShift`/`RightShift` + `F2` **MUST** pass through untouched to vanilla `ConnectPanel.Update` so players can always view vanilla server/network diagnostics)
- **Reserved & Untouched:** `W, A, S, D`, `Space`, `Tab`, `Esc`, `F5` (console), `F10–F12`, `0–9` hotbar.
- **Invariant:** `|Union| == 31`, `|Intersection(i, j)| == 0` for all `i != j`.

### 2.2 Strict 2D `(X, Z)` Spatial Isolation (`ZoneSystem.GetZone` ignores `Y`)

- Adjacent-quadrant pairwise 2D distance across `(±4096, ±4096)`: **`8,192m` (`128.0` zones)**.
- Opposite-quadrant diagonal 2D distance: **`11,585.2m` (`181.0` zones)**.
- Distance from `(0, 0)` world spawn: **`5,792.6m` (`90.5` zones)**.
- `ValheimTTT` Holding `(5504, 5200, 5504)` sits **`1,991.2m` (`31.1` zones)** NE of `ValheimPropHunt` `(4096, 5600, 4096)`.
- `ValheimPartyHub` spawns **`0` ZDOs** and occupies no spatial footprint.

### 2.3 Shared Pure-BCL `AppDomain` Bus (Zero Cross-Mod DLL References)

To guarantee every mod loads cleanly standalone or in any combination without hard assembly references, cross-mod coordination uses **strictly pure BCL types** stored on `AppDomain.CurrentDomain`:

| `AppDomain` Data Key | Runtime Type | Contract & Ownership |
|---|---|---|
| `"ValheimPartyMods.ActiveGamemode"` | `string` (`null \| "PropHunt" \| "TTT" \| "Flood" \| "Deathrun"`) | Single-writer server gamemode mutex. Check before match start; always clear back to `null` (when equal to own token) in `try/finally`, match end, abort, disconnect, and `OnDestroy()`. `ValheimPartyHub` reads it and invokes provider start/stop delegates rather than bypassing mod teardown. |
| `"ValheimPartyMods.Providers"` | `ConcurrentDictionary<string, IDictionary<string, object>>` | Lazily initialized with `lock` on first access. Each gamemode mod registers its own dictionary under its token (`"PropHunt"`, `"TTT"`, `"Flood"`, `"Deathrun"`) containing pure-BCL metadata (`DisplayName`, `Version`, `Modes`, `Maps`, `IsActive`, etc.) and `Func<>` / `Action<>` delegates (`StartMatch`, `StopMatch`, `GetStatus`, `GetSnapshotState`) using only BCL primitives/dictionaries. Unregistered cleanly on `OnDestroy()`. |
| `"ValheimPartyMods.OnRoundCompleted"` | `IList<Action<IDictionary<string, object>>>` | Lazily initialized thread-safe callback list. Each gamemode mod fires a normalized pure-BCL summary payload (`Gamemode`, `Mode`, `Map`, `WinnerTeam`, `WinnerIds`, `Scores`, `DurationSeconds`, `CompletedUtcTicks`, `WasAborted`) upon round completion. `ValheimPartyHub` subscribes to advance the Party Night Playlist and record podium/session totals. |

### 2.4 Non-Negotiable Survival-World Safety Guarantees

1. **Minimap Fog-of-War Protection:** All **4** gamemode mods (`PropHunt`, `TTT`, `Flood`, `Deathrun`) MUST Harmony-patch `Minimap.UpdateExplore` and skip exploration updates whenever a player is inside an active minigame or holding/spectator state, preventing permanent fog-of-war reveals at `(±4096, ±4096)`.
2. **Ephemeral Arena ZDOs:** Every arena, prop, raft, ship, trap, barricade, or decoy ZDO spawned by any gamemode mod MUST set `zdo.Persistent = false` (in addition to carrying its `ph_`/`ttt_`/`vf_`/`dr_` tag and explicit teardown sweep), ensuring a hard server kill or crash leaves zero persistent arena junk in `.db` world saves.
3. **Crash-Safe Snapshots with `SavedUtcTicks` Staleness Guard:** Player inventory/health/stamina/position snapshots persisted to disk MUST stamp `SavedUtcTicks` (`DateTime.UtcNow.Ticks`). On reconnect/crash recovery, stale snapshots outside the valid recovery window (or already restored) are safely ignored/archived rather than overwriting fresh survival progress.
4. **`10s` Bifrost Intermission Snapshot-Restore Barrier:** When `ValheimPartyHub` transitions between two legs of a Party Night Playlist (e.g., `PropHunt` -> `Deathrun`), it MUST enforce a **`10s` Bifrost Intermission barrier** after `OnRoundCompleted`:
   - Wait until the previous gamemode finishes restoring all player snapshots, sweeping ephemeral ZDOs, and clearing `"ValheimPartyMods.ActiveGamemode"` to `null`.
   - Hold the intermission countdown (`10s` default, configurable floor) showing next-leg preview & leaderboard while verifying zero active mutex and zero pending restores.
   - Only launch the next leg via `ValheimPartyMods.Providers[nextToken]` once the barrier confirms clean state.

---

## 3. Mandatory Engineering, Valheim 1.0 CIL & Sandbox Guardrails

All 5 mods strictly enforce `/Users/nharder/Desktop/Games/valheim-mods/AGENTS.md`:

### 3.1 Project & Pinned Package Matrix (DO NOT DRIFT)

- **Target Framework:** `net48` (`<LangVersion>latest</LangVersion>`, `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`).
- **Reference Assemblies:** `Microsoft.NETFramework.ReferenceAssemblies` `1.0.3` (clean macOS/Linux `.NET Framework 4.8` compilation without Mono SDK hacks).
- **Dual NuGet Feeds (`NuGet.Config`):**
  - `https://api.nuget.org/v3/index.json`
  - `https://nuget.bepinex.dev/v3/index.json`
- **Pinned Packages:**
  - `JotunnLib` `2.30.3` with `ExcludeAssets="build;buildTransitive" PrivateAssets="all"`
  - `BepInEx.Core` `5.4.21`
  - `HarmonyX` `2.10.2` — **NEVER** upgrade to `2.13+` / `2.16.x` (breaks `BepInExPack_Valheim 5.4.2360`)
  - `BepInEx.AssemblyPublicizer.MSBuild` `0.4.3`
  - `BepInEx.Analyzers` `1.0.8`
  - `Mono.Cecil` `0.11.6` (in test projects)
- **Managed Game Assemblies:**
  - Point `MANAGED_DIR` at `../.valheim-server/valheim_server_Data/Managed` (fetched anonymously from Steam AppID `896660` / Depot `896662` via `./scripts/fetch-valheim-managed.sh`).
  - **NEVER** use the stale `ValheimGameLibs` NuGet package (`0.221.4`, pre-1.0).

### 3.2 Valheim 1.0 Non-Negotiable API & CIL Rules

| API / Constraint | Valheim 1.0 Requirement |
|---|---|
| `Hoverable` interface | Must implement all **3** methods: `GetHoverText()`, `GetHoverName()`, and **`float GetHoverOffset()`**. |
| `Character.Message` | **5 arguments** (`..., bool log = false`). Never patch or invoke the legacy 4-arg signature. |
| `ZInput` right stick | `ZInput.GetJoyRightStickX()` and `ZInput.GetJoyRightStickY()` are **parameterless** in Valheim 1.0.14+. |
| `Game.SavePlayerProfile` | **2 arguments** (`Game.SavePlayerProfile(bool setLogoutPoint, bool force)`). Never call or patch a legacy 1-arg signature. |
| `ZoneSystem.GetZone` | 16-bit `Vector2s`, **strictly 2D `(X, Z)`** (`Y` ignored). |
| `UseValheimNetStandard` collections | **Zero `Queue<T>`** in `UseValheimNetStandard` projects — use `List<T>` to prevent type-forwarding breaks against Valheim's bundled `netstandard.dll`. |
| Headless & Server Authority | Gate headless `Awake()` / UI init with `GUIManager.IsHeadless()`. Gate server authority with `ZNet.instance.IsServer()` — avoid the Valheim 1.0.12 `ZNet.IsDedicated()` false-return trap. |
| Broadcast RPC target | `ZRoutedRpc.Everybody` (`public const long Everybody = 0L`). |
| Player / Peer identity | `peer.m_socket.GetHostName()` returns `"Steam_<id64>"` (`PlatformUserID` string). Normalize consistently for allowlists, scoreboards, snapshots, and PartyHub stats. |
| `ConnectPanel.Update` (`F2`) | `ValheimPartyHub` intercepts plain `[F2]` only; `[Shift+F2]` MUST pass through untouched to vanilla `ConnectPanel.Update`. |
| `Mono.Cecil` static testing | **NEVER** load `assembly_valheim.dll` (or any `assembly_*` game DLL) via `System.Reflection` in tests. Audit Harmony patch targets and **all** CIL `assembly_*` member references statically with `Mono.Cecil 0.11.6`. |

### 3.3 Sandboxed Execution & Parallel Subagent Rules

- **Mandatory Parallel Subagent Fan-Out:**
  - Whenever a milestone wave spans **2 or more independent files, modules, or review angles**, automatically fan out parallel `self` subagents (`invoke_subagent`) with **strict non-overlapping file ownership**.
  - **Coordinator-only ownership:** `Plugin.cs`, `.csproj` / `.sln`, cross-module integration wiring, `dotnet build`, `dotnet test`, packaging, `verify-coexistence.py`, git commits/tags/pushes, and GitHub releases.
- **Sandboxed Commands (`BypassSandbox: false`):**
  ```bash
  dotnet build <sln> -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal
  ```
  All file edits, `dotnet build`, packaging scripts, and `verify-coexistence.py` run **inside** the sandbox.
- **Unsandboxed Commands (`BypassSandbox: true` ONLY for these isolated steps):**
  - `dotnet restore` *(ONLY for brand-new repos such as `valheim-party-hub`, run as its own isolated step)*
  - `dotnet test <test.csproj> -c Release --no-build --disable-build-servers -v:minimal`
  - Root `.git/index.lock` / `git submodule add`
  - `git push`
  - `gh` (`gh repo create`, `gh release create`)
  *(Never elevate a whole command chain when only one step requires `BypassSandbox: true`.)*

---

## 4. 5-Hour Quota Auto-Resume & Atomic Checkpoint Protocol

This orchestration is designed to run unattended across rolling 5-hour model quota windows and interrupted turns without losing progress or stalling.

### 4.1 Step 0 — State Initialization & Standing Daemon Watchdog

Before beginning `M1`, execute `M0` strictly in order:

1. Read `/Users/nharder/Desktop/Games/valheim-mods/.overnight-goal-state.md` and flip `OVERALL_STATUS: IN_PROGRESS`.
2. Register the standing 20-minute daemon watchdog via `schedule`:
   ```text
   schedule(
     CronExpression: "*/20 * * * *",
     IsDaemon: true,
     MaxIterations: 36,
     ExactTiming: false,
     Prompt: "5-hour quota watchdog wakeup: Read .overnight-goal-state.md, plans/MASTER_ROADMAP_PHASE2.md, and git status. If OVERALL_STATUS is COMPLETE, kill this schedule task via manage_task and stop. If paused by a 5-hour quota limit or interrupted turn, immediately resume from the first non-DONE milestone."
   )
   ```
3. Record the returned `TaskId` immediately in **both** `.overnight-goal-state.md` and the **Watchdog & Session State** table in Section 5 below.

### 4.2 Reactive Quota / HTTP 429 Recovery Protocol

If **any** turn, tool call, or `invoke_subagent` hits a 5-hour quota limit, capacity exhaustion, or HTTP `429`:

1. **Persist Atomic State Immediately:** Update `[x]` sub-checkpoints, active wave status, and exact resume instructions in **both** `.overnight-goal-state.md` and `plans/MASTER_ROADMAP_PHASE2.md`.
2. **Checkpoint Verified Work Locally:** If the current milestone (or a clean sub-unit) already builds with `0` errors and passes `100%` of tests, commit it locally so git preserves durable progress before pausing.
3. **Arm One-Shot Retry Wakeup:** Call:
   ```text
   schedule(
     DurationSeconds: 900,
     Prompt: "Quota retry wakeup: Read .overnight-goal-state.md, plans/MASTER_ROADMAP_PHASE2.md, and git status, then resume from the first non-DONE milestone."
   )
   ```
4. **End Turn Cleanly:** Call no further tools and wait for wakeup — never busy-loop, never use shell `sleep`, never burn retries.

### 4.3 Atomic Disk Checkpoints & Final Cleanup

- **On Every Milestone Completion:** Atomically update `[ ] -> [x]` in Section 5 (recording commit SHA, test pass count, release tag/URL, and UTC timestamp) **and** mirror the milestone status into `.overnight-goal-state.md`.
- **On Every Wakeup:** Read `.overnight-goal-state.md`, `plans/MASTER_ROADMAP_PHASE2.md`, and `git status` first. Resume from the first unchecked `[ ]` milestone without redoing `[x]` milestones.
- **Final Cleanup (End of `M6`):**
  1. Set `OVERALL_STATUS: COMPLETE` in `.overnight-goal-state.md`.
  2. Mark all milestones `M0..M6` as `[x] COMPLETE` in Section 5.
  3. List all active schedules via `manage_task(Action: "list")` and cancel **every** active watchdog/retry schedule via `manage_task(Action: "kill", TaskId: "<id>")`.
  4. Update Watchdog Status to `CANCELLED (COMPLETE)` and deliver the final verified 5-mod summary.

---

## 5. Ordered Milestones & Live Checkpoint Tracker (`M0`, `M1..M6`)

### Watchdog & Session State

| Field | Value |
|---|---|
| **Watchdog `TaskId`** | `51749724-5de4-483b-ab28-87a4518f9adb/task-1175` |
| **Watchdog Status** | `CANCELLED (COMPLETE)` |
| **Active Milestone** | `ALL COMPLETE (M0–M6)` |
| **Last Updated (UTC)** | `2026-12-29T23:35:00Z` |
| **Resume Notes** | Phase-2 5-Mod Party Suite 100% COMPLETE & VERIFIED (`4,355/4,355` tests, `4/4` 5-mod coexistence checks PASS, all 5 GitHub Releases published, `AllInOne.zip` + `.r2z` verified, root pushed, watchdog cancelled). |

---

### M0 — Session State & Standing Daemon Watchdog Initialization
- [x] Read `.overnight-goal-state.md` and flip `OVERALL_STATUS: IN_PROGRESS`
- [x] Register daemon watchdog via `schedule(CronExpression: "*/20 * * * *", IsDaemon: true, MaxIterations: 36, ExactTiming: false, Prompt: "5-hour quota watchdog wakeup: Read .overnight-goal-state.md, plans/MASTER_ROADMAP_PHASE2.md, and git status. If OVERALL_STATUS is COMPLETE, kill this schedule task via manage_task and stop. If paused by a 5-hour quota limit or interrupted turn, immediately resume from the first non-DONE milestone.")`
- [x] Record `TaskId` in both `.overnight-goal-state.md` and the Watchdog & Session State table above
- [x] **M0 COMPLETE** — Watchdog `TaskId`: `51749724-5de4-483b-ab28-87a4518f9adb/task-1175` | UTC: `2026-12-29T16:14:00Z`

---

### M1 — `ValheimPropHunt v1.6.0` (`v1.5.0` / `181b03b` -> `v1.6.0`)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-prop-hunt` (`NickHarder/valheim-prop-hunt`)
- **Specs:** `plans/04_MULTIPLAYER_HARDENING_AND_BUGFIX_SWEEP.md`, `plans/05_AI_2_0_VISEQUIPMENT_SKY_NAVMESH_AND_BRAINS.md`, `plans/06_POLISH_AUDIO_CAPTURE_AND_VALHEIM_TWISTS.md`, `plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md`
- **Coexistence Contract:** GUID `com.nharder.valheimprophunt` | Mutex `"PropHunt"` | Prefix `/ph` | NE `(4096, 5600, 4096)` | RPC `PH_*` | ZDO `ph_*` | 12 Hotkeys: `F4, F3, G, Q, E, F, T, X, C, R, K, U`
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 1A (Hardening + `AppDomain` Bus):** Subagent A owns multiplayer hardening patches (`Minimap.UpdateExplore` guard, `zdo.Persistent = false`, `SavedUtcTicks` snapshot staleness guard, `Game.SavePlayerProfile(bool, bool)`, disconnect/teardown audit); Subagent B owns `AppDomain` provider registration (`"ValheimPartyMods.Providers"["PropHunt"]`) & `"ValheimPartyMods.OnRoundCompleted"` emission.
  - **Wave 1B (AI 2.0 + Polish & Twists):** Subagent C owns AI 2.0 (`VisEquipment` visual dressing, Sky NavMesh grid/waypoint navigator, tactical Prop/Hunter/GuessWho brains); Subagent D owns Track 3 & 4 polish (Audio/Music stingers, Camera/Spectator/Capture polish, Radar updates, Valheim 1.0 twists); Subagent E owns expanded unit & `Mono.Cecil` CIL tests.
  - **Wave 1C (Coordinator):** Wire `Plugin.cs`, run sandboxed `dotnet build -c Release`, unsandboxed `dotnet test`, Thunderstore zip packaging & parity check, commit, tag `v1.6.0`, push, and `gh release create`.
- **Sub-checkpoints:**
  - [x] Track 1 hardening complete (`Minimap.UpdateExplore` block, `zdo.Persistent = false`, `SavedUtcTicks` guard, 2-arg `SavePlayerProfile`, multiplayer fixes per `plans/04`)
  - [x] Track 2 AI 2.0 complete (`VisEquipment` + Sky NavMesh + tactical brains per `plans/05`)
  - [x] Tracks 3 & 4 complete (Audio/Music/Capture/Camera/Radar polish + Valheim 1.0 twists per `plans/06`)
  - [x] Track 5 provider bridge complete (`"ValheimPartyMods.Providers"["PropHunt"]` + `"ValheimPartyMods.OnRoundCompleted"` per `plans/07`)
  - [x] Sandboxed Release build passes (`0` errors, `0` DLL warnings)
  - [x] `dotnet test` 100% pass (unit tests + `Mono.Cecil 0.11.6` Harmony & full CIL `assembly_*` audit) — `407 / 407`
  - [x] Bump to `v1.6.0`, build & verify Thunderstore zip, commit, tag `v1.6.0`, push `origin/main` + tag, publish `gh release create v1.6.0`
- [x] **M1 COMPLETE** — Commit: `db47429` | Tests: `407/407` | Release: `https://github.com/NickHarder/valheim-prop-hunt/releases/tag/v1.6.0` | UTC: `2026-12-29T16:31:00Z`

---

### M2 — `ValheimTTT v3.5.0` (`v3.4.0` / `aea89de` -> `v3.5.0`)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-ttt` (`NickHarder/valheim-ttt`)
- **Specs:** `plans/04`, `plans/05`, `plans/06`, `plans/07`
- **Coexistence Contract:** GUID `com.valheimttt.mod` | Mutex `"TTT"` | Prefix `/ttt` & `ttt_*` | SW `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)` | RPC `TTT_*` | ZDO `ttt_*` | 10 Hotkeys: `V, Y, M, B, I, H, J, F6, F1, Z` | **`0` unauthorized `zdo.Set(`**
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 2A (Hardening + `AppDomain` Bus):** Subagent A owns Track 1 hardening (`Minimap.UpdateExplore` guard, `zdo.Persistent = false` via ZDO firewall, `SavedUtcTicks` snapshot guard, 2-arg `SavePlayerProfile`, multiplayer/corpse/karma hardening); Subagent B owns `"ValheimPartyMods.Providers"["TTT"]` & `"ValheimPartyMods.OnRoundCompleted"` emission.
  - **Wave 2B (AI 2.0 + Polish & Twists):** Subagent C owns AI 2.0 (`VisEquipment` role-neutral Viking loadouts, Sky NavMesh pathing, Traitor/Detective/Innocent tactical & deduction brains); Subagent D owns Track 3 & 4 polish (Audio/Music/Capture/Camera/Radar + Valheim 1.0 twists); Subagent E owns expanded tests & `Mono.Cecil` audits (including strict `0` unauthorized `zdo.Set(` check).
  - **Wave 2C (Coordinator):** Wire `Plugin.cs`, sandboxed `dotnet build -c Release`, unsandboxed `dotnet test`, Thunderstore zip packaging & parity check, commit, tag `v3.5.0`, push, and `gh release create`.
- **Sub-checkpoints:**
  - [x] Track 1 hardening complete (`Minimap.UpdateExplore` block, `zdo.Persistent = false`, `SavedUtcTicks` guard, 2-arg `SavePlayerProfile`, **`0` unauthorized `zdo.Set(`** firewall intact per `plans/04`)
  - [x] Track 2 AI 2.0 complete (`VisEquipment` + Sky NavMesh + tactical TTT brains per `plans/05`)
  - [x] Tracks 3 & 4 complete (Audio/Music/Capture/Camera/Radar polish + Valheim 1.0 twists per `plans/06`)
  - [x] Track 5 provider bridge complete (`"ValheimPartyMods.Providers"["TTT"]` + `"ValheimPartyMods.OnRoundCompleted"` per `plans/07`)
  - [x] Sandboxed Release build passes (`0` errors, `0` warnings)
  - [x] `dotnet test` 100% pass (all existing `3,820+` tests + new tests + `Mono.Cecil 0.11.6` Harmony/CIL/ZDO-firewall audits) — `3,832 / 3,832`
  - [x] Bump to `v3.5.0`, build & verify Thunderstore zip, commit, tag `v3.5.0`, push `origin/main` + tag, publish `gh release create v3.5.0`
- [x] **M2 COMPLETE** — Commit: `b44448e` | Tests: `3,832/3,832` | Release: `https://github.com/NickHarder/valheim-ttt/releases/tag/v3.5.0` | UTC: `2026-12-29T16:54:00Z`

---

### M3 — `ValheimFlood v1.1.0` (`v1.0.0` / `1f297bb` -> `v1.1.0`)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-flood` (`NickHarder/valheim-flood`)
- **Specs:** `plans/04`, `plans/05`, `plans/06`, `plans/07`
- **Coexistence Contract:** GUID `com.nharder.valheimflood` | Mutex `"Flood"` | Prefix `/flood` & `flood_*` | NW `(-4096, Y, 4096)` (Sky basin `Y=5600` + deep-ocean `< 10f`) | RPC `VF_*` | ZDO `vf_*` | 4 Hotkeys: `F7, N, O, P`
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 3A (Hardening + `AppDomain` Bus):** Subagent A owns Track 1 hardening (`Minimap.UpdateExplore` guard, `zdo.Persistent = false` on all rafts/ships/props, `SavedUtcTicks` snapshot guard, water/ship desync & teardown fixes); Subagent B owns `"ValheimPartyMods.Providers"["Flood"]` & `"ValheimPartyMods.OnRoundCompleted"` emission.
  - **Wave 3B (AI 2.0 + Polish & Twists):** Subagent C owns AI 2.0 (`VisEquipment` Viking sailors, Sky/Raft NavMesh & buoyancy-aware movement, Builder/Boarder/Repairer tactical brains); Subagent D owns Track 3 & 4 polish (Audio/Music/Capture/Camera/Radar + Valheim 1.0 Ocean/Storm/Sea-Serpent twists); Subagent E owns expanded tests & `Mono.Cecil` CIL audits.
  - **Wave 3C (Coordinator):** Wire `Plugin.cs`, sandboxed `dotnet build -c Release`, unsandboxed `dotnet test`, Thunderstore zip packaging & parity check, commit, tag `v1.1.0`, push, and `gh release create`.
- **Sub-checkpoints:**
  - [x] Track 1 hardening complete (`Minimap.UpdateExplore` block, `zdo.Persistent = false`, `SavedUtcTicks` guard, 2-arg `SavePlayerProfile`, multiplayer/water hardening per `plans/04`)
  - [x] Track 2 AI 2.0 complete (`VisEquipment` + Sky/Raft NavMesh + tactical Flood brains per `plans/05`)
  - [x] Tracks 3 & 4 complete (Audio/Music/Capture/Camera/Radar polish + Valheim 1.0 twists per `plans/06`)
  - [x] Track 5 provider bridge complete (`"ValheimPartyMods.Providers"["Flood"]` + `"ValheimPartyMods.OnRoundCompleted"` per `plans/07`)
  - [x] Sandboxed Release build passes (`0` errors, `0` warnings)
  - [x] `dotnet test` 100% pass (unit tests + `Mono.Cecil 0.11.6` Harmony/CIL/prefix/hotkey audits) — `47 / 47`
  - [x] Bump to `v1.1.0`, build & verify Thunderstore zip, commit, tag `v1.1.0`, push `origin/main` + tag, publish `gh release create v1.1.0`
- [x] **M3 COMPLETE** — Commit: `ab418ab` | Tests: `47/47` | Release: `https://github.com/NickHarder/valheim-flood/releases/tag/v1.1.0` | UTC: `2026-12-29T20:13:00Z`

---

### M4 — `ValheimDeathrun v1.1.0` (`v1.0.0` / `a55f3d8` -> `v1.1.0`)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-deathrun` (`NickHarder/valheim-deathrun`)
- **Specs:** `plans/04`, `plans/05`, `plans/06`, `plans/07`
- **Coexistence Contract:** GUID `com.nharder.valheimdeathrun` | Mutex `"Deathrun"` | Prefix `/dr` & `dr_*` | SE `(4096, 5600, -4096)` | RPC `DR_*` | ZDO `dr_*` | 4 Hotkeys: `F8, F9, L, Semicolon` (`;`)
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 4A (Hardening + `AppDomain` Bus):** Subagent A owns Track 1 hardening (`Minimap.UpdateExplore` guard, `zdo.Persistent = false` on all traps/barricades/ice pads, `SavedUtcTicks` snapshot guard, 3-method `Hoverable` audit, trap trigger & checkpoint desync fixes); Subagent B owns `"ValheimPartyMods.Providers"["Deathrun"]` & `"ValheimPartyMods.OnRoundCompleted"` emission.
  - **Wave 4B (AI 2.0 + Polish & Twists):** Subagent C owns AI 2.0 (`VisEquipment` runners/Loki's Death/Draugr siege gear, Sky Gauntlet NavMesh with hazard-avoidance nodes, Runner/Trap-Master/Derby tactical brains); Subagent D owns Track 3 & 4 polish (Audio/Music/Capture/Camera/Radar + Valheim 1.0 twists); Subagent E owns expanded tests & `Mono.Cecil` CIL audits.
  - **Wave 4C (Coordinator):** Wire `Plugin.cs`, sandboxed `dotnet build -c Release`, unsandboxed `dotnet test`, Thunderstore zip packaging & parity check, commit, tag `v1.1.0`, push, and `gh release create`.
- **Sub-checkpoints:**
  - [x] Track 1 hardening complete (`Minimap.UpdateExplore` block, `zdo.Persistent = false`, `SavedUtcTicks` guard, 2-arg `SavePlayerProfile`, 3-method `Hoverable`, multiplayer/trap hardening per `plans/04`)
  - [x] Track 2 AI 2.0 complete (`VisEquipment` + Sky Gauntlet NavMesh + tactical Deathrun brains per `plans/05`)
  - [x] Tracks 3 & 4 complete (Audio/Music/Capture/Camera/Radar polish + Valheim 1.0 twists per `plans/06`)
  - [x] Track 5 provider bridge complete (`"ValheimPartyMods.Providers"["Deathrun"]` + `"ValheimPartyMods.OnRoundCompleted"` per `plans/07`)
  - [x] Sandboxed Release build passes (`0` errors, `0` warnings)
  - [x] `dotnet test` 100% pass (unit tests + `Mono.Cecil 0.11.6` Harmony/CIL/prefix/hotkey audits) — `42 / 42`
  - [x] Bump to `v1.1.0`, build & verify Thunderstore zip, commit, tag `v1.1.0`, push `origin/main` + tag, publish `gh release create v1.1.0`
- [x] **M4 COMPLETE** — Commit: `d1fa705` | Tests: `42/42` | Release: `https://github.com/NickHarder/valheim-deathrun/releases/tag/v1.1.0` | UTC: `2026-12-29T23:32:00Z`

---

### M5 — `ValheimPartyHub v1.0.0` (New 5th Coordinator Mod)
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-party-hub` (`NickHarder/valheim-party-hub`)
- **Spec:** `plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md`
- **Coexistence Contract:** GUID `com.nharder.valheimpartyhub` | Coordinator (reads/writes via providers) | Prefix `/party` & `party_*` | **`0` ZDOs / `0` ZDO keys** | RPC `PHUB_*` | 1 Hotkey: **`F2`** (`[Shift+F2]` vanilla `ConnectPanel.Update` pass-through)
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 5A (Scaffold — Coordinator):** Scaffold `ValheimPartyHub.sln`, `net48` mod `.csproj`, `NuGet.Config`, pinned Valheim 1.0 package matrix, test `.csproj` (`Mono.Cecil 0.11.6`), and run isolated `dotnet restore` (`BypassSandbox: true`).
  - **Wave 5B (Core Implementation):**
    - Subagent A owns pure-BCL `AppDomain` Bus client (`ValheimPartyMods.ActiveGamemode`, `ValheimPartyMods.Providers`, `ValheimPartyMods.OnRoundCompleted`) + Playlist Engine + **`10s` Bifrost Intermission snapshot-restore barrier** + Cross-Mod Scoreboard / Podium Persistence (`"Steam_<id64>"` normalized).
    - Subagent B owns `PHUB_*` RPC sync (`ZNet.instance.IsServer()`, `ZRoutedRpc.Everybody`), `/party` & `party_*` commands, and `[F2]` / `[Shift+F2]` `ConnectPanel.Update` Harmony pass-through.
    - Subagent C owns `[F2]` Party Hub UI (`GUIManager.IsHeadless()` gated): Installed Mods status, Playlist Queue Builder, Preset Night Rotations, Live Intermission Banner, and Podium/Session Leaderboard.
    - Subagent D owns comprehensive unit tests + `Mono.Cecil 0.11.6` Harmony target, CIL `assembly_*`, **`0` ZDO write**, `PHUB_*` RPC prefix, and `[F2]`/`[Shift+F2]` audits.
  - **Wave 5C (Coordinator):** Wire `Plugin.cs`, sandboxed `dotnet build -c Release`, unsandboxed `dotnet test`, package Thunderstore zip (`manifest.json`, `README.md`, `CHANGELOG.md`, `icon.png`, DLL), create GitHub repo `NickHarder/valheim-party-hub`, push `main` + tag `v1.0.0`, publish `gh release create v1.0.0`, and register `valheim-party-hub` submodule in root `valheim-mods`.
- **Sub-checkpoints:**
  - [x] Solution, `net48` mod `.csproj`, `NuGet.Config`, pinned packages, and `Mono.Cecil` test project scaffolded & restored
  - [x] Pure-BCL `AppDomain` Bus consumer (`ActiveGamemode`, `Providers`, `OnRoundCompleted`), Playlist Engine, and `10s` Bifrost Intermission snapshot-restore barrier implemented
  - [x] `[F2]` Party Hub UI (`GUIManager.IsHeadless()` gated), `[Shift+F2]` vanilla `ConnectPanel.Update` pass-through, `PHUB_*` RPCs, and `/party` & `party_*` commands implemented
  - [x] Sandboxed Release build passes (`0` errors, `0` warnings)
  - [x] `dotnet test` 100% pass (unit tests + `Mono.Cecil 0.11.6` Harmony/CIL/`0`-ZDO/`PHUB_*` audits) — `27 / 27`
  - [x] Thunderstore zip packaged & verified; GitHub repo `NickHarder/valheim-party-hub` created; `main` + tag `v1.0.0` pushed; `gh release create v1.0.0` published; registered as submodule in root `valheim-mods`
- [x] **M5 COMPLETE** — Commit: `710c09e` | Tests: `27/27` | Release: `https://github.com/NickHarder/valheim-party-hub/releases/tag/v1.0.0` | UTC: `2026-12-29T20:32:00Z`

---

### M6 — 5-Mod Workspace Unification, Friend Bundler (`AllInOne.zip` + `.r2z`) & Final Verification
- **Repository:** `/Users/nharder/Desktop/Games/valheim-mods` (root)
- **Spec:** `plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md`
- **Parallel Execution Waves (Non-Overlapping File Ownership):**
  - **Wave 6A (Tooling & Bundler):**
    - Subagent A owns `scripts/verify-coexistence.py` upgrade to 5-mod contract: **31 unique hotkeys (`0` overlap)**, 4 quadrants (`>= 8,192m`) + `0`-ZDO PartyHub check, `PH_*`/`TTT_*`/`VF_*`/`DR_*`/`PHUB_*` RPCs, `ph_*`/`ttt_*`/`vf_*`/`dr_*` + `0` PartyHub ZDO keys, `Minimap.UpdateExplore` & `zdo.Persistent = false` checks across all 4 gamemode mods, `AppDomain` bus contract checks, Thunderstore zip & staging parity.
    - Subagent B owns `scripts/party-mods.sh` (`all | prophunt | ttt | flood | deathrun | partyhub`) + Friend Bundler (`package-all-in-one` generating verified **`AllInOne.zip`** and r2modman/Gale **`.r2z`** profile bundle).
    - Subagent C owns `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, and root `README.md` updates for the 5-mod suite + one-click friend install flow.
  - **Wave 6B (Coordinator — Full Verification Gate & Cleanup):**
    - Run full 5-mod build, test, coexistence audit, server staging, Thunderstore dry-run, and `AllInOne.zip` + `.r2z` bundle verification.
    - Commit root updates + all 5 submodule pointers, push `valheim-mods` to `origin/main`, and publish root bundle release if configured in `plans/07`.
    - Flip `.overnight-goal-state.md` to `OVERALL_STATUS: COMPLETE`, cancel ALL active watchdog schedules via `manage_task(Action: "list")` -> `manage_task(Action: "kill", ...)`, and finalize this roadmap.
- **Sub-checkpoints:**
  - [x] `scripts/verify-coexistence.py` upgraded & passing for all **5 mods** (31 unique hotkeys, 4 quadrants + `0`-ZDO PartyHub, 5 RPC prefixes, 4+0 ZDO prefixes, `Minimap.UpdateExplore`, `zdo.Persistent = false`, `AppDomain` bus)
  - [x] `scripts/party-mods.sh`, `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, and root `README.md` updated for the 5-mod suite
  - [x] Friend Bundler produces verified **`AllInOne.zip`** and r2modman/Gale **`.r2z`** archive containing all 5 mod DLLs, configs, and manifests with zero missing or conflicting files
  - [x] End-to-end verification gate passes 100%:
    1. `./scripts/party-mods.sh verify-coexistence` -> **ALL 5-MOD CHECKS PASS** (`4/4` PASS)
    2. `./scripts/party-mods.sh stage-server /tmp/valheim-5mod-stage --mod all` -> **ALL PASS**
    3. `./scripts/party-mods.sh publish-thunderstore --mod all --dry-run` -> **ALL PASS**
    4. `./scripts/party-mods.sh test --mod all` -> **100% PASS across all 5 mods (`4,355 / 4,355`)**
    5. `AllInOne.zip` + `.r2z` integrity & contents check -> **PASS**
  - [x] Root `valheim-mods` committed with updated submodule pointers and pushed to `origin/main`
  - [x] `.overnight-goal-state.md` set to `OVERALL_STATUS: COMPLETE` and **all** active watchdog schedules cancelled via `manage_task(Action: "list")` -> `manage_task(Action: "kill", ...)`
- [x] **M6 COMPLETE** — Coexistence Audit: `4/4 PASS (31 unique hotkeys, 5 mods)` | Total Tests: `4,355 / 4,355` | Bundle Artifacts: `dist/ValheimPartySuite-AllInOne-1.0.0.zip` + `dist/ValheimPartyNight-Profile.r2z` | UTC: `2026-12-29T23:35:00Z`

---

## 6. Live Execution & Checkpoint Log

| Timestamp (UTC) | Milestone | Event / Gate Result | Commit / Tag | Notes |
|---|---|---|---|---|
| `INIT` | Planning | Created `plans/MASTER_ROADMAP_PHASE2.md` | — | Phase-2 5-mod roadmap initialized (`M0..M6` pending) |
| `2026-12-29T16:31:00Z` | M1 | `ValheimPropHunt v1.6.0` built (0 err / 0 DLL warn), tested (`407/407`), packaged, released | `db47429` / `v1.6.0` | Hardening + AI 2.0 + Music/Radar + 4 Twists + PartyHubBridge |
| `2026-12-29T16:54:00Z` | M2 | `ValheimTTT v3.5.0` built (0 err / 0 warn + ILRepack), tested (`3,832/3,832`), packaged, released | `b44448e` / `v3.5.0` | Hardening + AI 2.0 Suspicion + Music/Radar + 4 Twists + PartyHubBridge |
| `2026-12-29T20:13:00Z` | M3 | `ValheimFlood v1.1.0` built (0 err / 0 warn), tested (`47/47`), packaged, released | `ab418ab` / `v1.1.0` | Hardening + AI 2.0 Cut-Vertex/Drakkar Crew + 3D Audio/Starter Rafts/Capture/Radar + 6 Naval Twists + PartyHubBridge |
| `2026-12-29T20:32:00Z` | M5 | `ValheimPartyHub v1.0.0` built (0 err / 0 warn), tested (`27/27`), packaged, released & submodule added | `710c09e` / `v1.0.0` | New Mod #5: `[F2]` Party Hub (`[Shift+F2]` ConnectPanel pass-through), `0` ZDOs, 10s Bifrost Barrier, Viking Crowns |
| `2026-12-29T23:32:00Z` | M4 | `ValheimDeathrun v1.1.0` built (0 err / 0 warn), tested (`42/42`), packaged, released | `d1fa705` / `v1.1.0` | Hardening + AI 2.0 Loki/Runners/Derby/Einherjar + 6-DOF Cam/Killcam/PB Ghost/Sign Capture/Radar + Mythic Twists + PartyHubBridge |
| `2026-12-29T23:35:00Z` | M6 | 5-Mod Unification & Friend Bundler (`AllInOne.zip` + `.r2z`), `4/4` coexistence PASS, `4,355/4,355` tests PASS | Root pushed | All 5 mods verified, watchdog cancelled, `OVERALL_STATUS: COMPLETE` |
