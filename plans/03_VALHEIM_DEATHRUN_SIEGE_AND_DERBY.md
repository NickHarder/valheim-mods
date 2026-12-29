# Milestone 3 & 4 Engineering Plan — `ValheimDeathrun v1.0.0` & 4-Mod Workspace Unification

> **Plan Path:** `/Users/nharder/Desktop/Games/valheim-mods/plans/03_VALHEIM_DEATHRUN_SIEGE_AND_DERBY.md`  
> **Target Mod:** `ValheimDeathrun` (`v1.0.0`) — *Loki's Gauntlet (GMod Deathrun), Draugr Barricade Siege (GMod Zombie Survival), & Ice-Skate Basalt Knockback Derby (GMod MelonBomber / Spleef)*  
> **Submodule & Repo:** `/Users/nharder/Desktop/Games/valheim-mods/valheim-deathrun` -> `https://github.com/NickHarder/valheim-deathrun`  
> **Runtime Baseline:** Valheim 1.0 (`Unity 6000.0.x` Mono, `net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`, `-crossplay` disabled)  
> **Companion Roadmap:** [`plans/MASTER_ROADMAP.md`](./MASTER_ROADMAP.md)

---

## 1. Product Vision & Coexistence Identity

**`ValheimDeathrun v1.0.0`** completes the 4-mod Valheim 1.0 Party Mods Suite by bringing three iconic Garry's Mod party genres into Valheim's native physics, building, grappling, ice-skating, and siege machinery:

1. **Loki's Gauntlet (`DeathrunGameMode.LokisGauntlet`)** — Asymmetric trap-master obstacle course (*GMod Deathrun*). 1–2 players play **Loki** on a transparent sky catwalk pulling glowing rune levers to trigger authentic Valheim 1.0 traps (`piece_drawbridge`, `piece_trap_troll`, `piece_turret`, rolling `TreeLog` / `SnowRoller`, `Incinerator` Thor lightning, Ashlands `Cinder` flame jets) while **Runners** sprint, grapple (`GrapplingPoint`), ice-skate (`Character.m_iceShoes`), and basalt-hop (`BombLava` / `FloatingTerrain`) to the Valhalla End-Portal for a selectable 1v1 Finale Duel (including a human `Catapult` basket launch duel!).
2. **Draugr Barricade Siege (`DeathrunGameMode.DraugrSiege`)** — Co-op barricade & holdout (*GMod Zombie Survival*). Survivors spend `60s` of daylight nailing destructible `WearNTear` planks, shields, tables, and `piece_trap_troll` spikes across a Viking Meadhall before `EnvMan` plunges the sky arena into a `180s` midnight storm with escalating AI undead waves **plus** eliminated players respawning as playable Undead classes (`Fast Draugr`, `Venom Oozer`, `Fenring Leaper`, `Siege Brute`), culminating in a `25s` Valkyrie Bifrost Extraction run.
3. **Ice-Skate & Basalt Knockback Derby (`DeathrunGameMode.KnockbackDerby`)** — Fast `90s` rounds (*GMod MelonBomber / Spleef*) on a multi-tier crumbling `WearNTear` (`MaterialType.Ice` & `MaterialType.Ashstone`) grid suspended over a lethal Ashlands lava pit, combining `Character.m_iceShoes` carving, cross-blast `BombSiege` MelonBombs with pickup powerups, knockback hammers & `SpearChitin` harpoons, and a clutch single-use `BombLava` emergency `FloatingTerrain` tile.

### 1.1 Non-Negotiable 4-Mod Coexistence Contract

Every constant below is statically enforced by `ValheimDeathrun.Tests` and the root `scripts/verify-coexistence.py` verifier:

| Contract Field | Exact Required Value | Enforcement Mechanism |
|---|---|---|
| **BepInEx GUID** | `com.nharder.valheimdeathrun` | `[BepInPlugin("com.nharder.valheimdeathrun", "ValheimDeathrun", "1.0.0")]` |
| **Plugin Assembly / Namespace** | `ValheimDeathrun.dll` / `ValheimDeathrun` | `src/ValheimDeathrun/ValheimDeathrun.csproj` |
| **AppDomain Mutex Key** | `"ValheimPartyMods.ActiveGamemode"` | `AppDomain.CurrentDomain.GetData` / `SetData` |
| **AppDomain Mutex Token** | `"Deathrun"` | Distinct from `"PropHunt"`, `"TTT"`, `"Flood"` |
| **Chat / Console Prefix** | `/dr` and `dr_*` | Chat input patch + Jötunn `CommandManager` |
| **Sky Sector Origin (SE)** | `(4096f, 5600f, -4096f)` (`CourseCenterX = 4096f`, `CourseAltitudeY = 5600f`, `CourseCenterZ = -4096f`) | `>= 8,192m` (`128` zones) from Prop Hunt `(4096, 4096)` and TTT `(-4096, -4096)`; `11,585.2m` (`181` zones) from Flood `(-4096, 4096)`; `5,792.6m` (`90.5` zones) from `(0, 0)` |
| **RPC Prefix** | `DR_*` (all `ZRoutedRpc` registrations & invocations) | Verified by `verify-coexistence.py` + `HookCheckTests` |
| **ZDO Key Prefix** | `dr_*` (all custom `ZDO` key strings) | Verified by `verify-coexistence.py` + `HookCheckTests` |
| **Default Hotkeys (4)** | `MenuKey = KeyCode.F8`, `ScoreboardKey = KeyCode.F9`, `ActionKey = KeyCode.L`, `SecondaryKey = KeyCode.Semicolon` | Zero overlap with Prop Hunt (12), TTT (10), and Flood (4) = **30 unique hotkeys, 0 collisions** |
| **World Safety** | Zero terrain deformation; non-persistent ZDO tags `dr_course_piece` & `dr_barricade_piece`; pre-match character snapshot + `Game.SavePlayerProfile(bool, bool)` block; full `EnvMan` & physics restore | `CharacterSnapshotService` + `DeathrunCourseManager` ownership-claiming ZDO sweep + `DeathrunCombatFirewall` |

### 1.2 Zero World Corruption & Clean Restore Protocol

1. **Character Sandboxing (`CharacterSnapshotService`)**:
   - Before teleporting any player into the SE sky quadrant `(4096, 5600, -4096)`, snapshot: world position, rotation, inventory items (deep-cloned `ItemData` descriptors: prefab name, stack, quality, variant, crafterID, crafterName, equipped state, gridPos), health/stamina/eitr, active food timers, and `Character` physics baseline (`m_iceShoes`, `m_airControl`, `m_jumpForce`, `m_jumpForceForward`, `m_pushForceScale`).
   - Persist a crash-recovery backup JSON under `BepInEx/config/ValheimDeathrun/Snapshots/<SteamId64>.snapshot.json` (deleted on clean restore; auto-restored if a player rejoins after an Alt-F4/crash).
   - While `DeathrunState.IsLocalPlayerInMatch` is true, Harmony prefixes block:
     - `Game.SavePlayerProfile(bool setLogoutPoint, bool isFromRpc)` -> `return false;`
     - `Skills.OnDeath()` -> `return false;`
     - `Player.CreateTombStone()` -> `return false;`
2. **Ephemeral Sky ZDO Lifecycle (`DeathrunCourseManager`)**:
   - Every arena piece, trap rig, rune lever, catapult, incinerator, ballista, and siege barricade is tagged immediately upon spawn with `zdo.Set(DeathrunZdoKeys.HashCoursePiece, true)` (or `HashBarricadePiece` for player-nailed siege structures) plus `HashCourseInstanceId`.
   - Between rounds, on abort, on host disconnect, and via startup orphan sweep (scanning `Y >= 5450f` in the SE quadrant `X >= 2500f && Z <= -2500f`), the server claims ownership (`zdo.SetOwner(ZDOMan.GetSessionID())`) and destroys every tagged ZDO via `ZDOMan.instance.DestroyZDO(zdo)` (`UpgradeWorld` pattern).
   - Static decorative course geometry that does not require damage/network state uses visual-only instantiation (`ZNetView.m_forceDisableInit = true` inside an inactive parent transform, stripping `ZNetView`/`ZSyncTransform`/`Piece`/`WearNTear`) to stay strictly under Valheim's `64m x 64m` zone ZDO bandwidth budget.
3. **`EnvMan` & Physics Restoration**:
   - `EnvMan.SetForceEnvironment(...)` is strictly cleared (`EnvMan.instance.SetForceEnvironment("")`) when transitioning back to Lobby or exiting the match.
   - `Character.m_iceShoes = false` and cached `m_airControl` / `m_jumpForce` / `m_jumpForceForward` are explicitly restored in `finally` blocks on death, round end, lobby exit, and `Plugin.OnDestroy()`.

---

## 2. Verified Valheim 1.0 CIL API Reference (Direct `assembly_valheim.dll` Audit)

All signatures below were verified directly via `Mono.Cecil 0.11.6` against `.valheim-server/valheim_server_Data/Managed/assembly_valheim.dll`. Every subagent MUST code strictly to these exact signatures:

| Valheim 1.0 Type | Verified Fields & Methods | Usage in `ValheimDeathrun` |
|---|---|---|
| `Hoverable` (interface) | `string GetHoverText()`, `string GetHoverName()`, **`float GetHoverOffset()`** *(returns `Single`, NOT `Vector3`!)* | Implemented by `LokiTrapLever`, `ArsenalResupplyCrate`, `ValhallaFinalePortal`, `ValkyrieExtractionPortal`, and `DerbyPowerupPickup`. |
| `Interactable` (interface) | `bool Interact(Humanoid user, bool hold, bool alt)`, `bool UseItem(Humanoid user, ItemData item)` | Implemented on rune levers, arsenal crate, and extraction/finale portals. |
| `GrapplingPoint` (`MonoBehaviour`) | Enum `GrapplingMethod { OneBoost, ConstantVelocity }`; fields `m_pullForce`, `m_distanceForceMultiplier`, `m_closeBreakDist`, `m_closePullDist`, `m_maxLength`, `m_jumpOnDone`, `m_repellingAirControl`, `m_attachPoint`, `m_lineRenderer`; methods `CanAttach(GameObject)`, `Activate(Character)`, `Pull()`, `Deactivate()`, `Break(bool early)` | Native Valheim 1.0 Runner grapple anchors in `LokisGauntlet` (`[L]` or LMB hook cast attaches player to nearest valid anchor in aim cone). |
| `Character` | Fields `bool m_iceShoes`, `float m_airControl`, `float m_jumpForce`, `float m_jumpForceForward`, `Vector3 m_pushForce`, `float m_pushForceScale`; methods `ApplyPushback(Vector3 dir, float pushForce)`, `ApplyPushback(HitData hit)`, `Stagger(Vector3 forceDirection)`, `RPC_Stagger(long sender, Vector3 forceDirection)`, `Damage(HitData hit)`, `Message(MessageType type, string msg, int amount, Sprite icon, bool log)` **(5 args!)**, `TeleportTo(Vector3 pos, Quaternion rot, bool distantTeleport)` | Ice-skating glacier speedways & Knockback Derby (`m_iceShoes = true`), parkour air control, knockback impulses, 5-arg HUD messages, instant sky teleports (`distantTeleport: false`). |
| `Player` | `CreateTombStone()`, `OnDeath()`, `TeleportTo(Vector3, Quaternion, bool)`, `Message(MessageType, string, int, Sprite, bool)` | Sandbox death firewall, respawn to checkpoint or Undead class, instant teleports. |
| `Game` | `SavePlayerProfile(bool setLogoutPoint, bool isFromRpc)` | Exact 2-arg Harmony prefix target for zero-corruption sandboxing. |
| `Skills` | `OnDeath()` | Harmony prefix blocking skill drain during active Deathrun matches. |
| `Trap` (`MonoBehaviour`) | Enum `TrapState { Unarmed, Armed, Active }`; fields `m_AOE`, `m_rearmCooldown`, `m_triggeredByEnemies`, `m_triggeredByPlayers`, `m_forceStagger`, `m_startsArmed`, `m_nview`; methods `IsArmed()`, `IsActive()`, `IsCoolingDown()`, `RequestStateChange(TrapState)`, `TriggerTrap()`, `UpdateState(TrapState)`, `float GetHoverOffset()` | `TrollSpringTrap` archetype & Draugr Siege doorway spike defenses. |
| `Turret` (`MonoBehaviour`) | Fields `m_targetPlayers`, `m_targetEnemies`, `m_targetTamed`, `m_maxAmmo`, `m_ammoType`, `m_viewDistance`, `m_attackCooldown`, `m_attackWarmup`, `m_turnRate`; methods `RPC_AddAmmo(long, string)`, `RPC_SetTarget(long, ZDOID)`, `ShootProjectile()`, `HasAmmo()`, `GetAmmo()` | `DvergrBallistaVolley` trap archetype (`m_targetPlayers = true`, `m_targetEnemies = false`, 5s burst ammo injection then disarm). |
| `TreeLog` (`MonoBehaviour`) | Fields `Rigidbody m_body`, `float m_health`, `ZNetView m_nview`; methods `Damage(HitData)`, `Destroy(HitData, bool)` | `RollingCrushers` timber log ramp avalanche (`m_body.AddForce(...)` down sloped lanes). |
| `SnowRoller` (`MonoBehaviour`) | Fields `m_weightGain`, `m_scaleGain`, `m_maxSnowballSize`, `Rigidbody m_rigidbody`, `ZNetView m_netView`; methods `Grow(float value)`, `UpdateSnowInteraction()` | `RollingCrushers` Valheim 1.0 Deep North growing snowball variant on `DeepNorthGlacierRun`. |
| `Incinerator` (`MonoBehaviour`) | Fields `GameObject m_lightingAOEs`, `Animator m_leverAnim`, `EffectList m_leverEffects`, `ZNetView m_nview`, `bool isInUse`; methods `RPC_RequestIncinerate(long, long)`, `Incinerate(long)`, `StopAOE()` | `ThorObliteratorStrike` choke-platform lightning strike after `1.2s` telegraph glow. |
| `Cinder` (`MonoBehaviour`) | Fields `m_firePrefab`, `m_gravity`, `m_drag`, `m_spread`, `m_vel`, `m_nview`; methods `Setup(Vector3 vel, int spread)`, `DestroyNow()` | `AshlandsFlameJet` timed flame bursts across narrow sky beams. |
| `Catapult` (`MonoBehaviour`) | Fields `SphereCollider m_launchCollectArea`, `float m_preLaunchForce`, `float m_launchForce`, `GameObject m_arm`, `Transform m_shootPoint`; methods `Shoot()`, `RPC_Shoot(long)`, `Release()`, `CollectLaunchCharacters()`, `LaunchCharacters()` | Valhalla End-Portal 1v1 Finale Option #2 (*Human Catapult Basket Launch Duel*). |
| `FloatingTerrain` (`MonoBehaviour`) | Fields `Rigidbody m_body`, `BoxCollider m_collider`, `m_waveFreq`, `m_waveAmp`, `m_padding`; methods `UpdateTerrain()`, `FixedUpdate()` | `BombLava` emergency basalt stepping-stones in `LokisGauntlet` and clutch save platforms in `KnockbackDerby`. |
| `WearNTear` (`MonoBehaviour`) | Enum `MaterialType { Wood, Stone, Iron, HardWood, Marble, Ashstone, Ancient, Ice, Timberwood }`; fields `m_health`, `m_materialType`, `m_noRoofWear`, `m_noSupportWear`, `m_ashDamageImmune`, `m_burnable`, `m_onDestroyed`, `m_onDamaged`; methods `Repair()`, `RPC_Repair(long)`, `RPC_HealthChanged(long, float)`, `Damage(HitData)` | Destructible `DraugrSiege` barricades (wood planks/shields/tables repaired with `[L]`) and crumbling `KnockbackDerby` `MaterialType.Ice` / `MaterialType.Ashstone` tiles (with `m_noSupportWear = true` so sky tiles don't collapse prematurely before bomb hits). |
| `Door` (`MonoBehaviour`) | Fields `m_animator`, `m_nview`, `m_canNotBeClosed`; methods `SetState(int)`, `Open(Vector3)`, `RPC_UseDoor(long, bool)` | `DrawbridgeDrop` (`piece_drawbridge` / hinged floor drop panels) with `4s` reset. |
| `EnvMan` | `SetForceEnvironment(string env)`, `GetCurrentEnvironment()` | Daylight Fortify (`"Clear"`) -> Midnight Storm Siege (`"ThunderStorm"` / `"Crypt"` night override), Ashlands haze, Deep North aurora; cleanly reset to `""` on match end. |
| `Aoe` (`MonoBehaviour`) | Fields `m_damage`, `m_attackForce`, `m_knockBackForce`, `m_statusEffect`; methods `Setup(...)`, `OnHit(Collider, Vector3)` | Cross-shaped MelonBomb blast hit volumes and Thor lightning damage volumes. |
| `ZInput` | `GetJoyRightStickX()`, `GetJoyRightStickY()` *(parameterless in 1.0.14+)* | Spectator orbit camera right-stick support without legacy `bool` arg. |
| `ZNet` / `GUIManager` | `ZNet.instance.IsServer()`, `GUIManager.IsHeadless()`, `ZRoutedRpc.Everybody` (`0L`), `peer.m_socket.GetHostName()` (`"Steam_<id64>"`) | Authority gating, headless safety, broadcast RPCs, normalized SteamID64 keys. |

> **Critical NetStandard Guardrail:** Never use `System.Collections.Generic.Queue<T>` in `ValheimDeathrun` source files if `UseValheimNetStandard` or cross-forwarded `netstandard.dll` assemblies are referenced; use `List<T>` (FIFO index or ring buffer) everywhere for maximum runtime stability.

---

## 3. Game Modes Specification (All 3 Modes)

### 3.1 Mode 1 — `DeathrunGameMode.LokisGauntlet` (Classic GMod *Deathrun*)

#### Core Round Loop
- **Phases (`DeathrunPhase`)**: `Lobby` -> `Prep` (`8s` role assignment, course load, Loki teleports to elevated glass/iron-grate catwalk, Runners spawn behind start gate; optional **Free-Run Vote** prompt for Loki) -> `Running` (`240s` default) -> `FinaleSelect` (`12s` first Runner picks 1 of 4 duel rooms at Valhalla End-Portal) -> `FinaleDuel` (`60s` 1v1 arena fight; spectators watch from overhead gallery) -> `RoundEnd` (`10s` scoreboard + PB times) -> auto-chain or `Lobby`.
- **Role Assignment**:
  - `1` Loki Trapmaster for `1–7` players; `2` Loki Trapmasters for `8+` players (configurable via `LokiRatioThreshold` in `DeathrunBalance.json`).
  - Anti-repeat Loki queue guarantees fair rotation; hosts can also force solo practice (`1` human Runner vs **AI Loki TrapBot**, or `1` human Loki vs **AI Runner Bots**).
- **Loki Catwalk & Trap Controls**:
  - Loki sprints along a parallel glass/iron-grate catwalk (`+6m` above and `8m` offset beside the runner lane) with boosted catwalk move speed (`LokiCatwalkSpeedMultiplier = 1.45f`) so Loki stays ahead of the pack.
  - Each trap station has a physical glowing rune lever (`LokiTrapLever : MonoBehaviour, Hoverable, Interactable`) showing trap name, ready/cooldown/spent state, and hotkey hint.
  - Loki activates traps either by pressing vanilla **`[E]`** (`Interact`) up close OR quick-firing **`[L]`** (`ActionKey`) while aiming within `14m` of a lever (raycast cone).
  - **Fairness Rules**: Each trap has an explicit server-enforced `TriggerCooldownSec` (or `SingleUsePerRound = true` flag for lethal traps) and a visible `TelegraphSeconds` warning flash so skilled runners can bait traps.
  - **Free-Run Vote**: During `Prep` or via `/dr freerun`, Loki can declare a **Free-Run** — disables all traps for the round, awards Runners a flat race to the End-Portal, and guarantees a melee *Viking Knife Pit* or *Crowbar Shove* finale.

#### 6 Authentic Valheim 1.0 Trap Archetypes (`TrapArchetype`)

| # | Archetype Enum | Native Valheim 1.0 Mechanics | Telegraph | Active Window | Cooldown / Reset |
|---|---|---|---|---|---|
| 1 | `DrawbridgeDrop` | Drops `piece_drawbridge` / hinged `WearNTear` deck floor segments (`Door.SetState` + collider disable / hinged rotation drop) exposing the `Y = 5600m` sky void (`KillFloorY = 5560f`). | `0.45s` warning shudder + yellow rune glow | `4.0s` open gap | Restores deck after `4.0s`; `12.0s` lever cooldown |
| 2 | `TrollSpringTrap` | Arms and snaps clusters of `piece_trap_troll` (`Trap` component with `m_triggeredByPlayers = true`, `m_forceStagger = true`, `RequestStateChange(TrapState.Armed)` / `TriggerTrap()`). | `0.35s` metallic clank + red rune ring | Instant snap + `2.5s` bleed/stagger | `14.0s` cooldown (auto-rearms) |
| 3 | `DvergrBallistaVolley` | Activates paired `piece_turret` (`Turret`) tracking ballistas lining a bridge corridor (`m_targetPlayers = true`, `m_targetEnemies = false`, injects `TurretBoltWood` via `RPC_AddAmmo`, reduced `m_attackCooldown = 0.9f`). | `0.8s` bowstring crank SFX + laser sightline | `5.0s` tracking volley burst | Disarms (`m_targetPlayers = false`) after `5.0s`; `16.0s` cooldown |
| 4 | `RollingCrushers` | Releases downhill rolling `TreeLog` trunks (`m_body.AddForce`) on `BifrostRun` / `AshlandsForgeRun`, OR Valheim 1.0 Deep North **`SnowRoller`** boulders (`m_rigidbody` + periodic `Grow(0.35f)` scaling up to `m_maxSnowballSize`) on `DeepNorthGlacierRun`! Contact applies lethal knockback (`ApplyPushback`) + stagger. | `0.6s` horn blast + release gate drops | `7.5s` downhill roll before sky-void despawn | `15.0s` cooldown |
| 5 | `ThorObliteratorStrike` | Fires an `Incinerator` Thor lightning AOE (`Incinerator.m_lightingAOEs` + `Aoe` blast) across a central choke platform. | **`1.2s` crackling blue-gold sky pillar telegraph** before strike! | `0.8s` lethal lightning strike | Single-use or `22.0s` cooldown (configurable) |
| 6 | `AshlandsFlameJet` | Ignites synchronized `Cinder` fire-jet streams (`Cinder.Setup(vel, spread)`) + fire `Aoe` jets horizontally across narrow stone balance beams. | `0.7s` orange vent hiss + ember particles | `3.5s` continuous flame jet | `11.0s` cooldown |

#### Runner Movement, Checkpoints, Speedrun PB & Finale Selector
- **Parkour Physics**: Tuned `Character.m_airControl = 0.65f` (up from vanilla `0.3f`), crisp bunny-hop preservation on landing, zero stamina starvation while sprinting/jumping (`SE_Stats` buff with `ModifyRunStaminaDrain` & `ModifyJumpStaminaUsage` scaled by `DeathrunBalanceConfig.RunnerStaminaCostMultiplier`).
- **Native Valheim 1.0 `GrapplingPoint` Anchors**: Overhead golden anchor rings placed over wide sky chasms. Looking toward an anchor within `24m` displays a grapple reticle; pressing **`[L]`** (`ActionKey`) or LMB grapple-cast invokes `GrapplingPoint.Activate(player)` with tuned `m_pullForce`, `m_repellingAirControl`, and `m_jumpOnDone` for smooth Tarzan-style momentum swings.
- **Native `m_iceShoes` Glacier Speedways**: Entering an `IceSpeedwayZone` toggles `player.m_iceShoes = true`, letting Runners carve high-speed slalom turns across frozen sky ramps (`DeepNorthGlacierRun` & `BifrostRun`). Exiting restores `m_iceShoes = false`.
- **`BombLava` Basalt Stepping-Stones**: In Ashlands lava-trough sections (`AshlandsForgeRun`), Runners receive recharging `BombLava` charges that spawn temporary `FloatingTerrain` basalt platforms (`8s` lifetime before sinking) to cross molten gaps.
- **Configurable Checkpoint Lives**:
  - `CheckpointLives = 0` -> Classic hardcore 1-life Deathrun (death moves Runner to spectator camera; `[;]` cycles live targets).
  - `CheckpointLives = 1..3` -> Party mode! Reaching glowing Bifrost Checkpoint Gates saves respawn progress and decrements lives on death.
- **Live Speedrun Timer & Personal Best Leaderboard**:
  - Millisecond split timer displayed on HUD with live delta (`-0.42s` green / `+1.15s` red) against the player's local & server PB persisted in `BepInEx/config/ValheimDeathrun/PersonalBests.json` per course.
- **Valhalla End-Portal 1v1 Finale Duel Selector (`DeathrunFinaleMode`)**:
  - First Runner to touch `ValhallaFinalePortal` halts all course traps, teleports remaining Runners to the spectator ring, and opens `DeathrunFinaleVoteModal` (`12s` countdown, default random if unpicked):
    1. **`CrowbarShoveBridge`**: Narrow `3m`-wide sky bridge; both duelists wield high-knockback iron sledges (`ApplyPushback` boosted `2.4x`), zero weapon damage — win by shoving opponent into the void!
    2. **`CatapultBasketDuel`**: Twin opposing Valheim 1.0 **`Catapult`** rigs (`Catapult.CollectLaunchCharacters()` / `LaunchCharacters()`); players dive into baskets or fire siege rocks to knock the rival's catapult platform apart or launch them sky-high into an airborne ring-out!
    3. **`InstagibArbalest`**: Low-cover pillars; both duelists wield 1-shot-kill Arbalests (`CrossbowArbalest` with `999f` PvP hit override and fast `1.4s` reload).
    4. **`VikingKnifePit`**: Circular octagon pit; both duelists get matching Silver Knives + `100` HP + boosted sprint & dodge speed for pure melee skill.

#### AI Bots (Solo & Low-Player Support)
- **AI Loki TrapBot (`DeathrunBotController`)**: Patrols the Loki catwalk matching the leading Runner's progress coordinate, evaluates Runner entry into each trap's trigger box, applies human-like reaction delay (`BotLokiReactionDelaySec`, default `0.28s`, tunable in Balance Studio) and trigger probability so a solo player can practice courses against an intelligent trapmaster.
- **AI Runner Bots**: Spawned when a solo player chooses to play Loki (`/dr practice loki` or `[F8]` Practice tab). Navigate course waypoints (`CourseWaypoint` chain in `.traps.json`), jump gaps, hesitate/bait before armed traps, and race to the Valhalla portal.

#### 3 Built-In Embedded Deathrun Sky Courses (Plus 2 Mode Arenas = 5 Total Blueprints)
Every blueprint lives in `src/ValheimDeathrun/Arena/DefaultCourses/` as an `EmbeddedResource` paired with a JSON entity sidecar (`.traps.json`) defining spawn pads, Loki catwalk nodes, trap triggers, grapple anchors, ice zones, checkpoints, and waypoints:
1. **`BifrostRun.blueprint` + `BifrostRun.traps.json`**: Bright rainbow-timber & black-marble Valheim skyway. Features `DrawbridgeDrop`, `TrollSpringTrap`, `DvergrBallistaVolley`, `RollingCrushers` (`TreeLog`), `ThorObliteratorStrike`, 3 `GrapplingPoint` chasms, and 2 checkpoints.
2. **`AshlandsForgeRun.blueprint` + `AshlandsForgeRun.traps.json`**: Grausten & Flametal volcanic foundry gauntlet suspended above molten craters. Heavy on `AshlandsFlameJet` (`Cinder`), `ThorObliteratorStrike`, `DrawbridgeDrop`, and `BombLava` (`FloatingTerrain`) stepping-stone pools.
3. **`DeepNorthGlacierRun.blueprint` + `DeepNorthGlacierRun.traps.json`**: Ice-blue crystal sky slalom built for Valheim 1.0's **`m_iceShoes`** speedways, growing **`SnowRoller`** snowball ramps (`RollingCrushers`), `DvergrBallistaVolley`, and long `GrapplingPoint` glacier vaults.

---

### 3.2 Mode 2 — `DeathrunGameMode.DraugrSiege` (GMod *Zombie Survival* — Barricade & Holdout)

#### Arena & Two-Phase Survival Loop
- **Arena**: `MeadhallHoldout.blueprint` + `MeadhallHoldout.traps.json` — A spacious two-story fortified Viking Meadhall on a sky crag with 6 breachable entryways (2 main double-doors, 3 ground-floor windows, 1 cellar hatch), an upstairs choke loft, an interactive **Arsenal Resupply Chest**, and a courtyard **Valkyrie Bifrost Extraction Portal** pad (sealed until extraction).
- **Phase 1 — `Fortify` (`60s` Daylight, `EnvMan.SetForceEnvironment("Clear")`)**:
  - All players start as **Survivors** with a Siege Hammer, starter loadout (Silver Sword / Draugr Fang / Buckler or selectable kit from the Arsenal Chest), and a configurable **Nail Budget** (`200` nails/player, tunable in `DeathrunBalance.json`).
  - Survivors nail destructible `WearNTear` barricade pieces across windows, doorways, and stairwells using a curated fast-build palette (`dr_barricade_piece` ZDO tag, `m_noSupportWear = true` so angled window planks stay nailed without vanilla terrain support):
    - `wood_wall` / `wood_floor_1x1` Plank Barricade (`15` nails, `320` HP)
    - `wood_beam_26` Cross-Brace (`10` nails, `240` HP)
    - `piece_table_oak` / `itemstand_shield` Heavy Shield Wall (`25` nails, `520` HP)
    - `piece_trap_troll` Doorway Spike Trap (`35` nails, `180` HP + stagger)
    - `piece_sharpstakes` Outer Cheval-de-Frise (`20` nails, `260` HP + thorn damage)
  - Pressing **`[L]`** (`ActionKey`) while aiming at a damaged barricade piece repairs `+80` HP for `8` nails (server-validated, invokes `WearNTear.Repair()` / health sync + hammer spark SFX).
- **Phase 2 — `Siege` (`180s` Midnight Storm, `EnvMan.SetForceEnvironment("ThunderStorm")`)**:
  - Darkness falls; `4` escalating undead waves spawn around the Meadhall perimeter:
    - Wave 1 (`0–45s`): **Draugr** + **Draugr Archers**
    - Wave 2 (`45–90s`): **Draugr Elites** + **Oozers** (poison cloud on death)
    - Wave 3 (`90–135s`): **Fenrings** (high-leap window flankers) + **Draugr Elites**
    - Wave 4 (`135–180s`): **Siege Trolls** (massive barricade-splintering slams) + mixed horde
  - **Playable Undead Respawn (Classic GMod *Zombie Survival* Infection)**:
    - Any Survivor killed during `Siege` respawns after `5s` at the perimeter graveyard as a **Player Undead** (selectable via `[;]` cycle before spawn or quick bar):
      1. **`FastDraugr`**: `1.35x` move speed, rapid claw slashes, `90` HP, bonus lunge jump.
      2. **`VenomOozer`**: `140` HP, explodes on death into a `4m` poison `Aoe` cloud that forces Survivors off barricades.
      3. **`FenringLeaper`**: `120` HP, `1.6x` jump height + air control to scale upper-story windows.
      4. **`SiegeBrute`**: `320` HP, `0.85x` speed, `3.0x` damage multiplier vs `dr_barricade_piece` `WearNTear` planks!
  - All AI and Player Undead physically attack barricades piece-by-piece via `WearNTear.Damage(HitData)` until planks splinter apart.
- **Phase 3 — `Extraction` (`25s` Final Escape)**:
  - At `T = 0s` of `Siege`, a golden Bifrost beam illuminates the courtyard **Valkyrie Bifrost Extraction Portal** (`ValkyrieExtractionPortal : MonoBehaviour, Hoverable, Interactable`).
  - Surviving Vikings must break out of their shattered Meadhall and reach the portal within `25s` to win! If `>= 1` Survivor extracts, **Survivors Win**; if all Survivors fall before extracting, **The Undead Horde Wins**.

---

### 3.3 Mode 3 — `DeathrunGameMode.KnockbackDerby` (GMod *MelonBomber* / *Ice-Skate Spleef*)

#### Arena & Fast `90s` Multi-Tier Loop
- **Arena**: `GlacierDerbyGrid.blueprint` + `GlacierDerbyGrid.traps.json` — Three vertically stacked (`Y = 5624`, `5612`, `5600`) `11 x 11` tile grids (`3m x 3m` tiles, `363` destructible `WearNTear` tiles with `m_noSupportWear = true` alternating `MaterialType.Ice` and `MaterialType.Ashstone`) suspended above a glowing lethal Ashlands lava pit (`KillFloorY = 5584f`).
- **Native `m_iceShoes` Skating Physics**:
  - Every player has `Character.m_iceShoes = true` for the entire Derby round, giving crisp low-friction carving, drift turns, and dramatic knockback slides across the ice grid!
- **`BombSiege` MelonBombs (Cross-Shaped Grid Blast)**:
  - Pressing **`[L]`** (`ActionKey`) drops a pulsing **`BombSiege` MelonBomb** snapped to the player's current grid tile (`2.0s` fuse with escalating tick audio & red glow).
  - On detonation, the server projects a **4-way cardinal cross blast (`+N, -N, +E, -E` up to `BlastRange` tiles, default `2`)** along the tile grid:
    - Shatters every `MaterialType.Ice` tile in the cross immediately (`WearNTear.Damage` lethal hit) and cracks `MaterialType.Ashstone` tiles (2 hits to shatter, visually damaged on hit 1).
    - Chains nearby unexploded MelonBombs instantaneously!
    - Applies heavy radial `Character.ApplyPushback(dir, MelonBombKnockbackForce)` + `Stagger` to players caught in the blast (pushing them sliding toward holes rather than boring instant-kill).
  - **Shattered-Tile Powerup Pickups** (`28%` drop chance on tile break, `DerbyPowerupPickup`):
    - **`ExtraBomb` (`+1` Max Simultaneous MelonBombs, cap `5`)**
    - **`BlastRange` (`+1` Cardinal Cross Range, cap `6`)**
    - **`SkateSpeed` (`+12%` Ice-Skate Acceleration & Top Speed, cap `3` stacks)**
- **Knockback Weapons & Clutch `BombLava` Save**:
  - Every player carries a tuned **Knockback Iron Sledge** (low HP damage, `2.6x` `ApplyPushback`), a **`SpearChitin` Abyssal Harpoon** (yank skating rivals into open holes!), and **1 clutch `BombLava` Basalt Bomb** (press **`[;]`** `SecondaryKey` while falling or stranded to spawn an emergency `FloatingTerrain` basalt landing tile beneath your feet, `10s` lifetime, `1` charge per round!).
- **Sudden Death (`T <= 20s`)**: Outer perimeter ring tiles begin auto-crumbling inward every `2.5s` until **Last Viking Standing** wins (supports `2–12` humans or AI Derby Bots for solo play).

---

## 4. Live Balance Studio (`DeathrunBalance.json`, `/dr profile`, `[F8]` Steppers)

Every combat, physics, trap, siege, and derby tuning knob is externalized into a single strongly-typed, JSON-serializable balance schema hot-reloaded on save and broadcast to all clients over `DR_BalanceSync`:

- **File Path:** `BepInEx/config/ValheimDeathrun/DeathrunBalance.json`
- **Profiles Directory:** `BepInEx/config/ValheimDeathrun/Profiles/<name>.json`
- **Built-In Presets:** `Default` (balanced party), `HardcoreClassic` (`0` checkpoint lives, faster traps, lethal fall/lava), `ChaosParty` (`3` checkpoint lives, `1.5x` knockback, low cooldowns, `+2` starter MelonBombs), `SiegeNightmare` (`120` nails, `1.5x` horde size, `240s` midnight siege).
- **Chat / Console Commands (`/dr` and `dr_*`)**:
  - `/dr start [gauntlet|siege|derby] [course]` — Start selected mode & course (acquires `"ValheimPartyMods.ActiveGamemode" = "Deathrun"`).
  - `/dr stop` — Gracefully end match, restore all snapshots, sweep sky ZDOs, release mutex.
  - `/dr practice [runner|loki|siege|derby]` — Solo/small-group launch with AI bots enabled.
  - `/dr freerun` — Loki toggles Free-Run mode (disables traps for clean race + melee finale).
  - `/dr pb [course]` — Print Personal Best times for the active or specified course.
  - `/dr profile save|load|list|reset <name>` — Manage named `DeathrunBalance.json` profiles live with instant RPC sync!
  - `/dr status` — Print active mode, phase, players, bots, ZDO count, and mutex owner.
- **`[F8]` Host & Live Balance Studio Modal (`DeathrunHostMenuModal`)**:
  - **Tab 1 — Match Setup**: Mode selector (`Loki's Gauntlet` / `Draugr Siege` / `Knockback Derby`), Course selector, Checkpoint Lives (`0–3`), AI Bot count/difficulty, Start / Practice / Stop buttons, Mutex status banner.
  - **Tab 2 — Live Balance Studio**: Categorized rows (*Gauntlet & Traps*, *Runner Physics*, *Draugr Siege*, *Knockback Derby*) with live **`[-]` / `[+]` stepper buttons** + Reset-to-Default + Profile Save/Load dropdown (server-host only; broadcasts `DR_BalanceSync` on every click with `250ms` debounce).
  - **Tab 3 — Leaderboards & Controls**: Per-course Speedrun PB table, round wins, and full 4-hotkey reference (`[F8]`, `[F9]`, `[L]`, `[;]`).

---

## 5. Complete Project File Tree (`valheim-deathrun/`)

```text
valheim-deathrun/
├── .github/
│   └── workflows/
│       └── ci.yml                                  # Build + xUnit + Cecil 1.0 audit + daily AppID 896660 check
├── .gitignore
├── CHANGELOG.md
├── LICENSE
├── NuGet.Config                                    # nuget.org + nuget.bepinex.dev dual feed
├── README.md
├── ValheimDeathrun.sln
├── packaging/
│   ├── icon.png                                    # 256x256 PNG (verified IHDR by unit & coexistence tests)
│   ├── manifest.json                               # UTF-8 no BOM; pinned BepInEx 5.4.2360 + Jotunn 2.30.3
│   └── thunderstore.toml                           # nharder / ValheimDeathrun / 1.0.0
├── scripts/
│   └── package-thunderstore.py                     # Builds POSIX dist/ValheimDeathrun-1.0.0.zip + .sha256
├── src/
│   └── ValheimDeathrun/
│       ├── ValheimDeathrun.csproj                  # net48, pinned NuGet matrix, EmbeddedResource *.blueprint/*.traps.json
│       ├── Plugin.cs                               # Coordinator-wired BepInEx entry, Harmony.PatchAll, lifecycle hooks
│       ├── Core/
│       │   ├── DeathrunEnums.cs                    # DeathrunGameMode, DeathrunPhase, DeathrunRole, TrapArchetype, DeathrunFinaleMode, UndeadClass, DerbyPowerupType
│       │   ├── DeathrunModels.cs                   # State container, RPC/ZDO key constants, AppDomain mutex helpers, CourseDefinition, TrapDefinition, PlayerRecord, PB models
│       │   └── CourseValidationEngine.cs           # Pure-C# static & runtime course/sidecar validator (coordinates, traps, spawns, bounds, waypoints)
│       ├── Config/
│       │   ├── DeathrunConfig.cs                   # BepInEx ConfigFile bindings (F8/F9/L/Semicolon, SE quadrant 4096/5600/-4096, timers)
│       │   ├── DeathrunBalanceConfig.cs            # DeathrunBalance.json schema, validation clamps, FileSystemWatcher hot-reload, JSON serializer
│       │   └── DeathrunProfileManager.cs           # Built-in presets + /dr profile save|load|list|reset <name>
│       ├── Arena/
│       │   ├── DeathrunCourseManager.cs            # Embedded blueprint loader, visual/ZDO piece spawner, ownership-claiming sweep, EnvMan controller, PB persistence
│       │   ├── TrapController.cs                   # LokiTrapLever (3-method Hoverable + Interactable) + all 6 Valheim 1.0 trap archetype executors + telegraph visuals
│       │   └── DefaultCourses/
│       │       ├── BifrostRun.blueprint
│       │       ├── BifrostRun.traps.json
│       │       ├── AshlandsForgeRun.blueprint
│       │       ├── AshlandsForgeRun.traps.json
│       │       ├── DeepNorthGlacierRun.blueprint
│       │       ├── DeepNorthGlacierRun.traps.json
│       │       ├── MeadhallHoldout.blueprint
│       │       ├── MeadhallHoldout.traps.json
│       │       ├── GlacierDerbyGrid.blueprint
│       │       └── GlacierDerbyGrid.traps.json
│       ├── Combat/
│       │   ├── DeathrunMovementAndGadgets.cs       # Parkour air-control, GrapplingPoint casting, m_iceShoes speedways, BombLava FloatingTerrain, BombSiege MelonBomb cross-blast, Siege Hammer/Repair
│       │   ├── DeathrunCombatFirewall.cs           # Harmony patches: SavePlayerProfile(bool,bool), Skills.OnDeath, CreateTombStone, PvP/friendly-fire arbitration, Finale weapon overrides, Undead class stats
│       │   └── CharacterSnapshotService.cs         # Crash-safe pre-match snapshot/restore (inventory, position, physics) + disk recovery JSON
│       ├── Match/
│       │   ├── DeathrunStateMachine.cs             # Server-authoritative state machine for LokisGauntlet, DraugrSiege (waves + playable undead + extraction), and KnockbackDerby (tiles + sudden death)
│       │   ├── DeathrunRpcBus.cs                   # All DR_* ZRoutedRpc registrations, serializers, /dr chat & dr_* console commands
│       │   └── DeathrunBotController.cs            # AI Loki TrapBot, AI Runner Bots, AI Siege Undead Horde director, and AI Derby Bots
│       └── UI/
│           ├── DeathrunHudOverlay.cs               # Speedrun timer/PB delta, trap/grapple reticle, Nail Budget/Wave HUD, MelonBomb/Basalt slots, [F9] scoreboard, spectator banner
│           ├── DeathrunHostMenuModal.cs            # [F8] 3-tab Host & Live Balance Studio modal with [-]/[+] steppers & profile manager
│           └── DeathrunFinaleVoteModal.cs          # Valhalla End-Portal 1v1 Finale Selector modal (4 weapon rooms + countdown)
└── tests/
    └── ValheimDeathrun.Tests/
        ├── ValheimDeathrun.Tests.csproj            # net8.0 + xUnit + Mono.Cecil 0.11.6 + ProjectReference (metadata-only, NEVER Reflection-load game DLLs)
        ├── HookCheckTests.cs                       # Mono.Cecil Valheim 1.0 Harmony target audit, full CIL assembly_* audit, 3-method Hoverable check, zero-Reflection check, DR_/dr_ prefix & hotkey audit
        ├── CourseAndTrapIntegrityTests.cs          # Validates all 5 embedded .blueprint + .traps.json courses, spawn safety, trap coverage (all 6 archetypes), grapple/ice/grid bounds
        └── DeathrunModesAndSiegeTests.cs           # Pure-logic unit tests: mutex lock/release, Gauntlet checkpoints/FreeRun/Finale/PB, Siege Nail Budget/waves/playable undead/extraction, Derby cross-blast/chaining/powerups/sudden death, Balance JSON & profiles
```

---

## 6. Parallel Subagent Execution Plan (Wave 1 -> Coordinator Wave 2)

To respect the strict non-overlapping file ownership rule, Milestone 3 executes in two crisp waves:

### Wave 1 — 5 Parallel `self` Subagents (Strict Non-Overlapping Ownership)

Before launching Wave 1, the Coordinator creates the empty repo directory `/Users/nharder/Desktop/Games/valheim-mods/valheim-deathrun`, `NuGet.Config`, `.gitignore`, `ValheimDeathrun.sln`, and the `.csproj` skeletons (or lets `DR-5` own `tests/` & `packaging/` while Coordinator owns root `.sln`/`.csproj`/`Plugin.cs`).

| Worker ID | Role | Strict Exclusive File Ownership | Key Verification Targets |
|---|---|---|---|
| **`DR-1`** | Core & Live Balance Studio Engineer | `src/ValheimDeathrun/Core/DeathrunEnums.cs`<br>`src/ValheimDeathrun/Core/DeathrunModels.cs`<br>`src/ValheimDeathrun/Core/CourseValidationEngine.cs`<br>`src/ValheimDeathrun/Config/DeathrunConfig.cs`<br>`src/ValheimDeathrun/Config/DeathrunBalanceConfig.cs`<br>`src/ValheimDeathrun/Config/DeathrunProfileManager.cs` | Exact hotkey defaults (`F8`, `F9`, `L`, `Semicolon`); SE quadrant `(4096f, 5600f, -4096f)`; AppDomain mutex `"ValheimPartyMods.ActiveGamemode"` = `"Deathrun"`; `DR_*` & `dr_*` key registries; `DeathrunBalance.json` hot-reload & 4 presets; pure-C# course validator with zero Unity runtime deps so tests run headless. |
| **`DR-2`** | Course & Trap Systems Engineer | `src/ValheimDeathrun/Arena/DeathrunCourseManager.cs`<br>`src/ValheimDeathrun/Arena/TrapController.cs`<br>`src/ValheimDeathrun/Arena/DefaultCourses/*.blueprint` (all 5)<br>`src/ValheimDeathrun/Arena/DefaultCourses/*.traps.json` (all 5) | `LokiTrapLever` implementing 3-method `Hoverable` (`float GetHoverOffset()`) + `Interactable`; all 6 Valheim 1.0 trap archetypes (`DrawbridgeDrop`, `TrollSpringTrap`, `DvergrBallistaVolley`, `RollingCrushers` `TreeLog`+`SnowRoller`, `ThorObliteratorStrike` `Incinerator` `1.2s` telegraph, `AshlandsFlameJet` `Cinder`); ownership-claiming ZDO sweep; all 5 valid blueprints + `.traps.json` sidecars. |
| **`DR-3`** | Physics, Gadgets & Sandbox Firewall Engineer | `src/ValheimDeathrun/Combat/DeathrunMovementAndGadgets.cs`<br>`src/ValheimDeathrun/Combat/DeathrunCombatFirewall.cs`<br>`src/ValheimDeathrun/Combat/CharacterSnapshotService.cs` | `GrapplingPoint` anchor targeting & casting; `Character.m_iceShoes` speedways & Derby skating; `BombLava` `FloatingTerrain` clutch platform; `BombSiege` MelonBomb cardinal cross-blast + chain detonation + powerups; Siege Hammer nail-budget placement & `[L]` `WearNTear.Repair()`; exact 2-arg `Game.SavePlayerProfile(bool, bool)` + `Skills.OnDeath()` + `Player.CreateTombStone()` Harmony prefixes; JSON crash-recovery snapshots. |
| **`DR-4`** | State Machine, RPC, AI Bots & UI Engineer | `src/ValheimDeathrun/Match/DeathrunStateMachine.cs`<br>`src/ValheimDeathrun/Match/DeathrunRpcBus.cs`<br>`src/ValheimDeathrun/Match/DeathrunBotController.cs`<br>`src/ValheimDeathrun/UI/DeathrunHudOverlay.cs`<br>`src/ValheimDeathrun/UI/DeathrunHostMenuModal.cs`<br>`src/ValheimDeathrun/UI/DeathrunFinaleVoteModal.cs` | Full server-authoritative loop for all 3 modes (Gauntlet + 4 Finale rooms + Free-Run; Siege `60s` Fortify / `180s` Midnight Waves + 4 Playable Undead classes / `25s` Extraction; Derby `90s` + Sudden Death); `DR_*` RPC bus + `/dr` & `dr_*` commands; AI Loki TrapBot + Runner Bots + Siege Horde + Derby Bots; `[F8]` Balance Studio steppers, `[F9]` scoreboard, HUD & Finale Vote modal gated behind `!GUIManager.IsHeadless()`. |
| **`DR-5`** | Static Audit Tests & Thunderstore Packaging Engineer | `tests/ValheimDeathrun.Tests/ValheimDeathrun.Tests.csproj`<br>`tests/ValheimDeathrun.Tests/HookCheckTests.cs`<br>`tests/ValheimDeathrun.Tests/CourseAndTrapIntegrityTests.cs`<br>`tests/ValheimDeathrun.Tests/DeathrunModesAndSiegeTests.cs`<br>`packaging/manifest.json`<br>`packaging/thunderstore.toml`<br>`packaging/icon.png` (256x256 PNG)<br>`scripts/package-thunderstore.py`<br>`README.md`<br>`CHANGELOG.md`<br>`.github/workflows/ci.yml` | `Mono.Cecil 0.11.6` Harmony target + full CIL `assembly_*` member-reference audit + explicit zero-`Assembly.Load*` check; 5-course blueprint + `.traps.json` structural tests verifying all 6 trap archetypes; comprehensive mode/siege/derby/balance/mutex unit tests; UTF-8 no-BOM `manifest.json`, 256x256 `icon.png`, POSIX zip + `.sha256` packager. |

### Wave 2 — Coordinator Integration, Verification & Release (`ValheimDeathrun v1.0.0`)

1. **Wire `Plugin.cs`, `.sln`, and `ValheimDeathrun.csproj`**:
   - Bind `[BepInPlugin("com.nharder.valheimdeathrun", "ValheimDeathrun", "1.0.0")]` and `[BepInDependency(Jotunn.Main.ModGuid, "2.30.3")]`.
   - Gate UI/camera/input component bootstrap behind `!GUIManager.IsHeadless()`.
   - Run `Harmony.PatchAll(typeof(Plugin).Assembly)` and register cleanup in `OnDestroy()` (always releasing `"Deathrun"` mutex token and restoring `EnvMan`/physics).
   - Ensure `ValheimDeathrun.csproj` embeds `<EmbeddedResource Include="Arena/DefaultCourses/*.blueprint" />` and `<EmbeddedResource Include="Arena/DefaultCourses/*.traps.json" />`, uses `net48`, pinned NuGet packages (`JotunnLib 2.30.3` with `ExcludeAssets="build;buildTransitive" PrivateAssets="all"`, `BepInEx.Core 5.4.21`, `HarmonyX 2.10.2`, `BepInEx.AssemblyPublicizer.MSBuild 0.4.3`, `BepInEx.Analyzers 1.0.8`, `Microsoft.NETFramework.ReferenceAssemblies 1.0.3`), and resolves `MANAGED_DIR` identically to `ValheimPropHunt.csproj`.
2. **Build & Test Gate**:
   - Restore (once if needed), then run sandboxed Release build (`0` warnings, `0` errors):
     ```bash
     MANAGED_DIR="/Users/nharder/Desktop/Games/valheim-mods/.valheim-server/valheim_server_Data/Managed" \
       dotnet build valheim-deathrun/ValheimDeathrun.sln -c Release --disable-build-servers --no-restore -m:1 -p:UseSharedCompilation=false -v:minimal
     ```
   - Run full xUnit + `Mono.Cecil` test suite (100% pass):
     ```bash
     MANAGED_DIR="/Users/nharder/Desktop/Games/valheim-mods/.valheim-server/valheim_server_Data/Managed" \
       dotnet test valheim-deathrun/tests/ValheimDeathrun.Tests/ValheimDeathrun.Tests.csproj -c Release --no-build --disable-build-servers -v:minimal
     ```
3. **Package Thunderstore Archive**:
   - Run `python3 valheim-deathrun/scripts/package-thunderstore.py --verify-versions` -> produces `valheim-deathrun/dist/ValheimDeathrun-1.0.0.zip` and `ValheimDeathrun-1.0.0.zip.sha256` with POSIX paths (`plugins/ValheimDeathrun/ValheimDeathrun.dll`, `manifest.json`, `icon.png`, `README.md`, `CHANGELOG.md`).
4. **GitHub Repo, Submodule Registration, Tag & Release**:
   - Initialize git inside `valheim-deathrun/`, commit `v1.0.0`, create public/private repo `NickHarder/valheim-deathrun` via `gh repo create NickHarder/valheim-deathrun --public --source=. --remote=origin --push`.
   - Tag `v1.0.0`, push tag `git push origin v1.0.0`, and publish GitHub Release:
     ```bash
     gh release create v1.0.0 \
       dist/ValheimDeathrun-1.0.0.zip dist/ValheimDeathrun-1.0.0.zip.sha256 \
       -R NickHarder/valheim-deathrun \
       --title "ValheimDeathrun v1.0.0" \
       --notes-file CHANGELOG.md
     ```
   - Register submodule in root workspace (`git submodule add -b main https://github.com/NickHarder/valheim-deathrun.git valheim-deathrun`, setting `ignore = dirty` in `.gitmodules` to match `valheim-prop-hunt`, `valheim-ttt`, and `valheim-flood`).
   - Update `plans/MASTER_ROADMAP.md` Milestone 3 checkpoint to `[x] COMPLETE` with commit SHA, test count, and release URL.

---

## 7. Milestone 4 — 4-Mod Workspace Unification & Final Release Gate

Once `ValheimPropHunt v1.5.0`, `ValheimTTT v3.4.0`, `ValheimFlood v1.0.0`, and `ValheimDeathrun v1.0.0` are all built, tested, tagged, released, and registered as submodules, execute Milestone 4 in the root workspace (`/Users/nharder/Desktop/Games/valheim-mods`).

### 7.1 `scripts/party-mods.sh` — Full 4-Mod CLI Extension

Extend every subcommand to accept `--mod all|prophunt|ttt|flood|deathrun`:

1. **Path Constants**:
   - Add `FLOOD_DIR="${ROOT_DIR}/valheim-flood"`, `FLOOD_SLN="${FLOOD_DIR}/ValheimFlood.sln"`, `FLOOD_DLL="${FLOOD_DIR}/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll"`.
   - Add `DR_DIR="${ROOT_DIR}/valheim-deathrun"`, `DR_SLN="${DR_DIR}/ValheimDeathrun.sln"`, `DR_DLL="${DR_DIR}/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll"`.
   - Extend `find_local_jotunn_dll()` to also check `${FLOOD_DIR}/.nuget/...` and `${DR_DIR}/.nuget/...`.
2. **`validate_mod()`**:
   - Accept `all|prophunt|ttt|flood|deathrun`.
3. **`build_one()` & `cmd_build()`**:
   - Add `flood` and `deathrun` cases invoking `dotnet build <sln> -c Release -p:ManagedDir="${MANAGED_DIR}"`.
4. **`test_one()` & `cmd_test()`**:
   - Add `flood` (`tests/ValheimFlood.Tests/bin/Release/net8.0/ValheimFlood.Tests.dll`) and `deathrun` (`tests/ValheimDeathrun.Tests/bin/Release/net8.0/ValheimDeathrun.Tests.dll`) cases running `dotnet test <sln> -c Release --no-build`.
5. **`package_one()` & `cmd_package()`**:
   - Add `flood` -> `python3 "${FLOOD_DIR}/scripts/package-thunderstore.py" --verify-versions`.
   - Add `deathrun` -> `python3 "${DR_DIR}/scripts/package-thunderstore.py" --verify-versions`.
6. **`publish_one_thunderstore()` & `cmd_publish_thunderstore()`**:
   - Add `flood` (`ValheimFlood`, `NickHarder/valheim-flood`) and `deathrun` (`ValheimDeathrun`, `NickHarder/valheim-deathrun`) to readiness checks, dry-run output, `TCLI_AUTH_TOKEN` secret hints, and live `tcli publish`.
7. **`cmd_launch_macos()`**:
   - Stage/exclude `BepInEx/plugins/ValheimFlood/ValheimFlood.dll` (entry `plugins/ValheimFlood/ValheimFlood.dll`) and `BepInEx/plugins/ValheimDeathrun/ValheimDeathrun.dll` (entry `plugins/ValheimDeathrun/ValheimDeathrun.dll`).
   - Update dry-run file verification table and in-game hotkeys summary (`[F4]` Prop Hunt, `[F6]` TTT, `[F7]` Flood, `[F8]` Deathrun).
8. **`cmd_stage_server()`**:
   - Add `write_flood_starter_config "${bepinex_dir}/config/com.nharder.valheimflood.cfg" "$force"` and `write_deathrun_starter_config "${bepinex_dir}/config/com.nharder.valheimdeathrun.cfg" "$force"`.
   - Stage all 4 plugin DLLs + Jotunn + all 4 starter configs cleanly when `--mod all` is passed; update summary output to document all 4 gamemodes (`[F4]`, `[F6]`, `[F7]`, `[F8]`, `/ph`, `/ttt`, `/flood`, `/dr`) and `WorldActivationMode = TttWorldNamesOnly`.

### 7.2 `scripts/verify-coexistence.py` — 4-Mod Coexistence & Release Parity Audit

Upgrade all 4 checks in `scripts/verify-coexistence.py` to audit the entire 4-mod suite with zero skips:

1. **Check 1 — Default Hotkey Isolation (`30` Unique Hotkeys, `0` Collisions)**:
   - Parse defaults from all 4 config files:
     - `PropHuntConfig.cs` (`12` keys): `MenuKey`, `ScoreboardKey`, `DisguiseKey`, `RotateLeftKey`, `RotateRightKey`, `LockPositionKey`, `TauntKey`, `DecoyDropKey`, `SmokePuffKey`, `ReconKey`, `TackleKey`, `ForsakenSurgeKey`.
     - `TttConfig.cs` (`10` keys): `ProximityPushToTalkKey`, `TraitorRadioPushToTalkKey`, `BuyMenuKey`, `DisguiserKey`, `InventoryKey`, `CorpseDragKey`, `CorpseBagKey`, `HostMenuKey`, `HelpKey`, `CalloutWheelKey`.
     - `FloodConfig.cs` (`4` keys): `MenuKey=F7`, `ShopKey=N`, `ScoreboardKey=O`, `RepairKey=P` *(verify exact property names against `valheim-flood/src/ValheimFlood/Config/FloodConfig.cs` before committing)*.
     - `DeathrunConfig.cs` (`4` keys): `MenuKey=F8`, `ScoreboardKey=F9`, `ActionKey=L`, `SecondaryKey=Semicolon`.
   - Assert internal uniqueness per mod, pairwise disjointness across all `C(4,2) = 6` mod pairs, and exact total `len(all_unique_keys) == 30`.
2. **Check 2 — 2D `(X, Z)` Spatial & Zone Isolation (4 Quadrants + TTT Holding Room)**:
   - Parse `(X, Y, Z)` defaults for all 4 mods:
     - Prop Hunt NE: `(4096, 5600, 4096)`
     - TTT SW: `(-4096, 5600, -4096)` + Holding Room `(5504, 5200, 5504)`
     - Flood NW: `(-4096, 5600, 4096)` (and verify deep-ocean locator stays in NW quadrant)
     - Deathrun SE: `(4096, 5600, -4096)`
   - Assert every pairwise 2D distance between the 4 primary arena origins is **`>= 8,192.0m` (`128.0` zones)**.
   - Assert every arena radial distance from `(0, 0)` is within `[5,000.0m, 9,500.0m)` (actual `5,792.6m`).
   - Assert TTT Holding Room is `>= 1,024.0m` (`16` zones) from all 4 primary arenas (closest is Prop Hunt at `1,991.2m` / `31.1` zones) and `< 9,500.0m` from `(0, 0)`.
3. **Check 3 — RPC / ZDO Namespace Disjointness & 4-Way AppDomain Mutex**:
   - Extract all `PH_*`, `TTT_*`, `VF_*`, `DR_*` RPC names and `ph_*`, `ttt_*`, `vf_*`, `dr_*` ZDO keys across all 4 `src/` trees; assert every mod has non-empty RPC & ZDO sets and `0` case-insensitive collisions across all pairs.
   - Verify all 4 mods reference the exact shared key `"ValheimPartyMods.ActiveGamemode"` via `AppDomain.CurrentDomain.GetData`/`SetData` with 4 distinct tokens: `"PropHunt"`, `"TTT"`, `"Flood"`, `"Deathrun"`.
4. **Check 4 — 4-Zip Thunderstore Integrity & 4-Mod BepInEx Staging Parity**:
   - Verify all 4 archives (`ValheimPropHunt-1.5.0.zip`, `ValheimTTT-3.4.0.zip`, `ValheimFlood-1.0.0.zip`, `ValheimDeathrun-1.0.0.zip`), their `.sha256` sidecars, UTF-8 no-BOM `manifest.json`, 256x256 `icon.png`, non-empty `README.md` & `CHANGELOG.md`, valid PE `MZ` DLL headers, and identical dependency pins (`denikson-BepInExPack_Valheim-5.4.2360`, `ValheimModding-Jotunn-2.30.3`).
   - Simulate staging all 4 DLLs together into a temp `BepInEx/plugins/` tree (`ValheimPropHunt/ValheimPropHunt.dll`, `ValheimTTT/ValheimTTT.dll`, `ValheimFlood/ValheimFlood.dll`, `ValheimDeathrun/ValheimDeathrun.dll`) and assert `0` file path collisions and non-zero sizes.

### 7.3 `Makefile`, `docker-compose.yml`, `scripts/install-windows.ps1`, and Root `README.md`

- **`Makefile`**:
  - Update help text to advertise `MOD=all|prophunt|ttt|flood|deathrun` across `build`, `test`, `package`, `publish-thunderstore`, `launch-macos`, and `stage-server`, and describe `verify-coexistence` as the 4-mod parity audit.
- **`docker-compose.yml`**:
  - Update header comments, `SERVER_NAME` (`"Valheim Party Night (Prop Hunt + TTT + Flood + Deathrun)"`), and volume staging notes to list all 4 plugin DLLs and all 4 BepInEx configs (`com.nharder.valheimprophunt.cfg`, `com.valheimttt.mod.cfg`, `com.nharder.valheimflood.cfg`, `com.nharder.valheimdeathrun.cfg`). Keep UDP `2456-2458` and `-crossplay` omitted.
- **`scripts/install-windows.ps1`**:
  - Update `[ValidateSet("All", "PropHunt", "TTT", "Flood", "Deathrun")]` so Windows friends can install all 4 mods in a single click (`.\scripts\install-windows.ps1 -Mods All`) or pick any individual mod.
  - Add `Resolve-LocalModSource` + `Install-ModArtifact` entries for `ValheimFlood` (`BepInEx\plugins\ValheimFlood\ValheimFlood.dll`) and `ValheimDeathrun` (`BepInEx\plugins\ValheimDeathrun\ValheimDeathrun.dll`) with SHA-256 verification and DryRun preview lines.
  - Update final summary banner to list all 4 menu hotkeys (`[F4]` Prop Hunt, `[F6]` TTT, `[F7]` Flood, `[F8]` Deathrun) with zero DLL swapping required.
- **Root `README.md`**:
  - Upgrade from 2-mod to **4-Mod Valheim 1.0 Party Gamemodes Suite** (`ValheimPropHunt v1.5.0`, `ValheimTTT v3.4.0`, `ValheimFlood v1.0.0`, `ValheimDeathrun v1.0.0`).
  - Include the 4-mod Coexistence Table (versions, menu hotkeys, 4-quadrant coordinates, verified test counts), the 30-hotkey zero-overlap table, 1-command CLI/Makefile examples, Windows 1-click installer examples (`-Mods All|PropHunt|TTT|Flood|Deathrun`), Docker 4-mod server guide, `.r2z` friend sharing instructions, and updated Workspace Map.

### 7.4 Final Verification Gate, Root Commit/Push & Watchdog Shutdown

Run the complete end-to-end verification chain before final commit:

```bash
# 1. Verify all 4 mods build & pass 100% of unit + Mono.Cecil audits
./scripts/party-mods.sh build --mod all
./scripts/party-mods.sh test --mod all
./scripts/party-mods.sh package --mod all

# 2. Verify 4-mod coexistence (30 hotkeys, 4 quadrants, RPC/ZDO/mutex, 4 zips + 4-mod staging)
./scripts/party-mods.sh verify-coexistence

# 3. Verify 4-mod dedicated server staging & Thunderstore publish readiness
./scripts/party-mods.sh stage-server ./server-data/BepInEx --mod all --force
./scripts/party-mods.sh publish-thunderstore --mod all --dry-run

# 4. Verify macOS non-destructive 4-mod launcher dry-run
./scripts/party-mods.sh launch-macos --mod all --dry-run
```

After every gate reports **ALL PASS**:
1. Commit all root unification updates and updated submodule pointers (`valheim-prop-hunt`, `valheim-ttt`, `valheim-flood`, `valheim-deathrun`) in `/Users/nharder/Desktop/Games/valheim-mods`, and push `origin/main`.
2. Update `plans/MASTER_ROADMAP.md` Milestone 4 to `[x] COMPLETE` with final commit SHA, coexistence pass summary, and UTC timestamp.
3. Cancel the standing 15-minute quota watchdog cron via `manage_task(Action: "kill", TaskId: "<recorded_watchdog_task_id>")`, mark Watchdog Status `CANCELLED (COMPLETE)`, and deliver the final 4-mod release report to the user.
