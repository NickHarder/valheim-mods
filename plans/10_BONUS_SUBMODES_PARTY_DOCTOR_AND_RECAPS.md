# Phase-3 Track 3 — Bonus Party Submodes, `/party doctor`, Comeback Crown Rules & Shareable Recaps

> **Companion Roadmap:** [`plans/MASTER_ROADMAP_PHASE3.md`](./MASTER_ROADMAP_PHASE3.md)  
> **Target Milestones:** **M3** (`ValheimFlood v1.2.0`), **M4** (`ValheimDeathrun v1.2.0`), **M5** (`ValheimPartyHub v1.1.0`)  
> **Runtime Target:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`, `Mono.Cecil 0.11.6`)  
> **Hard Coexistence Invariant:** **ZERO new default `ConfigEntry<KeyCode>` hotkeys** (the exact **31-key** 5-mod coexistence matrix remains untouched), **ZERO `Queue<T>`** in `UseValheimNetStandard` projects (`ValheimFlood`, `ValheimDeathrun`), **ZERO ZDO writes** in `ValheimPartyHub`, and strict mod-prefixed RPC channels (`DR_*`, `VF_*`, `PHUB_*`).

---

## Table of Contents

1. [Executive Summary & Cross-Mod Contracts](#1-executive-summary--cross-mod-contracts)
2. [`ValheimDeathrun v1.2.0` — `RunicSpleef` & `HotPotato` Submodes](#2-valheimdeathrun-v120--runicspleef--hotpotato-submodes)
   - [2.1 Enum, Command Alias Cleanup & `PartyHubBridge` Registration](#21-enum-command-alias-cleanup--partyhubbridge-registration)
   - [2.2 `RunicSpleef` — Pure-C# Simulation, Server/Client Sync, Controls & AI 2.0](#22-runicspleef--pure-c-simulation-serverclient-sync-controls--ai-20)
   - [2.3 `HotPotato` (`Cursed Surtling Core`) — Simulation, Sync, Controls, VFX & AI 2.0](#23-hotpotato-cursed-surtling-core--simulation-sync-controls-vfx--ai-20)
   - [2.4 `DeathrunBalanceData` Schema v3 Extensions, RPCs & UI Integration](#24-deathrunbalancedata-schema-v3-extensions-rpcs--ui-integration)
3. [`ValheimFlood v1.2.0` — `RagnarokArmada` Co-op Naval Horde Survival](#3-valheimflood-v120--ragnarokarmada-co-op-naval-horde-survival)
   - [3.1 Enum, `PartyHubBridge`, Shop Gating & Single-Flagship `DrakkarShipEngine`](#31-enum-partyhubbridge-shop-gating--single-flagship-drakkarshipengine)
   - [3.2 Pure-C# `RagnarokArmadaDirector` & 5 Escalating Mythic Waves](#32-pure-c-ragnarokarmadadirector--5-escalating-mythic-waves)
   - [3.3 ZDO Hygiene, Teardown Guarantee, Friendly AI Crew & Co-op Payouts](#33-zdo-hygiene-teardown-guarantee-friendly-ai-crew--co-op-payouts)
   - [3.4 `VF_ArmadaWaveSync`, `FloodBalanceData` v3 & UI/Command Integration](#34-vf_armadawavesync-floodbalancedata-v3--uicommand-integration)
4. [`ValheimPartyHub v1.1.0` — Playlists, `/party doctor`, Comeback Rules & Recaps](#4-valheimpartyhub-v110--playlists-party-doctor-comeback-rules--recaps)
   - [4.1 `PartyVoteGenerator` (36 Maps, 3 New Submodes) & 2 New Curated Presets](#41-partyvotegenerator-36-maps-3-new-submodes--2-new-curated-presets)
   - [4.2 `/party doctor` & `[F2]` Tab 4 Preflight Diagnostics (`PHUB_PreflightPing` / `Report`)](#42-party-doctor--f2-tab-4-preflight-diagnostics-phub_preflightping--report)
   - [4.3 Admin-Synced Comeback Crown Rules (`FinalLegDoubleCrowns` & `CrownLeaderBounty`)](#43-admin-synced-comeback-crown-rules-finallegdoublecrowns--crownleaderbounty)
   - [4.4 Auto-Generated Shareable HTML & Discord Markdown Recaps (`PartyNightRecapExporter`)](#44-auto-generated-shareable-html--discord-markdown-recaps-partynightrecapexporter)
5. [Parallel Subagent File-Ownership Plan (Overnight Execution)](#5-parallel-subagent-file-ownership-plan-overnight-execution)
6. [Coexistence, API & Verification Checklist](#6-coexistence-api--verification-checklist)

---

## 1. Executive Summary & Cross-Mod Contracts

Track 3 delivers three high-replayability party gamemode expansions plus host quality-of-life & post-night shareability across the suite without adding a single default hotkey or breaking any 5-mod coexistence invariant:

| Mod | Target Version | New Content | New RPC Channels (Strict Prefix) | New ZDO Keys | New Hotkeys |
|---|---|---|---|---|---|
| `ValheimDeathrun` | `v1.2.0` | `RunicSpleef` + `HotPotato` submodes, `RunicSpleefSimulation`, `HotPotatoSimulation`, `DerbyBotBrain` Spleef/Potato AI 2.0 | `DR_SpleefTileWarn`, `DR_HotPotatoSync` (+ `DR_ObjectiveReq` opCodes `4..6`) | `0` (reuses zero-ZDO deterministic grid + `dr_basalt_pad`) | **`0`** (`[L]`/`[;]` contextual reuse) |
| `ValheimFlood` | `v1.2.0` | `RagnarokArmada` 5-wave co-op Drakkar/Karve naval horde survival, `RagnarokArmadaDirector`, `RagnarokArmadaController`, friendly AI Bosun/Gunner crew | `VF_ArmadaWaveSync` | `1` (`vf_armada_enemy`, `zdo.Persistent = false`) | **`0`** (`[N]` shop / `[P]` plank repair) |
| `ValheimPartyHub` | `v1.1.0` | 36-map `PartyVoteGenerator`, `"Ragnarok & Ruin"` & `"Arcade Chaos Sprint"` presets, `/party doctor` + `[F2]` Tab 4, `FinalLegDoubleCrowns` + `CrownLeaderBounty`, `PartyNightRecapExporter` (`.html` + `.md`) | `PHUB_PreflightPing`, `PHUB_PreflightReport` | **`0`** (strict zero-ZDO invariant) | **`0`** (`[F2]` modal + Tab 4) |

**Shared Design Rules for Overnight Execution:**
- All core simulation, wave director, analyzer, scoring, and HTML/Markdown exporter classes live under `*/Core/` as **pure C#** (zero `UnityEngine` / `BepInEx` / `Queue<T>` dependencies) so they compile into both `net48` plugin assemblies and `net8.0` xUnit test projects directly.
- Every client-facing RPC handler MUST guard its entry with `IsFromAuthoritativeServer(sender)`.
- Every server-authority runtime check MUST use `ZNet.instance != null && ZNet.instance.IsServer()` (NEVER `ZNet.IsDedicated()`).
- Every client UI/VFX/Audio/Camera hook MUST be gated behind `!GUIManager.IsHeadless()`.
- Every custom `Hoverable` MUST implement all three Valheim 1.0 methods: `GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`.

---

## 2. `ValheimDeathrun v1.2.0` — `RunicSpleef` & `HotPotato` Submodes

### 2.1 Enum, Command Alias Cleanup & `PartyHubBridge` Registration

#### 1. `ValheimDeathrun/Core/DeathrunEnums.cs`
Extend `DeathrunGameMode` and `DeathrunRole` cleanly while keeping existing numeric enum values immutable for wire compatibility:

```csharp
public enum DeathrunGameMode
{
    LokisGauntlet = 0,
    DraugrSiege = 1,
    KnockbackDerby = 2,
    RunicSpleef = 3,
    HotPotato = 4
}
```

- Keep `DeathrunPhase.DerbyActive = 9` as the active arena phase for all three sky-grid modes (`KnockbackDerby`, `RunicSpleef`, `HotPotato`) so existing HUD/firewall/spectator/kill-floor gates work with minimal branching, OR check `CurrentMode` inside `DeathrunPhase.DerbyActive` (preferred — avoids shifting `RoundEnd = 10` on the wire).
- Keep `DeathrunRole.DerbySkater = 6` as the active participant role across `KnockbackDerby`, `RunicSpleef`, and `HotPotato` (with `DeathrunRole.Spectator = 3` upon elimination) so `DeathrunCombatFirewall` and scoreboard serialization preserve backward compatibility.
- Bump `DeathrunConstants.PluginVersion = "1.2.0"`.
- Append the two new RPC channel constants to `DeathrunRpcNames` AND `DeathrunRpcNames.AllRpcNames`:
  - `public const string SpleefTileWarn = "DR_SpleefTileWarn";`
  - `public const string HotPotatoSync = "DR_HotPotatoSync";`
  - Total `DR_*` channels: `22 + 2 = 24`.

#### 2. Remove Legacy `"spleef"` Alias in `DeathrunStateMachine.ParseGameMode`
In `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs` (`ParseGameMode`, currently lines `4539–4565`):
- **Remove** `|| t.Contains("spleef")` from the `KnockbackDerby` branch!
- **Add explicit checks BEFORE the single-letter prefix fallbacks** (`t.StartsWith("d")`, `t.StartsWith("s")`, etc.):
  ```csharp
  if (t.Contains("spleef") || t.Contains("runicspleef") || t == "rs")
      return DeathrunGameMode.RunicSpleef;

  if (t.Contains("potato") || t.Contains("hotpotato") || t.Contains("surtling") || t == "hp")
      return DeathrunGameMode.HotPotato;

  if (t.Contains("siege") || t.Contains("draugr") || t.StartsWith("s"))
      return DeathrunGameMode.DraugrSiege;

  if (t.Contains("derby") || t.Contains("melon") || t.StartsWith("d"))
      return DeathrunGameMode.KnockbackDerby;

  if (t.Contains("gauntlet") || t.Contains("loki") || t.StartsWith("g") || t.StartsWith("l"))
      return DeathrunGameMode.LokisGauntlet;
  ```
- Verify `/dr start spleef [grid]`, `/dr start runicspleef [grid]`, `/dr start hotpotato [grid]`, `/dr start potato [grid]`, `/dr practice spleef`, and `/dr practice hotpotato` all route cleanly to the dedicated modes and spawn `DefaultBotCount` (min 3 in solo practice) AI participants.

#### 3. `PartyHubBridge.Register` & Console Autocomplete
Update **both** `ValheimDeathrun/Plugin.cs` (`Awake()`) and `DeathrunStateMachine.Initialize()` so the submode list is identical and never overwritten by a stale list:
```csharp
new[] { "LokisGauntlet", "DraugrSiege", "KnockbackDerby", "RunicSpleef", "HotPotato" }
```
Update `DeathrunConsoleCommand.CommandOptionList()` in `ValheimDeathrun/Plugin.cs` to add:
- `"start spleef GlacierDerbyGrid"`
- `"start spleef DeepNorthShatterRink"`
- `"start hotpotato BifrostIslandPads"`
- `"start hotpotato AshlandsMagmaDonut"`
- `"practice spleef"`
- `"practice hotpotato"`

Update `ResolveCourseForMode(DeathrunGameMode mode, string requestedCourse)` in `DeathrunStateMachine.cs`:
- For `KnockbackDerby`, `RunicSpleef`, and `HotPotato`: validate that `requestedCourse` is one of the 4 sky-grid arenas (`GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`) or a custom Derby/grid course; default to `GlacierDerbyGrid` for `KnockbackDerby`/`RunicSpleef` and `BifrostIslandPads` (or `GlacierDerbyGrid`) for `HotPotato` if unspecified or invalid.

---

### 2.2 `RunicSpleef` — Pure-C# Simulation, Server/Client Sync, Controls & AI 2.0

#### A. Arena Layout & Zero-ZDO 46-Byte Bitmask Reuse
`RunicSpleef` runs on all **4** `3 × 11 × 11` (`363`-cell) sky grids defined in Track 1 (`plans/08_MAP_AND_BIOME_EXPANSION_PACK.md`):
1. `GlacierDerbyGrid` (full `11 × 11` glacier ice + ashstone checkerboard)
2. `AshlandsMagmaDonut` (ringed `11 × 11` grid with central void pit pre-carved into initial intact bitmask)
3. `BifrostIslandPads` (clustered multi-island pads connected by `1`-tile bridges pre-carved into initial intact bitmask)
4. `DeepNorthShatterRink` (open high-slip glacial rink with perimeter choke corridors)

- All tiles spawn locally on server and clients via `DeathrunCourseManager.SpawnDerbyGridLocalDeterministic(_derbyGrid, origin)` (**0 ZDOs** per tile!).
- Any pre-carved void cells in `AshlandsMagmaDonut` / `BifrostIslandPads` / `DeepNorthShatterRink` have `cell.IsDestroyed = true` at round start and are immediately reflected in the `46`-byte `DerbyGridSimulation.ExportIntactBitmask()`.
- Every cell's HP in `RunicSpleef` is normalized to `1` (`IsAshstone` remains visual variation only, or `Ashstone` tiles get `0.70s` decay vs `0.55s` standard — keep uniform **`0.55s`** default per spec, configurable via `SpleefTileDecaySec = 0.55f` in `DeathrunBalanceData`).

#### B. Pure-C# `RunicSpleefSimulation` (`ValheimDeathrun/Core/RunicSpleefSimulation.cs`)
Pure C# (zero Unity, zero `Queue<T>`). Wraps a `DerbyGridSimulation` instance:

```csharp
namespace ValheimDeathrun.Core
{
    public sealed class SpleefDecayEntry
    {
        public int CellIndex; // (tier * Rows + row) * Cols + col
        public int Tier;
        public int Row;
        public int Col;
        public float RemainingSec;
        public float TotalSec;
    }

    public sealed class SpleefTickResult
    {
        public List<SpleefDecayEntry> NewlyTriggered { get; } = new List<SpleefDecayEntry>();
        public List<DerbyGridCell> NewlyCrumbled { get; } = new List<DerbyGridCell>();
    }

    public sealed class RunicSpleefSimulation
    {
        public const float DefaultTileDecaySec = 0.55f;
        public const float DefaultChiselCooldownSec = 1.8f;
        public const float DefaultChiselRangeMeters = 4.2f;
        public const float DefaultChiselKnockbackForce = 9.5f;

        private readonly DerbyGridSimulation _grid;
        private readonly Dictionary<int, SpleefDecayEntry> _decayingByIndex = new Dictionary<int, SpleefDecayEntry>(64);
        private readonly List<int> _decayKeysScratch = new List<int>(64);
        private readonly Dictionary<string, float> _chiselCooldowns = new Dictionary<string, float>(StringComparer.OrdinalIgnoreCase);

        public float TileDecaySec { get; set; }
        public float ChiselCooldownSec { get; set; }
        public DerbyGridSimulation Grid => _grid;
        public IReadOnlyDictionary<int, SpleefDecayEntry> DecayingCells => _decayingByIndex;
    }
}
```

**Authoritative Rules:**
1. **`TriggerFootstepDecay(int tier, int row, int col, out SpleefDecayEntry entry)`**:
   - Returns `false` if out of bounds, `cell.IsDestroyed`, or `cellIndex` is already in `_decayingByIndex` (stepping again does **not** reset or double-trigger the countdown).
   - Otherwise inserts `SpleefDecayEntry { RemainingSec = TileDecaySec (0.55f), TotalSec = TileDecaySec }` and returns `true`.
2. **`Tick(float dt)`**:
   - Decrements all active `_chiselCooldowns` by `dt` (clamped at `0`).
   - Iterates `_decayingByIndex` via pre-allocated `_decayKeysScratch`; decrements `RemainingSec -= dt`.
   - When `RemainingSec <= 0f`: marks `cell.IsDestroyed = true; cell.Hp = 0;`, removes from `_decayingByIndex`, and appends to `result.NewlyCrumbled`.
3. **`TryChiselTile(string peerId, int tier, int row, int col, out DerbyGridCell chiseledCell)`**:
   - Validates normalized `peerId` cooldown `<= 0f` (`1.8s` CD), bounds, and `!cell.IsDestroyed`.
   - Immediately destroys `cell` (`cell.IsDestroyed = true; cell.Hp = 0;`), removes any pending decay timer for that cell, sets `_chiselCooldowns[normPeer] = ChiselCooldownSec` (`1.8f`), and returns `true`.
4. **Footstep Sampling on Server (`DeathrunStateMachine.TickServer`)**:
   - Every server tick during `CurrentMode == DeathrunGameMode.RunicSpleef && CurrentPhase == DeathrunPhase.DerbyActive`, sample each alive human `Player` (via ZDO position) and each alive AI bot position:
   - Convert world `(x, y, z)` to `(tier, row, col)` ONLY when the participant is within `1.35m` vertically above a tier deck (`Mathf.Abs(pos.y - tierWorldY) <= 1.35f`) so jumping players do not trigger decay mid-air until landing!
   - When `NewlyTriggered.Count > 0` or `NewlyCrumbled.Count > 0`:
     - Broadcast `DR_SpleefTileWarn` containing newly triggered `(ushort cellIndex, float durationSec)` pairs (and optionally newly chiseled cells with `durationSec = 0f` for instant shatter VFX).
     - Immediately broadcast the authoritative `46`-byte intact bitmask via `DR_MatchState` (throttled to max `15 Hz` or immediate on crumble batches) so late joiners and packet drops reconcile deterministically against the `46`-byte bitmask!
5. **Sudden Death & Victory**:
   - When `PhaseRemainingSec <= bal.DerbySuddenDeathSec` (`20s`), `AdvanceSuddenDeathRing()` continues crumbling outer rings every `2.5s`, just like `KnockbackDerby`.
   - Void fall below `DeathrunConstants.DerbyKillFloorY` (`5584f`) eliminates the player/bot -> transitions human to `DeathrunRole.Spectator`.
   - Round ends when `<= 1` alive skater remains (or timer expires -> tie-break by highest tier survived, then fewest falls / alive count).

#### C. Controls (ZERO New Hotkeys) & Client Visuals
- **`[L]` (`DeathrunConfig.ActionKey`) — Runic Frost-Pick Shove / Chisel (`1.8s` CD):**
  - Client checks local cooldown (`<= 0f`) and `LocalRole == DeathrunRole.DerbySkater`.
  - Computes target tile `1` grid cell (`3.0m`) directly ahead along horizontal camera forward (`Vector3 fwd = Player.m_localPlayer.GetLookDir(); fwd.y = 0f; fwd.Normalize();`), snaps to `(tier, row, col)`, plays `"swing_pickaxe"` / `"swing_longsword0"` animation + frost burst locally, and sends `DR_ObjectiveReq(ObjectiveOpSpleefChisel = 6, encodedCellIndex, targetWorldPos)`.
  - Server validates sender is alive `DerbySkater`, distance from sender to target cell `<= 5.2m` (prevents remote tile griefing!), and `RunicSpleefSimulation.TryChiselTile(...)`.
  - Server also checks for any rival human/bot within `3.2m` of the chiseled cell (or within a `3.5m` forward `65°` cone of the attacker) and applies a mild knockback impulse (`9.5f` horizontal + `3.5f` upward via `DR_TrapImpulse` / bot velocity impulse — zero HP damage!).
- **`[;]` (`DeathrunConfig.SecondaryKey`) — Clutch Basalt Save Pad (`1` charge per round):**
  - Reuses the exact existing `DeathrunRpcBus.SendBasaltPadRequest(worldPos, isDerbyClutch: true)` (`DR_BasaltPadReq`) and `LocalBasaltCharges` (`1` charge). Spawns a temporary `10s` `BasaltPlatform` (`dr_basalt_pad`, `zdo.Persistent = false`) under the falling player!
- **Client Warning Glow, Jitter & Tumbling Crumble Animation (`DeathrunCourseManager.cs`):**
  - On receiving `DR_SpleefTileWarn(cellIndex, durationSec)`: attaches/activates a lightweight `SpleefTileCrumbleVisual` component on the zero-ZDO tile `GameObject` in `DerbyTileObjects[cellIndex]`:
    - `0.00s..0.55s` (warning phase): pulses material emission toward bright icy-amber/crimson warning glow (`_EmissionColor`) and applies high-frequency local-position micro-jitter (`±0.06m` XZ, ramping up as `t -> 1.0`).
    - On expiry (or bitmask flip `1 -> 0`): immediately disables all `Collider`s on the tile so players fall cleanly, spawns `"vfx_ice_destroyed"` / `"vfx_RockDestroyed"` + `"sfx_ice_destroyed"` fallback, then runs a `0.45s` tumbling gravity fall (`rot += angularVel * dt; pos.y -= 14f * t * dt; scale = lerp(1, 0.1, t)`) before calling `SetActive(false)`.
    - On round reset/cleanup: resets tile transform, re-enables colliders, or destroys the grid root cleanly.

#### D. AI 2.0 (`DerbyBotBrain.cs` — `List<int>` Cursor BFS, ZERO `Queue<T>`)
Extend `DerbyBotBrain` with pure-C# `DecideRunicSpleef(...)` (keeping existing `Decide(...)` untouched for `KnockbackDerby`!):

- **New Input/Output Models:**
  - `SpleefBotDecision`: `{ int TargetRow; int TargetCol; bool ShouldChisel; int ChiselTier; int ChiselRow; int ChiselCol; bool ShouldClutchBasaltSave; float BestTileScore; }`
- **Connected-Island Solver (`ComputeConnectedSafeIslandSizes`):**
  - Uses `List<int>` frontier + integer read cursor `cursor++` (**ZERO `Queue<T>`**!).
  - Marks void cells (`IsDestroyed`) AND actively decaying cells (`decayMap[r, c] > 0`) as impassable for island connectivity.
  - Computes component size `islandSize[r, c]` for every intact non-decaying cell on `botTier`.
- **Tile Scoring Formula (`MaxBfsSteps = 4`):**
  - Danger penalty: `-1000f` for void, `-400f / max(0.1f, decayRemainingSec)` for decaying tiles (bot sprints OFF its current decaying tile immediately!).
  - Island safety bonus: `+12.0f * Math.Min(islandSize[r, c], 25)` — steers bots toward the **largest connected safe island**, avoiding `1`-tile dead-end peninsulas.
  - Open safe neighbor bonus: `+8.0f * openSafeNeighbors`.
  - Mild rival-separation & center bias (`-2.0f * distFromCenter`).
- **Tactical Bridge Chisel (`ShouldChisel`):**
  - If `chiselReady` and any rival on `botTier` is within `2` Manhattan tiles AND there is an intact tile `1` step ahead of the rival (especially a bridge tile with `<= 2` intact neighbors), sets `ShouldChisel = true` targeting that bridge cell (provided chiseling it does NOT isolate the bot onto a `<= 2`-cell island!).
- **Clutch Basalt Save:**
  - Reuses `EvaluateClutchBasaltSave(currentIntact, botTier, basaltAvailable, clutchRoll01)` (`65%` save chance on bottom tier when knocked over void).

---

### 2.3 `HotPotato` (`Cursed Surtling Core`) — Simulation, Sync, Controls, VFX & AI 2.0

#### A. Core Loop & Pure-C# `HotPotatoSimulation` (`ValheimDeathrun/Core/HotPotatoSimulation.cs`)
Pure C# (zero Unity, zero `Queue<T>`). Runs on any of the 4 sky-grid arenas (`GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`) with **tiles indestructible** (no MelonBombs, no footstep decay — terrain gaps in `AshlandsMagmaDonut` and `BifrostIslandPads` act as parkour jump hazards!).

```csharp
namespace ValheimDeathrun.Core
{
    public sealed class HotPotatoHolderState
    {
        public string PeerId { get; set; } = string.Empty;
        public float FuseRemainingSec { get; set; }
        public float FuseMaxSec { get; set; }
        public string LastPasserPeerId { get; set; } = string.Empty;
        public float PassBackImmunitySec { get; set; }
    }

    public sealed class HotPotatoPassEvent
    {
        public int ArcId { get; set; }
        public string FromPeerId { get; set; } = string.Empty;
        public string ToPeerId { get; set; } = string.Empty;
        public Vec3Data FromPos { get; set; }
        public Vec3Data ToPos { get; set; }
    }

    public sealed class HotPotatoTickResult
    {
        public List<string> EliminatedPeerIds { get; } = new List<string>();
        public bool StartedNewCycle { get; set; }
        public bool RoundComplete { get; set; }
        public string WinnerPeerId { get; set; } = string.Empty;
    }

    public sealed class HotPotatoSimulation
    {
        public const float DefaultBaseFuseMinSec = 12.0f;
        public const float DefaultBaseFuseMaxSec = 16.0f;
        public const float DefaultFuseShrinkPerCycleSec = 1.5f;
        public const float DefaultFuseFloorSec = 7.0f;
        public const float DefaultPassRangeMeters = 4.2f;
        public const float DefaultPassBackImmunitySec = 0.75f;
        public const float DefaultHolderSpeedBoost = 0.18f; // +18% sprint boost
        public const int DualCorePlayerThreshold = 7;

        public int CycleIndex { get; private set; }
        public IReadOnlyList<HotPotatoHolderState> ActiveHolders => _holders;
    }
}
```

**Authoritative Rules:**
1. **Holder Count & Selection (`StartNextCycle(IReadOnlyList<string> alivePeerIds)`):**
   - If `alivePeerIds.Count <= 1`: sets `RoundComplete = true`, `WinnerPeerId = alivePeerIds.Count == 1 ? alivePeerIds[0] : string.Empty`.
   - `int targetCores = alivePeerIds.Count >= DualCorePlayerThreshold ? 2 : 1;`
   - Base fuse duration for cycle `c` (`0`-based):
     ```csharp
     float rolledBase = BaseFuseMinSec + ((float)_rng.NextDouble() * (BaseFuseMaxSec - BaseFuseMinSec));
     float fuseSec = Math.Max(FuseFloorSec, rolledBase - (FuseShrinkPerCycleSec * CycleIndex));
     ```
     (Cycle 0: `12s..16s`; Cycle 1: `10.5s..14.5s`; Cycle 2: `9.0s..13.0s`; ... clamped at floor `7.0s`).
   - Picks `targetCores` distinct random alive participants (avoiding picking the same holder twice in a row when `alivePeerIds.Count > targetCores`).
   - **Resets Smoke Juke Dash charges (`1` per fuse cycle)** for all alive participants on every new cycle!
2. **Passing the Cursed Core (`TryPassCore(string fromPeerId, string toPeerId, Vec3Data fromPos, Vec3Data toPos, out HotPotatoPassEvent passEvt)`):**
   - Validates `fromPeerId` currently holds a Cursed Core, `toPeerId` is alive and does NOT already hold a Cursed Core.
   - Validates `Vec3Data.Distance(fromPos, toPos) <= PassRangeMeters` (`4.2m`, with small `0.35m` latency tolerance on server RPC validation -> `4.55m` max server acceptance).
   - Validates **pass-back immunity**: if `toPeerId == holder.LastPasserPeerId && holder.PassBackImmunitySec > 0f`, **reject** the pass (`0.75s` anti-ping-pong window)!
   - Transfers the core cleanly (preserving remaining fuse time — with a tiny floor of `Math.Max(holder.FuseRemainingSec, 0.35f)` so ultra-late clutch passes don't insta-detonate on the same frame), sets `holder.PeerId = toPeerId`, `holder.LastPasserPeerId = fromPeerId`, `holder.PassBackImmunitySec = 0.75f`, increments `ArcId`, and returns `HotPotatoPassEvent`.
3. **Smoke Juke Dash (`TryConsumeSmokeJuke(string peerId)`):**
   - Allowed ONLY for alive non-holders (`!IsHolder(peerId)`) with `smokeJukeCharges > 0` for the current fuse cycle.
   - Consumes the `1` charge for the current fuse and returns `true`; server validates and grants dash impulse + spawns `"vfx_smoke"` / smoke burst (zero damage).
4. **Fuse Expiry & Elimination (`Tick(float dt, IReadOnlyList<string> alivePeerIds)`):**
   - Decrements `PassBackImmunitySec` and `FuseRemainingSec` on each holder.
   - When `FuseRemainingSec <= 0f`:
     - Holder is eliminated with **ZERO friendly-fire splash**!
     - Server broadcasts explosion VFX at holder's position (`"vfx_fireball_explode"` + `"sfx_fireball_explode"`), transitions human holder to `DeathrunRole.Spectator` (or marks bot dead), and records elimination telemetry.
     - Removes eliminated peer from alive set; increments `CycleIndex++`.
     - If `<= 1` alive remains -> declares champion immediately (`RoundEnd`).
     - Otherwise -> lights the **next fuse immediately** via `StartNextCycle(remainingAlive)` and broadcasts `DR_HotPotatoSync`!
5. **Void Fall Safety in `HotPotato`:**
   - Falling below `DeathrunConstants.DerbyKillFloorY` (`5584f`) eliminates the player/bot immediately; if they were holding a Cursed Core, the core immediately re-ignites on a random remaining alive participant (advancing `CycleIndex++` if all cores were lost, or reassigning that core's remaining fuse with a `5.0s` minimum grace timer so the round never stalls!).

#### B. Network Sync (`DR_HotPotatoSync` & `DR_ObjectiveReq`)
- **Dedicated `DR_HotPotatoSync` (`DR_*` prefix, Server -> `ZRoutedRpc.Everybody`, guarded by `IsFromAuthoritativeServer`):**
  - Payload (`ZPackage`):
    1. `int cycleIndex`
    2. `int holderCount` (clamped `0..4`)
    3. For each holder: `string peerId`, `float fuseRemainingSec`, `float fuseMaxSec`, `float immunitySec`
    4. `bool hasPassArc` -> if true: `int arcId`, `Vector3 fromPos`, `Vector3 toPos`, `string fromPeerId`, `string toPeerId`
    5. `bool hasExplosion` -> if true: `Vector3 boomPos`, `string victimPeerId`, `string victimName`
    6. `bool localSmokeJukeReady` (or list of `usedJukePeerIds` clamped `0..32` so every client knows its exact Smoke Juke charge state cleanly!)
  - Broadcast at `4 Hz` while ticking + immediately on every Core Pass, Smoke Juke, Cycle Start, or Explosion.
- **Client -> Server Requests (reusing `DR_ObjectiveReq` with 3 new opCodes):**
  - `public const byte ObjectiveOpHotPotatoPass = 4;` — client sends `(opCode=4, int unused=0, Vector3 aimPos)` when pressing `[L]` or landing a melee tag while holding the Cursed Core; server finds the nearest valid non-holder within `4.2m` (preferring aim direction) and resolves `TryPassCore`.
  - `public const byte ObjectiveOpHotPotatoSmokeJuke = 5;` — client sends `(opCode=5, int unused=0, Vector3 dashDir)` when pressing `[;]` as a clean runner; server validates charge & `!isHolder`, applies dash impulse (`DR_TrapImpulse` with `stunSec = 0f`), and plays smoke burst.
  - `public const byte ObjectiveOpSpleefChisel = 6;` — client sends `(opCode=6, int encodedCellIndex, Vector3 cellWorldPos)` when pressing `[L]` in `RunicSpleef`.

#### C. Controls (ZERO New Hotkeys), Physics & Visual Polish
- **`+18%` Holder Sprint Speed Boost:** In `DeathrunMovementAndGadgets.ApplyModePhysics(...)`:
  - For `DeathrunGameMode.HotPotato`: `player.m_iceShoes = false` (crisp traction for juking!), `player.m_airControl = 0.65f`, `float mult = isLocalHotPotatoHolder ? 1.18f : 1.0f;`, `m_runSpeed = _origRunSpeed * mult; m_speed = _origWalkSpeed * mult;`.
- **`[L]` (`ActionKey`) OR Melee Tag (`4.2m`):**
  - Pressing `[L]` while holding the Cursed Core fires `ObjectiveOpHotPotatoPass` and triggers `"throw_bomb"` animation locally.
  - In `DeathrunCombatFirewall` (melee hit intercept on server): if `CurrentMode == DeathrunGameMode.HotPotato` and attacker is a Cursed Core holder striking a non-holder within `4.2m`, cancel all HP damage and immediately invoke `TryPassCore` + trigger `"stagger"` on the newly cursed receiver!
- **`[;]` (`SecondaryKey`) — Smoke Juke Dash (`1`-per-fuse for clean runners):**
  - Clean runners press `[;]` to dash `9.5 m/s` forward with `vfx_smoke` burst + brief `0.25s` trail. Ignored if player is currently holding the Cursed Core (HUD shows `"PASS THE CORE [L]!"`).
- **Overhead Spinning `SurtlingCore` + Quadratic-Bezier Pass Arc (client-side, zero-ZDO, `!GUIManager.IsHeadless()`):**
  - Spawns a local zero-ZDO visual clone (`ZNetView.m_forceDisableInit = true` inside `try/finally`) of `SurtlingCore` (with glowing orange point light + pulsing scale accelerating as `fuseRemainingSec <= 3.0f`) bobbing `2.35m` above every active Core holder (human OR AI bot!).
  - On new `arcId` in `DR_HotPotatoSync`: spawns a `0.28s` quadratic-Bezier fireball arc from `fromPos + up * 1.4f` through midpoint `lerp(from, to, 0.5f) + up * 2.6f` to `toPos + up * 1.4f`, triggers `"throw_bomb"` on passer and `"stagger"` on receiver (`VikingVisualCloneFactory` for bots, `Player.m_zanim.SetTrigger` for local player).
  - On `hasExplosion`: spawns `"vfx_fireball_explode"` + `"sfx_fireball_explode"` at `boomPos` with zero splash damage.

#### D. AI 2.0 (`DerbyBotBrain.DecideHotPotato` — ZERO `Queue<T>`)
Pure-C# solver in `ValheimDeathrun/Core/DerbyBotBrain.cs`:

- **Core Holder AI (`isHolder == true`):**
  - Finds nearest alive non-holder target (excluding `lastPasserPeerId` while `passBackImmunitySec > 0.05f` unless no other target exists).
  - Applies `+18%` holder speed multiplier (`DerbyBotMaxSpeed * 1.18f`).
  - **Jump-Gap Pathing:** inspects the next tile along the vector to the target; if that tile is a void gap (`IsDestroyed`) AND the tile `2` steps ahead is intact (`!IsDestroyed`), sets `ShouldJumpGap = true` (server bot physics applies upward jump velocity `9.2f` to clear `3.0m` island gaps on `BifrostIslandPads` and `AshlandsMagmaDonut`!).
  - When within `3.8m` (`<= 4.2m`) of a valid non-holder, sets `ShouldPassCore = true` and invokes server `TryPassCore` directly.
- **Clean Runner AI (`isHolder == false`):**
  - Evaluates `8` compass directions + reachable intact tiles (via `List<int>` BFS): maximizes `minDistToAnyHolder + 0.6f * openNeighborCount - 0.35f * edgePenalty`, rejecting void tiles (`-1000f`).
  - **Smoke Juke Trigger:** if `smokeJukeAvailable` and nearest active holder closes within **`5.5m`**, sets `ShouldSmokeJuke = true` along the highest-clearance safe escape vector (verifying the landing spot `4.5m` ahead is intact ground so bots never juke off the arena edge!).

---

### 2.4 `DeathrunBalanceData` Schema v3 Extensions, RPCs & UI Integration

Add backward-compatible Schema v3 fields to `DeathrunBalanceData` (`ValheimDeathrun/Config/DeathrunBalanceConfig.cs`):
- `public float SpleefDurationSec { get; set; } = 90f;` (clamped `30..240`)
- `public float SpleefTileDecaySec { get; set; } = 0.55f;` (clamped `0.25..2.0`)
- `public float SpleefChiselCooldownSec { get; set; } = 1.8f;` (clamped `0.5..6.0`)
- `public float HotPotatoFuseMinSec { get; set; } = 12.0f;` (clamped `6.0..25.0`)
- `public float HotPotatoFuseMaxSec { get; set; } = 16.0f;` (clamped `HotPotatoFuseMinSec..30.0`)
- `public float HotPotatoFuseShrinkSec { get; set; } = 1.5f;` (clamped `0.0..4.0`)
- `public float HotPotatoFuseFloorSec { get; set; } = 7.0f;` (clamped `3.0..12.0`)
- `public float HotPotatoPassRangeMeters { get; set; } = 4.2f;` (clamped `2.5..8.0`)
- `public float HotPotatoPassImmunitySec { get; set; } = 0.75f;` (clamped `0.2..2.5`)
- `public float HotPotatoHolderSpeedBoost { get; set; } = 0.18f;` (clamped `0.0..0.50`)

**UI Updates (`DeathrunHostMenuModal.cs` & `DeathrunHudOverlay.cs`):**
- Add `RunicSpleef` and `HotPotato` mode buttons to `DeathrunHostMenuModal` (paired with the 4 sky-grid selector buttons).
- In `DeathrunHudOverlay`:
  - `RunicSpleef` HUD pill: `[L] Frost-Pick Chisel (Ready / Xs)` | `[;] Clutch Basalt (1/1)` | `Tiles Intact: N/363`.
  - `HotPotato` HUD pill: dramatic pulsing fiery center-top fuse bar (`"YOU HAVE THE CURSED CORE! PASS [L] — 4.2s"` in blazing red-gold when local is holder, OR `"CLEAN RUNNER — [;] SMOKE JUKE READY | CORE HOLDER: <Name> (4.2s)"` when safe).

---

## 3. `ValheimFlood v1.2.0` — `RagnarokArmada` Co-op Naval Horde Survival

### 3.1 Enum, `PartyHubBridge`, Shop Gating & Single-Flagship `DrakkarShipEngine`

#### 1. `ValheimFlood/Core/FloodEnums.cs`
Extend `FloodGameMode`:
```csharp
public enum FloodGameMode
{
    ClassicFlood = 0,
    TeamFlood = 1,
    DrakkarWars = 2,
    PracticeDockyard = 3,
    RagnarokArmada = 4
}
```
- Bump `FloodConstants.PluginVersion = "1.2.0"`.
- Add ZDO allowlist entry in `FloodZdoKeys` AND `FloodZdoKeys.AllAllowedKeys`:
  - `public const string ArmadaEnemy = "vf_armada_enemy";`
- Add RPC constant in `FloodRpcNames`:
  - `public const string ArmadaWaveSync = "VF_ArmadaWaveSync";`

#### 2. `PartyHubBridge.Register` & Shop Mode Gating
- Update `ValheimFlood/Plugin.cs` (`Awake()`) AND `FloodStateMachine.Initialize()`:
  ```csharp
  new[] { "ClassicFlood", "TeamFlood", "DrakkarWars", "PracticeDockyard", "RagnarokArmada" }
  ```
- Update `ShopItemSpec.IsAllowedInMode(FloodGameMode mode)` in `ValheimFlood/Core/FloodModels.cs`:
  ```csharp
  public bool IsAllowedInMode(FloodGameMode mode)
  {
      return (mode == FloodGameMode.DrakkarWars || mode == FloodGameMode.RagnarokArmada)
          ? AllowInDrakkar
          : AllowInFlood;
  }
  ```
  This immediately unlocks the full `[N]` Haldor naval arsenal (arrows, crossbows, spears, chitin harpoons, Ooze/Fire/Lava bombs, meads, shields) aboard the co-op flagship with ZERO new hotkeys!

#### 3. Single-Flagship Support in `DrakkarShipEngine.cs`
Add `SpawnArmadaFlagshipServer(Vector3 oceanCenter, FloodShipClass shipClass, FloodBalanceData balance)`:
- Uses `OceanLocatorService.TryLocateDeepOceanArena(out Vector3 oceanCenter)` (`SeaLevelY = 30.0f`, `260m` NW deep-ocean arena radius, `ApplyDeterministicWind(90f, 0.65f)`).
- Spawns **Team 1's Flagship ONLY** (`RedTeamId = 1`, `_blueShip = null`, `BlueShipState = null`):
  - `FloodShipClass.Drakkar` -> `VikingShip_Ashlands` (hull HP `2800` base, scaled gently for co-op endurance) OR `FloodShipClass.Karve` -> `Karve` (`1500` hull HP for fast agile challenge).
  - Mounts **`3` auto-reloading broadside `Catapult`s** (`1` port, `1` starboard, `1` bow/stern swivel) anchored in `Ship.CustomFixedUpdate(float)` on both server and clients (`vf_ship_catapult` + `vf_round_piece`, `zdo.Persistent = false`), auto-reloading `Ammunition` (`CatapultReloadSec = 5.0f` in Armada).
  - Mounts Yardarm `GrapplingPoint` (`vf_yardarm_grapple`) for high-deck mobility / quick re-boarding if knocked overboard!
  - Below-deck Powder Keg is omitted (or decorative non-lethal) in co-op `RagnarokArmada` so accidental player AoE cannot self-detonate the co-op ship.
- All human Vikings AND friendly AI Bosun/Gunner bots are assigned to **Team 1** (`TeamId = 1`).
- `[P]` (`FloodConfig.UtilityKey`) triggers the kneeling `PlankRepair` channel (`2.5s` duration, `12s` CD in Armada, restoring `+14%` hull + `+25%` rudder + `+1` mast stage) and increments each player's `RepairsCompleted` telemetry for the `"Master Shipwright"` MVP accolade!
- `FloodDamageFirewall` in `RagnarokArmada`:
  - **Disables friendly fire** between Team 1 players, friendly AI crew, and Team 1's flagship hull/catapults (`FloodCatapultProjectileTag` + same-team player weapon immunity).
  - Allows Team 1 players, bots, and Catapults to deal full damage to `vf_armada_enemy` creatures, and allows `vf_armada_enemy` creatures to damage both Team 1 players and the flagship hull/mast/rudder!

---

### 3.2 Pure-C# `RagnarokArmadaDirector` & 5 Escalating Mythic Waves

Create `ValheimFlood/Core/RagnarokArmadaDirector.cs` (pure C#, zero Unity/BepInEx/`Queue<T>` dependencies) to drive wave pacing, enemy scaling, bounties, and win/loss resolution deterministically:

#### Wave Roster (Exact Verified Valheim 1.0 Prefabs)

| Wave | Banner Title | Exact Valheim 1.0 Prefabs Spawned | Environmental / Naval Hazard | Wave Clear Bounty (Team Treasury + Personal) |
|---|---|---|---|---|
| **Wave 1** | `"Wave 1: Jormungandr's Scouts"` | `Serpent` pack (`2 + floor(crew / 2)`, cap `5`) + `2` buoyant `CargoCrate` Supply Flotsam crates (`FlotsamCrateInteractable`) | Calm gale (`0.65`), tutorial broadside targeting | `+150g` Team + `+75g` Personal |
| **Wave 2** | `"Wave 2: Draugr Raider Flotilla"` | `Draugr` (`3 + crew`, cap `8`) + `Draugr_Ranged` (`2 + floor(crew/2)`, cap `5`) deployed from flanking boarding skiffs (`Raft` skiffs tagged `vf_armada_enemy` that pull alongside flagship) | **Odin Wind Squall** (`VF_WindSquallSync`, 5s warning -> `0.95` shifting gale) | `+200g` Team + `+100g` Personal |
| **Wave 3** | `"Wave 3: Ashen Brood & Bonemaw"` | `1` `BonemawSerpent` + `Charred_Archer` (`2 + floor(crew/2)`, cap `4`) + `Charred_Melee` (`2 + floor(crew/2)`, cap `5`) deck boarders | Burning Ashlands sky ember atmosphere (`Ashlands` / `Misty` fallback) | `+250g` Team + `+125g` Personal |
| **Wave 4** | `"Wave 4: Skies of Muspelheim"` | Twin `Gjall` (`2`, or `3` for `>= 6` players) aerial bombardment | **Maelstrom Whirlpool Eye** activated in arena center (`DrakkarShipEngine`, `55m` radius / `14m` crush eye) | `+300g` Team + `+150g` Personal |
| **Wave 5** | `"Wave 5: RAGNAROK FINALE!"` | `1` `BonemawSerpent` + `1` `FallenValkyrie` (`2` for `>= 6` players) + surfacing **`Leviathan`** breach (`FloodNavalTwistsController`, barnacles yield `+150g` + Basalt Bomb + `+10%` instant hull patch!) | Storm lightning + Leviathan breach + final stand (`90s` survival cap or full boss clear!) | **TEAM CO-OP VICTORY** (`+400g` + Full Crown Win + MVP Accolades!) |

#### Director State Machine (`RagnarokArmadaDirector`)
- **Phases inside `FloodPhase.Fight`:**
  - `Prep` (`DrakkarPrepDurationSec`, default `18s`): crew buys starting weapons/ammo in `[N]` Haldor Shop, stations broadside Catapults and helm.
  - `WaveActive` (`Wave 1..5`): spawns wave roster; advances to `WaveIntermission` (`10s` breather for `[P]` hull repairs & `[N]` shopping + Flotsam salvage) as soon as all wave creatures (`BonemawSerpent`, `Serpent`, `Draugr`, `Draugr_Ranged`, `Charred_Archer`, `Charred_Melee`, `Gjall`, `FallenValkyrie`) are slain (or Wave 5 survival timer reaches `0` with flagship afloat and `>= 1` crew alive — configurable via `ArmadaWave5SurviveCountsAsWin = true`, though clearing all Wave 5 bosses triggers immediate celebratory victory!).
  - **Loss Condition:** Flagship sinks (`RedShipState.IsSunk == true`) OR all human crewmates are dead simultaneously (while flagship is afloat, fallen human crewmates respawn on deck after `12s` or at the start of the next wave so co-op feels exhilarating rather than sitting idle for 4 minutes — unless **all** humans are simultaneously downed -> Team Wipe defeat!).
  - **Co-op Victory Condition:** Surviving/clearing Wave 5 grants a full Team 1 co-op win!

---

### 3.3 ZDO Hygiene, Teardown Guarantee, Friendly AI Crew & Co-op Payouts

#### 1. Strict Zero-Leak ZDO Tagging (`RagnarokArmadaController.cs`)
Every single creature, boarding skiff, and spawned twist prop in `RagnarokArmada` MUST pass through a single helper `TagEphemeralArmadaZdo(GameObject go, ZNetView nv)`:
```csharp
if (nv != null && nv.IsValid())
{
    ZDO zdo = nv.GetZDO();
    if (zdo != null)
    {
        zdo.Persistent = false;
        zdo.Set(FloodZdoKeys.RoundPiece, true);
        zdo.Set(FloodZdoKeys.ArmadaEnemy, true);
    }
    ActiveArmadaZdos.Add(nv.GetZDOID());
}
```
- Also sweep any secondary `Tick` summons spawned by `Gjall` within `280m` of `_oceanCenter` during teardown (`RagnarokArmadaController.CleanupAllServer()`) by claiming ownership and calling `ZNetScene.instance.Destroy(go)` / `ZDOMan.instance.DestroyZDO(zdoid)`.
- Add `FloodZdoKeys.ArmadaEnemy` to `FloodBasinManager.SweepOrphanedBasinZdosOnStartup()` so even a hard power-loss crash leaves zero lingering `BonemawSerpent`/`FallenValkyrie`/`Gjall` ZDOs in the NW ocean quadrant!
- **Boarder Deck Positioning:** Spawn `Draugr`, `Draugr_Ranged`, `Charred_Archer`, and `Charred_Melee` either directly onto flanking boarding `Raft` skiffs (`14m` off port/starboard) or onto the flagship's open deck perimeter (`±2.2m` lateral, `±4.5m` fore/aft, `+1.5m` above `ship.transform.position.y`) with `MonsterAI.SetAlerted(true)` + `SetHuntPlayer(true)` so they immediately engage the crew without sinking to the ocean floor.
- **Boundary Tether:** Every `1.0s`, any live `Serpent`/`BonemawSerpent`/`Gjall`/`FallenValkyrie` that wanders `> 240m` from the flagship is nudged back toward the ship's stern/beam so waves never soft-lock on a fleeing mob.

#### 2. Friendly AI Bosun & Gunner Crew (`DrakkarCrewTactics.cs` + `FloodBotController.cs`)
- When `CurrentMode == FloodGameMode.RagnarokArmada`:
  - If total humans `< 4`, spawn up to `Math.Min(2, 4 - humanCount)` friendly **Team 1** AI crewmates (zero-ZDO `VikingVisualCloneFactory` proxies synced via existing `VF_BotSync`!):
    1. **Bosun Bot (`"Bosun Bjorn"`):** If no human is currently controlling the flagship rudder (`!ship.HaveControllingPlayer()`), takes helm control via `DrakkarShipEngine.SetAiShipControlInput(1, steer, sailStage)` to orbit safely outside the Wave 4 Maelstrom eye (`radius > 28m`) and stay inside the `260m` arena boundary. Automatically executes kneeling `[P]` Plank Repair whenever `RedShipState.HullHp / HullMaxHp < 0.75f` (respecting `PlankRepairCooldownSec`).
    2. **Gunner Bot (`"Gunner Astrid"`):** Targets the highest-priority live armada threat (`FallenValkyrie` > `Gjall` > `BonemawSerpent` > `Serpent` > boarders) and fires an auto-reloaded broadside `Catapult` via `DrakkarShipEngine.TryFireAiBroadsideCatapult(1, starboard, targetPos)` plus engages deck boarders in melee/bow!

#### 3. Economy & `PartyHubBridge` Co-op Accolades
- **Shared + Personal Gold:**
  - Creature kills & damage award Gold via `FloodEconomyEngine` (`50%` Team 1 Treasury, `50%` Personal Gold for the killer/damager, plus full wave-clear bounty to every alive crewmate).
  - Spending in `[N]` Haldor Shop draws from Personal Gold first, then Team 1 Treasury (or Team Treasury first for shared ship supplies — keep `PersonalGold` + `TeamTreasury` fallback matching `TeamFlood` so every teammate can always afford arrows/meads!).
- **Publishing to `PartyHubBridge` (`PublishRoundCompleted`):**
  - On Wave 5 victory: **all human Team 1 players** receive `WonRound = true`, `Placement = 1` (so everyone earns full Victory Crowns in `VikingCrownLedger`!).
  - On defeat before Wave 5: `WonRound = false`, `Placement = 2` if `WavesCleared >= 3` else `Placement = 4`, ranked by `RawScore = creatureDamage + (repairs * 350f) + (kills * 120f)`.
  - **MVP Accolades:**
    - Highest damage/kills -> `"Kraken Slayer"` (`IsMvp = true` on victory or top performer).
    - Highest `[P]` Plank Repairs (`>= 2` repairs) -> `"Master Shipwright"` (awarded `IsMvp = true` when tied or dedicated co-op repair award in `VF_MatchAwardsSync`).

---

### 3.4 `VF_ArmadaWaveSync`, `FloodBalanceData` v3 & UI/Command Integration

- **`VF_ArmadaWaveSync` (`FloodRpcNames.ArmadaWaveSync`, Server -> `ZRoutedRpc.Everybody`, guarded by `IsFromAuthoritativeServer`):**
  - `ZPackage`: `int waveNumber (1..5)`, `int totalWaves (5)`, `string waveTitle`, `int enemiesRemaining`, `float waveTimerSec`, `bool isIntermission`, `byte activeHazardsBitmask` (`bit0=Squall, bit1=Maelstrom, bit2=Leviathan`), `float flagshipHullPct`, `int totalKills`, `int totalRepairs`.
- **`FloodBalanceData` Schema v3 Extensions (`FloodBalanceConfig.cs`):**
  - `public float ArmadaWaveIntermissionSec { get; set; } = 10f;` (clamped `3..30`)
  - `public float ArmadaCrewRespawnSec { get; set; } = 12f;` (clamped `3..45`)
  - `public float ArmadaEnemyScalePerPlayer { get; set; } = 0.25f;` (clamped `0.0..1.0`)
  - `public float ArmadaFlagshipHullMultiplier { get; set; } = 1.15f;` (clamped `0.5..3.0`)
  - `public bool ArmadaWave5SurviveCountsAsWin { get; set; } = true;`
- **Commands & UI:**
  - `/flood mode armada`, `/flood start armada [drakkar|karve]`, `/flood practice armada`.
  - `FloodHostMenuModal`: add `"Ragnarok Armada (Co-op)"` mode button + Drakkar/Karve selector.
  - `FloodHudOverlay`: top-center co-op wave bar (`"RAGNAROK ARMADA — WAVE 3/5: ASHEN BROOD | ENEMIES: 7 | FLAGSHIP HULL: 82%"`) + active hazard pills (`SQUALL` / `MAELSTROM` / `LEVIATHAN`) + `[N] Haldor Shop` / `[P] Plank Repair` prompts.

---

## 4. `ValheimPartyHub v1.1.0` — Playlists, `/party doctor`, Comeback Rules & Recaps

### 4.1 `PartyVoteGenerator` (36 Maps, 3 New Submodes) & 2 New Curated Presets

#### A. Complete 36-Map & Submode Filtering in `PartyVoteGenerator` (`ValheimPartyHub/Core/PartyPlaylistEngine.cs`)
Update `FilterArenasForLeg`, `IsArenaAllowedForLeg`, `GetDefaultArenasForMod`, `PickModRemixTwist`, and `PickModWildcardTwist`:

1. **`ValheimPropHunt` (9 Arenas):**
   - Fallback defaults include all built-ins plus `DeepNorthMeadhall` (`MeadowsVillage`, `BlackForestRuins`, `SwampCrypts`, `MountainStronghold`, `PlainsFulingCamp`, `MistlandsCitadel`, `AshlandsFortress`, `OceanLongshipHarbor`, `DeepNorthMeadhall`).
2. **`ValheimTTT` (8 Arenas):**
   - Fallback defaults include all 6 existing + `DeepNorthBastion`, `SunkenCatacombs`.
3. **`ValheimFlood` (6 Sky Basins + 2 Ship Classes):**
   - **Ship-based modes (`DrakkarWars` AND `RagnarokArmada`):**
     - `FilterArenasForLeg` returns `["Drakkar", "Karve"]` (strictly excluding Sky Basin maps!).
     - Twists for `RagnarokArmada`: Remix = `"StormSurge"`, Wildcard = `"ChaosWaves"` / `"HighTide"`.
   - **Basin-based modes (`ClassicFlood`, `TeamFlood`, `PracticeDockyard`):**
     - Excludes `"Drakkar"` and `"Karve"`.
     - Fallback defaults include all 6 basins: `MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`, `DeepNorthIceFjord`, `SunkenSwampCrypts`, `PlainsFulingLagoon`.
4. **`ValheimDeathrun` (13 Courses/Arenas — Strict 3-Way Submode Isolation!):**
   - **`DraugrSiege` (4 Holdouts):** matches `IsDraugrSiegeArena(arena)`:
     - Explicit names & tokens: `MeadhallHoldout`, `DeepNorthFrosthold`, plus any name containing `holdout`, `frosthold`, `siege`, `stronghold`, `bastion`, or `citadel` (when registered under `Deathrun`).
     - Fallback defaults: `["MeadhallHoldout", "DeepNorthFrosthold", "AshlandsBastionHoldout", "BlackForestWatchHoldout"]` (syncs dynamically with `GetArenas()` from `ValheimDeathrun`!).
   - **`KnockbackDerby`, `RunicSpleef`, `HotPotato` (4 Carved Sky Grids):** matches `IsSkyGridArena(arena)`:
     - Explicit names & tokens: `GlacierDerbyGrid`, `AshlandsMagmaDonut`, `BifrostIslandPads`, `DeepNorthShatterRink`, plus any name containing `derby`, `grid`, `donut`, `pads`, `rink`, `spleef`, or `potato`.
     - Fallback defaults: `["GlacierDerbyGrid", "AshlandsMagmaDonut", "BifrostIslandPads", "DeepNorthShatterRink"]`.
     - Submode-specific twists:
       - `RunicSpleef`: Remix = `"DoubleSpeed"`, Wildcard = `["ChaosMode", "Hardcore", "DoubleSpeed"]`.
       - `HotPotato`: Remix = `"ChaosMode"`, Wildcard = `["DoubleSpeed", "Hardcore", "ChaosMode"]`.
       - `KnockbackDerby`: Remix = `"AsksvinRodeo"`, Wildcard = `["DoubleSpeed", "ChaosMode", "AsksvinRodeo"]`.
   - **`LokisGauntlet` (5 Gauntlet Courses — STRICT ISOLATION!):**
     - `IsArenaAllowedForLeg("Deathrun", "LokisGauntlet", arena)` MUST return `!IsDraugrSiegeArena(trimmed) && !IsSkyGridArena(trimmed)`.
     - Fallback defaults: `["BifrostRun", "AshlandsForgeRun", "DeepNorthGlacierRun", "MistlandsSpireRun", "SwampCryptRun"]` (strictly zero Siege holdouts and zero Derby/Spleef/HotPotato grids can ever leak into a `LokisGauntlet` vote card!).

#### B. Two New Curated Presets in `PartyPlaylistEngine`
Add constants, normalization aliases, display names, and leg builders to `ValheimPartyHub/Core/PartyPlaylistEngine.cs`:

1. **`PresetRagnarokAndRuin = "RagnarokAndRuin"`** — Display Name: **`"Ragnarok & Ruin"`**
   - Aliases in `NormalizePresetId`: `"ragnarokandruin"`, `"ragnarokruin"`, `"ragnarok"`, `"ruin"`, `"deepnorth"`.
   - **5 Legs:**
     1. `PropHunt` | `Standard` | `DeepNorthMeadhall` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     2. `TTT` | `ClassicTtt` | `DeepNorthBastion` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     3. `Flood` | `RagnarokArmada` | `Drakkar` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     4. `Deathrun` | `DraugrSiege` | `DeepNorthFrosthold` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     5. `Deathrun` | `LokisGauntlet` | `MistlandsSpireRun` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
2. **`PresetArcadeChaosSprint = "ArcadeChaosSprint"`** — Display Name: **`"Arcade Chaos Sprint"`**
   - Aliases in `NormalizePresetId`: `"arcadechaossprint"`, `"arcadesprint"`, `"arcade"`, `"sprint"`, `"chaosprint"`.
   - **4 Fast Legs:**
     1. `PropHunt` | `GuessWho` | `Random` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     2. `Deathrun` | `RunicSpleef` | `GlacierDerbyGrid` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     3. `Deathrun` | `HotPotato` | `BifrostIslandPads` | `Rounds: 1` | `Bots: 0` | `Twist: ""`
     4. `Flood` | `ClassicFlood` | `MeadhallBasin` | `Rounds: 1` | `Bots: 0` | `Twist: ""`

Update `/party start` help & console autocomplete (`PartyHubCommands.cs`) to expose all 5 presets: `variety`, `chaos`, `deduction`, `ragnarok`, `arcade`.
Update `PartyHubModal.cs` `CanonicalMods` fallback lists (`Flood`: add `RagnarokArmada` + 3 new basins; `Deathrun`: add `RunicSpleef`, `HotPotato` + new grids/courses; `PropHunt`: add `DeepNorthMeadhall`; `TTT`: add `DeepNorthBastion`, `SunkenCatacombs`).

---

### 4.2 `/party doctor` & `[F2]` Tab 4 Preflight Diagnostics (`PHUB_PreflightPing` / `Report`)

#### A. Exact 2 New `PHUB_*` RPC Channels (Zero ZDO Writes!)
Add to `PartyHubRpcNames` (`ValheimPartyHub/Core/PartyHubEnums.cs`) and register in `PartyHubRpc.RegisterRpcs()`:
- `public const string PreflightPing = "PHUB_PreflightPing";` — **Server -> `ZRoutedRpc.Everybody`** (`int requestId, string payloadJson`), strictly guarded by `IsFromAuthoritativeServer(sender)`:
  - When `requestId > 0`: this is a live Preflight Ping request from the server; every client immediately collects its local `PeerPreflightPayload` and replies via `PHUB_PreflightReport`.
  - When `requestId == 0`: this carries the server-aggregated `PartyDoctorReport` JSON so ALL clients' `[F2]` Tab 4 UI displays the live diagnostics table!
- `public const string PreflightReport = "PHUB_PreflightReport";` — **Client -> Server** (`int requestId, string clientReportJson`), strictly guarded by `ZNet.instance != null && ZNet.instance.IsServer()`:
  - Server resolves `senderPeerId` -> canonical SteamId + display name, parses `clientReportJson` (defensively clamping mod list length `<= 16`), stores the peer's report under the active `requestId`, re-runs `PartyDoctorAnalyzer.Analyze(...)`, and broadcasts the updated `PartyDoctorReport` (`PHUB_PreflightPing(0, reportJson)`).
- Total `PHUB_*` channels: `6 + 2 = 8`.
- **Host/Client Trigger:** Any player can view Tab 4; running `/party doctor` (or clicking `[Run Preflight Check]` in `[F2]` Tab 4) sends `PartyHostCmdType.RunDoctor = 6` via `PHUB_HostCmd` (host/admin gated, or also runnable locally in solo/offline mode!).

#### B. Client Preflight Collection (Zero Compile-Time Cross-Mod References)
In `ValheimPartyHub/Match/PartyHubCoordinator.cs` (`CollectLocalPreflightPayload()`):
1. Query the 5 canonical suite GUIDs via `BepInEx.Bootstrap.Chainloader.PluginInfos` + cross-check `PartyAppDomainBus.GetInstalledProviders()`:
   - `com.nharder.valheimprophunt` -> `PropHunt`
   - `com.valheimttt.mod` -> `TTT`
   - `com.nharder.valheimflood` -> `Flood`
   - `com.nharder.valheimdeathrun` -> `Deathrun`
   - `com.nharder.valheimpartyhub` -> `PartyHub`
   For each present plugin, record `(ModId, Version)` (from `PluginInfo.Metadata.Version.ToString()`, falling back to `PartyAppDomainBus` provider `Version`).
2. Read `ValheimTTT`'s `General.WorldActivationMode` safely via `BepInEx.Configuration.ConfigFile` on `Chainloader.PluginInfos["com.valheimttt.mod"].Instance.Config` (using `ConfigDefinition("General", "WorldActivationMode")`) -> returns `"TttWorldsOnly"`, `"TttWorldNamesOnly"`, `"DedicatedOnly"`, `"Always"`, or `""` if TTT is not installed.
3. Record `IsAdmin = PartyHubRpc.IsLocalUserHostOrAdmin()`, `IsServer = ZNet.instance != null && ZNet.instance.IsServer()`, `IsHeadless = GUIManager.IsHeadless()`, `WorldName = ZNet.instance != null ? ZNet.instance.GetWorldName() : ""`, `ActiveMutexOwner = PartyAppDomainBus.GetActiveGamemode() ?? ""`.

#### C. Pure-C# `PartyDoctorAnalyzer` (`ValheimPartyHub/Core/PartyDoctorAnalyzer.cs`)
Pure C# (zero Unity/BepInEx/`Queue<T>`):

```csharp
public enum DoctorSeverity { Pass = 0, Warn = 1, Fail = 2 }

public sealed class DoctorCheckItem
{
    public string Code { get; set; } = string.Empty;      // e.g. "MOD_MISSING", "VER_MISMATCH", "TTT_WORLD_GATE", "ADMIN_SETUP", "MUTEX_BUSY", "PEER_TIMEOUT"
    public DoctorSeverity Severity { get; set; }
    public string PeerName { get; set; } = string.Empty;
    public string ModId { get; set; } = string.Empty;
    public string Message { get; set; } = string.Empty;
    public string Remediation { get; set; } = string.Empty;
}

public sealed class PartyDoctorReport
{
    public int RequestId { get; set; }
    public string GeneratedUtc { get; set; } = string.Empty;
    public DoctorSeverity OverallSeverity { get; set; }
    public int PassCount { get; set; }
    public int WarnCount { get; set; }
    public int FailCount { get; set; }
    public List<DoctorPeerSnapshot> Peers { get; set; } = new List<DoctorPeerSnapshot>();
    public List<DoctorCheckItem> Checks { get; set; } = new List<DoctorCheckItem>();
}
```

**Exact Diagnostic Rules Evaluated by `PartyDoctorAnalyzer.Analyze(serverSnapshot, peerSnapshots, expectedPeerIds, activeMutexOwner, isDedicatedWorld)`:**
1. **Suite Presence & Version Parity (per peer, per server-installed mod):**
   - Peer missing a mod that the server has installed -> **`FAIL`** (`MOD_MISSING`, remediation: `"Install <ModId> v<ServerVer> or deploy ValheimPartySuite-AllInOne zip"`).
   - Peer has different **Major or Minor** version vs server -> **`FAIL`** (`VER_MISMATCH`, because all 5 mods enforce `[NetworkCompatibility(EveryoneMustHaveMod, VersionStrictness.Minor)]`).
   - Peer has same Major.Minor but different **Patch** version -> **`WARN`** (`VER_PATCH_DRIFT`, remediation: `"Update <ModId> to v<ServerVer> for latest fixes"`).
   - All server-installed mods present with exact version match -> **`PASS`** (`MOD_PARITY_OK`).
2. **`ValheimTTT` `WorldActivationMode` Guard Check:**
   - If `TTT` is installed on server/peer:
     - When `!isDedicatedWorld` (local P2P listen server) and `worldName` does NOT contain `"ttt"` (case-insensitive):
       - If `TttWorldActivationMode` is `"DedicatedOnly"` -> **`FAIL`** (`TTT_WORLD_GATE`, remediation: `"Set ValheimTTT General.WorldActivationMode = Always for P2P host worlds"`).
       - If `TttWorldActivationMode` is `"TttWorldsOnly"` or `"TttWorldNamesOnly"` -> **`WARN`** (`TTT_WORLD_GATE`, remediation: `"Set General.WorldActivationMode = Always in ValheimTTT config OR name world with 'TTT'"`).
     - Otherwise -> **`PASS`** (`TTT_WORLD_GATE_OK`).
3. **Host / Admin Configuration Check:**
   - If `isDedicatedWorld` and zero connected peers report `IsAdmin == true` (and `AdminSteamIds` is empty) -> **`WARN`** (`ADMIN_NONE`, remediation: `"Add your Steam64 ID to Valheim adminlist.txt or PartyHubConfig.AdminSteamIds"`).
   - Otherwise -> **`PASS`** (`ADMIN_OK`).
4. **Cross-Mod Mutex & Peer Response Timeout:**
   - If `!string.IsNullOrEmpty(activeMutexOwner)` -> **`WARN`** (`MUTEX_BUSY`, message: `"Gamemode '<owner>' currently holds ActiveGamemode mutex"`).
   - Any connected peer in `expectedPeerIds` that did not answer `PHUB_PreflightPing` within `3.0s` -> **`FAIL`** (`PEER_NO_REPLY`, message: `"<PeerName> did not reply — ValheimPartyHub may be missing or outdated"`).
5. **Chat & Console Formatter (`PartyDoctorAnalyzer.FormatChatSummary(report)`):**
   - Produces a compact, color-coded/readable multi-line summary (`[PartyDoctor] Overall: PASS/WARN/FAIL (X PASS, Y WARN, Z FAIL)`) plus per-issue remediation lines for `/party doctor` and `party_doctor`.
6. **`[F2]` Tab 4 ("4. Preflight Doctor") in `PartyHubModal.cs`:**
   - Displays `[Run Preflight Check]` button, `[Export Party Recap]` button, overall status badge (using `PartyHubIconAtlas` green/amber/red status glyphs from Track 2, with clean text fallback `[PASS]`/`[WARN]`/`[FAIL]`), per-peer mod matrix table (`Peer | PH | TTT | Flood | DR | Hub | TTT Gate | Admin`), and scrollable check findings list!

---

### 4.3 Admin-Synced Comeback Crown Rules (`FinalLegDoubleCrowns` & `CrownLeaderBounty`)

#### 1. `PartyHubConfig.cs` (Admin-Synced via `AdminOnlyTag()`)
Add two new `ConfigEntry<bool>` properties to `ValheimPartyHub/Config/PartyHubConfig.cs`:

```csharp
public ConfigEntry<bool> FinalLegDoubleCrowns { get; }
public ConfigEntry<bool> CrownLeaderBounty { get; }
```
- `FinalLegDoubleCrowns`: Section `"Scoring"`, Key `"FinalLegDoubleCrowns"`, default **`true`**, `AdminOnlyTag()`, description: `"Doubles placement Viking Crowns on the final leg of any playlist with 3 or more legs."`
- `CrownLeaderBounty`: Section `"Scoring"`, Key `"CrownLeaderBounty"`, default **`true`**, `AdminOnlyTag()`, description: `"Awards +1 Bounty Crown to any non-leader who places #1 ahead of the entering #1 All-Night Leader."`

#### 2. Pure-C# Scoring Rules in `VikingCrownLedger.cs`
Add `CrownScoringOptions` & `CrownIngestResult` to `ValheimPartyHub/Core/VikingCrownLedger.cs` (preserving backward-compatible `IngestRoundCompleted(RoundSummaryDto)` overload with default options `DoubleCrowns = false, EnableLeaderBounty = false` so all existing v1.0.2 unit tests continue passing verbatim!):

```csharp
public sealed class CrownScoringOptions
{
    public bool DoublePlacementCrowns { get; set; }
    public bool EnableLeaderBounty { get; set; }
    public string TwistPreset { get; set; } = string.Empty;
    public int LegNumber { get; set; }
    public int TotalLegs { get; set; }
}

public sealed class CrownIngestResult
{
    public bool AppliedDoubleCrowns { get; set; }
    public bool BountyClaimed { get; set; }
    public string BountyWinnerSteamId { get; set; } = string.Empty;
    public string BountyWinnerName { get; set; } = string.Empty;
    public string DethronedLeaderSteamId { get; set; } = string.Empty;
    public string DethronedLeaderName { get; set; } = string.Empty;
    public LegRecapEntry RecapEntry { get; set; }
}
```

**Exact Deterministic Formulas:**
1. **Entering Leader Capture (BEFORE mutating `_records`):**
   - Only eligible when `options.EnableLeaderBounty == true` AND `RoundsPlayed >= 1` AND `_records.Count >= 2`.
   - Sort current standings via `CompareRecords`; let `leader = sorted[0]`. If `leader.TotalCrowns > 0`, capture `enteringLeaderId = leader.SteamId`, `enteringLeaderName = leader.DisplayName`.
   - Check if `enteringLeaderId` is present in `summary.Players` and determine `leaderPlacement` (and `leaderWonRound`).
2. **Base Placement Crowns + `FinalLegDoubleCrowns`:**
   - Standard base Crowns: `#1` (or `WonRound && Placement <= 1`) = `3`; `#2`/`#3`/co-op win = `2`; participation = `1`.
   - When `options.DoublePlacementCrowns == true` (set by `PartyHubCoordinator` whenever `PartyHubConfig.Instance.FinalLegDoubleCrowns.Value && Engine.Legs.Count >= 3 && Engine.CurrentLegIndex == Engine.Legs.Count - 1`):
     - `placementCrowns = baseCrowns * 2` (`#1 -> 6`, `#2/#3/Win -> 4`, participation `-> 2`).
   - MVP bonus remains `+1` (`mvpBonus = player.IsMvp ? 1 : 0`).
3. **`CrownLeaderBounty` (`+1` Bounty Crown):**
   - Triggered for any human participant `p` where:
     - `enteringLeaderId` participated in this round AND `enteringLeaderId` did NOT place `#1` (`leaderPlacement > 1` or `(!leaderWonRound && leaderPlacement == 0)`), AND
     - `p.SteamId != enteringLeaderId`, AND
     - `p.Placement == 1` (strict `#1` finish ahead of the entering `#1` leader!).
   - Awards `bountyBonus = 1`, increments `record.BountyCrowns++` (new persisted field on `CrownPlayerRecord`, default `0` for backward-compatible JSON load!), credits `+1` to `record.TotalCrowns` and `record.CrownsByMod[modId]`, and records `BountyClaimed = true` in `CrownIngestResult`.
4. **Banner & Intermission HUD:**
   - Extend `PartyPlaylistStateSnapshot` with:
     - `public bool IsNextLegDoubleCrowns { get; set; }` (`FinalLegDoubleCrowns && TotalLegs >= 3 && CurrentLegIndex + 1 == TotalLegs - 1`)
     - `public bool IsCurrentLegDoubleCrowns { get; set; }` (`FinalLegDoubleCrowns && TotalLegs >= 3 && CurrentLegIndex == TotalLegs - 1`)
     - `public string LastBountyBanner { get; set; } = string.Empty;`
   - In `PartyIntermissionHud.DrawTopBanner(...)`: whenever `state.IsNextLegDoubleCrowns` is `true`, render a prominent golden glowing ribbon banner **`"FINAL LEG — 2x CROWNS!"`** above the vote cards!
   - Whenever `CrownIngestResult.BountyClaimed` is `true`, set `_serverStatusBanner = $"CROWN BOUNTY CLAIMED! {res.BountyWinnerName} dethroned {res.DethronedLeaderName} (+1 Bounty Crown)!"` and log to chat/console!
5. **History Log on `VikingCrownLedger`:**
   - Maintain `List<LegRecapEntry> LegHistory` inside `VikingCrownLedger` (serialized cleanly into `PartyNightStandings.json` and cleared on `Reset()`) so `PartyNightRecapExporter` has full leg-by-leg winner, MVP, arena, twist, `2x Final Leg`, and `Crown Bounty` history even across disk saves!

---

### 4.4 Auto-Generated Shareable HTML & Discord Markdown Recaps (`PartyNightRecapExporter`)

Create `ValheimPartyHub/Core/PartyNightRecapExporter.cs` (pure C#, zero Unity/BepInEx/`Queue<T>`):

#### 1. Triggers & Output Paths
- **Auto-Export:** Called automatically inside `PartyHubCoordinator.EnterVictoryPodiumServer()` (and on local host when `OnRpcPodiumEmote` fires if singleplayer/listen host) before podium countdown begins.
- **Manual Export:** Triggered via `/party recap`, `party_recap` console alias, or `[Export Party Recap]` button in `[F2]` Tab 2 & Tab 4 (uses `PartyHostCmdType.ExportRecap = 7` or exports directly from client/server `ClientStandings` + `LegHistory` to local `BepInEx/config/ValheimPartyHub/Recaps/`!).
- **Output Directory & Filenames:**
  - `BepInEx/config/ValheimPartyHub/Recaps/PartyNight-YYYY-MM-DD_HHmmss.html`
  - `BepInEx/config/ValheimPartyHub/Recaps/PartyNight-YYYY-MM-DD_HHmmss.md`
  - Written with `new UTF8Encoding(false)` (UTF-8 **without BOM**) via atomic `.tmp` + `File.Copy(..., overwrite: true)` + delete `.tmp`.

#### 2. Strict HTML Security & Self-Contained Design
- **Zero XSS Guarantee:** Implement `public static string HtmlEscape(string input)` replacing `& -> &amp;`, `< -> &lt;`, `> -> &gt;`, `" -> &quot;`, `' -> &#39;` and pass **every** player name, Steam ID, playlist name, arena name, submode, twist preset, and MVP title through `HtmlEscape(...)` before interpolation!
- **Zero External Assets:** No `http://`, `https://`, `<script src=...>`, `<link rel="stylesheet">`, or external fonts/images anywhere in the HTML output — 100% self-contained single-file HTML that opens cleanly offline in Google Chrome (`open -a "Google Chrome"`).
- **Dark-Nordic Theme + Inline `<svg>` Crests:**
  - Dark fjord slate background (`#0E141B`), burnished gold accents (`#E6B84C`), frost cyan (`#67D5FF`), crimson (`#E05252`), Nordic runic typography stack (`system-ui, "Segoe UI", Roboto, sans-serif`).
  - Inline `<svg viewBox="0 0 32 32">` icons for:
    - Gold / Silver / Bronze Podium Medals & Champion Viking Crown
    - All 4 Gamemode Crests (`PropHunt` lantern-barrel, `TTT` crossed daggers/magnifying glass, `Flood` horned drakkar prow, `Deathrun` Loki mask/snowflake)
    - Comeback Badges (`2x FINAL LEG` golden bolt pill, `CROWN BOUNTY` crimson target-crown pill)
- **HTML Sections:**
  1. **Hero Header:** Playlist name, UTC/local timestamp, Night ID, total legs/rounds played.
  2. **Champion & Top-3 Podium Cards:** `#1` Champion card highlighted in gold border + `#2` Silver + `#3` Bronze showing Total Crowns, Round Wins, MVPs, Bounties, and Last MVP Title.
  3. **Leg-by-Leg Timeline:** Chronological list of every played leg/round showing Gamemode `<svg>` crest, SubMode, Arena, Twist badge, `#1` Winner, MVP (+ title), plus `FINAL LEG 2x` and `BOUNTY CLAIMED` pills when applicable.
  4. **Full Standings & Per-Mod Crown Breakdown Table:** Columns `Rank | Viking | PropHunt | TTT | Flood | Deathrun | Wins | MVPs | Bounties | Total Crowns`.
  5. **Ready-to-Paste Discord Markdown Box:** `<pre class="discord-md">` containing the exact escaped Markdown from `BuildDiscordMarkdown(...)` so hosts can copy-paste straight into Discord!
- **Markdown File (`PartyNight-YYYY-MM-DD_HHmmss.md`):**
  - Clean Discord-flavored Markdown with `# 🏆 Valheim Party Night Recap — <Playlist>`, Top-3 podium bullets, monospace aligned standings table inside a fenced code block (renders crisp on Discord desktop & mobile!), leg timeline with `⚡ 2x Final Leg` & `🎯 Crown Bounty` callouts, and `ValheimPartySuite v1.1.0` footer.

---

## 5. Parallel Subagent File-Ownership Plan (Overnight Execution)

Per `AGENTS.md` Section 1, fan out parallel `self` subagents with **strict non-overlapping file ownership** within each milestone while keeping `Plugin.cs`, `.csproj`, builds, tests, packaging, and `git` in the Coordinator:

### Milestone M3 (`ValheimFlood v1.2.0` — Track 3 Scope)
| Worker | Owned Files (Strict Non-Overlapping) | Responsibility |
|---|---|---|
| **Worker M3-A (Core & Director)** | `Core/FloodEnums.cs`, `Core/FloodModels.cs`, `Core/RagnarokArmadaDirector.cs` (new), `Config/FloodBalanceConfig.cs` | Add `RagnarokArmada = 4`, `vf_armada_enemy`, `VF_ArmadaWaveSync`, `IsAllowedInMode` Drakkar/Armada fix, 5-wave pure-C# director, Schema v3 balance fields |
| **Worker M3-B (Naval Engine & Spawner)** | `Combat/DrakkarShipEngine.cs`, `Combat/RagnarokArmadaController.cs` (new), `Combat/FloodDamageFirewall.cs`, `Core/DrakkarCrewTactics.cs` | Single-flagship `SpawnArmadaFlagshipServer`, 5-wave Valheim 1.0 prefab spawner (`zdo.Persistent = false`), Team-1 FF immunity, friendly AI Bosun/Gunner tactics |
| **Worker M3-C (RPC, State, UI & Tests)** | `Match/FloodRpcBus.cs`, `Match/FloodStateMachine.cs`, `Match/FloodBotController.cs`, `UI/FloodHostMenuModal.cs`, `UI/FloodHudOverlay.cs`, `tests/ValheimFlood.Tests/RagnarokArmadaTests.cs` (new) | Wire `VF_ArmadaWaveSync`, state machine co-op flow + `PartyHubBridge` accolades, Bosun/Gunner bot runtime, UI/commands, unit tests |
| **Coordinator** | `Plugin.cs`, `HookCheckTests.cs` audit check, `dotnet build -c Release`, `dotnet test` | Register `"RagnarokArmada"`, bump `v1.2.0`, verify zero `Queue<T>` / ZDO allowlist / Cecil pass |

### Milestone M4 (`ValheimDeathrun v1.2.0` — Track 3 Scope)
| Worker | Owned Files (Strict Non-Overlapping) | Responsibility |
|---|---|---|
| **Worker M4-A (Pure-C# Sims & AI 2.0)** | `Core/DeathrunEnums.cs`, `Core/RunicSpleefSimulation.cs` (new), `Core/HotPotatoSimulation.cs` (new), `Core/DerbyBotBrain.cs`, `Config/DeathrunBalanceConfig.cs` | Add `RunicSpleef = 3` & `HotPotato = 4`, `DR_SpleefTileWarn` & `DR_HotPotatoSync`, pure-C# Spleef/Potato sims, `List<int>` BFS Spleef & Potato AI 2.0, Schema v3 balance |
| **Worker M4-B (Physics, Visuals & Grid FX)** | `Arena/DeathrunCourseManager.cs`, `Combat/DeathrunMovementAndGadgets.cs`, `Combat/DeathrunCombatFirewall.cs`, `Visuals/VikingVisualCloneFactory.cs` | `SpleefTileCrumbleVisual` (`0.55s` glow/jitter -> collider drop & tumble), HotPotato `+18%` speed, overhead spinning `SurtlingCore`, Bezier fireball pass arc, melee tag pass intercept |
| **Worker M4-C (RPC, State, Bots, UI & Tests)** | `Match/DeathrunRpcBus.cs`, `Match/DeathrunStateMachine.cs`, `Match/DeathrunBotController.cs`, `UI/DeathrunHostMenuModal.cs`, `UI/DeathrunHudOverlay.cs`, `tests/ValheimDeathrun.Tests/BonusSubmodesV12Tests.cs` (new) | Wire RPCs + `DR_ObjectiveReq` opCodes `4..6`, remove `"spleef" -> Derby` alias, server/client loop, bot execution, HUD/HostMenu, unit tests |
| **Coordinator** | `Plugin.cs`, `HookCheckTests.cs` audit check, `dotnet build -c Release`, `dotnet test` | Register `"RunicSpleef"` & `"HotPotato"`, bump `v1.2.0`, verify zero `Queue<T>` / Cecil pass |

### Milestone M5 (`ValheimPartyHub v1.1.0` — Track 3 Scope)
| Worker | Owned Files (Strict Non-Overlapping) | Responsibility |
|---|---|---|
| **Worker M5-A (Core Logic & Exporter)** | `Core/PartyHubEnums.cs`, `Core/PartyHubModels.cs`, `Core/PartyPlaylistEngine.cs`, `Core/VikingCrownLedger.cs`, `Core/PartyDoctorAnalyzer.cs` (new), `Core/PartyNightRecapExporter.cs` (new) | 36-map `PartyVoteGenerator` + 2 presets, `FinalLegDoubleCrowns` + `CrownLeaderBounty`, `PartyDoctorAnalyzer`, XSS-safe self-contained HTML + Discord MD exporter |
| **Worker M5-B (Config, RPC, Coordinator & Commands)** | `Config/PartyHubConfig.cs`, `Network/PartyHubRpc.cs`, `Match/PartyHubCoordinator.cs`, `Commands/PartyHubCommands.cs` | Admin-synced comeback config entries, `PHUB_PreflightPing`/`Report` RPCs, Chainloader/TTT-config collector, auto/manual recap export, `/party doctor` & `/party recap` |
| **Worker M5-C (UI & Unit Tests)** | `UI/PartyHubModal.cs`, `UI/PartyIntermissionHud.cs`, `tests/ValheimPartyHub.Tests/PartyDoctorAndRecapTests.cs` (new), `tests/ValheimPartyHub.Tests/ComebackAndPlaylistsV11Tests.cs` (new) | `[F2]` Tab 4 Preflight Doctor, `"FINAL LEG — 2x CROWNS!"` banner, new preset buttons, comprehensive unit + XSS + serialization tests |
| **Coordinator** | `Plugin.cs`, `CecilApiAuditTests.cs` check, `dotnet build -c Release`, `dotnet test` | Bump `v1.1.0`, verify `0` ZDO writes, `8` `PHUB_*` RPCs, `0` new hotkeys |

---

## 6. Coexistence, API & Verification Checklist

Every item below MUST pass before closing M3, M4, M5, and M6:

### 6.1 Exact 31-Hotkey Coexistence Matrix (`0` New `ConfigEntry<KeyCode>`)
| Mod | Count | Default Keys (Unchanged) | Track 3 Contextual Reuse |
|---|---:|---|---|
| `ValheimPropHunt` | `12` | `F4, F3, G, Q, E, F, T, X, C, R, K, U` | — |
| `ValheimTTT` | `10` | `V, Y, M, B, I, H, J, F6, F1, Z` | — |
| `ValheimFlood` | `4` | `F7, N, O, P` | `[N]` Haldor naval shop (`AllowInDrakkar`), `[P]` kneeling `PlankRepair` in `RagnarokArmada` |
| `ValheimDeathrun` | `4` | `F8, F9, L, Semicolon` | `[L]` Frost-Pick Chisel (`RunicSpleef`) / Cursed Core Pass (`HotPotato`); `[;]` Basalt Save (`RunicSpleef`) / Smoke Juke Dash (`HotPotato`) |
| `ValheimPartyHub` | `1` | `F2` (`[Shift+F2]` -> vanilla `ConnectPanel`) | `[F2]` Tab 4 (`Preflight Doctor`) + `[Export Recap]` button |
| **Total Unique** | **`31`** | **`0` collisions, `0` keys added** | Verified by `scripts/verify-coexistence.py` |

### 6.2 Disjoint RPC Channel Inventory (Strict Mod Prefixes)
| Mod | Prefix | New Channels Added | Direction & Authority Guard |
|---|---|---|---|
| `ValheimDeathrun` | `DR_` | `DR_SpleefTileWarn`, `DR_HotPotatoSync` (+ `DR_ObjectiveReq` opCodes `4, 5, 6`) | Server -> `Everybody` (`IsFromAuthoritativeServer`); Client -> Server (`IsServerAuthority`) |
| `ValheimFlood` | `VF_` | `VF_ArmadaWaveSync` | Server -> `Everybody` (`IsFromAuthoritativeServer`) |
| `ValheimPartyHub` | `PHUB_` | `PHUB_PreflightPing`, `PHUB_PreflightReport` | Ping/Summary: Server -> `Everybody` (`IsFromAuthoritativeServer`); Report: Client -> Server (`ZNet.instance.IsServer()`) |

### 6.3 ZDO, `Queue<T>`, & Valheim 1.0 CIL Guardrails
- [ ] **`ValheimPartyHub` ZDO writes = `0`**: verified statically by `CecilApiAuditTests` (zero `ZDO.Set` calls anywhere in `ValheimPartyHub.dll`).
- [ ] **`ValheimFlood` `RagnarokArmada` ZDO hygiene**: every spawned creature (`Serpent`, `Draugr`, `Draugr_Ranged`, `BonemawSerpent`, `Charred_Archer`, `Charred_Melee`, `Gjall`, `FallenValkyrie`, `Leviathan`), skiff (`Raft`), and `CargoCrate` sets `zdo.Persistent = false` and uses ONLY allowlisted `FloodZdoKeys` (`vf_round_piece`, `vf_armada_enemy`, `vf_flotsam_crate`, `vf_leviathan`, `vf_overtime_gjall`), swept 100% on teardown and boot orphan sweep.
- [ ] **ZERO `Queue<T>` in `UseValheimNetStandard` projects**: static Cecil audit verifies `0` `System.Collections.Generic.Queue` references in `ValheimDeathrun.dll`, `ValheimFlood.dll`, and `ValheimPartyHub.dll` (all BFS/worklists use `List<T>` + integer read cursor!).
- [ ] **ZERO `ZNet.IsDedicated()` for authority**: all server checks use `ZNet.instance.IsServer()`.
- [ ] **ZERO `System.Reflection` loading of `assembly_*` in tests**: all game API and Harmony patch checks run strictly via `Mono.Cecil 0.11.6`.
- [ ] **Headless safety**: all UI, VFX, `AudioSource`, `LineRenderer`, and `Texture2D`/`Sprite` calls gated behind `!GUIManager.IsHeadless()`.

### 6.4 Mandatory Unit & Cecil Test Coverage
1. **`ValheimDeathrun.Tests` (`BonusSubmodesV12Tests.cs` + `HookCheckTests.cs`):**
   - `ParseGameMode`: `"spleef"` -> `RunicSpleef` (NOT `KnockbackDerby`!), `"hotpotato"` / `"potato"` -> `HotPotato`, `"derby"` -> `KnockbackDerby`.
   - `RunicSpleefSimulation`: `0.55s` decay trigger & no-reset on re-step, cell destruction + `46`-byte bitmask flip, `1.8s` Frost-Pick chisel cooldown & range validation, Sudden Death ring crumble.
   - `DerbyBotBrain` Spleef AI: avoids decaying/void cells, chooses larger connected island via `List<int>` BFS, chisels rival bridge tile without self-trapping, triggers clutch Tier-2 Basalt save.
   - `HotPotatoSimulation`: `1` holder for `<= 6` players vs `2` holders for `>= 7` players, `12s..16s` fuse shrinking by `1.5s` down to `7.0s` floor, `4.2m` pass range check, `0.75s` pass-back immunity rejection + acceptance after `0.75s`, `1`-per-fuse Smoke Juke charge consumption & reset on next cycle, zero friendly-fire splash & immediate next fuse until 1 champion remains.
   - `DerbyBotBrain` HotPotato AI: holder chases nearest valid target & jumps `3m` void gaps; clean runner flees maximum-clearance vector & triggers Smoke Juke at `<= 5.5m` without jumping into void.
   - `HookCheckTests`: all 24 `DR_*` RPCs, zero `Queue<T>`, exact Harmony & CIL `assembly_*` resolution.
2. **`ValheimFlood.Tests` (`RagnarokArmadaTests.cs` + `HookCheckTests.cs`):**
   - `ShopItemSpec.IsAllowedInMode(FloodGameMode.RagnarokArmada)` matches `AllowInDrakkar`.
   - `RagnarokArmadaDirector`: exact 5-wave escalation prefabs (`Serpent`, `Draugr`/`Draugr_Ranged`, `BonemawSerpent`/`Charred_Archer`/`Charred_Melee`, twin `Gjall` + Maelstrom, `BonemawSerpent`/`FallenValkyrie`/`Leviathan`), wave-clear gold bounties, co-op Wave-5 victory -> all Team 1 players `WonRound = true` & `Placement = 1`, ship sink / full-team wipe -> defeat, MVP accolades (`Kraken Slayer` & `Master Shipwright`).
   - `HookCheckTests`: `vf_armada_enemy` in `FloodZdoKeys.AllAllowedKeys`, `VF_ArmadaWaveSync` registered, zero `Queue<T>`, exact Harmony & CIL resolution.
3. **`ValheimPartyHub.Tests` (`PartyDoctorAndRecapTests.cs`, `ComebackAndPlaylistsV11Tests.cs`, `CecilApiAuditTests.cs`):**
   - `PartyVoteGenerator`: `RunicSpleef`, `HotPotato`, and `RagnarokArmada` arena/ship & twist filtering; all 14 new Phase-3 maps recognized; `LokisGauntlet` NEVER receives Siege or Derby/Spleef/HotPotato grids.
   - `PartyPlaylistEngine`: `"Ragnarok & Ruin"` (5 exact legs) and `"Arcade Chaos Sprint"` (4 exact legs), alias normalization, missing-mod filtering.
   - `PartyDoctorAnalyzer`: `PASS` on full parity, `FAIL` on missing mod or Minor version mismatch, `WARN` on Patch-only drift, `WARN`/`FAIL` on TTT `WorldActivationMode` misconfiguration on non-TTT P2P world, `WARN` on empty admin list / busy mutex, `FAIL` on unresponsive peer.
   - `VikingCrownLedger`: `FinalLegDoubleCrowns` (`2x` placement on final leg of `>= 3`-leg playlist, NOT doubled on `< 3`-leg playlist or non-final leg), `CrownLeaderBounty` (`+1` when non-leader places `#1` ahead of entering `#1` leader, NOT awarded if leader themselves places `#1` or didn't play), JSON save/load round-trip including `BountyCrowns` & `LegHistory`.
   - `PartyNightRecapExporter`: deterministic HTML & Markdown generation, UTF-8 without BOM atomic write, strict XSS escaping (`<script>alert(1)</script>`, `"><img onerror=...>`, `&`, `'`), zero external `http://`/`https://` URLs, inline `<svg>` crests, podium & per-mod breakdown table, comeback badges present.
   - `CecilApiAuditTests`: all 8 `PHUB_*` RPCs, `0` ZDO writes, `0` new hotkeys, exact Harmony & CIL resolution.
4. **Suite Coexistence Gate:** `python3 scripts/verify-coexistence.py` (`4/4` PASS, exact `31` unique hotkeys).
