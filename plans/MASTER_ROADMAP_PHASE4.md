# Master Roadmap — Phase 4: Seamless Valheim 1.0 World Integration, Creation, Polish, Hardening & Live-Engine Bug-Squash

- **Status**: `COMPLETE`
- **Watchdog TaskId**: `51749724-5de4-483b-ab28-87a4518f9adb/task-3488` (`CANCELLED` on completion)
- **State File**: `.overnight-goal-state.md`
- **Scope**: All 5 Valheim 1.0 Party Suite game mods (`ValheimPropHunt`, `ValheimTTT`, `ValheimFlood`, `ValheimDeathrun`, `ValheimPartyHub`) + root integration tests & packaging.
- **Trailers**: **PAUSED** (zero video shooting/editing; `--verify-gamemodes` runs strictly as an unmasked standalone live Valheim 1.0.32 gameplay verification harness with zero bug-masking patches).
- **Git Policy**: Local checkpoint commits on `main` after each verified milestone; **do NOT push to remote** until user reviews.

---

## Mandatory Guardrails (Never Violate)
- `net48`, `JotunnLib 2.30.3` (`ExcludeAssets="build;buildTransitive"`), `HarmonyX 2.10.2`, shared `.valheim-server/valheim_server_Data/Managed`.
- Exact `31` unique default hotkeys (`0` new `ConfigEntry<KeyCode>` bindings).
- Preserve legacy SkyPlatform fallback coordinate configs so `verify-coexistence.py` Check 2 stays `4/4 PASS`.
- `ValheimPartyHub`: `0` ZDO writes (`zdo.Set(`), `0` Check-2 forbidden spatial coord identifiers, `0` `Queue<T>`.
- `ValheimFlood` & `ValheimDeathrun`: `0` `System.Collections.Generic.Queue<T>`.
- `ValheimTTT`: `0` unauthorized `zdo.Set(` writes; post-ILRepack `RetargetPclFacadesToMscorlib` keeps `CrossDllCecilSuiteAuditTests.Invariant12` green.
- All 5 mods: 3-method `Hoverable`, 5-arg `Character.Message`, 2-arg `Game.SavePlayerProfile`, `GUIManager.IsHeadless()` + `ZNet.instance.IsServer()`, `animator.fireEvents = false` + `EnsureDummyZeroZdoNetView()`, ONLY verified Valheim 1.0 `Emotes` (ZERO `"clap"`), `Mono.Cecil 0.11.6` static audits only.

---

## Ordered Milestones (`M0..M6`)

- [x] **M0 — Phase-4 Accountability Setup & Wave-4 `13/13` Live Valheim 1.0.32 Baseline** (`0` warnings, `5,040/5,040` tests, `4/4` coexistence, **`13/13` live unmasked Valheim 1.0.32 PASS**)
  - Register `*/20 * * * *` daemon watchdog (`task-3488`), persist `plans/MASTER_ROADMAP_PHASE4.md` & `.overnight-goal-state.md`.
  - Complete Wave-4 live-engine fixes (`FIX2-PH`, `FIX2-FLOOD`, `FIX2-DR`, `FIX2-TTT`): listen-server `SetReferencePosition`, 3-tier `ZoneHasLocation` fallback, `RagnarokArmada` deck-crush & kinematic fix, `EffectArea`/`RandomMaterialValues` zero-ZDO stripping, `ShieldGenerator.Start()` `m_nview` & `s_fuel` ZDO fix, `:0.0` log format fixes.
  - Gate: `build --mod all` (`0 warnings, 0 errors`), `test --mod all` (`100% pass`), `verify-coexistence.py` (`4/4 PASS`), unmasked `--verify-gamemodes` **`13/13` PASS** with **0** live errors.

- [x] **M1 — Bulletproof Survival-World Protection & Zero-Footprint Character Sandbox** (`5,061/5,061` tests PASS, `0` warnings; local commits `PH:40d3dcf`, `TTT:fee4038`, `Flood:90bbedf`, `DR:d771262`, `Hub:f416597`)
  - 4 parallel workers (`SURVIVAL-PH`, `SURVIVAL-TTT`, `SURVIVAL-FLOOD`, `SURVIVAL-DR`).
  - Vanilla raid suppression (`RandEventSystem.UpdateRandomEvents` blocked during active matches).
  - Full `Player.OnDeath()` survival shield (`Minimap.AddPin` blocking `PinType.Death`, `PlayerProfile.SetDeathPoint`, `Skills.OnDeath`, `Skills.Clear`, `Player.CreateTombStone`).
  - Full survival `Foods` + `Eitr` + weather-debuff (`Wet`/`Cold`/`Freezing`) preservation & restoration across all 4 mods (bringing `PropHunt` & `TTT` to full parity with `Flood`/`Deathrun`).
  - Tamed survival pet (`character.IsTamed()`) & vanilla `Vagon`/`TombStone`/non-match `Ship` immunity in Open-World / Real-Village venues.
  - Gate: new xUnit + `Mono.Cecil` tests + `build` + `test` + local checkpoint commits.

- [x] **M2 — Diegetic Norse Integration, Escape-Menu Hub Launcher, Gjallarhorn Rally & `Midgard Open-World Tour`** (`5,134/5,134` tests PASS, `0` warnings, `4/4` coexistence PASS; local commits `PH:054e0c5`, `TTT:32b3803`, `Flood:7587628`, `DR:bb65879`, `Hub:2da466a`)
  - 5 parallel workers (`DIEGETIC-HUB`, `DIEGETIC-PH`, `DIEGETIC-TTT`, `DIEGETIC-FLOOD`, `DIEGETIC-DR`).
  - `PartyHub`: Escape Pause Menu (`Menu.IsVisible()`) `"Viking Party Night [F2]"` launcher button, Gjallarhorn Rally (`/party horn` + button), one-time Hugin welcome hint, flagship `"Midgard Open-World Tour"` (`midgard_open_world_tour`) 5-leg real-world playlist preset, grounded podium/crown polish (`0` ZDO writes, `0` new hotkeys, `0` Check-2 spatial ids).
  - `PropHunt`: Dynamic Real-Village `[E]` prop morphing (bounds-validated vanilla village clutter) + 16 zero-ZDO Runic Boundary Wisp Stones around Open-World perimeter.
  - `TTT`: Smart outdoor flat-ground village square placement for Runic Tester Shrine + Boundary Ward Torches + Traitor Odin's Raven Fog Bank sabotage (`20s` localized `"Misty"` override).
  - `Flood`: Diegetic Coastal Harbor dockyard dressing + dry-land Shoreline Campfire Spectator Overlook for eliminated Vikings.
  - `Deathrun`: Dry-land approach portal solver + Draugr Runestone markers for `OpenWorldRealVillage`/`Grounded` Siege + Hearth War-Banner & Coastal Viaduct/Coliseum Norse arch banners.
  - Gate: `build` + `test` + `package` + `verify-coexistence.py` (`4/4 PASS`) + local checkpoint commits.

- [x] **M3 — Grounded Bot AI 3.0: `VisEquipment` Validation, Dual-Layer Hill/Stair Snapping & 3-Ray Whisker Steering** (`5,164/5,164` tests PASS, `0` warnings; local commits `PH:57781e8`, `TTT:eacbc39`, `Flood:9c8ef94`, `DR:b7af78d`)
  - 4 parallel workers (`AI3-PH`, `AI3-TTT`, `AI3-FLOOD`, `AI3-DR`).
  - `ObjectDB.instance.GetItemPrefab` validation guard in all 4 `VikingVisualCloneFactory` files (zero `"Missing attach item"` warnings).
  - Dual-layer vertical snapping (structure `Piece` colliders + `ZoneSystem.GetGroundHeight` with smooth `1.4m` stair/porch step-up).
  - 3-ray horizontal whisker obstacle avoidance (`0°`, `±35°`) + stuck-unwedge steering + shallow/deep water recovery back uphill in land modes.
  - Gate: pure-C# nav/whisker unit tests + Cecil audits + `build` + `test` + local checkpoint commits.

- [x] **M4 — In-Game UX, Live Biome/Village Readiness Preview, Newcomer HUD Clarity & `/party doctor` World Diagnostics** (`5,200/5,200` tests PASS, `0` warnings, `4/4` coexistence PASS; local commits `PH:114a133`, `TTT:8446fd5`, `Flood:5aabc22`, `DR:b02d4ed`, `Hub:443dd41`)
  - 5 parallel workers (`UX-HUB`, `UX-PH`, `UX-TTT`, `UX-FLOOD`, `UX-DR`).
  - Throttled (`2.0s` cached) Live World Venue Status strip inside `[F2]`, `[F4]`, `[F6]`, `[F7]`, `[F8]` showing current biome/elevation, nearest real Valheim village, or nearest harbor coast.
  - 3-second newcomer role + 1-line objective + primary key HUD banners & clean cursor/input focus suppression (`Console`, `Chat`, `TextInput`, `Minimap`, `Menu`).
  - `/party doctor` & `[F2]` Preflight world-readiness checks + 1-click **"Emergency Reset All Modes & Restore Survival Gear"** host button.
  - Gate: `build` + `test` + `package` + `verify-coexistence.py` (`4/4 PASS`) + local checkpoint commits.

- [x] **M5 — 20-Scenario Unmasked Live Valheim 1.0.32 Gameplay & `Midgard Open-World Tour` Stress Suite** (**`20/20` PASS**, `0` non-shutdown mod/game errors, full survival position + `'FineWood'=7/7` restore; local commits `PH:05eca3b`, `TTT:45c52f7`, `Flood:50218cd`, `DR:37759cf`)
  - Expand `TrailerSceneChoreographer.RunGameModeVerificationPipeline()` (`--verify-gamemodes` ONLY, zero video recording, zero bug-masking patches) to 20 live in-engine scenarios across all 5 mods (including live `PartyHub` `midgard_open_world_tour` multi-leg transition + survival inventory/food/position snapshot restoration verification).
  - Run live Valheim 1.0.32 stress suite and fix every single error, exception, or warning until **`20/20` PASS** with a crystal-clean `LogOutput.log` and `ValheimTrailerDirector` unstaged.
  - Gate: local checkpoint commits.

- [x] **M6 — Documentation Polish, Final Build/Test/Bundle/Coexistence Gate & Clean Watchdog Shutdown** (`0` build warnings/errors across all 6 solutions, `5,200/5,200` tests PASS, `4/4` coexistence PASS, `20/20` live Valheim 1.0.32 PASS, pure 5-mod `.valheim-macos-profile` staged, local commits `PH:de44e3d`, `TTT:7edb730`, `Flood:cd74722`, `DR:eb7734c`, `Hub:051326a`, watchdog `task-3488` cancelled, NO remote push)
  - Updated root & 5 submodule `README.md`s with grounded/open-world/real-village, Escape-menu `[F2]` launcher, `Midgard Open-World Tour`, and survival-safe sandbox documentation.
  - Final `build --mod all` (`0 warnings, 0 errors`), `test --mod all` (`5,200/5,200` pass), `package --mod all`, `bundle-party-pack`, `verify-coexistence.py` (`4/4 PASS`), and `stage-server .valheim-macos-profile --mod all --force`.
  - Final local checkpoint commits only (NO `git push`), set `OVERALL_STATUS: COMPLETE`, and cancelled daemon watchdog `task-3488`.
