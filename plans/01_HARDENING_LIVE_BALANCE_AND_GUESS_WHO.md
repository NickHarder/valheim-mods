# Engineering Plan 01: Post-Audit Hardening, Live Balance Studio & Guess Who Mode

> **Scope:** Two coordinated, release-ready milestones across the Valheim 1.0 party-mods monorepo (`/Users/nharder/Desktop/Games/valheim-mods`):
> - **Milestone 1A — `ValheimTTT v3.4.0`**: All 10 post-v3.3.0 audit hardening fixes + hot-reloadable **Live Balance Studio** (`WeaponAndGadgetBalance.json`, dynamic anti-cheat ceilings, `/ttt profile`, and `[F6]` stepper/profile/custom-arena overhaul).
> - **Milestone 1B — `ValheimPropHunt v1.5.0`**: All 5 post-v1.4.0 audit hardening fixes + hot-reloadable **Live Balance Studio** (`GameplayBalance.json`, `/ph profile`, and `[F4]` stepper/profile/Wisplight overhaul) + the 12th game mode, **`MatchMode.GuessWho = 11`** (*Dvergr & Villager Guess Who*).

---

## 0. Global Engineering & Valheim 1.0 Guardrails

Every worker executing Milestone 1A or Milestone 1B MUST uphold these workspace invariants:

1. **Target & Toolchain**: `net48`, `<LangVersion>latest</LangVersion>`, `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`, pinned `JotunnLib 2.30.3`, `BepInEx.Core 5.4.21`, `HarmonyX 2.10.2` (never 2.13+), `Mono.Cecil 0.11.6`. No new NuGet packages; JSON serialization uses zero-dependency pure-C# (`MiniJson` style, UTF-8, comment-tolerant) so `ValheimTTT.dll` and `ValheimPropHunt.dll` remain single-assembly drops and `net8.0` unit tests run with zero Unity/Jotunn runtime loading.
2. **Valheim 1.0 API Rules**:
   - Custom `Hoverable` implementations MUST implement all three methods (`GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`).
   - `ZInput.GetJoyRightStickX()` / `ZInput.GetJoyRightStickY()` are parameterless.
   - `Character.Message` takes 5 arguments (`bool log = false`).
   - `ZoneSystem.GetZone` is 2D `(X, Z)` (`Vector2s`); vertical separation alone never isolates ZDOs.
   - Normalize `peer.m_socket.GetHostName()` (`"Steam_<id64>"`) consistently via existing resolvers (`SteamIdResolver`).
   - Gate headless UI/Awake paths with `GUIManager.IsHeadless()` and server authority with `ZNet.instance.IsServer()` (never `ZNet.IsDedicated()`).
   - **Never** reflect on `assembly_valheim.dll` in tests; all static audits use `Mono.Cecil 0.11.6`.
3. **Zero-ZDO / Zero-Leak Discipline**:
   - Never persist secret TTT roles or Prop Hunt NPC/disguise visuals in `ZDO`s (`zdo.Set(...)` leakage audit must pass; client-only cloned visuals MUST wrap `UnityEngine.Object.Instantiate` in `ZNetView.m_forceDisableInit = true` inside `try { ... } finally { ZNetView.m_forceDisableInit = prev; }`).
4. **Parallel Execution Contract**:
   - Each wave runs **5 parallel subagents** with **strict non-overlapping file ownership**.
   - Cross-module integration, version bumps/final wiring if shared, `dotnet build -c Release`, `dotnet test`, packaging, git tagging, and GitHub release publication remain in the **Coordinator**.

---

## 1. Milestone 1A — `ValheimTTT v3.4.0` (Hardening + Live Balance Studio)

### 1.1 Version Bump Checklist (`3.3.0` → `3.4.0`)

| File | Exact Update |
|---|---|
| `valheim-ttt/src/ValheimTTT/Core/TttModels.cs` | `TttConstants.PluginVersion = "3.4.0";` |
| `valheim-ttt/src/ValheimTTT/ValheimTTT.csproj` | `<Version>3.4.0</Version>` |
| `valheim-ttt/packaging/manifest.json` | `"version_number": "3.4.0"` |
| `valheim-ttt/packaging/thunderstore.toml` | `versionNumber = "3.4.0"` |
| `valheim-ttt/tests/ValheimTTT.Tests/HookCheckTests.cs` | `Assert.Equal("3.4.0", constantsVersion);` |

---

### 1.2 Section A1 — Post-v3.3.0 Hardening Fixes (10 Audit Items)

#### Fix A1.1 — Record Non-Lethal Validated PvP Damage (`OdinRavenScout` Cancel + `Hugin's Ward Stone` Trigger)
- **Files**: `src/ValheimTTT/Network/HandleRoutedRpcFirewall.cs`
- **Root Cause**: `ProcessDamageRpc` applied validated PvP damage to `ShadowHpAuditor`, but did not forward non-lethal hits to `RoundStateMachine.Instance.RecordDamage(...)`. As a result, taking non-lethal damage failed to immediately cancel an active `OdinRavenScout` flight and failed to trigger `Hugin's Ward Stone` violence pings within 14m.
- **Implementation**:
  1. In `HandleRoutedRpcFirewall.ProcessDamageRpc(ZRoutedRpc.RoutedRPCData data)`, after damage validation/clamping and `ShadowHpAuditor` application (for both lethal and non-lethal hits where `finalDamage > 0f`), invoke:
     ```csharp
     RoundStateMachine.Instance?.RecordDamage(victimSteamId, attackerSteamId, finalDamage, weaponName, hitPos);
     ```
  2. Guard against duplicate triggering when the same hit is lethal (`RecordDamage` already handles Raven Scout interruption + Ward Stone proximity evaluation cleanly without double-killing). Resolve `hitPos` from the incoming `HitData.m_point` (falling back to the victim player's live world position if `m_point == Vector3.zero`).
  3. Ensure `RecordDamage` cancels `OdinRavenScout` on `victimSteamId` immediately (sending Raven cancel/end sync to that client) and invokes Ward Stone violence evaluation for all active Ward Stones within `TttBalanceConfig.Current.WardRadiusMeters` (default `14f`).

#### Fix A1.2 — Dynamic Anti-Cheat Damage Ceilings + `TTT_BotHit` Server Range & Ranged-Capability Checks
- **Files**: `src/ValheimTTT/Core/WeaponStatRegistry.cs`, `src/ValheimTTT/Network/HandleRoutedRpcFirewall.cs`, `src/ValheimTTT/Server/TttBotManager.cs`
- **Root Cause**: Static ceilings (`520f` Harpoon cap, hardcoded melee/ranged ceilings, and fixed `TttBotManager.ProcessAuthoritativeBotHit` clamps) caused valid `CompetitiveHardcore` (`646.9 > 520`) and `Chaos` (`625.0 > 520`) Harpoon headshots to drop to `0` damage, and would silently break any user-configured Live Balance Studio weapon buff. Furthermore, `TTT_BotHit` lacked server-side distance & ranged-weapon capability validation.
- **Implementation**:
  1. In `WeaponStatRegistry`:
     - Add `ServerMaxRangeMeters` (default sensible melee/ranged limits, e.g. `4.5f` for melee, `95f` for bows/crossbows/throwing/staves) and `ThrowDamage` helper (derived from live `Blunt + Slash + Pierce + Fire` and `SecondaryDamageMultiplier` for thrown profiles like `TTT_HarpoonSpear`).
     - Recompute `ComputeMaxAllowedMeleeDamage(float dmgMult, float hsMult, float bonusMult = 1f)` and `ComputeMaxAllowedRangedDamage(float dmgMult, float hsMult, float bonusMult = 1f)` dynamically by iterating live `WeaponStatRegistry.AllProfiles` (after `TttBalanceConfig` overrides are applied), taking the maximum profile base damage × `Mathf.Max(1f, SecondaryDamageMultiplier)` × `Mathf.Max(1, ProjectilesCount)` × `dmgMult` × `hsMult` × `bonusMult` + safety margin (`25f`).
     - Add `ComputeMaxAllowedHarpoonDamage(float dmgMult, float hsMult)` returning at least `harpoonThrowDamage * dmgMult * hsMult + 25f` (with `harpoonThrowDamage` resolved from the live Harpoon profile, ensuring `CompetitiveHardcore` `646.9` and `Chaos` `625.0` pass cleanly with headroom).
     - Add `GetServerMaxRangeForWeapon(string weaponPrefabId)` and `IsRangedCapableWeapon(string weaponPrefabId)` helpers backed by live `WeaponStatRegistry` profiles.
  2. In `HandleRoutedRpcFirewall.ProcessDamageRpc`:
     - Replace all hardcoded melee/ranged/harpoon damage ceilings with calls to `WeaponStatRegistry.ComputeMaxAllowedMeleeDamage`, `ComputeMaxAllowedRangedDamage`, and `WeaponStatRegistry.ComputeMaxAllowedHarpoonDamage` using live `TttEffectiveConfig` multipliers (including Chaos/Hardcore/mutator multipliers).
  3. In `TttBotManager.ProcessAuthoritativeBotHit`:
     - Validate attacker alive, non-spectator, non-frozen, and round active.
     - Validate Euclidean distance `Vector3.Distance(attackerPos, botPos)` against `WeaponStatRegistry.GetServerMaxRangeForWeapon(weaponId) + 2.5f` (accounting for network interpolation). Reject hits beyond melee reach if `!WeaponStatRegistry.IsRangedCapableWeapon(weaponId)`.
     - Clamp incoming hit damage dynamically against `WeaponStatRegistry.ComputeMaxAllowedMeleeDamage` / `ComputeMaxAllowedRangedDamage` / `ComputeMaxAllowedHarpoonDamage` instead of fixed constants.

#### Fix A1.3 — Complete `BuildCurrentConfigSnapshot()`, Full Preset Sync & Missing `TttConfig` Bindings
- **Files**: `src/ValheimTTT/Server/RoundStateMachine.cs`, `src/ValheimTTT/Config/TttConfig.cs`, `src/ValheimTTT/Core/TttPresetCatalog.cs`, `src/ValheimTTT/Core/TttModels.cs`
- **Root Cause**: `BuildCurrentConfigSnapshot()` omitted `AllowedGameModesCsv`, `EnableModeVote`, `ActiveGameMode`, `ActiveMutator`, `ActiveArenaName`, and live `BotCount`, which kept the `[F6]` `+1 Bot` readout stuck at `1` and hid the Post-Round Mode Vote UI on clients. `ApplyPresetToSettings` & `DetectPresetLabel` did not sync all 7 role booleans plus `EnableSabotageEvents` and `EnableMeadHallFeast`. `TttConfig` never bound `HealingStationTickHp`, `NameplateMaxDistance`, or `NameplateMinAimDot`.
- **Implementation**:
  1. In `TttConfig.cs`:
     - Bind `HealingStationTickHp` (`float`, default `10f`, clamped `1f..50f`), `NameplateMaxDistance` (`float`, default `TttConstants.NameplateMaxDistance`), and `NameplateMinAimDot` (`float`, default `TttConstants.NameplateMinAimDot`).
     - Wire them into `ApplyConfigSnapshot` / `BuildCurrentConfigSnapshot` / `TttEffectiveConfig` so clients receive server-authoritative nameplate & healing tick values.
  2. In `RoundStateMachine.BuildCurrentConfigSnapshot()`:
     - Explicitly populate:
       - `AllowedGameModesCsv`
       - `EnableModeVote`
       - `ActiveGameMode` (live `_activeGameMode`)
       - `ActiveMutator` (live `_activeMutator` bitmask)
       - `ActiveArenaName` (live `_activeArenaName`)
       - `BotCount` (live `TttBotManager.Instance.ActiveRegularBotCount` or configured live bot count excluding transient Draugr Thralls)
       - `RoundPaused` (live `_roundPaused` bool — also fixes Fix A1.10 sync)
       - `HealingStationTickHp`, `NameplateMaxDistance`, `NameplateMinAimDot`
  3. In `RoundStateMachine.ApplyPresetToSettings(TttPresetId presetId)` and `TttPresetCatalog.DetectPresetLabel(...)`:
     - Synchronize all 7 special role booleans (`EnableJester`, `EnableHypnotist`, `EnablePhantom`, `EnableSwapper`, `EnableDeputy`, `EnableJackal`, `EnableMedium`) plus `EnableSabotageEvents` and `EnableMeadHallFeast` symmetrically in both preset application and preset label detection.
  4. Ensure `TttConfigSnapshotPacket` serialization/deserialization in `TttModels.cs` / `UnicastRpcBus.cs` writes and reads every added field in strictly matching order (with backward-safe default reads if older tail bytes are absent).

#### Fix A1.4 — Roof Shelter Detection for 4m–5m 45° Roof Grids (`CinderStorm` / Overhead Cover)
- **Files**: `src/ValheimTTT/Server/RoundStateMachine.cs`
- **Root Cause**: `IsPositionUnderActiveArenaRoof` only checked narrow blueprint piece footprints, missing players standing underneath wide 4m–5m 45° roof tiles and misclassifying porous `iron_grate` or open/dropped `trapdoor*` pieces as solid shelter.
- **Implementation**:
  1. In `IsPositionUnderActiveArenaRoof(Vector3 worldPos)`:
     - Exclude non-shelter pieces whose prefab name (case-insensitive) contains `iron_grate` or starts with `trapdoor` (or any piece marked dropped/open in runtime trap state).
     - Expand blueprint analytical horizontal shelter footprint half-extent to `2.6f` meters (`dx <= 2.6f && dz <= 2.6f`, vertical clearance `pieceY > worldPos.y + 0.5f && pieceY <= worldPos.y + 18f`) so 4m–5m 45° roof panels reliably cover players standing under slopes and ridges.
     - When running in live Unity physics (`!IsHeadlessPhysicsUnavailable` / live scene active), additionally perform an upward `Physics.RaycastAll(worldPos + Vector3.up * 1.1f, Vector3.up, 18f, ...)` ignoring player/ragdoll/trigger colliders and skipping any hit collider whose root/piece name contains `iron_grate` or `trapdoor` (when dropped). Return `true` if either a solid overhead collider or a valid blueprint roof piece covers the position.
     - Keep a pure-C# testable overload `IsPositionUnderBlueprintRoofs(Vector3 localPos, IReadOnlyList<BlueprintPieceDef> pieces, ISet<string>? droppedTags = null)` for deterministic xUnit tests.

#### Fix A1.5 — Draugr Thrall Isolation, Bot Hostility & Mid-Round Mutator Cleanup
- **Files**: `src/ValheimTTT/Server/RoundStateMachine.cs`, `src/ValheimTTT/Server/TttBotManager.cs`, `src/ValheimTTT/Server/TrapAndTesterController.cs`
- **Root Cause**: Draugr Thralls leaked into spectator cycling lists, Detective/Traitor radar blips, Medium nearby-witness counts, and Traitor Tester occupancy checks. Regular bots ignored Thralls attacking them, and disabling `DraugrValkyriePact` mid-round (`/ttt mutator None`) left spawned Thralls alive.
- **Implementation**:
  1. `RoundStateMachine.BuildSpectatorTargets()`: skip any entry where `TttBotManager.IsDraugrThrallSteamId(steamId)`.
  2. `RoundStateMachine.BuildRadarBlipsForViewer(ulong viewerSteamId)`: skip any player/bot where `TttBotManager.IsDraugrThrallSteamId(steamId)`.
  3. Medium nearby-witness counter (in `RoundStateMachine`): exclude `TttBotManager.IsDraugrThrallSteamId(other.SteamId)` so Thralls never inflate living witness counts.
  4. `TrapAndTesterController.TryActivateTester(...)`: filter out `TttBotManager.IsDraugrThrallSteamId(id)` when scanning players standing inside the Traitor Tester chamber.
  5. `TttBotManager`:
     - Allow regular TTT bots to acquire and attack active Draugr Thralls as hostile targets (regardless of bot role — Innocent, Detective, Traitor, Jackal bots will all defend themselves against Thralls).
     - Add `DespawnAllDraugrThralls()` and invoke it from `RoundStateMachine` whenever `/ttt mutator` removes the `DraugrValkyriePact` flag mid-round (including `/ttt mutator None`).

#### Fix A1.6 — Phantom Haunt Corpse Destruction, Venom-Laced Mead Lethality & Timeline Attribution
- **Files**: `src/ValheimTTT/Server/RoundStateMachine.cs`, `src/ValheimTTT/Combat/ShopTransactionService.cs`, `src/ValheimTTT/Core/TttModels.cs`
- **Root Cause**: Burning/consuming/destroying a Phantom corpse left the killer permanently haunted (violating the `[F1]` Role Guide). Venom-Laced Mead dealt insufficient poison to threaten a full-HP player, Healing Station printed duplicate cure chat messages, Swapper soul-trade carried stale poison attribution, and brewer disconnect lost the brewer's display name in the post-round timeline.
- **Implementation**:
  1. Add helper `RoundStateMachine.ClearPhantomHauntForVictim(ulong phantomSteamId, string reason)` that clears `killer.HauntedByPhantomSteamId = 0UL`, clears `phantom.HauntingKillerSteamId = 0UL`, and sends `TTT_PhantomHauntSync` (`haunting=false`) to both killer and Phantom. Invoke it on:
     - `FlareBurn` (corpse burned by Traitor flare)
     - `DraugrValkyriePact` (corpse consumed to raise a Draugr Thrall)
     - Corpse destruction via void drop or Corpse Mine detonation (`ShopTransactionService` / `RoundStateMachine`)
  2. Raise default Venom-Laced Mead poison parameters (backed by `TttBalanceConfig`): `MeadPoisonDps = 10.5f`, `MeadPoisonDurationSec = 10f` (`105 HP` total damage — fatal to a 100 HP player unless cured at a Healing Station).
  3. Deduplicate Healing Station poison-cure notification: track a boolean `wasPoisoned` cleared before sending a single cure chat/HUD message per cure event.
  4. In `RoundStateMachine.ExecuteSwapperSoulTrade(...)`: clear `PoisonedByMeadBrewerSteamId = 0UL`, `PoisonedByMeadBrewerName = string.Empty`, and remaining poison timer on the swapped victim/killer states so poison state never leaks across a soul trade.
  5. Add `public string PoisonedByMeadBrewerName { get; set; } = string.Empty;` on `PlayerSessionState` (`Core/TttModels.cs`). Populate it when the drinker consumes a Poisoned Mead so the post-round timeline retains the brewer's name even if the brewer disconnects before the drinker dies.

#### Fix A1.7 — Shatterable `TttWardStoneBehaviour`, Ward HUD Reason + 2D Chime, and Server-Validated Raven Horn Audio
- **Files**: `src/ValheimTTT/Combat/ShopTransactionService.cs`, `src/ValheimTTT/UI/TttHudOverlay.cs`, `src/ValheimTTT/Server/RoundStateMachine.cs`
- **Root Cause**: Traitors/Jackals could not counterplay `Hugin's Ward Stone` via interaction; `WardPingPacket.Reason` was unused on HUD and silent past 36m 3D audio attenuation; Raven Horn played 3D audio client-side before the server verified cooldown/uses/state.
- **Implementation**:
  1. `TttWardStoneBehaviour` (`Combat/ShopTransactionService.cs`):
     - Implement `Interactable` alongside `Hoverable` (retaining all three Valheim 1.0 `Hoverable` methods: `GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`).
     - For local Traitors and Jackals, `GetHoverText()` displays `"[E] Shatter Ward Stone"`; `Interact(Humanoid user, bool hold, bool alt)` sends a server request (via `TTT_SpecialGadget` sub-action `ShatterWardStone`) with Ward Stone ID.
     - Server validates role (`Traitor` or `Jackal`), proximity (`<= 4.5m`), removes the Ward Stone, broadcasts destroy sync, and notifies all living Detectives (`"Your Ward Stone was shattered!"`).
  2. `TttHudOverlay.cs` (`OnWardPingReceived`):
     - Render `WardPingPacket.Reason` (e.g. `"Violence Detected"`, `"Corpse Tampering"`, `"Ward Shattered"`) in the Detective Ward Stone HUD banner/callout.
     - When local Detective distance to `WardPingPacket.Position` exceeds `36f` meters, play a subtle 2D UI chime (`AudioSource` spatialBlend `0f`) so Detectives never miss pings across large arenas.
  3. Raven Horn Audio (`ShopTransactionService.cs` / `RoundStateMachine.cs`):
     - Remove speculative pre-validation 3D Raven Horn playback on keypress.
     - Play the 3D Raven Horn audio strictly when the server validates `TryStartRavenScout` and broadcasts/acks the Raven activation event.

#### Fix A1.8 — Complete `FormatRoleBadge` in `TttCorpseComponent.cs`
- **Files**: `src/ValheimTTT/Death/TttCorpseComponent.cs`
- **Implementation**: Update `FormatRoleBadge(TttRole role)` switch expression/statement to explicitly format `TttRole.Swapper`, `TttRole.Deputy`, `TttRole.Jackal`, and `TttRole.Medium` with distinct role colors/labels matching the HUD palette (instead of falling back to Innocent/Unknown).

#### Fix A1.9 — Spectator & Raven Camera Input Blocking + Manual Exit Sync
- **Files**: `src/ValheimTTT/Spectator/SpectatorDronePatches.cs`
- **Implementation**:
  1. Update `IsUiBlockingCameraInput()` to return `true` whenever any of the following are open:
     - `TttHostMenuModal.IsOpen`
     - `TttQuickCalloutWheel.IsOpen`
     - `ShopTransactionService.IsDefuseModalOpen`
     - `InventoryGui.IsVisible()`
     (plus existing `BuyMenuModal`, `CorpseInspectModal`, `ScoreboardModal`, `Chat`, `Console`, `Menu` checks).
  2. Block both mouse-look rotation and RMB Raven Scout cancel when `IsUiBlockingCameraInput()` is `true`.
  3. When the player manually exits Odin Raven Scout via `Esc` or `RMB`, send a `TTT_SpecialGadget` (`CancelRavenScout`) RPC to the server so server-side Raven Scout state and tether immediately end in lockstep with the client.

#### Fix A1.10 — `[F1]` Role Guide Accuracy, Radio PTT Fallback & Synced Pause State
- **Files**: `src/ValheimTTT/UI/TttHostMenuModal.cs`, `src/ValheimTTT/UI/TttHudOverlay.cs`
- **Implementation**:
  1. Update `[F1]` Role Guide entries in `TttHostMenuModal.cs`:
     - Accurate Jackal shop item list (pull dynamically from `TttBalanceConfig.Current.JackalAllowedShopItemIds` or matching catalog display names).
     - Label Odin's Raven Horn as `[Detective / Jackal]`.
     - Describe `Hugin's Ward Stone` trigger accurately as violence or corpse tampering within `WardRadiusMeters` (default `14m`), shatterable by Traitors/Jackals.
     - Describe `DraugrValkyriePact` corpse rise timing accurately (`45s` / `DraugrRiseDelaySec`).
  2. Fix `TraitorRadioPttKeyLabel` fallback in `TttHudOverlay.cs` to `"Y"` (matching default binding) when config key text is empty/unset.
  3. Bind `[F6]` Pause/Resume button state to the server-synced `_roundPaused` flag from `TttConfigSnapshotPacket` (Fix A1.3) rather than stale local-only boolean toggles.

---

### 1.3 Section A2 — `ValheimTTT` Live Balance Studio

#### A2.1 — Hot-Reloadable JSON Balance Config (`Config/TttBalanceConfig.cs`)
- **File**: `src/ValheimTTT/Config/TttBalanceConfig.cs` (pure C#, zero game-assembly reflection, `net8.0` test-compatible)
- **Disk Path**: `BepInEx/config/ValheimTTT/WeaponAndGadgetBalance.json`
- **Lifecycle**:
  1. **Auto-generation on boot**: If `WeaponAndGadgetBalance.json` does not exist, write a clean, formatted, human-annotated JSON file containing all current defaults (schema version `1`, `_comment` header keys documenting units and ranges) so server owners can edit any value immediately.
  2. **Hot Reload (`FileSystemWatcher`)**: Watch `BepInEx/config/ValheimTTT/` for `Changed`/`Created`/`Renamed` events on `WeaponAndGadgetBalance.json` with a `350ms` debounce timer (handling editors that do atomic save-and-rename). Reload on the main Unity thread via a thread-safe dirty flag checked in `Plugin.Update()`, re-apply overrides to `WeaponStatRegistry` + `VikingArsenalFactory` item caches, and if `ZNet.instance.IsServer()`, immediately broadcast the compressed balance payload to all connected peers via `TTT_BalanceSync`.
  3. **Validation & Clamping**: Every loaded float/int is finite-checked and clamped to safe non-NaN/non-negative bounds so a typo in JSON logs a clear warning and falls back to the field default without crashing the server.
  4. **Network Sync (`TTT_BalanceSync`)**:
     - Register `TttRpcNames.BalanceSync = "TTT_BalanceSync"` in `TttModels.cs` and `UnicastRpcBus.cs`.
     - Compress the canonical UTF-8 JSON bytes with `System.IO.Compression.DeflateStream` (or `GZipStream`), send via `ZPackage` (`version`, `uncompressedLen`, `byte[]`) to joining peers on `HandlePeerJoined` and to all peers on live reload / `/ttt profile load` / `/ttt profile reset`.
     - Clients apply the received `TttBalanceConfig` in memory (never overwriting the client's local disk file) and refresh local `WeaponStatRegistry` + HUD/BuyMenu descriptions.

- **Exact Schema Coverage**:
  1. **`Weapons` dictionary (all 31 `WeaponStatProfile` entries keyed by `PrefabId`)**, each supporting optional partial overrides:
     - `Blunt`, `Slash`, `Pierce`, `Fire`
     - `ReloadTimeOverride`
     - `ProjectileVel`, `ProjectileAccuracy`, `ProjectilesCount`
     - `MovementModifier`
     - `MaxStack`
     - `ServerMaxRangeMeters`
     - `FloorSpawnStackCount`
  2. **`GadgetsAndModes` object**:
     - Mead: `MeadHealHp` (`35f`), `MeadDelaySec` (`3.5f`), `MeadPoisonDps` (`10.5f`), `MeadPoisonDurationSec` (`10f`)
     - Odin's Raven Horn: `RavenFlightSec` (`12f`), `RavenCooldownSec` (`35f`), `RavenUses` (`2`), `RavenTetherRadius` (`65f`)
     - Hugin's Ward Stone: `WardRadiusMeters` (`14f`), `WardCooldownSec` (`10f`)
     - C4 Rune Charge: `C4BlastRadius` (`12f`), `C4BaseDamage` (`140f`)
     - Medium Role: `MediumEchoRange` (`22f`), `MediumEchoInterval` (`10f`), `MediumWitnessRadius` (`18f`)
     - Cinder Storm Mutator: `CinderStormInterval` (`45f`), `CinderStormDuration` (`14f`), `CinderStormDps` (`8f`)
     - Draugr Valkyrie Pact Mutator: `DraugrRiseDelaySec` (`45f`), `DraugrMaxThralls` (`4`)
     - Jackal Role: `JackalKillsPerCredit` (`1`), `JackalAllowedShopItemIds` (`string[]`)

#### A2.2 — Named Profile Manager (`Config/TttProfileManager.cs`)
- **File**: `src/ValheimTTT/Config/TttProfileManager.cs` (pure C#, testable in `net8.0`)
- **Disk Directory**: `BepInEx/config/ValheimTTT/Profiles/<sanitized_name>.json`
- **Profile Payload**: Captures both:
  1. `Rules` snapshot: all `TttConfig` gameplay rules (timers, ratios, multipliers, armor, credits, corpse confirm mode, role toggles, mutator flags, voice/HUD settings, arena/mode preferences).
  2. `Balance`: full `TttBalanceConfig` snapshot (`Weapons` + `GadgetsAndModes`).
- **Admin Commands** (`Server/TttAdminCommands.cs` + `Plugin.cs` console autocomplete):
  - `/ttt profile save <name>` — sanitizes `<name>` (`[a-zA-Z0-9_-]{1,32}`), writes `<name>.json`, replies with confirmation.
  - `/ttt profile load <name>` — loads `<name>.json`, applies `Rules` to `TttConfig` & `RoundStateMachine`, applies `Balance` to `TttBalanceConfig` (writing active `WeaponAndGadgetBalance.json` or updating active memory + syncing), broadcasts both `TTT_ConfigSync` and `TTT_BalanceSync`.
  - `/ttt profile list` — enumerates all `.json` profiles in `Profiles/`.
  - `/ttt profile reset` — restores default `TttBalanceConfig` and standard rule preset, writes clean defaults, broadcasts sync.

#### A2.3 — `[F6]` Host Menu Studio Overhaul (`UI/TttHostMenuModal.cs`)
- Upgrade `[F6]` Host Menu into a full live control center using `[-]` / `[+]` stepper buttons (never forward-only wrap clicking) wired through `TTT_AdminCommand`:
  - **Timers & Flow**: `PrepSeconds` (`[-5s]`/`[+5s]`), `RoundSeconds` (`[-30s]`/`[+30s]`), `HasteEnabled` toggle.
  - **Roles & Economy**: `TraitorRatio` (`[-0.05]`/`[+0.05]`), starting credits for Traitors / Detectives / Jackals (`[-1]`/`[+1]`), all 7 special role toggles.
  - **Combat Tuning**: `WeaponDamageMultiplier` (`[-0.1]`/`[+0.1]`), `HeadshotMultiplier` (`[-0.1]`/`[+0.1]`), `BodyArmorValue` (`[-5]`/`[+5]`).
  - **Rules & Voice**: `CorpseConfirmMode` (`[-]`/`[+]` across modes), `PostRoundPvpEnabled`, `PrepAllTalkEnabled`, `SpectatorsSeeAllRoles`.
  - **Multi-Flag Mutator Toggles**: Individual checkbox/toggle buttons for each `TttMutator` bitflag (allowing combinations like `CinderStorm | DraugrValkyriePact` plus a quick `Clear All` button).
  - **Custom Arena Discovery**: Populate the Arena picker from both embedded default arenas and custom `.blueprint` files discovered in `BepInEx/config/ValheimTTT/Arenas/` (via `BlueprintArenaLoader.ListAvailableArenas()`).
  - **Profile Save/Load Controls**: Compact Profile bar with `<ProfileName>` input field, `[Save Profile]`, cycle/list of discovered profiles, `[Load]`, and `[Reset Defaults]`.

---

### 1.4 Milestone 1A Parallel Subagent Wave (`TTT1A-1` .. `TTT1A-5`)

Strict non-overlapping file ownership prevents merge conflicts across all 5 parallel workers:

| Worker | Role | Exclusive Owned Files (Create / Edit) | Key Deliverables |
|---|---|---|---|
| **TTT1A-1** | Balance & Profile Core | `Config/TttBalanceConfig.cs` *(new)*, `Config/TttProfileManager.cs` *(new)*, `Core/WeaponStatRegistry.cs`, `Config/TttConfig.cs`, `Core/TttPresetCatalog.cs` | JSON balance schema + auto-gen + `FileSystemWatcher` + Deflate codec; Profile Manager; dynamic `ComputeMaxAllowedMelee/Ranged/HarpoonDamage` & `ServerMaxRangeMeters`; bind `HealingStationTickHp`, `NameplateMaxDistance`, `NameplateMinAimDot`; full 7-role + sabotage + feast `DetectPresetLabel`. |
| **TTT1A-2** | Firewall, RPC Bus & Combat/Gadgets | `Network/HandleRoutedRpcFirewall.cs`, `Network/UnicastRpcBus.cs`, `Core/TttModels.cs`, `Combat/ShopTransactionService.cs`, `Combat/VikingArsenalFactory.cs`, `Death/TttCorpseComponent.cs` | `RecordDamage` call in `ProcessDamageRpc`; dynamic anti-cheat damage ceilings; `TTT_BalanceSync` RPC + `TttConfigSnapshotPacket` fields + `PoisonedByMeadBrewerName` + `PluginVersion = "3.4.0"`; shatterable `Interactable` `TttWardStoneBehaviour`; server-validated Raven audio; `FormatRoleBadge` for Swapper/Deputy/Jackal/Medium; live weapon profile re-application in `VikingArsenalFactory`. |
| **TTT1A-3** | Round FSM, Bots, Traps & Admin | `Server/RoundStateMachine.cs`, `Server/TttBotManager.cs`, `Server/TrapAndTesterController.cs`, `Server/TttAdminCommands.cs`, `Plugin.cs`, `Arena/BlueprintArenaLoader.cs` | Complete `BuildCurrentConfigSnapshot()` + `ApplyPresetToSettings()`; 2.6m + raycast `IsPositionUnderActiveArenaRoof` excluding `iron_grate`/`trapdoor*`; Draugr Thrall filtering + bot hostility + mid-round despawn; Phantom haunt clear on corpse burn/consume/destroy; 10.5×10s Venom Mead + deduped cure chat + Swapper poison clear + brewer name cache; `TTT_BotHit` range/ranged/dynamic clamp; `/ttt profile` commands + main-thread hot-reload pump in `Plugin.Update()`; custom `.blueprint` arena discovery helper. |
| **TTT1A-4** | HUD, `[F6]` Menu & Camera Input | `UI/TttHostMenuModal.cs`, `UI/TttHudOverlay.cs`, `Spectator/SpectatorDronePatches.cs` | `[F6]` `[-]`/`[+]` steppers, multi-flag mutator toggles, custom `.blueprint` arena list, Profile Save/Load UI, synced `_roundPaused`; `[F1]` Role Guide fixes; Ward Ping HUD reason + >36m 2D chime; `TraitorRadioPttKeyLabel` `"Y"` fallback; `IsUiBlockingCameraInput` modal guards + Raven cancel server RPC on manual Esc/RMB exit. |
| **TTT1A-5** | Packaging & Unit Test Suite | `tests/ValheimTTT.Tests/ExpansionsV34Tests.cs` *(new)*, `tests/ValheimTTT.Tests/HookCheckTests.cs`, `ValheimTTT.csproj`, `packaging/manifest.json`, `packaging/thunderstore.toml` | Version bump to `3.4.0`; comprehensive xUnit coverage for all 10 A1 fixes + JSON balance load/clamp/Deflate round-trip + dynamic Harpoon `CompetitiveHardcore`/`Chaos` headroom + profile save/load/reset + roof grid/grate/trapdoor cases + Draugr filtering + Phantom haunt clearing + Swapper poison clearing. |

> **Coordinator Integration Notes for Wave 1A**:
> - Before launching `TTT1A-1..5`, agree on exact public method signatures across boundaries:
>   - `TttBalanceConfig.Current`, `TttBalanceConfig.ApplyToRegistry()`, `TttBalanceConfig.ToCompressedBytes()` / `ApplyCompressedBytes(byte[])`, `TttBalanceConfig.PollPendingReload()`
>   - `WeaponStatRegistry.ComputeMaxAllowedMeleeDamage(...)`, `ComputeMaxAllowedRangedDamage(...)`, `ComputeMaxAllowedHarpoonDamage(...)`, `GetServerMaxRangeForWeapon(string)`, `IsRangedCapableWeapon(string)`
>   - `TttRpcNames.BalanceSync = "TTT_BalanceSync"`
>   - `TttAdminCommands` command routes for `/ttt profile save|load|list|reset` and new `[F6]` stepper keys.

---

### 1.5 Milestone 1A Verification & Release Gate

Run from `/Users/nharder/Desktop/Games/valheim-mods`:

```bash
# 1. Release build
dotnet build valheim-ttt/src/ValheimTTT/ValheimTTT.csproj -c Release

# 2. Full xUnit + Mono.Cecil static Harmony & assembly_* CIL audit
dotnet test valheim-ttt/tests/ValheimTTT.Tests/ValheimTTT.Tests.csproj -c Release

# 3. Zero-leak ZDO audit (confirm no role/secret keys written via zdo.Set)
grep -rn "zdo\.Set(" valheim-ttt/src/ValheimTTT/

# 4. Thunderstore package & version verification
./scripts/party-mods.sh package --mod ttt

# 5. Coexistence check (if applicable across workspace)
python3 ./scripts/verify-coexistence.py
```

Release completion steps (Coordinator, only after all gates pass green):
1. Commit Milestone 1A changes cleanly in `valheim-ttt`.
2. Tag `v3.4.0` (`git tag -a v3.4.0 -m "ValheimTTT v3.4.0: Hardening + Live Balance Studio"`).
3. Publish GitHub release via `gh release create v3.4.0 <thunderstore-zip> --title "ValheimTTT v3.4.0" --notes-file ...`.

---

## 2. Milestone 1B — `ValheimPropHunt v1.5.0` (Hardening + Live Balance Studio + `MatchMode.GuessWho`)

### 2.1 Version & Protocol Bump Checklist (`1.4.0` → `1.5.0`, Sync Protocol `8` → `9`)

| File | Exact Update |
|---|---|
| `valheim-prop-hunt/src/ValheimPropHunt/Plugin.cs` | `public const string PluginVersion = "1.5.0";` |
| `valheim-prop-hunt/src/ValheimPropHunt/ValheimPropHunt.csproj` | `<Version>1.5.0</Version>` |
| `valheim-prop-hunt/packaging/manifest.json` | `"version_number": "1.5.0"` |
| `valheim-prop-hunt/packaging/thunderstore.toml` | `versionNumber = "1.5.0"` |
| `valheim-prop-hunt/tests/ValheimPropHunt.Tests/ConfigAndInvariantTests.cs` | `const string ExpectedVersion = "1.5.0";` |
| `valheim-prop-hunt/src/ValheimPropHunt/Config/PropHuntConfig.cs` | `public const byte ConfigSyncProtocolVersion = 9;` + strict 1:1 symmetric `WriteSyncedConfig(ZPackage)` / `ApplySyncedConfig(ZPackage)` (syncing new v1.5 keys such as `GuessWhoNpcCount`, `MaxHiderSpeedMultiplier`, `WisplightHuntEnabled`). |

---

### 2.2 Section B1 — Post-v1.4.0 Hardening Fixes (5 Audit Items)

#### Fix B1.1 — Seeker Bonemass Surge Broadcast, Audio/VFX on Listen-Host & Unified `[U]` Input
- **Files**: `src/ValheimPropHunt/Match/MatchStateMachine.cs`, `src/ValheimPropHunt/UI/PropHuntHud.cs`, `src/ValheimPropHunt/Disguise/HiderAbilityController.cs`
- **Root Cause**: Seeker Bonemass activation lacked the `"BONEMASS'S RESOLVE"` broadcast/callout, skipped `sfx_power_bonemass` / `vfx_GP_Bonemass` on the listen-host path, checked mismatched charge thresholds (`99.5f` in HUD vs `99.9f` in controller), and double-polled the `[U]` key in two places.
- **Implementation**:
  1. Unify Forsaken Power ready threshold to a single constant `ForsakenReadyThreshold = 99.5f` referenced by `PropHuntHud.cs`, `HiderAbilityController.cs`, and `MatchStateMachine.cs`.
  2. Consolidate `[U]` Forsaken activation polling into a single authoritative input handler (removing duplicate `[U]` key polling between `HiderAbilityController` and `MatchStateMachine`/`PropHuntHud`).
  3. On validated Seeker Bonemass Surge activation in `MatchStateMachine`:
     - Broadcast `"BONEMASS'S RESOLVE"` banner/callout to all players.
     - Trigger `sfx_power_bonemass` and `vfx_GP_Bonemass` through the shared client visual/audio handler so both remote clients AND the listen-host (`ZNet.instance.IsServer() && !GUIManager.IsHeadless()`) see and hear the surge.

#### Fix B1.2 — Role-Transition Buff Resets, Authoritative Seeker Charge, Speed Cap & Bonemass Whiff Display
- **Files**: `src/ValheimPropHunt/Match/MatchStateMachine.cs`, `src/ValheimPropHunt/Combat/ForcedPvpPatches.cs`, `src/ValheimPropHunt/Match/StatNormalizationPatches.cs`, `src/ValheimPropHunt/Combat/SwingWrongHitDebouncer.cs`
- **Root Cause**: Role flips in `TagSwap`, `Infected`, and `FreezeTag` carried stale Forsaken/Mead timers; Seeker `+40%` Forsaken hit-charge could misfire on Hider prop-HP drops instead of verified Seeker attacker hits; stacked Hider speed buffs had no upper ceiling; `SwingWrongHitDebouncer` displayed unscaled whiff penalty text while Bonemass Resolve reduced actual self-damage.
- **Implementation**:
  1. In `MatchStateMachine` (whenever local or peer role changes during `TagSwap`, `Infected`, or `FreezeTag` transitions): reset `PropHuntState.LocalForsakenCharge = 0f`, `PropHuntState.LocalForsakenActiveRemaining = 0f`, and `PropHuntState.LocalMeadBuffRemaining = 0f` (and clear server-side active buff records for that peer).
  2. Award Seeker `+40%` (or `PropHuntBalanceConfig.Current.ForsakenHitChargeGain`) Forsaken charge strictly inside `ForcedPvpPatches` after verifying the attacker is an active Seeker and the hit target is a valid enemy Hider (never trigger from generic Hider prop-HP decrease observers).
  3. In `StatNormalizationPatches.cs`: enforce `MaxHiderSpeedMultiplier` (default `1.55f`, configurable via `PropHuntConfig` & `PropHuntBalanceConfig`) capping combined base + Eikthyr + Mead + small-prop Hider speed multipliers.
  4. In `SwingWrongHitDebouncer.cs`: multiply the displayed whiff penalty HP readout by `ForcedPvpPatches.GetWhiffPenaltyMultiplier()` so active Bonemass Resolve shows the exact reduced penalty.

#### Fix B1.3 — AI Bot Config Parity, Anti-Camp Taunts, Storm Relocation, Frost/Harpoon Hits & Bot Spectating
- **Files**: `src/ValheimPropHunt/Match/PropHuntBotController.cs`, `src/ValheimPropHunt/Match/MatchStateMachine.cs`, `src/ValheimPropHunt/Combat/ForcedPvpPatches.cs`, `src/ValheimPropHunt/Combat/SpectatorDeathPatches.cs`
- **Implementation**:
  1. **Seeker Bots**: Wire melee attack damage to `PropHuntConfig.EffectiveSeekerMeleeDamage` (scaled by `SeekerWeaponCatalog` & `PropHuntBalanceConfig`), and invoke `PropHuntBotController.NotifyBotOfTaunt(hiderPos)` whenever Munin's anti-camp raven visits a stationary Hider.
  2. **Hider Bots**:
     - Initialize HP using `PropHuntConfig.EffectiveSmallPropHp` / `EffectiveMediumPropHp` / `EffectiveLargePropHp` according to disguised prop tier, and sample disguises exclusively from `PropWhitelist.Entries`.
     - When `Odin's Storm` (`StormRoyale` / shrinking zone) approaches a settled Hider Bot, proactively unlock and relocate inward toward the safe zone center **even while `bot.SmokeFleeCooldown > 0f`** (decoupling storm escape from seeker smoke-flee cooldown).
  3. **Frost Tag Bow & Harpoon Tether vs AI Hider Bots**: Allow Frost Tag Bow hits to freeze/tag AI Hider Bots and Harpoon Tether hits to pull/tag AI Hider Bots inside `ForcedPvpPatches` / `PropHuntBotController`.
  4. **Spectator Camera Fallback**: In `SpectatorDeathPatches.cs`, allow `[LMB]`/`[RMB]` spectator target cycling to include alive AI bots whenever 0 human targets remain (preventing stuck/blank spectator cameras in solo-practice or late-round bot matches).

#### Fix B1.4 — `PreHide` Ability Lock, Bifrost Portal Warp Offset & Server-Authoritative Portal/Mead Validation
- **Files**: `src/ValheimPropHunt/Disguise/HiderAbilityController.cs`, `src/ValheimPropHunt/Match/MatchStateMachine.cs`
- **Implementation**:
  1. In `HiderAbilityController.cs`: lock Decoy `[X]` and Smoke `[C]` activation during `MatchPhase.PreHide` (showing a subtle `"Available when hunt begins"` hint instead of consuming charges before `ActiveHunt`).
  2. In `MatchStateMachine.cs` (Bifrost Portal warp): offset destination arrival `2.2f` meters horizontally along the exit portal's forward direction from the portal center (clamped inside arena bounds) so `[F]`-locked props do not immediately re-trigger the exit portal collider.
  3. Server-validate both Bifrost Portal use and Fermenter Mead interaction:
     - Verify peer is alive, holds an eligible combatant role, is **not** petrified/frozen (`FreezeTag`), is within interaction distance (`<= 4.5m`) of the server's authoritative portal/fermenter position, and respects cooldown (`PortalCooldownSec` / `MeadCooldownSec`).
     - On valid Fermenter Mead sip, broadcast a shared 3D mead sip sound (`sfx_consume_mead` / audio event at the fermenter position) to nearby players.

#### Fix B1.5 — CLI Help, Console Autocomplete & `/ph audit` Prefab Catalog Parity
- **Files**: `src/ValheimPropHunt/Plugin.cs`, `src/ValheimPropHunt/Arena/SkyArenaManager.cs`, `src/ValheimPropHunt/Config/PropCatalog.cs`
- **Implementation**:
  1. Update `/ph mode` and `/ph set` help strings and Jotunn `ConsoleCommand` autocomplete suggestions in `Plugin.cs` to include all v1.3–v1.5 modes (`standard`, `infected`, `proproulette`, `doppelganger`, `tagswap`, `freezetag`, `hunterrevenge`, `stormroyale`, `wisphunt`, `guesswho`), all new `/ph set` keys (`maxhiderspeedmultiplier`, `guesswhonpccount`, `wisplighthuntenabled`, etc.), and `/ph profile <save|load|list|reset>`.
  2. Update `SkyArenaManager.cs` `/ph audit` prefab verification list to include all v1.3–v1.5 prefabs (Bifrost portals, Fermenter mead kegs, Munin/Hugin raven VFX/SFX, Bonemass/Eikthyr VFX/SFX, Frost Bow/Harpoon prefabs, and Guess Who Dvergr/Villager NPC visual prefabs + Rune-Touch task shrines).

---

### 2.3 Section B2 — `ValheimPropHunt` Live Balance Studio

#### B2.1 — Hot-Reloadable JSON Balance Config (`Config/PropHuntBalanceConfig.cs`)
- **File**: `src/ValheimPropHunt/Config/PropHuntBalanceConfig.cs` (pure C#, linked into `ValheimPropHunt.Tests.csproj` under `UNIT_TESTS` for full xUnit coverage)
- **Disk Path**: `BepInEx/config/ValheimPropHunt/GameplayBalance.json`
- **Lifecycle**:
  1. Auto-generate commented default `GameplayBalance.json` on startup if absent.
  2. `FileSystemWatcher` with `350ms` debounce -> main-thread reload in `Plugin.Update()` -> live server broadcast via new RPC **`PH_BalanceSync`** (`DeflateStream`-compressed UTF-8 JSON inside `ZPackage`) on reload, peer join, and `/ph profile load|reset`.
  3. Strict finite/range clamping on every numeric parameter so invalid JSON edits fall back safely with a clear log warning.

- **Exact Schema Coverage**:
  - **Seeker Tackle**: `TackleDashSpeed`, `TackleDashDurationSec`, `TackleHitRadiusMeters`, `TackleSlowMultiplier`, `TackleSlowDurationSec`, `TacklePushForce`, `TackleCooldownSec`
  - **Munin Anti-Camp**: `MuninCampRadiusMeters`, `MuninCampThresholdSec`, `MuninVisitDurationSec`, `MuninRevealBonusScore`
  - **Hugin Hint**: `HuginCooldownSec`
  - **Forsaken Powers**: `ForsakenPassiveChargePerSec`, `ForsakenTauntChargeGain`, `ForsakenHitChargeGain`, `EikthyrSpeedMultiplier`, `EikthyrDurationSec`, `BonemassWhiffMultiplier`, `BonemassDurationSec`, `ForsakenReadyThreshold` (`99.5f`)
  - **Arena Interactables (Portals & Mead)**: `PortalCooldownSec`, `PortalArrivalOffsetMeters` (`2.2f`), `MeadCooldownSec`, `MeadBuffDurationSec`, `MeadHiderSpeedMultiplier`, `MeadSeekerSpeedMultiplier`, `MeadHealAmount`
  - **Freeze Tag**: `FreezeTagThawRadiusMeters`, `FreezeTagThawDurationSec`
  - **Movement Guardrail**: `MaxHiderSpeedMultiplier` (`1.55f`)
  - **AI Bots**: `BotSeekerSpeedMultiplier`, `BotSeekerVisionRangeMeters`, `BotSeekerSwingCooldownSec`, `BotHiderSpeedMultiplier`, `BotHiderSmokeFleeCooldownSec`, `BotHiderRelocateIntervalSec`
  - **Scoring**: `SurvivalScorePerTick`, `SurvivalScoreMultiplier`, `GuessWhoTaskScoreBonus` (`30`)
  - **Guess Who Tuning**: `GuessWhoDefaultNpcCount` (`30`), `GuessWhoBodySwapRangeMeters` (`5f`), `GuessWhoBodySwapCooldownSec` (`4f`), `GuessWhoInnocentWhiffMultiplier` (`1.5f`), `GuessWhoScatterRadiusMeters` (`10f`), `GuessWhoScatterDurationSec` (`3.5f`), `GuessWhoTaskCount` (`3`)

#### B2.2 — Named Profile Manager (`Config/PropHuntProfileManager.cs`)
- **File**: `src/ValheimPropHunt/Config/PropHuntProfileManager.cs` (pure C#, linked into `ValheimPropHunt.Tests.csproj`)
- **Disk Directory**: `BepInEx/config/ValheimPropHunt/Profiles/<sanitized_name>.json`
- **Commands** (`Plugin.cs` + `MatchStateMachine.cs` `PH_AdminCommand`):
  - `/ph profile save <name>`
  - `/ph profile load <name>` (applies `.cfg` rules + `GameplayBalance.json` overrides and broadcasts both `PH_ConfigSync` v9 and `PH_BalanceSync`)
  - `/ph profile list`
  - `/ph profile reset`

#### B2.3 — `[F4]` Menu Panel Stepper & Studio Overhaul (`UI/PropHuntMenuPanel.cs`)
- Replace forward-only wrap-around cycling buttons with paired `[-]` / `[+]` stepper buttons across all numeric & enum rows.
- Add missing controls:
  - **`WisplightHuntEnabled`** overlay toggle (can be enabled on top of any mode or toggled directly).
  - **Missing Timer, HP, Damage & Mutator Sub-Parameters**: `PreHideSeconds`, `HuntSeconds`, `SmallPropHp`, `MediumPropHp`, `LargePropHp`, `SeekerMeleeDamage`, `WrongHitPenaltyHp`, `MaxHiderSpeedMultiplier`, `GuessWhoNpcCount`, plus mutator toggles (Portals, Fermenter Mead, Forsaken Powers, Munin Anti-Camp, Storm speed).
  - **Raise `SeekerCountPresets` & `BotSeekerCountPresets` cap to `6`**: `{ 0, 1, 2, 3, 4, 5, 6 }`.
  - **`MatchMode.GuessWho`** selectable in the `[F4]` Game Mode stepper (`[-] Guess Who [+]`).
  - **Profile Save/Load Controls**: Profile name input, `[Save]`, profile selector `[-]`/`[+]`, `[Load]`, and `[Reset]`.

---

### 2.4 Section B3 — 12th Mode: `MatchMode.GuessWho = 11` ("Dvergr & Villager Guess Who")

#### B3.1 — Mode Registration & Session Rules
- **Files**: `src/ValheimPropHunt/Core/MatchEnums.cs`, `src/ValheimPropHunt/Config/PropCatalog.cs`, `src/ValheimPropHunt/Match/MatchSessionEngine.cs`
- **Enum & Display**:
  - Add `GuessWho = 11` to `MatchMode`.
  - `ToDisplayName()` returns `"Guess Who"`.
  - `IsCompetitive()` returns `true` (`!mode.IsPractice()`).
  - `PropCatalog.TryParseCompetitiveMode` accepts `"guesswho"`, `"guess_who"`, `"guess-who"`, `"11"`, `"villager"`.
- **Match Rules**:
  - Hiders do **not** transform into furniture props; instead they spawn disguised as identical Viking Villager / Dvergr humanoid NPCs matching the crowd roster (appearance variant ID + walk speed cap matching NPC locomotion speed, with optional `[F]` idle-mimic freeze that locks posture & plays subtle idle emotes like head-turn/look-around).
  - Seekers hunt with normal Seeker weapons but must read behavior, posture, and task interference to distinguish real Hiders from `24–36` AI crowd NPCs.

#### B3.2 — Zero-ZDO Crowd Simulation & Visual Controller (`Match/GuessWhoNpcController.cs` + Pure-C# `Match/GuessWhoSimulation.cs`)
- **Architecture Split (for 100% `net8.0` xUnit testability)**:
  - **`Match/GuessWhoSimulation.cs`** *(pure C#, linked into `ValheimPropHunt.Tests.csproj`)*:
    - Manages `24–36` (`PropHuntConfig.EffectiveGuessWhoNpcCount`, clamped `24..36`, default `30`) deterministic NPC crowd entities:
      - Waypoint navigation across open arena floor nodes (generated from active arena spawn/floor footprint avoiding walls/hazards).
      - State machine per NPC: `Walking` → `PausingAtPoi` (tables, braziers, market stalls, 2–6s) → `IdleEmote` (wave, nod, cheer, inspect) → `Turning` → `StartledScatter` (burst sprint away from a Seeker false-swing impact within `10m` for `3.5s`).
      - Body-swap solver (`TryBodySwap(hiderPeerId, hiderPos, out npcId, out oldNpcPos, out newVariantId, out cooldownRemaining)`): validates `<= 5.0m` range and `4.0s` per-Hider cooldown, atomically swaps Hider appearance variant & position with the target NPC (the NPC inherits the Hider's prior appearance & continues walking naturally from the Hider's old spot!).
      - Covert Rune-Touch Village Tasks: assigns `3` glowing Rune-Touch shrines/waypoints per Hider (distinct floor POIs across the arena). Completing a task via proximity/interact (`[E]` hold `1.5s` or touch) awards **`+30` score** (`GuessWhoTaskScoreBonus`) + **`+1 Smoke Puff` charge** (`HiderAbilityController`), marks the shrine completed for that Hider, and updates HUD progress (`Tasks: 1/3`).
      - Innocent NPC hit evaluation (`EvaluateSeekerNpcHit`): triggers **`1.5x` `WrongHitPenaltyHp`** whiff self-damage (still modulated by active Bonemass Resolve multiplier) and triggers `TriggerScatter(impactPos, radius=10f, duration=3.5f)` on nearby NPCs.
  - **`Match/GuessWhoNpcController.cs`** *(Unity MonoBehaviour / Network Controller)*:
    - **Zero-ZDO Client Visuals**: Spawns local visual clones of Dvergr / Villager humanoid prefabs (e.g., `Dverger`, `DvergerMage`, or stylized Player/Villager rigs stripped of `ZNetView`, `MonsterAI`, `BaseAI`, `CharacterDrop`, `Humanoid` AI brain) strictly inside:
      ```csharp
      bool prevForceDisable = ZNetView.m_forceDisableInit;
      ZNetView.m_forceDisableInit = true;
      try { clone = UnityEngine.Object.Instantiate(prefab, pos, rot); }
      finally { ZNetView.m_forceDisableInit = prevForceDisable; }
      ```
      Strip/disable networking & AI components immediately so zero ZDOs are ever created or persisted in the world save.
    - **10 Hz Zero-Allocation Server Sync**:
      - Server ticks `GuessWhoSimulation` and broadcasts compact NPC snapshots at **10 Hz** (`0.10s` interval) over `PH_ModeEvent` (new Guess Who opcodes) using a **pre-allocated reusable `ZPackage` buffer** (`_reusableNpcSyncPkg.Clear()`) — packing `byte npcCount`, per-NPC `byte id`, `byte variantId`, `short qx, qy, qz` (quantized arena-relative position), `byte yawByte`, `byte animState` (`Walk/Idle/Emote/Scatter`).
      - Clients smoothly interpolate NPC positions/rotations and drive Animator speed/emote triggers.
    - **Client Controls & Visuals**:
      - Hiders in `MatchMode.GuessWho`:
        - Render with matching NPC visual variant (`DisguiseVisualController` humanoid disguise hook) and walk speed capped to NPC patrol speed.
        - Press **`[F]`** to toggle idle-mimic freeze (locks movement and blends into natural standing/idle posture).
        - Press **`[G]`** within `5m` of any crowd NPC (`4s` cooldown) to send `GuessWhoBodySwap` request to server; server validates, teleports/swaps Hider and NPC positions + variant IDs, and plays a subtle local swap confirm without alerting Seekers!
        - See 3 glowing covert **Rune-Touch** objective markers (visible only to Hiders, invisible to Seekers) and interact to earn `+30` score + `+1 Smoke Puff`.
      - Seekers in `MatchMode.GuessWho`:
        - Client hit/swing raycast or `ForcedPvpPatches` detects hits against innocent NPC colliders (`GuessWhoNpcHitbox`), sends `GuessWhoNpcHit` event to server -> server applies `1.5x` `WrongHitPenaltyHp` whiff self-damage (`ForcedPvpPatches.GetWhiffPenaltyMultiplier()` applied), sends feedback toast (`"Innocent Villager! -XX HP"`), and broadcasts scatter impulse to nearby NPCs.

---

### 2.5 Milestone 1B Parallel Subagent Wave (`PH1B-1` .. `PH1B-5`)

Strict non-overlapping file ownership across all 5 parallel workers:

| Worker | Role | Exclusive Owned Files (Create / Edit) | Key Deliverables |
|---|---|---|---|
| **PH1B-1** | Balance, Profiles, Enums & Config v9 | `Config/PropHuntBalanceConfig.cs` *(new)*, `Config/PropHuntProfileManager.cs` *(new)*, `Core/MatchEnums.cs`, `Config/PropCatalog.cs`, `Config/PropHuntConfig.cs`, `Core/PropHuntState.cs` | `MatchMode.GuessWho = 11` (`"Guess Who"`, competitive); `ConfigSyncProtocolVersion = 9` with strict symmetric `WriteSyncedConfig`/`ApplySyncedConfig` (`GuessWhoNpcCount`, `MaxHiderSpeedMultiplier`, `WisplightHuntEnabled`); `PropHuntBalanceConfig` JSON auto-gen + `FileSystemWatcher` + Deflate codec; `PropHuntProfileManager`; `ForsakenReadyThreshold = 99.5f` shared constant. |
| **PH1B-2** | Guess Who Simulation & Controller | `Match/GuessWhoSimulation.cs` *(new, pure C#)*, `Match/GuessWhoNpcController.cs` *(new)*, `Disguise/DisguiseVisualController.cs`, `Disguise/HiderAbilityController.cs` | Complete 24–36 NPC patrol/pause/turn/emote/scatter sim; `[G]` 5m/4s body-swap; 3 covert Rune-Touch tasks (`+30` score + `+1 Smoke Puff`); zero-ZDO `m_forceDisableInit` visual clones + 10 Hz reusable `ZPackage` sync; Hider humanoid NPC disguise + `[F]` idle-mimic freeze; lock Decoy `[X]` & Smoke `[C]` during `PreHide`; unify Forsaken `[U]` threshold to `99.5f` & eliminate duplicate `[U]` polling. |
| **PH1B-3** | Match FSM, Combat, Bots & Arena | `Match/MatchStateMachine.cs`, `Match/MatchSessionEngine.cs`, `Match/PropHuntBotController.cs`, `Match/StatNormalizationPatches.cs`, `Combat/ForcedPvpPatches.cs`, `Combat/SwingWrongHitDebouncer.cs`, `Combat/SpectatorDeathPatches.cs`, `Arena/SkyArenaManager.cs` | Seeker Bonemass `"BONEMASS'S RESOLVE"` broadcast + listen-host SFX/VFX; role-transition Forsaken/Mead resets (`TagSwap`/`Infected`/`FreezeTag`); authoritative Seeker `+40%` hit-charge in `ForcedPvpPatches`; `MaxHiderSpeedMultiplier` cap; Bonemass whiff penalty display in `SwingWrongHitDebouncer`; Bot melee dmg, Munin `NotifyBotOfTaunt`, prop HP/whitelist parity, storm relocation during `SmokeFleeCooldown`, Frost/Harpoon vs Hider bots, Spectator bot fallback; Bifrost `2.2m` offset + server-validated portal/mead + 3D sip audio; `PH_BalanceSync` RPC + Guess Who `PH_ModeEvent` routing + `/ph profile` server handler; `/ph audit` prefab list update. |
| **PH1B-4** | `[F4]` Menu, HUD & CLI/Plugin | `UI/PropHuntMenuPanel.cs`, `UI/PropHuntHud.cs`, `Plugin.cs` | `[F4]` `[-]`/`[+]` steppers, `WisplightHuntEnabled` toggle, missing timer/HP/damage/mutator sub-parameters, `SeekerCountPresets` cap `6`, Guess Who mode row, Profile Save/Load bar; HUD Guess Who task progress (`Tasks: X/3`), `[G]` Body-Swap cooldown indicator, unified `99.5f` Forsaken bar; `Plugin.cs` `PluginVersion = "1.5.0"`, main-thread `PropHuntBalanceConfig.PollPendingReload()`, `/ph mode`, `/ph set`, `/ph profile` CLI + autocomplete. |
| **PH1B-5** | Packaging & Unit Test Suite | `tests/ValheimPropHunt.Tests/ValheimPropHunt.Tests.csproj`, `tests/ValheimPropHunt.Tests/ExpansionsV15Tests.cs` *(new)*, `tests/ValheimPropHunt.Tests/ConfigAndInvariantTests.cs`, `tests/ValheimPropHunt.Tests/ConfigPresetsAndModesEnumTests.cs`, `ValheimPropHunt.csproj`, `packaging/manifest.json`, `packaging/thunderstore.toml` | Link `PropHuntBalanceConfig.cs`, `PropHuntProfileManager.cs`, and `GuessWhoSimulation.cs` into `ValheimPropHunt.Tests.csproj`; version bump `1.5.0`; symmetric `WriteSyncedConfig`/`ApplySyncedConfig` v9 Cecil/invariant audit; zero-ZDO `Instantiate` guard Cecil audit covering `GuessWhoNpcController.cs`; full xUnit coverage for all B1 fixes, Balance JSON/Deflate/Profile manager, and Guess Who patrol/body-swap/Rune-Touch/1.5x innocent whiff/scatter. |

> **Coordinator Integration Notes for Wave 1B**:
> - Shared contracts to lock before dispatching `PH1B-1..5`:
>   - `PropHuntState.ForsakenReadyThreshold = 99.5f`
>   - `PropHuntBalanceConfig.Current`, `ToCompressedBytes()`, `ApplyCompressedBytes(byte[])`, `PollPendingReload()`
>   - `MatchMode.GuessWho = 11` and `PH_ModeEvent` sub-opcodes (`GuessWhoNpcSnapshot`, `GuessWhoBodySwapReq`, `GuessWhoBodySwapAck`, `GuessWhoTaskComplete`, `GuessWhoNpcHit`)
>   - `PH_BalanceSync` RPC registered in `MatchStateMachine.RegisterRpcs()`.

---

### 2.6 Milestone 1B Verification & Release Gate

Run from `/Users/nharder/Desktop/Games/valheim-mods`:

```bash
# 1. Release build
dotnet build valheim-prop-hunt/src/ValheimPropHunt/ValheimPropHunt.csproj -c Release

# 2. Full xUnit + Mono.Cecil static Harmony, symmetric ZPackage v9, & zero-ZDO Instantiate audits
dotnet test valheim-prop-hunt/tests/ValheimPropHunt.Tests/ValheimPropHunt.Tests.csproj -c Release

# 3. Zero-ZDO Instantiate audit sanity check on GuessWhoNpcController
grep -n "Instantiate\|m_forceDisableInit" valheim-prop-hunt/src/ValheimPropHunt/Match/GuessWhoNpcController.cs

# 4. Thunderstore package & version verification
./scripts/party-mods.sh package --mod prophunt

# 5. Cross-mod coexistence verification
python3 ./scripts/verify-coexistence.py
```

Release completion steps (Coordinator, only after all gates pass green):
1. Commit Milestone 1B changes cleanly in `valheim-prop-hunt`.
2. Tag `v1.5.0` (`git tag -a v1.5.0 -m "ValheimPropHunt v1.5.0: Hardening, Live Balance Studio & Guess Who Mode"`).
3. Publish GitHub release via `gh release create v1.5.0 <thunderstore-zip> --title "ValheimPropHunt v1.5.0" --notes-file ...`.

---

## 3. Master Execution Sequence

1. **Execute Milestone 1A (`ValheimTTT v3.4.0`)**:
   - Dispatch `TTT1A-1`..`TTT1A-5` in parallel -> integrate any cross-module glue -> run `dotnet build -c Release` + `dotnet test` + `zdo.Set(` grep -> package with `./scripts/party-mods.sh package --mod ttt` -> tag `v3.4.0` & `gh release create`.
2. **Execute Milestone 1B (`ValheimPropHunt v1.5.0`)**:
   - Dispatch `PH1B-1`..`PH1B-5` in parallel -> integrate any cross-module glue -> run `dotnet build -c Release` + `dotnet test` (including symmetric ZPackage v9 & zero-ZDO `Instantiate` Cecil audits) -> package with `./scripts/party-mods.sh package --mod prophunt` -> tag `v1.5.0` & `gh release create`.
3. **Final Monorepo Coexistence Gate**:
   - Run `python3 ./scripts/verify-coexistence.py` to confirm zero RPC, Harmony, or config collisions between `ValheimTTT v3.4.0` and `ValheimPropHunt v1.5.0`.
