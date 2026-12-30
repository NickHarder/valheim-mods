# Phase-3 Track 4 Specification — Deep Per-Mod Test Parity, 5-Mod Cross-DLL `AppDomain` Fuzz Harness, 6-Icon Upgrade & `M1..M6` Release Matrix

> **Plan Path:** `/Users/nharder/Desktop/Games/valheim-mods/plans/11_CROSS_MOD_FUZZ_HARNESS_AND_RELEASE.md`  
> **Companion Roadmap:** [`plans/MASTER_ROADMAP_PHASE3.md`](./MASTER_ROADMAP_PHASE3.md)  
> **Companion Track Specs:**
> - Track 1: [`plans/08_MAP_AND_BIOME_EXPANSION_PACK.md`](./08_MAP_AND_BIOME_EXPANSION_PACK.md)
> - Track 2: [`plans/09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md`](./09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md)
> - Track 3: [`plans/10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md`](./10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md)
> **Target Runtime:** Valheim 1.0 (`net48`, `Unity 6000.0.x` Mono, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`, `-crossplay` disabled)  
> **Test Tooling:** `net8.0`, `Microsoft.NET.Test.Sdk 17.11.1`, `xUnit 2.9.2`, `Mono.Cecil 0.11.6` (**ZERO** `System.Reflection` loading of `assembly_*` game DLLs)

---

## 1. Executive Targets & Suite Test Count Budget

Phase-2 shipped with `4,387` passing tests (`418` PropHunt + `3,837` TTT + `51` Flood + `46` Deathrun + `35` PartyHub), leaving `ValheimFlood`, `ValheimDeathrun`, and `ValheimPartyHub` significantly lighter on property fuzzing, malformed network payload hardening, and cross-mod integration tests than `ValheimTTT` and `ValheimPropHunt`.

Track 4 closes that parity gap with **`+365` to `+450+` new deterministic unit, property-fuzz, malformed-`ZPackage`, `Mono.Cecil 0.11.6`, and 5-mod shared-`AppDomain` marathon tests**, pushing the total verified workspace suite from **`4,387`** to **`>= 4,750` tests** (`0` skipped, `0` flaky, `0` `assembly_*` reflection loads).

| Test Project | Phase-2 Baseline | Phase-3 Net Additions | Phase-3 Target | Key Additions |
|---|---:|---:|---:|---|
| `valheim-flood/tests/ValheimFlood.Tests` | `51` | `+90..+110` | **`>= 140`** | `RaftStructuralGraph` + `RaftTargetSelector` seeded property fuzzing, `FloodEconomyEngine` invariants, 6-basin blueprint & `Piece_grausten_*`/`woodwall` alias checks, `RagnarokArmada` 5-wave co-op engine, `FloodRpcBus` malformed `ZPackage` fuzzing, `VikingVisualCloneFactory`/`FloodIconAtlas`/`Catapult.RPC_Shoot`/`0` `Queue<T>` Cecil audits |
| `valheim-deathrun/tests/ValheimDeathrun.Tests` | `46` | `+95..+115` | **`>= 140`** | 13-course/arena integrity (5 Gauntlet, 4 Siege w/ causeway checks, 4 Derby/Spleef/HotPotato), `DerbyGridSimulation` `46`-byte bitmask & carved spawn-safety fuzzing, `RunicSpleef` `0.55s` decay + `DerbyBotBrain` fuzzing, `HotPotato` fuse/immunity/crown engine, `DeathrunRpcBus` malformed `ZPackage` fuzzing, `VikingVisualCloneFactory`/`SpawnStrippedMythicVisual`/`DeathrunIconAtlas`/`0` `Queue<T>` Cecil audits |
| `valheim-party-hub/tests/ValheimPartyHub.Tests` | `35` | `+95..+110` | **`>= 130`** | `PartyDoctorAnalyzer` version-matrix diffing, `VikingCrownLedger` comeback math (`FinalLegDoubleCrowns` + `CrownLeaderBounty`), exhaustive 5-mod / 36-map `PartyVoteGenerator` verification, `PartyNightRecapExporter` deterministic HTML/MD & XSS-escaping tests, `VictoryPodiumController` zero-`"clap"` & `LeaderCrownVisualController` zero-ZDO Cecil audits |
| `valheim-ttt/tests/ValheimTTT.Tests` | `3,837` | `+30..+45` | **`>= 3,867`** | 8-map `MultiMapIntegrityTests` (`DeepNorthBastion`, `SunkenCatacombs`), 42-sprite `TttIconAtlas` zero-collision & headless audit, `VikingVisualCloneFactory` `"onGround"`/`"swing_longsword0"` & bot emote Cecil checks, `0` unauthorized `zdo.Set(` |
| `valheim-prop-hunt/tests/ValheimPropHunt.Tests` | `418` | `+25..+35` | **`>= 443`** | 9-map `ArenaBlueprintValidationTests` (`DeepNorthMeadhall`), `PropHuntIconAtlas` headless & zero-`m_shared`-mutation Cecil audit, `VikingVisualCloneFactory` `"onGround"`/`"swing_longsword0"`/`"statei"` & GuessWho/Mirage/Taunt sync tests |
| **`tests/ValheimPartySuite.IntegrationTests`** *(NEW)* | `0` | **`+65..+80`** | **`>= 65`** | 50+ randomized multi-leg 5-mod Party Night marathon fuzz scenarios (`1,000+` leg/round transitions inside ONE shared `AppDomain`) + simultaneous 5-DLL static `Mono.Cecil 0.11.6` cross-mod guardrail audit |
| **Workspace Total** | **`4,387`** | **`+400+`** | **`>= 4,785` (`>= 4,750` Gate)** | Wired end-to-end into `scripts/party-mods.sh test` and `.github/workflows/{ci,release}.yml` |

> **Strict Determinism Rule:** Every property test and fuzz scenario MUST seed `new System.Random(seed)` from an explicit `[InlineData(seed)]` or deterministic `[MemberData]` seed table (NEVER `Environment.TickCount` or `Guid.NewGuid()`), so any failure reproduces byte-for-byte locally and in Ubuntu CI.

---

## 2. Per-Mod Deep Unit, Property & `Mono.Cecil 0.11.6` Test Expansion

### 2.1 `ValheimFlood.Tests` (`51 -> ~140+` Tests)

All new pure-C# engine files added in Phase 3 (e.g., `RagnarokArmadaEngine.cs`, `FloodRpcDecodeValidator.cs` or pure-C# decode helpers in `FloodRpcBus.cs` compiled with `#if UNIT_TESTS`, and `BasinPrefabAliases.cs` / `ResolveStaticPrefab` static resolver) MUST be linked into `valheim-flood/tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj` via `<Compile Include="..." Link="Linked/..." />` with zero `UnityEngine` runtime dependencies.

#### A. `RaftStructuralGraphFuzzTests.cs` (`+24` tests)
- **Seeded 4-Team Random Raft Generator (`[Theory]` across 12 deterministic seeds `1001..1012`):**
  - Generates random 4-team rafts (`8..40` pieces per team mixing hull foundations `wood_floor`, `raft_hull`, `corewood_beam`, `iron_grate`, `stone_floor`, `wood_wall`, cannons/masts) with valid grid spacing `<= TouchRadius`.
  - Iteratively applies random damage bursts (`1..500` HP, including `0f`, `-10f`, `float.NaN`, `float.PositiveInfinity`) via `RaftStructuralGraph.ApplyDamage(...)` and `RemovePieceAndEvaluate(...)` until all 4 teams collapse.
  - **Hard Property Invariants asserted after EVERY single destruction step:**
    1. Every surviving connected component for every team `1..4` contains `>= 1` `IsHullFoundation == true` node AND net buoyancy `Sum(BuoyancyScore - WeightScore) >= -0.0001f`.
    2. Zero orphaned vertices remain in `_nodesById` that were reported in `sinkBatch.SunkPieceIds` (disjointness invariant: `TryGetNode(sunkId, out _)` MUST be `false`).
    3. Removing a piece on Team `A` NEVER removes, sinks, or mutates HP on any piece belonging to Teams `B != A` (strict team isolation).
    4. Total pieces created == `survivingNodes + cumulativeDestroyedDirect + cumulativeSunkCascade` (exact conservation of pieces — zero silent leaks or double-sinks).
- **Cut-Vertex `RaftTargetSelector` Property Fuzzing (`+8` tests):**
  - Across bridges, barbell rafts (two hull clusters joined by a single 1-piece neck), star-hubs, and 6 seeded random topologies, assert `RaftTargetSelector` identifies articulation/cut-vertex pieces (Tarjan / iterative DFS without `Queue<T>`) with strictly higher structural priority than non-cut leaf decorations.
  - Verify destroying the top-ranked target collapses `>= 2` dependent pieces on every barbell/bridge test case and never throws on disconnected, single-node, empty, or all-dead team graphs.
- **Degenerate & Boundary Cases (`+4` tests):**
  - Zero-piece team evaluation, 60-piece max cap (`MaxPiecesPerTeam`) single-line chain collapse from root hull (verifies O(V+E) cascade without stack overflow), duplicate piece ID replacement, and `RemovePiece` build-phase dismantle never triggering premature sink cascades.

#### B. `FloodEconomyPropertyTests.cs` (`+18` tests)
- **Seeded Economy Transaction Fuzzer (`[Theory]` across 8 seeds):**
  - Simulates 200 random mixed operations per seed across `ClassicFlood`, `TeamFlood`, `DrakkarWars`, and `PracticeDockyard`: `RegisterPlayer`, `TrySpendForBuildPiece`, `RefundBuildPiece`, `AwardDamageGold`, `AwardSurvivalGold`, `AwardRoundEndGold`, `ResetForNewRound`.
  - **Hard Invariants:**
    1. `PersonalGold >= 0` and `TeamTreasuries[teamId] >= 0` ALWAYS (zero negative gold under any sequence of purchases or failed spends).
    2. `TrySpendForBuildPiece` with `costGold <= 0` returns `true` and leaves balances untouched; with `costGold > spendable` returns `false` and mutates ZERO balances (transactional atomicity).
    3. `TrySpendForBuildPiece` followed immediately by `RefundBuildPiece` in `ClassicFlood` restores exact `PersonalGold`; in `TeamFlood` restores total `TeamGold + PersonalGold` with zero gold creation/destruction.
    4. `AwardDamageGold` with fractional hits (e.g., `1.0f` repeated `300` times with `DamagePerGold = 3`) preserves exact carry remainder (`DamageRemainder`) so `300 * 1.0f` yields identical gold to a single `300.0f` hit — zero rounding loss and zero `NaN`/`Infinity`/`float.MaxValue` overflow corruption.
    5. Extreme integer stress (`int.MaxValue - 10` + bonus gold / negative damage `-999f` / `NaN` damage / `int.MinValue` cost) clamps cleanly without signed integer wrap-around into negative gold.
    6. `TeamFlood` 70/30 split conserves `teamDelta + personalDelta == totalAwarded` for every award `0..10,000`.

#### C. `BasinBlueprintValidationTests.cs` Expansion (`+14` tests)
- Expand `BuiltInBasinNames` and `[InlineData]` theories from 3 to **all 6 built-in basins**:
  1. `MeadhallBasin`
  2. `DvergrAtoll`
  3. `AshlandsCaldera`
  4. `DeepNorthIceFjord`
  5. `SunkenSwampCrypts`
  6. `PlainsFulingLagoon`
- Assert all **6** `.blueprint` files exist on disk, parse cleanly, pass `BasinBlueprintParser.ValidateBlueprint` with zero errors (respecting build-bay clearances, footprint bounds, and piece minimums), and are embedded byte-for-byte inside compiled `ValheimFlood.dll`.
- **`ResolveStaticPrefab` Alias Regression Suite (`+6` tests):**
  - Assert `ResolveStaticPrefab("piece_grausten_floor_2x2")` -> `"Piece_grausten_floor_2x2"` (and `piece_grausten_wall_4x2`, `piece_grausten_pillar_medium`, `piece_grausten_arch_medium`, `piece_grausten_stair`, etc. map cleanly to capital-`P` `Piece_grausten_*` Valheim 1.0 prefabs).
  - Assert `"woodwall"` resolves to `"wood_wall"` (and `wood_wall` passes through idempotently).
  - Assert every single prefab referenced across all 6 built-in `.blueprint` files resolves through `ResolveStaticPrefab` to a non-empty canonical Valheim 1.0 prefab name present in the verified prefab allowlist.

#### D. `RagnarokArmadaTests.cs` (`+16` tests)
- **5-Wave Co-op Progression Engine:**
  - Verify `FloodGameMode.RagnarokArmada` enum value, co-op Team-1 assignment for all human & allied crew players, and wave escalation across Waves `1 -> 2 -> 3 -> 4 -> 5` (Serpents -> Draugr/Charred boarders -> Bonemaw -> Gjall -> Fallen Valkyrie + Leviathan boss wave).
  - Verify wave clear triggers next-wave intermission timer + crew repair/resupply gold bonus; clearing Wave 5 transitions to **Co-op Victory** (`WonRound = true` for surviving Team-1 players, MVP awarded to highest boss/boarder damage + repairs).
  - Verify flagship hull HP reaching `<= 0` OR all crew eliminated transitions cleanly to **Defeat** (`WonRound = false`, clean wave entity cleanup list emitted, zero stuck `ActiveGamemode` mutex).
  - Verify `PartyHubBridge.BuildRoundCompletedPayload` emits `SubMode = "RagnarokArmada"` with human-only entries (filtering out AI crew/enemy IDs).
  - Verify dynamic player count scaling (`1`, `2`, `4`, `8` players) clamps wave mob counts and HP multipliers within sane positive bounds (`> 0`, finite).

#### E. `FloodRpcDecodeFuzzTests.cs` (`+12` tests)
- Extract/expose pure-C# binary/packet decode validators (using `BinaryReader` or a lightweight `#if UNIT_TESTS` `ZPackage` shim mirroring Valheim's `ZPackage` wire format: `ReadInt`, `ReadSingle`, `ReadString`, `ReadBool`, `ReadByte`) covering `FloodRpcBus` decode paths (`VF_RegisterPieceReq`, `VF_ShopPurchaseReq`, `VF_HostCommand`, `VF_CustomBasinChunk`, `VF_ArmadaSync`):
  - **Truncated streams:** 0-byte, 1-byte, mid-header, mid-array packets return `false` / safe empty result without unhandled `EndOfStreamException` or `IndexOutOfRangeException`.
  - **Oversized counts:** Declared piece/player/chunk counts of `-1`, `int.MinValue`, `999_999`, `int.MaxValue` are rejected BEFORE allocation (zero `OutOfMemoryException`).
  - **Non-finite floats:** `float.NaN`, `float.PositiveInfinity`, `float.NegativeInfinity`, and out-of-sector coordinates (`1e9f`) in piece/raft/catapult payloads are rejected cleanly.
  - **Hostile strings:** Null/empty/100KB strings and invalid UTF-8 / control characters are truncated or rejected safely.

#### F. `ValheimFlood.Tests/HookCheckTests.cs` Phase-3 `Mono.Cecil 0.11.6` Audits (`+8` tests)
1. **Animator Parameter & Attack Chain Audit (`VikingVisualCloneFactory`):** Inspect every `ldstr` inside `ValheimFlood.AI.VikingVisualCloneFactory` (and all animation controllers in `ValheimFlood.dll`):
   - Assert ZERO occurrences of buggy lowercase `"onground"` (case-sensitive check).
   - Assert presence of verified Valheim 1.0 strings: `"onGround"`, `"swing_longsword0"`, `"throw_bomb"`, `"swing_hammer"`.
2. **`FloodIconAtlas` Headless & Safety Audit:**
   - Assert `FloodIconAtlas` (and any `Texture2D` / `Sprite.Create` call sites in `ValheimFlood.dll`) checks `GUIManager.IsHeadless()` before creating textures/sprites and sets `HideFlags.HideAndDontSave`.
   - Assert ZERO writes to `ItemDrop.ItemData.SharedData::m_icons` anywhere in `ValheimFlood.dll` (never mutates vanilla `ObjectDB` icons).
3. **`Catapult.RPC_Shoot` Harmony Hook Target Audit:**
   - Verify `Catapult.RPC_Shoot` exists in `assembly_valheim.dll` with exact parameter list matching any `[HarmonyPatch(typeof(Catapult), nameof(Catapult.RPC_Shoot))]` attribute in `ValheimFlood.dll`.
4. **Zero `Queue<T>` Hard Audit (`UseValheimNetStandard` Guard):**
   - Scan every type field, method local, parameter, generic instantiation, and CIL operand across the entire `ValheimFlood.dll` and assert **`0` references to `System.Collections.Generic.Queue`1`**.
5. **Zero `ZNet.IsDedicated()` Authority Misuse:**
   - Scan all methods in `ValheimFlood.dll` and assert `ZNet::IsDedicated` is never used as a server-authority gate (must use `ZNet::IsServer`).

---

### 2.2 `ValheimDeathrun.Tests` (`46 -> ~140+` Tests)

Link all new Phase-3 pure-C# modules (`RunicSpleefSimulation.cs`, `HotPotatoSimulation.cs`, `DeathrunRpcDecodeValidator.cs` or `#if UNIT_TESTS` decode helpers, `CoursePrefabAliases.cs`, and carved layout generators in `DerbyGridSimulation.cs`) directly into `valheim-deathrun/tests/ValheimDeathrun.Tests/ValheimDeathrun.Tests.csproj`.

#### A. `CourseAndTrapIntegrityTests.cs` Expansion (`+20` tests)
- Expand `ExpectedCourses` from 5 to **all 13 built-in courses/arenas** and verify disk presence, `CourseValidationEngine.ValidateCourse` zero-error pass, and byte-for-byte `EmbeddedResource` parity inside compiled `ValheimDeathrun.dll`:
  - **5 Gauntlet Courses (`DeathrunGameMode.LokisGauntlet`):**
    1. `BifrostRun`
    2. `AshlandsForgeRun`
    3. `DeepNorthGlacierRun`
    4. *(Track-1 Gauntlet #4, e.g., `MistlandsSpireRun`)*
    5. *(Track-1 Gauntlet #5, e.g., `SwampCryptGauntlet`)*
    *(Use the exact canonical names shipped in Track 1 [`plans/08_MAP_AND_BIOME_EXPANSION_PACK.md`](./08_MAP_AND_BIOME_EXPANSION_PACK.md).)*
  - **4 Siege Arenas (`DeathrunGameMode.DraugrSiege`):**
    1. `MeadhallHoldout`
    2. *(Track-1 Siege #2 — e.g., `BlackForestKeepSiege` / `DvergrTowerSiege`)*
    3. *(Track-1 Siege #3 — e.g., `AshlandsCitadelSiege`)*
    4. *(Track-1 Siege #4 — e.g., `DeepNorthBastionSiege`)*
    - **Continuous Causeway Verification (Mandatory for all 4 Siege Arenas):** Graph/grid walk from every Undead spawn marker to the primary Hearth/Barricade objective asserting a continuous walkable deck (`gap <= 2.2m` horizontal, `|dY| <= 1.5m` step) with ZERO unintended sky voids trapping bots or Undead players.
  - **4 Derby / Spleef / HotPotato Arenas (`DeathrunGameMode.KnockbackDerby` / `RunicSpleef` / `HotPotato`):**
    1. `GlacierDerbyGrid`
    2. `AshlandsMagmaDonut`
    3. `BifrostIslandPads`
    4. `DeepNorthShatterRink`
- **Prefab Alias Check (`+4` tests):** Verify `Piece_grausten_*` (capital `P`) and `woodwall` -> `wood_wall` resolution across all 13 courses so zero prefabs silently fail `ZNetScene.GetPrefab`.

#### B. `DerbyGridAndCarvedLayoutTests.cs` (`+18` tests)
- **`46`-Byte Bitmask Round-Trip Property Fuzzing (`+10` tests):**
  - `3 tiers × 11 rows × 11 cols = 363 tiles -> ceil(363 / 8) = 46 bytes` (`bit 363..367` unused padding bits MUST always be zeroed or ignored deterministically).
  - Across 10 deterministic seeds and arbitrary destruction percentages (`0%`, `1%`, `25%`, `50%`, `75%`, `99%`, `100%`), encode -> decode -> re-encode and assert **exact 46-byte equality** and exact per-cell `(tier, row, col).IsDestroyed` equivalence.
  - Verify malformed byte arrays (`null`, length `0`, length `45`, length `47`) are rejected safely without throwing.
- **Carved-Layout Spawn-Safety Property Tests (`+8` tests):**
  - For `GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, and `DeepNorthShatterRink`:
    - Verify every player spawn point (up to `16` players) resolves to a **non-destroyed** tile with `>= 2` intact cardinal neighbor tiles (zero instant-void spawns!).
    - Verify `AshlandsMagmaDonut` central lava ring is genuinely pre-carved (destroyed) while outer donut ring is intact and connected.
    - Verify `BifrostIslandPads` islands have valid bridge/pad connectivity or multi-island spawn balance.
    - Verify `DeepNorthShatterRink` preserves symmetric starting safe zones.

#### C. `RunicSpleefAndBotFuzzTests.cs` (`+20` tests)
- **`RunicSpleef` `0.55s` Tile Decay State Machine (`+10` tests):**
  - Stepping onto an intact tile enters `Cracking` state with `DecayTimer = 0.55f`.
  - Ticking `dt = 0.10f` five times (`0.50s`) keeps the tile solid (`IsDestroyed == false`) and increments shake intensity monotonically (`0 -> 1`).
  - Ticking past `>= 0.55s` transitions the tile to `Destroyed` (`IsDestroyed == true`), emits tile-crumble bitmask delta, and never double-triggers if stepped on by multiple players simultaneously.
  - Stepping onto a `Cracking` tile a second time does NOT reset its `0.55s` timer (anti-stall invariant).
  - Verify Frost-Pick shove (`[L]`) cooldown + knockback impulse clamping and Basalt clutch (`[;]`) temporary rescue pad lifetime (`8..10s`) expiration.
  - Verify tier fall-through (`Tier 0 -> Tier 1 -> Tier 2 -> Void Elimination`) and last-skater-standing victory detection + simultaneous void tiebreaker (higher survival ticks / more shoves wins).
- **`DerbyBotBrain` Pathfinding & Danger-Heatmap Fuzzing (`+10` tests):**
  - Across 8 deterministic seeds on all 4 layouts (`GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`) with `0..12` active bombs and `0..6` rivals:
    - Assert `DerbyBotBrain` ALWAYS returns an in-bounds `(TargetRow, TargetCol)` (`0 <= r < 11`, `0 <= c < 11`).
    - Assert the bot never willingly moves into a destroyed void tile when an intact safe neighbor exists within `MaxBfsSteps = 3`.
    - Assert `ShouldPlaceBomb` is `false` whenever placing a bomb would leave ZERO escape tiles outside the bomb's blast cross (anti-suicide invariant).
    - Assert `DerbyBotBrain` avoids `Cracking` (`RunicSpleef`) tiles in favor of intact solid tiles.
    - Assert `ClutchBasaltSaveChance` (`0.65f`) activates strictly on Tier 2 / void-edge emergencies and never when safely grounded on Tier 0/1.

#### D. `HotPotatoSimulationTests.cs` (`+16` tests)
- **Core Fuse & Escalation Math:**
  - Verify initial carrier assignment selects an alive skater deterministically, sets fuse to `InitialFuseSec` (e.g., `18.0s`), and shrinks subsequent round fuses monotonically down to the configured floor (`MinFuseSec`, e.g., `7.0s`).
- **`0.75s` Pass-Back Immunity Guard:**
  - Player `A` passes the Cursed Surtling Core to Player `B` at `t = 5.00s`.
  - Assert `B` attempting to pass back to `A` at `t = 5.20s`, `t = 5.74s` is **rejected** (`PassBackImmunityRemaining > 0`), while `B` passing to a third player `C` at `t = 5.20s` **succeeds** immediately.
  - Assert `B` passing back to `A` at `t = 5.76s` (`>= 0.75s`) **succeeds**.
- **Elimination, Disconnect & Last-Standing Crown:**
  - When fuse hits `<= 0`, current carrier is eliminated, blast clears carrier state, and if `>= 2` players remain alive a new carrier is chosen with shortened fuse.
  - If the current carrier disconnects mid-fuse, bomb transfers cleanly to a random alive player with a safety floor (`>= 3.0s` remaining) so nobody explodes unfairly in 0.01s.
  - When `1` player remains alive, round terminates cleanly with `Placement = 1`, `WonRound = true`, `SubMode = "HotPotato"`, and `Smoke Juke Dash` (`[;]`) cooldown clamps properly.

#### E. `DeathrunRpcDecodeFuzzTests.cs` (`+12` tests)
- Malformed `ZPackage` decode fuzzing on **`DR_ObjectiveReq`**, **`DR_DerbyBombBoom`**, **`DR_BotSync`**, and **`DR_HotPotatoSync`**:
  - Truncated byte streams (`0`, `1`, `3`, partial struct boundaries).
  - Out-of-bounds `tier` (`-1`, `3`, `99`), `row`/`col` (`-5`, `11`, `int.MaxValue`), invalid `blastRange` (`-1`, `500`), oversized bot count (`100_000`), and `NaN`/`Infinity` world coordinates.
  - Invalid `HotPotato` carrier peer IDs (empty, negative, unknown, >256 chars) and negative/NaN fuse times.
  - Assert EVERY malformed payload returns `false` / is safely discarded with zero exceptions and zero state corruption.

#### F. `ValheimDeathrun.Tests/HookCheckTests.cs` Phase-3 `Mono.Cecil 0.11.6` Audits (`+8` tests)
1. **Animator Parameter & Attack Chain Audit (`VikingVisualCloneFactory`):**
   - Assert ZERO `"onground"` typos across `ValheimDeathrun.dll`.
   - Assert `"onGround"`, `"swing_longsword0"`, `"knife_stab0"`, and `"throw_bomb"` exist in `ValheimDeathrun.AI.VikingVisualCloneFactory`.
2. **Stripped Mythic Puppet `fireEvents = false` Audit:**
   - Locate `DeathrunMythicTwistsController.SpawnStrippedMythicVisual` (and every `Animator` setup method on visual clones) via `Mono.Cecil` and assert CIL contains a `ldc.i4.0` followed by `callvirt instance void [UnityEngine.AnimationModule]UnityEngine.Animator::set_fireEvents(bool)`!
3. **`DeathrunIconAtlas` Headless & Safety Audit:**
   - Assert `DeathrunIconAtlas` gates all `Texture2D` / `Sprite.Create` allocations behind `GUIManager.IsHeadless()`, applies `HideFlags.HideAndDontSave`, and never mutates `ItemDrop.ItemData.SharedData::m_icons`.
4. **Zero `Queue<T>` Hard Audit (`UseValheimNetStandard` Guard):**
   - Scan all types, fields, methods, and CIL operands in `ValheimDeathrun.dll` and assert **`0` references to `System.Collections.Generic.Queue`1`**.

---

### 2.3 `ValheimPartyHub.Tests` (`35 -> ~130+` Tests)

Link all new Phase-3 pure-C# classes (`PartyDoctorAnalyzer.cs`, `PartyNightRecapExporter.cs`, updated `PartyPlaylistEngine.cs` / `PartyVoteGenerator.cs` / `VikingCrownLedger.cs` / `PartyHubModels.cs`) directly into `valheim-party-hub/tests/ValheimPartyHub.Tests/ValheimPartyHub.Tests.csproj`.

#### A. `PartyDoctorAnalyzerTests.cs` (`+20` tests)
- **Version-Matrix Diff Suite (`PHUB_PreflightPing` / `PHUB_PreflightReport` pure-C# analyzer):**
  - **All-Match PASS:** Server + 4 clients all report identical versions for all 5 mods, matching `WorldActivationMode = TttWorldNamesOnly`, admin present -> overall status `Pass`, zero warnings/errors.
  - **Missing Mod Matrix:**
    - Client missing an optional gamemode mod present on server (e.g., `ValheimFlood`) -> `Fail` (or `Warn` if marked optional in policy; test exact severity rules defined in Track 3 `plans/10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md`!).
    - Server missing a mod client has -> `Warn` (will be skipped by playlist).
    - Client missing `ValheimPartyHub` (no preflight reply before timeout) -> `Warn` with actionable hint `"Client did not answer PHUB_PreflightPing"`.
  - **Version Mismatch FAIL:** Client reports `ValheimTTT 3.5.2` vs server `3.6.0` -> `Fail` citing exact mod name, server version, client version, and affected peer name.
  - **`WorldActivationMode` Mismatch WARN:** Non-`TTT*` survival world with `WorldActivationMode = Always` or `Disabled` -> `Warn` recommending `TttWorldNamesOnly`.
  - **Admin / Host Authority Checks:** Host SteamID normalized (`"7656119..."` vs `"Steam_7656119..."`), empty `AdminSteamIds` on dedicated server triggers `Warn` with `adminlist.txt` instructions, non-admin peer check returns `false`.
  - **Malformed Peer Report Hardening:** Null/empty mod map, duplicate peer reports (idempotent overwrite), 500-char garbage version strings, and `0`-client dedicated server self-check.

#### B. `VikingCrownLedgerComebackTests.cs` (`+22` tests)
- **`FinalLegDoubleCrowns` Rule Matrix:**
  - `3`-leg playlist: Legs 1 & 2 award `1×` Crowns; Leg 3 (`isFinalLeg = true`, `totalPlaylistLegs = 3`) awards **`2×`** Crowns (e.g., 1st + MVP = `(3 + 1) * 2 = 8` or `3*2 + 1 = 7` — assert exact formula specified in Track 3 [`plans/10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md`](./10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md)!).
  - `4`-leg and `5`-leg playlists: Only the final leg applies `2×`; intermediate legs remain `1×`.
  - `1`-leg and `2`-leg playlists: `FinalLegDoubleCrowns` stays **DISABLED** (`1×` on all legs) even when the config flag is `true` (anti-cheese guard on short playlists).
  - Config toggle `FinalLegDoubleCrowns = false`: `3+`-leg playlists remain strictly `1×` on the final leg.
  - Multi-round final leg (`Rounds = 3` on Leg 3): verify whether every round of the final leg receives `2×` consistently and produces zero double-ingestion.
- **`CrownLeaderBounty` Rule Matrix:**
  - Entering `#1` sole leader `Alice` (`10` Crowns) vs challenger `Bob` (`7` Crowns):
    - `Bob` finishes ahead of `Alice` (e.g., `Bob` Placement 1, `Alice` Placement 2) -> `Bob` earns **`+1` Bounty Crown**; `Alice` earns `0` bounty.
    - `Alice` finishes 1st -> `Alice` earns **`0` bounty** (leader cannot claim bounty on themselves).
    - `Alice` did not participate in this round -> **`0` bounty** awarded to anyone.
  - **Tie Handling for Entering Leader:**
    - Two players tied at `#1` (`Alice` and `Carol` both `10` Crowns): assert exact tie policy (e.g., leader is strictly unique `#1` OR beating all co-leaders — lock down with dedicated unit tests matching Track 3 spec so behavior can never drift!).
    - Opening round (`RoundsPlayed == 0`, all players `0` Crowns): **`0` bounty** awarded.
  - Combined `FinalLegDoubleCrowns` + `CrownLeaderBounty` + `IsMvp` stackability and deterministic leaderboard tiebreakers (`TotalCrowns` -> `RoundWins` -> `MvpCount` -> `TotalRawScore` -> `SteamId`).

#### C. `PartyVoteGeneratorExhaustiveTests.cs` (`+24` tests)
- **Complete 5-Mod / All-Submodes / 36-Map Coverage Matrix:**
  - Feed the exact canonical Phase-3 map catalog (**36 total maps** across the 4 gamemode mods: `9` PropHunt + `8` TTT + `6` Flood Sky Basins [+ `Drakkar`/`Karve` ship classes for `DrakkarWars`/`RagnarokArmada`] + `13` Deathrun [`5` Gauntlet + `4` Siege + `4` Derby/Spleef/HotPotato]) into `PartyVoteGenerator.FilterArenasForLeg` and `PartyVoteGenerator.GenerateCards`.
  - **Exhaustive `[Theory]` over EVERY `(ModId, SubMode)` pair**, including new Phase-3 submodes:
    - `PropHunt`: `Classic`, `GuessWho`, `FreezeTag`, `Infection`, `WispHunt`, etc. (`9` maps -> ALWAYS 3 distinct map choices across Cards 0, 1, 2).
    - `TTT`: `ClassicTtt`, `JackalHunt`, `Infection`, etc. (`8` maps -> ALWAYS 3 distinct map choices).
    - `Flood`: `ClassicFlood`, `TeamFlood`, `PracticeDockyard` (`6` basins -> ALWAYS 3 distinct basins); `DrakkarWars` & `RagnarokArmada` (ship-class / naval map pool verified with zero invalid basin cross-leakage).
    - `Deathrun`:
      - `LokisGauntlet` -> ONLY the `5` Gauntlet courses (**strictly ZERO Siege and ZERO Derby/Spleef/HotPotato arenas!**) -> ALWAYS 3 distinct courses.
      - `DraugrSiege` -> ONLY the `4` Siege arenas -> ALWAYS 3 distinct arenas.
      - `KnockbackDerby`, `RunicSpleef`, `HotPotato` -> ONLY the `4` carved/grid arenas (`GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`) -> ALWAYS 3 distinct arenas.
  - **Preset Verification:** Verify all built-in playlists including **`"Ragnarok & Ruin"`** and **`"Arcade Chaos Sprint"`** have valid `ModId`, valid `SubMode`, valid `Arena`, `Rounds >= 1`, and degrade gracefully when any 1–3 mods are uninstalled.

#### D. `PartyNightRecapExporterTests.cs` (`+18` tests)
- **UTF-8 & Self-Contained Offline Guarantees:**
  - Export both `.html` and `.md` to a temp directory via `PartyNightRecapExporter.Export(...)` (and pure in-memory `RenderHtml(...)` / `RenderMarkdown(...)`).
  - Assert output files are valid **UTF-8 without BOM** (first 3 bytes MUST NOT be `0xEF 0xBB 0xBF`).
  - Assert HTML contains **ZERO external network dependencies**: regex-assert ZERO `http://` or `https://` URLs inside `<img`, `<script`, `<link`, `<iframe`, or CSS `url(...)` attributes (only optional harmless footer text link if explicitly allowed, never external scripts/stylesheets/images).
  - Assert HTML contains valid inline `<svg ...>...</svg>` crown/crest/bar-chart elements with balanced open/close `<svg>` tags.
- **Hostile Player Name HTML / XSS / Markdown Escaping:**
  - Inject hostile player names & MVP titles:
    - `<script>alert('xss')</script>`
    - `" onclick="alert(1)" data-x="`
    - `Ragnar & Lagertha <img src=x onerror=alert(1)>`
    - `| Pipe | Breaking | Table |` and `` `backticks` ``
  - Assert rendered HTML contains ZERO raw `<script>`, ZERO unescaped `onerror=`, properly encodes `&lt;`, `&gt;`, `&quot;`, `&amp;`, `&#39;`, and rendered Markdown escapes `|` inside table cells so GitHub/Discord tables never fracture.
- **Accuracy & Determinism:**
  - Verify podium top-3 medals, exact Crown totals, per-mod Crown breakdown columns, comeback/bounty callout badges, and per-leg timeline rows match the `VikingCrownLedger` snapshot.
  - Verify two calls with identical inputs & fixed UTC timestamp produce byte-for-byte identical HTML and Markdown strings.
  - Verify `0`-player / empty-round edge case exports cleanly without throwing `DivideByZeroException` or `ArgumentOutOfRangeException`.

#### E. `ValheimPartyHub.Tests/CecilApiAuditTests.cs` Phase-3 `Mono.Cecil 0.11.6` Audits (`+12` tests)
1. **Zero `"clap"` & Verified Emotes Audit (`VictoryPodiumController`):**
   - Scan every `ldstr` instruction in `ValheimPartyHub.UI.VictoryPodiumController` (and all methods calling `Player::StartEmote` across `ValheimPartyHub.dll`).
   - Assert ZERO occurrences of `"clap"` (case-insensitive — `"clap"` does NOT exist in Valheim 1.0 `Emotes`!).
   - Assert every emote string literal passed to `StartEmote` belongs to the 25 CIL-verified Valheim 1.0 `Emotes` allowlist (`"wave"`, `"sit"`, `"challenge"`, `"cheer"`, `"nonono"`, `"thumbsup"`, `"point"`, `"blowkiss"`, `"bow"`, `"cower"`, `"cry"`, `"despair"`, `"flex"`, `"comehere"`, `"headbang"`, `"kneel"`, `"laugh"`, `"roar"`, `"shrug"`, `"dance"`, `"relax"`, `"toast"`, `"rest"`, `"stop"`, `"count"`).
2. **Absolute Zero-ZDO Write Audit (Entire `ValheimPartyHub.dll`, including `LeaderCrownVisualController`):**
   - Inspect EVERY method in `ValheimPartyHub.dll` (explicitly asserting `LeaderCrownVisualController` exists and is scanned):
     - **`0`** calls to `ZDO::Set` (any overload)
     - **`0`** calls to `ZDOMan::CreateNewZDO` or `ZDOMan::DestroyZDO`
     - **`0`** references to `ZNetView` instantiation / `AddComponent<ZNetView>` / `ZNetView::GetZDO` writes
     - **`0`** `ZNetScene::GetPrefab` spawns without `ZNetView.m_forceDisableInit = true` in a `try/finally` (if `LeaderCrownVisualController` uses primitive Unity meshes/procedural crown mesh, verify `0` `ZNetView` components and `HideFlags.HideAndDontSave`).
3. **`PartyHubIconAtlas` Headless Guard Audit:**
   - Assert `PartyHubIconAtlas` checks `GUIManager.IsHeadless()` before any `Texture2D` / `Sprite.Create` call and stamps `HideFlags.HideAndDontSave`.
4. **Preflight RPC Prefix Compliance:**
   - Assert `PartyHubRpcNames.PreflightPing = "PHUB_PreflightPing"` and `PartyHubRpcNames.PreflightReport = "PHUB_PreflightReport"` both begin with `"PHUB_"` and do not collide with any existing RPC name.

---

### 2.4 `ValheimTTT.Tests` (`3,837 -> ~3,867+` Tests) & `ValheimPropHunt.Tests` (`418 -> ~443+` Tests)

#### A. `ValheimTTT.Tests` Additions (`+30..+45` tests)
1. **`MultiMapIntegrityTests.cs` (`8` Maps):**
   - Expand built-in arena list from 6 to **8 maps** by adding **`DeepNorthBastion`** and **`SunkenCatacombs`**.
   - Assert spawn point count (`>= 16`), weapon/ammo pad counts, Traitor Tester geometry/trigger sanity, Traitor Button reachability, sky bounds (`Y = 5600m`), and embedded resource parity for all 8 arenas.
2. **`TttIconAtlasTests.cs` (`Mono.Cecil 0.11.6` + Pure-C# Registry Audit):**
   - Assert all **42** custom `TTT_*` shop items / weapons / gadgets have a unique non-empty icon key in `TttIconAtlas` with **0 collisions** against vanilla Valheim item icons and **0 duplicate keys** among the 42 items.
   - Static Cecil audit: `TttIconAtlas` gates all `Texture2D`/`Sprite.Create` calls with `GUIManager.IsHeadless()` and `HideFlags.HideAndDontSave`; custom `m_icons` assignment ONLY targets Jötunn `CustomItem` prefabs created by `ValheimTTT` (never mutates shared vanilla `ObjectDB` templates in place).
3. **`HookCheckTests.cs` Phase-3 Animation & Zero-ZDO Audits:**
   - `VikingVisualCloneFactory` Cecil audit: ZERO `"onground"` typos; verified presence of `"onGround"`, `"swing_longsword0"`, `"knife_stab0"` / `"throw_bomb"`; bot emote strings belong strictly to the 25 verified Valheim 1.0 `Emotes` (zero `"clap"`).
   - Re-verify existing **`0` unauthorized `zdo.Set(`** invariant remains green after all Phase-3 animation/gadget/map additions.

#### B. `ValheimPropHunt.Tests` Additions (`+25..+35` tests)
1. **`ArenaBlueprintValidationTests.cs` (`9` Maps):**
   - Expand built-in arena list from 8 to **9 maps** by adding **`DeepNorthMeadhall`**.
   - Assert disk blueprint parsing, `BlueprintParser` validation (`0` errors), seeker/hider spawn separation, prop catalog density, and embedded resource parity inside `ValheimPropHunt.dll`.
2. **`PropHuntIconAtlasTests.cs` (`Mono.Cecil 0.11.6` + Catalog Audit):**
   - Assert coverage of all **9** ability pills, **12** game modes, **4** kits, and tactical radar legend entries with zero duplicate IDs.
   - Static Cecil audit: `PropHuntIconAtlas` checks `GUIManager.IsHeadless()`, sets `HideFlags.HideAndDontSave`, and **`ValheimPropHunt.dll` has ZERO writes to `ItemDrop.ItemData.SharedData::m_icons`** (strict no-`m_shared`-mutation guarantee).
3. **`HookCheckTests.cs` Phase-3 Animation & Sync Audits:**
   - `VikingVisualCloneFactory` Cecil audit: ZERO `"onground"` typos; verified `"onGround"`, `"swing_longsword0"`, `"statei"` (GuessWho ambient villager animation state parameter).
   - Pure-C# unit tests for network-synced 360° squash-and-stretch taunt timing/clamping and 3-echo Mirage Swap afterimage coordinate generation.

---

## 3. New Root 5-Mod Cross-DLL Integration & Fuzz Harness (`tests/ValheimPartySuite.IntegrationTests/`)

### 3.1 Architecture & Project Layout

Create a standalone root xUnit test project that compiles and executes **all 5 mods' real pure-C# coordination code simultaneously inside ONE shared .NET 8 `AppDomain`** — alongside a **5-DLL simultaneous static `Mono.Cecil 0.11.6` audit** over all five compiled `net48` Release assemblies.

```
tests/
└── ValheimPartySuite.IntegrationTests/
    ├── ValheimPartySuite.IntegrationTests.csproj
    ├── Harness/
    │   ├── IntegrationConstantsShim.cs      # Minimal compile-only shim ONLY if TttConstants lives in a Unity-linked file
    │   ├── SimulatedGamemodeProvider.cs     # Wraps each mod's REAL PartyHubBridge.Register / PublishRoundCompleted + mutex
    │   └── SharedAppDomainFixture.cs        # Thread-safe serial collection resetting AppDomain keys before/after every test
    ├── PartyNightMarathonFuzzTests.cs       # 50+ randomized multi-leg 5-mod marathon fuzz scenarios (1,000+ transitions)
    ├── CrossModBusContractTests.cs          # Mutex contention, disconnect/abort, ocean<->sky barrier, vote tie-breakers, recaps
    └── CrossDllCecilSuiteAuditTests.cs      # Simultaneous 5-DLL Mono.Cecil 0.11.6 audit over all compiled net48 Release DLLs
```

#### Exact `.csproj` Specification (`tests/ValheimPartySuite.IntegrationTests/ValheimPartySuite.IntegrationTests.csproj`)

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>
    <RollForward>Major</RollForward>
    <LangVersion>latest</LangVersion>
    <IsPackable>false</IsPackable>
    <IsTestProject>true</IsTestProject>
    <DefineConstants>$(DefineConstants);UNIT_TESTS;SUITE_INTEGRATION_TESTS</DefineConstants>
    <WorkspaceRoot>$([System.IO.Path]::GetFullPath('$(MSBuildProjectDirectory)/../..'))</WorkspaceRoot>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.11.1" />
    <PackageReference Include="xunit" Version="2.9.2" />
    <PackageReference Include="xunit.runner.visualstudio" Version="2.8.2" />
    <PackageReference Include="Mono.Cecil" Version="0.11.6" />
  </ItemGroup>

  <!-- Link all 5 mods' REAL pure-C# coordination bus, bridge, ledger, barrier, vote, doctor & recap sources -->
  <ItemGroup>
    <!-- ValheimPartyHub Core -->
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyHubEnums.cs" Link="Linked/PartyHub/PartyHubEnums.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyHubModels.cs" Link="Linked/PartyHub/PartyHubModels.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyHubJson.cs" Link="Linked/PartyHub/PartyHubJson.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyAppDomainBus.cs" Link="Linked/PartyHub/PartyAppDomainBus.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/VikingCrownLedger.cs" Link="Linked/PartyHub/VikingCrownLedger.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyIntermissionBarrier.cs" Link="Linked/PartyHub/PartyIntermissionBarrier.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyPlaylistEngine.cs" Link="Linked/PartyHub/PartyPlaylistEngine.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyDoctorAnalyzer.cs" Link="Linked/PartyHub/PartyDoctorAnalyzer.cs" />
    <Compile Include="../../valheim-party-hub/src/ValheimPartyHub/Core/PartyNightRecapExporter.cs" Link="Linked/PartyHub/PartyNightRecapExporter.cs" />

    <!-- Real PartyHubBridge.cs adapters from ALL 4 gamemode mods (distinct namespaces, zero Unity deps) -->
    <Compile Include="../../valheim-prop-hunt/src/ValheimPropHunt/Core/PartyHubBridge.cs" Link="Linked/PropHunt/PartyHubBridge.cs" />
    <Compile Include="../../valheim-ttt/src/ValheimTTT/Core/PartyHubBridge.cs" Link="Linked/TTT/PartyHubBridge.cs" />
    <Compile Include="../../valheim-flood/src/ValheimFlood/Core/FloodEnums.cs" Link="Linked/Flood/FloodEnums.cs" />
    <Compile Include="../../valheim-flood/src/ValheimFlood/Core/PartyHubBridge.cs" Link="Linked/Flood/PartyHubBridge.cs" />
    <Compile Include="../../valheim-deathrun/src/ValheimDeathrun/Core/DeathrunEnums.cs" Link="Linked/Deathrun/DeathrunEnums.cs" />
    <Compile Include="../../valheim-deathrun/src/ValheimDeathrun/Core/PartyHubBridge.cs" Link="Linked/Deathrun/PartyHubBridge.cs" />
  </ItemGroup>
</Project>
```

> **CRITICAL IMPLEMENTATION NOTES:**
> 1. **Zero `System.Reflection` loading of `assembly_*`:** This project MUST NEVER reference `assembly_valheim.dll`, `UnityEngine*.dll`, or any mod's `net48` DLL via `<Reference>` or `<ProjectReference>`. It compiles ONLY pure-C# `.cs` files and reads the 5 compiled `net48` Release mod DLLs strictly via `Mono.Cecil.AssemblyDefinition.ReadAssembly(...)`.
> 2. **`TttConstants.PluginVersion` Link Resolution:** `valheim-ttt/src/ValheimTTT/Core/PartyHubBridge.cs` reads `TttConstants.PluginVersion`. If `TttConstants` lives inside a pure-C# file, link that file; if it lives inside a file with `UnityEngine` imports, define `internal static class TttConstants { public const string PluginVersion = "3.6.0"; }` in `Harness/IntegrationConstantsShim.cs` (guarded by `SUITE_INTEGRATION_TESTS`) so the project builds cleanly with zero Unity references.
> 3. **Serial xUnit Collection for Shared `AppDomain`:** Because `AppDomain.CurrentDomain.SetData/GetData` is process-global, ALL bus/marathon tests MUST carry `[Collection("SharedAppDomainBus")]` with `[CollectionDefinition("SharedAppDomainBus", DisableParallelization = true)]` and clear `"ValheimPartyMods.ActiveGamemode"`, `"ValheimPartyMods.Providers"`, and `"ValheimPartyMods.OnRoundCompleted"` in `try/finally` on every test.

### 3.2 50+ Randomized Multi-Leg Party Night Marathon Fuzz Scenarios (`1,000+` Transitions)

`PartyNightMarathonFuzzTests.cs` runs **50+ seeded randomized marathon scenarios** (`[MemberData]` generating seeds `5000..5049` plus dedicated named preset scenarios = `>= 55` marathon test executions, averaging `>= 20` state/round/intermission transitions per marathon = **`>= 1,100` total transitions**):

1. **Real 4-Provider Registration:** Registers all 4 real bridges (`ValheimPropHunt.Core.PartyHubBridge.Register`, `ValheimTTT.Core.PartyHubBridge.Register`, `ValheimFlood.Core.PartyHubBridge.Register`, `ValheimDeathrun.Core.PartyHubBridge.Register`) with full Phase-3 submode lists and all **36** canonical maps, and subscribes `ValheimPartyHub.Core.PartyAppDomainBus.SubscribeRoundCompleted(...)` into `PartyPlaylistEngine` + `VikingCrownLedger`.
2. **Full Preset & Custom Queue Coverage:**
   - Dedicated tests for EVERY built-in preset: `"Classic Variety Night"`, `"Chaos Gauntlet"`, `"Social Deduction Night"`, **`"Ragnarok & Ruin"`**, and **`"Arcade Chaos Sprint"`** — plus partial-install subsets (1, 2, or 3 mods uninstalled mid-matrix verifying automatic leg skipping).
   - 50 seeded randomized custom queues (`3..8` legs per night, `Rounds = 1..4` per leg, `2..10` human players + `0..6` synthetic bots `Bot_*`/`AI_*`/`NPC_*`).
3. **Fault & Chaos Injection Inside Every Marathon:**
   - **Mid-Leg Player Disconnects:** Randomly drops `1..2` players mid-leg and verifies `PartyIntermissionBarrier` does not deadlock waiting for disconnected peers' `PHUB_RestoreAck` (completes immediately once remaining connected peers ack, or cleanly via `BarrierTimeoutSeconds = 6s`).
   - **External `/stop` Interrupts:** Randomly injects an external host `/stop` or provider-side abort during a leg, asserting `PartyPlaylistEngine` halts/advances safely without leaving `"ValheimPartyMods.ActiveGamemode"` non-null.
   - **Ocean <-> Sky Intermission Transitions:** Specifically chains `Flood` (`DrakkarWars` / `RagnarokArmada` in NW ocean) <-> `PropHunt` (NE sky) <-> `TTT` (SW sky + runtime activation/deactivation) <-> `Deathrun` (`RunicSpleef` / `HotPotato` / `LokisGauntlet` in SE sky) and asserts the `PartyIntermissionBarrier` ALWAYS enforces `ActiveGamemode == null` before launching the next leg.
   - **3-Card Tie-Breaker Votes:** Injects random votes (`Card 0/1/2`), deliberate 2-way and 3-way ties, and late votes after barrier lock; asserts winning `(Arena, TwistPreset)` is deterministic and valid for the target `(ModId, SubMode)` (e.g., never feeds a Siege/Derby map to `LokisGauntlet`).
   - **Comeback Scoring & Recap Verification:** Enables/disables `FinalLegDoubleCrowns` and `CrownLeaderBounty` across scenarios, computes an **independent oracle ledger** in the test harness from raw round events, asserts exact per-player `TotalCrowns`, `RoundWins`, `MvpCount`, and `RoundsPlayed` parity against `VikingCrownLedger`, and exports both HTML and Markdown via `PartyNightRecapExporter` asserting zero unescaped HTML and zero external URLs.
4. **Hard End-of-Marathon Assertions (Evaluated on ALL 55+ Scenarios):**
   - `AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode")` is strictly **`null`** (zero mutex leaks).
   - Every leg's `IsActive()` returns **`false`** after playlist completion or abort.
   - **Zero duplicate Crown ingestion** (re-firing a duplicate `RoundCompleted` for the same `(LegIndex, RoundIndex)` or firing stale callbacks after playlist stop never double-credits Crowns).
   - **Zero synthetic bots** (`Bot_*`, `AI_*`, `NPC_*`, `-1`, `"0"`, `"Steam_0"`) ever appear in `VikingCrownLedger` or exported recaps.
   - Unregistering all 4 bridges and unsubscribing PartyHub leaves `"ValheimPartyMods.Providers"` empty and listener count `0` (100% deterministic cleanup).

### 3.3 Simultaneous 5-DLL Static `Mono.Cecil 0.11.6` Suite Audit (`CrossDllCecilSuiteAuditTests.cs`)

Reads all 5 compiled `net48` Release mod DLLs simultaneously:
- `valheim-prop-hunt/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll`
- `valheim-ttt/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll`
- `valheim-flood/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll`
- `valheim-deathrun/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll`
- `valheim-party-hub/src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll`

Enforces **10 cross-mod static CIL invariants** in one pass (`+10` tests):
1. **All 5 Release `net48` DLLs exist and are readable by `Mono.Cecil 0.11.6`** with matching `[BepInPlugin]` GUIDs and Phase-3 target versions (`1.7.0`, `3.6.0`, `1.2.0`, `1.2.0`, `1.1.0`).
2. **Disjoint RPC Prefixes across all 5 DLLs:** Every RPC string registered via `ZRoutedRpc.Register` / `NetworkManager.AddRPC` matches strictly its owning mod's prefix (`PH_`, `TTT_`, `VF_`, `DR_`, `PHUB_`) with **0 cross-DLL collisions**.
3. **Disjoint ZDO Key Prefixes (`4 + 0`):** Every ZDO key hashed/written belongs to its mod's prefix (`ph_`, `ttt_`, `vf_`, `dr_`) with **0 cross-DLL collisions**, and **`ValheimPartyHub.dll` has `0` `ZDO::Set`, `CreateNewZDO`, or `DestroyZDO` calls**.
4. **Zero `ZNet::IsDedicated()` Authority Misuse across all 5 DLLs:** Asserts no mod gates server authority on `ZNet.IsDedicated()` (must use `ZNet.IsServer()`).
5. **Zero `"onground"` Animator Typo across all 5 DLLs:** Every `ldstr` across all 5 assemblies has `0` exact lowercase `"onground"` hits.
6. **Zero `"clap"` Invalid Emote across all 5 DLLs:** No `StartEmote` call site in any of the 5 DLLs passes `"clap"`.
7. **Zero `System.Collections.Generic.Queue`1` in `ValheimFlood.dll` and `ValheimDeathrun.dll`** (preventing Valheim 1.0 `netstandard` runtime `TypeLoadException` regressions).
8. **Zero `Time::set_timeScale` Mutation across all 5 DLLs:** No mod mutates Unity's global `Time.timeScale` (multiplayer desync protection).
9. **Headless Guard on All 5 `IconAtlas` Types:** `PropHuntIconAtlas`, `TttIconAtlas`, `FloodIconAtlas`, `DeathrunIconAtlas`, and `PartyHubIconAtlas` all reference `GUIManager::IsHeadless` and `Object::set_hideFlags` (`HideAndDontSave`), and none of `PropHunt`, `Flood`, `Deathrun`, or `PartyHub` write `ItemDrop.ItemData.SharedData::m_icons`.
10. **Strict `ValheimPartyMods.*` Bus Key Parity:** All 4 gamemode DLLs reference identical string literals `"ValheimPartyMods.ActiveGamemode"`, `"ValheimPartyMods.Providers"`, and `"ValheimPartyMods.OnRoundCompleted"`, and `ValheimPartyHub.dll` NEVER calls `AppDomain::SetData` with `"ValheimPartyMods.ActiveGamemode"`.

### 3.4 Wiring into `scripts/party-mods.sh` and Root GitHub Actions CI/Release

#### A. `scripts/party-mods.sh` Updates
1. Add variable near top of script:
   ```bash
   INTEGRATION_TEST_CSPROJ="${ROOT_DIR}/tests/ValheimPartySuite.IntegrationTests/ValheimPartySuite.IntegrationTests.csproj"
   INTEGRATION_TEST_DLL="${ROOT_DIR}/tests/ValheimPartySuite.IntegrationTests/bin/Release/net8.0/ValheimPartySuite.IntegrationTests.dll"
   ```
2. Extend `validate_mod` (optional `--mod suite` or run automatically on `--mod all`):
   - Keep `all|prophunt|ttt|flood|deathrun|partyhub` valid (optionally accept `integration` for targeted runs).
   - In `build_one` / `cmd_build`: when `mod == "all"`, after building all 5 solutions, restore (if `obj/project.assets.json` missing) and build `${INTEGRATION_TEST_CSPROJ}` in Release (`dotnet build "${INTEGRATION_TEST_CSPROJ}" -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal`).
   - In `cmd_test`: when `mod == "all"` (after all 5 individual mod suites pass so all 5 `net48` Release DLLs are guaranteed fresh), run:
     ```bash
     if [[ ! -f "${INTEGRATION_TEST_DLL}" ]]; then
       log "Release test outputs missing for ValheimPartySuite.IntegrationTests; building first..."
       build_integration_tests
     fi
     log "Running ValheimPartySuite.IntegrationTests (5-mod AppDomain marathon fuzz + cross-DLL Cecil audit)..."
     MANAGED_DIR="${MANAGED_DIR}" dotnet test "${INTEGRATION_TEST_CSPROJ}" -c Release --no-build --disable-build-servers -v:minimal
     ```
3. Update `usage()` help text:
   - Update bundle filename reference from `ValheimPartySuite-AllInOne-1.0.1.zip` -> `ValheimPartySuite-AllInOne-1.1.0.zip`.
   - Note that `./scripts/party-mods.sh test --mod all` executes all 5 mod suites + `tests/ValheimPartySuite.IntegrationTests`.

#### B. Root `.github/workflows/ci.yml` & `.github/workflows/release.yml` Updates
1. **Lint step:** Add `scripts/generate-suite-icons.py` to `python3 -m py_compile`:
   ```yaml
   python3 -m py_compile scripts/verify-coexistence.py scripts/build-party-bundle.py scripts/generate-suite-icons.py
   ```
2. **Restore step:** Add `dotnet restore tests/ValheimPartySuite.IntegrationTests/ValheimPartySuite.IntegrationTests.csproj` right after restoring the 5 mod solutions.
3. **Build & Test steps:** `./scripts/party-mods.sh build --mod all` and `./scripts/party-mods.sh test --mod all` automatically build and execute `ValheimPartySuite.IntegrationTests` (or add an explicit step verifying `ValheimPartySuite.IntegrationTests` ran and passed).
4. **Release body (`.github/workflows/release.yml`):** Update `ValheimPartySuite-AllInOne-1.0.1.zip` -> `ValheimPartySuite-AllInOne-1.1.0.zip` and `default: ''` example tag `v1.0.1` -> `v1.1.0`.

---

## 4. 6-Icon Upgrade, Packaging, Coexistence & Workspace Unification

### 4.1 Cohesive 6-Crest Icon Generation (`scripts/generate-suite-icons.py`)

Run `python3 scripts/generate-suite-icons.py` (authored in Track 2 [`plans/09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md`](./09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md)) to emit **6 distinct, deterministic `4×-SSAA` `256×256` RGBA PNG crests**:

| # | Target File Path | Package / Artifact | Visual Crest Identity |
|---|---|---|---|
| 1 | `valheim-prop-hunt/packaging/icon.png` | `ValheimPropHunt v1.7.0` | Emerald/forest Nordic shield + mimic barrel/eye rune crest |
| 2 | `valheim-ttt/packaging/icon.png` | `ValheimTTT v3.6.0` | Crimson/obsidian Nordic shield + crossed dagger & traitor rune crest |
| 3 | `valheim-flood/packaging/icon.png` | `ValheimFlood v1.2.0` | Deep-fjord teal/gold Nordic shield + Drakkar prow & surging wave crest |
| 4 | `valheim-deathrun/packaging/icon.png` | `ValheimDeathrun v1.2.0` | Ashlands ember/frost Nordic shield + Loki trap spike & winged boot crest |
| 5 | `valheim-party-hub/packaging/icon.png` | `ValheimPartyHub v1.1.0` | Royal midnight/gold Nordic shield + fixed crossbar Bifrost arch & Viking Crown |
| 6 | **`assets/icon-all-in-one.png`** *(NEW dedicated 6th crest!)* | **`ValheimPartySuite-AllInOne-1.1.0.zip`** | Burnished gold **5-Gem Bifrost Suite Crest** uniting all 5 color gems (distinct SHA-256 from `ValheimPartyHub`'s `icon.png`!) |

> **Validation Gate:** Every emitted PNG MUST be valid `256×256` RGBA (`IHDR` color type `6`, bit depth `8`), non-empty, deterministic across re-runs, and **all 6 files MUST have 6 pairwise-distinct SHA-256 digests**.

### 4.2 Exact Root Script, Config & Documentation Updates

| File | Required Phase-3 Updates |
|---|---|
| `scripts/build-party-bundle.py` | 1. Bump `DEFAULT_SUITE_VERSION = "1.1.0"`.<br>2. Update `resolve_icon_png(root_dir)` to prefer **`root_dir / "assets" / "icon-all-in-one.png"`** first (with validation via `validate_png_256`), asserting it differs from `valheim-party-hub/packaging/icon.png` when both exist, and keeping fallback behavior only if missing.<br>3. Refresh `build_default_balance_jsons(root_dir)` fallback dicts if Phase-3 added new balance keys (e.g., `RagnarokArmada`, `RunicSpleef`, `HotPotato` tuning fields) and `build_coexistence_configs()` `com.nharder.valheimpartyhub.cfg` with new `[Scoring]` (`FinalLegDoubleCrowns = true`, `CrownLeaderBounty = true`) & `[Recap]` (`AutoExportRecap = true`) defaults.<br>4. Update `verify_all_in_one_zip(...)` to verify the updated PartyHub config sections and that `icon.png` SHA-256 matches `assets/icon-all-in-one.png` and does NOT equal `valheim-party-hub/packaging/icon.png`. |
| `scripts/verify-coexistence.py` | 1. Bump `ALL_IN_ONE_ZIP_NAME = "ValheimPartySuite-AllInOne-1.1.0.zip"` (and update module docstring).<br>2. In `verify_all_in_one_bundle(...)`, add a **mandatory distinct-icon assertion**: compute SHA-256 of `icon.png` inside `ValheimPartySuite-AllInOne-1.1.0.zip` and SHA-256 of `valheim-party-hub/packaging/icon.png` (and `icon.png` inside `ValheimPartyHub-1.1.0.zip`) and **FAIL Check 4 if they are equal**! Also assert `assets/icon-all-in-one.png` exists, is `256×256` PNG, and matches `AllInOne`'s `icon.png` SHA-256.<br>3. Keep all existing checks green: `31` unique hotkeys (`0` new `ConfigEntry<KeyCode>`), `ConnectPanel` `[Shift+F2]` pass-through, 4-quadrant `>= 8,192m` spatial isolation + `0`-arena PartyHub + 4/4 `Minimap.UpdateExplore` guards, 5 disjoint RPC prefixes (`PH_`, `TTT_`, `VF_`, `DR_`, `PHUB_` incl. `PHUB_PreflightPing`/`Report`), `4+0` ZDO prefixes (`0` ZDO writes in PartyHub), 4+1 pure-BCL `AppDomain` bus, 5 Thunderstore zips + 5-DLL staging + `AllInOne-1.1.0.zip` + `ValheimPartyNight-Profile.r2z` (`7/7` pinned packages matching Phase-3 versions + `4/4` balance JSONs). |
| `scripts/install-windows.ps1` | 1. Bump `$SuiteAllInOneReleaseUrl` from `ValheimPartySuite-AllInOne-1.0.1.zip` -> `ValheimPartySuite-AllInOne-1.1.0.zip` (and local temp filename inside `Install-SuiteAllInOneBundle`).<br>2. Bump `$UserAgent = "ValheimPartyMods-WindowsInstaller/1.3"`.<br>3. Keep non-destructive starter config generation aligned with PartyHub `v1.1.0`. |
| `Makefile` | Update header & `help` target versions: `Suite v1.1.0`, `ValheimPartyHub v1.1.0`, `ValheimPropHunt v1.7.0`, `ValheimTTT v3.6.0`, `ValheimFlood v1.2.0`, `ValheimDeathrun v1.2.0`, `dist/ValheimPartySuite-AllInOne-1.1.0.zip`. |
| `docker-compose.yml` | Update header comments to `Suite v1.1.0` and updated per-mod versions (`ValheimPartyHub v1.1.0`, `ValheimPropHunt v1.7.0`, `ValheimTTT v3.6.0`, `ValheimFlood v1.2.0`, `ValheimDeathrun v1.2.0`). |
| `README.md` | 1. Update all version badges/tables (`Suite v1.1.0`, `PartyHub v1.1.0`, `PropHunt v1.7.0`, `TTT v3.6.0`, `Flood v1.2.0`, `Deathrun v1.2.0`), download links (`ValheimPartySuite-AllInOne-1.1.0.zip`), and test counts (`>= 4,750` total tests + `tests/ValheimPartySuite.IntegrationTests`).<br>2. Add **Phase-3 Highlights** section covering: 36 total maps across 4 gamemodes (`>= 3` per submode), Valheim 1.0 animations + 42-sprite `TttIconAtlas` + 6 cohesive `256×256` crests, `RunicSpleef` / `HotPotato` / `RagnarokArmada`, `/party doctor` + comeback rules (`FinalLegDoubleCrowns`, `CrownLeaderBounty`) + HTML/MD Recaps, and the 5-mod cross-DLL fuzz harness.<br>3. Fix the stale `"clap"` mention in the PartyHub intro line (`cheer`, `flex`, `dance`, `clap` -> verified Valheim 1.0 emotes `cheer`, `flex`, `dance`, `bow` / `toast`).<br>4. Add `plans/MASTER_ROADMAP_PHASE3.md` and `plans/08`–`plans/11` to the Workspace Map. |

---

## 5. Final 6-Repo Release Matrix (`M1..M6`) & `12/12` Live CI Gate

### 5.1 Ordered Release Execution Sequence

Each submodule milestone (`M1..M5`) MUST complete its full **build -> test -> package -> commit -> tag -> push -> GitHub Release** cycle BEFORE advancing to `M6` (root `valheim-mods`), because `M6` pins the exact submodule commit SHAs, reads every submodule's `packaging/manifest.json` + Release DLLs into `ValheimPartySuite-AllInOne-1.1.0.zip` and `ValheimPartyNight-Profile.r2z`, and runs `tests/ValheimPartySuite.IntegrationTests` against all 5 compiled Release DLLs simultaneously.

| Milestone | Mod / Repo | GitHub Slug | Target Version & Tag | Pre-Tag Local Gate | Release Assets Verified |
|---|---|---|---|---|---|
| **M1** | `ValheimPropHunt` (`valheim-prop-hunt/`) | `NickHarder/valheim-prop-hunt` | **`v1.7.0`** | `dotnet build -c Release` (`0` errors, `0` warnings), `dotnet test -c Release` (`>= 443` tests PASS), `package-thunderstore.py --verify-versions`, `256×256` upgraded `icon.png` | `ValheimPropHunt-1.7.0.zip` + `.sha256` |
| **M2** | `ValheimTTT` (`valheim-ttt/`) | `NickHarder/valheim-ttt` | **`v3.6.0`** | `dotnet build -c Release` + ILRepack (`0` errors, `0` warnings), `dotnet test -c Release` (`>= 3,867` tests PASS, `0` unauthorized `zdo.Set(`), `scripts/package.sh`, `256×256` upgraded `icon.png` | `ValheimTTT-3.6.0.zip` + `.sha256` |
| **M3** | `ValheimFlood` (`valheim-flood/`) | `NickHarder/valheim-flood` | **`v1.2.0`** | `dotnet build -c Release` (`0` errors, `0` warnings), `dotnet test -c Release` (`>= 140` tests PASS, `0` `Queue<T>`), `package-thunderstore.py --verify-versions`, `256×256` upgraded `icon.png` | `ValheimFlood-1.2.0.zip` + `.sha256` |
| **M4** | `ValheimDeathrun` (`valheim-deathrun/`) | `NickHarder/valheim-deathrun` | **`v1.2.0`** | `dotnet build -c Release` (`0` errors, `0` warnings), `dotnet test -c Release` (`>= 140` tests PASS, `0` `Queue<T>`), `package-thunderstore.py --verify-versions`, `256×256` upgraded `icon.png` | `ValheimDeathrun-1.2.0.zip` + `.sha256` |
| **M5** | `ValheimPartyHub` (`valheim-party-hub/`) | `NickHarder/valheim-party-hub` | **`v1.1.0`** | `dotnet build -c Release` (`0` errors, `0` warnings), `dotnet test -c Release` (`>= 130` tests PASS, `0` ZDO writes, `0` `"clap"`), `package-thunderstore.py --verify-versions`, `256×256` upgraded `icon.png` | `ValheimPartyHub-1.1.0.zip` + `.sha256` |
| **M6** | Root `valheim-mods` (`/Users/nharder/Desktop/Games/valheim-mods`) | `NickHarder/valheim-mods` | **`v1.1.0`** | `./scripts/party-mods.sh build --mod all`, `./scripts/party-mods.sh test --mod all` (`>= 4,750` total tests incl. `ValheimPartySuite.IntegrationTests`), `./scripts/party-mods.sh package --mod all`, `./scripts/party-mods.sh bundle-party-pack`, `./scripts/party-mods.sh verify-coexistence` (`4/4` PASS + distinct `AllInOne` icon SHA-256), `./scripts/party-mods.sh publish-thunderstore --mod all --dry-run` | `ValheimPartySuite-AllInOne-1.1.0.zip` + `.sha256`, `ValheimPartyNight-Profile.r2z` + `.sha256`, plus all 5 mod zips + `.sha256` |

### 5.2 Per-Repo Version Parity Checklist (Required Before Every Tag)

Before creating tag `vX.Y.Z` in each mod repo (`M1..M5`), verify ALL 5 version touchpoints match `X.Y.Z` identically:
1. `Plugin.cs` / `*Constants.cs` (`PluginVersion = "X.Y.Z"` and `[BepInPlugin(..., "X.Y.Z")]`)
2. `src/<Mod>/<Mod>.csproj` (`<Version>X.Y.Z</Version>`, `<AssemblyVersion>`, `<FileVersion>` if set)
3. `packaging/manifest.json` (`"version_number": "X.Y.Z"`, UTF-8 without BOM, pinned `denikson-BepInExPack_Valheim-5.4.2360` & `ValheimModding-Jotunn-2.30.3`)
4. `packaging/thunderstore.toml` (`versionNumber = "X.Y.Z"`)
5. `CHANGELOG.md` (new `## [X.Y.Z]` release notes section at top) and `README.md`

### 5.3 Exact `M6` Final Verification & `12/12` Live GitHub Actions CI Gate

Execute the following commands in order at the conclusion of `M6`:

```bash
# 1. Generate & verify all 6 cohesive 4x-SSAA 256x256 PNG crests
python3 scripts/generate-suite-icons.py
python3 -m py_compile scripts/generate-suite-icons.py scripts/build-party-bundle.py scripts/verify-coexistence.py
bash -n scripts/*.sh

# 2. Restore new integration harness (first time), then build + run FULL >= 4,750-test suite
dotnet restore tests/ValheimPartySuite.IntegrationTests/ValheimPartySuite.IntegrationTests.csproj
./scripts/party-mods.sh build --mod all
./scripts/party-mods.sh test --mod all

# 3. Package all 5 Thunderstore zips, build both 1.1.0 Friend Bundles, and audit 5-mod coexistence
./scripts/party-mods.sh package --mod all
./scripts/party-mods.sh bundle-party-pack
./scripts/party-mods.sh verify-coexistence
./scripts/party-mods.sh stage-server /tmp/party-server-v110 --mod all --force
./scripts/party-mods.sh publish-thunderstore --mod all --dry-run

# 4. Commit submodule pointers + root Phase-3 changes, tag v1.1.0, and push
git add valheim-prop-hunt valheim-ttt valheim-flood valheim-deathrun valheim-party-hub \
        assets/icon-all-in-one.png tests/ValheimPartySuite.IntegrationTests \
        scripts/ .github/ Makefile docker-compose.yml README.md plans/
git commit -m "Release Valheim 1.0 Party Suite v1.1.0 (Phase 3: 36 maps, animations/icons, bonus submodes, Party Doctor & 5-DLL fuzz harness)"
git tag -a v1.1.0 -m "Valheim 1.0 Party Gamemodes Suite v1.1.0"
git push origin main --follow-tags
```

#### Mandatory `12/12` Live GitHub Actions Verification Gate

After pushing all 6 repos and tags, poll GitHub Actions via `gh run list` across **all 6 repositories** and confirm **both `CI` (branch `main`) AND `Release` (tag `v*`) workflows finish with `conclusion: success` (`12/12` green `✓`)**:

| # | Repository | Branch `CI` Workflow (`main`) | Tag `Release` Workflow | Expected Release Tag |
|---|---|---|---|---|
| 1 | `NickHarder/valheim-prop-hunt` | `CI` (`✓ success`) | `Release` (`✓ success`) | `v1.7.0` |
| 2 | `NickHarder/valheim-ttt` | `CI` (`✓ success`) | `Release` (`✓ success`) | `v3.6.0` |
| 3 | `NickHarder/valheim-flood` | `CI` (`✓ success`) | `Release` (`✓ success`) | `v1.2.0` |
| 4 | `NickHarder/valheim-deathrun` | `CI` (`✓ success`) | `Release` (`✓ success`) | `v1.2.0` |
| 5 | `NickHarder/valheim-party-hub` | `CI` (`✓ success`) | `Release` (`✓ success`) | `v1.1.0` |
| 6 | `NickHarder/valheim-mods` | `Valheim Party Mods CI` (`✓ success`) | `Release Valheim Party Suite` (`✓ success`) | `v1.1.0` |

```bash
# Quick 12/12 live status check across all 6 repositories:
for repo in \
  NickHarder/valheim-prop-hunt \
  NickHarder/valheim-ttt \
  NickHarder/valheim-flood \
  NickHarder/valheim-deathrun \
  NickHarder/valheim-party-hub \
  NickHarder/valheim-mods; do
  echo "=== ${repo} ==="
  gh run list -R "${repo}" --limit 4
done
```

> **Failure Remediation Rule:** If ANY of the 12 workflow runs fails, inspect the exact failing log with `gh run view <id> -R <repo> --log-failed`, fix the root cause cleanly, re-run local build/tests/coexistence, push the fix (and move/bump patch tag only if the release workflow itself failed), and re-verify until **`12/12` runs are green `✓`**. Only then mark `.overnight-goal-state.md` -> `OVERALL_STATUS: COMPLETE`, check off `M6` in `plans/MASTER_ROADMAP_PHASE3.md`, and terminate the overnight quota watchdog daemon task cleanly via `manage_task`.

---

## 6. Subagent Fan-Out Ownership Plan for Track 4 Execution

To maximize overnight throughput with zero file collisions (per `AGENTS.md` Section 1):

- **During `M1` (`ValheimPropHunt v1.7.0`):** Dedicated test subagent owns `valheim-prop-hunt/tests/ValheimPropHunt.Tests/{ArenaBlueprintValidationTests,PropHuntIconAtlasTests,HookCheckTests}.cs`.
- **During `M2` (`ValheimTTT v3.6.0`):** Dedicated test subagent owns `valheim-ttt/tests/ValheimTTT.Tests/{MultiMapIntegrityTests,TttIconAtlasTests,HookCheckTests}.cs`.
- **During `M3` (`ValheimFlood v1.2.0`):** Parallel test subagents own:
  - Worker A: `RaftStructuralGraphFuzzTests.cs`, `FloodEconomyPropertyTests.cs`, `RagnarokArmadaTests.cs`
  - Worker B: `BasinBlueprintValidationTests.cs`, `FloodRpcDecodeFuzzTests.cs`, `HookCheckTests.cs`
- **During `M4` (`ValheimDeathrun v1.2.0`):** Parallel test subagents own:
  - Worker A: `CourseAndTrapIntegrityTests.cs`, `DerbyGridAndCarvedLayoutTests.cs`, `HookCheckTests.cs`
  - Worker B: `RunicSpleefAndBotFuzzTests.cs`, `HotPotatoSimulationTests.cs`, `DeathrunRpcDecodeFuzzTests.cs`
- **During `M5` (`ValheimPartyHub v1.1.0`):** Parallel test subagents own:
  - Worker A: `PartyDoctorAnalyzerTests.cs`, `VikingCrownLedgerComebackTests.cs`
  - Worker B: `PartyVoteGeneratorExhaustiveTests.cs`, `PartyNightRecapExporterTests.cs`, `CecilApiAuditTests.cs`
- **During `M6` (Root `valheim-mods v1.1.0`):** Parallel workers own:
  - Worker A: `tests/ValheimPartySuite.IntegrationTests/**` (`.csproj`, `Harness/*`, `PartyNightMarathonFuzzTests.cs`, `CrossModBusContractTests.cs`, `CrossDllCecilSuiteAuditTests.cs`)
  - Worker B: `scripts/build-party-bundle.py`, `scripts/verify-coexistence.py`, `scripts/party-mods.sh`
  - Worker C: `.github/workflows/{ci,release}.yml`, `scripts/install-windows.ps1`, `Makefile`, `docker-compose.yml`, `README.md`
  - Coordinator: Runs `scripts/generate-suite-icons.py`, builds, tests (`>= 4,750`), packages, bundles, verifies coexistence (`4/4`), commits, tags, pushes, and verifies `12/12` live GitHub Actions runs.
