# Plan 06 — Suite-Wide Audio/Music Polish, Custom Level Authoring, Camera/Ghost Polish, Tactical Radar & Authentic Valheim 1.0 Signature Twists

> **Target Releases:** `ValheimPropHunt v1.6.0` · `ValheimTTT v3.5.0` · `ValheimFlood v1.1.0` · `ValheimDeathrun v1.1.0`  
> **Tracks Covered:** **Track 3** (Audio/Music, Custom Level Authoring, Camera/Ghost Polish, `128×128` Tactical Radar) & **Track 4** (Authentic Valheim 1.0 Signature Twists)  
> **Target Runtime:** Valheim 1.0 (`Unity 6000.0.x` Mono, `net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Coexistence Contract:** Preserves the 4-mod invariant from `plans/MASTER_ROADMAP.md` — **30 unique default hotkeys (`0` overlap)**, **4 isolated quadrants (`>= 8,192m` 2D separation)**, strict RPC/ZDO prefixes (`PH_`/`TTT_`/`VF_`/`DR_`, `ph_`/`ttt_`/`vf_`/`dr_`), and single AppDomain mutex `"ValheimPartyMods.ActiveGamemode"`.

---

## Table of Contents

1. [Verified Valheim 1.0 API Surface Matrix](#1-verified-valheim-10-api-surface-matrix)
2. [Part A — Track 3: Audio, MusicMan, Visual Polish, Custom Capture & Tactical Radar](#2-part-a--track-3-audio-musicman-visual-polish-custom-capture--tactical-radar)
   - [A1. Dynamic `MusicMan` Tension Cues & `AudioMan.SetIndoor(true)` (All 4 Mods)](#a1-dynamic-musicman-tension-cues--audiomansetindoortrue-all-4-mods)
   - [A2. `ValheimFlood v1.1.0` 3D Spatial Audio, Sinking Coroutine, Starter Rafts & Podium](#a2-valheimflood-v110-3d-spatial-audio-sinking-coroutine-starter-rafts--podium)
   - [A3. Custom In-Game Level Authoring (`/flood capture` & `/dr capture` with Zero-JSON `sign` Tagging)](#a3-custom-in-game-level-authoring-flood-capture--dr-capture-with-zero-json-sign-tagging)
   - [A4. `ValheimDeathrun v1.1.0` 6-DOF Spectator Camera, 2.5s Slow-Mo Killcam, PB Ghost Wisp & Awards](#a4-valheimdeathrun-v110-6-dof-spectator-camera-25s-slow-mo-killcam-pb-ghost-wisp--awards)
   - [A5. Live `128×128` Tactical Minimap Radar (All 4 Mods)](#a5-live-128x128-tactical-minimap-radar-all-4-mods)
3. [Part B — Track 4: Authentic Valheim 1.0 Signature Twists (100% Toggleable Mutators)](#3-part-b--track-4-authentic-valheim-10-signature-twists-100-toggleable-mutators)
   - [B1. `ValheimFlood v1.1.0` Naval Twists (`FloodBalance.json` + `[F7]`)](#b1-valheimflood-v110-naval-twists-floodbalancejson--f7)
   - [B2. `ValheimDeathrun v1.1.0` Mythic Twists (`DeathrunBalance.json` + `[F8]`)](#b2-valheimdeathrun-v110-mythic-twists-deathrunbalancejson--f8)
   - [B3. `ValheimPropHunt v1.6.0` Twists (`PropHuntBalance.json` + `[F4]`)](#b3-valheimprophunt-v160-twists-prophuntbalancejson--f4)
   - [B4. `ValheimTTT v3.5.0` Twists (`WeaponAndGadgetBalance.json` + `[F6]`)](#b4-valheimttt-v350-twists-weaponandgadgetbalancejson--f6)
4. [Part C — Static `Mono.Cecil` Guardrails, Unit Test Matrix & Parallel Execution Waves](#4-part-c--static-monocecil-guardrails-unit-test-matrix--parallel-execution-waves)

---

## 1. Verified Valheim 1.0 API Surface Matrix

Every engine symbol below was statically verified against `.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll` and `assembly_guiutils.dll` via `Mono.Cecil 0.11.6`. Implementations MUST match these exact signatures.

| Valheim 1.0 Type | Verified Members & Exact Signatures | Engineering Usage & Guardrail |
|---|---|---|
| `MusicMan` | `static MusicMan instance`, `void TriggerMusic(string name)`, `void LocationMusic(string name)`, `void StopMusic()`, `void Reset()`, `void ResetCombatTimer()`, `string GetCurrentMusic()`, `NamedMusic FindMusic(string musicName)` | Dynamic tension cues (`"sailing_ashlands"`, `"combat"`). Always guard `MusicMan.instance != null` and `!GUIManager.IsHeadless()`. |
| `AudioMan` | `static AudioMan instance`, `void SetIndoor(bool indoor)`, `bool m_indoor`, `AudioSource m_windLoopSource`, `void UpdateWindAmbience(float dt)` | Silence `Y = 5600m` sky wind roar inside enclosed arenas. Snapshot prior `m_indoor` and restore cleanly on exit. |
| `Minimap` | `static Minimap instance`, `RawImage m_mapImageSmall`, `Texture2D m_mapTexture`, `void UpdateExplore(float dt, Player player)` | Block `UpdateExplore` via Harmony prefix during active matches; swap `m_mapImageSmall.texture` to a `128×128` `Texture2D` updated at `4 Hz`; restore original texture on exit. |
| `Hoverable` | `string GetHoverText()`, `string GetHoverName()`, **`float GetHoverOffset()`** | **3-method interface in Valheim 1.0** (`GetHoverOffset()` returns `System.Single`, NOT `Vector3`). Mandatory on every custom interactable. |
| `Interactable` | `bool Interact(Humanoid user, bool hold, bool alt)`, `bool UseItem(Humanoid user, ItemDrop.ItemData item)` | Used on Dvergr Recon Bell, Pocket Portals, Flotsam Supply Crates, and Nail-Refuel Shield Generator hooks. |
| `GameCamera` | `static GameCamera instance`, `void UpdateCamera(float dt)` | Patched in `DeathrunSpectatorCameraPatches` for 6-DOF freecam, SmoothDamp orbit, and 2.5s client-side Slow-Mo Killcam. |
| `ZInput` (`assembly_guiutils`) | `static float GetJoyRightStickX()`, `static float GetJoyRightStickY()` | **Parameterless** in Valheim 1.0.14+. Never pass `bool` arguments. |
| `ZNet` | `static ZNet instance`, `bool IsServer()`, `void SetReferencePosition(Vector3 pos)`, `Vector3 GetReferencePosition()` | Server authority check (`IsServer()`, never `IsDedicated()`). Spectator freecam updates `SetReferencePosition` clamped within arena bounds. |
| `ZNetView` / `ZDO` | `static bool ZNetView.m_forceDisableInit`, `bool zdo.Persistent`, `void zdo.SetOwner(long uid)`, `ZDOVars.s_text` (`int`) | Visual-only client clones ALWAYS wrap `Instantiate` under an inactive holder with `try { ZNetView.m_forceDisableInit = true; ... } finally { ZNetView.m_forceDisableInit = false; }`. Ephemeral networked round objects ALWAYS set `zdo.Persistent = false`. |
| `Sign` | `string GetText()`, `void SetText(string text)`, `ZNetView m_nview` (reads `zdo.GetString(ZDOVars.s_text)`) | Zero-JSON `/dr capture` marker parsing reads `ZDOVars.s_text` directly from world `ZDO`s so signs outside instantiated client LOD still parse cleanly. |
| `Leviathan` | `MineRock m_mineRock`, `int m_leaveDelay`, `float m_hitReactionChance`, `bool m_left`, `void Leave()`, `void RPC_Left(long sender)` | Surfacing Chitin Island in `ValheimFlood`; tag `vf_round_piece = true`, `zdo.Persistent = false`, trigger `Leave()` `12s` after first barnacle break or timeout. |
| `GrapplingPoint` | `float m_pullForce`, `float m_maxLength`, `Transform m_attachPoint`, `LineRenderer m_lineRenderer`, `void Activate(Character character)`, `void Deactivate()`, `void Break(bool early)` | Mounted on Drakkar mast crossbeams (`localPos (0, 6.8, 0)`) for `32m` yardarm boarding swings. |
| `Ship` | `GameObject m_mastObject`, `ShipControlls m_shipControlls`, `void UpdateControlls(float dt)`, `void ApplyControlls(Vector3 dir)`, `float GetWindAngleFactor()` | Mast snap VFX spawns at `m_mastObject.transform.position`; Harpoon winching & Maelstrom current apply forces to `Ship.m_body` (`Rigidbody`). |
| `VortexParticles` | `ParticleSystem ps`, `bool effectOn`, `Vector3 centerOffset`, `float pullStrength`, `float vortexStrength`, `bool distanceStrengthFalloff` | Client-side zero-ZDO visual Maelstrom funnel at `_oceanCenter` paired with server-authoritative whirlpool physics in `DrakkarShipEngine`. |
| `EnvMan` | `static EnvMan instance`, `void SetDebugWind(float angle, float intensity)`, `void ResetDebugWind()`, `void SetForceEnvironment(string env)`, `Vector3 GetWindDir()`, `float GetWindIntensity()`, `EnvSetup GetCurrentEnvironment()` | Odin's Wind Squalls (`SetDebugWind` / `ResetDebugWind`), Mistlands Demister fog (`SetForceEnvironment("Misty")`), Wave 4 Eikthyr storm (`SetForceEnvironment("Eikthyr")`), Prop Hunt weather footprint detection (`GetCurrentEnvironment()`). |
| `Sadle` & `Tameable` | `Sadle`: `Transform m_attachPoint`, `Vector3 m_detachOffset`, `void OnUseStop(Player player)`, `bool Interact(Humanoid, bool, bool)`; `Tameable`: `void Tame()`, `void SetSaddle(bool enabled)`, `bool HaveSaddle()`, `bool HaveRider()`, `void UnSummon()`; `Player.AttachStop()` | Ashlands `Asksvin` / `Lox` Lava Rodeo & `AsksvinSkyJoust` 5th Finale Duel. ALWAYS invoke `player.AttachStop()` on every mounted player before destroying mount ZDOs. |
| `ShieldGenerator` | `float m_radius`, `int m_maxFuel`, `float m_fuelPerDamage`, `bool m_enableAttack`, `float m_attackCharge`, `float GetFuel()`, `void SetFuel(float fuel)`, `void RPC_SetFuel(long, float)`, `void RPC_Attack(long)`, `bool IsInsideShield(Vector3 point)` | `DraugrSiege` central Meadhall Dome Ward; intercepts Wave 2–4 projectiles, refuelable with Nails, triggers `RPC_Attack` shockwave on overcharge. |
| `Valkyrie` | `static Valkyrie m_instance`, `Animator m_animator`, `ZNetView m_nview` | **Singleton Hazard:** Vanilla `Valkyrie.Awake()` assigns `m_instance` and hijacks player intro drop! For swooping extraction visuals, instantiate under inactive holder with `m_forceDisableInit = true`, **destroy `Valkyrie` + `ZNetView` components**, keep mesh + `Animator`, and fly along a custom cubic Bezier spline. |
| `Raven` & `Chat` | `Raven`: `bool m_isMunin`, `Animator m_animator`, `void Say(string topic, string text, bool showName, bool longTimeout, bool large)`; `Chat.instance.SetNpcText(...)` | **Singleton Hazard:** Vanilla `Raven.Awake()` overwrites `Raven.m_instance`! Spawn zero-ZDO `Hugin`/`Munin` visual puppets (strip `Raven` + `ZNetView` on inactive holder) and invoke `Chat.instance.SetNpcText(puppetGo, new Vector3(0f, 1.4f, 0f), 45f, 4.5f, speakerName, calloutText, false)` (or patch `Raven.Awake` guard) so vanilla tutorials never break. |
| `SE_Demister` | `SE_Demister : StatusEffect` (hash `"Demister".GetStableHashCode()`) | Applied via `player.GetSEMan().AddStatusEffect("Demister".GetStableHashCode(), resetTime: true)` for Mistlands Leader-Draft Gauntlet; removed cleanly on round end. |
| `Fireplace` | `bool IsBurning()` | Used by Prop Hunt Hearth Drying (`<= 4m`) and TTT Meadhall Hearth `Rested` Social Hub (`<= 4.5m`). |
| `TeleportWorld` | `void Teleport(Player player)`, `string GetText()`, `void SetText(string text)` | Visual prefab base (`portal_wood`) for TTT Paired 2-Way Bifrost Pocket Portals — strip vanilla `TeleportWorld` component and attach custom 3-method `Hoverable` + `Interactable` (`BifrostPocketPortal`) so portals never touch global survival portal tags. |

---

## 2. Part A — Track 3: Audio, MusicMan, Visual Polish, Custom Capture & Tactical Radar

### A1. Dynamic `MusicMan` Tension Cues & `AudioMan.SetIndoor(true)` (All 4 Mods)

#### Design Goals
- Eliminate the distracting high-altitude wind roar at `Y = 5600m` inside enclosed Sky Arenas (`ValheimPropHunt`, `ValheimTTT`, `ValheimFlood` Classic/Team Sky Basin, `ValheimDeathrun` Gauntlet/Siege/Derby) without muting combat SFX, taunts, or VOIP.
- Trigger authentic vanilla Valheim 1.0 orchestral cues during high-stakes phases and cleanly restore ambient/biome music when leaving a match.
- Strictly client-side (`if (GUIManager.IsHeadless()) return;`). Zero ZDO writes, zero custom audio bundles required.

#### Shared Architecture Pattern (Per-Mod `AudioAtmosphereController`)
Create one self-contained static controller per mod (zero cross-mod assembly dependency):
- `valheim-prop-hunt/src/ValheimPropHunt/Audio/PropHuntAtmosphereController.cs`
- `valheim-ttt/src/ValheimTTT/Audio/TttAtmosphereController.cs`
- `valheim-flood/src/ValheimFlood/Audio/FloodAtmosphereController.cs`
- `valheim-deathrun/src/ValheimDeathrun/Audio/DeathrunAtmosphereController.cs`

#### Indoor Wind Suppression Protocol
1. **State Tracking:**
   - Track `_indoorOverrideActive` (`bool`) and `_priorIndoorState` (`bool`).
   - On entering an enclosed Sky Arena (`Y >= 5400f` and match active — **NOT** during `DrakkarWars` open ocean at `Y = 30m`!):
     - Snapshot `_priorIndoorState = AudioMan.instance.m_indoor;` (only on `false -> true` transition).
     - Call `AudioMan.instance.SetIndoor(true);`.
   - **Harmony Prefix Guard on `AudioMan.SetIndoor(bool indoor)`:**
     - While `_indoorOverrideActive == true`, if vanilla `EnvZone` / `Player` calls `SetIndoor(false)`, intercept via `[HarmonyPrefix]` and rewrite `indoor = true` (using a static re-entrancy flag `_isInternalAudioCall` so our own exit call passes through).
   - **Clean Exit Restore:**
     - On match end, lobby leave, disconnect, or `Plugin.OnDestroy()`: set `_indoorOverrideActive = false`, call `AudioMan.instance?.SetIndoor(_priorIndoorState)` under `_isInternalAudioCall = true`.

#### Dynamic `MusicMan` Tension Cue Matrix
| Mod | Trigger Condition | Valheim 1.0 Track Key | API Call Sequence | Reset Condition |
|---|---|---|---|---|
| **ValheimFlood** | `DrakkarWars` (`FloodPhase.Fight`) | `"sailing_ashlands"` (fallback `"sailing"` if `FindMusic("sailing_ashlands") == null`) | `MusicMan.instance.LocationMusic(track); MusicMan.instance.TriggerMusic(track);` | `FloodPhase.RoundEnd`, `MatchOver`, `Idle` |
| **ValheimFlood** | `SuddenTideOvertime` (`ClassicFlood`/`TeamFlood`/`DrakkarWars`) | `"combat"` | `MusicMan.instance.LocationMusic("combat"); MusicMan.instance.ResetCombatTimer();` | `RoundEnd`, `MatchOver`, `Idle` |
| **ValheimPropHunt** | Final `30s` Overdrive (`PropHuntState.IsHuntOverdrive`) or `StormRoyale` final ring | `"combat"` | `MusicMan.instance.LocationMusic("combat"); MusicMan.instance.TriggerMusic("combat");` | `RoundEnd`, `Lobby`, `Reset` |
| **ValheimDeathrun** | `DraugrSiege` Wave 4 / `Extraction` phase, `FinaleDuel`, or `Derby` Sudden Death | `"combat"` | `MusicMan.instance.LocationMusic("combat"); MusicMan.instance.TriggerMusic("combat");` | `RoundEnd`, `Idle`, `Lobby` |
| **ValheimTTT** | Final `30s` Haste Climax or `Duel` / `JackalHunt` showdown (`<= 2` living factions) | `"combat"` | `MusicMan.instance.LocationMusic("combat"); MusicMan.instance.TriggerMusic("combat");` | `RoundPhase.Post`, `Wait` |

#### Clean Music Reset Sequence
```csharp
public static void ClearMusicOverride()
{
    if (GUIManager.IsHeadless() || MusicMan.instance == null || !_musicOverrideActive)
        return;

    _musicOverrideActive = false;
    _activeTrackKey = string.Empty;
    MusicMan.instance.LocationMusic(string.Empty);
    MusicMan.instance.Reset();
}
```
- **Toggleable Config:** Add `bool EnableDynamicMusicAndIndoorAudio = true` to each mod's Balance JSON so streamers/DJs using external music can mute mod music triggers with 1 click.

---

### A2. `ValheimFlood v1.1.0` 3D Spatial Audio, Sinking Coroutine, Starter Rafts & Podium

#### 1. Zero-ZDO 3D Spatial Audio & VFX Engine (`FloodSpatialAudioVfx.cs`)
Create `valheim-flood/src/ValheimFlood/Audio/FloodSpatialAudioVfx.cs` (strictly client-side, guarded by `!GUIManager.IsHeadless()`).

- **Zero-ZDO One-Shot Helper (`SpawnLocalEffect(string prefabName, Vector3 pos, Quaternion rot, float destroyAfterSec)`):**
  - Looks up prefab in `ZNetScene.instance.GetPrefab(prefabName)` (cached in `Dictionary<string, GameObject>`).
  - Instantiates inside a dedicated inactive staging `GameObject` (`_inactiveHolder.SetActive(false)`) wrapped in:
    ```csharp
    ZNetView.m_forceDisableInit = true;
    try { clone = UnityEngine.Object.Instantiate(prefab, pos, rot, _inactiveHolder.transform); }
    finally { ZNetView.m_forceDisableInit = false; }
    ```
  - Strips `ZNetView`, `ZSyncTransform`, `Rigidbody`, `Piece`, `WearNTear`, `Collider` before reparenting to `null`, setting `SetActive(true)`, and scheduling `UnityEngine.Object.Destroy(clone, destroyAfterSec)`.
  - Guarantees **zero ZDO creation** and **zero network traffic** for all client SFX/VFX!

- **Required Audio/VFX Triggers:**
  1. **Flood Rise Horn + Rising Water Loop:**
     - On `FloodPhase.Build -> FloodPhase.FloodRise`: play `sfx_raid_start` (or `sfx_horn` / `sfx_Gjall_horn` fallback via `FirstExistingPrefab(...)`) at basin center + start a looping `AudioSource` cloned from `sfx_water_splash` / `AudioMan.instance.m_oceanAudio` attached to `DynamicWaterController`'s rising water plane (`spatialBlend = 0.65f`, volume ramped smoothly with `CurrentRiseRate`, stopped cleanly when `FloodPhase.Fight` begins or `ResetToDry()` runs).
  2. **`1.2s` Dramatic Raft Cluster Sinking Coroutine (`RaftSinkVisualCoroutine`):**
     - Triggered on every client when `VF_RaftSinkEvent` arrives with sunk piece coordinates & prefab names (extended payload includes `piecePos[]`, `pieceRot[]`, `prefabName[]` capped at 24 pieces per packet).
     - Spawns zero-ZDO visual clones of the sunk cluster pieces at their exact last world positions + plays `sfx_wood_destroyed`, `sfx_ship_impact`, and `vfx_water_splash` at cluster centroid.
     - Runs a `1.2s` coroutine (`MonoBehaviour` runner on `Plugin` host) tilting the cluster `28°–42°` along a deterministic pseudo-random axis while accelerating downward (`y -= 4.8f * t * t`), spawning a trailing `vfx_water_splash` burst at `t = 0.6s`, then destroying the visual clones at `t = 1.2s`.
  3. **Circling Serpent Dunk Audio:**
     - When `DynamicWaterController` detects a player crossing `pos.y < CurrentWaterY - 0.35f` (rate-limited per player to `6.0s`), spawn zero-ZDO `sfx_serpent_taunt` (and `sfx_serpent_alerted` on second dunk or < 40% HP) at the closest visual circling Serpent's position, and briefly steer that visual Serpent toward the dunked player's XZ ring for `4.0s`.
  4. **Haldor Shop Audio (`FloodShopModal`):**
     - Button hover/tab click: `sfx_gui_button` (2D UI spatial blend `0f`).
     - Purchase confirmed (`VF_EconomySync` gold delta < 0 or unlock added): `sfx_coins_placed` at local player position.
     - Insufficient funds / invalid purchase: `sfx_gui_button` pitched down (`0.72f`).
  5. **Drakkar Mast Snap Audio & VFX:**
     - Inside `DrakkarShipEngine`, when `MastStagesRemaining` decrements (`2 -> 1` or `1 -> 0`), broadcast `VF_ShipZoneSync` with `mastSnapped = true` flag; clients spawn `sfx_tree_fall` + `vfx_wood_break` at `ship.m_mastObject.transform.position` (or `ship.transform.TransformPoint(0, 5.5f, 0)` fallback).
  6. **Rhythmic `[P]` Deck Plank Repair Channel Ticks:**
     - During the `2.5s` `[P]` Deck Plank Repair channel in `FloodStateMachine`, track a `0.6s` tick accumulator (`0.0s`, `0.6s`, `1.2s`, `1.8s`, `2.4s`) emitting zero-ZDO `sfx_build_hammer_wood` + `vfx_SawDust` at the player's feet; play `sfx_build_hammer_stone` on channel completion.

#### 2. 1-Click Pre-Built Starter Raft Blueprints & Automatic `80g` Life-Raft Safety Net
Create pure-C# catalog `valheim-flood/src/ValheimFlood/Core/StarterRaftCatalog.cs`:

| Template ID | Display Name | Cost | Min Round | Piece Count | Composition (Relative to Bay Center) | Buoyancy / Weight |
|---|---|---|---|---|---|---|
| `pine_skiff` | **Pine Skiff** | `250g` | Round 1+ | `7` | `4x wood_floor` (`2×2` hull deck, `160g`) + `3x wood_wall` (front/side prow gunwales, `90g`) | Buoyancy `4.0` / Weight `1.8` (Net `+2.2`, fast build) |
| `corewood_barge` | **Corewood Bulwark Barge** | `440g` | Round 1+ | `11` | `4x wood_floor` (`160g`) + `4x wood_logwall` (perimeter bulwark, `260g`) + `1x wood_beam` (`20g`) — *exact cost `440g`* | Buoyancy `4.0` / Weight `2.8` (Net `+1.2`, high HP cover) |
| `marble_citadel` | **Marble Citadel** | `760g` | **Round 2+** | `8` | `2x blackmarble_floor` (boiling-tide immune armored core, `360g`) + `4x wood_floor` (outrigger float pontoons, `160g`) + `2x stone_wall_2x1` (bunker shields, `280g` discounted bundle `240g` -> total `760g`, or `1x stone_wall_4x2` (`200g`) + `2x wood_beam` (`40g`) = exact `760g`!) | Use exact piece sum: `2x blackmarble_floor (360g)` + `4x wood_floor (160g)` + `1x stone_wall_4x2 (200g)` + `2x wood_beam (40g)` = **`760g`** (`9` pieces, Net Buoyancy `+0.9`, Boiling-Tide outer/core armor!) |
| `emergency_liferaft` | **Emergency Life-Raft** (Auto Safety Net) | `80g` | Auto at Build End | `2` | `2x wood_floor` (`80g`) centered at team dry-dock bay origin | Buoyancy `2.0` / Weight `0.6` (Net `+1.4`) |

- **Exact Server Placement Flow (`VF_StarterRaftReq` RPC):**
  1. Client clicks a starter raft card in `[N]` Shop (`FloodShopModal`) during `FloodPhase.Build`.
  2. Server validates: phase is `FloodPhase.Build`, mode is `ClassicFlood`/`TeamFlood`/`PracticeDockyard`, `CurrentRound >= spec.MinRound`, team has `>= spec.CostGold`, and `(currentTeamPieces + spec.Pieces.Count) <= balance.MaxPiecesPerTeam`.
  3. Server deducts `spec.CostGold`, clears any overlapping team starter pieces if requested (refunding 100% first if replacing), spawns each prefab centered at `FloodBasinManager.GetBuildBayCenter(teamId)` with `vf_round_piece = true`, `vf_raft_piece = true`, `vf_owner_team = teamId`, `vf_piece_id = id`, `zdo.Persistent = false`, registers all pieces in `RaftStructuralGraph`, broadcasts `VF_EconomySync` + `VF_BuoyancySync`, and triggers `sfx_build_hammer_wood` + `sfx_coins_placed`.
- **Automatic `80g` Life-Raft Safety Net:**
  - At the exact transition `FloodPhase.Build -> FloodPhase.FloodRise`, for every living team with `Graph.GetTeamPieceCount(teamId) == 0` and `Economy.GetTeamGold(teamId) >= 80`:
    - Server automatically charges `80g`, spawns the 2-tile `wood_floor` `emergency_liferaft` at that team's dry-dock bay center, registers it in `RaftStructuralGraph`, and notifies the team (*"Emergency 2-tile Life-Raft deployed (-80g)!"*).

#### 3. Bay Boundary Corner Lanterns, `/flood arena` Alias, Real `/flood ready` Vote Tally, Remote Phase Banners & MatchOver Podium Superlatives
- **Bay Boundary Corner Lanterns:**
  - When `FloodBasinManager` builds a Sky Basin, spawn 4 zero-ZDO visual `piece_dvergr_lantern` beacons (tinted per team color via `Light.color` / `MaterialPropertyBlock`) at the 4 corners `(bayCenter.x ± 8.5f, BuildDeckY + 0.25f, bayCenter.z ± 8.5f)` of every active dry-dock bay during `FloodPhase.Build` (fading out once `FloodRise` starts).
- **`/flood arena <name>` Alias:**
  - In `FloodStateMachine.TryHandleChatCommand` and `FloodRpcBus`, accept `/flood arena <name>` and `flood_arena <name>` as exact aliases for `/flood basin <name>`, matching both built-in basins and custom captured basins.
- **Real `/flood ready` Vote Tally:**
  - Track `ReadyPeers` (`HashSet<string>`, pruned on disconnect, reset on `Build` start).
  - `/flood ready` toggles local player ready via `VF_HostCommandReq` (`"ready"`); server computes `readyCount / livingHumanCount`.
  - Broadcast `readyCount` + `livingHumanCount` inside `VF_MatchState` so HUD displays `Ready: 3/4 (/flood ready to skip Build)`.
  - Once `readyCount >= Math.Max(1, (livingHumanCount / 2) + 1)` (majority, or 100% if `livingHumanCount <= 2`), clamp `PhaseRemainingSec = Math.Min(PhaseRemainingSec, 3.0f)` and announce `"Majority Ready — Flood Gates opening in 3s!"`.
- **Remote Phase Banners (`FloodHudOverlay`):**
  - Extend `VF_MatchState` (or add `VF_PhaseBanner` RPC) with `bannerTitle`, `bannerSubtitle`, `bannerAccentHex`, `bannerDurationSec` so every remote client renders a crisp `3.5s` centered phase transition banner (*"BUILD PHASE — FORTIFY YOUR RAFT"*, *"THE TIDE RISES!"*, *"FIGHT! SINK RIVAL RAFTS!"*, *"SUDDEN TIDE OVERTIME!"*, *"ROUND COMPLETE"*).
- **MatchOver Podium Superlatives + Fireworks:**
  - Track per-player match counters in `FloodMatchTelemetry`: `TotalSurvivalSec`, `TotalStructureDamageDealt`, `TotalGoldEarned`, `PowderKegsAndCatapultHits`, `WaterDunkCount`.
  - On `FloodPhase.MatchOver`, server computes 5 superlatives and syncs via `VF_MatchAwardsSync`:
    1. **Jarl of the Tide** — highest match wins / `TotalSurvivalSec`
    2. **Keelbreaker** — highest `TotalStructureDamageDealt` (raft pieces & ship hulls)
    3. **Haldor's Magnate** — highest `TotalGoldEarned`
    4. **Powder-Monkey** — highest `PowderKegsAndCatapultHits` (powder kegs detonated + catapult/bomb hits)
    5. **Serpent Bait** — highest `WaterDunkCount`
  - Clients display the Podium card on `FloodHudOverlay` and burst `5` staggered zero-ZDO `vfx_firework_explosion` effects around the basin/ocean center!

---

### A3. Custom In-Game Level Authoring (`/flood capture` & `/dr capture` with Zero-JSON `sign` Tagging)

Both capture pipelines mirror the proven `ArenaCaptureService` pattern in `ValheimPropHunt`, running strictly on live survival/creative world geometry (`worldCenter.y < 5400f`, never inside an active sky arena) and writing human-readable files under `BepInEx/config/`.

#### 1. `ValheimFlood` — `/flood capture <name> [radius]` & `[F7]` "Capture Nearby Harbor"
Create:
- Pure-C# filter/serializer: `valheim-flood/src/ValheimFlood/Arena/BasinCaptureSerializer.cs`
- Live world ZDO scanner: `valheim-flood/src/ValheimFlood/Arena/FloodBasinCaptureService.cs`

**Behavior & Contracts:**
1. **Command & UI Entry Points:**
   - Chat: `/flood capture <name> [radius]` (default `radius = 42f`, clamped `[20f, 46f]`, optional trailing flag `--clear-bays` to auto-exclude pieces inside the 4 dry-dock build bays instead of failing validation).
   - Console: `flood_capture <name> [radius]`.
   - `[F7]` Host Menu (`FloodHostMenuModal`): add **"Capture Nearby Harbor"** input row (`harborName`, `radius` stepper, `Auto-Clear Bays` toggle, and **Capture** button).
2. **ZDO Scan & Filtering:**
   - Rejects if `Player.m_localPlayer.transform.position.y >= 5400f` or match is active.
   - Scans `ZDOMan.instance.m_objectsByID.Values` within horizontal radius `radius` and vertical window `[center.y - 10f, center.y + 32f]`.
   - Excludes any ZDO carrying `vf_*`/`ph_*`/`ttt_*`/`dr_*` tags, players, creatures, spawners, portals, wards, or prefabs outside `BasinBlueprintParser.AllowedStaticPrefabs`.
   - Computes relative coordinates `(pos.x - center.x, pos.y - baseFloorY, pos.z - center.z)` where `baseFloorY` is the median Y of lowest floor pieces (falling back to `center.y`).
   - Checks the 4 dry-dock build bays centered at `(±22, ±22)` with `8.5m` half-extent (`BasinBlueprintParser.BuildBayOffsetMeters`, `BuildBayClearHalfExtentMeters`):
     - If `autoClearBays == true`, strips any scanned pieces intruding on those 4 bay footprints and reports `clearedBayPieceCount`.
     - Otherwise, leaves them intact so `BasinBlueprintParser.ValidateBlueprint` reports exact intrusion diagnostics.
3. **Validation, Persistence & Hot Discovery:**
   - Calls `BasinBlueprintParser.ValidateBlueprint(data, out List<string> errors)`. If invalid, aborts write and prints top 3 actionable error lines to host chat.
   - Writes PlanBuild-compatible `.blueprint` file to `BepInEx/config/ValheimFlood/Basins/<sanitizedName>.blueprint` (UTF-8 without BOM).
   - `FloodBasinManager` scans `BepInEx/config/ValheimFlood/Basins/*.blueprint` alongside the 3 embedded basins (`MeadhallBasin`, `DvergrAtoll`, `AshlandsCaldera`) and surfaces them in `[F7]` Basin Picker and `/flood arena <name>`.
   - **Multiplayer Sync (`VF_CustomBasinSync`):** When the host starts a match on a custom basin, server sends gzip-compressed blueprint bytes (capped at `256 KB` decompressed) over `VF_CustomBasinSync` so clients render corner beacons/minimap geometry without copying files.

#### 2. `ValheimDeathrun` — `/dr capture <name> [gauntlet|siege|derby]` with Zero-JSON `sign` Tagging
Create:
- Pure-C# sign-tag parser & sidecar generator: `valheim-deathrun/src/ValheimDeathrun/Core/CourseSignTagParser.cs`
- Live world ZDO scanner & exporter: `valheim-deathrun/src/ValheimDeathrun/Arena/DeathrunCourseCaptureService.cs`

**Zero-JSON In-Game `sign` Tagging Grammar:**
Builders construct a course anywhere in Valheim and place vanilla wooden **`sign`** pieces (`sign` / `sign_notext`) whose text (`ZDOVars.s_text`, case-insensitive, trimmed, whitespace-tolerant) encodes all sidecar metadata. **All recognized marker signs are automatically excluded from `#Pieces` so no floating marker signs clutter the playable sky course!**

| Sign Text Pattern | Parsed Sidecar Target (`CourseSidecarData`) | Pairing / Ordering Rules |
|---|---|---|
| `#runner` | `RunnerSpawn` (`Vec3Data`) | Last or first valid occurrence; required for `LokisGauntlet`/`DraugrSiege`. |
| `#loki` | `LokiSpawn` (`Vec3Data`) | Required for `LokisGauntlet`. |
| `#portal` | `PortalOffset` (`Vec3Data`) | Valhalla end-portal location (`LokisGauntlet`). |
| `#extract` | `ExtractionOffset` (`Vec3Data`) | Valkyrie extraction point (`DraugrSiege`). |
| `#spectator` | `SpectatorOffset` (`Vec3Data`) | Default spectator overlook (`Vec3Data`; defaults to `(0, 14, 0)` if omitted). |
| `#lever:<id>:<Archetype>` | Creates/updates `TrapStationDef.LeverOffset` + `Archetype` (`DrawbridgeDrop`, `TrollSpringTrap`, `DvergrBallistaVolley`, `RollingCrushers`, `ThorObliteratorStrike`, `AshlandsFlameJet`; optional trailing `:snow` sets `UseSnowRoller = true`, `:once` sets `SingleUsePerRound = true`) | Paired by case-insensitive `<id>` with `#trap:<id>`. Unpaired levers or traps emit clear validation errors! |
| `#trap:<id>` | Sets `TrapStationDef.EffectOffset` for matching `<id>` (optional `:<radius>` sets `TriggerRadius`, default `4.5f`) | Must match a `#lever:<id>:<Archetype>` sign. |
| `#grapple` (or `#grapple:<id>`) | Appends `GrappleAnchorDef` (`AnchorId`, `Offset`, default `PullForce = 18f`, `MaxLength = 24f`) | Auto-numbered `grapple_1`, `grapple_2`, ... if `<id>` omitted. |
| `#cp:<n>` | Appends `CheckpointDef` (`CheckpointIndex = n`, `Offset`, `Radius = 4.0f`) | Sorted ascending by `n`; duplicate `<n>` fails validation. |
| `#wp:<n>` | Appends `Waypoints` ordered ascending by integer `n` | Drives AI RunnerBot navigation automatically! |
| `#siegespawn` | Appends to `SiegeSpawnPoints` | Used for Wave 1–4 Undead & AI Draugr spawns in `DraugrSiege`. |
| `#ice:<hx>:<hz>` *(bonus convenience)* | Appends `IceZoneDef` centered at sign with half-extents `(hx, 2f, hz)` | Enables custom ice-slide lanes without manual JSON editing. |

**Capture, Validation & `DR_CustomCourseSync` Pipeline:**
1. Scans live ZDOs inside `[-60f, +60f]` on X and Z (`CourseValidationEngine.MinCoordinateBound..MaxCoordinateBound`) and `[-15f, +45f]` on Y relative to host position (`worldCenter.y < 5400f`).
2. Reads `zdo.GetString(ZDOVars.s_text)` for every ZDO whose prefab is `sign` (case-insensitive); if text starts with `#` and matches `CourseSignTagParser`, extracts it into `CourseSignTagInput` and omits that sign from `#Pieces`.
3. Builds `ParsedBlueprint` + `CourseSidecarData`, runs `CourseValidationEngine.ValidateCourse(blueprint, sidecar, out List<string> errors)`.
4. On pass, writes both files atomically to:
   - `BepInEx/config/ValheimDeathrun/CustomCourses/<name>.blueprint`
   - `BepInEx/config/ValheimDeathrun/CustomCourses/<name>.traps.json`
5. Adds **"Capture Nearby Course"** section in `[F8]` Tab 1 (`DeathrunHostMenuModal`) and lists discovered `CustomCourses/*.blueprint` alongside built-in courses (`BifrostRun`, `AshlandsForgeRun`, `DeepNorthGlacierRun`, `MeadhallHoldout`, `GlacierDerbyGrid`).
6. **Zero-File-Copy Multiplayer Sync (`DR_CustomCourseSync`):**
   - Add `public const string CustomCourseSync = "DR_CustomCourseSync";` to `DeathrunRpcNames`.
   - When host selects a custom course, server compresses `blueprintText` + `sidecarJson` via `GZipStream` (enforcing `MaxDecompressedBytes = 262144` safety ceiling) and broadcasts over `DR_CustomCourseSync`.
   - Clients cache the received custom course in memory (and optional read-only cache under `CustomCourses/_RemoteCache/`) so friends can play immediately with zero manual file transfer!

---

### A4. `ValheimDeathrun v1.1.0` 6-DOF Spectator Camera, 2.5s Slow-Mo Killcam, PB Ghost Wisp & Awards

#### 1. Real 6-DOF Spectator Camera (`DeathrunSpectatorCameraPatches.cs`)
Create `valheim-deathrun/src/ValheimDeathrun/Camera/DeathrunSpectatorCameraPatches.cs` (modelled after `ValheimTTT`'s proven `SpectatorDronePatches.cs`):

- **Harmony Target:** `[HarmonyPatch(typeof(GameCamera), nameof(GameCamera.UpdateCamera), typeof(float))]` (Prefix returning `false` ONLY when `IsSpectatorCamActive || IsKillcamActive`).
- **Dual Camera Modes (Active when `LocalRole == DeathrunRole.Spectator` during active rounds):**
  1. **Smooth Target Orbit Mode (default on death):**
     - Cycles living Runners / Survivors / Derby Skaters / Loki on `[;]` (`KeyCode.Semicolon`) or `LMB` (`Input.GetMouseButtonDown(0)`).
     - Smoothly follows target using `Vector3.SmoothDamp(_smoothedFocus, targetPos + Vector3.up * 1.4f, ref _focusVel, 0.10f)`.
     - Mouse look (`ZInput.GetMouseDelta()`) + parameterless controller right-stick (`ZInput.GetJoyRightStickX()`, `ZInput.GetJoyRightStickY()`) control orbit yaw/pitch; scroll wheel adjusts orbit distance `[2.5m, 14.0m]`.
  2. **6-DOF Freecam Mode (toggled via `RMB` or pressing `WASD` while spectating):**
     - `WASD` horizontal fly, `Space` ascend, `LeftControl` descend, `LeftShift` `2.2x` speed boost (`14 m/s -> 31 m/s`).
     - Clamped to SE sky sector `[CourseCenterX ± 95m, CourseAltitudeY - 35m..+65m, CourseCenterZ ± 95m]`.
     - Calls `ZNet.instance?.SetReferencePosition(_dronePos)` each frame so all distant course ZDOs stay streamed in crisp detail while the dead player's body stays parked at `SpectatorOffset`.
- **Clean Exit:** Restores `ZNet.instance.SetReferencePosition(localPlayer.transform.position)` and hands control straight back to vanilla `GameCamera.UpdateCamera` on respawn / `RoundEnd` / `Idle`.

#### 2. 2.5s Slow-Mo Killcam (`DeathrunKillcamController.cs`)
- **Multiplayer-Safe Slow-Mo Rule:** **NEVER** mutate `UnityEngine.Time.timeScale` in multiplayer (doing so desyncs Valheim physics/ZDO ticks!). Instead, achieve cinematic slow-mo feel via **client-side eased camera framing + zoomed FOV (`65° -> 42°`) + subtle vignette + `0.22x` interpolated orbit pan + `sfx_gui_button` bass sting**.
- **Server Attribution (`DR_KillcamEvent` RPC):**
  - Add `public const string KillcamEvent = "DR_KillcamEvent";` to `DeathrunRpcNames`.
  - When a Runner/Survivor/Skater dies from a trap, rival skater knockback, or Derby bomb, server sends unicast `DR_KillcamEvent(victimPeerId, focusPos, killerLabel, causeLabel, isTrap)` (e.g., `causeLabel = "Thor Obliterator Strike"`, `killerLabel = "Pulled by Loki (Viktor)"`).
- **Client `2.5s` Framing:**
  - Locks `GameCamera` for `2.5s` (skippable early with `Space` after `0.6s`) looking directly at `focusPos` (`EffectWorldPos` of the lethal trap, or the rival skater's transform) while smoothly dollying in from `8m -> 4.2m`.
  - Renders bold center-bottom attribution banner on `DeathrunHudOverlay`:
    - `OBLITERATED BY: Thor Obliterator Strike (Pulled by Loki)`
    - `LAUNCHED INTO THE VOID BY: Bjorn (MelonBomb)`
  - Seamlessly hands off to `DeathrunSpectatorCameraPatches` orbit/freecam when the `2.5s` timer expires.

#### 3. PB Racing Ghost Wisp (`DeathrunGhostRecorder.cs` & `DeathrunGhostSerializer.cs`)
Create:
- Pure-C# data model & serializer: `valheim-deathrun/src/ValheimDeathrun/Core/DeathrunGhostData.cs`
- Client runtime recorder + visual Wisp racer: `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunGhostController.cs`

**Recording & Persistence Schema (`BepInEx/config/ValheimDeathrun/Ghosts/<CourseName>.ghost.json`):**
```json
{
  "SchemaVersion": 1,
  "CourseName": "BifrostRun",
  "RunnerName": "NorseRunner",
  "TotalTimeSec": 48.62,
  "SampleRateHz": 10,
  "CheckpointSplitSec": [11.40, 24.85, 37.10],
  "Samples": [
    [0.0, 0.00, 0.10, -45.00, 0.0],
    [0.1, 0.12, 0.10, -44.35, 2.4]
  ]
}
```
- Each sample is a compact 5-float tuple `[tSec, localX, localY, localZ, yawDeg]` relative to course origin (`CourseCenterX, CourseAltitudeY, CourseCenterZ`), sampled at `10 Hz` (hard cap `3,000` samples = `5 min` max).
- **Save Trigger:** Only persists to `Ghosts/<CourseName>.ghost.json` when the local Runner finishes a valid non-Free-Run course run with `runTimeSec < existingPbTotalTimeSec` (or first completion).
- **Translucent Cyan PB Ghost Wisp:**
  - At `DeathrunPhase.Running` start, if a ghost file exists for `ActiveCourseName`, instantiate a zero-ZDO visual Wisp (`demister_ball` / `vfx_wisp_idle` fallback to translucent cyan Unity `Sphere` + `TrailRenderer` + `Light`, `ZNetView.m_forceDisableInit = true`, `Shader` alpha `0.55f`, color `#33F0FF`) that linearly interpolates between adjacent `10 Hz` samples at `RoundElapsedSec`.
  - **Per-Checkpoint Split Deltas:** Whenever local Runner crosses `CheckpointIndex = i`, compute `delta = currentElapsed - ghost.CheckpointSplitSec[i]` and display color-coded split badge on `DeathrunHudOverlay` for `4.0s`:
    - `CP1 -0.38s [AHEAD]` (`#44FF88`)
    - `CP2 +0.52s [BEHIND]` (`#FF6655`)
  - Toggleable via `EnablePbGhostWisp` in `DeathrunBalance.json` & `[F8]`.

#### 4. `RoundEnd` Superlative Awards & `[1]-[4]` Next-Course Vote
- **7 Superlative Awards** computed server-side from `DeathrunRoundTelemetry` and broadcast via `DR_RoundAwardsSync`:
  1. **Speed Demon** — fastest Gauntlet finish (or furthest checkpoint progress)
  2. **Ankle Breaker** — highest Loki trap-dodges / close-call survivals (`< 3.5m` from active trap without dying)
  3. **Hand of Loki** — most trap eliminations as Loki
  4. **Master Carpenter** — most barricade HP repaired / planks built in `DraugrSiege`
  5. **Battering Ram** — most barricade damage / Survivor infections as Undead in `DraugrSiege`
  6. **Demolition Jarl** — most tiles shattered + bomb knockouts in `KnockbackDerby`
  7. **Lava Walker** — most clutch Basalt Bomb saves over the void/lava
- **`[1]-[4]` Next-Course Vote (`DR_CourseVoteReq`):**
  - During `DeathrunPhase.RoundEnd`, server presents up to `4` candidate courses (mixing built-in + discovered custom courses) in `DeathrunHudOverlay`.
  - Players press `[1]`, `[2]`, `[3]`, or `[4]` during `RoundEnd` (when hotbar weapon usage is irrelevant — zero conflict with the 30-hotkey coexistence registry!) to vote; live vote counts update in real time and the winning course automatically loads on the next round.

---

### A5. Live `128×128` Tactical Minimap Radar (All 4 Mods)

#### Core Engine Architecture (`*TacticalRadarController.cs` in each mod)
All 4 mods implement an identical, zero-GC-allocation `128×128` radar renderer:
- `valheim-flood/src/ValheimFlood/UI/FloodTacticalRadar.cs`
- `valheim-deathrun/src/ValheimDeathrun/UI/DeathrunTacticalRadar.cs`
- `valheim-prop-hunt/src/ValheimPropHunt/UI/PropHuntTacticalRadar.cs`
- `valheim-ttt/src/ValheimTTT/UI/TttTacticalRadar.cs`

#### Verified Valheim 1.0 `Minimap` Hook & Zero-Alloc Pipeline
1. **Block World Map Pollution:**
   - `[HarmonyPatch(typeof(Minimap), nameof(Minimap.UpdateExplore), typeof(float), typeof(Player))]`
   - Prefix returns `false` whenever the owning mod's match is active (preventing sky arenas or ocean arenas from permanently revealing fog-of-war on the player's survival map!).
2. **Texture Swap & Clean Restore:**
   - Allocate ONCE on first match enter (guarded by `!GUIManager.IsHeadless()`):
     - `private static Texture2D _radarTex;` (`new Texture2D(128, 128, TextureFormat.RGBA32, false) { filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp }`)
     - `private static readonly Color32[] PixelBuffer = new Color32[128 * 128];`
   - Capture `_originalSmallMapTexture = Minimap.instance.m_mapImageSmall.texture;` before swapping `Minimap.instance.m_mapImageSmall.texture = _radarTex;`.
   - Restore `Minimap.instance.m_mapImageSmall.texture = _originalSmallMapTexture;` immediately on match exit, disconnect, or `OnDestroy`, and `UnityEngine.Object.Destroy(_radarTex)` on plugin unload.
3. **`4 Hz` Update Cadence (`0.25s` accumulator, zero per-frame allocations):**
   - Clear `PixelBuffer` via `Array.Copy(BackgroundTemplate, PixelBuffer, PixelBuffer.Length)` (precomputed circular radar bezel + subtle concentric range rings + N/E/S/W ticks).
   - Project world `(x, z)` into pixel `(px, py)` via pure-C# helper `TacticalRadarMath.WorldToPixel(worldPos, centerPos, halfSpanMeters, localYawDeg, rotateWithPlayer)` — completely unit-testable!
   - Draw primitives directly into `PixelBuffer` (`DrawDisc`, `DrawRing`, `DrawArrow`, `DrawTriangle`, `DrawCross`) with bounds clamping `[0..127]`.
   - Upload with `_radarTex.SetPixels32(PixelBuffer); _radarTex.Apply(false, false);`.

#### Per-Mod Tactical Overlays & Information-Security Rules
| Mod | Radar Span (`±m`) | Drawn Tactical Layers | Privacy / Anti-Leak Guarantee |
|---|---|---|---|
| **ValheimFlood** | `±55m` (Basin) / `±180m` (Drakkar) | Team dry-dock bays / Drakkar ship heading triangles (Red/Blue), **EnvMan Wind Vector Arrow** (top-right compass corner), Maelstrom whirlpool rings, surfacing **Leviathan** amber diamond, floating `CargoCrate` gold pips, local player white chevron | Shows all public battlefield elements; no hidden info in Flood. |
| **ValheimPropHunt** | `±60m` | **Odin's Storm Ring** (animated crimson shrink circle), allied player pips (Hiders see Hiders; Seekers see Seekers), `3.5s` expanding yellow **Taunt / Echo Pings**, **Dvergr Ward Bell** pulse ring | **STRICT ROLE FILTER:** Seekers NEVER receive or draw Hider positions — only public taunt/bell pings and allied Seekers! |
| **ValheimDeathrun** | `±65m` | Course centerline ribbon + checkpoint diamonds (`CP1..N`), active Loki trap red flash zones, `DraugrSiege` **breach alert pulses** (red flashing X where barricade HP < 25% or broke) + **ShieldGenerator** cyan dome circle + **Valkyrie Extraction Beam** gold beacon, Derby active bomb pips | Runners see traps only while telegraphing/active; Loki sees full course overview. |
| **ValheimTTT** | `±60m` | **Confirmed Corpses** (grey skull cross), **Detective Ward Stone** sonar ping circles (`TTT_WardPing`), **DNA Scanner / Radar** target blips (`TTT_DnaPing` / `TTT_RadarPing`), Lit Hearth social hub icon, active **Bifrost Pocket Portals** (only if seen/within LOS or owned) | **STRICT ZERO-LEAK FILTER:** Innocents NEVER see Traitor positions, hidden corpses, or Traitor-only traps. Uses existing unicast client-known state only! |

- **Toggleable Config:** `bool EnableTacticalMinimapRadar = true` in all 4 balance configs.

---

## 3. Part B — Track 4: Authentic Valheim 1.0 Signature Twists (100% Toggleable Mutators)

> **Strict Design Mandate:** Every twist below MUST:
> 1. Expose an explicit boolean toggle (plus tunable numeric knobs where applicable) in its mod's Live Balance JSON (`FloodBalance.json`, `DeathrunBalance.json`, `PropHuntBalance.json`, `WeaponAndGadgetBalance.json`).
> 2. Surface a 1-click toggle checkbox/button inside the mod's Host Menu (`[F7]`, `[F8]`, `[F4]`, `[F6]`) and replicate live over the mod's existing `*_BalanceSync` RPC.
> 3. Use verified Valheim 1.0 APIs with `zdo.Persistent = false` on every spawned ZDO and `ZNetView.m_forceDisableInit = true` on every visual-only prefab.

---

### B1. `ValheimFlood v1.1.0` Naval Twists (`FloodBalance.json` + `[F7]`)

#### New `FloodBalanceData` Twist Fields (Default: Enabled for Signature Fun, 1-Click Toggleable)
```csharp
// Track 3 & 4 Toggles & Tunables (FloodBalance.json, SchemaVersion = 2)
public bool EnableDynamicMusicAndIndoorAudio { get; set; } = true;
public bool EnableTacticalMinimapRadar { get; set; } = true;
public bool EnableStarterRaftBlueprints { get; set; } = true;
public bool EnableAutoLifeRaftSafetyNet { get; set; } = true;

public bool EnableLeviathanIslandTwist { get; set; } = true;
public float LeviathanBreachTimeSec { get; set; } = 90f;
public int LeviathanBarnacleGoldBonus { get; set; } = 125;
public float LeviathanDiveDelaySec { get; set; } = 12f;

public bool EnableYardarmGrappleAndHarpoonWinch { get; set; } = true;
public float YardarmGrappleMaxLength { get; set; } = 32f;
public float HarpoonWinchDurationSec { get; set; } = 10f;
public float HarpoonWinchForce { get; set; } = 18500f;

public bool EnableMaelstromWhirlpool { get; set; } = true;
public float MaelstromRadiusMeters { get; set; } = 55f;
public float MaelstromEyeRadiusMeters { get; set; } = 14f;
public float MaelstromEyeCrushDps { get; set; } = 60f;

public bool EnableBoilingScaldTide { get; set; } = true;
public float BoilingScaldHullDps { get; set; } = 5f;

public bool EnableFlotsamAndGjallOvertime { get; set; } = true;
public float FlotsamSpawnIntervalSec { get; set; } = 45f;
public int OvertimeGjallCount { get; set; } = 2;

public bool EnableOdinWindSqualls { get; set; } = true;
public float WindSquallIntervalSec { get; set; } = 50f;
public float WindSquallDurationSec { get; set; } = 20f;
public float WindSquallGaleIntensity { get; set; } = 0.95f;
```

#### Twist Engineering Specifications
1. **Surfacing `Leviathan` Chitin Island (`FloodLeviathanController.cs`):**
   - **Modes:** `DrakkarWars` (spawns at `_oceanCenter + randomOffset(35..50m)`) and `ClassicFlood`/`TeamFlood` (spawns at basin center if `CurrentWaterY >= BuildDeckY` at `LeviathanBreachTimeSec = 90s` into `Fight`).
   - **Spawn Protocol (Server):** Instantiate vanilla `"Leviathan"` prefab, immediately claim ZDO, set `zdo.Set(FloodZdoKeys.RoundPiece, true)` and `zdo.Persistent = false`. Override `leviathan.m_hitReactionChance = 0f` (we manage deterministic dive timer!) and `leviathan.m_leaveDelay = (int)balance.LeviathanDiveDelaySec`. Attach a 3-method `Hoverable` marker (`LeviathanBarnacleMarker`) to barnacle nodes reporting `"+125g + Basalt Bomb"`.
   - **Payout & Dive:** Harmony postfix on `MineRock.RPC_Hit` / `Destructible.Damage` detects when a `vf_round_piece` Leviathan barnacle breaks -> awards the mining player's team `+125g` (`LeviathanBarnacleGoldBonus`) + `+1` Basalt Bomb charge (`LocalBasaltCharges`), broadcasts `VF_EconomySync`, and starts the `12s` countdown; upon first hit, broadcast `"THE LEVIATHAN AWAKENS — 12s UNTIL DIVE!"` and invoke `leviathan.Leave()` at `t + 12s`, cleaning up the ZDO `6s` after dive completes.
2. **Yardarm `GrapplingPoint` Boarding Swings & `SpearChitin` Ship-to-Ship Winching:**
   - **Yardarm Anchors:** In `DrakkarShipEngine.SpawnFleetServer`, attach a child `GameObject` with a configured `GrapplingPoint` component to each ship at `localPos (0f, 6.8f, 0f)` (mast crossbeam) with `m_maxLength = balance.YardarmGrappleMaxLength` (`32f`), `m_pullForce = 22f`, `m_stopOnPoint = false`. Sync its world position to `ship.transform.TransformPoint(0, 6.8f, 0)` each `FixedUpdate`. When a player swings within `32m`, Valheim 1.0's native `GrapplingPoint` launches them across open water onto the enemy deck!
   - **`SpearChitin` Ship-to-Ship Winching:** In `FloodDamageFirewall` / `Projectile.OnHit` postfix, detect when a player standing on Team A's `Ship` lands a `SpearChitin` (Abyssal Harpoon) projectile on Team B's `Ship` hull within `38m`. Server registers an active `ShipWinchLink(shipA, shipB, expiresAt = now + 10f)` and broadcasts a client zero-ZDO `LineRenderer` tether between gunwales. Each `FixedUpdate`, server applies equal-and-opposite horizontal pulling forces (`HarpoonWinchForce`) to both `Ship.m_body` rigidbodies, pulling ships into chaotic broadside boarding range until `10s` elapses or the harpooner is knocked into the water!
3. **Maelstrom Whirlpool Current (`VortexParticles`):**
   - **Visuals (Client):** Spawn a zero-ZDO `VortexParticles` funnel + swirling `vfx_water_splash` ring centered at `_oceanCenter` (`radius = 55m`, `vortexStrength = 12f`, `pullStrength = 4.5f`, `distanceStrengthFalloff = true`).
   - **Physics (Server in `DrakkarShipEngine.TickServer`):** For each active `Ship` with horizontal distance `r <= MaelstromRadiusMeters` (`55m`) from `_oceanCenter`:
     - Compute tangential unit vector `tangent = (-dz/r, 0, dx/r)` and inward radial vector `inward = (-dx/r, 0, -dz/r)`.
     - **Intact ship (`MastStagesRemaining > 0 && RudderHp > 0`):** Apply strong tangential orbital acceleration (`+35%` broadside speed boost) + mild inward pull easily counter-steered by rudder.
     - **Crippled ship (`MastStagesRemaining == 0 || RudderHp <= 0`):** Apply `2.8x` inward radial drag pulling the vessel into the `14m` eye; while `r <= MaelstromEyeRadiusMeters`, deal `60 DPS` (`MaelstromEyeCrushDps`) directly to `FloodShipZone.Hull` with `sfx_ship_impact` creaks!
4. **Ashlands Boiling Scald Tide (`BoilingTideRules.cs` — Pure C# + Runtime):**
   - Active whenever `EnableBoilingScaldTide == true` AND (`ActiveArenaOrShipLabel == "AshlandsCaldera"` OR `_suddenTideOvertime == true`).
   - Every `1.0s` server tick during `Fight`, inspect every afloat `RaftNode` whose `PosY <= CurrentWaterY + 1.2f` (waterline outer hull):
     - **`blackmarble_floor` / `blackmarble_2x2x2`:** **`100% IMMUNE`** (`0` scald damage, pure-C# invariant!).
     - **`wood_floor`, `wood_floor_1x1`, `wood_wall`, `wood_logwall`, `darkwood_*`:** suffer `BoilingScaldHullDps` (`5 HP/s`) charring damage + client zero-ZDO `vfx_fire_addfuel` steam puffs along the waterline!
5. **`Gjall` Airship Overtime & `CargoCrate` Supply Flotsam:**
   - **Supply Flotsam:** Every `45s` (`FlotsamSpawnIntervalSec`) during `Fight`, server spawns `1–2` buoyant supply crates (`barrell` / `piece_chest_wood` with `Floating` component or buoyant bob coroutine, tagged `vf_round_piece = true`, `zdo.Persistent = false`) carrying a custom 3-method `Hoverable` + `Interactable` (`FlotsamCrateInteractable`: *"Salvage Supply Crate (+100g & Ooze/Lava Bombs)"*). Interacting or shooting it breaks the crate, awarding `+100g` + `2x BombOoze` (or `+1` Basalt charge) and spawning `vfx_water_splash` + `sfx_coins_placed`.
   - **`Gjall` Airship Overtime:** When `SuddenTideOvertime` triggers, server spawns `OvertimeGjallCount` (`1–2`) vanilla `"Gjall"` creatures at `_oceanCenter + (0, 26f, ±35f)` with `vf_round_piece = true`, `zdo.Persistent = false`, `m_faction = Character.Faction.Boss` (hostile to all teams), immediately swept on `RoundEnd` / `MatchOver`.
6. **Odin's Dynamic Wind Squalls (`EnvMan.SetDebugWind`):**
   - Every `50s` (`WindSquallIntervalSec`) during `DrakkarWars` `Fight`:
     1. At `t - 5s`: broadcast `VF_PhaseBanner` / compass alert (*"ODIN'S GALE APPROACHING FROM NE IN 5s!"*) with target heading angle.
     2. At `t`: server broadcasts `VF_WindSquallSync(angleDeg, intensity = 0.95f, durationSec = 20f)`; all clients + server invoke `EnvMan.instance?.SetDebugWind(angleDeg, 0.95f)` for `20s`.
     3. At `t + 20s` (or match end): invoke `EnvMan.instance?.ResetDebugWind()` cleanly.

---

### B2. `ValheimDeathrun v1.1.0` Mythic Twists (`DeathrunBalance.json` + `[F8]`)

#### New `DeathrunBalanceData` Twist Fields (SchemaVersion = 2)
```csharp
// Track 3 & 4 Toggles & Tunables (DeathrunBalance.json)
public bool EnableDynamicMusicAndIndoorAudio { get; set; } = true;
public bool EnableTacticalMinimapRadar { get; set; } = true;
public bool EnableSlowMoKillcam { get; set; } = true;
public bool EnablePbGhostWisp { get; set; } = true;

public bool EnableAsksvinLavaRodeoMutator { get; set; } = false; // Toggleable Derby mutator
public bool EnableAsksvinSkyJoustFinale { get; set; } = true;    // 5th Finale Duel option
public float AsksvinChargeKnockbackMultiplier { get; set; } = 2.8f;

public bool EnableSiegeShieldGeneratorDome { get; set; } = true;
public int SiegeShieldRefuelNailCost { get; set; } = 25;
public float SiegeShieldRefuelAmount { get; set; } = 3.0f;
public bool EnableSiegeWave4ForsakenHerald { get; set; } = true;
public string SiegeWave4HeraldPrefab { get; set; } = "Eikthyr"; // "Eikthyr" or "Abomination"

public bool EnableValkyrieExtractionAndRavenCast { get; set; } = true;

public bool EnableMistlandsDemisterGauntlet { get; set; } = false; // Toggleable fog mutator
public float DemisterLeaderRadiusMeters { get; set; } = 12f;
```

#### Twist Engineering Specifications
1. **Ashlands `Asksvin` / `Lox` Lava Rodeo (`Sadle` + `Tameable`) & 5th Finale Duel (`AsksvinSkyJoust`):**
   - Extend `DeathrunFinaleMode` enum with `AsksvinSkyJoust = 4` (and surface it as a 5th card in `DeathrunFinaleVoteModal` when `EnableAsksvinSkyJoustFinale == true`).
   - Also playable across `KnockbackDerby` whenever `EnableAsksvinLavaRodeoMutator == true`.
   - **Mount Spawn Protocol (Server):**
     - Instantiate `"Asksvin"` (fallback `"Lox"` if prefab absent) at each contestant's spawn pad.
     - Claim ZDO: `zdo.Set(DeathrunZdoKeys.CoursePiece, true); zdo.Persistent = false;`.
     - Call `tameable.Tame(); tameable.SetSaddle(true);` and normalize mount HP to `800f` (invulnerable to friendly chip, vulnerable to void kill-floor).
     - Players press `[E]` on the `Sadle` to mount; while mounted, pressing `[L]` drops a trailing `BombSiege` / MelonBomb behind the mount (`DerbyBombDropReq`), and sprint-charging into a rival mount applies `AsksvinChargeKnockbackMultiplier` (`2.8x`) horizontal body-slam impulse!
   - **Mandatory Safe Teardown Invariant:** Before destroying any mount ZDO on round end, disconnect, or abort, server broadcasts `DR_ForceDismount` AND runs `player.AttachStop();` on every riding player (`Sadle.OnUseStop(player)`) so no client is ever stuck in a dangling mount animation!
2. **`DraugrSiege` `ShieldGenerator` Dome Ward & Wave 4 Forsaken Herald:**
   - **Dome Ward (`DeathrunSiegeWardController.cs`):**
     - When `EnableSiegeShieldGeneratorDome == true`, spawn `"piece_shieldgenerator"` at the central Meadhall hearth during `Fortify` with `dr_course_piece = true`, `zdo.Persistent = false`, initial fuel `5f` (`m_maxFuel = 10`, `m_radius = 16f`, `m_enableAttack = true`).
     - Naturally intercepts Wave 2–4 Draugr archer arrows & Oozer poison lob projectiles via Valheim 1.0's native `ShieldGenerator.CheckProjectile`!
     - Attach custom 3-method `Hoverable` + `Interactable` overlay (`ShieldGeneratorNailRefuel`: `"[E] Refuel Dome Ward (-25 Nails) | [Shift+E] Overcharge Shockwave"`):
       - `[E]`: spends `25` Nails via `DR_BarricadeActionReq` -> server calls `shieldGen.RPC_SetFuel(0L, Mathf.Min(10f, shieldGen.GetFuel() + 3f))` + `sfx_build_hammer_stone`.
       - `[Shift+E]` when `shieldGen.GetFuel() >= 4f`: consumes `3f` fuel and fires `shieldGen.RPC_Attack(0L)` sending an expanding knockback shockwave clearing breaching Undead!
   - **Wave 4 Forsaken Herald:**
     - When Wave 4 begins (`RoundElapsedSec >= 135s`) and `EnableSiegeWave4ForsakenHerald == true`, set `EnvMan.instance?.SetForceEnvironment("Eikthyr")` (lightning storm climax), announce *"THE FORSAKEN HERALD DESCENDS!"*, and spawn 1 round-tagged `"Eikthyr"` (or `"Abomination"`, scaled to `1,200 HP`, `dr_course_piece = true`, `zdo.Persistent = false`) at the main siege spawn. Restores `EnvMan.instance?.SetForceEnvironment(string.Empty)` on `RoundEnd` / `Idle`.
3. **Swooping `Valkyrie` Extraction & `Hugin`/`Munin` Shoutcasters (`DeathrunMythicVisuals.cs`):**
   - **`Hugin` & `Munin` Zero-ZDO Shoutcasters:**
     - Instantiate `"Hugin"` at `RunnerSpawn + (2.5f, 0.2f, 2f)` and `"Munin"` on Loki's catwalk (`LokiSpawn + (2.0f, 0.2f, 1.5f)`) under an inactive holder with `ZNetView.m_forceDisableInit = true`, **stripping `ZNetView` and vanilla `Raven` singleton registration** (preventing `Raven.m_instance` clobber!) while keeping mesh + `Animator`.
     - Trigger live reactive callouts via `Chat.instance?.SetNpcText(puppet, new Vector3(0f, 1.35f, 0f), 55f, 4.5f, speakerName, text, false)` on key events: round start, triple-trap kill (*Munin: "Haha! Three Vikings into the abyss!"*), checkpoint PB beat (*Hugin: "Swift as Sleipnir!"*), Wave 4 Herald arrival.
   - **Swooping `Valkyrie` Extraction + Bifrost Beam:**
     - During the final `25s` `DeathrunPhase.Extraction`, spawn a zero-ZDO visual `"Valkyrie"` clone (strictly stripping `Valkyrie` + `ZNetView` components so `Valkyrie.m_instance` is NEVER touched!) flying an arcing descent spline from `ExtractionOffset + (-45, 38, -45)` to hover `6m` above `ExtractionOffset`, paired with periodic zero-ZDO `fx_Lightning` Bifrost column strikes every `3.5s` so Survivors can spot extraction across the stormy arena.
4. **Mistlands `Demister` (`Wisplight`) Leader-Draft Gauntlet:**
   - When `EnableMistlandsDemisterGauntlet == true` during `LokisGauntlet`:
     - Clients apply `EnvMan.instance?.SetForceEnvironment("Misty")` (dense Mistlands fog).
     - Server identifies the leading 1–2 Runners (highest checkpoint / forward progress along `Waypoints`) every `0.5s` and syncs `leaderPeerIds` in `DR_MatchState`.
     - Leading Runners receive Valheim 1.0's native `SE_Demister` status effect (`player.GetSEMan().AddStatusEffect("Demister".GetStableHashCode(), true)`), clearing a `12m` Mistlands dome around them!
     - Trailing Runners must draft inside the leader's moving clear-air bubble while Loki tracks the glowing cyan wisp trails (`demister_ball`) from the elevated catwalk!
     - On `RoundEnd`/`Idle`, remove `"Demister"` status effect and clear `EnvMan.SetForceEnvironment(string.Empty)`.

---

### B3. `ValheimPropHunt v1.6.0` Twists (`PropHuntBalance.json` + `[F4]`)

#### New `PropHuntBalanceData` Twist Fields (SchemaVersion = 2)
```csharp
// Track 3 & 4 Toggles & Tunables (PropHuntBalance.json)
public bool EnableDynamicMusicAndIndoorAudio { get; set; } = true;
public bool EnableTacticalMinimapRadar { get; set; } = true;

public bool EnableWeatherFootprintTrails { get; set; } = true;
public float FootprintLifetimeSec { get; set; } = 3.5f;
public float HearthDryRadiusMeters { get; set; } = 4.0f;
public float HearthDryDurationSec { get; set; } = 12.0f;

public bool EnableLokiMirageSwap { get; set; } = true;
public float MirageSwapCooldownSec { get; set; } = 15.0f;
public float MirageSwapMaxRangeMeters { get; set; } = 35.0f;

public bool EnableBeehiveBoobyDecoys { get; set; } = true;
public float BeeSwarmDurationSec { get; set; } = 3.0f;

public bool EnableDvergrReconBell { get; set; } = true;
public float DvergrBellGlobalCooldownSec { get; set; } = 35.0f;
public float DvergrBellRadiusMeters { get; set; } = 11.0f;
public float DvergrBellHiderSurgeBonus { get; set; } = 35.0f;
```

#### Twist Engineering Specifications
1. **Weather-Reactive Footprint Trails + Hearth Drying (`PropHuntFootprintController.cs`):**
   - Active during `PropHuntPhase.ActiveHunt` when `EnableWeatherFootprintTrails == true` AND `EnvMan.instance.GetCurrentEnvironment().m_name` matches stormy/wet/snowy weather (`Thunderstorm`, `Rain`, `LightRain`, `Snow`, `SnowStorm`, `Blizzard`, `Misty`, `MistyFog`, `AshRain`).
   - **Hearth Drying & Fire-Prop Immunity:**
     - Pure-C# helper `PropHuntWeatherRules.IsFireImmunityProp(string prefabName)` grants permanent dry immunity to Hiders disguised as burning heat sources (`piece_brazierfloor01`, `piece_brazierceiling01`, `piece_walltorch`, `piece_groundtorch*`, `hearth`, `fire_pit`).
     - Any Hider standing within `4.0m` (`HearthDryRadiusMeters`) of an active `Fireplace` (`fireplace.IsBurning() == true`) receives a `12.0s` (`HearthDryDurationSec`) **"Warm & Dry"** buff suppressing footprint shedding.
   - **Footprint Emission:** When an un-dried Hider moves `>= 1.6m` since their last print, server broadcasts compact `PH_FootprintPing(pos, yaw, isSnow)` to clients; each client spawns a zero-ZDO `3.5s` frost/mud decal (`vfx_FootStep` / tinted flat decal quad, `ZNetView.m_forceDisableInit = true`) that fades linearly and self-destructs after `3.5s`.
2. **Loki's Mirage Swap (`[Alt+X]`):**
   - **Zero Hotkey Conflict:** Reuses existing Prop Hunt hotkey `X` (`DecoyKey`) combined with `Input.GetKey(KeyCode.LeftAlt) || Input.GetKey(KeyCode.RightAlt)`! Preserves the 30-hotkey coexistence contract (`0` new keys).
   - **Server Execution (`PH_MirageSwapReq`):**
     - Validates `EnableLokiMirageSwap == true`, player is an alive Hider with an active `[X]` Decoy Clone within `35m` (`MirageSwapMaxRangeMeters`), and cooldown (`15s`) has elapsed.
     - Atomically swaps the Hider's world `(pos, yaw)` with their active Decoy Clone's `(pos, yaw)` (teleports Hider via `RPC_TeleportTo(..., distantTeleport: false)` and relocates decoy clone to the Hider's old spot).
     - Spawns zero-ZDO `vfx_odin_despawn` smoke puffs at **both** coordinates simultaneously so Seekers see a puff in two places and must guess which one moved!
3. **"The Bees Are NOT Happy!" Beehive Booby-Decoys:**
   - When `EnableBeehiveBoobyDecoys == true`:
     - `30%` of dropped `[X]` Decoys (or any Hider disguised as / decoy of `piece_beehive`, plus an explicit Booby-Decoy flag when Hider drops a decoy while holding `Shift+X`) are armed as **Beehive Booby-Decoys**.
     - When a Seeker strikes a Booby-Decoy or `piece_beehive` world prop, server fires `PH_BeeSwarmEvent(seekerPeerId, hitPos)`:
       - Spawns zero-ZDO `sfx_beehive_hit` + swirling yellow buzzing bee particle swarm (`vfx_beehive_hit` / custom zero-ZDO `ParticleSystem`) around the Seeker for `3.0s`.
       - Displays cheeky Valheim toast `"The bees are NOT happy!"` + subtle `3.0s` buzzing screen-edge bee overlay (non-blinding, comedy distraction) without breaking camera controls.
4. **Dvergr Ward Recon Bell (`DvergrReconBell.cs`):**
   - Spawned near Sky Arena center (tagged `ph_arena_piece`, `zdo.Persistent = false`) using `piece_dvergr_lantern` / `piece_bell` visual with a custom **`DvergrReconBell : MonoBehaviour, Hoverable, Interactable`** implementing **all 3 Valheim 1.0 `Hoverable` methods** (`GetHoverText()`, `GetHoverName()`, `float GetHoverOffset()`).
   - **Mechanic (`PH_ReconBellReq`):**
     - Any Seeker presses `[E]` when global cooldown (`35s`) is ready.
     - Server plays arena-wide resonant gong (`sfx_bell` / `sfx_dvergr_horn` fallback) and scans all Hiders within `11.0m` (`DvergrBellRadiusMeters`):
       - Each affected Hider emits a visible zero-ZDO `vfx_SawDust` shiver burst (`0.8s`) + subtle radar pulse ring.
       - **Fair Risk-Reward Counterplay:** Every affected Hider immediately receives **`+35%` Forsaken Surge charge** (`DvergrBellHiderSurgeBonus`), turning a Seeker bell spam into an instant Hider Eikthyr/Bonemass clutch escape!

---

### B4. `ValheimTTT v3.5.0` Twists (`WeaponAndGadgetBalance.json` + `[F6]`)

#### New `TttBalanceData` Twist Fields (SchemaVersion = 2)
```csharp
// Track 3 & 4 Toggles & Tunables (WeaponAndGadgetBalance.json)
public bool EnableDynamicMusicAndIndoorAudio { get; set; } = true;
public bool EnableTacticalMinimapRadar { get; set; } = true;

public bool EnableBifrostPocketPortals { get; set; } = true;
public float PocketPortalLifetimeSec { get; set; } = 25f;
public int PocketPortalMaxTransits { get; set; } = 4;
public float PocketPortalTransitCooldownSec { get; set; } = 1.5f;

public bool EnableGjallTarFlask { get; set; } = true;
public float TarPuddleRadiusMeters { get; set; } = 3.8f;
public float TarPuddleDurationSec { get; set; } = 5.0f;
public float TarSlowMultiplier { get; set; } = 0.65f; // 35% slow
public float TarIgnitionBurstDamage { get; set; } = 45f;
public float TarIgnitionBurnDps { get; set; } = 12f;

public bool EnableLokiFramingVial { get; set; } = true;
public float FramingVialTagRangeMeters { get; set; } = 3.0f;
public float FramingVialArmWindowSec { get; set; } = 45f;
public float FramingVialDnaSpoofDurationSec { get; set; } = 40f;

public bool EnableMeadhallHearthRestedHub { get; set; } = true;
public float HearthHubRadiusMeters { get; set; } = 4.5f;
public float HearthHubGatherSec { get; set; } = 6.0f;
public float HearthHubStaminaRegenBonus { get; set; } = 0.15f;
public float HearthHubFogPierceMeters { get; set; } = 4.0f;
```

#### New Shop Item IDs (`TttShopItemIds`)
- `public const string BifrostPortals = "TTT_BifrostPortals";` (`ShopRoleRestriction.TraitorOrDetective`, Cost: `1 Credit`, gated by `EnableBifrostPocketPortals`)
- `public const string GjallTarFlask = "TTT_GjallTarFlask";` (`ShopRoleRestriction.TraitorOrDetective`, Cost: `1 Credit`, gated by `EnableGjallTarFlask`)
- `public const string FramingVial = "TTT_FramingVial";` (`ShopRoleRestriction.TraitorOnly`, Cost: `1 Credit`, gated by `EnableLokiFramingVial`)

#### Twist Engineering Specifications (Strict Zero-ZDO Secret Plane!)
1. **Paired 2-Way Bifrost Pocket Portals (`BifrostPortalController.cs`):**
   - **Deployment:** Owner places Ring A (`portal_wood` scaled `0.55f`, stripped of vanilla `TeleportWorld`, tagged `ttt_round_dyn = 1`, `zdo.Persistent = false`) then places Ring B (`>= 4m` away). Both rings carry custom 3-method `Hoverable` + `Interactable` component `BifrostPocketPortal`.
   - **2-Way Transit (Server-Authoritative via `TTT_PortalTransitReq`):**
     - Active for `25s` (`PocketPortalLifetimeSec`) OR `4` total transits (`PocketPortalMaxTransits`), whichever expires first.
     - **Universal Transit:** Any living player stepping through or pressing `[E]`, any thrown TTT bomb (`SmokeBomb`, `FireBomb`, `Discombobulator`) entering a `1.4m` sphere around Ring A, OR a **dragged corpse** (`CorpseTacticalAction.DragMove`) entering Ring A warps instantaneously out of Ring B (with `1.5s` per-entity bounce cooldown and zero-ZDO `vfx_portal_teleport` + `sfx_portal_teleport`!).
     - Cleanly destroys both ring ZDOs on expiry or `RoundPhase.Post`.
2. **Gjall Tar Flask + Fire Ignition Combo (`TarFlaskController.cs`):**
   - **Non-Lethal Sticky Crowd Control:** Throwing/deploying `TTT_GjallTarFlask` spawns a `3.8m`-radius tar puddle (`vfx_tar_hit` zero-ZDO client puddle synced via `TTT_SyncDeployedObject`) lasting `5.0s`. Any player inside moves at `0.65x` speed (`35%` slow) — **zero damage on its own** (safe Detective crowd-control tool without RDM risk!).
   - **Violent Ignition Combo:** If **any** `FireBomb`, `FlareGun` hit, or Traitor `FireJetBurst` overlaps the tar puddle's `3.8m` radius while active:
     - Server immediately ignites the puddle: deals `45` burst fire damage (`TarIgnitionBurstDamage`, clamped inside `TttBalanceConfig` firewall ceilings) + `12 DPS` burning AoE for remaining duration (extended to `4.0s`), spawns `vfx_fireball_explode` + `sfx_fireball_explode`, and credits the igniting player in `RoundStateMachine` combat logs!
3. **Loki's Framing Vial (`DnaTracker` Extension — ZERO ZDO Secret Writes!):**
   - **Traitor Shop (`1 Credit`):** Traitor aims at any living Innocent within `3.0m` (`FramingVialTagRangeMeters`) and activates `SpecialGadgetEvent.ApplyFramingVial` (silent — zero chat broadcast to target!).
   - **Server-Only State:** Server records `ActiveFramingTag(traitorSteamId, framedInnocentSteamId, expiresAt = now + 45f)` strictly in server RAM.
   - **DNA Spoofing & Decay Inside `DnaTracker`:**
     - Extend `DnaTracker` corpse entry from `(ulong KillerSteamId, float ExpireWorldTime)` to:
       ```csharp
       public sealed class CorpseDnaRecord
       {
           public ulong TrueKillerSteamId;
           public ulong FramedSteamId;          // 0 if unframed
           public float FrameExpiresWorldTime;  // now + 40f when framed kill occurs
           public float ExpireWorldTime;        // total DNA expiry
       }
       ```
     - When the Traitor scores their next kill within the `45s` arm window, `DnaTracker.RecordKill(...)` attaches `FramedSteamId = framedInnocentSteamId`, `FrameExpiresWorldTime = now + 40f` (consuming the Framing Vial charge).
     - `DnaTracker.ResolveTrackedSteamId(corpseUid, nowWorldTime)` returns:
       - `FramedSteamId` while `FramedSteamId != 0 && nowWorldTime < FrameExpiresWorldTime` (`< 40s`)
       - `TrueKillerSteamId` once `nowWorldTime >= FrameExpiresWorldTime` (`>= 40s`), smoothly transitioning Detective DNA pings back to the true Traitor!
     - **Zero ZDO Secret Compliance:** Neither `FramedSteamId` nor `TrueKillerSteamId` is EVER written to any `ZDO`.
4. **Meadhall Hearth `Rested` Social Hub (`HearthSocialHubController.cs`):**
   - Server evaluates `1 Hz` during `RoundPhase.Active` when `EnableMeadhallHearthRestedHub == true`:
     - Locates lit arena `Fireplace` instances (`IsBurning() == true`).
     - A living player standing within `4.5m` (`HearthHubRadiusMeters`) of a lit hearth **with `>= 1` other living Viking** also within `4.5m` (and neither dealing PvP damage during the window) increments their peaceful gather timer; after `6.0s` (`HearthHubGatherSec`), they gain `RestedHubBuff` (lasting `25s`, refreshed while gathered):
       - **`+15%` stamina regen** (`HearthHubStaminaRegenBonus`)
       - **`+4.0m` fog piercing** inside `RoundMutator.NiflheimDenseMist` (`RenderSettings.fogEndDistance += 4.0f` client-side while buffed)
     - Subtle golden hearth-spark icon on `TttHudOverlay` encourages natural social-deduction alibi huddles around the Meadhall fire!

---

## 4. Part C — Static `Mono.Cecil` Guardrails, Unit Test Matrix & Parallel Execution Waves

### C1. Mandatory `Mono.Cecil 0.11.6` Static Audit Checks (All 4 Test Suites)

Every mod's existing `HookCheckTests.cs` MUST be extended with the following static IL/metadata assertions (never loading `assembly_valheim.dll` via `System.Reflection`):

1. **Zero Unauthorized `ZDO.Set(...)` Audit:**
   - **`ValheimTTT.Tests`:** Strict allowlist unchanged — `AllowedCustomZdoSetKeys` stays locked to the 9 public-plane keys (`ttt_corpse_uid`, `ttt_id`, `ttt_id_name`, `ttt_id_role`, `ttt_id_cause`, `ttt_arena_piece`, `ttt_round_dyn`, `ttt_trap_tag`, `state`). Zero framing-vial, portal-secret, or tar-owner secret keys permitted!
   - **`ValheimFlood.Tests` / `ValheimDeathrun.Tests` / `ValheimPropHunt.Tests`:** Every `ZDO.Set(string, ...)` literal/constant in compiled IL MUST start with the owning mod's prefix (`vf_`, `dr_`, `ph_`) and exist in `*ZdoKeys.AllAllowedKeys`.
2. **Valheim 1.0 3-Method `Hoverable` Compliance Audit:**
   - Enumerate every type in each mod DLL implementing `Hoverable`. Assert each defines exact methods:
     - `System.String GetHoverText()`
     - `System.String GetHoverName()`
     - `System.Single GetHoverOffset()`
   - Covers every new interactable: `DvergrReconBell`, `BifrostPocketPortal`, `LeviathanBarnacleMarker`, `FlotsamCrateInteractable`, `ShieldGeneratorNailRefuel`.
3. **Ephemeral `zdo.Persistent = false` Enforcement Audit:**
   - Static IL scan over every spawner class creating round/twist prefabs (`FloodLeviathanController`, `DrakkarShipEngine`, `FloodBasinManager`, `DeathrunCourseManager`, `DeathrunSiegeWardController`, `BifrostPortalController`, `SkyArenaManager`) verifying `ZDO::set_Persistent(bool)` is invoked with `ldc.i4.0` (`false`).
4. **Zero-ZDO `ZNetView.m_forceDisableInit` Safety Pairing Audit:**
   - Every method storing `ldc.i4.1` into `ZNetView::m_forceDisableInit` MUST also contain a `finally` exception handler (`ExceptionHandlerType.Finally`) storing `ldc.i4.0` back into `ZNetView::m_forceDisableInit`, preventing leaked global flags from corrupting subsequent Valheim world spawns.
5. **Valheim 1.0 API & Coexistence Invariant Audits:**
   - `0` references to `System.Collections.Generic.Queue<T>` across all 4 `net48` mod DLLs.
   - `0` calls to `ZNet::IsDedicated()` (use `ZNet::IsServer()` and `GUIManager::IsHeadless()`).
   - `0` calls to legacy 4-arg `Character::Message` or 1-arg `ZInput::GetJoyRightStickX/Y`.
   - `0` direct writes to `UnityEngine.Time::set_timeScale` (multiplayer safety for Slow-Mo Killcam).
   - `0` calls to `Valkyrie::Awake` or `Raven::Awake` without component stripping; verify `UnityEngine.Object::Destroy` is invoked on `Valkyrie`/`Raven` components inside visual-only spawners.
   - `scripts/verify-coexistence.py` continues to pass `4/4` checks (**30 unique default hotkeys**, `0` overlaps — `[Alt+X]` reuses `X`, `[1]-[4]` vote is `RoundEnd`-only).

---

### C2. Pure-C# Unit Test Matrix (`dotnet test` on `net8.0`)

| Test Project | New Test Class | Required Test Cases & Exact Assertions |
|---|---|---|
| **`ValheimDeathrun.Tests`** | `CourseSignTagParserTests.cs` | 1. Parses `#runner`, `#loki`, `#portal`, `#extract`, `#spectator` accurately into `CourseSidecarData` and marks all 5 signs excluded from `#Pieces`.<br>2. Pairs `#lever:bridge1:DrawbridgeDrop` with `#trap:bridge1` (case-insensitive, reversed order, `:snow` and `:once` modifiers) -> produces valid `TrapStationDef`.<br>3. Rejects unpaired `#lever:orphan:AshlandsFlameJet` or `#trap:ghost` with actionable validation error.<br>4. Orders `#cp:3`, `#cp:1`, `#cp:2` ascending and rejects duplicate `#cp:1`.<br>5. Orders `#wp:2`, `#wp:1` ascending, parses `#grapple` and `#siegespawn`, and passes full `CourseValidationEngine.ValidateCourse`.<br>6. Non-tag decorative signs (e.g., `"Welcome to Valhalla"`) are preserved in `#Pieces` untouched. |
| **`ValheimDeathrun.Tests`** | `DeathrunGhostSerializerTests.cs` | 1. Round-trips `DeathrunGhostData` (header + `CheckpointSplitSec[]` + `10 Hz` sample tuples) with `< 0.001f` precision.<br>2. Enforces `3,000`-sample cap and rejects malformed/NaN JSON safely.<br>3. `EvaluateGhostPose(t)` interpolates smoothly between adjacent `0.1s` frames and clamps at `[0, TotalTimeSec]`.<br>4. `ComputeCheckpointDelta(cpIndex, runSec, ghost)` outputs `-0.38s [AHEAD]` when faster and `+0.52s [BEHIND]` when slower.<br>5. `ShouldReplacePersonalBest` only overwrites on strictly faster non-Free-Run finishes. |
| **`ValheimFlood.Tests`** | `StarterRaftAndBasinCaptureTests.cs` | 1. Verifies exact costs & compositions: `pine_skiff` (`250g`, Round 1+), `corewood_barge` (`440g`, Round 1+), `marble_citadel` (`760g`, Round 2+ only), `emergency_liferaft` (`80g`).<br>2. All 4 starter raft templates produce `IsAfloat == true` (`NetBuoyancy > 0`) when fed into `RaftStructuralGraph`.<br>3. Auto `80g` life-raft safety net triggers ONLY when `PieceCount == 0 && TeamGold >= 80`, deducts `80g`, and skips teams with `>= 1` piece or `< 80g`.<br>4. `BasinCaptureSerializer` detects dry-dock `(±22, ±22)` `8.5m` bay intrusions, strips them cleanly when `autoClearBays == true`, and passes `BasinBlueprintParser.ValidateBlueprint`. |
| **`ValheimFlood.Tests`** | `BoilingTideAndNavalTwistsTests.cs` | 1. **Boiling Tide Immunity:** `BoilingTideRules.ComputeScaldDamage("blackmarble_floor", ...)` returns `0f` (100% immune) in `AshlandsCaldera` and `SuddenTideOvertime`.<br>2. `BoilingTideRules.ComputeScaldDamage("wood_floor", ...)` returns `5f` HP/s when at/below waterline (`PosY <= waterY + 1.2f`) and `0f` when elevated above waterline.<br>3. Boiling Tide returns `0f` for all pieces when `EnableBoilingScaldTide == false`.<br>4. Maelstrom current math applies orbital tangential boost to intact ships and `2.8x` inward drag + `60 DPS` eye crush to `0/2` Mast or `0%` Rudder ships.<br>5. Leviathan barnacle payout awards `+125g` + `+1` Basalt charge; `FloodBalanceConfig` JSON round-trips all 22 new Track 3/4 fields cleanly. |
| **`ValheimTTT.Tests`** | `FramingVialAndTwistsV35Tests.cs` | 1. **Framing Vial DNA Decay:** After framing Innocent `I` and killing victim `V` at `t = 100s`, `DnaTracker.ResolveTrackedSteamId(corpseUid, 100f)` and `t = 139.9f` return `I` (framed Innocent).<br>2. At `t = 140.0f` (`>= 40s` spoof window) and `t = 155.0f`, `ResolveTrackedSteamId` transitions to `T` (true killer Traitor)!<br>3. Framing arm window expires after `45s` if Traitor makes no kill; framing does not leak into any ZDO key.<br>4. **Tar + Fire Combo:** Tar puddle alone deals `0` HP damage and applies `0.65x` slow; intersecting `FireBomb`/`FlareGun`/`FireJetBurst` triggers `45` burst + `12 DPS` burn.<br>5. **Pocket Portals:** Enforces `4`-transit cap, `25s` lifetime, and `1.5s` per-entity bounce cooldown.<br>6. **Hearth Rested Hub:** Requires `>= 2` Vikings within `4.5m` of lit hearth for `6.0s` without PvP damage; grants `+15%` stamina regen & `+4m` fog pierce.<br>7. `TttBalanceConfig` round-trips all new v3.5.0 twist toggles cleanly. |
| **`ValheimPropHunt.Tests`** | `ExpansionsV16Tests.cs` | 1. **Footprint Weather & Drying:** Sheds footprints in `Thunderstorm`/`Blizzard`/`MistyFog`, suppresses in `Clear`, grants instant immunity for fire-source props (`piece_brazierfloor01`) and `12s` dry buff within `4m` of lit hearth.<br>2. **Mirage Swap (`[Alt+X]`):** Validates active decoy within `35m`, swaps `(pos, yaw)` atomically, enforces `15s` cooldown.<br>3. **Dvergr Recon Bell:** Shivers Hiders within `11m`, grants each affected Hider `+35%` Forsaken Surge, enforces `35s` global cooldown.<br>4. **Tactical Radar Math & Privacy:** `WorldToPixel` stays clamped `[0..127]`, and Seeker radar filter produces `0` Hider pips.<br>5. `PropHuntBalanceConfig` round-trips all new v1.6.0 twist toggles cleanly. |

---

### C3. Recommended Parallel Implementation Waves (Strict Non-Overlapping Ownership)

Execute per mod in isolated parallel subagent waves (`invoke_subagent`), keeping `Plugin.cs`, `.csproj`, final `dotnet build -c Release`, `dotnet test`, Thunderstore packaging, and `scripts/verify-coexistence.py` in the coordinator:

- **Wave 1 — `ValheimFlood v1.1.0`:**
  - *Agent F1 (Audio/Radar/Polish):* `FloodAtmosphereController.cs`, `FloodSpatialAudioVfx.cs`, `FloodTacticalRadar.cs`
  - *Agent F2 (Starter Rafts & Capture):* `StarterRaftCatalog.cs`, `BasinCaptureSerializer.cs`, `FloodBasinCaptureService.cs`
  - *Agent F3 (Naval Twists):* `FloodLeviathanController.cs`, `BoilingTideRules.cs`, Maelstrom + Yardarm/Harpoon + Flotsam/Gjall + Wind Squalls integration
  - *Agent F4 (Config/UI/Tests):* `FloodBalanceConfig.cs` v2 fields, `[F7]`/`[N]` UI updates, `StarterRaftAndBasinCaptureTests.cs`, `BoilingTideAndNavalTwistsTests.cs`, `HookCheckTests.cs` additions
- **Wave 2 — `ValheimDeathrun v1.1.0`:**
  - *Agent D1 (Camera/Killcam/Radar):* `DeathrunSpectatorCameraPatches.cs`, `DeathrunKillcamController.cs`, `DeathrunAtmosphereController.cs`, `DeathrunTacticalRadar.cs`
  - *Agent D2 (Sign Capture & PB Ghost):* `CourseSignTagParser.cs`, `DeathrunCourseCaptureService.cs`, `DeathrunGhostData.cs`, `DeathrunGhostController.cs`
  - *Agent D3 (Mythic Twists):* `AsksvinSkyJoust` / Lava Rodeo (`Sadle` + `Tameable`), `DeathrunSiegeWardController.cs` (`ShieldGenerator` + Wave 4 Herald), `DeathrunMythicVisuals.cs` (`Valkyrie` + `Hugin`/`Munin` + `SE_Demister`)
  - *Agent D4 (Config/UI/Tests):* `DeathrunBalanceConfig.cs` v2 fields, `[F8]` UI + `RoundEnd` awards & `[1]-[4]` vote, `CourseSignTagParserTests.cs`, `DeathrunGhostSerializerTests.cs`, `HookCheckTests.cs` additions
- **Wave 3 — `ValheimPropHunt v1.6.0`:**
  - *Agent P1 (Audio/Radar):* `PropHuntAtmosphereController.cs`, `PropHuntTacticalRadar.cs`
  - *Agent P2 (Twists):* `PropHuntFootprintController.cs`, Mirage Swap (`[Alt+X]`) + Beehive Booby-Decoys in `HiderAbilityController.cs`, `DvergrReconBell.cs`
  - *Agent P3 (Config/UI/Tests):* `PropHuntBalanceConfig.cs` v2 fields, `[F4]` toggles, `ExpansionsV16Tests.cs`, `HookCheckTests.cs` additions
- **Wave 4 — `ValheimTTT v3.5.0`:**
  - *Agent T1 (Audio/Radar):* `TttAtmosphereController.cs`, `TttTacticalRadar.cs`
  - *Agent T2 (Shop & Social Twists):* `BifrostPortalController.cs`, `TarFlaskController.cs`, `DnaTracker.cs` Framing Vial decay, `HearthSocialHubController.cs`
  - *Agent T3 (Config/UI/Tests):* `TttBalanceConfig.cs` v2 fields, `[F6]` + `BuyMenuModal.cs` toggles, `FramingVialAndTwistsV35Tests.cs`, `HookCheckTests.cs` additions
- **Wave 5 — Suite Verification Gate (Coordinator):**
  - Run `./scripts/party-mods.sh build --mod all`, `./scripts/party-mods.sh test --mod all`, `./scripts/party-mods.sh verify-coexistence`, and `./scripts/party-mods.sh package --mod all`.
