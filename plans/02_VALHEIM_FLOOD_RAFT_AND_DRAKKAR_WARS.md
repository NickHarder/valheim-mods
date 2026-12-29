# ValheimFlood (`v1.0.0`) — Viking Flood: Build-a-Raft & Drakkar Ship Wars

> **Greenfield Engineering & Parallel Execution Plan (Mod #3 in the Valheim 1.0 Party Gamemode Suite)**
> Target Runtime: **Valheim 1.0** (`Unity 6000.0.x` Mono, Steam P2P / Dedicated with `-crossplay` disabled, `BepInExPack_Valheim 5.4.2360`, `Jötunn 2.30.3`)
> Submodule Path: `/Users/nharder/Desktop/Games/valheim-mods/valheim-flood`
> Remote Repository: `https://github.com/NickHarder/valheim-flood`

---

## 1. Product Vision & Coexistence Identity

### 1.1 Elevator Pitch
**ValheimFlood (`v1.0.0`)** brings two iconic Garry's Mod party gamemodes — **Flood** (*build a makeshift raft from props on a dry basin, survive the rising tide, and shatter rival rafts into the water*) and **Pirate Ship Wars** (*crewed wooden warships trading broadside cannonballs, harpoons, and chaotic boarding parties*) — into **Valheim 1.0** with authentic Viking timber, stone, black marble, Ashlands Drakkars, siege catapults, basalt bombs, and prowling Sea Serpents.

Friends install `ValheimFlood` right alongside `ValheimPropHunt` (`v1.4.0`), `ValheimTTT` (`v3.3.0`), and future party mods inside the **same r2modman / Gale profile and dedicated server** with zero DLL swapping, zero hotkey overlaps, zero spatial zone collisions, and zero survival-world corruption.

### 1.2 Suite Coexistence Contract

| Contract Field | `ValheimFlood v1.0.0` Specification | Coexistence Guarantee |
| --- | --- | --- |
| **BepInEx GUID** | `com.nharder.valheimflood` | Unique plugin GUID; hard-depends on `com.jotunn.jotunn` `>= 2.30.3`. |
| **Cross-Mod Mutex** | `AppDomain.CurrentDomain` key `"ValheimPartyMods.ActiveGamemode"` -> `"Flood"` | Refuses to start if another suite mod (`"PropHunt"`, `"TTT"`, `"Deathrun"`, etc.) currently holds the key. Always clears the key in `finally` / teardown / `OnDestroy` when owning `"Flood"`. |
| **Chat & Console** | `/flood` chat commands & `flood_*` console commands | Zero command collision with `/ph` (`ph_*`), `/ttt` (`ttt_*`), or `/dr` (`dr_*`). |
| **World Sector** | **NW Quadrant `(-4096, Y, 4096)`** (Sky Basin at `Y = 5600m`; Drakkar Ocean Scan inside `X ∈ [-5200, -3000], Z ∈ [3000, 5200]`) | `>= 8,192m` (`128` 2D zones) from Prop Hunt `(4096, 5600, 4096)`, TTT `(-4096, 5600, -4096)`, and Deathrun `(4096, 5600, -4096)`, and `>= 5,792m` from world origin `(0, Y, 0)`. |
| **Hotkeys (4 total)** | `MenuKey = F7`, `ShopKey = N`, `ScoreboardKey = O`, `UtilityKey = P` | **0 collisions across all 30 suite hotkeys** (see Table 1.3). All 4 are rebindable via BepInEx config. |
| **RPC Prefix** | `VF_*` | Disjoint namespace on `ZRoutedRpc.instance`. |
| **ZDO Prefix** | `vf_*` | Strict allowlist enforced by `HookCheckTests.cs`; every round-spawned ZDO carries `vf_round_piece = true` for deterministic teardown. |
| **Dormancy Default** | Inactive until host runs `/flood start` or opens `[F7]` Host Menu | Zero HUD clutter, zero Harmony behavior changes, and zero physics/damage interference during normal Valheim survival play. |
| **World & Character Safety** | Pre-match character snapshot + `Game.SavePlayerProfile(bool, bool)` lock + ownership-claiming `ZDOMan.DestroyZDO` + `WaterVolume`/`EnvMan` restore | Zero `.fch` corruption, zero tombstones, zero skill drain, zero leftover floating pieces, zero stuck debug wind or weather. |

### 1.3 Complete 30-Hotkey Suite Isolation Matrix (Zero Collisions)

| Mod | Key Count | Assigned Default Keys |
| --- | --- | --- |
| **Valheim Prop Hunt** (`v1.4.0`) | 12 | `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U` |
| **Valheim TTT** (`v3.3.0`) | 10 | `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z` |
| **Valheim Deathrun** (Mod #4 slot) | 4 | `F8`, `F2`, `L`, `BackQuote` (reserved) |
| **ValheimFlood (`v1.0.0`)** | **4** | **`F7`** (Host Menu), **`N`** (Haldor Build/Weapon Shop), **`O`** (Scoreboard), **`P`** (Utility: Basalt Bomb in Flood / Deck Plank Repair in Drakkar Wars) |
| **Total Suite Hotkeys** | **30** | **0 overlapping bindings** |

---

## 2. Verified Valheim 1.0 Engine Architecture

### 2.1 Why Naive "Build Pieces on a Moving Ship" Fails (Verified CIL Audit Finding)
Direct static CIL inspection of Valheim 1.0 `assembly_valheim.dll` confirms two hard engine constraints:
1. **`Player.PieceRayTest`**: Explicitly ignores/rejects hit colliders where `collider.attachedRigidbody != null`. You cannot snap or raycast-place vanilla `Piece` objects onto a dynamic `Rigidbody` ship hull.
2. **`WearNTear.UpdateSupport`**: Explicitly rejects support colliders with `attachedRigidbody != null` when computing structural integrity. Pieces placed onto or parented to a moving rigidbody drop to `0` support and collapse almost immediately, while `ZSyncTransform` fights parent-relative transforms across clients and causes violent rubber-banding.

Rather than fighting Unity physics with brittle parenting hacks, `ValheimFlood` splits its two flagship experiences into **two engine-native, rock-solid architectures** tailored to Valheim 1.0's actual networking and physics model:

---

### 2.2 Architecture A — Classic & Team Flood (Dry-to-Flooded Sky Basin + Server-Authoritative Structural Buoyancy Graph)

```mermaid
flowchart LR
    A["Build Phase (90s)<br/>WaterY = 5598.0m (Dry)<br/>Place vf_raft_piece via Gold"] --> B["Flood Rise (15s)<br/>WaterY: 5598m -> 5606.5m<br/>WaterVolume + LiquidSurface"]
    B --> C["Naval Fight Phase (180s)<br/>0 Player-vs-Player Weapon DMG<br/>Weapons Damage Enemy Rafts Only"]
    C --> D["WearNTear.RPC_Damage Hook<br/>+ RaftStructuralGraph BFS<br/>Sink Unbalanced / Detached Fragments"]
    D --> E["Water Hazard (25 HP/s)<br/>Zero-ZDO Circling Serpents<br/>[P] BombLava -> 8s FloatingTerrain"]
    E --> F["Round End Payout (15s)<br/>Gold Rewards + ZDOMan Teardown<br/>WaterY Reset to Dry"]
```

#### 2.2.1 Terrain-Immune Sky Basin (`(-4096, 5600, 4096)`)
- **Origin**: `BasinOrigin = new Vector3(-4096f, 5600f, 4096f)` (`BasinFloorY = 5600f`).
- **Why `Y = 5600m`**: Clears vanilla Valheim dungeon interiors (`Y ~ 5000m`) by `600m` and is 100% immune to any seed's mountains, ocean depth, Mistlands spires, or player survival bases.
- **2D Zone Budget**: Every built-in basin fits within an `88m × 88m` footprint (`<= 2×2` Valheim `64m × 64m` zones), keeping every player, raft, and piece inside `activeArea` ZDO sync range simultaneously with zero zone pop-in.
- **Static Basin Geometry**: Loaded from embedded `.blueprint` files (`MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`). Static decorative walls/torches/spectator stands can be spawned as tagged `vf_round_piece` basin pieces (indestructible while `vf_basin_static = true` via `WearNTear.RPC_Damage` firewall) so clients share exact colliders without wasting repair/support ticks.

#### 2.2.2 Dynamic Rising Water (`DynamicWaterController.cs`)
- Instantiates a local, server-synchronized basin **`WaterVolume`** + animated **`LiquidSurface`** plane sized to the basin interior (`92m × 92m`), centered at `(-4096, CurrentWaterY, 4096)`.
- **Elevation Curve**:
  - **Lobby / Build Phase**: `CurrentWaterY = BasinFloorY - 2.0f` (`5598.0m`) — completely below the dry-dock basin floor; Vikings run freely on dry stone/wood pads.
  - **Flood Rise Phase (`15s`)**: Smoothly interpolates `CurrentWaterY` from `5598.0m` up to `BasinFloorY + 6.5f` (`5606.5m`) via smoothstep/linear curve, accompanied by rising tide horn (`sfx_horn_blow` / ambient water rush) and synchronized wave visuals.
  - **Fight Phase (`180s`)**: Holds `CurrentWaterY = 5606.5m` (optional late-round **Sudden Tide** overtime rises `+0.25m/s` if timer expires with multiple teams alive!).
  - **Sync**: Server broadcasts `VF_WaterState(phase, currentWaterY, targetWaterY, riseDuration)` at phase transitions and `2 Hz` during rise so all clients stay locked within `<= 0.02m` without per-frame RPC spam.
- **Buoyancy Deck Elevation**: To keep rafts physically solid for `Player` movement and `WearNTear` raycasts without rigidbody desync, players build their rafts on elevated timber dry-dock cradles/frames (`Y = 5605.5m..5610.5m` above `BasinFloorY = 5600m`), OR during Flood Rise the server smoothly transitions the water plane up to `BasinFloorY + 6.5m` (`5606.5m`) right up to the hull waterline of rafts built on the build-pad scaffolds (`BuildDeckY = 5605.5m`, with temporary scaffolding piers auto-removed via `DestroyZDO` the moment Flood Rise completes!).
  - **Why Scaffolding-Drop Is Genius**: Players build normally on dry build docks using vanilla Valheim snapping (`Player.PieceRayTest` works 100% natively because pieces have `attachedRigidbody == null`!). When Flood Rise reaches `5606.5m`, the temporary dock legs (`vf_dock_scaffold`) vanish cleanly, leaving every team's raft floating right at the waterline (`Y = 5605.5m..5611m`) with `m_noSupportWear = true` and **100% controlled by `RaftStructuralGraph.cs`**.

#### 2.2.3 Server-Authoritative Structural Buoyancy Graph (`RaftStructuralGraph.cs`)
Every player-placed raft piece uses vanilla Valheim `WearNTear` prefabs tagged on ZDO:
- `vf_round_piece = true`
- `vf_raft_piece = true`
- `vf_owner_team = (int)teamId`
- `vf_piece_id = (int)graphNodeId`
- `WearNTear.m_noSupportWear = true` (prevents vanilla support collapse from interfering with graph physics).

| Prefab Name | Display Name | Cost (Gold) | Max HP | Buoyancy | Weight | Hull Foundation? | Role |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wood_floor` | Pine Float Deck (`2x2`) | `40` | `250` | `+3.0` | `1.0` | **Yes** | Primary lightweight hull deck; high buoyancy-to-cost ratio. |
| `wood_wall` | Pine Bulwark (`2x2`) | `30` | `220` | `+0.5` | `1.0` | No | Cheap arrow screen & gunwale cover. |
| `wood_logwall` | Corewood Hull Log (`4m`) | `65` | `450` | `+4.5` | `1.5` | **Yes** | Heavy timber pontoon; high buoyancy + durable keel. |
| `wood_beam` | Timber Crossbeam (`2m`) | `20` | `180` | `+1.0` | `0.5` | No | Low-cost structural bridge tying pontoons together. |
| `darkwood_wall` | Tarred Darkwood Bulkhead | `95` | `650` | `+1.5` | `2.0` | No | Tarred mid-tier armor wall; strong vs bows. |
| `stone_wall_2x1` | Stone Citadel Bastion | `140` | `1100` | `0.0` | `4.5` | No | Heavy bunker armor — requires solid wood/corewood buoyancy underneath! |
| `blackmarble_floor` | Black Marble Armored Deck | `180` | `1400` | `+1.0` | `4.0` | **Yes** | High-HP armored gun deck; heavy weight penalty if over-stacked. |
| `piece_shieldgenerator` | Dvergr Ward Bubble | `320` | `600` | `0.0` | `3.5` | No | Generates temporary dome shield intercepting incoming projectiles (capped `1` per team). |
| `piece_turret` | Auto-Ballista Turret | `360` | `550` | `0.0` | `3.5` | No | Automated siege turret targeting enemy raft structures (capped `1` per team; ammo-limited). |

**Graph Algorithm (`RaftStructuralGraph.cs` — pure C#, zero Unity runtime dependency, 100% xUnit-tested)**:
1. **Nodes & Edges**: Each placed piece registers `(PieceId, TeamId, PrefabName, PosX, PosY, PosZ, MaxHp, CurrentHp, BuoyancyScore, WeightScore, IsHullFoundation, TouchRadius)`. Two pieces on the same team form an undirected structural edge if their 3D center distance `<= (a.TouchRadius + b.TouchRadius)` (typically `2.65m` for `2x2` tiles, `3.6m` for `4m` corewood logs).
2. **Pre-Flood Validation**: During Build Phase, the HUD continuously displays the team's live **Buoyancy Margin** (`TotalBuoyancy` vs `TotalWeight`, plus warning badge if `NetBuoyancy < 0` or `HullFoundations == 0` or disconnected floating islands exist).
3. **Damage & BFS Component Evaluation**:
   - When an enemy attack hits a raft piece (`WearNTear.RPC_Damage` Harmony prefix/postfix on server):
     - Apply authoritative damage, credit attacker `+1 Gold` per `3` damage dealt (via `FloodEconomyEngine`), and check if piece HP `<= 0`.
   - On piece destruction:
     - Remove node from graph; run BFS across all remaining nodes of `teamId` to extract connected components $C_1, C_2, \dots, C_k$.
     - For each component $C_i$:
       - Compute `hasHull = C_i.Any(p => p.IsHullFoundation)`
       - Compute `netBuoyancy = Sum(p.BuoyancyScore) - Sum(p.WeightScore)`
       - **Sink Rule**: If `!hasHull || netBuoyancy < 0f`, mark every piece in $C_i$ as **Sunk**!
     - Server destroys all sunk piece ZDOs (`zdo.SetOwner(sessionId); ZDOMan.instance.DestroyZDO(zdo)`), broadcasts `VF_RaftSinkEvent(teamId, sunkPositions[], reason)` so all clients spawn splash VFX (`vfx_water_splash` + timber shatter audio) and see the enemy superstructure catastrophically collapse into the tide!
   - **Build-End Check**: The moment Flood Rise completes, `EvaluateAllTeams()` runs once; any poorly engineered stone fortress without enough wooden pontoons immediately sinks at round start (classic GMod Flood comedy!).

#### 2.2.4 Water Hazard, Zero-ZDO Serpents & `[P]` Emergency Basalt Bomb
- **Freezing / Serpent Water DPS**:
  - Server checks every alive participant at `4 Hz` (`0.25s` tick): if `playerPos.y < CurrentWaterY - 0.15f` and player is NOT standing on a solid raft piece or active `FloatingTerrain` pad, deal `6.25` damage per tick (`25.0 HP/s` via `HitData` frost/chop damage, bypassing the weapon-only PvP firewall).
  - Clients show an icy/crimson water-hazard vignette + heartbeat audio + prompt: `"[P] Throw Basalt Bomb!"`.
- **Zero-ZDO Prowling Serpents (`DynamicWaterController.cs`)**:
  - During Flood & Fight phases, each client spawns `2` visual-only **`Serpent`** / **`BonemawSerpent`** meshes cloned inside an inactive holder with `ZNetView.m_forceDisableInit = true` (stripping `ZNetView`, `ZSyncTransform`, `BaseAI`, `Character`, `MonsterAI`, `Rigidbody`).
  - Driven deterministically by a lightweight sinusoidal orbital path around the flooded basin (`CurrentWaterY - 0.6f`), banking toward submerged players for thrilling atmospheric terror at **0 ZDO network cost**.
- **`[P]` Emergency `BombLava` Basalt Bomb**:
  - In Classic/Team/Practice Flood, pressing `[P]` throws/triggers a `BombLava` projectile (`1` free charge per round; refillable in Shop for `150 Gold`, `20s` cooldown).
  - Upon touching `CurrentWaterY`, the server spawns a temporary **`FloatingTerrain`** basalt rock pad (`vf_round_piece = true`, `vf_basalt_pad = true`, TTL = **`8.0s`**) that bobs gently on the water surface, giving a dunked Viking an 8-second stepping stone to sprint and leap onto a teammate's raft (or mount a desperate board onto an enemy raft!).
  - At `6.0s` the pad flashes/cracks visually, and at `8.0s` the server cleanly destroys its ZDO.

---

### 2.3 Architecture B — Drakkar Ship Wars (GMod *Pirate Ship Wars* on Live Deep Ocean)

```mermaid
flowchart LR
    A["OceanLocatorService<br/>Scan NW Quadrant<br/>WorldGenerator.GetHeight < 10f<br/>220m Clear Radius (Y=30m)"] --> B["EnvMan.SetDebugWind<br/>Deterministic Crosswind<br/>Spawn 2 Real Ships<br/>Drakkar or Karve"]
    B --> C["Deck Broadside Catapults<br/>2-3 per Ship (Local Anchor Sync)<br/>Auto-Loaded BombSiege Payloads"]
    C --> D["Multi-Zone Ship Engine<br/>Hull HP | 2 Mast Stages<br/>Rudder Integrity | Powder Keg"]
    D --> E["Boarding & Utility<br/>SpearChitin Harpoon Pulls<br/>Powder Keg (-40% Hull)<br/>[P] 2.5s Deck Plank Repair"]
    E --> F["Ship Sunk -> Victory<br/>ResetDebugWind + ZDO Cleanup"]
```

#### 2.3.1 Guaranteed Open-Ocean Pocket Scanner (`OceanLocatorService.cs`)
- Scans the NW coexistence sector `X ∈ [-5200, -3000]`, `Z ∈ [3000, 5200]` using `WorldGenerator.instance.GetHeight(x, z)`:
  1. **Coarse Pass**: Tests candidate centers every `128m` where `GetHeight(cx, cz) < 10f` (well below sea level `Y = 30f`, guaranteeing deep open ocean with zero shoals).
  2. **Clearance Verification Pass**: Samples concentric rings (`r = 40, 80, 120, 160, 200, 220m` at `16` azimuth angles = `96` points) and requires **all 96 points** to satisfy `GetHeight(x, z) < 10f`.
  3. **Deterministic Fallback**: If an extreme modded seed has no `220m` pocket inside the primary NW window, widens search within NW quadrant `(-6500..-2200, +2200..+6500)` and caches the verified `(centerX, centerZ)` for the world seed so subsequent rounds start instantaneously (`< 1 ms`).
- **Wind Lock**: Calls `EnvMan.instance.SetDebugWind(windAngle, windIntensity)` (default `90°`, `0.65f` intensity) when the round begins so both crews have reliable, balanced sailing wind, and restores vanilla wind via `EnvMan.instance.ResetDebugWind()` on round end or mod disable.

#### 2.3.2 Ships, Broadside Catapults & Naval Arsenal (`DrakkarShipEngine.cs`)
- **Configurable Ship Class**: Host picks **`VikingShip_Ashlands` (Drakkar)** (default, spacious boarding deck, `2500` Hull HP, `3` broadside catapults per side / staggered deck mounts) or **`Karve`** (agile fast skirmish, `1200` Hull HP, `2` deck catapults) in `[F7]` Host Menu or `/flood ship drakkar|karve`.
- **Spawn Positioning**: Red Ravens ship spawns at `(OceanCenterX - 65m, 30.0f, OceanCenterZ)` facing East/North-East; Blue Wolves ship spawns at `(OceanCenterX + 65m, 30.0f, OceanCenterZ)` facing West/South-West, both tagged `vf_round_piece = true` and `vf_ship_team = 1|2`.
- **Deck-Mounted Broadside `Catapult`s**:
  - Uses vanilla Valheim 1.0 `Catapult` prefabs (`vf_round_piece = true`, `vf_ship_catapult = true`) positioned at predefined local-space deck mount offsets `(localPos, localRot)` relative to each ship's `Transform`.
  - Because `Catapult` has its own `Rigidbody`, `DrakkarShipEngine` sets `rb.isKinematic = true` while mounted and updates world position/rotation each `FixedUpdate` via `shipTransform.TransformPoint(localOffset)` / `shipTransform.rotation * localRot` on the ship's ZDO owner — eliminating deck sliding and physics explosion while preserving interactive aiming and firing!
  - Auto-loads **`BombSiege`** explosive payloads on a configurable reload cycle (`6.0s` default) so gunners focus on leading waves and timing broadsides instead of inventory micromanagement.
- **Personal Naval Kit**:
  - `BowHuntsman` or `CrossbowArbalest` (for sniping helmsmen & gunners)
  - **`SpearChitin` (Abyssal Harpoon)**: Reels enemy sailors off their deck into the ocean OR briefly latches ships within `28m` to pull them into boarding range!
  - `SwordSilver` + `ShieldBanded` (configurable tier) for melee boarding fights.

#### 2.3.3 Multi-Zone Ship Integrity Model (`DrakkarShipEngine.cs`)
Every hit against a team ship (`WearNTear.RPC_Damage` on the ship's `WearNTear`, plus hit-point projection into ship local space `ship.transform.InverseTransformPoint(hit.m_point)`) routes damage into four tactical zones:

| Ship Zone | Local-Space Hit Volume | Default HP (Drakkar / Karve) | Gameplay Effect When Damaged / Destroyed |
| --- | --- | --- | --- |
| **1. Hull Integrity** | Entire ship below `localY < 2.2f` (default fallback) | `2500` / `1200` | Reaching `0 HP` sinks/destroys the ship (`VF_ShipSunk`) -> instant round win for opposing fleet! |
| **2. Mast & Sail Rigging (2 Stages)** | Vertical mast cylinder `localY >= 2.2f`, `|localX| <= 2.5f`, `|localZ| <= 3.0f` | `600` per stage (`1200` total) / `350` per stage | **Stage 1 Destroyed**: Caps `Ship.m_speed` from `Full` -> `Half`. **Stage 2 Destroyed**: Caps `Ship.m_speed` -> `Slow` (enforced via Harmony postfix on `Ship.UpdateControls` / `Ship.SetControls`). |
| **3. Rudder Assembly** | Stern quadrant `localZ <= -6.5f` (Drakkar) / `-3.2f` (Karve) | `450` / `250` | Below `50%` Rudder HP, ship steering turn rate is halved (`0.5x` rudder responsiveness); at `0%`, steering drops to `0.25x` until repaired. |
| **4. Below-Deck Powder Keg** | Interactive/destructible barrel cluster tucked in mid-stern hold (`vf_powder_keg = true`) | `200` / `150` | **Boarding Sabotage Objective!** If an enemy boarder reaches the hold and smashes or ignites the Powder Keg, it detonates (`vfx_siege_explosion`), dealing **40% instant Max Hull HP catastrophe** (`-1000` on Drakkar / `-480` on Karve) + knocks nearby sailors skyward + broadcasts a dramatic horn alert! (1 keg per ship per round). |

#### 2.3.4 `[P]` Deck Plank Repair
- Pressing **`[P]`** while standing on your own team's ship deck begins a **`2.5s` Deck Plank Repair** channel (`15s` personal cooldown; plays hammer SFX + HUD circular progress bar).
- Taking damage or moving `> 2.0m` cancels the channel (without triggering full cooldown — `3s` interrupt penalty).
- Completing the channel sends `VF_PlankRepairRequest` to server, restoring **`+12%` Hull HP**, **`+20%` Rudder HP**, and **`+1` Mast Stage** (if below full and Hull > `30%`), rewarding coordinated crews who assign a repair Viking while gunners and swordsmen fight off boarders.

---

## 3. Game Modes, Economy & Built-In Arenas

### 3.1 Four Playable Modes (`FloodGameMode`)

| Mode | Enum Value | Players | Phase Flow | Combat Rules |
| --- | --- | --- | --- | --- |
| **1. Classic Flood** | `FloodGameMode.ClassicFlood` | `2–16` (FFA) | `90s` Build -> `15s` Flood Rise -> `180s` Fight -> `15s` Payout | **0 direct player weapon damage** (`FloodDamageFirewall` zeros player-vs-player weapon hits!). Only enemy raft pieces take weapon damage. Victory goes to last Viking(s) surviving above water. |
| **2. Team Flood** | `FloodGameMode.TeamFlood` | `2–16` (`2–4` Teams) | `105s` Shared Build -> `15s` Flood Rise -> `180s` Fight -> `15s` Payout | Each team shares an expanded dry-dock build bay & **pooled Team Gold Chest** (all teammates build on the same raft; gold rewards split `70%` team chest / `30%` personal weapon allowance). Last team with an alive Viking wins. |
| **3. Drakkar Ship Wars** | `FloodGameMode.DrakkarWars` | `2–16` (Red Ravens vs. Blue Wolves) | `20s` Fleet Prep -> `300s` Naval Battle -> `15s` Payout | Full PvP melee/ranged/harpoon boarding enabled; `Catapult` broadsides damage ships & sailors; Multi-Zone Ship Integrity + Powder Keg sabotage + `[P]` Deck Plank Repair. Respawn on own deck (`12s` timer) while your ship floats; **sink the enemy ship to win!** |
| **4. Practice Dockyard** | `FloodGameMode.PracticeDockyard` | `1+` (Solo / Co-op Practice) | Configurable Build (`60s` or instant `/flood ready`) -> Flood -> Fight | Spawns **1–3 AI Rival Rafts** (pre-built templates using real `WearNTear` pieces registered in `RaftStructuralGraph`) manned by animated **AI Rival Crew Bots** (`FloodBotController`) firing arcing arrows/bombs at your raft so 1 player can test designs, buoyancy, and combat solo! Also supports Solo Drakkar Practice vs an AI enemy ship. |

### 3.2 Persistent Match Haldor Gold Economy (`FloodEconomyEngine.cs`)
All Gold accounting is **100% server-authoritative** and integer-exact (using a remainder accumulator for damage-to-gold so partial hits never lose Gold):

| Economic Event | Default Value (`FloodBalance.json`) | Notes |
| --- | --- | --- |
| `StartingGold` | `500` Gold | Granted at match start (match consists of `N` configurable rounds, default `5`). |
| `DamagePerGold` | `+1 Gold` per `3` structural damage dealt | Applies to enemy raft pieces in Flood and enemy ship Hull/Mast/Rudder/Keg in Drakkar Wars. |
| `SurvivalGoldAmount` / `IntervalSec` | `+15 Gold` every `10s` survived afloat | Rewards staying dry & outlasting rivals during Fight Phase. |
| `RoundWinBonus` | `+200 Gold` | Awarded to winning player or each member of the winning team. |
| `ParticipationFloorGold` | `+75 Gold` (if player ends round `< 200` Gold) | Anti-snowball catch-up guarantee so eliminated players can always build a seaworthy raft next round. |
| `BuildPhaseDismantleRefund` | `100%` during Build Phase (`0%` once Flood starts) | Encourages creative raft iteration without punishing misclicks. |

#### Haldor Shop Catalog (`[N]` Shop Modal)
Items persist across rounds within the same match (weapons/utility stay unlocked once bought, or configurable per-round consumables):

| Item ID | Valheim Prefab | Category | Cost (Gold) | Mode Availability | Tactical Purpose |
| --- | --- | --- | --- | --- | --- |
| `bow_crude` | `Bow` | Weapon | `0` (Starter) | Flood | Basic starter bow + infinite `ArrowWood` during Fight Phase. |
| `bow_huntsman` | `BowHuntsman` | Weapon | `220` | Flood / Drakkar | Faster draw & higher structural DPS (`ArrowFire` / `ArrowIron`). |
| `bow_draugr` | `BowDraugrFang` | Weapon | `420` | Flood | High-tier structural shredder (`ArrowObsidian`). |
| `crossbow_arbalest` | `CrossbowArbalest` | Weapon | `520` | Flood / Drakkar | Devastating single-shot keel breaker (`BoltBlackmetal`) — snaps corewood pontoons cleanly. |
| `staff_fireball` | `StaffFireball` | Siege Weapon | `680` | Flood | Splash explosive mortar (rebalanced Eitr regen inside Flood) — punishes tightly packed stone rafts. |
| `axe_bronze` | `AxeBronze` | Boarding Tool | `150` | Flood / Drakkar | High chop multiplier against timber pontoons & powder kegs. |
| `spear_harpoon` | `SpearChitin` | Utility | `260` | Flood / Drakkar | Pulls enemy Vikings off their rafts or tethers Drakkars together. |
| `bomb_lava_refill` | `BombLava` | Utility | `150` | Flood | Grants `+1` extra `[P]` Emergency Basalt Bomb charge (`FloatingTerrain` pad). |
| `bomb_ooze` | `BombOoze` | Siege Utility | `180` | Flood | Area hazard forcing enemy gunners off upper decks. |

### 3.3 Balance Profiles (`FloodProfileManager.cs`)
- Default balance lives in `BepInEx/config/ValheimFlood/FloodBalance.json` (auto-generated on first run with all economy, piece buoyancy/weight/HP, phase timers, water DPS, and Drakkar ship zone HP fields).
- Host commands & `[F7]` Host Menu support named presets:
  - `/flood profile save <name>` -> writes `BepInEx/config/ValheimFlood/profiles/<name>.json`
  - `/flood profile load <name>` -> hot-loads profile & broadcasts summary to lobby
  - `/flood profile list` -> prints available profiles (`classic_default`, `turbo_chaos`, `ironclad_siege`, plus custom saved profiles)

### 3.4 Three Built-In Embedded Sky Basins (`Arena/DefaultArenas/*.blueprint`)
Every built-in basin is authored in the suite's standard PlanBuild `.blueprint` format (`#Name`, `#Creator`, `#Description`, `#Category`, `#Center`, `#SNAP`, `#PIECES`), embedded via `<EmbeddedResource>`, and **strictly audited by `BasinBlueprintValidationTests.cs`** for:
- **Zero disallowed prefabs** (no `Player`, `Spawner`, `Portal`, `Ward`, `BossStone`, `TombStone`, `ItemDrop`, or persistence-polluting prefabs; strict static architectural prefab allowlist).
- **Compact `<= 2×2` zone bounding box** (`|x| <= 46m`, `|z| <= 46m`).
- **Valid build-pad clearance** (4 dedicated dry-dock build bays at symmetric quadrants with clear sightlines and no overlapping spectator geometry).

| Basin File | Theme & Dimensions | Layout & Tactical Identity |
| --- | --- | --- |
| `MeadhallBasin.blueprint` | Classic Meadows Timber Dry-Dock (`72m × 72m`) | 4 symmetrical corner timber dry-dock cradles (`14m × 14m` each), raised stone sea-wall walkway for eliminated spectators, warm wall-sconce lighting, clean open water sightlines — ideal default arena for Classic & Team Flood. |
| `DvergrAtoll.blueprint` | Mistlands Black Marble & Copper Lagoon (`84m × 84m`) | 4 outer Dvergr harbor slips facing a central broken marble lighthouse spire that provides tactical cover against `CrossbowArbalest` snipers; illuminated by Dvergr lanterns (`piece_dvergr_lantern`). |
| `AshlandsCaldera.blueprint` | Ashlands Grausten Volcanic Crater (`88m × 88m`) | High-contrast Grausten bastion walls, dramatic lava-lit brazier rim, elevated observation balcony, and twin central basalt arches creating close-quarters siege lanes for late-match `StaffFireball` & `piece_turret` showdowns. |

---

## 4. Complete Project File Tree & Build Configuration

### 4.1 Repository Structure (`/Users/nharder/Desktop/Games/valheim-mods/valheim-flood`)

```text
valheim-flood/
├── .github/
│   └── workflows/
│       └── ci.yml                          # PR/push build+test + daily AppID 896660 hook regression
├── .gitignore
├── CHANGELOG.md
├── nuget.config                            # Dual NuGet feeds (nuget.org + nuget.bepinex.dev)
├── README.md
├── ValheimFlood.sln
├── packaging/
│   ├── icon.png                            # 256x256 Thunderstore icon
│   ├── manifest.json                       # UTF-8 without BOM
│   └── thunderstore.toml
├── scripts/
│   └── package.sh                          # Builds Release, runs tests, emits dist/ValheimFlood-1.0.0.zip + .sha256
├── src/
│   └── ValheimFlood/
│       ├── ValheimFlood.csproj             # net48, pinned Valheim 1.0 matrix, EmbeddedResource blueprints
│       ├── Plugin.cs                       # BepInEx entrypoint, Harmony init, headless gate, mutex teardown
│       ├── Core/
│       │   ├── FloodEnums.cs               # Modes, Phases, Teams, ShipClass, ShipZone, SinkReason
│       │   ├── FloodModels.cs              # RaftPieceSpec, TeamState, PlayerMatchState, ShipZoneState, RpcDtos
│       │   ├── RaftStructuralGraph.cs      # Server-authoritative BFS connected-component & buoyancy engine
│       │   └── FloodEconomyEngine.cs       # Integer-exact Gold ledger, damage carry, team treasury, shop validation
│       ├── Config/
│       │   ├── FloodConfig.cs              # BepInEx hotkeys (F7/N/O/P), sector coords, server toggles
│       │   ├── FloodBalanceConfig.cs       # JSON-serializable economy, piece stats, phase timers, ship zone HP
│       │   └── FloodProfileManager.cs      # Built-in presets + /flood profile save|load|list
│       ├── Arena/
│       │   ├── FloodBasinManager.cs        # Blueprint parser, sky basin spawn, scaffold drop, ZDOMan teardown
│       │   ├── DynamicWaterController.cs   # Instanced WaterVolume + LiquidSurface rise, water DPS, zero-ZDO Serpents, BombLava FloatingTerrain
│       │   ├── OceanLocatorService.cs      # NW-quadrant WorldGenerator.GetHeight 220m deep-ocean scanner + EnvMan wind lock
│       │   └── DefaultArenas/
│       │       ├── MeadhallBasin.blueprint
│       │       ├── DvergrAtoll.blueprint
│       │       └── AshlandsCaldera.blueprint
│       ├── Combat/
│       │   ├── FloodBuildAndShopService.cs # Build-phase piece placement/refund, ZDO tagging, Haldor Shop loadout grants
│       │   ├── FloodDamageFirewall.cs      # Harmony WearNTear/Character damage arbitration (0 PvP in Flood, Drakkar boarding PvP)
│       │   ├── DrakkarShipEngine.cs        # Ship spawn, deck Catapult sync, 4-zone ship damage, Mast speed caps, Powder Keg, [P] Plank Repair
│       │   └── CharacterSnapshotService.cs # Crash-safe inventory/pos/stats snapshot + SavePlayerProfile/TombStone/Skills.OnDeath locks
│       ├── Match/
│       │   ├── FloodStateMachine.cs        # Authoritative round lifecycle, mutex guard, /flood & flood_* CLI, disconnect handling
│       │   ├── FloodRpcBus.cs              # VF_* ZRoutedRpc registration, PlatformUserID normalization, state broadcast
│       │   └── FloodBotController.cs       # PracticeDockyard AI rival rafts (real WearNTear) + animated AI crew firing arcing arrows/bombs
│       └── UI/
│           ├── FloodHudOverlay.cs          # Phase timer, WaterY depth bar, live Raft Buoyancy meter / Ship 4-zone HUD, [P] cooldown, [O] Scoreboard
│           ├── FloodHostMenuModal.cs       # [F7] zero-console host control panel (Mode, Arena/Ship, Bots, Profiles, Start/Stop)
│           └── FloodShopModal.cs           # [N] Haldor Gold Shop (Weapons, Raft Specials, Utility Refills, live Gold balance)
└── tests/
    └── ValheimFlood.Tests/
        ├── ValheimFlood.Tests.csproj       # net8.0, Mono.Cecil 0.11.6, xunit 2.9.2
        ├── HookCheckTests.cs               # Full Mono.Cecil Valheim 1.0 Harmony + CIL audit + ZDO allowlist + zero-reflection check
        ├── RaftStructuralGraphTests.cs     # Buoyancy math, BFS split-sinking, hull-foundation loss, heavy stone overload
        ├── FloodEconomyAndModesTests.cs    # Gold carry accuracy, team treasury split, shop refunds, Drakkar zone state math, mutex guard
        └── BasinBlueprintValidationTests.cs# Embedded resource load, prefab allowlist, bounding box, build-bay clearance
```

### 4.2 Exact `nuget.config`
```xml
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
    <add key="BepInEx" value="https://nuget.bepinex.dev/v3/index.json" />
  </packageSources>
</configuration>
```

### 4.3 Exact `src/ValheimFlood/ValheimFlood.csproj`
```xml
<Project>
  <Import Project="Sdk.props" Sdk="Microsoft.NET.Sdk" />

  <PropertyGroup>
    <TargetFramework>net48</TargetFramework>
    <AssemblyName>ValheimFlood</AssemblyName>
    <RootNamespace>ValheimFlood</RootNamespace>
    <Version>1.0.0</Version>
    <LangVersion>latest</LangVersion>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    <Nullable>enable</Nullable>
    <Deterministic>true</Deterministic>
    <GenerateAssemblyInfo>true</GenerateAssemblyInfo>
    <TreatWarningsAsErrors>false</TreatWarningsAsErrors>

    <!-- Resolve Valheim 1.0 Managed DLLs from MANAGED_DIR or shared workspace cache -->
    <ManagedDir Condition="'$(ManagedDir)' == '' and '$(MANAGED_DIR)' != ''">$(MANAGED_DIR)</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == ''">$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
  </PropertyGroup>

  <ItemGroup>
    <AssemblyAttribute Include="System.Runtime.CompilerServices.InternalsVisibleTo">
      <_Parameter1>ValheimFlood.Tests</_Parameter1>
    </AssemblyAttribute>
  </ItemGroup>

  <ItemGroup>
    <PackageReference Include="BepInEx.Core" Version="5.4.21" PrivateAssets="all" />
    <PackageReference Include="HarmonyX" Version="2.10.2" PrivateAssets="all" />
    <PackageReference Include="JotunnLib" Version="2.30.3" ExcludeAssets="build;buildTransitive" PrivateAssets="all" />
    <PackageReference Include="BepInEx.AssemblyPublicizer.MSBuild" Version="0.4.3" PrivateAssets="all" />
    <PackageReference Include="BepInEx.Analyzers" Version="1.0.8" PrivateAssets="all" />
    <PackageReference Include="Microsoft.NETFramework.ReferenceAssemblies" Version="1.0.3" PrivateAssets="all" />
  </ItemGroup>

  <Target Name="ValidateManagedDir" BeforeTargets="ResolveAssemblyReferences">
    <Error Condition="!Exists('$(ManagedDir)/assembly_valheim.dll')"
           Text="Valheim 1.0 Managed DLLs not found at '$(ManagedDir)'. Run scripts/fetch-valheim-managed.sh or set MANAGED_DIR." />
  </Target>

  <ItemGroup Condition="Exists('$(ManagedDir)/assembly_valheim.dll')">
    <Reference Include="assembly_valheim" HintPath="$(ManagedDir)/assembly_valheim.dll" Publicize="true" Private="false" />
    <Reference Include="assembly_utils" HintPath="$(ManagedDir)/assembly_utils.dll" Publicize="true" Private="false" />
    <Reference Include="assembly_guiutils" HintPath="$(ManagedDir)/assembly_guiutils.dll" Publicize="true" Private="false" />
    <Reference Include="gui_framework" HintPath="$(ManagedDir)/gui_framework.dll" Publicize="true" Private="false" Condition="Exists('$(ManagedDir)/gui_framework.dll')" />
    <Reference Include="assembly_lux" HintPath="$(ManagedDir)/assembly_lux.dll" Private="false" />
    <Reference Include="Splatform" HintPath="$(ManagedDir)/Splatform.dll" Publicize="true" Private="false" Condition="Exists('$(ManagedDir)/Splatform.dll')" />
    <Reference Include="UnityEngine" HintPath="$(ManagedDir)/UnityEngine.dll" Private="false" />
    <Reference Include="UnityEngine.CoreModule" HintPath="$(ManagedDir)/UnityEngine.CoreModule.dll" Private="false" />
    <Reference Include="UnityEngine.AudioModule" HintPath="$(ManagedDir)/UnityEngine.AudioModule.dll" Private="false" />
    <Reference Include="UnityEngine.PhysicsModule" HintPath="$(ManagedDir)/UnityEngine.PhysicsModule.dll" Private="false" />
    <Reference Include="UnityEngine.UI" HintPath="$(ManagedDir)/UnityEngine.UI.dll" Private="false" />
    <Reference Include="UnityEngine.UIModule" HintPath="$(ManagedDir)/UnityEngine.UIModule.dll" Private="false" />
    <Reference Include="UnityEngine.InputLegacyModule" HintPath="$(ManagedDir)/UnityEngine.InputLegacyModule.dll" Private="false" />
    <Reference Include="UnityEngine.AnimationModule" HintPath="$(ManagedDir)/UnityEngine.AnimationModule.dll" Private="false" />
    <Reference Include="UnityEngine.IMGUIModule" HintPath="$(ManagedDir)/UnityEngine.IMGUIModule.dll" Private="false" />
    <Reference Include="UnityEngine.TextRenderingModule" HintPath="$(ManagedDir)/UnityEngine.TextRenderingModule.dll" Private="false" />
    <Reference Include="UnityEngine.ParticleSystemModule" HintPath="$(ManagedDir)/UnityEngine.ParticleSystemModule.dll" Private="false" Condition="Exists('$(ManagedDir)/UnityEngine.ParticleSystemModule.dll')" />
    <Reference Include="UnityEngine.ImageConversionModule" HintPath="$(ManagedDir)/UnityEngine.ImageConversionModule.dll" Private="false" Condition="Exists('$(ManagedDir)/UnityEngine.ImageConversionModule.dll')" />
    <Reference Include="Unity.TextMeshPro" HintPath="$(ManagedDir)/Unity.TextMeshPro.dll" Private="false" />
    <Reference Include="com.rlabrecque.steamworks.net" HintPath="$(ManagedDir)/com.rlabrecque.steamworks.net.dll" Private="false" Condition="Exists('$(ManagedDir)/com.rlabrecque.steamworks.net.dll')" />
    <Reference Include="netstandard" HintPath="$(ManagedDir)/netstandard.dll" Private="false" Condition="Exists('$(ManagedDir)/netstandard.dll')" />
  </ItemGroup>

  <Target Name="UseValheimNetStandard" AfterTargets="ImplicitlyExpandDesignTimeFacades" Condition="Exists('$(ManagedDir)/netstandard.dll')">
    <ItemGroup>
      <ReferencePath Remove="@(ReferencePath)" Condition="'%(Filename)' == 'netstandard' and '%(FullPath)' != '$([System.IO.Path]::GetFullPath(`$(ManagedDir)/netstandard.dll`))'" />
      <ReferencePath Include="$(ManagedDir)/netstandard.dll" Private="false" />
      <ReferencePath Remove="@(ReferencePath)" Condition="'%(Filename)' == 'mscorlib' and Exists('$(ManagedDir)/mscorlib.dll')" />
      <ReferencePath Include="$(ManagedDir)/mscorlib.dll" Private="false" Condition="Exists('$(ManagedDir)/mscorlib.dll')" />
    </ItemGroup>
  </Target>

  <ItemGroup>
    <EmbeddedResource Include="Arena/DefaultArenas/MeadhallBasin.blueprint" />
    <EmbeddedResource Include="Arena/DefaultArenas/DvergrAtoll.blueprint" />
    <EmbeddedResource Include="Arena/DefaultArenas/AshlandsCaldera.blueprint" />
  </ItemGroup>

  <Import Project="Sdk.targets" Sdk="Microsoft.NET.Sdk" />
</Project>
```

### 4.4 Exact `tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj`
```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>
    <RollForward>LatestMajor</RollForward>
    <LangVersion>latest</LangVersion>
    <Nullable>enable</Nullable>
    <IsPackable>false</IsPackable>
    <NoWarn>$(NoWarn);NU1702</NoWarn>
    <ManagedDir Condition="'$(ManagedDir)' == '' and '$(MANAGED_DIR)' != ''">$(MANAGED_DIR)</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
  </PropertyGroup>

  <Target Name="ValidateManagedDir" BeforeTargets="ResolveAssemblyReferences">
    <Error Condition="'$(ManagedDir)' == '' or !Exists('$(ManagedDir)/assembly_valheim.dll')"
           Text="Valheim 1.0 Managed DLLs not found at '$(ManagedDir)'. Run scripts/fetch-valheim-managed.sh or set MANAGED_DIR." />
  </Target>

  <ItemGroup>
    <PackageReference Include="BepInEx.BaseLib" Version="5.4.20" />
    <PackageReference Include="HarmonyX" Version="2.10.2" />
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.11.1" />
    <PackageReference Include="Mono.Cecil" Version="0.11.6" />
    <PackageReference Include="xunit" Version="2.9.2" />
    <PackageReference Include="xunit.runner.visualstudio" Version="2.8.2">
      <IncludeAssets>runtime; build; native; contentfiles; analyzers; buildtransitive</IncludeAssets>
      <PrivateAssets>all</PrivateAssets>
    </PackageReference>
  </ItemGroup>

  <ItemGroup Condition="Exists('$(ManagedDir)/UnityEngine.CoreModule.dll')">
    <Reference Include="UnityEngine" HintPath="$(ManagedDir)/UnityEngine.dll" Private="false" Condition="Exists('$(ManagedDir)/UnityEngine.dll')" />
    <Reference Include="UnityEngine.CoreModule" HintPath="$(ManagedDir)/UnityEngine.CoreModule.dll" Private="false" />
  </ItemGroup>

  <ItemGroup>
    <ProjectReference Include="..\..\src\ValheimFlood\ValheimFlood.csproj" />
  </ItemGroup>
</Project>
```

---

## 5. Valheim 1.0 Harmony Patch Manifest & API Guardrails

### 5.1 Non-Negotiable Valheim 1.0 Guardrails Checklist
Every worker MUST obey these verified Valheim 1.0 contracts (checked statically by `HookCheckTests.cs`):
1. **`Hoverable` (3 methods)**: Any custom `Hoverable` (e.g., Powder Keg sabotaging prompt, Team Gold Chest) implements `GetHoverText()`, `GetHoverName()`, AND `Vector3 GetHoverOffset()`.
2. **`ZInput` right-stick getters**: `ZInput.GetJoyRightStickX()` and `ZInput.GetJoyRightStickY()` are **parameterless**.
3. **`Character.Message`**: Always uses the **5-argument** overload `(MessageHud.MessageType, string, int, Sprite, bool)`.
4. **`ZoneSystem.GetZone`**: Strictly 2D `Vector2s` `(X, Z)` — NW sector `(-4096, Y, 4096)` guarantees horizontal zone isolation from all sibling mods and world spawn.
5. **Peer / Player Identity**: `peer.m_socket.GetHostName()` returns `"Steam_<id64>"` (`PlatformUserID`). Normalize via a single helper `FloodRpcBus.NormalizePeerId(string raw)` everywhere.
6. **Broadcast RPC Target**: Always use `ZRoutedRpc.Everybody` (`0L`).
7. **Headless & Server Authority**:
   - Gate `Plugin.Awake()` UI/visual setup with `!GUIManager.IsHeadless()`.
   - Gate all match authority logic with `ZNet.instance != null && ZNet.instance.IsServer()` (never rely on `ZNet.IsDedicated()`).
8. **Zero Reflection in Tests**: `HookCheckTests.cs` loads `ValheimFlood.dll` and `Managed/*.dll` strictly via `Mono.Cecil 0.11.6`.

### 5.2 Complete Harmony Patch Table (Static Cecil Verified)

| Patch Class | Valheim 1.0 Target Type & Method | Exact Signature / Binding | Purpose |
| --- | --- | --- | --- |
| `FloodDamageFirewall` | `WearNTear.RPC_Damage` | `(long sender, HitData hit)` | Intercepts raft, basin-static, ship-zone, and Powder Keg damage; blocks friendly-fire/basin-wall damage; feeds `RaftStructuralGraph` & `DrakkarShipEngine`; awards damage Gold. |
| `FloodDamageFirewall` | `WearNTear.UpdateSupport` | `()` | Skips vanilla structural collapse on `vf_raft_piece` ZDOs (delegated exclusively to `RaftStructuralGraph`). |
| `FloodDamageFirewall` | `Character.Damage` | `(HitData hit)` | In `ClassicFlood` / `TeamFlood` / `PracticeDockyard`, **zeros all player-vs-player weapon damage** while allowing water hazard DPS (`vf_water_dps`) & self fall/drown damage. In `DrakkarWars`, allows enemy boarding PvP and blocks team friendly fire. |
| `FloodBuildAndShopService` | `Player.PlacePiece` | `(Piece piece, Vector3 pos, Quaternion rot, bool doAttack)` | During Build Phase, verifies player is inside their team's build bay, deducts Gold server-side/preview-side, tags placed ZDO (`vf_raft_piece`, `vf_owner_team`, `vf_round_piece`), and registers node in `RaftStructuralGraph`. Blocks placement during Fight Phase. |
| `FloodBuildAndShopService` | `Player.RemovePiece` | `()` | During Build Phase, allows dismantling only own/team raft pieces with `100%` Gold refund; blocks dismantling static basin pieces or enemy rafts. |
| `DrakkarShipEngine` | `Ship.UpdateControls` | `(float dt)` | Enforces Mast Stage speed caps (`Full` -> `Half` -> `Slow`) and Rudder turn-rate penalties on active Drakkar Wars ships. |
| `CharacterSnapshotService` | `Game.SavePlayerProfile` | `(bool setLogoutPoint, bool force)` | Blocks saving ephemeral Flood/Drakkar loadouts or deaths to `.fch` while match is active. |
| `CharacterSnapshotService` | `Skills.OnDeath` | `()` | Prevents survival skill loss during party rounds. |
| `CharacterSnapshotService` | `Player.CreateTombStone` | `()` | Prevents spawning loot tombstones on sky basin or ocean floor. |
| `FloodBasinManager` | `EnvMan.GetCurrentEnvironment` | `()` | Overrides weather/lighting inside Sky Basin (`Y >= 5400m`) for crisp readable daytime/torchlit visibility across all clients. |
| `FloodHudOverlay` | `EnemyHud.UpdateHuds` | `(Player player, Sadle sadle, float dt)` | Cleanly renders team-colored Viking markers & suppresses stray ambient mob bars during matches. |
| `FloodStateMachine` | `Chat.InputText` | `()` | Parses `/flood ...` host & player chat commands cleanly. |

---

## 6. Network Protocol (`VF_*` RPCs & `vf_*` ZDO Allowlist)

### 6.1 `ZRoutedRpc` Message Table

| RPC Name | Direction | Payload (`ZPackage`) | Authority / Frequency |
| --- | --- | --- | --- |
| `VF_MatchState` | Server -> `Everybody` | `mode, phase, roundNum, maxRounds, phaseEndUnix, arenaOrShipName, teamCount` | On phase change + late-join sync |
| `VF_WaterState` | Server -> `Everybody` | `currentWaterY, targetWaterY, riseRate, isFloodActive` | Phase change + `2 Hz` during Flood Rise |
| `VF_EconomySync` | Server -> Peer / `Everybody` | `peerId, personalGold, teamGold, unlockedItemCsv, totalScore` | On purchase, refund, damage tick (`2 Hz` batched), round end |
| `VF_BuoyancySync` | Server -> `Everybody` | `teamId, pieceCount, hullCount, totalBuoyancy, totalWeight, isAfloat` | On piece place/remove/destroy |
| `VF_RaftSinkEvent` | Server -> `Everybody` | `teamId, sinkReason, sunkCount, posX/Y/Z[]` | On BFS structural sink |
| `VF_ShopPurchaseReq` | Client -> Server | `itemId` | On `[N]` shop click |
| `VF_UtilityTriggerReq` | Client -> Server | `utilityKind (BasaltBomb|PlankRepair), aimPosX/Y/Z` | On `[P]` press |
| `VF_ShipZoneSync` | Server -> `Everybody` | `teamId, hullHp, hullMax, mastStagesLeft, mastHp, rudderHp, kegIntact` | On ship hit / repair (`<= 4 Hz`) |
| `VF_PowderKegBoom` | Server -> `Everybody` | `victimTeamId, saboteurName, worldPosX/Y/Z` | On Powder Keg detonation |
| `VF_HostCommandReq` | Client -> Server | `command, arg1, arg2` | Host-validated (steam peer allowlist / local host) from `[F7]` modal |
| `VF_ScoreboardSync` | Server -> `Everybody` | `rowCount, [peerId, name, teamId, gold, dmgDealt, roundsWon, alive]` | On `[O]` open / round end / `1 Hz` |

### 6.2 Strict `vf_*` ZDO Key Allowlist (Audited by `HookCheckTests.cs`)
Every call to `ZDO.Set(string, ...)` in `ValheimFlood.dll` MUST use only keys from this allowlist:
- `vf_round_piece` (`bool`) — Universal teardown tag on every spawned basin piece, scaffold, raft piece, basalt pad, ship, catapult, and powder keg.
- `vf_basin_static` (`bool`) — Indestructible sky basin wall/floor/spectator architecture.
- `vf_dock_scaffold` (`bool`) — Temporary dry-dock build cradle destroyed when Flood Rise finishes.
- `vf_raft_piece` (`bool`) — Player/bot raft piece tracked by `RaftStructuralGraph`.
- `vf_owner_team` (`int`) — Owning team ID (`1..4`, or `100+` for AI practice rafts).
- `vf_piece_id` (`int`) — Unique `RaftStructuralGraph` node identifier.
- `vf_basalt_pad` (`bool`) — Temporary 8s `FloatingTerrain` pad from `[P]` `BombLava`.
- `vf_ship_team` (`int`) — Drakkar/Karve owning team (`1 = Red Ravens`, `2 = Blue Wolves`).
- `vf_ship_catapult` (`bool`) — Deck-mounted kinematic broadside `Catapult`.
- `vf_powder_keg` (`bool`) — Below-deck Drakkar sabotage objective weakpoint.

---

## 7. Parallel Subagent Implementation Waves (Strict Non-Overlapping File Ownership)

Following the workspace parallel-execution rule, implementation executes in **2 tightly synchronized waves**: **Wave 1** launches **5 parallel subagents (`VF-1` through `VF-5`)** with zero overlapping files; **Wave 2** performs coordinator integration, verification, packaging, submodule registration, and release.

### 7.1 Wave 1 — 5 Parallel Subagents

#### Worker `VF-1`: Core Domain, Structural Buoyancy Graph, Economy & Config
- **Exclusive File Ownership**:
  - `src/ValheimFlood/Core/FloodEnums.cs`
  - `src/ValheimFlood/Core/FloodModels.cs`
  - `src/ValheimFlood/Core/RaftStructuralGraph.cs`
  - `src/ValheimFlood/Core/FloodEconomyEngine.cs`
  - `src/ValheimFlood/Config/FloodConfig.cs`
  - `src/ValheimFlood/Config/FloodBalanceConfig.cs`
  - `src/ValheimFlood/Config/FloodProfileManager.cs`
- **Deliverables**:
  - Pure C# domain models and enums (zero Unity/Valheim runtime calls inside `RaftStructuralGraph` and `FloodEconomyEngine` so xUnit tests execute directly on `net8.0` without Unity stubs!).
  - Full BFS connected-component decomposition (`EvaluateTeam`, `RemovePieceAndEvaluate`, `GetTeamSummary`) supporting `CostGold`, `MaxHp`, `BuoyancyScore`, `WeightScore`, `IsHullFoundation`, and configurable adjacency radius.
  - Integer-exact `FloodEconomyEngine` with remainder carry (`DamageRemainder`), survival tick payout, win bonus, participation floor, Team Flood shared treasury, and build-phase 100% dismantle refunds.
  - BepInEx config bindings for `MenuKey = F7`, `ShopKey = N`, `ScoreboardKey = O`, `UtilityKey = P`, NW sector constants `(-4096, 5600, 4096)`, JSON `FloodBalanceConfig` loader/saver, and `FloodProfileManager` (`save`/`load`/`list` + 3 built-in presets).

#### Worker `VF-2`: Sky Basin, Dynamic Water, Ocean Locator & 3 Embedded Blueprints
- **Exclusive File Ownership**:
  - `src/ValheimFlood/Arena/FloodBasinManager.cs`
  - `src/ValheimFlood/Arena/DynamicWaterController.cs`
  - `src/ValheimFlood/Arena/OceanLocatorService.cs`
  - `src/ValheimFlood/Arena/DefaultArenas/MeadhallBasin.blueprint`
  - `src/ValheimFlood/Arena/DefaultArenas/DvergrAtoll.blueprint`
  - `src/ValheimFlood/Arena/DefaultArenas/AshlandsCaldera.blueprint`
- **Deliverables**:
  - PlanBuild `.blueprint` embedded resource parser + `FloodBasinManager` spawning sky basin at `(-4096, 5600, 4096)`, dry-dock build pads (`vf_dock_scaffold`), spectator balconies, `EnvMan` sky-arena lighting override, and ownership-claiming `ZDOMan.DestroyZDO` full teardown for all `vf_round_piece` ZDOs.
  - `DynamicWaterController` managing instanced `WaterVolume` + `LiquidSurface` elevation interpolation (`BasinFloorY - 2.0f` -> `BasinFloorY + 6.5f`), `25 HP/s` submerged player water hazard tick, zero-ZDO (`ZNetView.m_forceDisableInit`) circling `Serpent` / `BonemawSerpent` visual predators, and `[P]` `BombLava` -> 8-second wave-bobbing `FloatingTerrain` pad spawning/despawning.
  - `OceanLocatorService` scanning NW quadrant `(-5200..-3000, +3000..+5200)` via `WorldGenerator.instance.GetHeight(x, z)` for a verified `220m`-radius deep-ocean pocket (`height < 10f`), caching per seed, and locking/restoring wind via `EnvMan.instance.SetDebugWind` / `ResetDebugWind`.
  - Three handcrafted, richly detailed, blueprint-test-compliant `.blueprint` basins (`MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`).

#### Worker `VF-3`: Build/Shop Service, Damage Firewall, Drakkar Multi-Zone Ship Engine & Character Sandboxing
- **Exclusive File Ownership**:
  - `src/ValheimFlood/Combat/FloodBuildAndShopService.cs`
  - `src/ValheimFlood/Combat/FloodDamageFirewall.cs`
  - `src/ValheimFlood/Combat/DrakkarShipEngine.cs`
  - `src/ValheimFlood/Combat/CharacterSnapshotService.cs`
- **Deliverables**:
  - `FloodBuildAndShopService`: Harmony hooks on `Player.PlacePiece` / `Player.RemovePiece` enforcing build-bay bounds, piece cap, Gold cost/refund, `vf_raft_piece` ZDO tagging, `m_noSupportWear = true`, and Haldor Shop item/ammo granting.
  - `FloodDamageFirewall`: Harmony hooks on `WearNTear.RPC_Damage`, `WearNTear.UpdateSupport`, and `Character.Damage`. Enforces **0 direct player weapon damage** in Classic/Team/Practice Flood (weapons damage enemy raft pieces only!), allows boarding PvP & harpoon hits in Drakkar Wars, protects `vf_basin_static` architecture, and routes structural damage into `RaftStructuralGraph` + `FloodEconomyEngine`.
  - `DrakkarShipEngine`: Spawns Red Ravens & Blue Wolves `VikingShip_Ashlands` (Drakkar) or `Karve`, mounts `2–3` kinematic deck-synced broadside `Catapult`s auto-loaded with `BombSiege`, evaluates 4-zone hits (Hull HP, 2 Mast Stages capping `Ship.Speed` `Full -> Half -> Slow` via `Ship.UpdateControls`, Rudder turn-rate penalty, below-deck `vf_powder_keg` 40% Hull catastrophe), and runs `[P]` `2.5s` Deck Plank Repair (`15s` CD).
  - `CharacterSnapshotService`: Pre-match inventory/position/health/stamina snapshot & clean restore, plus Harmony locks on `Game.SavePlayerProfile(bool, bool)`, `Skills.OnDeath`, and `Player.CreateTombStone`.

#### Worker `VF-4`: Match State Machine, RPC Bus, Practice AI Bots & UI Modals
- **Exclusive File Ownership**:
  - `src/ValheimFlood/Match/FloodStateMachine.cs`
  - `src/ValheimFlood/Match/FloodRpcBus.cs`
  - `src/ValheimFlood/Match/FloodBotController.cs`
  - `src/ValheimFlood/UI/FloodHudOverlay.cs`
  - `src/ValheimFlood/UI/FloodHostMenuModal.cs`
  - `src/ValheimFlood/UI/FloodShopModal.cs`
- **Deliverables**:
  - `FloodStateMachine`: Authoritative state machine (`Idle`, `Lobby`, `Build`, `FloodRise`, `Fight`, `RoundEnd`, `MatchOver`) across all 4 `FloodGameMode`s, `"ValheimPartyMods.ActiveGamemode" = "Flood"` mutex acquisition/release, `/flood` & `flood_*` commands, late-joiner spectator routing, and disconnect cleanup.
  - `FloodRpcBus`: Registers all `VF_*` RPCs on `ZRoutedRpc.instance`, normalizes `"Steam_<id64>"` peer IDs, validates host permissions, and broadcasts compact `ZPackage` payloads using `ZRoutedRpc.Everybody`.
  - `FloodBotController`: Powers `PracticeDockyard` — spawns 1–3 destructible AI Rival Rafts built from real `WearNTear` pieces registered in `RaftStructuralGraph` plus animated visual AI Viking crew bots firing arcing arrows/bombs at the player's raft (and AI enemy ship broadsides in Drakkar practice).
  - Clean, zero-GC-friendly IMGUI/Jötunn HUD & modals (guarded by `!GUIManager.IsHeadless()`):
    - `FloodHudOverlay`: Top phase timer + water depth bar, live Raft Buoyancy gauge (or Drakkar 4-Zone Hull/Mast/Rudder/Keg status panel), `[P]` Utility cooldown icon, `[O]` Scoreboard overlay, and `EnemyHud.UpdateHuds` team-tag patch.
    - `FloodHostMenuModal` (`[F7]`): Zero-console 1-click host control panel (Mode selector, Basin / Ship class selector, AI Bot count, Balance Profile selector, Start / Skip Build / Stop Match).
    - `FloodShopModal` (`[N]`): Haldor Gold Shop with live personal/team Gold display, category tabs (Weapons, Siege, Utility), and 1-click buy.

#### Worker `VF-5`: xUnit + `Mono.Cecil 0.11.6` Static Audit Suite & Thunderstore Packaging
- **Exclusive File Ownership**:
  - `tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj`
  - `tests/ValheimFlood.Tests/HookCheckTests.cs`
  - `tests/ValheimFlood.Tests/RaftStructuralGraphTests.cs`
  - `tests/ValheimFlood.Tests/FloodEconomyAndModesTests.cs`
  - `tests/ValheimFlood.Tests/BasinBlueprintValidationTests.cs`
  - `packaging/manifest.json`
  - `packaging/thunderstore.toml`
  - `packaging/icon.png` (256×256 PNG asset)
  - `README.md`
  - `CHANGELOG.md`
- **Deliverables**:
  - `HookCheckTests.cs`:
    - Verifies every `[HarmonyPatch]` in compiled `ValheimFlood.dll` resolves to an exact target type + method + parameter signature in fetched Valheim 1.0 `Managed/*.dll` via `Mono.Cecil 0.11.6`.
    - Walks every CIL instruction in `ValheimFlood.dll` and asserts every `assembly_*` / `UnityEngine*` type, method, and field reference resolves cleanly.
    - Asserts **zero `System.Reflection` loading of `assembly_valheim.dll`** in tests.
    - Asserts every `ZDO.Set(string, ...)` literal key in `ValheimFlood.dll` is in the strict `vf_*` allowlist.
    - Asserts every custom `Hoverable` implements all 3 Valheim 1.0 methods (`GetHoverText`, `GetHoverName`, `GetHoverOffset`), `Character.Message` uses 5 arguments, `ZInput.GetJoyRightStickX/Y` are parameterless, and `ZNet.IsDedicated()` is never called.
  - `RaftStructuralGraphTests.cs`: Unit tests covering buoyancy surplus/deficit, heavy stone fortress collapsing without timber pontoons, bridge-cut splitting a raft into 1 floating half + 1 sinking half, hull-foundation loss sinking an entire deck, and multi-team isolation.
  - `FloodEconomyAndModesTests.cs`: Unit tests covering `StartingGold = 500`, `+1g / 3 dmg` remainder carry across fractional hits, `+15g / 10s` survival ticks, `+200g` win bonus, participation floor, Team Flood treasury split, build-phase 100% refund, Drakkar Mast/Rudder/Powder Keg (-40% Hull) state transitions, and cross-mod mutex rejection.
  - `BasinBlueprintValidationTests.cs`: Loads all 3 embedded `.blueprint` resources (`MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`) and verifies syntax, zero disallowed prefabs, `<= 88m` bounding footprint, minimum piece count, and clear 4-quadrant build bays.
  - Complete Thunderstore metadata (`manifest.json` UTF-8 without BOM, `thunderstore.toml`, 256×256 `icon.png`, comprehensive `README.md` and `CHANGELOG.md`).

---

### 7.2 Wave 2 — Coordinator Integration, Verification Gate & Release Pipeline

After all 5 Wave-1 subagents complete and report back, the coordinator executes:
1. **Wire Root & Entrypoint Files**:
   - Create `src/ValheimFlood/ValheimFlood.csproj`, `src/ValheimFlood/Plugin.cs`, `ValheimFlood.sln`, `nuget.config`, `.gitignore`, `.github/workflows/ci.yml` (push/PR + daily AppID `896660` hook regression), and `scripts/package.sh`.
   - Reconcile any cross-module method signatures between `VF-1..VF-4` cleanly so there are `0` warnings and `0` errors.
2. **Mandatory Pre-Completion Verification Gate**:
   - Ensure `.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll` is present (`./scripts/fetch-valheim-managed.sh` if missing).
   - Run `dotnet build src/ValheimFlood/ValheimFlood.csproj -c Release` -> **must succeed with `0` errors and `0` warnings**.
   - Run `dotnet test tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj -c Release` -> **100% pass**, including full `Mono.Cecil 0.11.6` Harmony target + CIL `assembly_*` audit + ZDO allowlist + blueprint validation.
3. **Thunderstore Packaging**:
   - Run `./scripts/package.sh` to generate:
     - `dist/ValheimFlood-1.0.0.zip` (forward slashes `/`, root `manifest.json` UTF-8 without BOM, `README.md`, `CHANGELOG.md`, `icon.png`, `plugins/ValheimFlood.dll`)
     - `dist/ValheimFlood-1.0.0.zip.sha256`
4. **GitHub Repository, Submodule & `v1.0.0` Release**:
   - Create GitHub repo `NickHarder/valheim-flood`.
   - Initialize, commit, tag `v1.0.0`, and push `valheim-flood` to `origin main` + `v1.0.0`.
   - Publish GitHub Release `v1.0.0` attaching `dist/ValheimFlood-1.0.0.zip` and `dist/ValheimFlood-1.0.0.zip.sha256`.
   - Register `valheim-flood` as a git submodule inside `/Users/nharder/Desktop/Games/valheim-mods` (and update root `README.md` / `scripts/party-mods.sh` / `Makefile` in a follow-up integration step if requested).

---

## 8. Edge-Case & Fault-Tolerance Matrix

| Failure / Edge Case | Mitigation Built Into `ValheimFlood v1.0.0` |
| --- | --- |
| **Player disconnects mid-round** | Server removes peer from active roster, marks their team alive-count immediately, and re-evaluates win condition; client's `.fch` was never overwritten because `Game.SavePlayerProfile` stayed blocked during the match. |
| **Host shuts down or crashes mid-match** | `Plugin.OnDestroy` releases `"ValheimPartyMods.ActiveGamemode"`, restores `EnvMan.ResetDebugWind()`, restores local character snapshot, and runs `ZDOMan` cleanup for `vf_round_piece` ZDOs; on next server boot, any orphan `vf_round_piece` ZDO in the NW sky sector is auto-swept on `ZNetScene.Awake`. |
| **Player builds floating pieces or heavy stone without wood pontoons** | Live HUD Buoyancy meter warns in real time during Build Phase; at Flood Rise completion `RaftStructuralGraph.EvaluateAllTeams()` immediately sinks any disconnected/negative-buoyancy cluster cleanly with splash VFX. |
| **Another suite mod (`PropHunt` or `TTT`) is already active** | `FloodStateMachine.TryAcquireMutex()` checks `AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode")`; prints clear chat notice (`"[ValheimFlood] Cannot start: <OtherMod> is currently active."`) and stays dormant. |
| **Catapult slides off pitching Drakkar deck** | `DrakkarShipEngine` pins mounted `Catapult` rigidbodies kinematic and updates world transforms from ship-local anchors on the ship owner's `FixedUpdate`. |
| **Extreme modded seed has islands in primary NW ocean window** | `OceanLocatorService` expands its `WorldGenerator.GetHeight` ring scan automatically inside the NW quadrant (`-6500..-2200, +2200..+6500`) until a verified `220m` deep-ocean pocket (`height < 10f`) is found and cached. |
| **Late joiner connects during active Fight Phase** | Server sends `VF_MatchState` + `VF_WaterState`, snapshots the late joiner's character safely, and teleports them (`distantTeleport: false` once zone loaded) to the elevated spectator walkway (Flood) or assigns them to the smaller fleet crew (Drakkar Wars) for the next respawn/round. |
| **Headless dedicated Linux server startup** | `!GUIManager.IsHeadless()` guards all HUD, modal, `WaterVolume` shader/mesh visuals, and zero-ZDO visual `Serpent` cloning; server still runs full `CurrentWaterY` math, water DPS, `RaftStructuralGraph`, `DrakkarShipEngine`, `FloodEconomyEngine`, and `FloodStateMachine`. |

---

## 9. Definition of Done (`v1.0.0` Acceptance Gate)

- [ ] `dotnet build src/ValheimFlood/ValheimFlood.csproj -c Release` passes with **`0` errors and `0` warnings**.
- [ ] `dotnet test tests/ValheimFlood.Tests/ValheimFlood.Tests.csproj -c Release` passes **100%** (all unit tests + `Mono.Cecil 0.11.6` Harmony hook & CIL reference audit + ZDO allowlist + embedded blueprint validation).
- [ ] Zero hotkey collisions with Prop Hunt (12), TTT (10), and reserved Deathrun (4) (`F7`, `N`, `O`, `P`).
- [ ] Zero spatial overlap with sibling arenas (`(-4096, 5600, 4096)` sky basin & NW deep-ocean scan).
- [ ] Cross-mod `"ValheimPartyMods.ActiveGamemode" = "Flood"` mutex enforced and tested.
- [ ] All 4 game modes (`ClassicFlood`, `TeamFlood`, `DrakkarWars`, `PracticeDockyard`) implemented and selectable via `[F7]` Host Menu and `/flood` CLI.
- [ ] All 3 embedded blueprints (`MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`) validated cleanly.
- [ ] `dist/ValheimFlood-1.0.0.zip` + `.sha256` built with forward slashes and UTF-8 without BOM `manifest.json`.
- [ ] GitHub repository `NickHarder/valheim-flood` created, submodule registered, `v1.0.0` tagged, pushed, and GitHub Release published.
