# Milestone 5 & 6 Engineering Plan — `ValheimPartyHub v1.0.0` & 5-Mod Friend Bundler

> **Plan Path:** `/Users/nharder/Desktop/Games/valheim-mods/plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md`  
> **Target Deliverables:**
> - **Milestone 5:** `ValheimPartyHub v1.0.0` — New 5th coordinator mod (`valheim-party-hub/` -> `https://github.com/NickHarder/valheim-party-hub`) + lightweight `Core/PartyHubBridge.cs` adapters across the 4 gamemode mods  
> - **Milestone 6:** 5-Mod Workspace Unification & 1-Command Friend Bundler (`scripts/build-party-bundle.py`, `dist/ValheimPartySuite-AllInOne-1.0.0.zip`, `dist/ValheimPartyNight-Profile.r2z`, root tooling & CI upgrades)  
> **Runtime Baseline:** Valheim 1.0 (`Unity 6000.0.x` Mono, `net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`, `-crossplay` disabled)  
> **Companion Roadmap:** [`plans/MASTER_ROADMAP.md`](./MASTER_ROADMAP.md)

---

## Section 1 — `ValheimPartyHub v1.0.0` Product Vision & Coexistence Contract

### 1.1 Product Vision

With **ValheimPropHunt (`v1.5.0`)**, **ValheimTTT (`v3.4.0`)**, **ValheimFlood (`v1.0.0`)**, and **ValheimDeathrun (`v1.0.0`)** all shipping and coexisting cleanly, groups still face two friction points during a live party night:
1. Hosts must remember four separate menus (`[F4]`, `[F6]`, `[F7]`, `[F8]`), manually switch worlds or run commands to activate TTT on a survival world, and coordinate round transitions manually without risking overlapping inventory snapshots.
2. Friends joining a game night have to install 4–5 individual mods and configure `com.valheimttt.mod.cfg` (`WorldActivationMode = TttWorldNamesOnly`) before clicking Play.

**`ValheimPartyHub v1.0.0`** solves the in-game coordination problem as a **lightweight, zero-ZDO, pure-UI + RPC + AppDomain 5th coordinator mod**, while **Milestone 6** solves friend onboarding with a **1-command Friend Bundler** emitting both a 100%-offline All-in-One Thunderstore zip and a 1-click `.r2z` r2modman/Gale profile archive.

Core capabilities of `ValheimPartyHub v1.0.0`:
- **Single `[F2]` Party Night Command Center** discovering whichever subset of the 4 gamemode mods (`0`, `1`, `2`, `3`, or all `4`) is installed at runtime via a zero-dependency pure-BCL `AppDomain` bus.
- **1-Click Variety Playlists & Custom Queues** rotating seamlessly across Prop Hunt, Flood, Deathrun, and TTT (including runtime-activating TTT cleanly on survival worlds without world-swapping!).
- **10-Second Bifrost Intermission Snapshot-Restore Barrier** guaranteeing Leg `i` has completely restored every human player's survival inventory and exited sky altitude (`Y < 4500m`) before Leg `i+1` starts, while showing live standings and a **3-Card Next-Leg Map/Twist Vote**.
- **All-Night Viking Crown Scoring & Persistence** tracking Crowns, Wins, MVPs, and per-mod breakdowns across the entire session, culminating in a **Victory Podium Ceremony** using native Valheim 1.0 `Player.StartEmote` animations with zero spawned ZDOs.

### 1.2 Non-Negotiable `ValheimPartyHub` Coexistence Contract

| Contract Field | Exact Required Value | Enforcement Mechanism |
|---|---|---|
| **Repository / Submodule** | `/Users/nharder/Desktop/Games/valheim-mods/valheim-party-hub` -> `https://github.com/NickHarder/valheim-party-hub` | `.gitmodules` + root `scripts/party-mods.sh` |
| **BepInEx GUID** | `com.nharder.valheimpartyhub` | `[BepInPlugin("com.nharder.valheimpartyhub", "ValheimPartyHub", "1.0.0")]` |
| **Assembly / Root Namespace** | `ValheimPartyHub.dll` / `ValheimPartyHub` | `src/ValheimPartyHub/ValheimPartyHub.csproj` |
| **Hard Dependencies** | **ONLY** `JotunnLib 2.30.3`: `[BepInDependency(Jotunn.Main.ModGuid)]` | `Plugin.cs` + `manifest.json` (`denikson-BepInExPack_Valheim-5.4.2360`, `ValheimModding-Jotunn-2.30.3`) |
| **Soft Dependencies** | `[BepInDependency("com.nharder.valheimprophunt", BepInDependency.DependencyFlags.SoftDependency)]`<br>`[BepInDependency("com.valheimttt.mod", BepInDependency.DependencyFlags.SoftDependency)]`<br>`[BepInDependency("com.nharder.valheimflood", BepInDependency.DependencyFlags.SoftDependency)]`<br>`[BepInDependency("com.nharder.valheimdeathrun", BepInDependency.DependencyFlags.SoftDependency)]` | Guarantees BepInEx loads PartyHub after any installed gamemode while allowing ANY subset (`1`, `2`, `3`, or `4` mods) to run without missing-dependency errors |
| **Default Hotkey (1)** | `MenuKey = KeyCode.F2` (**31st unique suite hotkey, `0` overlap with existing 30!**) | Verified by `ValheimPartyHub.Tests` + root `scripts/verify-coexistence.py` |
| **Vanilla `ConnectPanel` Pass-Through** | Harmony Prefix on `ConnectPanel.Update()` suppresses vanilla `ConnectPanel` on plain `[F2]`; **`[Shift+F2]`** (`LeftShift` or `RightShift`) passes through cleanly to vanilla Valheim network diagnostics | CIL-verified target audit in `CecilApiAuditTests` |
| **Chat & Console Prefix** | `/party` (chat) and `party` / `party_*` (`ConsoleCommand`) | Chat input patch + Jötunn `CommandManager` |
| **RPC Prefix** | `PHUB_*` (`PHUB_PlaylistState`, `PHUB_CrownStandings`, `PHUB_HostCmd`, `PHUB_Vote`, `PHUB_RestoreAck`, `PHUB_PodiumEmote`) | Disjoint from `PH_*`, `TTT_*`, `VF_*`, `DR_*`; verified by Cecil & `verify-coexistence.py` |
| **ZDO Keys & World Writes** | **ZERO (`0`) ZDO keys, ZERO `ZDO.Set(` calls, ZERO spawned prefabs, ZERO terrain edits** | Hard-asserted statically by `Mono.Cecil` in `ValheimPartyHub.Tests` and by `verify-coexistence.py` |
| **Spatial Coordinates** | **None (`0` arenas)** — orchestrates existing 4 quadrants cleanly | No zone footprint |
| **Headless & Server Authority** | `GUIManager.IsHeadless()` gates all UI/GUI/emote creation; `ZNet.instance.IsServer()` gates all authoritative playlist/scoring logic | Never uses `ZNet.IsDedicated()` for authority |

### 1.3 CIL-Verified `ConnectPanel` Pass-Through Patch (`[F2]` vs `[Shift+F2]`)

Vanilla Valheim `ConnectPanel.Update()` directly polls `ZInput.GetKeyDown(KeyCode.F2)` (or `Input.GetKeyDown(KeyCode.F2)`) to toggle the network diagnostics panel. To claim `[F2]` for the Party Night Hub without losing Valheim's built-in ping/peer diagnostics, `ConnectPanelPatch.cs` installs a clean 4-line Harmony Prefix on `ConnectPanel.Update()`:

```csharp
using HarmonyLib;
using UnityEngine;
using ValheimPartyHub.Config;

namespace ValheimPartyHub.Patches
{
    [HarmonyPatch(typeof(ConnectPanel), nameof(ConnectPanel.Update))]
    internal static class ConnectPanelPatch
    {
        [HarmonyPrefix]
        private static bool Prefix()
        {
            if (PartyHubConfig.Instance == null || PartyHubConfig.Instance.MenuKey.Value != KeyCode.F2)
                return true;

            bool shiftHeld = Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
            if (!shiftHeld && (Input.GetKeyDown(KeyCode.F2) || ZInput.GetKeyDown(KeyCode.F2)))
                return false;

            return true;
        }
    }
}
```

> **Behavior Guarantee:**
> - Pressing **`[F2]`** alone suppresses `ConnectPanel.Update()` on that frame and toggles `PartyHubModal`.
> - Holding **`[Shift+F2]`** (`LeftShift` or `RightShift`) returns `true` so vanilla Valheim's `ConnectPanel` toggles normally; `PartyHubModal` explicitly ignores `MenuKey` when Shift is held.
> - If a user rebinds `MenuKey` away from `KeyCode.F2` in `com.nharder.valheimpartyhub.cfg`, the prefix immediately becomes a no-op and vanilla `[F2]` behaves untouched.
> - **Cecil Audit:** `CecilApiAuditTests` verifies `ConnectPanel.Update()` exists with 0 parameters in `assembly_valheim.dll` and `Player.StartEmote(string, bool)` exists with exact `(System.String, System.Boolean)` signature.

### 1.4 Authoritative 5-Mod Suite Coexistence Matrix (31 Unique Hotkeys)

| # | Mod | Version | BepInEx GUID | Mutex Token | Chat / Console | 2D `(X, Z)` & `Y` | RPC Prefix | ZDO Prefix | Default Hotkeys (Count) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **ValheimPropHunt** | `v1.5.0` | `com.nharder.valheimprophunt` | `"PropHunt"` | `/ph` | NE `(4096, 5600, 4096)` | `PH_*` | `ph_*` | `F4, F3, G, Q, E, F, T, X, C, R, K, U` (**12**) |
| 2 | **ValheimTTT** | `v3.4.0` | `com.valheimttt.mod` | `"TTT"` | `/ttt` / `ttt_*` | SW `(-4096, 5600, -4096)` + Hold `(5504, 5200, 5504)` | `TTT_*` | `ttt_*` | `V, Y, M, B, I, H, J, F6, F1, Z` (**10**) |
| 3 | **ValheimFlood** | `v1.0.0` | `com.nharder.valheimflood` | `"Flood"` | `/flood` / `flood_*` | NW `(-4096, 5600, 4096)` + NW Ocean | `VF_*` | `vf_*` | `F7, N, O, P` (**4**) |
| 4 | **ValheimDeathrun** | `v1.0.0` | `com.nharder.valheimdeathrun` | `"Deathrun"` | `/dr` / `dr_*` | SE `(4096, 5600, -4096)` | `DR_*` | `dr_*` | `F8, F9, L, Semicolon` (**4**) |
| 5 | **ValheimPartyHub** | `v1.0.0` | `com.nharder.valheimpartyhub` | *(Coordinator — reads mutex, never claims)* | `/party` / `party_*` | None (`0` arenas) | `PHUB_*` | **None (`0` ZDOs)** | `F2` (**1**, `[Shift+F2]` -> vanilla ConnectPanel) |

**Total Unique Default Hotkeys:** `12 + 10 + 4 + 4 + 1 = 31` (`0` collisions).  
**Reserved & Untouched Vanilla Keys:** `W, A, S, D`, `Space`, `Tab`, `Esc`, `F5` (console), `F10–F12`, `0–9` hotbar (note: `[1]/[2]/[3]` map-vote shortcut is ONLY active during the 10s Bifrost Intermission overlay when chat/console/text inputs are unfocused and players are waiting in intermission).

---

## Section 2 — Zero-Dependency Pure-BCL `AppDomain` Bus Contract (`"ValheimPartyMods.*"`)

### 2.1 Design Principle: Pure `mscorlib` Types Only

Each of the 5 mod DLLs compiles and ships independently on Thunderstore with **no shared custom interface DLL** (`ValheimPartyCommon.dll` is intentionally avoided to eliminate diamond dependency mismatch / BepInEx load-order headaches).

Instead, all inter-mod discovery, leg start/stop invocation, and round-completion telemetry flow exclusively through `AppDomain.CurrentDomain.GetData(...)` / `SetData(...)` using **pure .NET Framework 4.8 BCL (`mscorlib` / `System`) types**:
- `string`, `bool`, `int`, `float`, `string[]`
- `IDictionary<string, object>`, `IList<IDictionary<string, object>>`
- `ConcurrentDictionary<string, IDictionary<string, object>>`
- `IList<Action<IDictionary<string, object>>>`
- `Func<string[]>`, `Func<IDictionary<string, object>, bool>`, `Action<string>`, `Func<bool>`

Because every type originates in `mscorlib` / `System`, any mod can load with or without `ValheimPartyHub` installed, and `ValheimPartyHub` can load with any subset (`0..4`) of the gamemode mods installed — with **zero reflection hacks** and **zero assembly binding errors**.

### 2.2 Standardized AppDomain Bus Keys

#### Key 1 — `"ValheimPartyMods.ActiveGamemode"` *(Existing 4-Way Mutex)*
- **Type:** `string` or `null`
- **Valid Values:** `null` (idle) | `"PropHunt"` | `"TTT"` | `"Flood"` | `"Deathrun"`
- **Ownership:** Claimed exclusively by the active gamemode mod on match/lobby start; released to `null` when that gamemode stops and completes cleanup. `ValheimPartyHub` **only reads** this key (it never writes a 5th token), ensuring 100% backward compatibility with the existing 4-mod mutex protocol.

#### Key 2 — `"ValheimPartyMods.Providers"` *(Gamemode Provider Registry)*
- **Type:** `ConcurrentDictionary<string, IDictionary<string, object>>` (case-insensitive `StringComparer.OrdinalIgnoreCase`)
- **Initialization Rule:** Whichever mod runs `Awake()` first creates the `ConcurrentDictionary<string, IDictionary<string, object>>(StringComparer.OrdinalIgnoreCase)` under a lock if `AppDomain.CurrentDomain.GetData("ValheimPartyMods.Providers")` is `null`, stores it via `SetData`, and inserts/updates its own entry keyed by `ModId`.
- **Required Provider Dictionary Entries (Exact Keys & Types):**

| Key | CLR Type | Description & Contract |
|---|---|---|
| `"ModId"` | `string` | Exact canonical token: `"PropHunt"`, `"TTT"`, `"Flood"`, or `"Deathrun"` (matches mutex token). |
| `"DisplayName"` | `string` | Human-friendly name: `"Prop Hunt"`, `"Trouble in Valheim (TTT)"`, `"Valheim Flood"`, `"Valheim Deathrun"`. |
| `"Version"` | `string` | SemVer string from `Plugin.ModVersion` (e.g., `"1.5.0"`, `"3.4.0"`, `"1.0.0"`). |
| `"MenuKey"` | `string` | Current configured menu hotkey display string (e.g., `"F4"`, `"F6"`, `"F7"`, `"F8"`). |
| `"SubModes"` | `string[]` | Supported submode tokens for playlist builder & validation (e.g., PropHunt: `["Standard", "GuessWho", "Infected", "PropRoulette", "TagSwap", "FreezeTag", "StormRoyale", "WispHunt", "PartyChaos"]`; TTT: `["ClassicTtt", "JackalHunt", "Murder", "Infection", "Hunter", "Duel"]`; Flood: `["ClassicFlood", "TeamFlood", "DrakkarWars", "PracticeDockyard"]`; Deathrun: `["LokisGauntlet", "DraugrSiege", "KnockbackDerby"]`). |
| `"GetArenas"` | `Func<string[]>` | Dynamic getter returning currently available arena/basin/course IDs (including custom blueprints loaded at runtime). |
| `"StartLegServer"` | `Func<IDictionary<string, object>, bool>` | Authoritative server entrypoint to launch a playlist leg. Returns `true` if leg launched cleanly; `false` if blocked (e.g., mutex busy or invalid server state). |
| `"StopLegServer"` | `Action<string>` | Authoritative server entrypoint to stop the active match/leg cleanly with a `reason` string (e.g., `"PlaylistRotate"`, `"HostStopped"`), triggering full snapshot restore and mutex release. |
| `"IsActive"` | `Func<bool>` | Returns `true` while this gamemode owns an active match or lobby on the server/client. |

- **`StartLegServer` Parameter Dictionary (`IDictionary<string, object>`):**

| Key | CLR Type | Optional? | Semantics |
|---|---|---|---|
| `"SubMode"` | `string` | Optional (defaults to mod's primary mode) | Selects game mode / preset (e.g., `"GuessWho"`, `"ClassicFlood"`, `"DrakkarWars"`, `"LokisGauntlet"`, `"KnockbackDerby"`, `"DraugrSiege"`, `"ClassicTtt"`, `"JackalHunt"`). |
| `"Arena"` | `string` | Optional (`""` or `"Random"` -> mod default/random) | Selects specific arena / basin / course name (e.g., `"BifrostRun"`, `"AshlandsForgeRun"`, `"DeepNorthGlacierRun"`, `"MeadowsBay"`). |
| `"Rounds"` | `int` | Optional (default `2`, clamped `1..10`) | Target rounds for this playlist leg (`TargetRounds`). |
| `"Bots"` | `int` | Optional (default `0`, clamped `0..16`) | Target AI bot count for mods supporting bots (`PropHunt`, `Flood`, `Deathrun`; safely ignored if `0` or unsupported). |
| `"TwistPreset"` | `string` | Optional (default `""`) | Named twist / mutator / rule preset (e.g., `"PartyChaos"`, `"TinyTerror"`, `"NightHunt"`, `"LowGravity"`, `"GoldenCrossbows"`, `"HighTide"`, `"FreeRun"`). |

- **Special `ValheimTTT` Runtime Activation Rule (`TttSessionGate`):**
  - On normal survival worlds (`PartyWorld`) with `WorldActivationMode = TttWorldNamesOnly`, `ValheimTTT` stays dormant by default so Prop Hunt, Flood, and Deathrun run cleanly.
  - Inside `ValheimTTT`'s `Core/PartyHubBridge.cs`:
    - `StartLegServer` explicitly calls:
      ```csharp
      string worldName = ZNet.instance != null ? ZNet.instance.GetWorldName() : string.Empty;
      bool isDedicated = ZNet.instance != null && ZNet.instance.IsDedicated();
      TttSessionGate.ActivateServerSession(worldName, isDedicated, runtimeForce: true);
      ```
      Then applies `SubMode` (`ClassicTtt`, `JackalHunt`, etc.), `Arena`, `Rounds`, and `TwistPreset` (`RoundMutator`), broadcasts server activation to connected clients (`TTT_ConfigSync` -> `ActivateClientSessionFromServerConfig(true)`), and starts the TTT match!
    - `StopLegServer` cleanly stops the TTT round, restores all human snapshots, broadcasts client deactivation (`ActivateClientSessionFromServerConfig(false)`), and calls `TttSessionGate.DeactivateServerSession()` — returning `"ValheimPartyMods.ActiveGamemode"` to `null` and putting TTT back to dormant on `PartyWorld`!

#### Key 3 — `"ValheimPartyMods.OnRoundCompleted"` *(Round Summary Event Bus)*
- **Type:** `IList<Action<IDictionary<string, object>>>` (synchronized via `lock (list)` on add, remove, and snapshot-copy before invoking)
- **Producer Rule:** At the end of every completed round on the server (`ZNet.instance != null && ZNet.instance.IsServer()`), each gamemode mod builds a pure-BCL summary dictionary and invokes every registered callback inside a `try/catch` per listener (so a buggy listener can never crash a gamemode's round-end flow).
- **Required Round Summary Dictionary Schema (`IDictionary<string, object>`):**

| Key | CLR Type | Required | Description |
|---|---|---|---|
| `"ModId"` | `string` | Yes | `"PropHunt" | "TTT" | "Flood" | "Deathrun"` |
| `"SubMode"` | `string` | Yes | Active submode string (e.g., `"GuessWho"`, `"DrakkarWars"`, `"KnockbackDerby"`, `"ClassicTtt"`). |
| `"Arena"` | `string` | Yes | Active arena / basin / course identifier. |
| `"RoundIndex"` | `int` | Yes | 1-based round number just finished within the leg (`1..TargetRounds`). |
| `"TargetRounds"` | `int` | Yes | Target round count for the current leg (`>= 1`). |
| `"IsLegComplete"` | `bool` | Yes | `true` when `RoundIndex >= TargetRounds` or the mod's match series reached completion; triggers `PartyIntermissionController` rotation! |
| `"Players"` | `IList<IDictionary<string, object>>` | Yes | **Human players ONLY** (strictly excludes AI bots and synthetic UIDs such as `Bot_*`, `AI_*`, `0`, or negative peer IDs). |

- **Per-Player Entry Schema inside `"Players"` (`IDictionary<string, object>`):**

| Key | CLR Type | Required | Description |
|---|---|---|---|
| `"SteamId"` | `string` | Yes | Normalized Valheim 1.0 `PlatformUserID` string (`"Steam_<id64>"`). |
| `"DisplayName"` | `string` | Yes | Player's in-game Viking character name. |
| `"WonRound"` | `bool` | Yes | `true` if this player or their team won the round (or finished 1st / extracted in Draugr Siege). |
| `"Placement"` | `int` | Yes | 1-based final placement (`1` = 1st/winner, `2` = 2nd, `3` = 3rd, etc.; `0` if unranked team member). |
| `"RawScore"` | `float` | Yes | Mod-specific raw score (points, gold earned, survival seconds, damage dealt, etc.) used as secondary tiebreaker. |
| `"IsMvp"` | `bool` | Yes | `true` if awarded Round MVP by the gamemode (`+1` Bonus Crown). |
| `"MvpTitle"` | `string` | Yes | Short award label (e.g., `"Master Mimic"`, `"Sherlock of Midgard"`, `"Admiral of the Fjords"`, `"Loki's Bane"`, or `""`). |

### 2.3 Lightweight Gamemode Bridge Template (`Core/PartyHubBridge.cs`, ~35–55 lines per mod)

Each of the 4 gamemode mods adds a single self-contained file `src/<Mod>/Core/PartyHubBridge.cs` with zero external references, registered in `Plugin.Awake()` and unregistered in `Plugin.OnDestroy()`:

```csharp
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;

namespace ValheimFlood.Core // (or ValheimPropHunt.Core / ValheimTTT.Core / ValheimDeathrun.Core)
{
    internal static class PartyHubBridge
    {
        private const string ProvidersKey = "ValheimPartyMods.Providers";
        private const string RoundCompletedKey = "ValheimPartyMods.OnRoundCompleted";
        private const string ModId = "Flood"; // "PropHunt" | "TTT" | "Flood" | "Deathrun"

        public static void Register(
            string displayName,
            string version,
            string menuKey,
            string[] subModes,
            Func<string[]> getArenas,
            Func<IDictionary<string, object>, bool> startLegServer,
            Action<string> stopLegServer,
            Func<bool> isActive)
        {
            var providers = GetOrCreateProviders();
            providers[ModId] = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase)
            {
                ["ModId"] = ModId,
                ["DisplayName"] = displayName,
                ["Version"] = version,
                ["MenuKey"] = menuKey,
                ["SubModes"] = subModes,
                ["GetArenas"] = getArenas,
                ["StartLegServer"] = startLegServer,
                ["StopLegServer"] = stopLegServer,
                ["IsActive"] = isActive
            };
        }

        public static void Unregister()
        {
            if (AppDomain.CurrentDomain.GetData(ProvidersKey) is ConcurrentDictionary<string, IDictionary<string, object>> providers)
                providers.TryRemove(ModId, out _);
        }

        public static void PublishRoundCompleted(IDictionary<string, object> summary)
        {
            if (!(AppDomain.CurrentDomain.GetData(RoundCompletedKey) is IList<Action<IDictionary<string, object>>> listeners))
                return;

            Action<IDictionary<string, object>>[] snapshot;
            lock (listeners)
            {
                snapshot = new Action<IDictionary<string, object>>[listeners.Count];
                listeners.CopyTo(snapshot, 0);
            }

            for (int i = 0; i < snapshot.Length; i++)
            {
                try { snapshot[i]?.Invoke(summary); } catch { /* isolate subscriber errors */ }
            }
        }

        private static ConcurrentDictionary<string, IDictionary<string, object>> GetOrCreateProviders()
        {
            if (AppDomain.CurrentDomain.GetData(ProvidersKey) is ConcurrentDictionary<string, IDictionary<string, object>> existing)
                return existing;

            var created = new ConcurrentDictionary<string, IDictionary<string, object>>(StringComparer.OrdinalIgnoreCase);
            AppDomain.CurrentDomain.SetData(ProvidersKey, created);
            return created;
        }
    }
}
```

> **NetStandard Rule:** Notice ZERO `Queue<T>` usage anywhere in `PartyHubBridge.cs` or `PartyAppDomainBus.cs` — only `Dictionary<K,V>`, `ConcurrentDictionary<K,V>`, `List<T>`, and arrays.

---

## Section 3 — Playlist Engine, 10s Bifrost Intermission Barrier, Viking Crowns & `[F2]` UI

### 3.1 Party Night Playlist Engine (`Core/PartyPlaylistEngine.cs` — Pure C# Testable)

`PartyPlaylistEngine` is a pure-C# deterministic state machine (zero `UnityEngine` / `assembly_valheim` dependency) that compiles both into `ValheimPartyHub.dll` (`net48`) and directly into `ValheimPartyHub.Tests` (`net8.0`).

#### Playlist Phases (`PartyPlaylistPhase`)
1. `Idle` — No party playlist running (mods can still be quick-launched individually from `[F2]` or their native keys).
2. `RunningLeg` — Leg `CurrentLegIndex` is active inside the target gamemode mod (`ActiveModId`).
3. `IntermissionBarrier` — Leg `i` ended (`IsLegComplete == true`); `StopLegServer` invoked; waiting for `"ValheimPartyMods.ActiveGamemode" == null` AND human snapshot-restore confirmation (`PHUB_RestoreAck` or all human ZDO `pos.y < 4500f`, max `6.0s` safety cap).
4. `IntermissionVoting` — Remainder of the `10.0s` Bifrost Intermission timer counting down while clients view **All-Night Viking Crown Standings** and vote on **3 Next-Leg Map/Twist Cards** (`[1]/[2]/[3]` or click).
5. `VictoryPodium` — Final leg completed; displays the All-Night Champion Podium (`15.0s` default or until host dismisses) and triggers local `Player.StartEmote` celebrations before returning cleanly to `Idle`.

#### Built-In 1-Click Presets (`PartyPlaylistPresets.cs`)

| Preset ID | Display Name | Ordered Legs (`ModId` / `SubMode` / `Arena` / `Rounds` / `TwistPreset`) |
|---|---|---|
| `ClassicVarietyNight` | **Classic Variety Night** | 1. `PropHunt` (`Standard`, `Random`, `1` round)<br>2. `PropHunt` (`GuessWho`, `Random`, `1` round)<br>3. `Flood` (`ClassicFlood`, `MeadowsBay`, `1` round)<br>4. `Flood` (`DrakkarWars`, `OceanArena`, `1` round)<br>5. `Deathrun` (`LokisGauntlet`, `BifrostRun`, `1` round)<br>6. `Deathrun` (`KnockbackDerby`, `AshlandsForgeRun`, `1` round)<br>7. `TTT` (`ClassicTtt`, `Random`, `2` rounds)<br>*(Total: 8 rounds across all 4 mods — 2x Prop Hunt -> 2x Flood -> 2x Deathrun -> 2x TTT)* |
| `ChaosGauntlet` | **Chaos Gauntlet** | 1. `PropHunt` (`Standard`, `Random`, `1` round, Twist: `PartyChaos`)<br>2. `Deathrun` (`LokisGauntlet`, `AshlandsForgeRun`, `1` round)<br>3. `Flood` (`TeamFlood`, `BlackForestFjord`, `1` round)<br>4. `Deathrun` (`DraugrSiege`, `DeepNorthGlacierRun`, `1` round) |
| `SocialDeductionNight` | **Social Deduction Night** | 1. `PropHunt` (`GuessWho`, `Random`, `2` rounds)<br>2. `TTT` (`ClassicTtt`, `Random`, `2` rounds)<br>3. `TTT` (`JackalHunt`, `Random`, `1` round) |
| `CustomQueue` | **Custom Queue** | Host builds any sequence in `[F2]` Tab 1 (Add Leg, Move Up/Down, Remove Leg, configure Installed Mod, SubMode, Arena, Rounds `1..10`, Bots `0..12`, Twist Preset). |

#### Missing-Mod Graceful Filtering
When launching any preset, `PartyPlaylistEngine.FilterByInstalledMods(IReadOnlyCollection<string> installedModIds)` automatically strips legs whose `ModId` is not present in `"ValheimPartyMods.Providers"` and returns a list of skipped mods so the host gets a clear HUD notice (e.g., `"Skipped 2 TTT leg(s) — ValheimTTT not installed"`). If zero legs remain, `StartPlaylist` returns a clear validation error without mutating state.

---

### 3.2 10-Second Bifrost Intermission Snapshot-Restore Barrier (`PartyIntermissionBarrier.cs` + `PartyIntermissionController.cs`)

Rotating directly from one gamemode mod's sky arena (`Y = 5600m`) into another gamemode mod's sky arena risks **catastrophic inventory corruption** if Mod `B` takes its `CharacterSnapshotService` baseline *before* Mod `A` has finished restoring the player's survival inventory and teleporting them back below `Y < 4500m`.

The **Bifrost Intermission Barrier** eliminates this race condition by design:

```text
Leg i RoundEnd (IsLegComplete = true)
   │
   ▼
[1] Server records Crowns into VikingCrownLedger & calls prevProvider["StopLegServer"]("PlaylistRotate")
   │  -> Transitions playlist phase to IntermissionBarrier (IntermissionTotalSeconds = 10.0f)
   │  -> Generates 3 Next-Leg Map/Twist Vote Cards for Leg i+1
   │  -> Broadcasts PHUB_PlaylistState + PHUB_CrownStandings to ZRoutedRpc.Everybody
   ▼
[2] Clients receive IntermissionBarrier
   │  -> Each client's PartyIntermissionController polls local state every 0.1s:
   │       ready = (Player.m_localPlayer != null)
   │               && (Player.m_localPlayer.transform.position.y < 4500f)
   │               && !AnyGamemodeSnapshotPending()
   │  -> As soon as ready == true, client sends PHUB_RestoreAck(legTransitionId, normalizedSteamId, posY) to server
   ▼
[3] Server evaluates PartyIntermissionBarrier.IsBarrierSatisfied(...) every tick:
   │  Condition A (HARD): AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode") == null
   │  Condition B (RESTORE):
   │       (Every connected human peer has sent PHUB_RestoreAck for legTransitionId)
   │       OR (All connected human player ZDOs satisfy zdo.GetPosition().y < 4500f)
   │       OR (BarrierElapsedSeconds >= 6.0f safety timeout — logs warning with unacked peer IDs)
   │
   │  NOTE: If Condition A is STILL non-null after 6.0s, barrier refuses to launch Leg i+1
   │        and aborts to Idle with an explicit host warning rather than corrupting snapshots!
   ▼
[4] Barrier cleared -> Phase = IntermissionVoting
   │  -> Remaining time of the 10.0s Intermission window (min 3.0s voting floor if barrier took >7s?
   │     No: total intermission is max(10.0s, barrierElapsed + 3.0s) so players ALWAYS get at least 3s
   │     to read standings & cast a [1]/[2]/[3] vote, and exactly 10.0s in the normal <2s restore case!)
   │  -> Clients press [1], [2], or [3] (or click card) -> sends PHUB_Vote(legTransitionId, cardIndex 0..2)
   ▼
[5] Intermission countdown reaches 0.0s:
   │  -> Server resolves winning card (deterministic tie-breaker: lowest card index)
   │  -> Merges winning card's Arena + TwistPreset into Leg i+1 spec
   │  -> Re-verifies ActiveGamemode == null
   │  -> Calls nextProvider["StartLegServer"](legSpec)
   │  -> Phase = RunningLeg; broadcasts PHUB_PlaylistState
```

#### 3-Card Next-Leg Map/Twist Vote Generator (`PartyVoteGenerator.cs`, Pure C# Testable)
Given the upcoming `PlaylistLegSpec` (its `ModId`, `SubMode`, and available `GetArenas()`), generates 3 distinct, exciting vote options:
- **Card `[1]` — Classic Pick:** Scheduled arena (or top default arena) with `"Standard"` twist.
- **Card `[2]` — Map Remix:** Alternate arena from `GetArenas()` (cycling deterministically without duplicating Card 1) with a fun twist preset tailored to `ModId` (e.g., PropHunt: `"PartyChaos"` / `"TinyTerror"`; Flood: `"HighTide"` / `"StormSurge"`; Deathrun: `"FreeRun"` / `"DoubleSpeed"`; TTT: `"LowGravityValkyrieLeap"` / `"GoldenCrossbowsOnly"`).
- **Card `[3]` — Wildcard Twist:** Third arena (or fallback to scheduled arena) with a high-intensity twist preset (e.g., `"NightHunt"`, `"Hardcore"`, `"ChaosMode"`).

---

### 3.3 All-Night Viking Crown Scoring & Persistence (`Core/VikingCrownLedger.cs` — Pure C# Testable)

Every completed round reported on `"ValheimPartyMods.OnRoundCompleted"` awards **Viking Crowns** to human players (bot/AI entries are strictly filtered out before scoring):

| Achievement | Crowns Awarded | Qualification Rule |
|---|---|---|
| **Round Win / 1st Place** | **`+3 Crowns`** | `Placement == 1` OR (`WonRound == true` and player survived / primary winner) |
| **Winning Team (Eliminated) / 2nd–3rd Place / Siege Extraction** | **`+2 Crowns`** | Not already awarded `+3`, AND (`WonRound == true` OR `Placement == 2` OR `Placement == 3`) |
| **Participation** | **`+1 Crown`** | Every remaining human player in `"Players"` who completed the round |
| **Round MVP Bonus** | **`+1 Bonus Crown`** *(stacks!)* | `IsMvp == true` (maximum `+4 Crowns` per round: `+3` Win + `+1` MVP) |

*(Note: `+3`, `+2`, and `+1` are mutually exclusive base tier awards per round — a player gets their highest qualifying tier (`3`, `2`, or `1`), plus `+1` stackable bonus if `IsMvp == true`.)*

#### Player Identity Normalization & Bot Filtering
- Normalize every `"SteamId"` via `NormalizeSteamId(string raw)`:
  - Bare 17-digit Steam64 `"76561198000000001"` -> `"Steam_76561198000000001"`.
  - Already prefixed `"Steam_76561198000000001"` -> preserved verbatim.
  - Reject empty strings, `"0"`, `"Steam_0"`, negative IDs, or prefixes `"Bot_"`, `"AI_"`, `"NPC_"`, `"Synthetic_"` (never inserted into the ledger).

#### Deterministic Tiebreakers
Standings sort descending by:
1. `TotalCrowns` (desc)
2. `RoundWins` (desc)
3. `MvpCount` (desc)
4. `TotalRawScore` (desc)
5. `SteamId` (`StringComparer.Ordinal`, asc)

#### Persistence (`BepInEx/config/ValheimPartyHub/PartyNightStandings.json`)
- Stored atomically (write to `.tmp` then `File.Copy(..., overwrite: true)` + delete `.tmp`) after every round and on `/party reset`.
- Schema tracks `NightId` (UTC timestamp), `RoundsPlayed`, and per-player records: `SteamId`, `DisplayName`, `TotalCrowns`, `RoundWins`, `MvpCount`, `RoundsPlayed`, `TotalRawScore`, `LastMvpTitle`, and `CrownsByMod` (`Dictionary<string, int>` for `"PropHunt"`, `"TTT"`, `"Flood"`, `"Deathrun"`).
- Uses a lightweight zero-dependency pure-C# JSON serializer (`PartyHubJson.cs`) so it compiles identically on both `net48` (with Valheim's `netstandard.dll`) and `net8.0` xUnit tests without adding `Newtonsoft.Json` or `System.Text.Json` package conflicts!
- `/party reset` (or the Host `Reset Night` button in Tab 2) clears the ledger, persists the empty state, and broadcasts `PHUB_CrownStandings` to all peers.

---

### 3.4 Victory Podium Ceremony & `[F2]` Modal UI

#### Victory Podium Ceremony (`UI/VictoryPodiumController.cs`)
- When the final leg in the playlist finishes and the restore barrier clears, the server enters `PartyPlaylistPhase.VictoryPodium`, broadcasts `PHUB_CrownStandings` + `PHUB_PodiumEmote` (`top1SteamId`, `top2SteamId`, `top3SteamId`, `durationSeconds = 15f`), and holds the ceremony overlay for `15s` (or until the host clicks **Dismiss** / runs `/party stop`).
- **Zero-ZDO Native Emote Trigger (Client-Side, gated `!GUIManager.IsHeadless()`):**
  - Each client checks its own normalized local `SteamId` against the Top 3 podium list and calls Valheim 1.0's native 2-arg `Player.m_localPlayer.StartEmote(emoteName, oneshot: true)`:
    - **1st Place Champion:** `"cheer"` (or `"flex"` on re-trigger)
    - **2nd Place:** `"flex"`
    - **3rd Place:** `"dance"`
    - **4th+ Place Participants:** `"clap"` (or `"thumbsup"`)
  - **Zero ZDOs spawned** — no podium prop prefabs, no world clutter, 100% safe anywhere in Midgard.
- **Podium HUD Overlay:** Displays Gold / Silver / Bronze Viking Crown banners, total Crowns, per-mod Crown breakdown badges (`PH`, `TTT`, `VF`, `DR`), MVP titles earned tonight, and a 1-click **Start Another Night** / **Close** bar for the host.

#### `[F2]` Party Night Hub Modal (`UI/PartyHubModal.cs`)
- Gated behind `!GUIManager.IsHeadless()`. Uses clean IMGUI (matching ValheimPropHunt `[F4]`, ValheimFlood `[F7]`, and ValheimDeathrun `[F8]` modal conventions with cursor unlock & camera/attack input lock while open).
- **Header Bar:** Title `"VALHEIM PARTY NIGHT HUB v1.0.0"`, live active-gamemode status pill (`IDLE` / `ACTIVE: PropHunt` / `INTERMISSION 8s`), installed-mod counter (`4/4 Mods Ready`), and `[Shift+F2] = Vanilla Network Panel` hint.
- **3 Tabs:**
  1. **Tab 1 — Quick Launch & Playlist:**
     - **Installed Mod Strip (4 cards):** Shows `Prop Hunt`, `TTT`, `Flood`, `Deathrun` with green **`READY vX.Y.Z [F4/F6/F7/F8]`** or gray **`NOT INSTALLED`** badges, plus 1-click **Quick Launch (1 Round)** buttons for each installed mod.
     - **1-Click Party Night Presets:** Buttons for **Classic Variety Night**, **Chaos Gauntlet**, and **Social Deduction Night** (host-only when on server; non-hosts see a clean `"Host controls playlist"` status bar).
     - **Custom Queue Builder:** Dropdowns/steppers for Mod, SubMode, Arena, Rounds (`1..10`), Bots (`0..12`), Twist Preset + **+ Add Leg** button; ordered leg list with **Up / Down / Remove** controls.
     - **Transport Bar:** **Start Playlist**, **Skip to Next Leg**, **Stop Party Night**.
  2. **Tab 2 — Viking Crown Standings:**
     - Ranked leaderboard table (`#`, `Viking`, `Crowns`, `Wins`, `MVPs`, `PH`, `TTT`, `VF`, `DR`, `Latest Title`).
     - Footer showing total rounds played tonight + Host **Reset Night** button (2-click confirm to prevent accidental wipe).
  3. **Tab 3 — Suite Hotkeys & Commands:**
     - Compact **31-Hotkey Reference Card** grouped cleanly across all 5 mods (`ValheimPartyHub [1]`, `ValheimPropHunt [12]`, `ValheimTTT [10]`, `ValheimFlood [4]`, `ValheimDeathrun [4]`), highlighting `[Shift+F2]` for vanilla `ConnectPanel`.
     - Compact Chat & Console Command table (`/party`, `/ph`, `/ttt`, `/flood`, `/dr`).

#### Bifrost Intermission Overlay (`UI/PartyIntermissionHud.cs`)
- Automatically shown during `IntermissionBarrier` and `IntermissionVoting` phases (zero manual keypress needed; does not trap mouse unless cursor is shown, and supports keyboard `[1]`/`[2]`/`[3]` shortcuts when chat & console are closed!).
- Top banner: `"BIFROST INTERMISSION — NEXT: <ModName> (<SubMode>) — <countdown>s"` + Snapshot Restore status badge (`"Syncing inventories 4/4..."` -> `"All Vikings Restored!"`).
- Left panel: Top 6 **All-Night Viking Crown Standings** with live delta badges (`+3`, `+4 MVP`).
- Right panel: **3 Interactive Vote Cards** (`[1]`, `[2]`, `[3]`) showing Arena name, Twist description, and live vote tally bars.

#### RPC Protocol (`Network/PartyHubRpc.cs` — `PHUB_*` Prefix Only)

| RPC Name | Direction | Payload |
|---|---|---|
| `PHUB_PlaylistState` | Server -> `ZRoutedRpc.Everybody` | Serialized `PartyPlaylistPhase`, current/next leg metadata, remaining timer, restore barrier progress (`ackedCount/totalHumans`), 3 vote cards + live tally counts, active/installed mod summary. |
| `PHUB_CrownStandings` | Server -> `ZRoutedRpc.Everybody` | Serialized `VikingCrownLedger` snapshot (night ID, rounds played, sorted player rows with per-mod crowns). |
| `PHUB_HostCmd` | Client -> Server (admin/host validated!) | Command enum (`StartPreset`, `StartCustomQueue`, `QuickLaunchMod`, `NextLeg`, `StopPlaylist`, `ResetStandings`) + JSON/string payload. Server verifies sender is local host or in `ZNet.instance.m_adminList` (normalized `"Steam_<id64>"`). |
| `PHUB_Vote` | Client -> Server | `(int legTransitionId, int cardIndex)` (`0..2`). Server keys votes by normalized sender `"Steam_<id64>"` (one vote per peer, changeable until countdown ends). |
| `PHUB_RestoreAck` | Client -> Server | `(int legTransitionId, float localPosY)` acknowledging local snapshot restoration & sky-arena exit. |
| `PHUB_PodiumEmote` | Server -> `ZRoutedRpc.Everybody` | `(string top1SteamId, string top2SteamId, string top3SteamId, float durationSec)` triggering local `Player.StartEmote` without spawning any ZDOs. |

#### Chat & Console Commands (`Commands/PartyHubCommands.cs`)
- Chat prefix: `/party <subcommand>`
- Jötunn `ConsoleCommand`: `Name => "party"`, plus aliases `party_start`, `party_next`, `party_stop`, `party_status`, `party_standings`, `party_reset`, `party_vote`.
- Subcommands:
  - `/party` or `/party menu` — Toggle `[F2]` Party Night Hub modal.
  - `/party status` — Print installed mods, active gamemode mutex, playlist leg progress, and current leader.
  - `/party start <variety|chaos|deduction>` — Launch a 1-click preset (host/admin).
  - `/party quick <prophunt|ttt|flood|deathrun> [submode] [arena]` — Quick-launch a single-leg match (host/admin).
  - `/party next` — Advance cleanly to the next playlist leg via the Bifrost Intermission Barrier (host/admin).
  - `/party stop` — Stop the active playlist & active gamemode cleanly (host/admin).
  - `/party vote <1|2|3>` — Cast or change intermission map/twist vote.
  - `/party standings` — Print Top 10 All-Night Viking Crown Standings in chat/console.
  - `/party reset` — Reset all-night Viking Crown standings (host/admin).

---

## Section 4 — Complete `valheim-party-hub/` File Tree, `.csproj` & Parallel Waves (`PHUB-1..PHUB-4`)

### 4.1 Complete Repository File Tree

```text
valheim-party-hub/
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── release.yml
├── .gitignore
├── CHANGELOG.md
├── NuGet.Config
├── README.md
├── ValheimPartyHub.sln
├── packaging/
│   ├── icon.png                         # Valid 256x256 PNG (Viking Crown + Bifrost emblem)
│   ├── manifest.json                    # UTF-8 no-BOM, pins BepInExPack 5.4.2360 + Jotunn 2.30.3
│   └── thunderstore.toml                # namespace="nharder", name="ValheimPartyHub", version="1.0.0"
├── scripts/
│   └── package-thunderstore.py          # 4-way version parity + POSIX zip + SHA-256 sidecar
├── src/
│   └── ValheimPartyHub/
│       ├── ValheimPartyHub.csproj       # net48, pinned Valheim 1.0 matrix, UseValheimNetStandard
│       ├── Plugin.cs                    # [BepInPlugin], SoftDependencies, Harmony, Coordinator wiring
│       ├── Commands/
│       │   └── PartyHubCommands.cs      # /party chat patch + Jötunn ConsoleCommand (party / party_*)
│       ├── Config/
│       │   └── PartyHubConfig.cs        # MenuKey=KeyCode.F2, IntermissionSeconds=10f, BarrierTimeout=6f, PodiumSeconds=15f, EnablePodiumEmotes=true
│       ├── Core/
│       │   ├── PartyAppDomainBus.cs     # Zero-dep pure-BCL AppDomain bus reader/subscriber/invoker
│       │   ├── PartyHubEnums.cs         # PartyPlaylistPhase, PartyHostCmdType, PartyHubRpcNames
│       │   ├── PartyHubJson.cs          # Zero-dep deterministic JSON serializer/parser (net48 + net8.0)
│       │   ├── PartyHubModels.cs        # PlaylistLegSpec, VoteCard, CrownPlayerRecord, RoundSummaryDto
│       │   ├── PartyIntermissionBarrier.cs  # Pure-C# snapshot-restore barrier & vote resolution engine
│       │   ├── PartyPlaylistEngine.cs   # Pure-C# playlist state machine, presets, missing-mod filter
│       │   └── VikingCrownLedger.cs     # Pure-C# Crown scoring, human-only filter, tiebreakers, JSON persistence
│       ├── Match/
│       │   ├── PartyHubCoordinator.cs   # Server/client MonoBehaviour loop tying Engine + Bus + Barrier + RPCs
│       │   └── PartyIntermissionController.cs # Client restore monitor (Y<4500f -> PHUB_RestoreAck) + server barrier tick
│       ├── Network/
│       │   └── PartyHubRpc.cs           # PHUB_* ZRoutedRpc registration, serialization, admin authorization
│       ├── Patches/
│       │   └── ConnectPanelPatch.cs     # 4-line Harmony Prefix on ConnectPanel.Update() ([Shift+F2] pass-through)
│       └── UI/
│           ├── PartyHubModal.cs         # [F2] 3-tab IMGUI modal (Quick Launch/Playlist, Standings, 31-Hotkey Reference)
│           ├── PartyIntermissionHud.cs  # 10s Bifrost Intermission overlay (Standings + 3-Card Vote [1]/[2]/[3])
│           └── VictoryPodiumController.cs # Podium overlay + local Player.StartEmote ceremony (0 ZDOs)
└── tests/
    └── ValheimPartyHub.Tests/
        ├── ValheimPartyHub.Tests.csproj # net8.0, xUnit 2.9.2, Mono.Cecil 0.11.6
        ├── CecilApiAuditTests.cs        # Full assembly_* CIL audit, ConnectPanel.Update & StartEmote audit, 0 ZDO.Set, 0 Queue<T>, PHUB_ prefix, F2 hotkey, 4-way version parity
        ├── PartyAppDomainBusTests.cs    # Pure-BCL Providers + OnRoundCompleted round-trip tests
        ├── PartyIntermissionBarrierTests.cs # RestoreAck, ZDO Y<4500f, 6s timeout, mutex-busy abort, vote tie-breakers
        ├── PartyPlaylistEngineTests.cs  # Presets, missing-mod filtering, custom queue, leg transitions
        └── VikingCrownLedgerTests.cs    # +3/+2/+1/+1 MVP math, bot filtering, SteamId normalization, tiebreakers, JSON persistence
```

### 4.2 Exact `ValheimPartyHub.csproj` (`net48`)

```xml
<Project>
  <Import Project="Sdk.props" Sdk="Microsoft.NET.Sdk" />

  <PropertyGroup>
    <TargetFramework>net48</TargetFramework>
    <AssemblyName>ValheimPartyHub</AssemblyName>
    <RootNamespace>ValheimPartyHub</RootNamespace>
    <Version>1.0.0</Version>
    <LangVersion>latest</LangVersion>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    <Nullable>disable</Nullable>
    <Deterministic>true</Deterministic>
    <GenerateAssemblyInfo>true</GenerateAssemblyInfo>
    <TreatWarningsAsErrors>false</TreatWarningsAsErrors>
    <NoWarn>$(NoWarn);Harmony003</NoWarn>

    <!-- Resolve Valheim 1.0 Managed DLLs from MANAGED_DIR or shared workspace cache -->
    <ManagedDir Condition="'$(ManagedDir)' == '' and '$(MANAGED_DIR)' != ''">$(MANAGED_DIR)</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == '' and Exists('$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll')">$(MSBuildProjectDirectory)/../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
    <ManagedDir Condition="'$(ManagedDir)' == ''">$(MSBuildProjectDirectory)/../../../.valheim-server/valheim_server_Data/Managed</ManagedDir>
  </PropertyGroup>

  <ItemGroup>
    <AssemblyAttribute Include="System.Runtime.CompilerServices.InternalsVisibleTo">
      <_Parameter1>ValheimPartyHub.Tests</_Parameter1>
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
    <Reference Include="Splatform" HintPath="$(ManagedDir)/Splatform.dll" Publicize="true" Private="false" Condition="Exists('$(ManagedDir)/Splatform.dll')" />
    <Reference Include="UnityEngine" HintPath="$(ManagedDir)/UnityEngine.dll" Private="false" />
    <Reference Include="UnityEngine.CoreModule" HintPath="$(ManagedDir)/UnityEngine.CoreModule.dll" Private="false" />
    <Reference Include="UnityEngine.UI" HintPath="$(ManagedDir)/UnityEngine.UI.dll" Private="false" />
    <Reference Include="UnityEngine.UIModule" HintPath="$(ManagedDir)/UnityEngine.UIModule.dll" Private="false" />
    <Reference Include="UnityEngine.InputLegacyModule" HintPath="$(ManagedDir)/UnityEngine.InputLegacyModule.dll" Private="false" />
    <Reference Include="UnityEngine.IMGUIModule" HintPath="$(ManagedDir)/UnityEngine.IMGUIModule.dll" Private="false" />
    <Reference Include="UnityEngine.TextRenderingModule" HintPath="$(ManagedDir)/UnityEngine.TextRenderingModule.dll" Private="false" />
    <Reference Include="Unity.TextMeshPro" HintPath="$(ManagedDir)/Unity.TextMeshPro.dll" Private="false" />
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

  <Import Project="Sdk.targets" Sdk="Microsoft.NET.Sdk" />
</Project>
```

### 4.3 Exact `ValheimPartyHub.Tests.csproj` (`net8.0` + `Mono.Cecil 0.11.6`)

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>
    <RollForward>Major</RollForward>
    <LangVersion>latest</LangVersion>
    <IsPackable>false</IsPackable>
    <IsTestProject>true</IsTestProject>
    <DefineConstants>$(DefineConstants);UNIT_TESTS</DefineConstants>
    <RepoRoot>$([System.IO.Path]::GetFullPath('$(MSBuildProjectDirectory)/../..'))</RepoRoot>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.11.1" />
    <PackageReference Include="xunit" Version="2.9.2" />
    <PackageReference Include="xunit.runner.visualstudio" Version="2.8.2" />
    <PackageReference Include="Mono.Cecil" Version="0.11.6" />
  </ItemGroup>

  <ItemGroup>
    <ProjectReference Include="../../src/ValheimPartyHub/ValheimPartyHub.csproj" ReferenceOutputAssembly="false" SkipGetTargetFrameworkProperties="true" />
  </ItemGroup>

  <!-- Pure-C# logic compiled directly into tests (zero UnityEngine / assembly_valheim runtime load) -->
  <ItemGroup>
    <Compile Include="../../src/ValheimPartyHub/Core/PartyHubEnums.cs" Link="Linked/PartyHubEnums.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/PartyHubModels.cs" Link="Linked/PartyHubModels.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/PartyHubJson.cs" Link="Linked/PartyHubJson.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/PartyAppDomainBus.cs" Link="Linked/PartyAppDomainBus.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/VikingCrownLedger.cs" Link="Linked/VikingCrownLedger.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/PartyIntermissionBarrier.cs" Link="Linked/PartyIntermissionBarrier.cs" />
    <Compile Include="../../src/ValheimPartyHub/Core/PartyPlaylistEngine.cs" Link="Linked/PartyPlaylistEngine.cs" />
  </ItemGroup>
</Project>
```

### 4.4 Mandatory `Mono.Cecil 0.11.6` Static Audit Assertions (`CecilApiAuditTests.cs`)

`CecilApiAuditTests` inspects `src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll` statically with `Mono.Cecil` (NEVER `System.Reflection.Assembly.Load*` on any `assembly_*.dll`):
1. **Full `assembly_*` Member-Reference Audit:** Every type, method, and field reference targeting `assembly_valheim`, `assembly_utils`, `assembly_guiutils`, `gui_framework`, or `Splatform` resolves cleanly against `MANAGED_DIR`.
2. **Harmony Patch Target Audit:** Every `[HarmonyPatch]` attribute (`ConnectPanel.Update()`, chat command hooks, etc.) resolves to an exact existing target method with matching parameter types in `assembly_valheim.dll`.
3. **Emote Signature Audit:** Verifies `Player.StartEmote(System.String, System.Boolean)` call site matches Valheim 1.0 CIL.
4. **Zero-ZDO Guarantee:** Asserts **ZERO (`0`)** CIL references to `ZDO.Set(...)`, `ZDOMan.CreateNewZDO(...)`, or `ZDOMan.DestroyZDO(...)` inside `ValheimPartyHub.dll` (PartyHub only reads `ZDO.GetPosition()` passively for barrier checks!).
5. **Zero `Queue<T>` Guardrail:** Asserts **ZERO (`0`)** references to `System.Collections.Generic.Queue<T>` anywhere in `ValheimPartyHub.dll`.
6. **RPC Prefix Isolation:** Verifies every string constant in `PartyHubRpcNames` starts with `"PHUB_"` and every `ZRoutedRpc.Register` / `InvokeRoutedRPC` call uses `PHUB_*`.
7. **4-Way Version Parity:** Asserts identical SemVer across `Plugin.cs`, `ValheimPartyHub.csproj`, `packaging/manifest.json`, and `packaging/thunderstore.toml`.

### 4.5 Parallel Execution Waves & Strict Non-Overlapping File Ownership

#### Wave A — `ValheimPartyHub v1.0.0` Core & UI (4 Parallel Subagents: `PHUB-1..PHUB-4`)

| Worker | Role | Exclusive Owned Files (Zero Overlap) |
|---|---|---|
| **`PHUB-1`** | Core, Config, Bus & Ledger | `src/ValheimPartyHub/Config/PartyHubConfig.cs`<br>`src/ValheimPartyHub/Core/PartyHubEnums.cs`<br>`src/ValheimPartyHub/Core/PartyHubModels.cs`<br>`src/ValheimPartyHub/Core/PartyHubJson.cs`<br>`src/ValheimPartyHub/Core/PartyAppDomainBus.cs`<br>`src/ValheimPartyHub/Core/VikingCrownLedger.cs` |
| **`PHUB-2`** | Match, Playlist, Barrier, RPC & Patch | `src/ValheimPartyHub/Core/PartyPlaylistEngine.cs`<br>`src/ValheimPartyHub/Core/PartyIntermissionBarrier.cs`<br>`src/ValheimPartyHub/Match/PartyHubCoordinator.cs`<br>`src/ValheimPartyHub/Match/PartyIntermissionController.cs`<br>`src/ValheimPartyHub/Network/PartyHubRpc.cs`<br>`src/ValheimPartyHub/Patches/ConnectPanelPatch.cs`<br>`src/ValheimPartyHub/Commands/PartyHubCommands.cs` |
| **`PHUB-3`** | `[F2]` Modal, Intermission HUD & Podium | `src/ValheimPartyHub/UI/PartyHubModal.cs`<br>`src/ValheimPartyHub/UI/PartyIntermissionHud.cs`<br>`src/ValheimPartyHub/UI/VictoryPodiumController.cs` |
| **`PHUB-4`** | Tests, Packaging, Icon, Docs & CI | `tests/ValheimPartyHub.Tests/CecilApiAuditTests.cs`<br>`tests/ValheimPartyHub.Tests/PartyAppDomainBusTests.cs`<br>`tests/ValheimPartyHub.Tests/PartyIntermissionBarrierTests.cs`<br>`tests/ValheimPartyHub.Tests/PartyPlaylistEngineTests.cs`<br>`tests/ValheimPartyHub.Tests/VikingCrownLedgerTests.cs`<br>`packaging/manifest.json`<br>`packaging/thunderstore.toml`<br>`packaging/icon.png` (256×256 PNG generator + file)<br>`scripts/package-thunderstore.py`<br>`README.md`, `CHANGELOG.md`, `.gitignore`, `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
| **Coordinator** | Solution Wiring & Gate | `ValheimPartyHub.sln`, `NuGet.Config`, `src/ValheimPartyHub/ValheimPartyHub.csproj`, `src/ValheimPartyHub/Plugin.cs`, `tests/ValheimPartyHub.Tests/ValheimPartyHub.Tests.csproj`, `dotnet build`, `dotnet test`, packaging, git repo creation & submodule registration |

#### Wave B — 4-Mod Pure-BCL `PartyHubBridge.cs` Registration (4 Parallel Subagents: `BRIDGE-1..BRIDGE-4`)

After `ValheimPartyHub v1.0.0` compiles and passes all tests, fan out 4 parallel subagents (one per existing gamemode repo — zero cross-repo file overlap) to wire the ~40-line `Core/PartyHubBridge.cs` adapter and emit `"ValheimPartyMods.OnRoundCompleted"` on server round end:

| Worker | Repository | Exclusive Files | Integration Notes |
|---|---|---|---|
| **`BRIDGE-1`** | `valheim-prop-hunt/` | `Core/PartyHubBridge.cs` + `Plugin.cs` hook + round-end hook | Registers `"PropHunt"`, wires `SubMode` (`MatchMode` + `RulePreset`), `Arena`, `Rounds`, `Bots`; publishes human-only round summary (`WonRound`, `Placement`, `RawScore`, `IsMvp`, `MvpTitle`). |
| **`BRIDGE-2`** | `valheim-ttt/` | `Core/PartyHubBridge.cs` + `Plugin.cs` hook + round-end hook | Registers `"TTT"`; `StartLegServer` calls `TttSessionGate.ActivateServerSession(..., runtimeForce: true)` and broadcasts client activation; `StopLegServer` restores snapshots and calls `TttSessionGate.DeactivateServerSession()`. **Zero unauthorized `ZDO.Set(`** (strictly preserves TTT firewall!). |
| **`BRIDGE-3`** | `valheim-flood/` | `Core/PartyHubBridge.cs` + `Plugin.cs` hook + round-end hook | Registers `"Flood"`, wires `FloodGameMode` (`ClassicFlood`, `TeamFlood`, `DrakkarWars`, `PracticeDockyard`), basin selection, rounds, bots; publishes human-only round summary. |
| **`BRIDGE-4`** | `valheim-deathrun/` | `Core/PartyHubBridge.cs` + `Plugin.cs` hook + round-end hook | Registers `"Deathrun"`, wires `DeathrunGameMode` (`LokisGauntlet`, `DraugrSiege`, `KnockbackDerby`), course selection (`BifrostRun`, `AshlandsForgeRun`, `DeepNorthGlacierRun`), rounds, bots; publishes human-only round summary. |

Coordinator then runs full `dotnet build -c Release`, `dotnet test`, and Thunderstore re-packaging across all 5 repos!

---

## Section 5 — Milestone 6: 5-Mod Workspace Unification & 1-Command Friend Bundler

### 5.1 `scripts/build-party-bundle.py` & `./scripts/party-mods.sh bundle-party-pack`

Create `/Users/nharder/Desktop/Games/valheim-mods/scripts/build-party-bundle.py` (Python 3 standard library only, zero pip dependencies, deterministic POSIX zip paths) wired into `./scripts/party-mods.sh bundle-party-pack`.

Running `./scripts/party-mods.sh bundle-party-pack` reads the verified Release DLLs / individual dist zips + manifests from all 5 submodules and emits **TWO ready-to-share artifacts** into root `/Users/nharder/Desktop/Games/valheim-mods/dist/` along with `.sha256` sidecars:

#### Artifact 1 — `dist/ValheimPartySuite-AllInOne-1.0.0.zip` (+ `.sha256`)
- **Purpose:** **100% offline install TODAY** — send this single `.zip` to friends over Discord/Drive; in **r2modman** or **Gale**, they simply click **Settings -> Import local mod -> Select `ValheimPartySuite-AllInOne-1.0.0.zip`** (with BepInExPack + Jotunn installed automatically or alongside) and launch!
- **Exact POSIX Archive Layout:**
  ```text
  manifest.json
  icon.png
  README.md
  CHANGELOG.md
  plugins/ValheimPropHunt/ValheimPropHunt.dll
  plugins/ValheimTTT/ValheimTTT.dll
  plugins/ValheimFlood/ValheimFlood.dll
  plugins/ValheimDeathrun/ValheimDeathrun.dll
  plugins/ValheimPartyHub/ValheimPartyHub.dll
  config/com.nharder.valheimprophunt.cfg
  config/com.valheimttt.mod.cfg
  config/com.nharder.valheimflood.cfg
  config/com.nharder.valheimdeathrun.cfg
  config/com.nharder.valheimpartyhub.cfg
  ```
- **`manifest.json` (UTF-8 without BOM):**
  ```json
  {
    "name": "ValheimPartySuite_AllInOne",
    "version_number": "1.0.0",
    "website_url": "https://github.com/NickHarder/valheim-mods",
    "description": "All-in-One Valheim 1.0 Party Night Suite: ValheimPartyHub [F2] + Prop Hunt [F4] + TTT [F6] + Flood [F7] + Deathrun [F8] with pre-configured coexistence settings.",
    "dependencies": [
      "denikson-BepInExPack_Valheim-5.4.2360",
      "ValheimModding-Jotunn-2.30.3"
    ]
  }
  ```
- **Pre-Baked Coexistence Configs inside `config/`:**
  - `config/com.valheimttt.mod.cfg`: sets `WorldActivationMode = TttWorldNamesOnly` so TTT stays cleanly dormant on normal survival worlds until activated on a `TTT_*` world OR runtime-launched by `[F2]` Party Night Hub!
  - `config/com.nharder.valheimpartyhub.cfg`: sets `MenuKey = F2`, `IntermissionSeconds = 10`, `BarrierTimeoutSeconds = 6`, `EnablePodiumEmotes = true`.
  - Starter configs for PropHunt (`MenuKey = F4`), Flood (`MenuKey = F7`), and Deathrun (`MenuKey = F8`) locking in their non-overlapping quadrant coordinates and defaults.
- **Self-Verification built into `build-party-bundle.py`:**
  - Re-opens the generated zip and verifies: zero backslash paths, valid UTF-8 no-BOM `manifest.json`, `256x256` PNG `icon.png` IHDR, all 5 DLLs present with PE `MZ` magic bytes and exact byte-for-byte SHA-256 parity against the source Release/dist DLLs, and writes `dist/ValheimPartySuite-AllInOne-1.0.0.zip.sha256`.

#### Artifact 2 — `dist/ValheimPartyNight-Profile.r2z` (+ `.sha256`)
- **Purpose:** **1-Click r2modman / Gale Profile Import** (**Import profile -> From file -> `ValheimPartyNight-Profile.r2z`**) once the 5 individual packages are published to Thunderstore via `tcli`!
- **Exact POSIX Archive Layout (r2modman / Gale `.r2z` Spec):**
  ```text
  export.r2x
  config/com.nharder.valheimprophunt.cfg
  config/com.valheimttt.mod.cfg
  config/com.nharder.valheimflood.cfg
  config/com.nharder.valheimdeathrun.cfg
  config/com.nharder.valheimpartyhub.cfg
  config/ValheimPropHunt/PropHuntBalance.json
  config/ValheimTTT/WeaponAndGadgetBalance.json
  config/ValheimFlood/FloodBalance.json
  config/ValheimDeathrun/DeathrunBalance.json
  ```
- **`export.r2x` Schema (Dynamically Reads Exact Versions from Each Submodule's `packaging/manifest.json`):**
  ```yaml
  profileName: ValheimPartyNight
  mods:
    - name: denikson-BepInExPack_Valheim
      version:
        major: 5
        minor: 4
        patch: 2360
      enabled: true
    - name: ValheimModding-Jotunn
      version:
        major: 2
        minor: 30
        patch: 3
      enabled: true
    - name: nharder-ValheimPropHunt
      version:
        major: 1
        minor: 5
        patch: 0
      enabled: true
    - name: nharder-ValheimTTT
      version:
        major: 3
        minor: 4
        patch: 0
      enabled: true
    - name: nharder-ValheimFlood
      version:
        major: 1
        minor: 0
        patch: 0
      enabled: true
    - name: nharder-ValheimDeathrun
      version:
        major: 1
        minor: 0
        patch: 0
      enabled: true
    - name: nharder-ValheimPartyHub
      version:
        major: 1
        minor: 0
        patch: 0
      enabled: true
  ```
- **Default Live Balance JSON Generation:** If a default balance JSON template exists in a submodule (or via embedded canonical defaults in `build-party-bundle.py`), writes clean valid JSON for all 4 Live Balance Studios into `config/<Mod>/...Balance.json` inside the `.r2z` profile so every friend starts with identical balanced presets.
- Writes `dist/ValheimPartyNight-Profile.r2z.sha256` and re-opens the `.r2z` zip to validate POSIX paths, `export.r2x` presence & 7 pinned mods, and valid UTF-8 JSON for all bundled balance files.

---

### 5.2 Root Workspace Upgrades (5-Mod Parity)

| File | Required Upgrades |
|---|---|
| **`scripts/party-mods.sh`** | 1. Extend `--mod` validation & dispatch across all commands (`build`, `test`, `package`, `publish-thunderstore`, `launch-macos`, `stage-server`) to accept **`all\|prophunt\|ttt\|flood\|deathrun\|partyhub`**.<br>2. Add `PHUB_DIR`, `PHUB_SLN`, `PHUB_DLL`, `PHUB_TEST_CSPROJ` variables and `partyhub` cases in `build_one`, `test_one`, `package_one`, `publish_one_thunderstore`, `cmd_launch_macos`, and `cmd_stage_server`.<br>3. Add new subcommand **`bundle-party-pack`** invoking `python3 "${ROOT_DIR}/scripts/build-party-bundle.py" "$@"`.<br>4. Generate starter **`config/com.nharder.valheimpartyhub.cfg`** during `stage-server` (alongside the existing 4 configs) and stage `plugins/ValheimPartyHub/ValheimPartyHub.dll` in both `launch-macos` and `stage-server`. |
| **`scripts/verify-coexistence.py`** | Upgrade to full **5-Mod Coexistence & Bundle Audit**:<br>- **Check 1 (Hotkeys):** Enforce **31 unique default hotkeys (`0` collisions)** (`12 PH + 10 TTT + 4 Flood + 4 Deathrun + 1 PartyHub [F2]`), plus assert `ConnectPanelPatch.cs` contains `ConnectPanel` + `LeftShift`/`RightShift` pass-through!<br>- **Check 2 (Spatial Isolation):** Keep 4-quadrant `>= 8,192m`, TTT Holding `>= 1,024m`, Flood NW deep-ocean bounds, and assert PartyHub defines `0` world/arena coordinate configs.<br>- **Check 3 (RPCs, ZDOs & AppDomain Bus):** Enforce **5 disjoint RPC prefixes** (`PH_*`, `TTT_*`, `VF_*`, `DR_*`, `PHUB_*`), **4 ZDO prefixes** (`ph_*`, `ttt_*`, `vf_*`, `dr_*`) + **ZERO (`0`) ZDO keys / `0` `zdo.Set(` calls in `valheim-party-hub/src`**, 4-way `"ValheimPartyMods.ActiveGamemode"` mutex, AND **`"ValheimPartyMods.Providers"` + `"ValheimPartyMods.OnRoundCompleted"` registration verified across all 4 gamemode mods (`PartyHubBridge.cs`) plus consumer verification in `ValheimPartyHub`**.<br>- **Check 4 (5-Zip Thunderstore + Friend Bundle + 5-DLL Staging Parity):** Validate all **5** individual Thunderstore zips (`ValheimPropHunt`, `ValheimTTT`, `ValheimFlood`, `ValheimDeathrun`, `ValheimPartyHub`), identical pinned dependencies across all 5 manifests, **`dist/ValheimPartySuite-AllInOne-1.0.0.zip`** (+ `.sha256`, all 5 DLLs matching source SHA-256 + coexistence configs), **`dist/ValheimPartyNight-Profile.r2z`** (+ `.sha256`, `export.r2x` pinning all 7 packages), and clean 5-DLL staging into a temp `BepInEx/plugins/` directory! |
| **`.github/workflows/ci.yml`** | 1. Lint `scripts/*.sh`, `scripts/verify-coexistence.py`, and `scripts/build-party-bundle.py`.<br>2. Update step names from "both mods" to **"all 5 mods"**.<br>3. Add step `Build Friend Party Bundle (All-in-One zip + .r2z profile)` running `./scripts/party-mods.sh bundle-party-pack`.<br>4. Run `./scripts/party-mods.sh verify-coexistence` (5-mod + bundle audit).<br>5. Upload **all 5 individual Thunderstore zips + `.sha256` sidecars** AND **`dist/ValheimPartySuite-AllInOne-*.zip*`** AND **`dist/ValheimPartyNight-Profile.r2z*`** via `actions/upload-artifact@v4`. |
| **`Makefile`** | Update header/help text to 5-mod suite (`MOD=all\|prophunt\|ttt\|flood\|deathrun\|partyhub`), add **`bundle-party-pack`** `.PHONY` target wrapping `$(PARTY_CLI) bundle-party-pack`, and update `verify-coexistence` description (31 hotkeys, 5 mods, friend bundles). |
| **`docker-compose.yml`** | Update comments, `SERVER_NAME` (`"Valheim Party Night (Hub + Prop Hunt + TTT + Flood + Deathrun)"`), and staged DLL/config manifest to include `ValheimPartyHub/ValheimPartyHub.dll` and `com.nharder.valheimpartyhub.cfg`, noting that hosts can launch TTT directly from `PartyWorld` via `[F2]` / `/party` without changing `WORLD_NAME`. |
| **`scripts/install-windows.ps1`** | 1. Update `[ValidateSet("All", "PropHunt", "TTT", "Flood", "Deathrun", "PartyHub")]`.<br>2. Add `ValheimPartyHub` entry to the mod installation catalog (local `valheim-party-hub/dist/ValheimPartyHub-*.zip`, local Release `net48` DLL, or GitHub Releases `NickHarder/valheim-party-hub` fallback with SHA-256 verification).<br>3. Emit starter `com.nharder.valheimpartyhub.cfg` alongside existing configs and update synopsis/examples. |
| **Root `README.md`** | Upgrade to the complete **5-Mod Valheim 1.0 Party Suite**:<br>- Add `ValheimPartyHub v1.0.0` (`[F2]`) section highlighting 1-click playlists, 10s Bifrost Intermission & Map/Twist Voting, All-Night Viking Crowns, Victory Podium emotes, and `[Shift+F2]` vanilla ConnectPanel pass-through.<br>- Add **1-Command Friend Onboarding** section showing both (A) offline `dist/ValheimPartySuite-AllInOne-1.0.0.zip` import in r2modman/Gale and (B) 1-click `dist/ValheimPartyNight-Profile.r2z` profile import.<br>- Update the Coexistence & Hotkey Reference table to all **5 mods / 31 unique hotkeys**. |

### 5.3 Parallel Execution Plan for Milestone 6 (`M6-1..M6-3`)

| Worker | Exclusive Owned Files (Zero Overlap) |
|---|---|
| **`M6-1`** | `scripts/build-party-bundle.py`<br>`scripts/party-mods.sh` |
| **`M6-2`** | `scripts/verify-coexistence.py`<br>`.github/workflows/ci.yml` |
| **`M6-3`** | `Makefile`<br>`docker-compose.yml`<br>`scripts/install-windows.ps1`<br>`README.md` |
| **Coordinator** | End-to-end verification: `./scripts/party-mods.sh build --mod all`, `test --mod all`, `package --mod all`, `bundle-party-pack`, `verify-coexistence`, `stage-server /tmp/party-server --mod all`, `publish-thunderstore --mod all --dry-run`, `launch-macos --mod all --dry-run`, git submodule registration & final push. |

---

## Section 6 — Mandatory Verification & Acceptance Gate (Milestones 5 & 6)

Before marking Milestones 5 and 6 complete, ALL checks below MUST pass with zero errors:

1. **`ValheimPartyHub v1.0.0` Build & Tests:**
   - Sandboxed `dotnet build ValheimPartyHub.sln -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal` -> **0 errors, 0 warnings**.
   - `dotnet test tests/ValheimPartyHub.Tests/ValheimPartyHub.Tests.csproj -c Release --no-build --disable-build-servers -v:minimal` -> **100% pass**, including:
     - Full `Mono.Cecil 0.11.6` `assembly_*` member-reference audit
     - `ConnectPanel.Update()` Harmony target audit & `Player.StartEmote(string, bool)` audit
     - **`0` `ZDO.Set(`** and **`0` `Queue<T>`** static assertions
     - 4-way version parity check (`1.0.0`)
     - Pure-C# unit suites (`PartyPlaylistEngine`, `VikingCrownLedger`, `PartyIntermissionBarrier`, `PartyAppDomainBus`).
2. **4-Mod `PartyHubBridge.cs` Verification:**
   - All 4 existing mods (`valheim-prop-hunt`, `valheim-ttt`, `valheim-flood`, `valheim-deathrun`) compile cleanly in Release and pass 100% of their existing + new tests (including `ValheimTTT`'s `0` unauthorized `zdo.Set(` firewall check).
3. **GitHub Repo, Tag & Submodule Registration:**
   - `NickHarder/valheim-party-hub` created, pushed (`main` + tag `v1.0.0`), GitHub Release `v1.0.0` published with `ValheimPartyHub-1.0.0.zip` + `.sha256`, and registered as git submodule `valheim-party-hub` in root `valheim-mods`.
4. **Friend Bundler & 5-Mod Coexistence Gate:**
   - `./scripts/party-mods.sh package --mod all` -> all 5 verified POSIX Thunderstore zips + `.sha256`.
   - `./scripts/party-mods.sh bundle-party-pack` -> `dist/ValheimPartySuite-AllInOne-1.0.0.zip` (+ `.sha256`) and `dist/ValheimPartyNight-Profile.r2z` (+ `.sha256`) verified.
   - `./scripts/party-mods.sh verify-coexistence` -> **4/4 checks PASS** (**31 unique hotkeys**, 4 quadrants `>= 8,192m`, 5 RPC prefixes, 4 ZDO prefixes + `0` in PartyHub, 4-way mutex + 4-way `Providers`/`OnRoundCompleted` bridge check, 5 Thunderstore zips + AllInOne zip + `.r2z` profile + 5-DLL staging parity).
   - `./scripts/party-mods.sh stage-server /tmp/party-server-5mod --mod all` and `./scripts/party-mods.sh launch-macos --mod all --dry-run` and `./scripts/party-mods.sh publish-thunderstore --mod all --dry-run` -> all PASS cleanly.
