# Master Roadmap — Phase 5: Overnight Live-Motion Animation Verification, All-36-Arena Vanilla Asset & Grounding Sweep, AI/Villager/Swarm Hardening, Proximity UX & `>= 9.4/10` Visual Convergence

- **Status**: `IN_PROGRESS`
- **Watchdog TaskId**: `51749724-5de4-483b-ab28-87a4518f9adb/task-6089` (`*/20 * * * *`, `IsDaemon: true`, `MaxIterations: 36`)
- **State File**: `.overnight-goal-state.md`
- **Scope**: All 5 Valheim `1.0.32` Party Suite mods (`ValheimPartyHub`, `ValheimPropHunt`, `ValheimTTT`, `ValheimFlood`, `ValheimDeathrun`) + `tools/ValheimTrailerDirector` verification harness + `tests/ValheimPartySuite.IntegrationTests` + Blender 5.3.1 hero craft.
- **Trailers**: **PAUSED** (zero video production; all live captures strictly silent `AudioListener.volume = 0f`; unstage `ValheimTrailerDirector.dll` from `.valheim-macos-profile/BepInEx/plugins/` immediately after every live verification run).
- **Git Policy**: Atomic commits on `main` AND **push to GitHub (`origin main` across all 5 submodules + root)** after every verified milestone (`0` warnings/errors, `100%` tests, `4/4` coexistence) per explicit user directive (`2027-01-02`). Verify GitHub Actions CI green at `M6`.

---

## Mandatory Valheim 1.0 & Suite Guardrails (Never Violate)

- **Toolchain & Packages**: `net48`, `JotunnLib 2.30.3` (`ExcludeAssets="build;buildTransitive"`), `HarmonyX 2.10.2`, shared `.valheim-server/valheim_server_Data/Managed`.
- **Exact `24` Custom Manifest Models (`ExpectedManifestModelCount = 24`)**: Do NOT add a 25th `.obj` file; partition articulated moving parts in memory at C# mesh load time (`<= 2,500` tris, `0` inverted/degenerate faces, `0` shared vertices across split seams).
- **Zero Forbidden Calls**: `0` `GameObject.CreatePrimitive`, `0` `System.Collections.Generic.Queue<T>` in `ValheimFlood` & `ValheimDeathrun`, `0` `Time.timeScale` mutations, `0` `ZNet.IsDedicated()` regressions, `0` new `ConfigEntry<KeyCode>` (exact `31` unique default hotkeys across the 5 mods), `0` ZDO writes in `ValheimPartyHub`, `0` unauthorized `zdo.Set(` writes in `ValheimTTT`.
- **Valheim 1.0 APIs**: Every `Hoverable` implements all **3** methods (`GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`); `Character.Message` takes **5** args; `GUIManager.IsHeadless()` + `HideFlags.HideAndDontSave` on all textures/meshes/materials/particles; `ZNet.instance.IsServer()` for server authority; `ZNetView.m_forceDisableInit = true` in `try/finally` + `animator.fireEvents = false` on all zero-ZDO visual clones; `Mono.Cecil 0.11.6` static audits ONLY (never load `assembly_*` via `System.Reflection`).
- **Parallel Subagents**: Always fan out parallel `self` subagents with strict non-overlapping file ownership for multi-mod/multi-file waves; keep `Plugin.cs`, `.csproj`/`.sln`, `dotnet build`, `dotnet test`, packaging, `verify-coexistence.py`, live Valheim capture, and `git` in the Coordinator.
- **macOS Live Capture Rule**: Never run `dotnet test` concurrently with live Valheim macOS arm64 Mono launches (prevents Mono GC contention).

---

## Ordered Overnight Milestones (`M0..M6`)

- [x] **M0 — Daemon Watchdog Activation + Round 11 Live 12-Shot Capture, Dual `ART-CRITIC-R11` Audit & GitHub Push** (`5,375/5,375` tests, `0` warn/`0` err, `4/4` coexistence, `12/12` live captures: Primary 8 **`8.66/10`** [Shot 10 `2.04m` Loki Pedestal **`9.1`**, Shot 11 **`9.2`**, Shot 02 **`9.3`**], Secondary 4 **`7.96/10`** [`+0.75`, UI/UX **`8.60`**], pushed to GitHub `origin main`)
  - Register standing `*/20 * * * *` (`IsDaemon: true`, `MaxIterations: 36`, `ExactTiming: false`) 5-hour quota auto-resume watchdog via `schedule` and initialize `.overnight-goal-state.md` (`OVERALL_STATUS: IN_PROGRESS`, `M0..M6`).
  - Stage the freshly built Round 11 5 mod DLLs + `ValheimTrailerDirector.dll`, run silent (`AudioListener.volume = 0f`) live Valheim `1.0.32` capture of all 12 shots (`2.04m` monumental `deathrun_loki_pedestal` on Shot 10, varied vanilla Meadows homestead props on Shot 03, unified Guess Who capes on Shot 04, barrel-clear FjordKeep bots on Shot 06, fog-free advancing Draugr Siege breach on Shot 12).
  - Verify `ZERO_MOD_ERRORS_OR_WARNINGS` in `BepInEx/LogOutput.log` and immediately unstage `ValheimTrailerDirector.dll`.
  - Fan out dual independent `research` art critics (`ART-CRITIC-R11-HERO` + `ART-CRITIC-R11-SECONDARY`), fix any visual regression found, and commit Round 11 locally across all 5 submodules + root (`NO git push`).

- [ ] **M1 — Live Multi-Frame Animation & Action-Strip Verification Harness (`--verify-animations` + Motion Polish)**
  - Build a silent `--verify-animations` 3-keyframe (`t = 0.00s`, `t = +0.18s`, `t = +0.55s`) live Valheim `1.0.32` action-strip verification pipeline in `ValheimTrailerDirector` and capture composite 3-frame motion strips for **10 core live animations**:
    1. `deathrun_loki_pedestal`: Z-axis `-68°` mechanical lever throw + clunk overshoot + emerald rune surge.
    2. `deathrun_pendulum_axe_arch`: continuous sinusoidal `±36°` pendulum blade swing across `BifrostRun`.
    3. `RunicSpleef`: chiseled glacier floe tremor, molten crack glow, and ocean sink tumble.
    4. `ValheimPropHunt`: `[G]` elastic morph pop + `[T]` 360° jump-pirouette squash-stretch taunt.
    5. `GuessWho`: crowd villager smooth turn-while-walking, bench-front sit, and parabolic hop arc.
    6. `ValheimTTT`: `ttt_detective_astrolabe` spinning celestial brass rotor + flapping crime-scene raven.
    7. `ValheimTTT`: bot corpse turn-and-kneel (`emote_kneel`) + melee weapon swap.
    8. `ValheimFlood`: `flood_deck_ballista` yaw tracking, `-0.18m` recoil kickback & harpoon tracer launch.
    9. `ValheimFlood`: `flood_viking_square_sail` wind trim/reef + barge stern steering oar sweep + moving-deck `[P]` hammer repair.
    10. `ValheimFlood`: `1.6s` `36°` capsize-heel & `42°` plunge ship sinking sequence.
  - Fan out independent `research` motion-critic subagents to inspect every 3-frame strip, fix every pivot seam, clipping limb, stiff ease, or pose glitch via parallel `self` subagents, re-verify clean, and commit locally (`NO git push`).

- [x] **M2 — All-36-Arena & Open-World Biome Vanilla Asset Variety, Grounding & Lighting Sweep** (`5,500/5,500` tests, `0` warn/`0` err, `4/4` coexistence, all 36 arenas grounded/lit/cleared, pushed to `origin main`)
  - Fan out 4 parallel mod subagents across all 36 built-in arenas & open-world biome templates (`10` PropHunt, `8` TTT, `6` Flood basins + coastal harbors, `13` Deathrun courses):
    - Enrich late-biome Prop Hunt & TTT blueprints (`MistlandsLibrary`, `DvergrDockyard`, `AshlandsCitadel`, `DeepNorthMeadhall`, `MountainKeep`, `SunkenCatacombs`, `DeepNorthBastion`) with authentic Valheim 1.0 biome-matched vanilla `ZNetScene` furniture/props (`dvergrprops_*`, `piece_blackmarble_*`, `piece_throne*`, `armor_stand`, `piece_cauldron`, `piece_pot1..3`, `goblin_totemholder`, pelts/rugs) while verifying every referenced prefab exists in Valheim 1.0.
    - Audit and fix every floating/sunken/clipped piece, unfueled hearth/brazier, blocked doorway, or over-bright point-light hotspot across all 36 arenas.
    - Add automated xUnit blueprint grounding, doorway clearance, and biome prefab diversity tests across all 4 gameplay mods; build (`0` warnings/errors), test (`100%` pass), and commit locally.

- [x] **M3 — Deep AI, Guess Who Crowd & PvE Swarm 1,000-Tick Behavioral Stress & Edge-Case Hardening** (**`5,741 / 5,741`** tests [+241 new stress tests across all 16 submodes], `0` warn/`0` err, `4/4` coexistence, pushed to `origin main`)
  - Fan out 4 parallel AI/Swarm hardening subagents + deterministic 1,000-tick multi-round simulation tests across all 16 submodes (`Standard`, `GuessWho`, `Infection`, `PropRoulette`, `TagSwap`, `ClassicTtt`, `JackalHunt`, `DraugrValkyriePact`, `ClassicFlood`, `TeamFlood`, `DrakkarWars`, `RagnarokArmada` Waves 1–5, `LokisGauntlet`, `DraugrSiege` Waves 1–4, `RunicSpleef`, `HotPotato`):
    - **Prop Hunt / Guess Who**: `< 0.5%` bot stuck/unwedge rate, zero Guess Who crowd tells (cape/footstep/collision/speed/turn/sit/hop parity), smart non-X-ray AI Hunter mezzanine sweeps & real-prop checks, wall-tucked hoverable AI Hider props.
    - **TTT**: Zero-RDM suspicion accuracy across 1,000-tick rounds, smooth Draugr Thrall & combat bot waypoint-graph doorway/stair routing (zero wall-clip, zero void walk-off on `DrakkarSkyFleet`), active Detective Diviner/Tester/DNA play.
    - **Flood**: Zero moonwalk on sailing hulls, active Build-Phase hammer Jarls, zero-stall `RagnarokArmada` Waves 1–5 (clean per-hull deck boarders, active Wave 2 barge skiffs, boss-faction aggression, open-ocean boarder rescue, Wave 1 Flotsam & Wave 5 Leviathan gold payouts, Wave 3 `AshenEmbers` hazards).
    - **Deathrun**: Physical AI Loki lever pulls along viaduct, Voronoi Spleef floe jumping + Tier-0 clutch Basalt saves, relentless `MeadhallHoldout` Draugr/Skeleton south-causeway gate-breach & `Aegis Pyre` attack/stoke loops, LOS-validated Einherjar Hearth-Guards.
  - Build, run `100%` tests, and commit locally.

- [x] **M4 — End-to-End Proximity Highlight, `Hoverable` Keycap & Newcomer Instruction UX Sweep** (`5,500/5,500` tests incl. `Invariant10` zero `Renderer.material` leaks & 100% localized `$KEY_Use` across all 5 mods, dynamic keycaps, Quick-Start Guides, pushed to `origin main`)
  - Fan out 5 parallel UX subagents (1 per mod) auditing every single interactable, station, pickup, portal, corpse, sabotage fixture, raft piece, ballista, catapult, lever, pyre, and gather totem:
    - Confirm generous `"piece"`-layer collider + Valheim 1.0 3-method `Hoverable` + zero-leak `MaterialPropertyBlock` `3.5–4.5m` proximity wakeup highlight.
    - Replace any remaining hardcoded keycap strings in HUD cues/banners/guide tabs with dynamic formatting from each mod's actual `ConfigEntry<KeyCode>` bindings (preserving exact `31` hotkeys).
    - Polish first-time player 1-glance phase instructions, `[F1]`/`[F2]`/`[F4]`/`[F6]`/`[F7]`/`[F8]` Quick-Start Guide cards, and HUD contrast/margin hygiene; add cross-DLL static `Invariant10` verifying dynamic key formatting & zero per-frame `Material` allocations; build, test, and commit locally.

- [ ] **M5 — Iterative Art & UI Convergence Loop (`>= 9.3+ / 10` Target Across ALL 12 Primary + Secondary Shots)**
  - Run 2+ iterative live Valheim `1.0.32` capture -> independent `ART-CRITIC` (Primary 8 + Secondary 4) -> surgical Blender/material/lighting/uGUI/framing refinement cycles specifically lifting any lagging shot (`01`, `03`, `04`, `06`, `09`, `12`) into the `9.1–9.6 / 10` tier alongside `02`, `05`, `07`, `08`, `10`, `11`.
  - Enforce zero HUD overlaps, zero DOF/motion blur, zero geometry clipping, zero mod log warnings, and overall 12-shot suite mean `>= 9.3+ / 10`; commit locally.

- [ ] **M6 — `25/25` Live Unmasked Valheim `1.0.32` Gameplay Marathon, Full Packaging, Morning Chrome Studio & Clean Watchdog Shutdown**
  - Expand `TrailerSceneChoreographer.RunGameModeVerificationPipeline()` (`--verify-gamemodes` ONLY, zero bug-masking) to **25 live unmasked Valheim `1.0.32` scenarios** covering every mode, submode, proximity interactable, `Midgard Open-World Tour` multi-leg transitions, and survival position/food/inventory (`FineWood >= 7`) restoration -> verify **`25/25` PASS** with **`0`** mod/game errors and **unstage `ValheimTrailerDirector.dll`**.
  - Final Verification Gate:
    1. `dotnet build -c Release` across all 7 solutions (`0` warnings, `0` errors in all mod DLLs).
    2. `dotnet test` across all 6 test suites (`100%` PASS, `> 5,500` tests + all 10 cross-DLL `Mono.Cecil` invariants).
    3. `./scripts/party-mods.sh package && ./scripts/party-mods.sh bundle-party-pack && python3 scripts/verify-coexistence.py` (`4/4` PASS).
    4. Stage pure 5-mod `.valheim-macos-profile` (`ValheimTrailerDirector` absent).
  - Upgrade morning Chrome Review Studio (`scratch/ingame-gallery.html` with R1 -> Final progression + 10 live 3-frame animation action strips!) and `custom_models_and_visual_overhaul.md`, open in Google Chrome (`open -a "Google Chrome"`), commit all 5 submodules + root locally on `main` (**NO `git push`**), set `OVERALL_STATUS: COMPLETE` in `.overnight-goal-state.md`, and cancel the daemon watchdog cleanly via `manage_task`.
