# Phase-3 Companion Specification — Track 1: Map & Biome Expansion Pack

> **Parent Roadmap:** [`plans/MASTER_ROADMAP_PHASE3.md`](./MASTER_ROADMAP_PHASE3.md)  
> **Workspace Root:** `/Users/nharder/Desktop/Games/valheim-mods`  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Total Content Expansion:** **+14 brand-new built-in maps, courses, and Sky Basins** (`22 -> 36` total across the suite), guaranteeing **`>= 3` distinct arenas for every single playable submode** in `ValheimPartyHub`'s 3-Card Bifrost Intermission Vote.

---

## 1. Milestone Alignment & Suite Content Matrix

Track 1 executes across **Milestones M1–M5** as part of each mod's Phase-3 minor release. Every version bump below MUST stay synchronized across `.csproj`, `Plugin.cs` / constants, `packaging/manifest.json`, `packaging/thunderstore.toml`, and `CHANGELOG.md`.

| Milestone | Mod | Version Bump | Existing Maps | New Maps Added | Phase-3 Total | Submode Map Coverage (`>= 3` Vote Guarantee) |
|---|---|---|---|---|---|---|
| **M1** | `ValheimPropHunt` | `v1.6.1 -> v1.7.0` | 8 | **+1** (`DeepNorthMeadhall`) | **9** | All 12 PropHunt modes share 9 arenas (`>= 3`) |
| **M2** | `ValheimTTT` | `v3.5.2 -> v3.6.0` | 6 | **+2** (`DeepNorthBastion`, `SunkenCatacombs`) | **8** | All 6 TTT modes share 8 arenas (`>= 3`) |
| **M3** | `ValheimFlood` | `v1.1.2 -> v1.2.0` | 3 | **+3** (`DeepNorthIceFjord`, `SunkenSwampCrypts`, `PlainsFulingLagoon`) | **6** | `ClassicFlood`, `TeamFlood`, `RagnarokArmada` share 6 Sky Basins (`>= 3`); `DrakkarWars` uses ship-class arena tokens (`Drakkar`, `Karve`, `Longship` / storm variant) |
| **M4** | `ValheimDeathrun` | `v1.1.2 -> v1.2.0` | 5 | **+8** (`+2` Gauntlet, `+3` Siege, `+3` Derby/Spleef/HotPotato) | **13** | `LokisGauntlet` (**5**), `DraugrSiege` (**4**), `KnockbackDerby` / `RunicSpleef` / `HotPotato` (**4**) — every submode `>= 4` |
| **M5** | `ValheimPartyHub` | `v1.0.2 -> v1.1.0` | — | `PartyVoteGenerator` pool & filter upgrade | **36** indexed | 3 distinct, non-repeating arena cards guaranteed for every submode |

### Subagent Ownership Rule (Autonomous Overnight Execution)
- Fan out parallel `self` subagents (`invoke_subagent`) to author independent `.blueprint` + `.traps.json` / `.entities.json` map pairs with **strict non-overlapping file ownership**.
- Keep shared registry files (`SkyArenaManager.cs`, `BlueprintArenaLoader.cs`, `FloodBasinManager.cs`, `DeathrunCourseManager.cs`, `PartyPlaylistEngine.cs`), `.csproj` manifests, and final `dotnet build` / `dotnet test` execution in the Coordinator.

---

## 2. Prefab Case-Sensitivity Hardening (Execute FIRST in M3 & M4)

### 2.1 Root Cause
Valheim 1.0's `ZNetScene.GetPrefab(string name)` computes `name.GetStableHashCode()`, which is **strictly case-sensitive**. Several existing blueprints and procedural spawners in `ValheimFlood` and `ValheimDeathrun` reference lowercase `grausten_*` or underscored `wood_wall` tokens, which resolve to `null` in Valheim 1.0 unless aliased before calling `ZNetScene.instance.GetPrefab(...)`.

### 2.2 Required Alias Table (Apply in Both `ValheimFlood` and `ValheimDeathrun`)

| Blueprint / Legacy Token | Canonical Valheim 1.0 Prefab ID | Fallback Chain (if primary unavailable) |
|---|---|---|
| `"grausten_floor_2x2"` | `"Piece_grausten_floor_2x2"` | `"stone_floor_2x2"` -> `"stone_floor"` -> `"wood_floor"` |
| `"grausten_wall_2x2"` | `"Piece_grausten_wall_2x2"` | `"stone_wall_4x2"` -> `"stone_wall_2x1"` |
| `"grausten_pillar_medium"` | `"Piece_grausten_pillarbase_medium"` | `"Piece_grausten_pillar_medium"` -> `"stone_pillar"` |
| `"wood_wall"` | `"woodwall"` | `"wood_wall_half"` -> `"stone_wall_2x1"` |

### 2.3 Exact Code Locations to Harden
1. **`ValheimFlood` (`M3` — Step 1):**
   - File: `valheim-flood/src/ValheimFlood/Arena/FloodBasinManager.cs` -> `ResolveStaticPrefab(string prefabName)`
   - Normalize incoming `prefabName` via `NormalizePrefabAlias(string)` **before** `ZNetScene.instance.GetPrefab(...)`, preserving the existing fallbacks for `wood_pillar` -> `wood_pole2` / `wood_pole`, `stone_floor` -> `stone_floor_2x2`, and `blackmarble_floor` -> `blackmarble_floor_large` / `blackmarble_2x2x1`.
   - Also allow both the legacy alias tokens AND the canonical Valheim 1.0 IDs in `BasinBlueprintParser.AllowedStaticPrefabs` so both legacy blueprints (`AshlandsCaldera.blueprint`) and newly authored blueprints validate cleanly.
2. **`ValheimDeathrun` (`M4` — Step 1):**
   - File: `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseManager.cs`
   - Introduce `internal static string ResolvePrefabAlias(string prefabName)` and `private static GameObject ResolveCoursePrefab(string prefabName)` and route ALL prefab lookups through it:
     - `SpawnCoursePieceServer(...)` (fixes `grausten_floor_2x2`, `grausten_wall_2x2`, `grausten_pillar_medium`, `wood_wall`, and Finale `CatapultBasketDuel` / `AsksvinSkyJoust` pads)
     - `SpawnDerbyGridLocalDeterministic(...)` (resolves `"Piece_grausten_floor_2x2"` for Ashstone tiles and `"piece_icecube"` / `"stone_floor_2x2"` / `"stone_floor"` for Ice tiles)
     - `SpawnSingleDerbyTileLocal(...)` (same alias-aware resolution)
     - `SpawnVisualOnlyPrefab(...)` (alias-aware lookup)
   - Also route `SiegeNailBudgetTracker` barricade spawning (`"wood_wall"` -> `"woodwall"`) through `ResolveCoursePrefab` in `DeathrunStateMachine` / barricade spawn helper so Siege Plank Walls never fail `GetPrefab("wood_wall")`.
   - Add unit tests in `ValheimFlood.Tests` and `ValheimDeathrun.Tests` asserting `ResolvePrefabAlias` maps all 4 legacy strings to their exact case-sensitive Valheim 1.0 prefab IDs.

### 2.4 Top 8 Verified Valheim 1.0 Prefab & ZDO Pitfalls (Non-Negotiable Reference)

Every map author and subagent MUST obey these 8 rules:

1. **`Piece_grausten_*` Uses a Capital `P`:** Valheim 1.0 Ashlands Grausten architectural pieces are prefixed `Piece_grausten_` (e.g., `Piece_grausten_floor_2x2`, `Piece_grausten_floor_4x4`, `Piece_grausten_wall_2x2`, `Piece_grausten_pillarbase_medium`). Lowercase `grausten_*` fails `ZNetScene.GetPrefab` unless translated through the alias table above.
2. **`woodwall` Has NO Underscore (Never `wood_wall`):** Valheim's standard 2×2 timber wall prefab is `woodwall`. `wood_wall` does NOT exist in `ZNetScene` and is explicitly banned in `ValheimPropHunt`'s `ArenaBlueprintValidationTests`.
3. **`stone_floor_2x2` vs `stone_floor`:** The canonical 2×2 stone floor tile is `stone_floor_2x2`. Always prefer `stone_floor_2x2` in new blueprints and keep `stone_floor` -> `stone_floor_2x2` fallback in runtime spawners.
4. **No `blackmarble_wall_*` Prefabs Exist:** Never emit `blackmarble_wall_4x2` or `blackmarble_wall_2x2`. Use verified Mistlands masonry prefabs: `blackmarble_2x2x2`, `blackmarble_2x2x1`, `blackmarble_2x1x1`, `blackmarble_1x1`, `blackmarble_tile_wall_2x4`, `blackmarble_tile_wall_1x2`, `blackmarble_column_2`, `blackmarble_arch`, `blackmarble_floor`, `blackmarble_floor_large`, `blackmarble_stair`.
5. **`darkwood_roof` vs `darkwood_roof_45` (No `_26` Suffix):** Valid Tar/Darkwood roofs are `darkwood_roof`, `darkwood_roof_45`, `darkwood_roof_top`, `darkwood_roof_top_45`, and corner variants (`darkwood_roof_ocorner`, `darkwood_roof_icorner`, `*_45`). `darkwood_roof_26` and `darkwood_roof_top_26` do NOT exist and are explicitly banned.
6. **ValheimTTT Strict Ban on `piece_dvergr_lantern` and `piece_brazierfloor01`:** Both are rejected by `BlueprintArenaLoader.DisallowedLegacyPrefabs` and `MultiMapIntegrityTests.DisallowedSmokyOrInvalidPrefabs` (smoky indoor suffocation hazard / invalid variant). In TTT arenas, use ONLY `piece_dvergr_wall_lantern`, `hearth`, `piece_walltorch`, `piece_brazierceiling01`, `piece_groundtorch_blue`, `piece_groundtorch_green`, or `piece_groundtorch_wood`.
7. **Verified Valheim 1.0 Creature & Vessel Prefab IDs:** Never invent display-name IDs (`Oozer`, `Fuling`, `FrostTroll`, `Drakkar`). Use ONLY verified `ZNetScene` IDs:
   - Creatures: `BlobElite`, `Goblin`, `TrollFrost`, `JotunWitch`, `JotunWarrior`, `Moose`, `Draugr`, `Draugr_Elite`, `Skeleton`, `Charred_Melee`, `Charred_Archer`, `Gjall`, `FallenValkyrie`, `Serpent`, `BonemawSerpent`, `Asksvin`.
   - Ships: `VikingShip_Ashlands` (Drakkar), `VikingShip` (Longship), `Karve`, `Raft`.
8. **Ephemeral Lifecycle (`zdo.Persistent = false`) & Safe Dismount Before `DestroyZDO`:** Every arena/basin/course piece, barricade, mount, ship, and wave mob MUST stamp `zdo.Persistent = false` immediately after spawn. Before calling `ZDOMan.instance.DestroyZDO(zdo)` during teardown or round reset:
   - Force-dismount any attached/seated players from ships, chairs, catapults, or `Asksvin` mounts (`player.AttachStop()` / `Ship` control release),
   - Claim ownership (`if (!zdo.IsOwner()) zdo.SetOwner(ZDOMan.GetSessionID());`), and
   - NEVER destroy any ZDO whose prefab hash equals `"Player".GetStableHashCode()` or matches an active `Player.GetZDOID()` / `peer.m_characterID`.

---

## 3. Per-Mod Map & Schema Specifications

---

### 3.1 `ValheimPropHunt` (`M1`: `v1.6.1 -> v1.7.0`, +1 Arena -> 9 Total)

#### Packaging & Embedding
- Directory: `valheim-prop-hunt/src/ValheimPropHunt/Arena/DefaultArenas/`
- `.csproj`: Already uses wildcard `<EmbeddedResource Include="Arena/DefaultArenas/*.blueprint" />` — adding `DeepNorthMeadhall.blueprint` embeds it automatically as `ValheimPropHunt.Arena.DefaultArenas.DeepNorthMeadhall.blueprint`.

#### New Arena Specification: `DeepNorthMeadhall.blueprint`
- **Theme:** `24m × 24m` Valheim 1.0 Deep North frost-swept Jarl's Meadhall & glacial courtyard (`X in [-11, 11]`, `Z in [-11, 11]` step `2.0`, perimeter walls at `minX = -12.0`, `maxX = +12.0`, `minZ = -12.0`, `maxZ = +12.0`).
- **Palette (100% Verified in `PropCatalog` + `Valheim10VerifiedPrefabs`):**
  - Ground floor (`Y = 0`): `stone_floor_2x2` (`12 × 12 = 144` tiles) with central great-hall timber dais (`wood_floor` tiles replacing central `stone_floor_2x2` — never overlapping!) and `iron_grate` frost-drain trenches.
  - Perimeter walls (`Y = 1, 3, 5, 7` for `2.0m`-tall `stone_wall_4x2` / `woodwall` / `blackmarble_2x2x2`): Continuous gap-free `0.0m -> 8.0m` frost-citadel rampart on all 4 sides (`stone_wall_4x2` lower courses + `woodwall` upper timber gallery courses + `stone_pillar` corners). **NEVER** use `wood_wall`.
  - Elevated Loft Balcony (`Y = 2.0` or `Y = 3.0`, strictly `<= 5.0m` anywhere within `3.0m` of perimeter walls so `8.0 - maxElevatedPieceWithin3m >= 2.8m`): North Jarl's High-Seat mezzanine (`wood_floor` tiles at `Y = 2.0`, `Z in [5, 7]`, `X in [-5, 5]`) connected to ground level via **twin valid staircase chains** (`wood_stair` at `Y = 0.0` -> `Y = 1.0`, landing within `2.6m` XZ of the `Y = 2.0` floor cluster, step rise `1.0m <= 1.1m`).
  - Overhead Nordic Roof Ribbing (`CeilingRoofPrefabs`): `darkwood_roof` / `darkwood_roof_45` / `darkwood_roof_top_45` rafters (`>= 4.0m` clearance above walkways; excluded from anti-escape wall check).
  - Biome Atmosphere & Frost Accents: Keep all prefabs strictly inside `PropCatalog.AllowedStructuralPrefabs` + `Valheim10VerifiedPrefabs` (and if adding `piece_icecube` or `piece_groundtorch_blue` as structural ice-sculpted hearth pillars/torches, register both in `PropCatalog.AllowedStructuralPrefabs` AND `ArenaBlueprintValidationTests.Valheim10VerifiedPrefabs` simultaneously so the static audit remains 100% green).
- **Mandatory Snap Points (`#SnapPoints`):**
  - `HiderSpawn`: `0;0.2;8;0;1;0;0;HiderSpawn` (supported by floor at `Y = 0` within `1.5m` XZ)
  - `SeekerSpawn`: `0;0.2;-9;0;0;0;1;SeekerSpawn` (facing `+Z`, distance `17.0m >= 12.0m` from `HiderSpawn`)
  - **Seeker Exit Corridor:** Keep `(X = 0, Z in [-8.5, -6.5], Y in [0.5, 1.95])` completely free of walls, furniture, and any `stone_arch` / `blackmarble_arch` with `Y < 2.5m` within `1.5m` XZ.
- **All 8 `ArenaBlueprintValidationTests` Invariants (Zero-Tolerance):**
  1. `>= 180` total pieces (`~480–540` target matching `AshlandsCitadel.blueprint`), 100% verified in `PropCatalog` & `Valheim10VerifiedPrefabs`.
  2. `HiderSpawn` & `SeekerSpawn` present, floor-supported `<= 1.5m` XZ, separated by `>= 12.0m` XZ.
  3. **`>= 16` distinct `ChanceGroup` IDs** (target `18` groups: e.g., `dn_hearth_1`, `dn_feast_2`, ..., `dn_loft_18` with `2–3` alternate props per group using PlanBuild semicolon `ChanceGroup` metadata).
  4. **Prop Tier Diversity:** `>= 5` distinct Small props (e.g., `piece_chair`, `piece_chair02`, `piece_chest_wood`, `piece_chest_barrel`, `piece_groundtorch_wood`, `piece_brazierfloor01`), `>= 5` distinct Medium props (e.g., `piece_table`, `piece_table_round`, `piece_bench01`, `piece_logbench01`, `fermenter`, `wood_stack`, `stone_pile`), `>= 4` distinct Large props (e.g., `piece_table_oak`, `hearth`, `piece_bed02`, `piece_bathtub`, `piece_oven`, `forge`).
  5. **Gap-Free `8.0m` Perimeter Walls (`Y = 0.25..7.75` step `0.5m`)** + **Anti-Escape Clearance `>= 2.8m`** (`perimeterWallTopY (8.0) - maxElevatedPieceWithin3m >= 2.8m`, so keep every interior non-roof piece within `3.0m` of perimeter walls at `Y <= 5.0m`).
  6. **Connected Stair Chains** for every elevated floor cluster (`Y >= 1.5m`): base stair at `Y <= 0.2m`, each consecutive stair rises `0.5..1.1m` within `2.6m` XZ, top stair `Y + 1.0m` within `±0.25m` of `targetFloorY` and `<= 2.6m` XZ of cluster.
  7. **Zero Co-Located Non-Floor Structural Overlaps:** No two non-floor structural pieces within `Distance3D < 0.1m`.
  8. **Clear `2.5m` Seeker Exit Corridor:** Unobstructed forward ray `0.5..2.5m` at `Y = 0.5..1.95m`.

#### Code & Test Updates (`ValheimPropHunt`)
- `valheim-prop-hunt/src/ValheimPropHunt/Arena/SkyArenaManager.cs`: Add `"DeepNorthMeadhall"` to `BuiltInArenaNames` (9 total) and optionally bind `"DeepNorthMeadhall"` to crisp `"Snow"` / `"DeepNorthSnow"` clear-visibility ambiance when arena weather is `Default`.
- `valheim-prop-hunt/tests/ValheimPropHunt.Tests/ArenaBlueprintValidationTests.cs`:
  - Add `"DeepNorthMeadhall.blueprint"` to `BuiltInArenaFiles` (9 total) and `[InlineData("DeepNorthMeadhall.blueprint")]` on `BuiltInArenaBlueprint_PassesAllGeometryPrefabDiversityAndAntiEscapeInvariants`.
  - Update `CompiledModAssembly_EmbedsAllEightDefaultArenaBlueprints` -> `Assert.Equal(9, BuiltInArenaFiles.Length)`.

---

### 3.2 `ValheimTTT` (`M2`: `v3.5.2 -> v3.6.0`, +2 Arenas -> 8 Total)

#### Packaging & Embedding (EXPLICIT `.csproj` Entries!)
- Directory: `valheim-ttt/src/ValheimTTT/Arena/DefaultArenas/`
- **`ValheimTTT.csproj` does NOT use wildcards!** You MUST add **4 explicit `<EmbeddedResource>` entries**:
  ```xml
  <EmbeddedResource Include="Arena/DefaultArenas/DeepNorthBastion.blueprint" />
  <EmbeddedResource Include="Arena/DefaultArenas/DeepNorthBastion.entities.json" />
  <EmbeddedResource Include="Arena/DefaultArenas/SunkenCatacombs.blueprint" />
  <EmbeddedResource Include="Arena/DefaultArenas/SunkenCatacombs.entities.json" />
  ```

#### Universal `ValheimTTT` Arena Invariants (`BlueprintArenaLoader.ValidateArenaDefinition` + `MultiMapIntegrityTests`)
Every new TTT `.blueprint` + `.entities.json` pair MUST pass ALL of the following with **0 errors**:
1. **Footprint:** `spanX = maxX - minX >= 64.0m` AND `spanZ = maxZ - minZ >= 54.0m` (target `72m × 60m` so spatial voice separates wings by `>= 30m`).
2. **Enterable Architecture:** `>= 1` door (`wood_door`, `iron_gate`, `darkwood_gate`) AND `>= 1` roof (`wood_roof`, `wood_roof_45`, `wood_roof_top`, `wood_roof_top_45`, `darkwood_roof_45`).
3. **Strict Smoky/Invalid Prefab Ban:** **ZERO** occurrences of `piece_dvergr_lantern` or `piece_brazierfloor01`. Use ONLY safe verified lighting: `piece_dvergr_wall_lantern`, `hearth`, `piece_walltorch`, `piece_brazierceiling01`, `piece_groundtorch_blue`, `piece_groundtorch_green`.
4. **Player Spawns (`info_player_deathmatch`):**
   - Count `>= 18` (target `20` spawns distributed across ground floor and upper wings).
   - Pairwise 3D spacing **`>= 3.0m`** (note: `BlueprintArenaLoader.ValidateArenaDefinition` enforces `3.0m`, stricter than `MultiMapIntegrityTests`'s `2.5m`).
   - Every spawn sits on solid **non-trapdoor** floor (`0 <= spawn.Y - floor.PosY <= 1.5m`, within `FloorHalfExtents`).
   - Every spawn has **`>= 1.2m` horizontal clearance** from `FurnitureObstaclePrefabs` (`piece_table`, `piece_bench01`, `piece_dvergr_pole`) within `dy in [-0.5, 1.5]`.
5. **Stairwell Headroom:** Every `wood_stair` MUST NOT have any floor tile from `FloorHalfExtents` at `floor.PosY == stair.PosY + 2.0f (±0.25m)` within `|dx| < 0.9m && |dz| < 0.9m`.
6. **Loot Markers:**
   - `>= 20` `ttt_random_weapon` markers (`weight > 0`) on solid non-trapdoor floor.
   - `>= 16` `ttt_random_ammo` markers (`weight > 0`) on solid non-trapdoor floor.
7. **Traitor Tester (`ttt_traitor_check`):**
   - `>= 1` tester entry with non-empty `id` on solid non-trapdoor floor.
   - Blueprint column 10 (`AdditionalInfo`) MUST contain at least one piece tagged `tester_gate` (e.g., `iron_gate` or `darkwood_gate`) AND at least one piece tagged `tester_lantern` (use `piece_dvergr_wall_lantern` — NEVER `piece_dvergr_lantern`!).
8. **Traitor Buttons (`ttt_traitor_button`):**
   - `>= 4` buttons with unique positive `buttonId`s.
   - At least 1 `TrapdoorDrop` button whose `targetTag` matches `>= 2` floor pieces in `FloorHalfExtents` tagged `trapdoor_*` in column 10, AND every matched trapdoor piece MUST be strictly **over void** (zero floor pieces at `other.PosY < tp.PosY - 0.1f` within `|dx| <= 1.0m && |dz| <= 1.0m`).
   - At least 1 `SabotageTester` button whose `targetTag` matches an exact `ttt_traitor_check.id`.

#### Arena 1 Specification: `DeepNorthBastion` (`.blueprint` + `.entities.json`)
- **Theme:** `72m × 60m` (`X in [-36, +36]`, `Z in [-30, +30]`) Valheim 1.0 Deep North frost citadel suspended over an abyssal crevasse.
- **Architectural Zones:**
  - **Central Frozen Courtyard & Twin Great Hearths (`X in [-12, 12], Z in [-10, 10]`):** `stone_floor_2x2` plaza warmed by twin `hearth` firepits, flanked by `piece_icecube` glacial battlements and `piece_groundtorch_blue` braziers.
  - **North Keep & Upper Frost Ramparts (`Z in [12, 30]`, `Y = 0` & `Y = 4`):** `stone_wall_4x2`, `darkwood_roof_45` gabled roof, `darkwood_gate` main entry, two open-headroom `wood_stair` ascents to the `Y = 4.0` rampart gallery.
  - **South Glacial Bridge Over Void (`X in [-4, 4], Z in [-24, -14]`, `Y = 0`):** Narrow bridge spanning an open void chasm (`Z in [-22, -16]` has NO floor underneath); center `4` tiles (`stone_floor_2x2`) tagged `trapdoor_frost_bridge` for `TrapdoorDrop`.
  - **West Dvergr Frost-Lantern Tester Chamber (`X in [-34, -20], Z in [-8, 8]`):** Containment room gated by `iron_gate` tagged `tester_gate` with twin `piece_dvergr_wall_lantern`s tagged `tester_lantern`, matching tester `id: "tester_frost_citadel"`.
  - **East Armory & Watchtower (`X in [20, 34], Z in [-12, 12]`):** `wood_door` flank routes, cover pillars (`stone_pillar`), high-ground sniper balcony (`Y = 4.0`).
- **4 Traitor Buttons (`ttt_traitor_button`):**
  1. `buttonId: 1`, `action: "TrapdoorDrop"`, `targetTag: "trapdoor_frost_bridge"` (drops the over-void South Glacial Bridge).
  2. `buttonId: 2`, `action: "SabotageTester"`, `targetTag: "tester_frost_citadel"` (rigged frost tester).
  3. `buttonId: 3`, `action: "FireBurst"`, `targetTag: "trap_hearth_surge"` (tagged `hearth` / `stone_floor_2x2` in central courtyard).
  4. `buttonId: 4`, `action: "LockdownDoors"`, `targetTag: "trap_armory_gate"` (tagged `iron_gate` / `darkwood_gate` in East Armory).
- **Entity Counts:** `20` `info_player_deathmatch`, `22` `ttt_random_weapon`, `18` `ttt_random_ammo`, `1` `ttt_traitor_check`, `4` `ttt_traitor_button`.

#### Arena 2 Specification: `SunkenCatacombs` (`.blueprint` + `.entities.json`)
- **Theme:** `72m × 60m` (`X in [-36, +36]`, `Z in [-30, +30]`) multi-wing Swamp Sunken Crypt fortress with flooded chasm walkways, iron-grate gas chambers, and a warm central Meadhall sanctuary.
- **Architectural Zones:**
  - **Central Sanctuary Meadhall (`X in [-10, 10], Z in [-10, 10]`):** Timber & stone safe-feeling hub (`stone_floor_2x2` + `wood_floor`), central `hearth`, `wood_roof_45` / `darkwood_roof_45` pitched hall roof, `piece_brazierceiling01` chandeliers, `wood_door` side exits.
  - **East & West Iron-Grate Poison Chambers (`X in [-34, -18]` and `[18, 34]`):** `iron_gate` portals, `iron_grate` floor vents (tagged `trap_poison_west` and `trap_poison_east`), `piece_groundtorch_green` and `piece_walltorch` crypt sconces, `stone_wall_4x2` crypt corridors.
  - **North Chasm Crypt Bridge (`X in [-4, 4], Z in [14, 24]`, `Y = 0`):** Over-void `iron_grate` / `stone_floor_2x2` catwalk with `4` tiles tagged `trapdoor_crypt_chasm` for `TrapdoorDrop` (strictly zero floor beneath!).
  - **South Crypt Traitor Tester (`X in [-8, 8], Z in [-28, -18]`):** Iron-gated alcove (`iron_gate` tagged `tester_gate`, `piece_dvergr_wall_lantern` tagged `tester_lantern`, tester `id: "tester_sunken_crypt"`).
  - **Upper Catacomb Catwalks (`Y = 4.0`):** Open-headroom `wood_stair` flights connecting North and South wings along `X = ±16`.
- **4 Traitor Buttons (`ttt_traitor_button`):**
  1. `buttonId: 1`, `action: "TrapdoorDrop"`, `targetTag: "trapdoor_crypt_chasm"` (drops North Chasm Crypt Bridge into void).
  2. `buttonId: 2`, `action: "SabotageTester"`, `targetTag: "tester_sunken_crypt"`.
  3. `buttonId: 3`, `action: "PoisonVentBurst"`, `targetTag: "trap_poison_west"` (floods West `iron_grate` chamber with Swamp miasma).
  4. `buttonId: 4`, `action: "PoisonVentBurst"`, `targetTag: "trap_poison_east"` (floods East `iron_grate` chamber with Swamp miasma).
- **Entity Counts:** `20` `info_player_deathmatch`, `22` `ttt_random_weapon`, `18` `ttt_random_ammo`, `1` `ttt_traitor_check`, `4` `ttt_traitor_button`.

#### Code & Test Updates (`ValheimTTT`)
- `valheim-ttt/src/ValheimTTT/ValheimTTT.csproj`: Add the 4 explicit `<EmbeddedResource>` lines.
- `valheim-ttt/src/ValheimTTT/Arena/BlueprintArenaLoader.cs`:
  - Add `"DeepNorthBastion"` and `"SunkenCatacombs"` to `BuiltInArenaNames` (8 total).
  - Expand `FloorHalfExtents` to match `MultiMapIntegrityTests` + Deep North: add `"blackmarble_floor_large"` `(2.05f, 2.05f)`, `"grausten_floor_2x2"` `(1.05f, 1.05f)`, `"Piece_grausten_floor_2x2"` `(1.05f, 1.05f)`, `"grausten_floor_4x4"` `(2.05f, 2.05f)`, `"Piece_grausten_floor_4x4"` `(2.05f, 2.05f)`, `"ashwood_floor"` `(1.05f, 1.05f)`, `"piece_icecube"` `(1.05f, 1.05f)`.
- `valheim-ttt/src/ValheimTTT/Server/MapRotationAndVoteManager.cs`: Add `"DeepNorthBastion"` and `"SunkenCatacombs"` to `DefaultBuiltInArenas` (8 total).
- `valheim-ttt/src/ValheimTTT/UI/TttHostMenuModal.cs`: Add `["DeepNorthBastion"] = "Deep North Bastion"` and `["SunkenCatacombs"] = "Sunken Catacombs"` to `BuiltInArenaDisplayNames`.
- `valheim-ttt/tests/ValheimTTT.Tests/MultiMapIntegrityTests.cs`:
  - Update `BuiltInArenaNames_ContainsAllSixExpectedMaps` -> `Assert.Equal(8, BlueprintArenaLoader.BuiltInArenaNames.Length)` + `Assert.Contains` for `"DeepNorthBastion"` and `"SunkenCatacombs"`.
  - Update `AllSixBuiltInArenas_PassValidateArenaDefinitionWithZeroErrors` array to all 8 arenas.
  - Sync `SolidFloorHalfExtents` with `BlueprintArenaLoader.FloorHalfExtents` (including `"piece_icecube"` and `"Piece_grausten_floor_2x2"`).

---

### 3.3 `ValheimFlood` (`M3`: `v1.1.2 -> v1.2.0`, +3 Sky Basins -> 6 Total)

#### Packaging & Embedding (EXPLICIT `.csproj` Entries!)
- Directory: `valheim-flood/src/ValheimFlood/Arena/DefaultArenas/`
- **`ValheimFlood.csproj` does NOT use wildcards!** You MUST add **3 explicit `<EmbeddedResource>` entries**:
  ```xml
  <EmbeddedResource Include="Arena/DefaultArenas/DeepNorthIceFjord.blueprint" />
  <EmbeddedResource Include="Arena/DefaultArenas/SunkenSwampCrypts.blueprint" />
  <EmbeddedResource Include="Arena/DefaultArenas/PlainsFulingLagoon.blueprint" />
  ```

#### Universal `ValheimFlood` Sky Basin Invariants (`BasinBlueprintParser.ValidateBlueprint`)
1. **Piece Count:** `>= 20` pieces (`MinimumPieceCount = 20`; target `65–95` pieces matching existing basins).
2. **Basin Footprint:** Every piece MUST satisfy `|PosX| <= 46.0f` AND `|PosZ| <= 46.0f` (`MaxHalfExtentMeters = 46f`).
3. **4 Corner Dry-Dock Exclusion Zones (CRITICAL):** The 4 dry-dock build bays sit at `(±22, ±22)` with clear half-extent `8.5m`. Every single blueprint piece MUST satisfy for ALL `b in {(-22,-22), (22,-22), (-22,22), (22,22)}`:
   ```
   |PosX - bayX| >= 8.5f  ||  |PosZ - bayZ| >= 8.5f
   ```
   - **Safe Zone Rule of Thumb:** Place outer rim walls at `|X| = 42` or `|Z| = 42` (`>= 20m` from bay centers), South spectator balcony at `X in [-8, 8], Z in [-38, -34]` (`|X - (±22)| >= 14m`), and central landmarks strictly within `X in [-10, 10], Z in [-10, 10]` (`>= 12m` from bay centers).
4. **Prefab Whitelist & Ban List:** Zero pieces matching `DisallowedPrefabSubstrings` (`Player`, `Spawner`, `Portal`, `Ward`, `BossStone`, `TombStone`, `ItemDrop`, `guard_stone`), and 100% of prefabs present in `BasinBlueprintParser.AllowedStaticPrefabs`.
5. **Standard `#SNAP` Header:** Include the 5 canonical snap points (`SpectatorSpawn` at `0;11.5;-36` and `BuildBay1..4` at `±22;5.5;±22`).

#### `BasinBlueprintParser.AllowedStaticPrefabs` Safe Expansion
Add the following verified Valheim 1.0 prefabs to `BasinBlueprintParser.AllowedStaticPrefabs`:
- `"piece_icecube"`
- `"piece_groundtorch_blue"`
- `"iron_grate"`
- Canonical case-sensitive aliases (so either form validates): `"Piece_grausten_floor_2x2"`, `"Piece_grausten_wall_2x2"`, `"Piece_grausten_pillarbase_medium"`, `"woodwall"`

#### 3 New Sky Basin Specifications
1. **`DeepNorthIceFjord.blueprint`**
   - **Prefabs:** `piece_icecube`, `stone_floor`, `stone_pillar`, `piece_groundtorch_blue`, `stone_wall_4x2`.
   - **Geometry (`~78` pieces):**
     - 4 corner glacial spire monoliths at `(±42, Y=2/6/10, ±42)` (`stone_pillar` + `piece_icecube` caps + `piece_groundtorch_blue` beacons).
     - Perimeter fjord ice-wall rim along `X = ±42` and `Z = ±42` (`piece_icecube` + `stone_wall_4x2`).
     - **Central Ice Lighthouse** at `(0, Y=0..16, 0)` within `[-8, +8]` XZ: octagonal `stone_floor` + `piece_icecube` stepped tower crowned by 4 `piece_groundtorch_blue` lantern beacons (acts as a high-water navigation & ramming landmark once the flood rises!).
     - Elevated South observation deck at `X in [-6, 6], Y = 10.5, Z = -36` (`stone_floor` + `stone_pillar` supports).
2. **`SunkenSwampCrypts.blueprint`**
   - **Prefabs:** `stone_wall_4x2`, `stone_pillar`, `iron_grate`, `darkwood_beam`, `stone_floor`, `piece_walltorch`.
   - **Geometry (`~80` pieces):**
     - 4 mossy crypt corner watch-crypts at `(±42, ±42)` (`stone_pillar`, `darkwood_beam` lintels, `piece_walltorch`).
     - Perimeter sunken-crypt colonnade walls at `X = ±42` and `Z = ±42` (`stone_wall_4x2` alternating with `iron_grate` portcullis windows).
     - **Central Sunken Catacomb Arches** spanning `[-10, +10]` XZ (`stone_pillar` piers at `(±8, Y=2/6, ±8)` bridged by `darkwood_beam` + `iron_grate` overhead catwalks at `Y = 8..10` so rafts pass underneath during low tide and fight around the arches at high tide!).
     - Elevated South crypt balcony at `X in [-6, 6], Y = 10.5, Z = -36`.
3. **`PlainsFulingLagoon.blueprint`**
   - **Prefabs:** `darkwood_beam`, `darkwood_gate`, `stone_pillar`, `piece_brazierfloor01`, `wood_floor`, `stone_wall_4x2`.
   - **Geometry (`~76` pieces):**
     - 4 corner Plains monolith totems at `(±42, ±42)` (`stone_pillar` stacked with `darkwood_beam` crossbars and `piece_brazierfloor01` ritual fires).
     - Perimeter lagoon palisade & carved gates along `X = ±42` and `Z = ±42` (`darkwood_gate` cardinal entries + `stone_wall_4x2` & `darkwood_beam` breakwaters).
     - **Central Totem Atoll** within `[-10, +10]` XZ: stepped `stone_pillar` + `wood_floor` ceremonial dais (`Y = 0..6`), twin `darkwood_gate` war-arches, and `4` `piece_brazierfloor01` signal braziers.
     - Elevated South spectator pier at `X in [-6, 6], Y = 10.5, Z = -36`.

#### Code & Test Updates (`ValheimFlood`)
- `valheim-flood/src/ValheimFlood/ValheimFlood.csproj`: Add the 3 explicit `<EmbeddedResource>` lines.
- `valheim-flood/src/ValheimFlood/Arena/BasinBlueprintParser.cs`: Add `"piece_icecube"`, `"piece_groundtorch_blue"`, `"iron_grate"` (and canonical Grausten/`woodwall` names) to `AllowedStaticPrefabs`.
- `valheim-flood/src/ValheimFlood/Arena/FloodBasinManager.cs`:
  - Update `BuiltInBasinNames` to 6 entries: `"MeadhallBasin"`, `"DvergrAtoll"`, `"AshlandsCaldera"`, `"DeepNorthIceFjord"`, `"SunkenSwampCrypts"`, `"PlainsFulingLagoon"`.
  - Add friendly aliases in `ResolveBasinName` (`"IceFjord"` -> `"DeepNorthIceFjord"`, `"SwampCrypts"` -> `"SunkenSwampCrypts"`, `"FulingLagoon"` -> `"PlainsFulingLagoon"`).
  - Apply case-sensitive prefab aliasing in `ResolveStaticPrefab` (§2.2).
- `valheim-flood/tests/ValheimFlood.Tests/BasinBlueprintValidationTests.cs`:
  - Update `BuiltInBasinNames` array to all 6 basins and add `[InlineData]` rows for all 3 new basins.
  - Assert all 6 basins are embedded inside `ValheimFlood.dll` with byte-for-byte disk parity and zero validation errors.
  - Add test asserting `AllowedStaticPrefabs` includes `"piece_icecube"`, `"piece_groundtorch_blue"`, `"iron_grate"`, and unit test for `ResolveStaticPrefab` / alias mapping.

---

### 3.4 `ValheimDeathrun` (`M4`: `v1.1.2 -> v1.2.0`, +8 Courses -> 13 Total)

#### Packaging & Embedding
- Directory: `valheim-deathrun/src/ValheimDeathrun/Arena/DefaultCourses/`
- `.csproj`: Already uses wildcards:
  ```xml
  <EmbeddedResource Include="Arena/DefaultCourses/*.blueprint" />
  <EmbeddedResource Include="Arena/DefaultCourses/*.traps.json" />
  ```
- Every course consists of a matched pair: `<CourseName>.blueprint` + `<CourseName>.traps.json`.

#### Universal `ValheimDeathrun` Course Validation Invariants (`CourseValidationEngine.ValidateCourse`)
- Blueprint `>= 15` pieces (`MinPieceCount = 15`), every piece position AND every sidecar `Vec3Data` strictly inside `[-60.0f, +60.0f]` on X, Y, and Z.
- Zero disallowed prefabs (`DisallowedExactPrefabs` / `DisallowedPrefabPrefixes`).
- `LokisGauntlet`: `>= 1` trap station (target `4–5`), unique `TrapId`s, `TriggerRadius > 0`, `Waypoints` non-empty, `Checkpoints` non-empty.
- `DraugrSiege`: `>= 1` `SiegeSpawnPoints` (target `6`), `ExtractionOffset` well separated from `RunnerSpawn` (`>= 18m`), continuous solid causeways connecting spawn, holdout keep, and extraction portal.
- `KnockbackDerby` (shared by `RunicSpleef` & `HotPotato`): amphitheater perimeter pieces strictly **outside `[-22, +22]` XZ** so they never collide with the `3 × 11 × 11` (`33m × 33m`, `[-15, +15]` centers, `±16.5m` edges) sky grid!

#### Group A: +3 `DraugrSiege` Fortresses (4 Total with `MeadhallHoldout`)
All 3 fortresses place the `ArsenalResupplyCrate` cleanly at `(0, 1.0, 2.0)` (verify floor support there!) and provide `6` perimeter `SiegeSpawnPoints` connected to the central holdout via solid, gap-free causeways (`>= 4m` wide) so AI 2.0 Undead bots and player-controlled Draugr navigate cleanly across the SE sky arena:

1. **`AshlandsCharredBastion`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"DraugrSiege"` | **Environment:** `"Ashlands_ashrain"`
   - **Prefabs:** `Piece_grausten_floor_2x2`, `Piece_grausten_wall_2x2`, `Piece_grausten_pillarbase_medium`, `ashwood_floor`, `ashwood_beam_26`, `piece_brazierfloor01`.
   - **Layout (`~110` pieces):** Central charred citadel courtyard `X in [-12, 12], Z in [-10, 10]` (`Y = 0`), elevated inner parapet at `Y = 4`, 4 solid `6m`-wide Grausten causeways extending North (`Z = +26`), South (`Z = -26` to Extraction Portal), East (`X = +26`), and West (`X = -26`).
   - **Key Offsets:** `RunnerSpawn: (0, 1.2, 0)`, `LokiSpawn: (0, 1.2, 24)`, `ExtractionOffset: (0, 1.2, -26)`, `SpectatorOffset: (0, 13.0, -32)`, `6` `SiegeSpawnPoints` at outer causeway heads (`(±24, 1.2, 0)`, `(0, 1.2, 24)`, `(±20, 1.2, -16)`, `(0, 1.2, -34)`), `8` `Waypoints`.
2. **`MistlandsDvergrKeep`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"DraugrSiege"` | **Environment:** `"Clear"`
   - **Prefabs:** `blackmarble_floor`, `blackmarble_2x2x2`, `blackmarble_column_2`, `blackmarble_arch`, `blackmarble_stair`, `piece_dvergr_wall_lantern`, `dvergrprops_lantern` (or `piece_dvergr_lantern` — both valid outside TTT!).
   - **Layout (`~115` pieces):** Octagonal Dvergr marble bastion (`X in [-12, 12], Z in [-12, 12]`), upper rune balcony (`Y = 4.0`) with twin `blackmarble_stair` approaches, solid blackmarble causeways to all 6 Undead breach gates and the South Bifrost Extraction platform.
   - **Key Offsets:** `RunnerSpawn: (0, 1.2, 0)`, `LokiSpawn: (0, 1.2, 24)`, `ExtractionOffset: (0, 1.2, -26)`, `SpectatorOffset: (0, 13.0, -32)`, `6` `SiegeSpawnPoints`, `8` `Waypoints`.
3. **`DeepNorthFrosthold`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"DraugrSiege"` | **Environment:** `"DeepNorthSnow"`
   - **Prefabs:** `piece_icecube`, `stone_floor_2x2`, `stone_wall_4x2`, `stone_pillar`, `piece_groundtorch_blue`.
   - **Layout (`~115` pieces):** Glacial keep (`X in [-12, 12], Z in [-10, 10]`) fortified with `piece_icecube` frost-parapets and `stone_wall_4x2` curtain walls, lit by `piece_groundtorch_blue`, connected via **continuous `stone_floor_2x2` + `piece_icecube` ice bridges** to all 6 Undead spawn pads and the South Extraction dais. Include `1` outer glacial `IceZones` strip along the northern approach (`Z in [12, 20]`) for icy siege kiting while keeping the central holdout floor grippy!
   - **Key Offsets:** `RunnerSpawn: (0, 1.2, 0)`, `LokiSpawn: (0, 1.2, 24)`, `ExtractionOffset: (0, 1.2, -26)`, `SpectatorOffset: (0, 13.0, -32)`, `6` `SiegeSpawnPoints`, `8` `Waypoints`.

#### Group B: +3 `KnockbackDerby` / `RunicSpleef` / `HotPotato` Sky Grids (4 Total with `GlacierDerbyGrid`)

##### CRITICAL Architecture: Preserving Exact `3 × 11 × 11` (`363`-Cell, `46`-Byte Bitmask, ZERO `Queue<T>`) `DerbyGridSimulation`
Do **NOT** change `DefaultTiers = 3`, `DefaultRows = 11`, `DefaultCols = 11`, or `BitmaskByteLength = 46`, and NEVER introduce `Queue<T>` (forbidden by `UseValheimNetStandard` and verified by `HookCheckTests`). Instead:

1. **Add `DerbyGridLayoutPreset` & Pre-Carving to `DerbyGridSimulation` (`DeathrunModels.cs`):**
   - Add `public enum DerbyGridLayoutPreset { StandardCheckerboard = 0, AshlandsMagmaDonut = 1, BifrostIslandPads = 2, DeepNorthShatterRink = 3 }` and helper `public static DerbyGridLayoutPreset ResolveLayoutPreset(string courseName)`.
   - Add `public void ApplyLayoutPreset(DerbyGridLayoutPreset preset)` (called immediately after constructing `DerbyGridSimulation` on BOTH server and client, or applied on server and replicated via the existing 46-byte `ExportIntactBitmask()` -> `ApplyIntactBitmask()` packet!).
   - For carved void cells, set:
     ```csharp
     cell.IsDestroyed = true;
     cell.Hp = 0;
     cell.Powerup = null;
     ```
   - For material overrides (e.g., `DeepNorthShatterRink`), set `cell.IsAshstone = false; cell.Hp = 1;` for single-hit ice tiles vs `cell.IsAshstone = true; cell.Hp = 2;` for reinforced tiles.
2. **Intact Tier-0 Ring Spawn Cell Picker (Mandatory when `(5, 5)` is Void!):**
   - Add `public List<DerbyGridCell> PickIntactTier0SpawnCells(int count)` on `DerbyGridSimulation` (pure C#, zero `Queue<T>`):
     - Collects all intact cells on `Tier == 0` (`!cell.IsDestroyed`) sorted deterministically by angular order around grid center `(5, 5)`, preferring cells at radial distance `r in [2.5, 4.2]` tiles from center (so players never spawn on the extreme cliff edge OR over a carved center pit!).
     - Evenly strides around the sorted ring to pick `count` well-separated intact cells; falls back to any intact Tier-0 cell if fewer than `count` ring cells exist.
   - Update `DeathrunStateMachine` (`BuildDerbyMountSpawnPositions` AND Derby/Spleef/HotPotato skater spawn teleportation) to consume `PickIntactTier0SpawnCells(...)` using `(cell.WorldX, cell.WorldY + 0.8f, cell.WorldZ)` instead of blindly placing players at `(0, 25.5, 0)` or a fixed `9.0m` circle that could land in a carved trench!
   - Update `DerbyBotBrain` safety: `DerbyBotBrain` already penalizes `IsDestroyed` cells with `VoidDangerPenalty = 1000.0f` and uses `List<int>` BFS (`MaxBfsSteps = 3`) — add a unit test verifying bots on `AshlandsMagmaDonut` and `BifrostIslandPads` NEVER select a carved void cell as `TargetRow`/`TargetCol`.

##### The 3 New Sky Grid Courses
1. **`AshlandsMagmaDonut`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"KnockbackDerby"` | **Environment:** `"Ashlands_ashrain"`
   - **Pre-Carved Mask (Applied Across All 3 Tiers `t = 0..2`):**
     - **3×3 Center Magma Pit:** `r >= 4 && r <= 6 && c >= 4 && c <= 6` -> `IsDestroyed = true; Hp = 0` (`9` cells carved per tier).
     - **Corner Chamfers:** `(r + c <= 1) || (r + (10 - c) <= 1) || ((10 - r) + c <= 1) || ((10 - r) + (10 - c) <= 1)` (`12` corner cells carved per tier -> `100` intact donut cells per tier, `300` total intact cells).
   - **Amphitheater `.blueprint` (`~64` pieces, strictly outside `[-22, +22]` XZ):** `Piece_grausten_pillarbase_medium` lava spires at `(±26, ±26)`, `Piece_grausten_wall_2x2` caldera rim at `±26`, `piece_brazierfloor01` lava cauldrons, elevated South spectator deck at `Z = -28, Y = 27.5`.
   - **Sidecar `RunnerSpawn`:** `{ "X": 0.0, "Y": 25.5, "Z": -12.0 }` (lands squarely on intact Tier-0 ring `(r=1, c=5)`, never over center void!).
2. **`BifrostIslandPads`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"KnockbackDerby"` | **Environment:** `"Clear"`
   - **Pre-Carved Mask (Applied Across All 3 Tiers `t = 0..2`):**
     - **Cross Trenches:** `(r == 5 || c == 5)` carved to void **EXCEPT** 4 single-tile **Rune Bridges** kept intact & reinforced (`IsAshstone = true; Hp = 2`) at `(r=5, c=2)`, `(r=5, c=8)`, `(r=2, c=5)`, and `(r=8, c=5)` (`17` cells carved per tier -> `104` intact cells per tier, `312` total intact cells across 4 quadrant `5×5` island pads linked by 4 choke bridges).
   - **Amphitheater `.blueprint` (`~64` pieces, strictly outside `[-22, +22]` XZ):** `blackmarble_column_2` Bifrost obelisks, `blackmarble_2x2x2` rainbow-lit rim, `piece_dvergr_lantern` + `piece_groundtorch_blue` beacons, South spectator gallery at `Z = -28, Y = 27.5`.
   - **Sidecar `RunnerSpawn`:** `{ "X": -9.0, "Y": 25.5, "Z": -9.0 }` (NW Island Pad center `(r=2, c=2)` — intact!).
3. **`DeepNorthShatterRink`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"KnockbackDerby"` | **Environment:** `"DeepNorthSnow"`
   - **Pre-Carved Mask & Material Override (Applied Across All 3 Tiers `t = 0..2`):**
     - **Single-Hit Ice Majority (`>= 80%` `Ice_floor` / `IsAshstone = false, Hp = 1`):** Only the 4 diagonal anchor tiles `(2,2)`, `(2,8)`, `(8,2)`, `(8,8)` and outer mid-anchors `(0,5)`, `(10,5)`, `(5,0)`, `(5,10)` are `2`-HP reinforced (`IsAshstone = true, Hp = 2`); every other intact cell is `1`-HP shattering ice (`IsAshstone = false, Hp = 1`) for hyper-fast Spleef & Derby chain drops!
     - **Octagonal Rink Chamfer:** Carve the 4 extreme single corners `(0,0)`, `(0,10)`, `(10,0)`, `(10,10)` (`117` intact cells per tier, `351` total intact cells).
     - **Visual Prefab:** In `SpawnDerbyGridLocalDeterministic`, when active layout is `DeepNorthShatterRink`, resolve non-Ashstone tile prefab via `"piece_icecube"` (scaled flat `(1.5f, 0.35f, 1.5f)` or flush `stone_floor_2x2` fallback if `piece_icecube` bounds differ — verify `1.5f` flush alignment) so the rink reads unmistakably as glacial ice.
   - **Amphitheater `.blueprint` (`~64` pieces, strictly outside `[-22, +22]` XZ):** `piece_icecube` glacial monoliths, `stone_pillar` frost colonnade, `piece_groundtorch_blue` stadium torches, South spectator balcony at `Z = -28, Y = 27.5`.
   - **Sidecar `IceZones`:** Full `3`-tier ice-skate slip volumes matching `GlacierDerbyGrid` (`HalfExtents: (18, 3, 18)` at `Y = 24.5, 12.5, 0.5`).

#### Group C: +2 `LokisGauntlet` Courses (5 Total with `BifrostRun`, `AshlandsForgeRun`, `DeepNorthGlacierRun`)
Both courses follow the proven linear `-Z -> +Z` obstacle corridor layout (`Z in [-46, +48]`, `RunnerSpawn` at `(0, 1.2, -46)`, `PortalOffset` at `(0, 1.2, 48)`, elevated Loki catwalk at `X = +10.5..+12.0, Y = 6.8` with trap levers facing the runner lane):

1. **`MistlandsSpireRun`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"LokisGauntlet"` | **Environment:** `"Clear"`
   - **Prefabs:** `blackmarble_floor`, `blackmarble_2x2x2`, `blackmarble_column_2`, `blackmarble_arch`, `blackmarble_stair`, `piece_dvergr_lantern`, `dvergrprops_lantern`.
   - **Signature Mechanics:** Elevated Mistlands spire platforms separated by **2 vertical grapple chasms** (`GrapplingPoint` anchors `spire_grapple_1` at `(0, 9.0, -14)` and `spire_grapple_2` at `(0, 9.5, 24)` with `PullForce: 22.0, MaxLength: 25.0`).
   - **Traps (`4` unique `TrapId`s):**
     1. `spire_drawbridge_1` — `DrawbridgeDrop` (`Z = -28`, drops marble span over chasm)
     2. `spire_ballista_2` — `DvergrBallistaVolley` (`Z = -4`, flanking Dvergr turret crossfire)
     3. `spire_obliterator_3` — `ThorObliteratorStrike` (`Z = 14`, sky lightning strike along narrow spire spine)
     4. `spire_ballista_4` — `DvergrBallistaVolley` (`Z = 34`, final gauntlet approach before Valhalla Portal)
   - **Checkpoints:** `2` (`Z = -8`, `Z = 28`), **Waypoints:** `10` monotonic points from `Z = -44` to `Z = +48`.
2. **`SunkenCryptRun`** (`.blueprint` + `.traps.json`)
   - **Mode:** `"LokisGauntlet"` | **Environment:** `"SwampRain"` (or `"Clear"` fallback if bright visibility preferred; register cleanly in `ApplyCourseBiomeEnvironment`)
   - **Prefabs:** `stone_floor_2x2`, `stone_wall_4x2`, `stone_pillar`, `stone_arch`, `iron_grate`, `iron_gate`, `piece_groundtorch_green`.
   - **Signature Mechanics:** Flooded crypt causeways with `iron_grate` bridge decking, flanking crypt pillars, and low-ceiling boulder ramps.
   - **Traps (`4` unique `TrapId`s):**
     1. `crypt_troll_1` — `TrollSpringTrap` (`Z = -30`, crypt doorway snare)
     2. `crypt_crushers_2` — `RollingCrushers` (`Z = -8`, `UseSnowRoller: false`, rolling swamp boulders down central corridor)
     3. `crypt_flame_3` — `AshlandsFlameJet` (`Z = 14`, Surtling geyser vents beneath `iron_grate` catwalk)
     4. `crypt_crushers_4` — `RollingCrushers` (`Z = 32`, `UseSnowRoller: false`, twin crypt rollers guarding the final gate)
   - **Grapple Anchor:** `1` (`crypt_grapple_1` at `(0, 8.0, 4.0)` over sunken pit), **Checkpoints:** `2` (`Z = -18`, `Z = 22`), **Waypoints:** `10`.

#### Code & Test Updates (`ValheimDeathrun`)
- `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseManager.cs`:
  - Expand `BuiltInCourseNames` to all **13** courses:
    - Gauntlet (5): `"BifrostRun"`, `"AshlandsForgeRun"`, `"DeepNorthGlacierRun"`, `"MistlandsSpireRun"`, `"SunkenCryptRun"`
    - Siege (4): `"MeadhallHoldout"`, `"AshlandsCharredBastion"`, `"MistlandsDvergrKeep"`, `"DeepNorthFrosthold"`
    - Derby / Spleef / HotPotato (4): `"GlacierDerbyGrid"`, `"AshlandsMagmaDonut"`, `"BifrostIslandPads"`, `"DeepNorthShatterRink"`
  - Update `GauntletCourseNames` (5) and add `SiegeCourseNames` (4) and `DerbyCourseNames` (4).
  - Update `IsCourseCompatibleWithMode(string courseName, DeathrunGameMode mode)` so `DeathrunGameMode.KnockbackDerby`, `DeathrunGameMode.RunicSpleef`, and `DeathrunGameMode.HotPotato` ALL accept `sidecar.Mode == DeathrunGameMode.KnockbackDerby` (all 4 grid courses!).
  - Update `LoadAndSpawnCourseServer` & `SpawnClientCourseInteractables` to invoke `ApplyCourseBiomeEnvironment(sidecar.CourseName)` for ALL modes (not just `LokisGauntlet`), mapping:
    - `AshlandsForgeRun`, `AshlandsCharredBastion`, `AshlandsMagmaDonut`, `GlacierDerbyGrid` -> `"Ashlands_ashrain"`
    - `DeepNorthFrosthold`, `DeepNorthShatterRink` -> `"DeepNorthSnow"`
    - `DeepNorthGlacierRun` -> `"Snow"` (or `"DeepNorthSnow"`)
    - `SunkenCryptRun` -> `"SwampRain"`
    - All others -> `"Clear"`
  - Add `ResolvePrefabAlias` + `ResolveCoursePrefab` (§2.2).
- `valheim-deathrun/src/ValheimDeathrun/UI/DeathrunHostMenuModal.cs`:
  - Update `BuiltInGauntletCourses` (5), `BuiltInSiegeCourses` (4), and `BuiltInDerbyCourses` (4) so the `[F8]` Host Control Modal exposes all 13 courses cleanly per mode (including `RunicSpleef` and `HotPotato` sharing `BuiltInDerbyCourses`).
- `valheim-deathrun/tests/ValheimDeathrun.Tests/CourseAndTrapIntegrityTests.cs`:
  - Expand `ExpectedCourses` to all **13** courses, `GauntletCourses` to **5**, add `SiegeCourses` (**4**) and `DerbyCourses` (**4**).
  - Verify all 13 `.blueprint` + `.traps.json` pairs exist on disk, pass `CourseValidationEngine.ValidateCourse`, and are embedded in `ValheimDeathrun.dll` with exact byte-for-byte disk parity.
  - Add tests verifying all 4 Siege courses define `SiegeSpawnPoints` & valid `ExtractionOffset`, all 4 Derby grid courses carve cleanly via `DerbyGridSimulation.ApplyLayoutPreset` while preserving `BitmaskByteLength == 46`, and `PickIntactTier0SpawnCells(12)` returns 100% intact, non-void cells on every preset (especially `AshlandsMagmaDonut` and `BifrostIslandPads` where `(5, 5)` is void!).

---

### 3.5 `ValheimPartyHub` (`M5`: `v1.0.2 -> v1.1.0`, `PartyVoteGenerator` 36-Map Upgrade)

#### Exact Updates in `valheim-party-hub/src/ValheimPartyHub/Core/PartyPlaylistEngine.cs`
1. **Fix `GetDefaultArenasForMod(string modId, string subMode)`** (eliminates the stale `PropHunt` placeholder names `MeadowsVillage`/`BlackForestRuins`/`MistlandsCitadel` and registers all **36** Phase-3 built-in maps):
   - **`PropHunt` (9):** `"TavernCourtyard"`, `"BlackForestOutpost"`, `"VikingMeadhall"`, `"MountainKeep"`, `"DvergrDockyard"`, `"AshlandsCitadel"`, `"MistlandsLibrary"`, `"SunkenCryptCourtyard"`, `"DeepNorthMeadhall"`.
   - **`TTT` (8):** `"FjordKeep"`, `"MeadhallVillage"`, `"DvergrExcavation"`, `"DrakkarSkyFleet"`, `"AshlandsCitadel"`, `"MistlandsSanctum"`, `"DeepNorthBastion"`, `"SunkenCatacombs"`.
   - **`Flood`:**
     - `DrakkarWars`: `"Drakkar"`, `"Karve"`, `"Longship"` (3 distinct ship-class options so even `DrakkarWars` produces 3 distinct cards, with `ValheimFlood` mapping `"Longship"` to `VikingShip` or heavy Karve/Drakkar variant!).
     - `ClassicFlood`, `TeamFlood`, `RagnarokArmada` (6): `"MeadhallBasin"`, `"DvergrAtoll"`, `"AshlandsCaldera"`, `"DeepNorthIceFjord"`, `"SunkenSwampCrypts"`, `"PlainsFulingLagoon"`.
   - **`Deathrun`:**
     - `DraugrSiege` (4): `"MeadhallHoldout"`, `"AshlandsCharredBastion"`, `"MistlandsDvergrKeep"`, `"DeepNorthFrosthold"`.
     - `KnockbackDerby`, `RunicSpleef`, `HotPotato` (4): `"GlacierDerbyGrid"`, `"AshlandsMagmaDonut"`, `"BifrostIslandPads"`, `"DeepNorthShatterRink"`.
     - `LokisGauntlet` (5): `"BifrostRun"`, `"AshlandsForgeRun"`, `"DeepNorthGlacierRun"`, `"MistlandsSpireRun"`, `"SunkenCryptRun"`.
2. **Update Arena Classifier Predicates in `PartyVoteGenerator`:**
   - `IsDraugrSiegeArena(string arena)`: recognize `"MeadhallHoldout"`, `"AshlandsCharredBastion"`, `"MistlandsDvergrKeep"`, `"DeepNorthFrosthold"`, plus `"holdout"`, `"siege"`, `"bastion"`, `"keep"`, `"frosthold"` tokens.
   - `IsKnockbackDerbyArena(string arena)`: recognize `"GlacierDerbyGrid"`, `"AshlandsMagmaDonut"`, `"BifrostIslandPads"`, `"DeepNorthShatterRink"`, plus `"derby"`, `"donut"`, `"islandpads"`, `"shatterrink"`, `"spleef"` tokens.
   - `IsArenaAllowedForLeg(string modId, string subMode, string arena)`:
     - For `Deathrun`: route `KnockbackDerby`, `RunicSpleef`, and `HotPotato` to `IsKnockbackDerbyArena`; route `DraugrSiege` to `IsDraugrSiegeArena`; route `LokisGauntlet` to `!IsDraugrSiegeArena && !IsKnockbackDerbyArena`.
     - For `Flood`: route `DrakkarWars` to ship-class tokens (`Drakkar`, `Karve`, `Longship`), and `ClassicFlood` / `TeamFlood` / `RagnarokArmada` to Sky Basins (excluding ship-class tokens).
3. **Twist Pools for New Submodes:** Add tailored `PickModRemixTwist` / `PickModWildcardTwist` entries for `Flood/RagnarokArmada` (`"StormSurge"`, `"HighTide"`, `"ChaosWaves"`), `Deathrun/RunicSpleef` (`"DoubleSpeed"`, `"AsksvinRodeo"`, `"ChaosMode"`), and `Deathrun/HotPotato` (`"DoubleSpeed"`, `"ChaosMode"`, `"Hardcore"`).

---

## 4. Mandatory Verification Checklist (All 5 Mods)

Run per `AGENTS.md`: sandboxed `dotnet build -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal` first, then `dotnet test` (including `Mono.Cecil 0.11.6` static Harmony hook & CIL `assembly_*` member-reference audits — NEVER loading `assembly_valheim.dll` via `System.Reflection`).

### 4.1 `ValheimPropHunt` (`M1` — `v1.7.0`)
- [ ] `DeepNorthMeadhall.blueprint` exists under `src/ValheimPropHunt/Arena/DefaultArenas/` and is embedded in `ValheimPropHunt.dll`.
- [ ] `SkyArenaManager.BuiltInArenaNames` contains all **9** arenas.
- [ ] `ArenaBlueprintValidationTests` passes all 8 geometry/prefab/spawn/ChanceGroup/tier-diversity/perimeter-wall/anti-escape/stair-chain/overlap/Seeker-exit invariants on `DeepNorthMeadhall.blueprint` (`0` uses of `wood_wall` or `darkwood_roof_26`).
- [ ] `dotnet build` (`0` errors/warnings) + `dotnet test` (`100%` pass including `HookCheckTests`).

### 4.2 `ValheimTTT` (`M2` — `v3.6.0`)
- [ ] `DeepNorthBastion.{blueprint,entities.json}` and `SunkenCatacombs.{blueprint,entities.json}` exist and are explicitly listed in `ValheimTTT.csproj`.
- [ ] `BlueprintArenaLoader.BuiltInArenaNames` (`8`), `BlueprintArenaLoader.FloorHalfExtents`, `MapRotationAndVoteManager.DefaultBuiltInArenas` (`8`), and `TttHostMenuModal.BuiltInArenaDisplayNames` (`8`) are updated.
- [ ] `MultiMapIntegrityTests` passes `Assert.Equal(8, ...)` and all structural/spawn (`>= 18`, `>= 3.0m` pairwise, `>= 1.2m` furniture clearance)/loot (`>= 20` weapon, `>= 16` ammo)/tester (`tester_gate` + `tester_lantern`)/trap (`>= 4` buttons, over-void `TrapdoorDrop`, exact-ID `SabotageTester`)/stair-headroom/zero-`piece_dvergr_lantern`/zero-`piece_brazierfloor01` assertions.
- [ ] ILRepack merges `Concentus.dll` cleanly, `0` unauthorized `zdo.Set(`, `dotnet build` + `dotnet test` (`100%` pass).

### 4.3 `ValheimFlood` (`M3` — `v1.2.0`)
- [ ] `FloodBasinManager.ResolveStaticPrefab` aliases `grausten_floor_2x2`, `grausten_wall_2x2`, `grausten_pillar_medium`, and `wood_wall` to exact case-sensitive Valheim 1.0 prefabs.
- [ ] `DeepNorthIceFjord.blueprint`, `SunkenSwampCrypts.blueprint`, and `PlainsFulingLagoon.blueprint` exist and are explicitly listed in `ValheimFlood.csproj`.
- [ ] `BasinBlueprintParser.AllowedStaticPrefabs` includes `piece_icecube`, `piece_groundtorch_blue`, `iron_grate`; `FloodBasinManager.BuiltInBasinNames` has all **6** basins.
- [ ] `BasinBlueprintValidationTests` passes disk-vs-embedded parity, `>= 20` pieces, `|X|,|Z| <= 46f`, and all 4 corner dry-dock `8.5m` exclusion zones on all **6** basins.
- [ ] Zero `Queue<T>` usage (`HookCheckTests`), `dotnet build` + `dotnet test` (`100%` pass).

### 4.4 `ValheimDeathrun` (`M4` — `v1.2.0`)
- [ ] `DeathrunCourseManager` aliases `grausten_floor_2x2`, `grausten_wall_2x2`, `grausten_pillar_medium`, and `wood_wall` across every course/Derby/barricade prefab lookup.
- [ ] All **8** new `.blueprint` + `.traps.json` pairs exist (`AshlandsCharredBastion`, `MistlandsDvergrKeep`, `DeepNorthFrosthold`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`, `MistlandsSpireRun`, `SunkenCryptRun`) -> **13** total embedded with byte-for-byte parity.
- [ ] `DerbyGridSimulation` preserves exact `3 × 11 × 11` (`363` cells, `46`-byte bitmask, `List<int>` cursor BFS, ZERO `Queue<T>`), pre-carves layouts cleanly, and `PickIntactTier0SpawnCells` guarantees `0` void spawns even when `(5, 5)` is carved out.
- [ ] `DeathrunCourseManager.BuiltInCourseNames` (`13`), `IsCourseCompatibleWithMode` (supporting `RunicSpleef` & `HotPotato`), `ApplyCourseBiomeEnvironment`, `DeathrunHostMenuModal`, and `CourseAndTrapIntegrityTests` all updated & passing.
- [ ] `dotnet build` + `dotnet test` (`100%` pass including `HookCheckTests`).

### 4.5 `ValheimPartyHub` (`M5` — `v1.1.0`) — `PartyVoteGenerator` 3-Card Non-Repeating Map Assertions
Add a `[Theory]` in `valheim-party-hub/tests/ValheimPartyHub.Tests/PartyPlaylistEngineTests.cs` covering EVERY `(ModId, SubMode)` pair across the entire suite:
- `("PropHunt", "Standard")`, `("PropHunt", "GuessWho")`
- `("TTT", "ClassicTtt")`, `("TTT", "Murder")`, `("TTT", "JackalHunt")`
- `("Flood", "ClassicFlood")`, `("Flood", "TeamFlood")`, `("Flood", "RagnarokArmada")`, `("Flood", "DrakkarWars")`
- `("Deathrun", "LokisGauntlet")`, `("Deathrun", "DraugrSiege")`, `("Deathrun", "KnockbackDerby")`, `("Deathrun", "RunicSpleef")`, `("Deathrun", "HotPotato")`

For **every** `(ModId, SubMode)` row (tested both with `availableArenas = null` fallback AND with the full 36-map catalog passed in):
- [ ] `cards.Count == 3` with `CardIndex` `0, 1, 2`.
- [ ] `new HashSet<string>(cards.Select(c => c.Arena), StringComparer.OrdinalIgnoreCase).Count == 3` (**zero duplicate/repeating maps** across the 3 Bifrost vote cards!).
- [ ] Every card's `Arena` is valid for its `(ModId, SubMode)` (e.g., `DraugrSiege` NEVER offers a Gauntlet or Derby course; `KnockbackDerby` / `RunicSpleef` / `HotPotato` ONLY offer the 4 grid courses; `PropHunt` NEVER emits stale `MeadowsVillage` / `BlackForestRuins` / `MistlandsCitadel` placeholders).
- [ ] `new HashSet<string>(cards.Select(c => c.TwistPreset), StringComparer.OrdinalIgnoreCase).Count == 3`.
- [ ] `ValheimPartyHub` still records **`0` ZDO writes** (`CecilApiAuditTests`), `dotnet build` + `dotnet test` (`100%` pass).
