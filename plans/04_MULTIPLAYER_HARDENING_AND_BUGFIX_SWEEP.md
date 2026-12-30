# Engineering Plan 04: Suite-Wide Multiplayer Hardening & Bugfix Sweep

> **Scope:** Comprehensive P0 / P1 / P2 multiplayer, physics, ZDO ownership, security, survival-map isolation, GC, and CI hardening release sweep across all 4 Valheim 1.0 party mods in `/Users/nharder/Desktop/Games/valheim-mods`:
> - **Release 4A — `ValheimPropHunt v1.6.0`** (`1.5.0 → 1.6.0`)
> - **Release 4B — `ValheimTTT v3.5.0`** (`3.4.0 → 3.5.0`)
> - **Release 4C — `ValheimFlood v1.1.0`** (`1.0.0 → 1.1.0`)
> - **Release 4D — `ValheimDeathrun v1.1.0`** (`1.0.0 → 1.1.0`)
> - **Suite-Wide CI & Regression Matrix**: Release + Daily Steam Depot Check workflows for Flood & Deathrun, survival-map `Minimap.UpdateExplore` fog-of-war protection across all 4 mods, and exhaustive `xUnit` + `Mono.Cecil 0.11.6` regression audits.

---

## 0. Global Engineering & Valheim 1.0 Guardrails

Every implementation worker executing this plan MUST strictly adhere to the workspace guardrails:

1. **Build & Package Matrix**:
   - Target `net48`, `<LangVersion>latest</LangVersion>`, `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`.
   - Pinned dependencies: `JotunnLib 2.30.3` (`ExcludeAssets="build;buildTransitive" PrivateAssets="all"`), `BepInEx.Core 5.4.21`, `HarmonyX 2.10.2` (NEVER `2.13+`), `BepInEx.AssemblyPublicizer.MSBuild 0.4.3`, `BepInEx.Analyzers 1.0.8`, `Mono.Cecil 0.11.6`.
   - Managed assemblies sourced exclusively from `.valheim-server/valheim_server_Data/Managed` (Valheim 1.0 AppID `896660` / Depot `896662`), NEVER `ValheimGameLibs`.
2. **Valheim 1.0 Non-Negotiable API Rules**:
   - Custom `Hoverable` implementations MUST implement all 3 methods: `GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`.
   - `ZInput.GetJoyRightStickX()` / `ZInput.GetJoyRightStickY()` are parameterless.
   - `Character.Message` takes 5 arguments (`bool log = false`).
   - `ZoneSystem.GetZone` uses 16-bit `Vector2s` and is strictly 2D `(X, Z)` (`y` is ignored).
   - `peer.m_socket.GetHostName()` returns `"Steam_<id64>"`; normalize via each mod's peer-ID helper.
   - `ZRoutedRpc.Everybody` is `public const long Everybody = 0L`.
   - Gate headless UI/Awake paths with `GUIManager.IsHeadless()` and server authority with `ZNet.instance.IsServer()` (NEVER `ZNet.IsDedicated()`).
   - **Never** load `assembly_valheim.dll` via `System.Reflection` inside unit tests; inspect statically with `Mono.Cecil 0.11.6`.
3. **Zero-ZDO & Persistence Hygiene**:
   - Client-only visual / deterministic clones (VFX explosions, Derby tiles, course beacons, Guess Who villager rigs) MUST wrap `UnityEngine.Object.Instantiate` in:
     ```csharp
     bool prevForceDisable = ZNetView.m_forceDisableInit;
     ZNetView.m_forceDisableInit = true;
     try { /* Instantiate & strip ZNetView/WearNTear */ }
     finally { ZNetView.m_forceDisableInit = prevForceDisable; }
     ```
   - All server-spawned ephemeral match ZDOs (raft pieces, basin geometry, Drakkar/Karve ships, catapults, powder kegs, barricades, traps, siege mobs) MUST set `zdo.Persistent = false` so a server crash never pollutes a player's survival world save.
4. **Pre-Completion Verification Gate**:
   - Before tagging or concluding any mod release, run `dotnet build -c Release` and `dotnet test` in that mod's repository with zero warnings-as-errors and 100% passing unit + `Mono.Cecil` static audits.

---

## 1. `ValheimPropHunt v1.6.0` Hardening Fixes

### 1.1 Version Bump Checklist (`1.5.0 → 1.6.0`)

| File | Exact Change |
|---|---|
| `valheim-prop-hunt/src/ValheimPropHunt/Plugin.cs` | `public const string PluginVersion = "1.6.0";` |
| `valheim-prop-hunt/src/ValheimPropHunt/ValheimPropHunt.csproj` | `<Version>1.6.0</Version>` |
| `valheim-prop-hunt/packaging/manifest.json` | `"version_number": "1.6.0"` |
| `valheim-prop-hunt/packaging/thunderstore.toml` | `versionNumber = "1.6.0"` |
| `valheim-prop-hunt/tests/ValheimPropHunt.Tests/HookCheckTests.cs` | Update expected plugin version assertion to `"1.6.0"` (if present) |

---

### 1.2 Fix PH-1 (P0): `GuessWho` Multiplayer Remote Villager Disguise Sync

- **Files**:
  - `valheim-prop-hunt/src/ValheimPropHunt/Core/PropHuntState.cs`
  - `valheim-prop-hunt/src/ValheimPropHunt/Disguise/DisguiseVisualController.cs` (lines `909-929`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/MatchStateMachine.cs` (lines `2526-2573`, `3890-3960`, `5000-5011`, and `HandleModeEventClient`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/GuessWhoNpcController.cs`
- **Root Cause**:
  1. In `DisguiseVisualController.SyncDisguiseVisuals(Player player)` (`lines 909-929`), when `PropHuntState.CurrentMode == MatchMode.GuessWho`, only `player == Player.m_localPlayer` receives `ApplyGuessWhoVariantVisual(player, (byte)PropHuntState.LocalGuessWhoVariantId)`. Every remote Hider explicitly hits the `else if` branch (`ClearDisguise(player)`), leaving remote Hiders rendered as fully armored Vikings to Seekers and spectators!
  2. Per-Hider `GuessWhoVariantId` (`byte`, `0..5`) was only unicast inside the Hider's private `ModeEventGuessWhoHiderTasks` / `ModeEventGuessWhoBodySwapGrant` packages and never written to a player ZDO or broadcast to Seekers/spectators (nor included in `SendFullSyncToPeer`).
- **ZDO & RPC Schema**:
  1. **Player ZDO key** in `PropHuntState.cs`:
     - `public static readonly int HashGuessWhoVariant = "ph_gw_variant".GetStableHashCode();`
     - Range: `int` (`-1` when not disguised / non-GuessWho; `0..5` active villager cloak/tunic variant).
     - Add `PropHuntState.SyncedGuessWhoVariantsByPlayerId` (`Dictionary<long, byte>`) + helpers:
       - `public static byte GetGuessWhoVariant(Player player)` — reads `SyncedGuessWhoVariantsByPlayerId` first (fast authoritative RPC mirror), falling back to `zdo.GetInt(HashGuessWhoVariant, -1)` clamped to `0..5`, or `LocalGuessWhoVariantId` for `Player.m_localPlayer`.
       - `public static bool TryGetGuessWhoVariant(Player player, out byte variantId)`
       - `public static void SetGuessWhoVariant(Player player, byte variantId)` — writes `zdo.Set(HashGuessWhoVariant, (int)variantId)` when `nview.IsOwner()`, and updates `SyncedGuessWhoVariantsByPlayerId[player.GetPlayerID()] = variantId`.
       - `public static void SetSyncedGuessWhoVariants(IReadOnlyDictionary<long, byte> map)` and `ClearSyncedGuessWhoVariants()`.
  2. **Broadcast RPC Sub-OpCode** in `MatchStateMachine.cs`:
     - Add `private const byte ModeEventGuessWhoHiderVariants = 16;` (next unused `ModeEvent*` byte on `_rpcModeEvent`).
     - Wire format (`ZPackage`):
       | Field | Type | Notes |
       |---|---|---|
       | `opCode` | `byte` | `ModeEventGuessWhoHiderVariants` |
       | `count` | `int` | Clamped `0..64` |
       | Repeated `count` times: `playerId` | `long` | `MatchParticipant.PlayerId` |
       | Repeated `count` times: `variantId` | `byte` | `0..5` (`GuessWhoNpcController.GetServerHiderVariant(playerId)`) |
- **Exact Implementation Changes**:
  1. **Server Broadcast & Ownership Write (`MatchStateMachine.cs`)**:
     - Implement `BroadcastGuessWhoHiderVariantsServer()` writing every alive Hider's `(playerId, variantId)` (plus any AI Hider Villager Bot IDs if applicable) into `_rpcModeEvent` with `ModeEventGuessWhoHiderVariants`, and calling `BroadcastRpc(_rpcModeEvent, pkg, HandleModeEventClient)`.
     - Call `BroadcastGuessWhoHiderVariantsServer()` immediately after:
       - `GuessWhoNpcController.StartRoundServer(...)` completes at round start.
       - Any Hider completes a `[G]` body swap (`SendGuessWhoBodySwapGrantServer` now also calls `BroadcastGuessWhoHiderVariantsServer()` so Seekers immediately see the swapped villager variant on the remote Hider!).
     - Inside `SendFullSyncToPeer(long peerUid)` (around lines `5000-5011`), immediately after sending `ModeEventGuessWhoNpcSync`, also send `ModeEventGuessWhoHiderVariants` so late-joining spectators see all Hiders as villagers instead of Vikings.
     - On the Hider client receiving `ModeEventGuessWhoHiderTasks` or `ModeEventGuessWhoBodySwapGrant`, call `PropHuntState.SetGuessWhoVariant(Player.m_localPlayer, newVariantId)` so the player's own ZDO (`ph_gw_variant`) replicates in lockstep with the RPC map.
     - On all clients receiving `ModeEventGuessWhoHiderVariants`, populate `PropHuntState.SetSyncedGuessWhoVariants(...)` and immediately re-run `DisguiseVisualController.SyncDisguiseVisuals(p)` for all `Player.GetAllPlayers()` so variant swaps snap visually on the same frame.
  2. **Client Visual Sync (`DisguiseVisualController.cs:909-929`)**:
     - Replace the local-only check:
       ```csharp
       if (PropHuntState.IsRoundActive && PropHuntState.CurrentMode == MatchMode.GuessWho)
       {
           if (role == PlayerRole.Hider && alive)
           {
               byte variantId = player == Player.m_localPlayer
                   ? (byte)Mathf.Clamp(PropHuntState.LocalGuessWhoVariantId, 0, 5)
                   : PropHuntState.GetGuessWhoVariant(player);
               ApplyGuessWhoVariantVisual(player, variantId);
           }
           else if (IsVisuallyDisguised(player))
           {
               ClearDisguise(player);
           }

           return;
       }
       ```
     - Verify `ApplyGuessWhoVariantVisual(Player player, byte variantId)` hides the player's armor/weapons/cape (`VisEquipment` / `SkinnedMeshRenderer` suppression matching `ApplyDisguise`) and attaches/updates the zero-ZDO `VillagerVisualRig` colored with `GuessWhoNpcController.GetVariantCloakColor(variantId)` and `GetVariantTunicColor(variantId)` for **both** local and remote players without touching `Player.m_localPlayer` camera state when `player != Player.m_localPlayer`.
     - Ensure `ClearDisguise(player)` cleanly destroys the remote `VillagerVisualRig` and restores vanilla `VisEquipment` meshes when a Hider is eliminated, round ends, or mode changes.

---

### 1.3 Fix PH-2 (P0): `GuessWho` `[G]` Key Collision

- **Files**:
  - `valheim-prop-hunt/src/ValheimPropHunt/Disguise/PropSampler.cs` (lines `66-70`, `166-169`, plus `TryGetLookedAtWhitelistedProp`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Disguise/HiderAbilityController.cs` (lines `310-316`)
- **Root Cause**:
  - Both `PropSampler.Tick()` (`KeyCode.G` default `PropHuntConfig.DisguiseKey`) and `GuessWhoNpcController` listen for `[G]` during `MatchMode.GuessWho`.
  - While `PropSampler.TrySampleAndDisguiseLocalPlayer()` explicitly guards `MatchMode.PropRoulette` (`lines 166-169`), it has NO guard for `MatchMode.GuessWho`. Pressing `[G]` while aiming near any whitelisted prop simultaneously triggers `TrySampleAndDisguiseLocalPlayer()` (writing `ph_disguiseHash`, consuming `LocalDisguiseSwapsUsed`, playing prop-morph SFX/cooldown errors) AND `GuessWhoNpcController.RequestLocalBodySwap()`.
- **Exact Implementation Changes**:
  1. Add a pure-C# static helper (testable in `ValheimPropHunt.Tests`!):
     ```csharp
     public static bool ShouldBlockPropSampling(MatchMode mode, PropHuntPhase phase)
     {
         if (mode == MatchMode.GuessWho)
         {
             return true;
         }

         return mode == MatchMode.PropRoulette && phase == PropHuntPhase.ActiveHunt;
     }
     ```
  2. In `PropSampler.cs`:
     - In `Update()` / `Tick()` right before checking `Input.GetKeyDown(disguiseKey)` (`lines 66-70`):
       ```csharp
       if (ShouldBlockPropSampling(PropHuntState.CurrentMode, PropHuntState.CurrentPhase))
       {
           return;
       }
       ```
     - In `TrySampleAndDisguiseLocalPlayer()` (`lines 166-169`), return `false` immediately when `PropHuntState.CurrentMode == MatchMode.GuessWho` (silent return — no bogus "Disguise cooldown" or "Not a valid prop" toast while `[G]` performs a Guess Who Body Swap!).
     - In `TryGetLookedAtWhitelistedProp(...)`, return `false` early when `PropHuntState.CurrentMode == MatchMode.GuessWho` so the HUD crosshair never shows `[G] Disguise as Barrel` prompts during Guess Who.
  3. In `HiderAbilityController.cs` (`lines 310-316`):
     - Guard `AnkleBiter` tackle (`IsAnkleBiterActiveNow() && IsLocalSmallProp()`) so it returns `false` in `MatchMode.GuessWho`, and ensure `[G]` is exclusively owned by `GuessWhoNpcController.RequestLocalBodySwap()` with zero overlapping prop-ability side effects.

---

### 1.4 Fix PH-3 (P0): `GuessWho` + `BotHiderCount > 0` Instant 0-Hider Auto-Win

- **Files**:
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/MatchStateMachine.cs` (lines `3751-3758`, `3816-3819`, `3882-3897`, plus `UpdateAliveCountsFromServerParticipants` and `EvaluateWinConditionsServer`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/PropHuntBotController.cs`
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/GuessWhoNpcController.cs`
  - `valheim-prop-hunt/src/ValheimPropHunt/Core/MatchSessionEngine.cs`
- **Root Cause**:
  1. When a solo host (or coop group) sets `BotHiderCount > 0` and starts `MatchMode.GuessWho`, `coopSeekerVsBotHiders` becomes `true` (`lines 3751-3758`) and assigns **all** human players as Seekers (`SessionEngine.AssignAllHumansAsSeekers(incoming)` at `line 3816`).
  2. Then at `line 3882`, `if (configuredHiderBots > 0 && effectiveMode != MatchMode.GuessWho)` explicitly **skips** spawning Hider Bots!
  3. The round immediately begins with `0` human Hiders AND `0` AI Hider Bots → `EvaluateWinConditionsServer()` sees `HidersAlive == 0` on the very first tick and declares an instant Seekers auto-win!
- **Exact Implementation Changes**:
  1. **Support AI Hider Villager Impostor Bots in `GuessWho`**:
     - Extend `PropHuntBotController.BotHiderAgent` with `public bool IsGuessWhoImpostor;` and `public byte GuessWhoVariantId;` (plus `float NextBodySwapTime`, `float NextTaskTime`, `int TasksCompleted`).
     - Add `PropHuntBotController.SpawnGuessWhoHiderBotsServer(int count, Vector3 arenaOrigin, float arenaRadius)` which spawns `count` AI Hider Bots disguised as Villager variants (`0..5`, matching `GuessWhoNpcController` visual rig + walk/idle/wander speeds `1.8f..4.2f`), periodically swapping positions/variants with nearby Guess Who NPCs (when off-cooldown) and interacting with task nodes!
     - Replicate `IsGuessWhoImpostor` and `GuessWhoVariantId` inside `WriteHiderBotSyncPackage` / `ApplyHiderBotSyncClient` so clients render AI Hider Bots using the exact same `VillagerVisualRig` as Guess Who NPCs and human Hiders (zero ZDOs, indistinguishable by silhouette/color until they act suspiciously!).
     - In `MatchStateMachine.cs` (`line 3882`):
       - When `configuredHiderBots > 0`:
         - If `effectiveMode == MatchMode.GuessWho`, call `PropHuntBotController.SpawnGuessWhoHiderBotsServer(configuredHiderBots, builtOrigin, _activeArenaBotRadius)` and `BroadcastHiderBotSyncServer()`.
         - Otherwise call `PropHuntBotController.SpawnHiderBotsServer(...)`.
  2. **Invariant Guard — Zero-Hider Start Prevention**:
     - Add a pure-C# static helper `MatchSessionEngine.ShouldUseCoopSeekerVsBotHiders(MatchMode mode, int configuredHiderBots, int humanCount, bool hiderBotsSupportedForMode)`:
       - Returns `true` ONLY when `configuredHiderBots > 0 && hiderBotsSupportedForMode && humanCount >= 1`.
     - After spawning bots and before transitioning to `PropHuntPhase.PreHide`, assert the post-assignment invariant:
       ```csharp
       UpdateAliveCountsFromServerParticipants();
       if (PropHuntState.HidersAlive <= 0 && SessionEngine.Participants.Count > 0)
       {
           // Failsafe: never launch a competitive round with 0 Hiders.
           SessionEngine.PromoteFallbackHiderFromSeekers(SessionRng);
           UpdateAliveCountsFromServerParticipants();
       }
       ```
     - Add `PromoteFallbackHiderFromSeekers(Random rng)` to `MatchSessionEngine.cs` (pure C#, directly unit-tested!).

---

### 1.5 Fix PH-4 (P1): `TagSwap` + AI Seeker Bot / AI Hider Bot Kill Split-Brain

- **Files**:
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/MatchStateMachine.cs` (lines `1451-1536`, `4364-4390`, `6255-6278`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Combat/SpectatorDeathPatches.cs` (lines `717-745`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/PropHuntBotController.cs`
- **Root Cause**:
  1. **AI Seeker Bot kills a human Hider in `TagSwap`**: `HandlePlayerEliminatedServer` receives `killerPlayerId == 0L` (bot kill). `MatchSessionEngine.RecordElimination` swaps the slain human Hider to `Seeker`, but the tagging AI Seeker Bot remains alive as a Seeker (multiplying Seekers and starving Hiders to 0), AND `killer == null` skips `BroadcastModeEventTagSwapToHider`.
  2. **Human Seeker kills an AI Hider Bot in `TagSwap`** (`lines 1451-1536`): `HandleHiderBotDamageServer` calls `RecordBotElimination` and kills the bot outright instead of executing a TagSwap role exchange (human Seeker stays Seeker while Hider count drops by 1).
  3. **Client spectator camera trap** (`SpectatorDeathPatches.cs:717-745`): During the brief frame between lethal hit and `ModeEventTagSwapToHider` / respawn-as-Seeker, `SpectatorDeathPatches` can latch `IsFollowingBotSpectateTarget = true` if no other alive humans exist, locking camera angles even after the player revives into their swapped role.
- **Exact Implementation Changes**:
  1. **AI Seeker Bot Tag in `TagSwap` (`MatchStateMachine.cs:4364-4390`)**:
     - When `activeMode == MatchMode.TagSwap && PropHuntState.IsActiveHunt && killerPlayerId == 0L`:
       - Convert the slain human victim to `PlayerRole.Seeker` (alive, revived at `SeekerSpawnPos`, granted Seeker loadout + cleared disguise).
       - Server converts the tagging AI Seeker Bot (nearest active `PropHuntBotController` Seeker Bot to victim) into a fresh AI Hider Bot at `HiderSpawnPos` (via new `PropHuntBotController.ConvertSeekerBotToHiderBotServer(int botId, Vector3 spawnPos)`), OR if no Seeker Bot exists, spawns a replacement AI Hider Bot so total Hider/Seeker headcount remains conserved!
       - Broadcast both `BroadcastBotSyncServer()` and `BroadcastHiderBotSyncServer()`, plus killfeed: `"{botName} tagged {resolvedVictimName}! Roles SWAPPED!"`.
  2. **Human Seeker Tags AI Hider Bot in `TagSwap` (`MatchStateMachine.cs:1451-1536`)**:
     - When `PropHuntState.CurrentMode == MatchMode.TagSwap && PropHuntState.IsActiveHunt && eliminated`:
       - Instead of permanently removing the bot and keeping `attacker` as Seeker:
         - Convert `attacker` (`MatchParticipant`) from `PlayerRole.Seeker` → `PlayerRole.Hider` (`Alive = true`), reset their Hider ability charges (`HiderAbilityController.ResetServerPlayerCharges(attacker.PlayerId)`), and call `BroadcastModeEventTagSwapToHider(attacker.PlayerId, PropHuntState.HiderSpawnPos)`.
         - Convert the slain AI Hider Bot into an AI Seeker Bot at `SeekerSpawnPos` (`PropHuntBotController.SpawnReplacementSeekerBotServer(PropHuntState.SeekerSpawnPos)`), broadcasting `BroadcastBotSyncServer()` + `BroadcastHiderBotSyncServer()`.
         - Broadcast killfeed: `"{attacker.PlayerName} tagged AI Hider ({propName})! Roles SWAPPED!"`.
  3. **Client Camera Reset (`SpectatorDeathPatches.cs:717-745`, `MatchStateMachine.cs:6255-6278`)**:
     - Inside `ModeEventTagSwapToHider` client handler (`line 6255`) and whenever a local player transitions out of `PlayerRole.Spectator` (or revives as Seeker in TagSwap), unconditionally invoke `SpectatorDeathPatches.ResetBotSpectateTarget()` so the bot-spectate camera immediately releases control.
     - In `GameCamera_UpdateCamera_BotSpectateFallback_Postfix` (`line 742`), guard `!PropHuntState.IsLocalSpectator || PropHuntState.CurrentMode == MatchMode.TagSwap && PropHuntState.IsAlive(Player.m_localPlayer)` so living TagSwap players can never enter bot-spectate fallback.

---

### 1.6 Fix PH-5 (P1): `MaxHiderSpeedMultiplier` Dual-Cap Shadowing & Remote `[F4]` Profile List

- **Files**:
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/StatNormalizationPatches.cs` (lines `204-210`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Match/MatchStateMachine.cs` (`HandleSetConfigCommand`, `BuildConfigSyncPackage`, `ApplyConfigSyncClient`)
  - `valheim-prop-hunt/src/ValheimPropHunt/Core/PropHuntState.cs`
  - `valheim-prop-hunt/src/ValheimPropHunt/UI/PropHuntMenuPanel.cs` (lines `2308-2389`)
- **Root Cause**:
  1. In `StatNormalizationPatches.cs:204-210`:
     ```csharp
     float maxHiderCap = Mathf.Max(
         1.0f,
         Mathf.Min(PropHuntConfig.EffectiveMaxHiderSpeedMultiplier, balanceHiderCap));
     ```
     When a host raises `MaxHiderSpeedMultiplier` above `1.55f` via `[F4]` or `/ph set maxspeed 2.0`, `PropHuntConfig.EffectiveMaxHiderSpeedMultiplier` becomes `2.0f`, but `PropHuntBalanceConfig.Current.MaxHiderSpeedMultiplier` remains `1.55f`, silently clamping actual speed to `1.55f` via `Mathf.Min`!
  2. In `PropHuntMenuPanel.cs:2308-2389`, `RefreshDiscoveredProfiles()` scans the **local client's** `BepInEx/config/ValheimPropHunt/Profiles` directory instead of the server's profile directory, and `OnSaveProfileClicked()` hardcodes `DefaultCustomProfileName` with no name input or slot selector.
- **Exact Implementation Changes**:
  1. **Unified Speed Cap Authority (`MatchStateMachine.cs` & `StatNormalizationPatches.cs`)**:
     - When the server handles `/ph set maxspeed <value>` (from chat or `[F4]`), clamp `<value>` to `1.0f..2.5f`, update **both** `PropHuntConfig.MaxHiderSpeedMultiplier` AND `PropHuntBalanceConfig.Current.MaxHiderSpeedMultiplier`, persist/sync via `SyncServerConfigToAll()` AND `BroadcastBalanceSyncServer()`.
     - In `StatNormalizationPatches.cs:204-210`, use the unified server-synced cap `float maxHiderCap = Mathf.Clamp(PropHuntConfig.EffectiveMaxHiderSpeedMultiplier, 1.0f, 2.5f);` (where `PropHuntBalanceConfig.ApplyToLiveConfig()` keeps `EffectiveMaxHiderSpeedMultiplier` and `BalanceData.MaxHiderSpeedMultiplier` synchronized as a single source of truth — removing the destructive `Mathf.Min` dual-cap shadow!).
  2. **Server-Synced Profile List & Name Input / Slot Selector (`PropHuntState.cs`, `MatchStateMachine.cs`, `PropHuntMenuPanel.cs`)**:
     - Add `public static IReadOnlyList<string> ServerAvailableProfiles { get; set; } = Array.Empty<string>();` to `PropHuntState.cs`.
     - Append `string[] serverProfiles = PropHuntBalanceConfig.ListProfileNames()` (length-prefixed `int count` + `count` strings, capped at `64`, sanitized) to the tail of `PH_ConfigSync` (with backward-safe `pkg.GetPos() < pkg.Size()` guard on read) and re-broadcast `PH_ConfigSync` after `/ph profile save`, `/ph profile load`, `/ph profile reset`, or `/ph reload`.
     - In `PropHuntMenuPanel.cs`:
       - When connected as a remote client (`ZNet.instance != null && !ZNet.instance.IsServer()`), `RefreshDiscoveredProfiles()` populates `DiscoveredProfiles` strictly from `PropHuntState.ServerAvailableProfiles` (falling back to `DefaultCustomProfileName` only if empty) instead of touching local client disk.
       - Add a clean profile-name slot/text selector (`_profileSaveNameInput` + quick slot cycle `["Custom", "PartyNight", "Tournament", "Chaos"]` or editable `InputField`) next to `[Save Profile]` so remote admins can save/load named server profiles without typing chat commands.

---

## 2. `ValheimTTT v3.5.0` Hardening Fixes

### 2.1 Version Bump Checklist (`3.4.0 → 3.5.0`)

| File | Exact Change |
|---|---|
| `valheim-ttt/src/ValheimTTT/Core/TttModels.cs` | `TttConstants.PluginVersion = "3.5.0";` |
| `valheim-ttt/src/ValheimTTT/ValheimTTT.csproj` | `<Version>3.5.0</Version>` |
| `valheim-ttt/packaging/manifest.json` | `"version_number": "3.5.0"` |
| `valheim-ttt/packaging/thunderstore.toml` | `versionNumber = "3.5.0"` |
| `valheim-ttt/tests/ValheimTTT.Tests/HookCheckTests.cs` | `Assert.Equal("3.5.0", constantsVersion);` |

---

### 2.2 Fix TTT-1 (P0): `[Z]` Quick-Callout Wheel ID Mismatch (IDs 2–8 Scrambled!)

- **Files**:
  - **NEW**: `valheim-ttt/src/ValheimTTT/Core/TttCalloutCatalog.cs` (pure C#, zero Unity deps, linked into `ValheimTTT.Tests.csproj`)
  - `valheim-ttt/src/ValheimTTT/UI/TttQuickCalloutWheel.cs` (lines `35-44`, `135-148`)
  - `valheim-ttt/src/ValheimTTT/Server/RoundStateMachine.cs` (lines `3789-3803`)
  - `valheim-ttt/tests/ValheimTTT.Tests/ValheimTTT.Tests.csproj` (add `<Compile Include="..\..\src\ValheimTTT\Core\TttCalloutCatalog.cs" Link="Core\TttCalloutCatalog.cs" />`)
- **Root Cause**:
  - `TttQuickCalloutWheel.cs` (`lines 35-44, 135-148`) and `RoundStateMachine.BuildQuickCalloutText` (`lines 3789-3803`) maintained two separate, divergent switch tables for IDs `1..8`:
    - Clicking `[2] PROVEN INNOCENT` on the client wheel caused the server to broadcast `"{target} is a Traitor!"`!
    - Clicking `[3] TRAITOR!` caused the server to broadcast `"{target} is Innocent / Proven!"`!
    - IDs `4`, `5`, `6`, `7`, and `8` were likewise completely scrambled between wheel UI and server chat/radio broadcasts.
- **Canonical Shared Catalog (`src/ValheimTTT/Core/TttCalloutCatalog.cs`)**:
  ```csharp
  namespace ValheimTTT.Core
  {
      public readonly struct TttCalloutDefinition
      {
          public int Id { get; }
          public string ShortLabel { get; }
          public bool UsesTargetName { get; }

          public TttCalloutDefinition(int id, string shortLabel, bool usesTargetName)
          {
              Id = id;
              ShortLabel = shortLabel;
              UsesTargetName = usesTargetName;
          }
      }

      public static class TttCalloutCatalog
      {
          public const int MinId = 1;
          public const int MaxId = 8;

          public static readonly TttCalloutDefinition[] All =
          {
              new TttCalloutDefinition(1, "SUSPICIOUS", true),
              new TttCalloutDefinition(2, "PROVEN INNOCENT", true),
              new TttCalloutDefinition(3, "TRAITOR!", true),
              new TttCalloutDefinition(4, "CORPSE / HAZARD", false),
              new TttCalloutDefinition(5, "TO TESTER", true),
              new TttCalloutDefinition(6, "STICKING WITH", true),
              new TttCalloutDefinition(7, "HELP! UNDER FIRE", false),
              new TttCalloutDefinition(8, "I'M INNOCENT", false),
          };

          public static bool IsValidId(int calloutId) => calloutId >= MinId && calloutId <= MaxId;

          public static string GetShortLabel(int calloutId) =>
              IsValidId(calloutId) ? All[calloutId - 1].ShortLabel : All[0].ShortLabel;

          public static string FormatCalloutMessage(int calloutId, string? targetName)
          {
              string cleanTarget = TttTextSanitizer.SanitizeRichText(targetName ?? string.Empty, 36);
              bool hasTarget = cleanTarget.Length > 0 &&
                               !string.Equals(cleanTarget, "someone", StringComparison.OrdinalIgnoreCase);

              return calloutId switch
              {
                  1 => hasTarget ? $"{cleanTarget} is acting suspicious!" : "Someone is acting suspicious!",
                  2 => hasTarget ? $"{cleanTarget} is proven Innocent!" : "Someone here is proven Innocent!",
                  3 => hasTarget ? $"{cleanTarget} is a TRAITOR!" : "Traitor spotted!",
                  4 => "Unidentified corpse / hazard here!",
                  5 => hasTarget ? $"Follow me to the Dvergr Tester, {cleanTarget}!" : "Follow me to the Dvergr Tester!",
                  6 => hasTarget ? $"I'm sticking with {cleanTarget}." : "Group up / Stick together!",
                  7 => "Help! Under fire!",
                  8 => "I'm Innocent — don't shoot!",
                  _ => string.Empty
              };
          }
      }
  }
  ```
- **Exact Implementation Changes**:
  1. `TttQuickCalloutWheel.cs`: Replace local `CalloutShortLabels` array and `FormatCalloutText` switch with calls to `TttCalloutCatalog.All` / `TttCalloutCatalog.GetShortLabel(id)` and `TttCalloutCatalog.FormatCalloutMessage(calloutId, targetName)`.
  2. `RoundStateMachine.cs`: Replace `BuildQuickCalloutText(int calloutId, string targetName)` body (`lines 3789-3803`) with `return TttCalloutCatalog.FormatCalloutMessage(calloutId, targetName);` and validate `TttCalloutCatalog.IsValidId(calloutId)`.

---

### 2.3 Fix TTT-2 (P1): `JackalHunt` Traitor Buttons & Dvergr Testers Broken

- **Files**:
  - `valheim-ttt/src/ValheimTTT/Core/TttEnums.cs` (add `TttGameModeHelper`)
  - `valheim-ttt/src/ValheimTTT/Arena/FgdEntityRuntime.cs` (all 7 hardcoded `!= TttGameMode.ClassicTtt` checks at current lines `357`, `580`, `1192`, `1207`, `1233`, `1522`, `1588`)
- **Root Cause**:
  - `FgdEntityRuntime.cs` gates server Traitor Button activation, Dvergr Tester execution, client Traitor Button HUD icons, and `[E]` interact prompts behind `mode != TttGameMode.ClassicTtt` at 7 separate sites. When `TttGameMode.JackalHunt` is active, Traitor Buttons never highlight or fire and Dvergr Testers silently refuse `[E]` presses.
- **Exact Implementation Changes**:
  1. In `valheim-ttt/src/ValheimTTT/Core/TttEnums.cs`:
     ```csharp
     public static class TttGameModeHelper
     {
         /// <summary>
         /// Returns true for Classic TTT and variants that share full social-deduction
         /// arena entities (Traitor Buttons, Dvergr Testers, Role Shops): ClassicTtt and JackalHunt.
         /// </summary>
         public static bool IsClassicTttFamily(TttGameMode mode)
         {
             return mode == TttGameMode.ClassicTtt || mode == TttGameMode.JackalHunt;
         }
     }
     ```
  2. In `valheim-ttt/src/ValheimTTT/Arena/FgdEntityRuntime.cs`, replace **all 7** hardcoded checks:
     - Line `357`: `if (!TttGameModeHelper.IsClassicTttFamily(RoundStateMachine.Instance.ActiveGameMode))`
     - Line `580`: `if (!TttGameModeHelper.IsClassicTttFamily(RoundStateMachine.Instance.ActiveGameMode)) return;`
     - Line `1192`: `if (!TttGameModeHelper.IsClassicTttFamily(_localActiveMode))`
     - Line `1207`: `if (buttons == null || !TttGameModeHelper.IsClassicTttFamily(_localActiveMode)) return;`
     - Line `1233`: `if (_localPhase != RoundPhase.Active || _localIsDead || !TttGameModeHelper.IsClassicTttFamily(_localActiveMode))`
     - Line `1522`: `if (!TttGameModeHelper.IsClassicTttFamily(_localActiveMode)) return;`
     - Line `1588`: `if (!TttGameModeHelper.IsClassicTttFamily(_localActiveMode)) return;`

---

### 2.4 Fix TTT-3 (P1): `/ttt config reload` Skips `WeaponAndGadgetBalance.json` & Remote `[F6]` Desync

- **Files**:
  - `valheim-ttt/src/ValheimTTT/Server/TttAdminCommands.cs` (lines `1210-1240`)
  - `valheim-ttt/src/ValheimTTT/Core/TttModels.cs` (`TttConfigSnapshotPacket`)
  - `valheim-ttt/src/ValheimTTT/Network/UnicastRpcBus.cs` (`TttConfigSnapshotPacket` serialization/deserialization)
  - `valheim-ttt/src/ValheimTTT/Server/RoundStateMachine.cs` (`BuildCurrentConfigSnapshot`)
  - `valheim-ttt/src/ValheimTTT/UI/TttHostMenuModal.cs` (lines `544-592`, `1197`, `1265`, and profile browser section)
- **Root Cause**:
  1. `/ttt config reload` (`TttAdminCommands.cs:1210-1225`) reloads BepInEx `TttConfig`, calls `fsm.SyncSettingsFromConfigNow()` + `fsm.BroadcastConfigSync()`, but NEVER reloads `WeaponAndGadgetBalance.json` (`TttBalanceConfig.ReloadFromDisk()`) or broadcasts `UnicastRpcBus.BroadcastBalanceSync(...)`. Edits to `WeaponAndGadgetBalance.json` remain ignored until restart or manual profile load.
  2. `TttConfigSnapshotPacket` omits `BotCombatInClassic`, `SpectatorsSeeAllRoles`, and server `ProfileNames[]`, so remote `[F6]` admins see local client defaults for those toggles and scan their local client disk for balance profiles instead of the server's profiles.
- **Exact Implementation Changes**:
  1. In `TttAdminCommands.cs` (`reload` subcommand):
     - Call `TttBalanceConfig.ReloadFromDisk(out string reloadErr)` (re-applying `WeaponStatRegistry.ApplyBalanceOverrides(...)`) and, when `fsm.CanSendNetwork`, call `UnicastRpcBus.BroadcastBalanceSync(TttBalanceConfig.ExportCurrentJson())`. Include balance reload status in the returned admin message.
  2. In `TttModels.cs` (`TttConfigSnapshotPacket`):
     - Add properties:
       - `public bool BotCombatInClassic { get; set; } = true;`
       - `public bool SpectatorsSeeAllRoles { get; set; } = true;`
       - `public string[] ProfileNames { get; set; } = Array.Empty<string>();`
  3. In `UnicastRpcBus.cs`:
     - Serialize/deserialize `BotCombatInClassic`, `SpectatorsSeeAllRoles`, and `ProfileNames` (capped at `<= 64`, sanitized, backward-safe `pkg.GetPos() < pkg.Size()` tail read) in `WriteConfigSnapshot` / `ReadConfigSnapshot`.
  4. In `RoundStateMachine.BuildCurrentConfigSnapshot()`:
     - Populate `BotCombatInClassic = Settings.BotCombatInClassic`, `SpectatorsSeeAllRoles = Settings.SpectatorsSeeAllRoles`, and `ProfileNames = TttBalanceConfig.ListProfileNames()`.
     - Re-broadcast `BroadcastConfigSync()` whenever `/ttt profile save|load|reset` or `/ttt config reload` executes so remote `[F6]` profile lists refresh automatically.
  5. In `TttHostMenuModal.cs`:
     - Read `BotCombatInClassic` and `SpectatorsSeeAllRoles` button states from `cfg` (`TttHudOverlay.CurrentConfigSnapshot`) rather than local `TttConfig.*` entries.
     - Populate the `[F6]` Balance Profile picker from `cfg.ProfileNames` when connected as a remote client (`ZNet.instance != null && !ZNet.instance.IsServer()`).

---

### 2.5 Fix TTT-4 (P1): `Minimap.UpdateExplore` Survival Map Fog-of-War Block

- **Files**:
  - `valheim-ttt/src/ValheimTTT/Client/TttMapAndUiPatches.cs` (or existing client Harmony patch file in `Client/`, e.g. `TttMinimapAndNameplatePatches.cs`)
- **Root Cause**:
  - Valheim's `Minimap.UpdateExplore(float dt, Player player)` runs continuously during TTT rounds, permanently painting explored fog-of-war circles onto the player's survival world map at the SW sky arena `(-4096, -4096)` and NE Holding Cell `(5504, 5504)`.
- **Exact Implementation Changes**:
  - Add an exact Harmony Prefix patch (matching ValheimPropHunt's verified pattern in `StealthLeakPatches.cs:515`):
    ```csharp
    [HarmonyPatch(typeof(Minimap), nameof(Minimap.UpdateExplore), new[] { typeof(float), typeof(Player) })]
    [HarmonyPrefix]
    private static bool Minimap_UpdateExplore_Prefix()
    {
        return !TttHudOverlay.IsSessionActive;
    }
    ```
  - Ensure `IsSessionActive` is `true` from the moment the player begins teleporting to the TTT Holding Cell or Sky Arena through the entire round until after `RestoreFromSnapshot` returns the player to their survival coordinates!

---

## 3. `ValheimFlood v1.1.0` Hardening Fixes

### 3.1 Version Bump Checklist (`1.0.0 → 1.1.0`)

| File | Exact Change |
|---|---|
| `valheim-flood/src/ValheimFlood/Core/FloodEnums.cs` | `public const string PluginVersion = "1.1.0";` |
| `valheim-flood/src/ValheimFlood/ValheimFlood.csproj` | `<Version>1.1.0</Version>` |
| `valheim-flood/packaging/manifest.json` | `"version_number": "1.1.0"` |
| `valheim-flood/packaging/thunderstore.toml` | `versionNumber = "1.1.0"` |
| `valheim-flood/tests/ValheimFlood.Tests/HookCheckTests.cs` | Update version check to `"1.1.0"` (if present) |

---

### 3.2 Fix FL-1 (P0): Server-Authoritative Multiplayer Raft Building & Graph Sync

- **Files**:
  - `valheim-flood/src/ValheimFlood/Core/FloodEnums.cs` (`FloodRpcNames`)
  - `valheim-flood/src/ValheimFlood/Match/FloodRpcBus.cs`
  - `valheim-flood/src/ValheimFlood/Combat/FloodBuildAndShopService.cs` (lines `400-764`)
  - `valheim-flood/src/ValheimFlood/Match/FloodStateMachine.cs` (lines `1639-1758`)
- **Root Cause**:
  1. On a remote client, `FloodBuildAndShopService.Player_PlacePiece_Postfix` and `Player_RemovePiece_Postfix` only invoke local static events (`HandleTryChargePieceBuild` / `HandleRaftPieceRegistered` / `HandleRaftPieceDismantled`). The server NEVER registers the remote client's placed raft pieces into `RaftStructuralGraph`, NEVER deducts/refunds Haldor Gold, NEVER enforces `MaxPiecesPerTeam` or `spec.TeamCap` (`1` for `piece_shieldgenerator` & `piece_turret`), and NEVER fuels placed shield generators or activates placed turrets!
  2. `DestroyRaftPieceZdoByPieceId` (`FloodStateMachine.cs:1726-1758`) linearly iterates **every ZDO in the entire world** (`ZDOMan.instance.m_objectsByID.Values`) on every sunk raft piece — O(N_world × N_sunk) lag spikes!
- **New Client → Server RPC Schemas**:
  Add to `FloodRpcNames` and register in `FloodRpcBus.RegisterRpcs()`:
  1. `public const string RegisterPieceReq = "VF_RegisterPieceReq";`
     | Field | Type | Description |
     |---|---|---|
     | `zdoUserId` | `long` | `zdo.m_uid.UserID` |
     | `zdoId` | `uint` | `zdo.m_uid.ID` |
     | `prefabName` | `string` | Cleaned raft prefab name (max 64 chars) |
     | `worldPos` | `Vector3` | Placed world position |
  2. `public const string DismantlePieceReq = "VF_DismantlePieceReq";`
     | Field | Type | Description |
     |---|---|---|
     | `pieceId` | `int` | `vf_piece_id` assigned by server |
     | `zdoUserId` | `long` | `zdo.m_uid.UserID` |
     | `zdoId` | `uint` | `zdo.m_uid.ID` |
     | `prefabName` | `string` | Cleaned raft prefab name (for fallback cost validation) |
- **Exact Implementation Changes**:
  1. **O(1) Raft ZDO Index (`FloodStateMachine.cs`)**:
     - Add `private static readonly Dictionary<int, ZDOID> RaftPieceZdosById = new Dictionary<int, ZDOID>(256);` (cleared on round reset / cleanup).
     - Replace the O(N_world) scan in `DestroyRaftPieceZdoByPieceId(int pieceId)` with O(1) `RaftPieceZdosById.TryGetValue(pieceId, out ZDOID zdoId)` → `ZDOMan.instance.GetZDO(zdoId)` → take ownership + `ZDOMan.instance.DestroyZDO(zdo)` + `RaftPieceZdosById.Remove(pieceId)`.
  2. **Server-Authoritative `HandleRegisterPieceReqServer(long senderPeerId, ZDOID zdoId, string prefabName, Vector3 worldPos)`**:
     - Gate on `ZNet.instance.IsServer()` and `CurrentPhase == FloodPhase.Build`.
     - Resolve canonical `peerId = FloodRpcBus.ResolvePeerIdFromSender(senderPeerId)` and authoritative `teamId = ResolveTeamForPeer(peerId)`.
     - Validate:
       1. `FloodCatalog.TryGetRaftPiece(prefabName, out RaftPieceSpec spec)` (reject non-catalog prefabs).
       2. `FloodBasinManager.IsInsideBuildBay(teamId, worldPos)` (reject out-of-bay placements).
       3. `Graph.GetTeamPieceCount(teamId) < balance.MaxPiecesPerTeam`.
       4. `spec.TeamCap <= 0 || Graph.GetTeamPrefabCount(teamId, spec.PrefabName) < spec.TeamCap` (enforces `1` for `piece_shieldgenerator` and `1` for `piece_turret`!).
       5. `Economy.TrySpendForBuildPiece(peerId, teamId, spec.CostGold, out _)`.
     - **On rejection**: Immediately look up `ZDO rejectedZdo = ZDOMan.instance?.GetZDO(zdoId)`, claim ownership (`rejectedZdo.SetOwner(ZDOMan.GetSessionID())`), call `ZDOMan.instance.DestroyZDO(rejectedZdo)` so cheated/unaffordable pieces vanish cleanly, and sync economy back to the peer.
     - **On acceptance**:
       - Assign globally monotonic `pieceId = Graph.AddPiece(teamId, spec.PrefabName, worldPos.x, worldPos.y, worldPos.z, spec)`.
       - Record `RaftPieceZdosById[pieceId] = zdoId`.
       - Configure `zdo`: `zdo.Persistent = false`, `zdo.Set(FloodZdoKeys.RoundPiece, true)`, `zdo.Set(FloodZdoKeys.RaftPiece, true)`, `zdo.Set(FloodZdoKeys.OwnerTeam, teamId)`, `zdo.Set(FloodZdoKeys.PieceId, pieceId)`.
       - **Special Raft Systems**:
         - If `spec.PrefabName == "piece_shieldgenerator"`: fuel `ShieldGenerator` (`zdo.Set(ZDOVars.s_fuel, 10f)` and set live `ShieldGenerator.m_nview` fuel) so the dome boots immediately at `FloodRise`.
         - If `spec.PrefabName == "piece_turret"`: configure `Turret` (`m_targetPlayers = false`, `m_targetEnemies = false`, loaded bolts `zdo.Set(ZDOVars.s_ammo, 20)` + `zdo.Set(ZDOVars.s_ammoType, "TurretBolt")`) and track it in a server turret list that fires periodic volleys toward opposing team raft centroids during `FloodPhase.Fight`!
       - Broadcast `BroadcastSingleEconomyServer(peerId)` (`VF_EconomySync`) and `FloodRpcBus.BroadcastBuoyancy(Graph.GetTeamSummary(teamId))` (`VF_BuoyancySync`).
  3. **Server-Authoritative `HandleDismantlePieceReqServer(long senderPeerId, int pieceId, ZDOID zdoId, string prefabName)`**:
     - Gate on `ZNet.instance.IsServer()` and `CurrentPhase == FloodPhase.Build`.
     - Verify `Graph.TryGetNode(pieceId, out RaftNode node)` and `node.TeamId == ResolveTeamForPeer(peerId)`.
     - Remove `pieceId` from `Graph` and `RaftPieceZdosById`, refund `spec.CostGold` via `Economy.RefundBuildPiece(peerId, node.TeamId, spec.CostGold)`, ensure ZDO is destroyed if still alive, and broadcast `VF_EconomySync` + `VF_BuoyancySync`.
  4. **Client Hookup (`FloodBuildAndShopService.cs`)**:
     - On a remote client (`!ZNet.instance.IsServer()`), `Player_PlacePiece_Postfix` tags local optimistic `WearNTear` (`m_noSupportWear = true`, `m_noRoofWear = true`) and sends `FloodRpcBus.SendRegisterPieceReq(zdo.m_uid, prefabName, worldPos)`.
     - On a remote client, `Player_RemovePiece_Postfix` sends `FloodRpcBus.SendDismantlePieceReq(__state.PieceId, __state.ZdoId, __state.PrefabName)`.
     - On listen-server host, route directly through the exact same `HandleRegisterPieceReqServer` / `HandleDismantlePieceReqServer` path (zero duplicated logic!).

---

### 3.3 Fix FL-2 (P0): Sky Basin Swimming (`player.SetLiquidLevel`) & Solid Basin Floor Collider

- **Files**:
  - `valheim-flood/src/ValheimFlood/Arena/DynamicWaterController.cs` (lines `195-256`, `316-358`, plus `FixedUpdate` / Harmony driver)
  - `valheim-flood/src/ValheimFlood/Arena/FloodBasinManager.cs`
- **Root Cause**:
  1. `_waterPlane` in `DynamicWaterController.cs:316-322` is a purely visual Quad with its collider explicitly destroyed (`UnityEngine.Object.Destroy(col)`). Because the sky basin sits at `Y = 5600m` far above Valheim's `WaterVolume` ocean (`Y = 30m`), `Character.InLiquidSwimDepth()` always returns `false`: Vikings fall straight through the visual water quad, cannot swim, and drop 5,600 meters to the ocean floor!
  2. `[P]` Basalt `FloatingTerrain` pads had `zdo.SetPosition(...)` updated only on ZDO owner without a kinematic local transform pin, causing pads to drift out of sync with `CurrentWaterY`.
- **Exact Implementation Changes**:
  1. **Solid Invisible Basin Safety Floor (`FloodBasinManager.cs` / `DynamicWaterController.cs`)**:
     - Spawn a client+server local GameObject `ValheimFlood_BasinSafetyFloor` (zero ZDO, destroyed in `CleanupVisuals()`) centered at `(BasinCenterX, BasinFloorY - 0.5f, BasinCenterZ)` with a `BoxCollider` sized `(96f, 1.0f, 96f)` on the `"piece"` / `"Default"` layer so its top surface sits cleanly at `BasinFloorY = 5600.0f`.
     - Add a Build-Phase safety warp in `DynamicWaterController` / `FloodStateMachine`: during `FloodPhase.Build`, if `Player.m_localPlayer` falls below `BasinFloorY - 1.0f` (`5599.0f`), immediately warp them back to `FloodBasinManager.GetBuildBayCenter(LocalTeamId) + Vector3.up * 1.5f`.
  2. **Native Sky-Altitude Swimming (`DynamicWaterController.cs`)**:
     - Add a `FixedUpdate` hook (via a dedicated `MonoBehaviour` on `_visualRoot` or `[HarmonyPatch(typeof(Player), nameof(Player.FixedUpdate))]` postfix) active during `FloodPhase.FloodRise` and `FloodPhase.Fight` when `CurrentMode != FloodGameMode.DrakkarWars`:
       - For `Player.m_localPlayer` (and any living `Character` inside the `96m×96m` basin horizontal footprint `|x - BasinCenterX| <= 48f && |z - BasinCenterZ| <= 48f` and `y >= BasinFloorY - 10f && y <= FloodTargetWaterY + 30f`):
         ```csharp
         player.SetLiquidLevel(DynamicWaterController.CurrentWaterY, LiquidType.Water, null);
         ```
       - When the player exits basin bounds or the match ends (`CleanupVisuals()`), reset `player.SetLiquidLevel(-10000f, LiquidType.Water, null)` so survival-world water behavior is never tainted!
     - Because `Character.UpdateWater` evaluates `m_liquidLevel`, driving `SetLiquidLevel(CurrentWaterY, LiquidType.Water, null)` every `FixedUpdate` makes `Character.InLiquidSwimDepth()`, swimming animation, stamina drain, and climbing onto `[P]` Basalt `FloatingTerrain` pads work natively at `Y = 5606.5m`!
  3. **Kinematic Y-Pin for `[P]` Basalt `FloatingTerrain` Pads (`DynamicWaterController.cs:195-256`)**:
     - Keep `FloatingTerrain` / basalt pads kinematically pinned at `CurrentWaterY + bob` on **both** server (ZDO position) and clients (scanning local `vf_basalt_pad` `ZNetView` instances and setting `transform.position` Y = `CurrentWaterY` smoothly each frame, with `Rigidbody.isKinematic = true` if present) so players can reliably mantle onto pads from the water.

---

### 3.4 Fix FL-3 (P0): Zero-Encumbrance Build Phase (`m_noPlacementCost = true`)

- **Files**:
  - `valheim-flood/src/ValheimFlood/Combat/FloodBuildAndShopService.cs` (lines `145-180`, `200-230`, `400-540`, `StripTemporaryMatchItems`)
- **Root Cause**:
  - `GrantBuildStarterKit(Player player)` (`lines 160-177`) dumps `17` stacks of raw materials (`200 Wood`, `100 RoundLog`, `100 Stone`, `100 BlackMarble`, `50 Tar`, `50 FineWood`, `30 Iron`, `50 YggdrasilWood`, `10 BlackCore`, `5 ShieldCore`, `10 MechanicalSpring`) totaling `> 1,700` weight into a Viking with `300` carry capacity! Every player is immediately **Over-Encumbered**, unable to jump, sprint, or walk across their own build bay!
- **Exact Implementation Changes**:
  1. In `GrantBuildStarterKit(Player player)`:
     - Remove **all 17** raw-material `CreateAndAddTempItem` calls!
     - Grant ONLY the `Hammer` in slot `(0, 0)` and equip it.
     - Set `player.m_noPlacementCost = true;` (track a local boolean `_buildNoPlacementCostActive = true;` so we never accidentally leave creative placement enabled!).
  2. In `GrantFightStarterKit(...)`, `StripTemporaryMatchItems(Player player)`, `OnPhaseChanged` (transition out of `FloodPhase.Build` into `FloodRise` / `Fight` / `Idle`), and `CharacterSnapshotService.RestoreLocalSnapshot`:
     - Unconditionally restore `player.m_noPlacementCost = false;` and `_buildNoPlacementCostActive = false;`.
  3. **Strict 9-Piece Catalog Whitelist in `Player.PlacePiece` Prefix**:
     - Because `m_noPlacementCost = true` allows the Hammer menu to display all vanilla build pieces, enforce in `Player_PlacePiece_Prefix`:
       - When `IsFloodBuildActive` is true, extract `string prefabName = CleanPrefabName(piece.gameObject.name)` and verify `FloodCatalog.TryGetRaftPiece(prefabName, out _)` (strictly whitelisting ONLY the 9 `FloodCatalog.AllRaftPieces`).
       - Reject any non-raft piece with a clear center toast: `"Only the 9 Flood Raft pieces can be built in this bay!"` and `return false;`.
     - Also ensure `Player.HaveRequirements` / workbench-radius checks are satisfied cleanly while `m_noPlacementCost == true` (Valheim's `Player.HaveRequirements` natively short-circuits when `m_noPlacementCost` is `true`, so players can place all 9 catalog pieces with zero carry weight and zero workbench clutter!).

---

### 3.5 Fix FL-4 (P0/P1): Drakkar Wars Multiplayer Sync, ZDO Ownership, Catapult Self-Damage & Powder Keg `Destructible`

- **Files**:
  - `valheim-flood/src/ValheimFlood/Match/FloodStateMachine.cs` (lines `230-260`, round-start broadcast ordering, client Drakkar spawn resolution)
  - `valheim-flood/src/ValheimFlood/Match/FloodRpcBus.cs` (`VF_MatchState` / `VF_ShipZoneSync` payloads, `ApplyPowderKegBoomVisuals`)
  - `valheim-flood/src/ValheimFlood/Combat/DrakkarShipEngine.cs` (full tick/anchoring, `Ship.CustomFixedUpdate`, `Catapult.ShootProjectile`, `MountPowderKeg`)
  - `valheim-flood/src/ValheimFlood/Combat/FloodDamageFirewall.cs` (`Destructible.RPC_Damage`, PvP toggle)
- **Root Causes**:
  1. **Round-1 Team-1 Pileup**: On Round 1 start, `VF_MatchState` is broadcast *before* `VF_EconomySync` (which carries each player's assigned `TeamId`). Remote clients still have `LocalTeamId == 0` when they teleport on `VF_MatchState`, defaulting everyone onto Team 1's bay / Red Drakkar!
  2. **Missing `_oceanCenter` Sync**: Remote clients never received `_oceanCenter` or team deck spawn coordinates, causing `GetDeckSpawnPosition(team)` on remote/dedicated clients to compute `(±65, 32.5, 0)` (center Meadows!) instead of the NW Ocean arena!
  3. **Server-Only Catapult & Keg Anchoring / Drift Boundary**: In Valheim multiplayer, a `Ship` ZDO's ownership transfers to whichever player sits at the rudder. `DrakkarShipEngine.TickServer` only ran on the server (which isn't always the `Ship` owner), causing mounted `Catapult`s and `PowderKeg`s to lag/detach on clients and the `260m` inward drift boundary to fail when a remote client owns the `Ship` ZDO.
  4. **Powder Keg Knockback Local-Only**: `HandlePowderKegDetonationServer` applied `AddVelocity` on the server, which does not move remote `Player`s (players own their own `Character` movement!).
  5. **Catapult Self-Damage**: When a Drakkar pitches in waves, its deck-mounted broadside `Catapult` projectile can clip its own hull/figurehead, damaging its own ship!
  6. **Powder Keg `Destructible` vs `WearNTear`**: Certain barrel prefabs use `Destructible.RPC_Damage` rather than `WearNTear.RPC_Damage`, bypassing `FloodDamageFirewall` and failing to trigger `OnPowderKegHitServer`.
  7. **PvP Flag Not Enforced**: Boarding PvP in `DrakkarWars` fails if a player's vanilla PvP toggle is off, while Classic/Team Flood shouldn't force PvP on.
- **Exact Implementation Changes**:
  1. **Broadcast Ordering (`FloodStateMachine.cs:234-241`)**:
     - Always call `BroadcastAllEconomyServer()` (`VF_EconomySync`, including every peer's assigned `TeamId`) **before** `BroadcastMatchStateServer()` (`VF_MatchState`) on Round 1 (and whenever teams are assigned or reassigned).
  2. **Sync `_oceanCenter` & Team Deck Spawns (`FloodRpcBus.cs` & `DrakkarShipEngine.cs`)**:
     - Include `Vector3 oceanCenter`, `Vector3 redDeckSpawn`, and `Vector3 blueDeckSpawn` in `VF_MatchState` (when `mode == FloodGameMode.DrakkarWars`) AND in `VF_ShipZoneSync` (`oceanCenter` + live ship world position for that team).
     - Add `DrakkarShipEngine.ApplyClientOceanArena(Vector3 oceanCenter, Vector3 redSpawn, Vector3 blueSpawn)` so remote clients always teleport directly onto their own NW Ocean Drakkar deck!
  3. **Client + Server `Ship.CustomFixedUpdate` Postfix (`DrakkarShipEngine.cs`)**:
     - Patch `[HarmonyPatch(typeof(Ship), nameof(Ship.CustomFixedUpdate), new[] { typeof(float) })]` (`[HarmonyPostfix]`):
       - When `IsDrakkarMatchActive` and `__instance.m_nview.IsValid()`:
         - Read `int shipTeam = zdo.GetInt(FloodZdoKeys.ShipTeam, 0);` (skip if `0`).
         - **Anchoring (runs on BOTH server & clients)**: Keep every tracked `Catapult` (`vf_ship_catapult`) and `PowderKeg` (`vf_powder_keg`) matching `vf_ship_team == shipTeam` snapped to `__instance.transform.TransformPoint(localOffset)` / `__instance.transform.rotation * localRot` (discovering replicated `ZNetView`s by `vf_ship_team` on clients cleanly without per-frame `FindObjectsByType`!).
         - **260m Inward Arena Boundary (runs on `ship.m_nview.IsOwner()`)**: If horizontal distance from `_oceanCenter` exceeds `ArenaMaxDriftRadiusMeters` (`260f`), gently nudge velocity & steer back toward `_oceanCenter` on the actual ZDO owner!
  4. **Local Client Powder Keg Blast Impulse (`FloodRpcBus.cs` / `DrakkarShipEngine.cs`)**:
     - Inside `ApplyPowderKegBoomVisuals(int shipTeam, string attackerName, Vector3 blastPos)`:
       - For `Player.m_localPlayer`: if alive and `Vector3.Distance(local.transform.position, blastPos) <= PowderKegKnockbackRadiusMeters` (`10f`), compute outward + upward impulse (`dir * 10f + Vector3.up * PowderKegUpwardImpulse`) and apply via `local.GetComponent<Rigidbody>()?.AddForce(..., ForceMode.VelocityChange)` (or `Character.Push` / `m_body.linearVelocity += impulse`) directly on the owning client!
  5. **Catapult Projectile Self-Damage Immunity (`DrakkarShipEngine.cs` & `FloodDamageFirewall.cs`)**:
     - Patch `[HarmonyPatch(typeof(Catapult), nameof(Catapult.ShootProjectile))]` (verify exact Valheim 1.0 signature via Cecil audit!) to inspect the firing catapult's `vf_ship_team` ZDO int and tag the spawned `Projectile` (via a lightweight `FloodCatapultProjectileTag : MonoBehaviour { public int SourceShipTeam; }`) with `SourceShipTeam = shipTeam`.
     - In `FloodDamageFirewall.WearNTear_RPC_Damage_Prefix` and `Destructible_RPC_Damage_Prefix`, if the incoming hit originates from a projectile carrying `FloodCatapultProjectileTag` whose `SourceShipTeam == targetShipTeam`, return `false` (zero self-damage from pitching deck catapults!).
  6. **Powder Keg `Destructible` Patch & Prefab Choice (`DrakkarShipEngine.cs` & `FloodDamageFirewall.cs`)**:
     - In `MountPowderKeg`, prefer `WearNTear`-backed prefabs (`piece_chest_barrel` → `wood_stack` → fallback) so native durability visuals work reliably.
     - Add `[HarmonyPatch(typeof(Destructible), nameof(Destructible.RPC_Damage), new[] { typeof(long), typeof(HitData) })]` (`[HarmonyPrefix]`) in `FloodDamageFirewall.cs` handling `zdo.GetBool(FloodZdoKeys.PowderKeg, false)` identically to `WearNTear_RPC_Damage_Prefix` (friendly-fire block, server `OnPowderKegHitServer`, hit VFX, `return false`).
  7. **Authoritative PvP Toggle (`FloodStateMachine.cs` / `FloodDamageFirewall.cs`)**:
     - Whenever local phase enters active match or mode changes, call `Player.m_localPlayer?.SetPVP(CurrentMode == FloodGameMode.DrakkarWars);` and restore the player's pre-match PvP state on `CharacterSnapshotService.RestoreLocalSnapshot`.

---

### 3.6 Fix FL-5 (P1/P2): Security, Persistence, Consumables, Spectators, Snapshots, Minimap, GC & CI

- **Files**:
  - `valheim-flood/src/ValheimFlood/Match/FloodRpcBus.cs`
  - `valheim-flood/src/ValheimFlood/Core/FloodEnums.cs`
  - `valheim-flood/src/ValheimFlood/Match/FloodStateMachine.cs`
  - `valheim-flood/src/ValheimFlood/Combat/FloodBuildAndShopService.cs`
  - `valheim-flood/src/ValheimFlood/Combat/FloodDamageFirewall.cs`
  - `valheim-flood/src/ValheimFlood/Arena/FloodBasinManager.cs`
  - `valheim-flood/src/ValheimFlood/Arena/CharacterSnapshotService.cs` (or `Match/CharacterSnapshotService.cs`)
  - `valheim-flood/src/ValheimFlood/UI/FloodShopModal.cs`
  - `valheim-flood/src/ValheimFlood/UI/FloodHudOverlay.cs`
  - `valheim-flood/src/ValheimFlood/Match/FloodBotController.cs`
  - **NEW**: `valheim-flood/.github/workflows/release.yml`
  - **NEW**: `valheim-flood/.github/workflows/daily-depot-check.yml`
- **Exact Implementation Changes**:
  1. **RPC Sender Spoofing Guard (`FloodRpcBus.cs`)**:
     - Add `public static bool IsFromAuthoritativeServer(long senderPeerId)`:
       ```csharp
       public static bool IsFromAuthoritativeServer(long senderPeerId)
       {
           ZNet znet = ZNet.instance;
           if (znet == null) return false;
           if (znet.IsServer())
           {
               return senderPeerId == 0L ||
                      senderPeerId == ZNet.GetUID() ||
                      (ZRoutedRpc.instance != null && senderPeerId == ZRoutedRpc.instance.GetServerPeerID());
           }

           return ZRoutedRpc.instance != null && senderPeerId == ZRoutedRpc.instance.GetServerPeerID();
       }
       ```
     - Call `if (!IsFromAuthoritativeServer(sender)) return;` as the **very first statement** of ALL 9 (now 10 with `VF_GrantConsumable`) client-facing RPC handlers:
       `RPC_MatchState`, `RPC_WaterState`, `RPC_EconomySync`, `RPC_BuoyancySync`, `RPC_RaftSinkEvent`, `RPC_ShipZoneSync`, `RPC_PowderKegBoom`, `RPC_ScoreboardSync`, `RPC_BalanceSync`, and `RPC_GrantConsumable`.
     - Wrap `vfx_siege_explosion` instantiation inside `ApplyPowderKegBoomVisuals` with `ZNetView.m_forceDisableInit = true` (`try/finally`) so client VFX never spawns orphaned ZDOs.
  2. **Non-Persistent Ephemeral ZDOs (`zdo.Persistent = false`)**:
     - Audit every ZDO creation site across `FloodBasinManager.cs`, `FloodBuildAndShopService.cs`, `FloodStateMachine.cs`, `DrakkarShipEngine.cs`, and `DynamicWaterController.cs` and guarantee `zdo.Persistent = false` on ALL round-spawned raft pieces, basin architecture, dock scaffolds, ships, catapults, powder kegs, and basalt pads.
  3. **Remote Shop Consumable Delivery (`VF_GrantConsumable`)**:
     - Add `public const string GrantConsumable = "VF_GrantConsumable";` (`prefabName: string`, `quantity: int`).
     - When the server approves a `ShopPurchaseReq` for a consumable (`bomb_ooze` / `BombOoze`), unicast `VF_GrantConsumable` to `senderPeerId` (or invoke locally if host). Client handler verifies `IsFromAuthoritativeServer(sender)` and grants the temp-tagged consumable into `Player.m_localPlayer`'s inventory via `FloodBuildAndShopService.GrantConsumableLocal(prefabName, quantity)`.
  4. **Spectator Balcony Spawning for Dead Players & Late-Joiners (`FloodStateMachine.cs`)**:
     - When a player dies during `FloodRise` / `Fight`, or joins mid-match while `CurrentPhase` is `FloodRise` or `Fight`, warp them to `FloodBasinManager.GetSpectatorSpawnPoint()` (South Spectator Balcony overlooking the basin, or elevated spectator perch in `DrakkarWars`) instead of letting Valheim respawn them at their survival bed or dropping them into Team 1's bay.
  5. **Character Snapshot Staleness Guard (`CharacterSnapshotService.cs`)**:
     - Persist `SavedUtcTicks` (`DateTime.UtcNow.Ticks`) inside the JSON snapshot file. On login recovery, ignore/archive snapshots older than `24` hours (`TimeSpan.FromHours(24)`) or from a different world UID (`WorldUid`) so stale crash backups never overwrite a player's survival gear weeks later.
  6. **Survival Map Fog-of-War Block (`FloodDamageFirewall.cs`)**:
     - Add:
       ```csharp
       [HarmonyPatch(typeof(Minimap), nameof(Minimap.UpdateExplore), new[] { typeof(float), typeof(Player) })]
       [HarmonyPrefix]
       private static bool Minimap_UpdateExplore_Prefix()
       {
           return !IsMatchActive;
       }
       ```
  7. **GC Hotspot Fixes (`FloodShopModal.cs`, `FloodHudOverlay.cs`, `FloodBotController.cs`)**:
     - Cache `GUILayoutOption` instances (`static readonly GUILayoutOption Width120 = GUILayout.Width(120f);`, etc.) and dirty-checked formatted HUD strings (timer integer seconds, gold integers, buoyancy percentage) so `OnGUI` allocates near-zero bytes per frame.
     - In `FloodBotController.cs`, pre-allocate scratch lists instead of allocating new `List<>` / LINQ closures inside `TickServer`.
  8. **CI Workflows (`valheim-flood/.github/workflows/`)**:
     - Add `release.yml` (triggered on `v*` tags; fetches Valheim 1.0 Managed DLLs anonymously, builds Release, runs `dotnet test`, packs Thunderstore `.zip`, publishes GitHub Release) and `daily-depot-check.yml` (daily cron checking Valheim 1.0 Depot `896662` manifest & running `Mono.Cecil` `HookCheckTests`) mirroring `valheim-prop-hunt/.github/workflows/`.

---

## 4. `ValheimDeathrun v1.1.0` Hardening Fixes

### 4.1 Version Bump Checklist (`1.0.0 → 1.1.0`)

| File | Exact Change |
|---|---|
| `valheim-deathrun/src/ValheimDeathrun/Core/DeathrunEnums.cs` | `public const string PluginVersion = "1.1.0";` |
| `valheim-deathrun/src/ValheimDeathrun/ValheimDeathrun.csproj` | `<Version>1.1.0</Version>` |
| `valheim-deathrun/packaging/manifest.json` | `"version_number": "1.1.0"` |
| `valheim-deathrun/packaging/thunderstore.toml` | `versionNumber = "1.1.0"` |
| `valheim-deathrun/tests/ValheimDeathrun.Tests/HookCheckTests.cs` | Update version check to `"1.1.0"` (if present) |

---

### 4.2 Fix DR-1 (P0): `DR_TeleportPeer` RPC, Client Deterministic Course Interactables & Grapple Detach

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Core/DeathrunEnums.cs` (`DeathrunRpcNames`)
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunRpcBus.cs`
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs` (lines `2318-2381`, `EnsureLocalCourseLoadedClient`)
  - `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseManager.cs` (lines `750-875`)
  - `valheim-deathrun/src/ValheimDeathrun/Arena/TrapController.cs` (lines `370-420`, `SpawnClientLeversAndStations`)
  - `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMovementAndGadgets.cs`
- **Root Causes**:
  1. `DeathrunStateMachine.TeleportPeerToServer(string peerId, Vector3 worldPos)` (`lines 2367-2379`) ONLY teleports `Player.m_localPlayer` when `peerId` matches the listen-server host! Remote and dedicated-server clients are NEVER teleported into `FinaleDuel`, checkpoints, or `SiegeSpawnPoints`!
  2. `DeathrunCourseManager.SpawnGrappleAnchors`, `SpawnCheckpointMarkers`, `SpawnValhallaFinalePortal`, `SpawnValkyrieExtractionPortal`, `SpawnArsenalResupplyCrate`, and `TrapController` `LokiTrapLever` rigs were only spawned inside the server's course build routine. Remote clients had NO `GrapplingPoint` anchors, NO finish portals, NO resupply crates, and remote Lokis had NO `[E]` trap levers!
  3. `GrapplingPoint` anchors spawned without a `LineRenderer` rope component, making grapple swings invisible, and teleporting a player mid-grapple left Valheim's grapple physics latched onto the old world coordinate!
- **New Server → Client RPC Schema**:
  - Add `public const string TeleportPeer = "DR_TeleportPeer";` to `DeathrunRpcNames` and register in `DeathrunRpcBus.RegisterRpcs()`:
    | Field | Type | Description |
    |---|---|---|
    | `pos` | `Vector3` | Destination world coordinates |
    | `rot` | `Quaternion` | Facing rotation |
    | `reasonCode` | `byte` | `0=CourseStart, 1=Checkpoint, 2=FinaleDuel, 3=SiegeSpawn, 4=Spectator, 5=Restore` |
- **Exact Implementation Changes**:
  1. **Authoritative Teleport Routing (`DeathrunStateMachine.cs` & `DeathrunRpcBus.cs`)**:
     - Update `TeleportPeerToServer(string peerId, Vector3 worldPos, Quaternion rot = default, byte reasonCode = 0)`:
       - Normalize `rot` (`rot == default ? Quaternion.identity : rot`).
       - If local listen-host matches `peerId`, call `ExecuteLocalTeleport(worldPos, rot)`.
       - Otherwise resolve the peer's `ZNetPeer.m_uid` (`long`) and unicast `DR_TeleportPeer` via `ZRoutedRpc.instance.InvokeRoutedRPC(peerUid, DeathrunRpcNames.TeleportPeer, pkg)`.
     - Client handler `HandleTeleportPeer(long sender, ZPackage pkg)`:
       - Verify `DeathrunRpcBus.IsFromAuthoritativeServer(sender)`.
       - Call `DeathrunMovementAndGadgets.ForceDetachAllGrapples(Player.m_localPlayer)` FIRST, then `Player.m_localPlayer.TeleportTo(pos, rot, false)`.
  2. **Deterministic Client Course Interactables (`DeathrunCourseManager.cs` & `TrapController.cs`)**:
     - Add `public static void SpawnClientCourseInteractables(CourseSidecarData sidecar, Vector3 origin)` invoked inside `EnsureLocalCourseLoadedClient()` (idempotent per `(courseName, courseInstanceId)`, never duplicating on listen-server host if already spawned!).
     - Spawns deterministically on every client (zero ZDOs, all `ActiveLocalObjects` tracked for clean teardown):
       - `GrapplingPoint` anchors (`SpawnGrappleAnchors`) — attach a styled `LineRenderer` (`width 0.08f`, golden rope material, `positionCount = 2`, enabled while active) and wire `gp.m_lineRenderer` (or lightweight `GrappleRopeVisual` helper updating endpoints from `anchor.position` to attached player) so grapple ropes render cleanly!
       - `CheckpointMarkers`, `ValhallaFinalePortal`, `ValkyrieExtractionPortal`, `ArsenalResupplyCrate`.
       - `TrapController.InitializeClientStationsFromSidecar(sidecar, origin)` spawning every `LokiTrapLever` (`Hoverable` + `Interactable` sending `DR_TrapTriggerReq`) and client-side trap station entries (`StationById`) so remote Lokis can pull levers and remote Runners receive `DR_TrapStateSync` visuals!
  3. **Safe Grapple Detach (`DeathrunMovementAndGadgets.cs`)**:
     - Implement:
       ```csharp
       public static void ForceDetachAllGrapples(Player player)
       {
           IReadOnlyList<GrapplingPoint> anchors = DeathrunCourseManager.ActiveGrapples;
           if (anchors == null) return;
           for (int i = 0; i < anchors.Count; i++)
           {
               GrapplingPoint gp = anchors[i];
               if (gp != null)
               {
                   gp.Deactivate();
               }
           }
       }
       ```
     - Call `ForceDetachAllGrapples(local)` before **every** teleport, checkpoint respawn, elimination, phase transition, and snapshot restore.

---

### 4.3 Fix DR-2 (P0): Hammer `RemovePiece` Firewall & Remote Siege Nail Spending

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunCombatFirewall.cs` (lines `544-705`)
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunRpcBus.cs` (`HandleBarricadeActionReq`)
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs` (`HandleBarricadeActionServer`)
- **Root Cause**:
  1. Survivors carry a `Hammer` in `DraugrSiege` (`Fortify` / `Siege`) and `CatapultBasketDuel`. Because `Player.RemovePiece` and `WearNTear.RPC_Remove` are unpatched, any player with a Hammer can middle-click deconstruct the Meadhall walls, sky course floors, or duel catapults!
  2. In `PlayerPlacePiecePatch.Prefix` (`DeathrunCombatFirewall.cs:591`), nail deduction ONLY executes when `ZNet.instance.IsServer()`! Remote Survivors can place infinite barricades for 0 nails!
- **Exact Implementation Changes**:
  1. **Hammer Deconstruct Firewall (`DeathrunCombatFirewall.cs`)**:
     - Patch `[HarmonyPatch(typeof(Player), nameof(Player.RemovePiece), new Type[0])]` (`[HarmonyPrefix]`):
       - When `IsMatchActive`, inspect `Piece hovered = __instance.GetHoveringPiece()`.
       - If hovered ZDO has `dr_course_piece == true` (and `dr_barricade_piece != true`) OR `dr_catapult_duel == true`, block with `__result = false; return false;` and center toast `"Course structures cannot be dismantled!"`.
       - Allow dismantling ONLY player-placed `dr_barricade_piece` pieces during `DraugrSiege` (`Fortify` / `Siege`) by a living `Survivor`, sending a `DR_BarricadeActionReq` refund opcode to the server.
     - Patch `[HarmonyPatch(typeof(WearNTear), nameof(WearNTear.RPC_Remove), new[] { typeof(long), typeof(bool) })]` (verify exact Valheim 1.0 signature via Cecil `HookCheckTests`!) as server-side defense-in-depth blocking any `"RPC_Remove"` targeting a ZDO with `dr_course_piece == true && !dr_barricade_piece` or `dr_catapult_duel == true`.
  2. **Remote Siege Nail Deduction (`DeathrunCombatFirewall.cs` & `DeathrunStateMachine.cs`)**:
     - In `PlayerPlacePiecePatch.Prefix`:
       - When `!ZNet.instance.IsServer()`, check optimistic `DeathrunStateMachine.LocalNailsRemaining >= spec.NailCost`; if insufficient, show `"Not enough Siege Nails ({spec.NailCost} required)!"` and `return false;`.
     - In `PlayerPlacePiecePatch.Postfix`:
       - Set `zdo.Persistent = false`.
       - When `!ZNet.instance.IsServer()`, send `DR_BarricadeActionReq` (`opCode = PlaceBarricade (1)`, `prefabName`, `zdo.m_uid.UserID`, `zdo.m_uid.ID`, `worldPos`) to the server.
     - On server in `HandleBarricadeActionServer`:
       - Validate `CurrentMode == DraugrSiege`, phase is `Fortify` or `Siege`, sender is an alive `Survivor`, and `TrySpendSiegeNailsServer(peerId, prefabName)` succeeds.
       - If rejected (stale client balance or spoofed RPC), immediately look up `zdoId`, take ownership, and `ZDOMan.instance.DestroyZDO(zdo)`!
       - If accepted, stamp `dr_barricade_piece = true`, `dr_course_piece = true`, `zdo.Persistent = false`, `s_health = spec.MaxHp`, and broadcast updated nail count via `DR_MatchState` / `DR_ScoreboardSync`.

---

### 4.4 Fix DR-3 (P0): `MeadhallHoldout` Causeway Connectivity & `MonsterAI` Siege Setup

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Arena/DefaultCourses/MeadhallHoldout.blueprint`
  - `valheim-deathrun/src/ValheimDeathrun/Arena/DefaultCourses/MeadhallHoldout.traps.json`
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunBotController.cs` (lines `465-580`)
- **Root Cause**:
  1. In `MeadhallHoldout.traps.json`, graveyard `SiegeSpawnPoints` sit at `(-24, 1.2, 0)`, `(24, 1.2, 0)`, `(0, 1.2, 24)`, `(-20, 1.2, -18)`, `(20, 1.2, -18)`, and **`(0, 1.2, -32)`**, but `MeadhallHoldout.blueprint` has floating gaps (and empty sky under spawn #6 `(0, 1.2, -32)`!), causing spawned Draugr/Skeletons to immediately plummet into the void and stall the `MaxLiveSiegeCreatures` cap!
  2. `SpawnSiegeCreatureServer` instantiates undead prefabs without configuring `MonsterAI` aggression/range, leaving mobs idle in the graveyard outside default `20m` vision range and unwilling to smash player-built barricades.
  3. `PruneDeadSiegeZdos` only removes invalid/zero-HP ZDOs, never pruning mobs that fell below `KillFloorY` (`5560m`) while still alive on terrain 5km below.
- **Exact Implementation Changes**:
  1. **`MeadhallHoldout.blueprint` Continuous Causeways**:
     - Add continuous `stone_floor` (`2m×2m` overlapping steps with max gap `<= 2.0m`) bridges connecting **every** one of the 6 `SiegeSpawnPoints` (`(-24, 0, 0)`, `(24, 0, 0)`, `(0, 0, 24)`, `(-20, 0, -18)`, `(20, 0, -18)`, `(0, 0, -32)`) — including a `4m×4m` graveyard landing pad under every spawn point — straight into the Meadhall perimeter walls & doorways so every undead mob has unbroken walkable floor geometry!
     - Ensure spawn #6 `(0, 1.2, -32)` sits squarely atop a solid south-causeway pad connected through `z = -32 → -24 → -16 → -8 → 0` into the Meadhall south entrance.
  2. **Aggressive Siege `MonsterAI` Configuration (`DeathrunBotController.cs`)**:
     - Inside `SpawnSiegeCreatureServer(string prefabName, Vector3 spawnPos)`:
       - Set `zdo.Persistent = false`.
       - Configure `MonsterAI ai = obj.GetComponent<MonsterAI>()`:
         ```csharp
         if (ai != null)
         {
             ai.SetHuntPlayer(true);
             ai.m_attackPlayerObjects = true;
             ai.m_alertRange = 80f;
             ai.m_viewRange = 80f;
             ai.SetAlerted(true);
         }
         ```
  3. **Void-Fall Mob Pruning (`DeathrunBotController.cs`)**:
     - Inside `PruneDeadSiegeZdos()`:
       - If `zdo.GetPosition().y < DeathrunConstants.KillFloorY` (`5560f`), take ZDO ownership, call `ZDOMan.instance.DestroyZDO(zdo)`, and remove from `SpawnedSiegeZdos` so fallen mobs never leak or consume the horde cap!

---

### 4.5 Fix DR-4 (P1): Zero-ZDO Deterministic `363`-Tile Derby Grid + `46-Byte` Bitmask Sync

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseManager.cs` (lines `294-390`)
  - `valheim-deathrun/src/ValheimDeathrun/Core/DerbyGridSimulation.cs`
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunRpcBus.cs` (`DR_MatchState` & `DR_DerbyBombBoom`)
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs`
- **Root Cause**:
  - `SpawnDerbyGridServer` (`DeathrunCourseManager.cs:294-354`) creates **363 live network ZDOs** (`3 tiers × 11 × 11`) in a single frame with `localScale = (1.45f, 1.0f, 1.45f)` (leaving `10cm` seams between `3.0m`-spaced tiles where skating Vikings snag!). Spawning 363 `WearNTear` ZDOs simultaneously causes severe network replication stalls and late-join desync.
- **Exact Implementation Changes**:
  1. **Zero-ZDO Local Deterministic Tile Grid (`DeathrunCourseManager.cs`)**:
     - Replace ZDO-backed tile spawning with `SpawnDerbyGridLocalDeterministic(DerbyGridSimulation sim)` invoked on **both** server and every client when entering `DeathrunGameMode.KnockbackDerby`:
       - Wrap `UnityEngine.Object.Instantiate` in `ZNetView.m_forceDisableInit = true` (`try/finally`), strip `ZNetView` and `WearNTear` components immediately, set `tileObj.transform.localScale = new Vector3(1.5f, 1.0f, 1.5f)` (exact flush `3.0m × 3.0m` coverage for `2.0m` base floor pieces — zero snag seams!), and track in `DerbyTileObjects[key]`.
       - Zero ZDOs created for the 363-tile arena!
  2. **`46-Byte` Intact-Tile Bitmask (`DerbyGridSimulation.cs` & `DR_MatchState`)**:
     - `363` tiles fit in `ceil(363 / 8) = 46` bytes (`byte[46]`, bit `i` = `1` if intact, `0` if destroyed, indexed deterministically by `idx = (tier * 11 + row) * 11 + col`).
     - Add `public byte[] ExportIntactBitmask()` and `public void ApplyIntactBitmask(byte[] mask)` to `DerbyGridSimulation` (pure C#, unit-tested!).
     - Append the `46-byte` bitmask (length `46` when `CurrentMode == KnockbackDerby`, `0` otherwise) into `DR_MatchState`.
     - When `DR_DerbyBombBoom` arrives, clients immediately destroy the blasted tiles locally; whenever `DR_MatchState` arrives (including mid-round late-joiners or packet-loss recovery), clients reconcile `DerbyTileObjects` against the `46-byte` bitmask in O(363) (~0.01ms)!

---

### 4.6 Fix DR-5 (P1): Remote Trap State Sync, Trap Knockback & `CatapultBasketDuel` Fixes

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Arena/TrapController.cs` (lines `370-420`, `635-901`, `1111-1182`)
  - `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseManager.cs` (lines `204-224`, `SpawnDuelCatapult`, `SpawnFinalePad`)
  - `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMovementAndGadgets.cs` (lines `837-848`)
  - `valheim-deathrun/src/ValheimDeathrun/Core/DeathrunEnums.cs` & `Match/DeathrunRpcBus.cs` (`DR_TrapImpulse`)
- **Root Causes**:
  1. `ApplySyncedTrapStateClient` (`TrapController.cs:382-412`) only updates the lever and telegraph beacon — it never toggles `DrawbridgeDrop` plank colliders/hinge rotation or spawns `ThorObliteratorStrike` `fx_Lightning` VFX on remote clients!
  2. `TrollSpringTrap` (`Trap` component) failed to re-arm reliably across activations, and `DvergrBallistaVolley` relied on vanilla `Turret` AI targeting (which requires local ZDO ownership and player-target flags that were explicitly disabled!).
  3. Server-side `ApplyTrapRadiusImpact` modified `Rigidbody` velocity directly on the server, which remote `Player` clients ignore because clients own their own `Character` kinematics.
  4. `CatapultBasketDuel`: platforms were tiny (`2×2` = `4m×4m`), catapult legs weren't anchored (`m_legsDown`), duelists received `BombSiege` (which Valheim's `Catapult` rejects unless `Stone` or allowed loadable ammo + `m_defaultIncludeAndListExclude = true` is configured), remote duelists didn't own their catapult ZDO (unable to load/fire smoothly), and the outer floor ring lacked `dr_catapult_duel = true` (leaving it vulnerable to destruction).
- **Exact Implementation Changes**:
  1. **Client-Side Trap Visuals & Colliders (`TrapController.cs:382-412`)**:
     - Inside `ApplySyncedTrapStateClient`:
       - For `TrapArchetype.DrawbridgeDrop`: locate replicated `dr_trap_id == trapId` drawbridge pieces in the station's radius and toggle their `Collider.enabled = !isActive` and local hinge pitch (`isActive ? 82f : 0f`) deterministically on every client so Runners drop cleanly through open drawbridges without client/server physics rubber-banding!
       - For `TrapArchetype.ThorObliteratorStrike`: on rising edge (`!wasActive && isActive`), instantiate `fx_Lightning` (wrapped in `ZNetView.m_forceDisableInit = true`) at `station.EffectWorldPos`.
  2. **`TrollSpringTrap` & Server-Driven `DvergrBallistaVolley` (`TrapController.cs:635-901`)**:
     - In `ExecuteTrollSpringTrap(station)`: ensure the `Trap` ZDO arming state (`ZDOVars.s_state = 1` / `Trap.SetArmed(true)` where applicable) is toggled cleanly on activation and re-armed on cooldown completion, paired with authoritative radius damage + upward spring launch.
     - In `ExecuteBallistaVolley(station, armed)`: drive bolt volleys directly from the server during the trap's active window (spawning `TurretBolt` / `BoltBlackmetal` projectiles aimed across the gauntlet corridor every `0.45s` independent of `Turret` ZDO ownership!).
  3. **Authoritative Remote Trap Knockback (`DR_TrapImpulse` + `HitData.m_pushForce`)**:
     - Add `public const string TrapImpulse = "DR_TrapImpulse";` (`Vector3 impulse`, `float stunSec`) Server → Client RPC (verified via `IsFromAuthoritativeServer`).
     - In `ApplyTrapRadiusImpact`:
       - Populate `hit.m_pushForce = pushForce` and `hit.m_dir = pushDir` on the `HitData` sent via `Character.Damage(hit)`.
       - Also unicast `DR_TrapImpulse` to every affected remote player's `peerUid` (and apply locally if listen-host) so spring traps, rolling crushers, and shockwaves reliably launch remote Runners!
  4. **`CatapultBasketDuel` Arena & Loadout Overhaul (`DeathrunCourseManager.cs:204-224`, `DeathrunMovementAndGadgets.cs:837-848`)**:
     - Widen both duel pads from radius `2` to `10m × 10m` (`5×5` `2m` tiles) and tag ALL pad tiles (including outer floor ring) with `dr_catapult_duel = true` + `dr_course_piece = true` + `zdo.Persistent = false`.
     - In `SpawnDuelCatapult`:
       - Anchor catapult legs down (`catapult.m_legsDown = true` / `zdo.Set(ZDOVars.s_state, 1)`), set `catapult.m_defaultIncludeAndListExclude = true` (allowing `Stone`, `BombSiege`, and players to load into the basket!), and set `zdo.SetOwner(duelistPeerUid)` so each duelist owns their catapult ZDO with crisp zero-latency loading/firing.
     - In `DeathrunMovementAndGadgets.GrantFinaleLoadout` (`lines 837-848`):
       - Grant `20 Stone` (guaranteed loadable catapult ammo!) alongside `10 BombSiege` and `SledgeIron`, removing `Hammer` from `CatapultBasketDuel` (not needed and prevents deconstruct misuse).

---

### 4.7 Fix DR-6 (P1/P2): RPC Sender Verification, Spatial Checks, Minimap Block, GC & CI

- **Files**:
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunRpcBus.cs`
  - `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs`
  - `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunCombatFirewall.cs`
  - `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMovementAndGadgets.cs`
  - `valheim-deathrun/src/ValheimDeathrun/UI/DeathrunHudOverlay.cs`
  - **NEW**: `valheim-deathrun/.github/workflows/release.yml`
  - **NEW**: `valheim-deathrun/.github/workflows/daily-depot-check.yml`
- **Exact Implementation Changes**:
  1. **Authoritative Server Sender Guard (`DeathrunRpcBus.cs`)**:
     - Add `public static bool IsFromAuthoritativeServer(long senderPeerId)` (identical logic to `FloodRpcBus.IsFromAuthoritativeServer`).
     - Enforce `if (!IsFromAuthoritativeServer(sender)) return;` at the entry of ALL client-facing broadcast/unicast handlers (all 7 existing + 2 new):
       `HandleMatchState`, `HandleTrapStateSync`, `HandleDerbyBombBoom`, `HandleDerbyPowerupPickup`, `HandleScoreboardSync`, `HandleBalanceSync`, `HandlePersonalBestSync`, `HandleTeleportPeer`, and `HandleTrapImpulse`.
  2. **Packet Bounds Clamping & Spatial Proximity Anti-Cheat (`DeathrunRpcBus.cs` & `DeathrunStateMachine.cs`)**:
     - Clamp decoded counts in `HandleDerbyBombBoom` (`destroyedCells <= 128`), `HandleScoreboardSync` (`rows <= 64`), and `HandlePersonalBestSync` (`entries <= 64`) before allocating/iterating so malformed packets cannot OOM clients.
     - In `HandleBasaltPadReqServer`: resolve the sender's authoritative player ZDO position and reject if `Vector3.Distance(playerPos, requestedPos) > 6.0f`.
     - In `HandleDerbyBombDropReqServer`: resolve the sender's authoritative player ZDO position and reject if `Vector3.Distance(playerPos, requestedPos) > 4.5f`.
  3. **Survival Map Fog-of-War Block (`DeathrunCombatFirewall.cs`)**:
     - Add:
       ```csharp
       [HarmonyPatch(typeof(Minimap), nameof(Minimap.UpdateExplore), new[] { typeof(float), typeof(Player) })]
       [HarmonyPrefix]
       private static bool Minimap_UpdateExplore_Prefix()
       {
           return !IsMatchActive;
       }
       ```
  4. **Zero-Allocation Hot Loops (`DeathrunMovementAndGadgets.cs`, `DeathrunCourseManager.cs`, `DeathrunHudOverlay.cs`)**:
     - Expose `public static IReadOnlyList<GrapplingPoint> ActiveGrapples => ActiveGrapplePoints;` on `DeathrunCourseManager`.
     - Replace every per-frame `UnityEngine.Object.FindObjectsByType<GrapplingPoint>(...)` call in `DeathrunMovementAndGadgets.cs` with iteration over `DeathrunCourseManager.ActiveGrapples`.
     - In `DeathrunHudOverlay.cs`: cache `static readonly GUILayoutOption` widths/heights and dirty-check timer seconds / wave / nail / checkpoint integers before rebuilding HUD label strings.
  5. **CI Workflows (`valheim-deathrun/.github/workflows/`)**:
     - Add `release.yml` and `daily-depot-check.yml` mirroring `valheim-prop-hunt/.github/workflows/` (fetching Valheim 1.0 Managed DLLs anonymously, building Release, running `dotnet test` + `Mono.Cecil` hook checks, and publishing Thunderstore zip on `v*` tags).

---

## 5. Comprehensive Regression Test Matrix

Every fix in Sections 1–4 MUST ship with a permanent automated regression test (`xUnit` pure-C# logic test and/or `Mono.Cecil 0.11.6` static IL audit) so none of these bugs can ever silently regress.

### 5.1 `ValheimPropHunt.Tests` (New Tests in `HardeningV16Tests.cs` & `HookCheckTests.cs`)

| Test Name | Type | Verifies |
|---|---|---|
| `GuessWho_ShouldBlockPropSampling_ReturnsTrue_InAllPhases` | xUnit | `PropSampler.ShouldBlockPropSampling(MatchMode.GuessWho, PreHide/ActiveHunt)` returns `true` (Fix PH-2 `[G]` collision). |
| `GuessWho_CoopBotHiders_NeverStartsWithZeroHiders` | xUnit | `MatchSessionEngine` + `ShouldUseCoopSeekerVsBotHiders` + `PromoteFallbackHiderFromSeekers` guarantee `HidersAlive >= 1` when `BotHiderCount > 0` in `GuessWho` (Fix PH-3). |
| `GuessWho_RemoteVariantSync_CecilAudit_BroadcastsAndAppliesRemoteVisuals` | Mono.Cecil | Confirms `PropHuntState.HashGuessWhoVariant` (`"ph_gw_variant"`), `ModeEventGuessWhoHiderVariants` in `SendFullSyncToPeer`, and `DisguiseVisualController.SyncDisguiseVisuals` calls `ApplyGuessWhoVariantVisual` outside local-only branch (Fix PH-1). |
| `TagSwap_BotKill_ConservesRolesWithoutSplitBrain` | xUnit | Simulates AI Seeker Bot tagging a human Hider (`killerPlayerId == 0L`) and human Seeker tagging an AI Hider Bot in `MatchMode.TagSwap`, asserting role conservation (Fix PH-4). |
| `MaxHiderSpeedMultiplier_NoDualCapShadowing` | xUnit | Updating `MaxHiderSpeedMultiplier` to `2.0f` updates `PropHuntBalanceConfig.Current.MaxHiderSpeedMultiplier` so effective cap equals `2.0f`, not clamped to `1.55f` (Fix PH-5). |
| `Minimap_UpdateExplore_PatchPresent_InPropHunt` | Mono.Cecil | Confirms `ValheimPropHunt.dll` contains a `[HarmonyPatch(typeof(Minimap), "UpdateExplore", ...)]` Prefix (Suite-wide survival-map audit). |

### 5.2 `ValheimTTT.Tests` (New Tests in `HardeningV35Tests.cs` & `HookCheckTests.cs`)

| Test Name | Type | Verifies |
|---|---|---|
| `QuickCalloutCatalog_AllIds1To8_ExactParityBetweenShortLabelsAndServerMessages` | xUnit | Asserts all 8 IDs (`1..8`) in `TttCalloutCatalog` map 1:1 (`2` contains `"proven Innocent"`, `3` contains `"TRAITOR"`, `4` corpse/hazard, `5` Tester, `6` sticking with, `7` under fire, `8` Innocent) and verifies `TttQuickCalloutWheel` & `RoundStateMachine` both reference `TttCalloutCatalog` via Cecil (Fix TTT-1). |
| `TttGameModeHelper_IsClassicTttFamily_IncludesClassicAndJackalHuntOnly` | xUnit | Asserts `ClassicTtt` and `JackalHunt` return `true`; `Murder`, `Infection`, `Hunter`, `Duel` return `false` (Fix TTT-2). |
| `FgdEntityRuntime_NoHardcodedClassicTttInequalityChecks` | Mono.Cecil | Scans `FgdEntityRuntime` IL to verify zero remaining direct `!= TttGameMode.ClassicTtt` branches (all 7 sites call `TttGameModeHelper.IsClassicTttFamily`) (Fix TTT-2). |
| `ConfigSnapshotPacket_RoundTrips_BotCombat_SpectatorRoles_AndProfileNames` | xUnit | Serializes/deserializes `TttConfigSnapshotPacket` verifying `BotCombatInClassic`, `SpectatorsSeeAllRoles`, and `ProfileNames[]` survive intact and reload calls `TttBalanceConfig.ReloadFromDisk` (Fix TTT-3). |
| `Minimap_UpdateExplore_PatchPresent_InTTT` | Mono.Cecil | Confirms `ValheimTTT.dll` patches `Minimap.UpdateExplore(float, Player)` with a Harmony Prefix (Fix TTT-4). |

### 5.3 `ValheimFlood.Tests` (New Tests in `HardeningV11Tests.cs` & `HookCheckTests.cs`)

| Test Name | Type | Verifies |
|---|---|---|
| `AllClientRpcHandlers_Call_IsFromAuthoritativeServer` | Mono.Cecil | Inspects every client-facing `RPC_*` method registered in `FloodRpcBus` (`MatchState`, `WaterState`, `EconomySync`, `BuoyancySync`, `RaftSinkEvent`, `ShipZoneSync`, `PowderKegBoom`, `ScoreboardSync`, `BalanceSync`, `GrantConsumable`) and asserts each invokes `FloodRpcBus.IsFromAuthoritativeServer` before reading the payload (Fix FL-5). |
| `RaftPieceRegistry_EnforcesTeamCap_And_O1ZdoIndex` | xUnit | Verifies `piece_shieldgenerator` (`TeamCap = 1`) and `piece_turret` (`TeamCap = 1`) reject a 2nd placement per team, and `DestroyRaftPieceZdoByPieceId` uses `Dictionary<int, ZDOID>` rather than enumerating `ZDOMan.m_objectsByID` (Fix FL-1). |
| `BuildPhase_ZeroEncumbrance_NoRawMaterialDumps` | Mono.Cecil | Verifies `FloodBuildAndShopService.GrantBuildStarterKit` sets `Player.m_noPlacementCost` and does NOT call `CreateAndAddTempItem` with `"Wood"` / `"Stone"` / `"Iron"` / `"BlackMarble"` (Fix FL-3). |
| `Drakkar_DestructibleAndCatapultPatches_PresentAndValidInValheim10` | Mono.Cecil | Verifies `Destructible.RPC_Damage`, `Ship.CustomFixedUpdate`, `Catapult.ShootProjectile`, and `Minimap.UpdateExplore` all resolve against Valheim 1.0 `assembly_valheim.dll` with exact parameter signatures (Fixes FL-4 & FL-5). |
| `CharacterSnapshot_StaleTicks_Rejected` | xUnit | Verifies `CharacterSnapshotService` rejects snapshots older than 24h or mismatched `WorldUid` (Fix FL-5). |
| `Minimap_UpdateExplore_PatchPresent_InFlood` | Mono.Cecil | Confirms `ValheimFlood.dll` patches `Minimap.UpdateExplore(float, Player)` (Fix FL-5). |

### 5.4 `ValheimDeathrun.Tests` (New Tests in `HardeningV11Tests.cs` & `HookCheckTests.cs`)

| Test Name | Type | Verifies |
|---|---|---|
| `AllClientRpcHandlers_Call_IsFromAuthoritativeServer` | Mono.Cecil | Inspects every client-facing handler in `DeathrunRpcBus` (`HandleMatchState`, `HandleTrapStateSync`, `HandleDerbyBombBoom`, `HandleDerbyPowerupPickup`, `HandleScoreboardSync`, `HandleBalanceSync`, `HandlePersonalBestSync`, `HandleTeleportPeer`, `HandleTrapImpulse`) and asserts each invokes `DeathrunRpcBus.IsFromAuthoritativeServer` (Fix DR-6). |
| `MeadhallHoldout_AllSixSiegeSpawnPoints_HaveFloorSupportAndContinuousCauseway` | xUnit | Parses embedded `MeadhallHoldout.blueprint` + `MeadhallHoldout.traps.json`, checks that **every** `SiegeSpawnPoints` entry (including #6 `(0, 1.2, -32)`) has a floor piece directly beneath it (`distXZ <= 2.0m`, `|dy| <= 2.0m`), and performs a BFS flood-fill over floor pieces (edge threshold `<= 3.2m`) proving all 6 spawn pads are path-connected to the Meadhall interior `(0, 0, 0)` (Fix DR-3). |
| `DerbyGrid_46ByteBitmask_RoundTrips_All363TilesExactly` | xUnit | Verifies `ExportIntactBitmask()` returns exact length `46`, round-trips arbitrary partial destruction patterns across all 363 tiles (`3 × 11 × 11`) with 100% fidelity, and Cecil confirms `SpawnDerbyGridLocalDeterministic` toggles `ZNetView.m_forceDisableInit` (Fix DR-4). |
| `RemovePieceFirewall_And_MinimapUpdateExplore_PresentAndValidInValheim10` | Mono.Cecil | Verifies `Player.RemovePiece`, `WearNTear.RPC_Remove`, and `Minimap.UpdateExplore` resolve against Valheim 1.0 `assembly_valheim.dll` and exist in `DeathrunCombatFirewall` (Fixes DR-2 & DR-6). |
| `DeathrunMovement_NoPerFrameFindObjectsByTypeGrapplingPoint` | Mono.Cecil | Confirms `DeathrunMovementAndGadgets` no longer calls `Object.FindObjectsByType<GrapplingPoint>` (Fix DR-6). |
| `RemoteSpatialChecks_RejectOutOfRangeBasaltAndDerbyBomb` | xUnit | Verifies server proximity validators reject `BasaltPadReq` beyond `6.0m` and `DerbyBombDropReq` beyond `4.5m` (Fix DR-6). |

---

## 6. Parallel Execution Waves & Strict File Ownership

Each mod release can be implemented in parallel across non-overlapping worker agents, followed by Coordinator integration, `dotnet build -c Release`, `dotnet test`, packaging, and tagging:

| Wave | Worker | Exclusive Scope / Ownership |
|---|---|---|
| **Wave A** (`PropHunt v1.6.0` + `TTT v3.5.0`) | `W1` | `valheim-prop-hunt/src/ValheimPropHunt/Disguise/*`, `Core/PropHuntState.cs` (PH-1 visuals, PH-2 `[G]` guard) |
| **Wave A** | `W2` | `valheim-prop-hunt/src/ValheimPropHunt/Match/*`, `Combat/SpectatorDeathPatches.cs`, `UI/PropHuntMenuPanel.cs` (PH-1 RPC, PH-3 bots, PH-4 TagSwap, PH-5 speed/profiles) |
| **Wave A** | `W3` | `valheim-ttt/src/ValheimTTT/Core/TttCalloutCatalog.cs`, `Core/TttEnums.cs`, `Core/TttModels.cs`, `UI/TttQuickCalloutWheel.cs`, `Arena/FgdEntityRuntime.cs` (TTT-1, TTT-2) |
| **Wave A** | `W4` | `valheim-ttt/src/ValheimTTT/Server/*`, `Network/UnicastRpcBus.cs`, `UI/TttHostMenuModal.cs`, `Client/*` (TTT-1 server wire, TTT-3 reload/snapshot, TTT-4 Minimap) |
| **Wave B** (`Flood v1.1.0`) | `W5` | `valheim-flood/src/ValheimFlood/Arena/*` (FL-2 safety floor, `SetLiquidLevel`, kinematic pads, spectator balcony, `Persistent=false`) |
| **Wave B** | `W6` | `valheim-flood/src/ValheimFlood/Combat/*` (FL-1 client hooks, FL-3 `m_noPlacementCost`, FL-4 Drakkar/Catapult/Keg/PvP, FL-5 Minimap) |
| **Wave B** | `W7` | `valheim-flood/src/ValheimFlood/Core/*`, `Match/*`, `UI/*`, `.github/workflows/*` (FL-1 server RPCs & O(1) index, FL-4 sync ordering, FL-5 sender guard, `VF_GrantConsumable`, GC, CI) |
| **Wave C** (`Deathrun v1.1.0`) | `W8` | `valheim-deathrun/src/ValheimDeathrun/Arena/*` (DR-1 client interactables, DR-3 `MeadhallHoldout` causeways, DR-4 zero-ZDO Derby, DR-5 remote traps & Catapult pads) |
| **Wave C** | `W9` | `valheim-deathrun/src/ValheimDeathrun/Combat/*`, `UI/*` (DR-1 grapple detach, DR-2 `RemovePiece` firewall & remote nails, DR-5 Duel loadout, DR-6 Minimap & GC) |
| **Wave C** | `W10` | `valheim-deathrun/src/ValheimDeathrun/Core/*`, `Match/*`, `.github/workflows/*` (DR-1 `DR_TeleportPeer`, DR-3 `MonsterAI` & void pruning, DR-4 `46-byte` bitmask, DR-5 `DR_TrapImpulse`, DR-6 sender/spatial guards & CI) |
| **Wave D** (Coordinator) | Coordinator | Version bumps across all 4 mods, regression tests in all 4 `*.Tests` projects, full `dotnet build -c Release && dotnet test` verification gate across all 4 repos, Thunderstore zips, git commits & tags. |

### Final Coordinator Verification Commands
```bash
for mod in valheim-prop-hunt valheim-ttt valheim-flood valheim-deathrun; do
  echo "=== Building & Testing $mod ==="
  (cd "/Users/nharder/Desktop/Games/valheim-mods/$mod" && \
    dotnet build -c Release && \
    dotnet test -c Release --verbosity normal) || exit 1
done
```
