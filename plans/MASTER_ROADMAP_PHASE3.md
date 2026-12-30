# Valheim 1.0 Party Mods Suite — Phase-3 Master Overnight Roadmap (Maps, Animations, Icons, Bonus Submodes, Party Doctor & 5-DLL Fuzz Harness)

> **Workspace Root:** `/Users/nharder/Desktop/Games/valheim-mods`  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Verified Baseline (All 6 Repos Clean & `12/12` CI Green):**
> - `ValheimPropHunt v1.6.1` (`a78d79e`, `418/418` tests)
> - `ValheimTTT v3.5.2` (`34ee327`, `3,837/3,837` tests, `0` unauthorized `zdo.Set(`)
> - `ValheimFlood v1.1.2` (`3499b9b`, `51/51` tests)
> - `ValheimDeathrun v1.1.2` (`4ffb689`, `46/46` tests)
> - `ValheimPartyHub v1.0.2` (`f966bc4`, `35/35` tests, `0` ZDO writes)
> - Root `valheim-mods v1.0.1` (`247b84b`, `4,387/4,387` total tests, `4/4` 5-mod coexistence PASS)
> **Execution Mode:** Autonomous overnight `/goal` multi-milestone orchestration with mandatory 5-hour rolling quota daemon watchdog + atomic disk checkpoints (`.overnight-goal-state.md` + `plans/MASTER_ROADMAP_PHASE3.md`).

---

## 1. Executive Overview & Phase-3 Vision

Phase 3 elevates the hardened 5-mod Valheim 1.0 Party Suite from a verified playable foundation into a **content-rich, visually cohesive, broadcast-quality party-night flagship**:

1. **Track 1 — Map & Biome Expansion Pack ([`plans/08_MAP_AND_BIOME_EXPANSION_PACK.md`](./08_MAP_AND_BIOME_EXPANSION_PACK.md)):**
   - Adds **14 brand-new built-in maps/courses/basins** (including Valheim 1.0 **Deep North**, **Ashlands**, **Mistlands**, **Swamp**, and **Plains** arenas) so **every single submode across all 4 gamemode mods has `>= 3` distinct maps** for `ValheimPartyHub`'s 3-Card Bifrost Intermission Map Vote!
   - Fixes the `Piece_grausten_*` (capital `P`) & `woodwall` case-sensitivity prefab alias trap in `ValheimFlood` and `ValheimDeathrun`.
2. **Track 2 — Animations, Custom Procedural Icons & Cohesive 256×256 Package Artwork ([`plans/09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md`](./09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md)):**
   - Fixes live Valheim 1.0 `Animator` / `Emotes` bugs caught via static CIL audit: `"onground"` -> `"onGround"` and missing attack chain suffixes (`"swing_longsword0"`, `"knife_stab0"`, `"throw_bomb"`) across all 4 AI 2.0 `VikingVisualCloneFactory` classes, `"clap"` (non-existent in Valheim 1.0!) in `VictoryPodiumController`, and `animator.fireEvents = false` on stripped Deathrun mythic puppets (`Valkyrie`, `Hugin`, `Munin`).
   - Adds rich mod-by-mod gameplay & UI animations: TTT gadget actions + AI bot emotes + Pocket Portal swirl + C4 sparks; PropHunt `GuessWho` ambient villager life + network-synced 360° squash-and-stretch taunt + 3-echo Mirage Swap ghost trail; Flood kneeling hammer repair + broadside Catapult carriage recoil & Drakkar hull heel roll + drowning flail; Deathrun pivoting `LokiTrapLever` + killcam Loki laugh + `RunicSpleef` shake/crumble + `HotPotato` overhead spinning `SurtlingCore` + golden Valkyrie Extraction Pillar Beam; PartyHub `EaseOutBack` intermission slide/tally + 3-Beat Victory Podium Choreography + zero-ZDO floating 3D Golden Viking Crown over the `#1` All-Night Leader in the survival hub!
   - Eliminates **all 30 vanilla `m_icons` collisions** in `ValheimTTT` (42 unique `4×-SSAA` `64×64` procedural `Sprite`s on `TTT_*` custom items + `BuyMenuModal` + `[Z]` callouts), adds crisp procedural icon atlases to `PropHunt` (9 ability pills + 12 modes + 4 kits + radar legend), `Flood` (shop/rafts/twists/HUD), `Deathrun` (6 traps/4 Undead classes/4 Derby powerups/5 Finales), and `PartyHub` (4 gamemode crests/crowns/medals/`/party doctor` glyphs + inline HTML `<svg>`), AND generates **6 cohesive `4×-SSAA` `256×256` Thunderstore `icon.png` crests** (giving `ValheimPartySuite-AllInOne` its own distinct 5-gem Bifrost crest!).
3. **Track 3 — Bonus Party Submodes, `/party doctor`, Comeback Rules & Discord/HTML Recaps ([`plans/10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md`](./10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md)):**
   - **Zero new hotkeys** (strictly preserving all 31 unique default hotkeys!):
   - `ValheimDeathrun`: adds **`RunicSpleef`** (`0.55s` crumbling 363-tile sky grid + Frost-Pick shove `[L]` + Basalt clutch `[;]`) and **`HotPotato`** (`Cursed Surtling Core` overhead bomb + `[L]` tag pass + `[;]` Smoke Juke Dash).
   - `ValheimFlood`: adds **`RagnarokArmada`** (5-wave cooperative Drakkar/Karve naval horde survival against Serpents, Draugr/Charred boarders, Bonemaw, Gjall, Fallen Valkyrie & Leviathan).
   - `ValheimPartyHub`: adds **`/party doctor`** + `[F2]` Preflight Diagnostics tab (`PHUB_PreflightPing` / `PHUB_PreflightReport`), configurable **`FinalLegDoubleCrowns`** (`2×` final leg) & **`CrownLeaderBounty`** (`+1` Crown for dethroning `#1`), 2 new presets (**`"Ragnarok & Ruin"`** & **`"Arcade Chaos Sprint"`**), and auto-generated self-contained **HTML + Markdown Party Night Recaps** (`PartyNight-YYYY-MM-DD_HHmmss.html` / `.md`).
4. **Track 4 — Deep Test Parity (`+350+` Tests) & Root 5-Mod Cross-DLL `AppDomain` Fuzz Harness ([`plans/11_CROSS_MOD_FUZZ_HARNESS_AND_RELEASE.md`](./11_CROSS_MOD_FUZZ_HARNESS_AND_RELEASE.md)):**
   - Expands `Flood`, `Deathrun`, and `PartyHub` test suites to `~130–140+` tests each (property fuzzers, malformed `ZPackage` fuzzers, icon/animation/emote Cecil audits).
   - Creates root **`tests/ValheimPartySuite.IntegrationTests`** (`net8.0`) running **50+ randomized multi-leg Party Night marathon simulations** across all 5 mods' real `PartyHubBridge` + mutex + `PartyPlaylistEngine` + `PartyIntermissionBarrier` + `VikingCrownLedger` inside one shared `AppDomain`, wired into `scripts/party-mods.sh test` and root GitHub Actions CI/Release.

---

## 2. Suite Lineup & Target Phase-3 Releases

| Milestone | Deliverable | Baseline -> Target | Repository | Core Phase-3 Scope |
|---|---|---|---|---|
| **M0** | **Overnight Watchdog & State Init** | — | Root workspace | Update `.overnight-goal-state.md` to `OVERALL_STATUS: IN_PROGRESS` for Phase 3; register `*/20 * * * *` `IsDaemon: true` (`MaxIterations: 36`) 5-hour quota watchdog and record its `TaskId`. |
| **M1** | **ValheimPropHunt** | `v1.6.1` -> **`v1.7.0`** | `valheim-prop-hunt/` | `DeepNorthMeadhall` (9th arena), `VikingVisualCloneFactory` `"onGround"`/`"swing_longsword0"`/`"statei"` fixes, `GuessWho` ambient animations, network-synced 360° squash-stretch taunt, 3-echo Mirage Swap afterimage, `PropHuntIconAtlas` uGUI ability pills/kits/modes/radar legend, upgraded `256×256` `icon.png`, tests, zip, tag `v1.7.0`, GitHub Release. |
| **M2** | **ValheimTTT** | `v3.5.2` -> **`v3.6.0`** | `valheim-ttt/` | `DeepNorthBastion` & `SunkenCatacombs` (8 total arenas), `VikingVisualCloneFactory` fixes + synced AI bot emotes, distinct gadget animations + Pocket Portal swirl + C4 sparks, `TttIconAtlas` (42 unique `64×64` sprites eliminating all 30 vanilla `m_icons` collisions + `BuyMenuModal` + `[Z]` wheel + HUD badges), upgraded `256×256` `icon.png`, ILRepack, `0` unauthorized `zdo.Set(`, tests, zip, tag `v3.6.0`, GitHub Release. |
| **M3** | **ValheimFlood** | `v1.1.2` -> **`v1.2.0`** | `valheim-flood/` | `Piece_grausten_*`/`woodwall` alias fix, +3 biome Sky Basins (`DeepNorthIceFjord`, `SunkenSwampCrypts`, `PlainsFulingLagoon` -> 6 total), `RagnarokArmada` 5-wave co-op naval horde mode, `VikingVisualCloneFactory` fixes + kneeling `[P]` repair + Catapult recoil/hull heel + sink flail, `FloodIconAtlas` shop/raft/twist/HUD icons, upgraded `256×256` `icon.png`, `140+` tests, zip, tag `v1.2.0`, GitHub Release. |
| **M4** | **ValheimDeathrun** | `v1.1.2` -> **`v1.2.0`** | `valheim-deathrun/` | `Piece_grausten_*`/`woodwall` alias fix, +8 courses/arenas (`3` Siege, `3` carved Derby/Spleef/Potato grids, `2` Gauntlet -> 13 total), `RunicSpleef` & `HotPotato` submodes, `VikingVisualCloneFactory` + `SpawnStrippedMythicVisual` `fireEvents=false` fixes + pivoting lever + killcam Loki laugh + Spleef shake/crumble + HotPotato SurtlingCore + Valkyrie beam, `DeathrunIconAtlas`, upgraded `256×256` `icon.png`, `140+` tests, zip, tag `v1.2.0`, GitHub Release. |
| **M5** | **ValheimPartyHub** | `v1.0.2` -> **`v1.1.0`** | `valheim-party-hub/` | `PartyVoteGenerator` update for all 36 maps & 3 new submodes + 2 new presets (`Ragnarok & Ruin`, `Arcade Chaos Sprint`), `/party doctor` + `[F2]` Preflight tab (`PHUB_PreflightPing`/`Report`), `FinalLegDoubleCrowns` & `CrownLeaderBounty`, HTML+Markdown `PartyNightRecapExporter`, fix `"clap"` -> 3-Beat Podium Choreography, `EaseOutBack`/rolling Crown IMGUI animations, zero-ZDO floating 3D Leader Crown (`ActiveGamemode == null`), `PartyHubIconAtlas` + inline `<svg>`, upgraded `256×256` `icon.png` (fixed crossbar), `130+` tests (`0` ZDO writes), zip, tag `v1.1.0`, GitHub Release. |
| **M6** | **Suite Unification, 5-DLL Fuzz Harness, Bundles & Live CI** | `v1.0.1` -> **`v1.1.0`** | Root `valheim-mods` | `scripts/generate-suite-icons.py` + dedicated 6th `AllInOne` `icon.png`, root `tests/ValheimPartySuite.IntegrationTests` (50+ randomized 5-mod marathon simulations + cross-DLL Cecil audit), update `scripts/party-mods.sh`, `scripts/build-party-bundle.py` (`AllInOne-1.1.0.zip` + `.r2z`), `scripts/verify-coexistence.py` (`4/4` PASS + distinct `AllInOne` icon check), `.github/workflows/{ci,release}.yml`, `scripts/install-windows.ps1`, `Makefile`, `docker-compose.yml`, `README.md`; commit/tag/push `v1.1.0`; verify **12/12 `✓` green GitHub Actions CI & Release runs**; set `.overnight-goal-state.md` to `COMPLETE` and kill watchdog cleanly. |

---

## 3. Non-Negotiable Guardrails (`AGENTS.md` + Valheim 1.0 CIL)

1. **Parallel Subagents with Strict Non-Overlapping Ownership**: Fan out parallel `self` subagents (`invoke_subagent`) for every multi-file wave; keep `Plugin.cs`, `.csproj`, builds, tests, packaging, `git`, and `gh` in the Coordinator.
2. **Exact 31-Hotkey Coexistence Matrix (`0` New `ConfigEntry<KeyCode>`)**: `PropHunt` (12) + `TTT` (10) + `Flood` (4) + `Deathrun` (4) + `PartyHub` (1: `F2`, `[Shift+F2]` passes through to `ConnectPanel.Update`).
3. **Strict 2D `(X, Z)` Spatial Isolation & World Safety**: 4 quadrants (`±4096, 5600, ±4096`), `Minimap.UpdateExplore` blocked on all 4 gamemode mods, `zdo.Persistent = false` on ephemeral pieces/creatures, `0` ZDO keys/writes in `ValheimPartyHub`, `0` unauthorized `zdo.Set(` in `ValheimTTT`.
4. **Valheim 1.0 API & Asset Rules**:
   - `net48`, `JotunnLib 2.30.3` (`ExcludeAssets="build;buildTransitive"`), `HarmonyX 2.10.2`, shared `.valheim-server/valheim_server_Data/Managed`.
   - 3-method `Hoverable` (`float GetHoverOffset()`), parameterless `ZInput.GetJoyRightStickX/Y()`, 5-arg `Character.Message`, 2-arg `Game.SavePlayerProfile(bool, bool)`, 1-arg `ZNet.Shutdown(bool)`, `"Steam_<id64>"` hostnames, `GUIManager.IsHeadless()` + `ZNet.instance.IsServer()`, `ZRoutedRpc.Everybody`, `ZNetView.m_forceDisableInit = true` in `try/finally`, `animator.fireEvents = false` on all zero-ZDO visual clones, zero `Time.timeScale` mutation, zero `Queue<T>` in `UseValheimNetStandard` projects (`Flood`, `Deathrun`), `Mono.Cecil 0.11.6` static audits with ZERO `System.Reflection` loading of `assembly_*`.
   - **Icons**: Never mutate `m_shared.m_icons` on cloned vanilla `ObjectDB` items (only on `ValheimTTT`'s dedicated Jötunn `CustomItem` prefabs!); gate all `Texture2D`/`Sprite.Create` behind `!GUIManager.IsHeadless()` and stamp `HideFlags.HideAndDontSave`.
   - **Animations**: Use ONLY the 25 verified Valheim 1.0 `Emotes` (NEVER `"clap"`!), `"onGround"` (camelCase `G`), and exact `Attack.Start` chain suffixes (`"swing_longsword0"`, `"knife_stab0"`, `"throw_bomb"`, `"swing_hammer"`).
5. **Sandbox Commands**:
   - Sandboxed builds: `dotnet build <sln> -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal` (auto-restore only when `project.assets.json` missing for new projects).
   - `BypassSandbox: true` ONLY for `dotnet restore` (new test project), `dotnet test`, root `.git/index.lock`, `git push`, and `gh`.

---

## 4. Atomic Disk Checkpoints (Update Immediately After Each Milestone Passes)

- **Watchdog TaskId:** `51749724-5de4-483b-ab28-87a4518f9adb/task-2085`
- [x] **M0 — Phase-3 State & Daemon Watchdog Initialized** (`task-2085`, `*/20 * * * *`, `IsDaemon: true`, `MaxIterations: 36`)
- [x] **M1 — `ValheimPropHunt v1.7.0`** *(COMPLETE — commit `1657bf6`, `426/426` tests, 9 arenas, animations, `PropHuntIconAtlas`, `256×256` icon, `0` errors/DLL warnings, `ValheimPropHunt-1.7.0.zip`, pushed & tagged `v1.7.0`)*
- [x] **M2 — `ValheimTTT v3.6.0`** *(COMPLETE — commit `c4d838e`, `3,849/3,849` tests, 8 arenas, animations + bot emotes, 42-sprite `TttIconAtlas`, `256×256` icon, ILRepack, `0` warnings/errors, `0` unauthorized `zdo.Set(`, `ValheimTTT-3.6.0.zip`, pushed & tagged `v3.6.0`)*
- [x] **M3 — `ValheimFlood v1.2.0`** *(COMPLETE — commit `51975bf`, `159/159` tests, `0` warnings/errors, 6 basins + `Piece_grausten_*` fix, `RagnarokArmada`, animations + Catapult recoil, `FloodIconAtlas`, `256×256` icon, `ValheimFlood-1.2.0.zip`, pushed & tagged `v1.2.0`)*
- [x] **M4 — `ValheimDeathrun v1.2.0`** *(COMPLETE — commit `c1adcaf`, `183/183` tests, 13 courses/arenas + `Piece_grausten_*` fix, `RunicSpleef` & `HotPotato`, animations + Valkyrie beam, `DeathrunIconAtlas`, `256×256` icon, `ValheimDeathrun-1.2.0.zip`, pushed & tagged `v1.2.0`)*
- [x] **M5 — `ValheimPartyHub v1.1.0`** *(COMPLETE — commit `6bb3ec5`, `198/198` tests, `0` warnings/errors, 36-map `PartyVoteGenerator` + 2 presets, `/party doctor`, `FinalLegDoubleCrowns` + `CrownLeaderBounty`, HTML/MD Recaps, 3-Beat Podium + IMGUI easing + zero-ZDO Leader Crown, `PartyHubIconAtlas` + `<svg>`, `256×256` icon, `0` ZDO writes, `0` `"clap"`, `ValheimPartyHub-1.1.0.zip`, pushed & tagged `v1.1.0`)*
- [x] **M6 — Root `valheim-mods v1.1.0`** *(COMPLETE — `4,900/4,900` total tests across 6 suites incl. `85/85` `ValheimPartySuite.IntegrationTests`, dedicated 6th `assets/icon-all-in-one.png`, `ValheimPartySuite-AllInOne-1.1.0.zip` + `.r2z`, `4/4` coexistence PASS, tag `v1.1.0`)*
