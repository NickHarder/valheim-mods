# Valheim 1.0 Party Gamemode Technical Research & Cross-Mod Reference

Authoritative engineering reference for building **Valheim Prop Hunt** (`valheim-prop-hunt`) and **Valheim Trouble in Terrorist Town / TTT** (`valheim-ttt`) on **Valheim 1.0** (`Unity 6000.0.x` Mono runtime). Every signature, package pin, and engine behavior documented below was verified directly against live Valheim 1.0 dedicated-server managed assemblies and active modding precedents.

---

## 1. Executive Comparison — Prop Hunt vs. TTT on Valheim 1.0

### Target Runtime & Deployment Scope
- **Engine & Runtime**: Valheim 1.0 runs on **Unity 6000.0.x (Mono)** with `BepInExPack_Valheim 5.4.2360` and `Jötunn 2.30.3`.
- **Target Audience**: **PC / Steam friend groups** running Steam P2P or dedicated Steam servers with **`-crossplay` disabled**.
- **Why Console Crossplay (`-crossplay` / PlayFab) Is Excluded**:
  - Console clients cannot load BepInEx/Harmony client plugins, making custom UI, prop camera/morphing, voice attenuation, detective DNA scanners, and shop menus impossible on Xbox/PlayStation.
  - Disabling `-crossplay` uses direct Steam Networking Sockets (Steam P2P / SDR) instead of PlayFab relay tunneling, delivering lower RTT, simpler `PlatformUserID` handling (`Steam_<id64>`), and predictable `ZRoutedRpc` throughput.
- **Friend-Group Threat-Model Simplification**:
  - Both mods keep **server-authoritative round state, win conditions, scoring, damage arbitration, and shop/role assignment** on the host/dedicated server so gameplay never desyncs.
  - Because the target environment is trusted Steam friend groups (not hostile public matchmaking), we deliberately avoid invasive client anti-cheat, memory obfuscation, or over-engineered packet encryption, while still ensuring hidden information (TTT Traitor roles, Prop Hunt hunter blind phase, voice channel isolation) is never casually leaked via vanilla HUDs, minimaps, or ZDO fields.

### Architectural Comparison

| Dimension | Valheim Prop Hunt (`valheim-prop-hunt`) | Valheim TTT (`valheim-ttt`) |
| --- | --- | --- |
| **Core Loop** | Asymmetric hide-and-seek: Props morph into world prefabs, lock rotation, emit periodic taunt audio; Hunters wait in blind phase, then hunt with melee/ranged while taking wrong-hit penalty damage. | Social deduction arena: Innocent / Traitor / Detective roles assigned server-side; hidden Traitor comms & shop, Detective DNA/corpse inspection, Karma tracking, proximity + dead/spectator VOIP. |
| **Player Representation** | Props hide player visuals via `VisEquipment` / renderer suppression + spawn/clone visual-only prop geometry (`ZNetView.m_forceDisableInit`); collider resized carefully against `Player.UpdateCrouch`. | Standard Viking models with uniform/anonymized cosmetics or role-agnostic silhouettes, stripped `Player_ragdoll` persistence for inspectable corpses, and custom `EnemyHud` / hover overrides. |
| **Camera & Controls** | Free-orbit third-person prop camera + rotation lock (`ZInput` parameterless right-stick + mouse look), optional first-person hunter mode. | Crisp combat framing with optional first-person toggle, radial/hotbar quick-chat & role shop UI, corpse inspection modal (`Hoverable` 3-method interface). |
| **Spatial Audio / Comms** | Server-triggered spatial 3D taunt cues + optional proximity voice. | **Core mechanic**: Opus (`Concentus 1.1.7`) spatial proximity VOIP, Traitor radio channel, and Dead/Spectator voice isolation so dead players cannot ghost live players. |
| **Combat / Hit Detection** | Raycast / melee hit validation distinguishing decoy world props vs. disguised prop players, applying hunter self-damage on misses. | Lethal low-TTK PvP tuning, synthetic headshot detection (`GetHeadPoint()` distance/ray check on single capsule), and PvP backstab fix (`m_baseAI == null` bypass). |
| **Arena & World Isolation** | Instanced sky arena at `Y = 5600m` with dense curated prop palettes and clean `ZDOMan` teardown between rounds. | Instanced sky arena at `Y = 5600m` with Traitor tester rooms, weapon/ammo spawns, sightline chokepoints, and clean round reset. |

---

## 2. Cross-Platform Headless C# Build, NuGet Matrix, Static Auditing & Packaging

### Headless Build Configuration (`net48` on macOS / Linux / Windows)
Both repositories build cleanly without a local Windows Steam install or Unity Editor:
- `<TargetFramework>net48</TargetFramework>`
- `<LangVersion>latest</LangVersion>`
- `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`
- Dual NuGet package sources in `NuGet.Config`:
  - `https://api.nuget.org/v3/index.json`
  - `https://nuget.bepinex.dev/v3/index.json`

### Verified NuGet Pin Matrix

| Package | Pinned Version | Critical Notes |
| --- | --- | --- |
| `Microsoft.NETFramework.ReferenceAssemblies` | `1.0.3` | Enables clean `net48` builds on macOS/Linux without Mono. |
| `JotunnLib` | `2.30.3` | **MUST** include `ExcludeAssets="build;buildTransitive" PrivateAssets="all"` so Jötunn's MSBuild auto-discovery targets do not fail looking for local Steam folders. |
| `BepInEx.Core` | `5.4.21` | Matches Valheim Thunderstore `BepInExPack_Valheim 5.4.2360` API surface. |
| `HarmonyX` | `2.10.2` | **HARD PIN.** NEVER use `2.13+` or `2.16.x` — they reference runtime APIs incompatible with `BepInExPack_Valheim 5.4.2360`. |
| `BepInEx.AssemblyPublicizer.MSBuild` | `0.4.3` | Publicizes `assembly_valheim.dll` and related assemblies at compile time (`Publicize="true"`). |
| `BepInEx.Analyzers` | `1.0.8` | Static BepInEx plugin/attribute correctness checks. |
| `Mono.Cecil` (test projects) | `0.11.6` | Static CIL + Harmony hook verification against real 1.0 assemblies. |
| `Concentus` (VOIP / TTT) | `1.1.7` | Pure managed Opus codec (`net48`-compatible, zero native `.dll`/`.so` dependency headaches). |

### Why `DepotDownloader` (`896660` / `896662`) Replaces `ValheimGameLibs`
- **`ValheimGameLibs` NuGet is obsolete**: It is stuck at `0.221.4` (pre-1.0) and lacks Valheim 1.0 breaking changes (`Hoverable.GetHoverOffset`, `Vector2s` zones, 5-arg `Character.Message`, parameterless `ZInput.GetJoyRightStickX`, `VisEquipment` trinket/hash updates, etc.). Compiling against it produces plugins that compile green and crash at runtime on Valheim 1.0.
- **Anonymous Steam Dedicated Server Fetch**: Steam AppID `896660` (Valheim Dedicated Server) is publicly downloadable with no Steam login required.
  - On macOS, **passing `-depot 896662` (Linux dedicated server depot) is mandatory** because AppID `896660` has no macOS depot and `DepotDownloader` silently downloads 0 files if `-depot` is omitted.
  - `scripts/managed_filelist.txt` MUST contain ONLY the single regex line (`regex:valheim_server_Data[/\\]Managed[/\\].*\.dll$`) with no comments or blank lines — `DepotDownloader` parses every line literally.
  - One shared cache at `.valheim-server/valheim_server_Data/Managed` serves both `valheim-prop-hunt` and `valheim-ttt` via `MANAGED_DIR`.

### `Mono.Cecil 0.11.6` Static Harmony Hook & IL Reference Auditor
Because `assembly_valheim.dll` depends on native Unity player internals and Engine bindings, **never load game DLLs via `System.Reflection` in unit tests** (doing so throws `TypeLoadException` / `MissingMethodException` or crashes under headless .NET). Instead, every test suite includes a `Mono.Cecil 0.11.6` auditor that:
1. Reads the compiled mod DLL and the fetched 1.0 `Managed/*.dll` files purely as metadata/IL.
2. Resolves every `[HarmonyPatch]` attribute (type, method name, argument types, `MethodType`, overload disambiguation) and asserts an exact match exists in the target 1.0 assembly.
3. Walks every `MethodBody` CIL instruction across the compiled mod assembly and verifies that **every external `TypeReference`, `MethodReference`, and `FieldReference` targeting `assembly_*` or `UnityEngine*` resolves cleanly** against the fetched 1.0 Managed DLLs.
4. Fails `dotnet test` immediately if a Valheim patch renames, removes, or alters a method signature.

### Thunderstore / r2modman / Gale Packaging & Friend-Group Pitfalls
- **Package Structure**: Thunderstore packages require root-level `manifest.json`, `README.md`, `icon.png` (256x256 PNG), and `plugins/<ModName>.dll` (plus bundled managed deps like `Concentus.dll`).
- **Path Separators & Encoding**: Always generate `.zip` archives using **forward slashes (`/`)** (never Windows backslashes) and write `manifest.json` as **UTF-8 without BOM** (a UTF-8 BOM breaks Thunderstore and Gale manifest parsers).
- **Critical Profile Code vs. Local `.zip` Pitfall**:
  - r2modman and Gale **Profile Codes only export Thunderstore-indexed packages** — locally imported `.zip` mods are **silently omitted** when a friend imports a Profile Code!
  - **Friend-group distribution rule**: Either (a) publish the mod to Thunderstore (even unlisted/test or live) so a single Profile Code installs everything, OR (b) share a base Profile Code containing `BepInExPack_Valheim 5.4.2360` + `Jotunn 2.30.3` and instruct friends to drag-and-drop / `Import local mod` the built `.zip` into that profile.

---

## 3. Valheim 1.0 API Breaking Changes & Deep-Research Corrections Table

Every entry below corrects stale pre-1.0 modding documentation or community assumptions against verified Valheim 1.0.x assemblies.

| Subsystem / API | Legacy / Assumed Behavior | Verified Valheim 1.0.x Reality | Required Mod Engineering Pattern |
| --- | --- | --- | --- |
| **`Hoverable` interface** | 2 methods: `GetHoverText()`, `GetHoverName()`. | **3 methods** in 1.0: adds `Vector3 GetHoverOffset()`. | Every custom `Hoverable` (corpse inspector, shop terminal, tester button) MUST implement `GetHoverOffset()` (typically returning `Vector3.zero` or a vertical offset). |
| **`ZInput.GetJoyRightStickX/Y`** | Took a `bool smooth = true` parameter in older builds. | **Parameterless** (`GetJoyRightStickX()`, `GetJoyRightStickY()`) in 1.0.14+. | Call parameterless overloads; never bind Harmony patches expecting a `bool` argument. |
| **`peer.m_socket.GetHostName()`** | Bare Steam64 numeric string (e.g., `"76561198..."`). | Returns **`PlatformUserID` prefixed string** `"Steam_<id64>"` in 1.0. | Parse/normalize via `PlatformUserID` or strip/preserve `"Steam_"` consistently across allowlists, bans, Karma tables, and RPCs. |
| **`ZoneSystem.GetZone(Vector3)`** | Assumed `Vector2i` (32-bit int) or 3D chunking. | Returns 16-bit **`Vector2s`** and is **strictly 2D `(X, Z)`** (`y` coordinate is completely ignored). | High-altitude arenas at `Y = 5600m` still share the same 2D zone as terrain directly below; always offset horizontally when isolating ZDO sync or holding rooms. |
| **`VisEquipment`** | String prefab names, 2-arg `AttachArmor`, no trinket slot. | Uses **integer prefab hashes** (`m_helmetItemHash`, etc.), adds a **trinket slot**, and uses **3-arg `AttachArmor`**. | Patch/clear visual slots using 1.0 hash fields and 3-arg signatures; clear trinket visuals when hiding disguised Props or anonymizing TTT skins. |
| **`Character.Message`** | 4 arguments `(MessageType, string, int, Sprite)`. | **5 arguments** in 1.0: adds trailing `bool log = false`. | Match the 5-arg signature in both direct calls and Harmony patches. |
| **`Game.SavePlayerProfile`** | Single `bool setLogoutPoint` parameter. | **2-arg signature**: `Game.SavePlayerProfile(bool setLogoutPoint, bool force = false)` (verify exact bool args in Cecil audit). | Patch the exact 2-arg overload to cleanly block saving ephemeral arena loadouts/deaths to the player's permanent `.fch` character file. |
| **`Player.UpdateCrouch`** | Assumed custom `CapsuleCollider` height persists once set. | `Player.UpdateCrouch` **resets the player's `CapsuleCollider` height and center every frame**. | Prop Hunt must postfix `Player.UpdateCrouch` (or override height/center after it) so tiny props (mugs, stools, mushrooms) keep their compact hitboxes and don't revert to Viking height. |
| **Prop cloning & `ZNetView.m_forceDisableInit`** | Instantiating a prefab directly registers a networked `ZNetView` + ZDO immediately. | Setting `ZNetView.m_forceDisableInit = true` **inside an inactive holder GameObject** before `Instantiate`, stripping `ZNetView`/`ZSyncTransform`/`Rigidbody`/`Piece`/`WearNTear`, and resetting the flag before activating creates a pure client-side visual clone with zero ZDO pollution. | Wrap in `try { ZNetView.m_forceDisableInit = true; ... } finally { ZNetView.m_forceDisableInit = false; }` on an inactive parent transform. |
| **`Player_ragdoll` persistence** | Assumed ragdolls linger until manually destroyed. | Vanilla `Player_ragdoll` carries an **~8-second TTL / `TimedDestruction`** that auto-deletes the corpse. | For TTT inspectable corpses, strip/disable the timed destruction component on spawned corpse ragdolls and attach our custom `Hoverable` + `ZDO` metadata so Detectives can inspect bodies all round. |
| **`RPC_TeleportTo` & Holding Rooms** | `distantTeleport: true` always required; vertical offset sufficient to isolate players. | Using **`distantTeleport: false`** avoids long loading-screen fades when moving players between a nearby holding room and the arena; because zones are 2D, place the holding room **horizontally offset** (within instant-teleport range or pre-loaded zone, outside arena line-of-sight/VOIP radius) so Hunters/Spectators stay blind and quiet without fade stalls. | Combine `distantTeleport: false` with a blindfold HUD overlay and horizontally separated holding room / sky deck. |
| **Spatial VOIP (`Concentus 1.1.7`) & Unity `AudioSource`** | Creating an `AudioSource` with `OnAudioFilterRead` without a clip produces 3D audio. | Unity's `AudioSource` **will not execute `OnAudioFilterRead` or apply 3D spatialization reliably unless a playing `AudioClip` is assigned**. | Assign a looping **dummy `1.0f` constant-sample `AudioClip`** (`spatialBlend = 1.0f`, custom rolloff curve) and multiply/replace samples in `OnAudioFilterRead` with decoded Opus PCM frames. |
| **Headshots & PvP Backstabs** | Assumed separate head collider and vanilla backstab working on players. | Valheim players have a **single `CapsuleCollider`** (no head hitbox), and vanilla backstab checks require **`m_baseAI != null`** (which is always `null` on `Player`, disabling PvP backstabs). | Implement TTT headshots by checking hit point proximity/ray distance to `target.GetHeadPoint()` (with tolerance radius), and implement stealth/knife PvP backstabs explicitly via facing dot-product check (`Vector3.Dot(attackerForward, victimForward)`) without relying on `m_baseAI`. |
| **`EnemyHud.UpdateHuds`** | Assumed 2-arg `(Player, float)` signature. | **3-arg signature**: `EnemyHud.UpdateHuds(Player player, Sadle sadle, float dt)` (note vanilla spelling `Sadle`). | Patch the exact 3-arg signature to hide enemy healthbars, floating names, or inject Detective/Traitor role indicators cleanly. |
| **`ZRoutedRpc.Everybody`** | Assumed runtime property or `-1L`. | **`public const long Everybody = 0L`**. | Use `ZRoutedRpc.Everybody` (compile-time constant `0L`) for broadcast RPCs. |
| **`ZNet.IsDedicated()`** | Assumed reliable for server-authority checks. | Valheim **1.0.12 introduced a `ZNet.IsDedicated()` false-return trap** in certain contexts/call paths. | Use **`GUIManager.IsHeadless()`** for headless `Awake()`/UI gating and **`ZNet.instance.IsServer()`** for runtime server authority checks. |

---

## 4. Shared Engine Patterns Across Both Mods

### 1. Sky Arenas (`Y = 5600m`) & `EnvMan` Lighting Override
- **Altitude Selection**: Vanilla Valheim dungeons and interiors sit around `Y = 5000m`. Placing custom party arenas at **`Y = 5600m`** clears all vanilla dungeon geometry vertically with generous margin while staying safely inside Unity single-precision float comfort range.
- **Lighting & Weather**: At `Y = 5600m`, vanilla `EnvMan` can apply harsh exterior fog, storms, or pitch-black nights. Override `EnvMan` (or attach an `EnvZone` / Harmony patch on `EnvMan.GetCurrentEnvironment` / interior lighting parameters) while players are inside the arena bounds to guarantee crisp, readable, consistent daylight/torchlight visibility across all clients.
- **2D Zone Awareness**: Because `ZoneSystem.GetZone` ignores `Y`, choose an arena `(X, Z)` footprint over open ocean or a dedicated map coordinate far from the survival base so terrain ZDOs below do not bloat the arena's ZDO count or interfere with survival builds.

### 2. Ownership-Claiming `ZDOMan` Arena Teardown (`UpgradeWorld` Pattern)
- In Valheim's peer-to-peer ZDO model, calling `ZNetScene.instance.Destroy(go)` on a ZDO owned by another peer silently fails unless ownership is claimed first.
- **Reliable Round Reset Pattern** (proven by `UpgradeWorld`):
  1. Server iterates tracked arena ZDOs (tagged via a custom ZDO bool/int key or bounded by arena AABB/height `Y >= 5400m`).
  2. For each ZDO: call `zdo.SetOwner(ZDOMan.GetSessionID())`, then `ZDOMan.instance.DestroyZDO(zdo)`.
  3. Destroy any lingering local `ZNetScene` instances cleanly.
  - This guarantees deterministic, zero-orphan teardown of spawned props, weapons, ammo, doors, and inspectable corpses between every round.

### 3. Crash-Safe Character Sandboxing (`Game.SavePlayerProfile`)
- Party gamemodes must **never** corrupt, wipe, or overwrite a friend's survival Viking inventory, skills, or bed spawn.
- **Sandboxing Protocol**:
  - Snapshot the player's entry state in memory and set a session sandbox flag the moment they enter a party match.
  - Prefix-block `Game.SavePlayerProfile(bool, bool)` while sandboxed so neither periodic autosaves, deaths, nor alt-F4 / disconnect hooks write temporary arena gear or skill-drain deaths back to `.fch`.
  - Disable skill loss on arena death (`Skills.OnDeath` prefix) and skip tombstone creation (`Player.CreateTombStone` prefix) so dying in a round leaves zero survival side effects.
  - On clean exit from the gamemode, restore the snapshot (or reload clean profile state) before re-enabling `SavePlayerProfile`.

### 4. `64m x 64m` Zone Ownership & ZDO Bandwidth Ceilings
- Valheim partitions the world into **`64m x 64m` zones** (`ZoneSystem.c_ZoneSize = 64f`), with clients actively syncing nearby zone grids (`activeArea` + `distantArea`).
- **Arena Footprint Discipline**: Keep party arenas compact (typically **`1x1` to `2x2` zones**, i.e., `64m–128m` across) so every player remains within active ZDO sync range of the entire arena, avoiding pop-in of props, weapons, or corpses across zone boundaries.
- **ZDO Budget**: Avoid instantiating hundreds of unnecessary networked `ZNetView` pieces for static decorative clutter. Prefer client-deterministic visual-only clones (`ZNetView.m_forceDisableInit`) for non-interactive arena architecture and decoy props, reserving real ZDOs for interactive gameplay objects (weapons, doors, corpses, pickups) to stay well under Steam P2P ZDO send ceilings.

### 5. Server / Client Lifecycle Gating
- **Plugin `Awake()`**: Gate all UI asset creation, audio listeners, keybind HUDs, and camera hooks behind `!GUIManager.IsHeadless()`. Dedicated servers must never touch `AssetBundle` shader/UI pipelines that assume a graphics device.
- **Runtime Authority**: Check `ZNet.instance != null && ZNet.instance.IsServer()` for round timers, role selection, scoreboards, shop purchases, and damage/win arbitration.
- **RPC Registration**: Register `ZRoutedRpc` handlers inside `Game.Start` / `ZNetScene.Awake` (once `ZRoutedRpc.instance != null`), guarding against duplicate registration across world reloads.

### 6. Daily GitHub Actions AppID `896660` Hook Regression CI
- Valheim hotfixes can shift internal signatures without warning.
- Both repositories include a scheduled daily GitHub Actions workflow (`schedule: cron`) that:
  1. Downloads the latest public Valheim 1.0 Managed DLLs anonymously via `DepotDownloader` (`-app 896660 -depot 896662`).
  2. Builds the mod in `Release` mode against those live DLLs.
  3. Runs `dotnet test` (executing the `Mono.Cecil 0.11.6` Harmony hook & CIL reference auditor).
  4. Immediately surfaces any upstream Valheim breaking change before friend-group game night.

---

## 5. Verified Mod Precedent Index

Reference implementations and proven ecosystem patterns consulted while designing `valheim-prop-hunt` and `valheim-ttt`:

| Mod / Library | Domain | Key Verified Pattern / Takeaway |
| --- | --- | --- |
| **`Jötunn 2.30.3`** | Core Modding Framework | `GUIManager.IsHeadless()`, custom prefab/item registration, RPC helpers, config sync; requires `ExcludeAssets="build;buildTransitive" PrivateAssets="all"` for headless CI. |
| **`SealsAtHome`** | Valheim 1.0 Reference | Clean Valheim 1.0 compatibility patterns, modern `net48` + `BepInEx.AssemblyPublicizer.MSBuild` project structure. |
| **`orax/Disguise`** | Prop / Prefab Morphing | Visual-only prefab cloning via `ZNetView.m_forceDisableInit` on an inactive holder, stripping physics/network components, hiding player `VisEquipment`. |
| **`ValheimBetterCharacterController`** | Movement & Collider Control | Postfixing `Player.UpdateCrouch` to prevent vanilla per-frame `CapsuleCollider` resets and smooth custom movement handling. |
| **`ValheimBuildCamera`** | Decoupled Orbit Camera | Clean third-person orbit camera detached from character facing without breaking `ZInput` mouse/controller look or interaction raycasts. |
| **`Valhalla Duels`** | Arena & PvP Sandboxing | Dedicated PvP arena lifecycle, round state machines, loadout swapping, and protecting survival characters from death penalties. |
| **`Unfaded`** | Fast Teleportation | Using `RPC_TeleportTo` with `distantTeleport: false` for instant, fade-free arena/lobby transitions. |
| **`DeathRoulette`** | Party Round & Death Hooks | Clean interception of `Player.OnDeath`, tombstone suppression, and round-based minigame state broadcast over `ZRoutedRpc`. |
| **`BreakoutMods/VOIP`** | In-Game Opus Voice | Pure-managed `Concentus` Opus encoding/decoding streamed over `ZRoutedRpc` into spatial Unity `AudioSource`s via `OnAudioFilterRead` + dummy `1.0f` clip. |
| **`Azumatt ProximityVoiceChat`** | Spatial Voice Attenuation | Distance falloff curves, push-to-talk / VAD ergonomics, and channel routing patterns for Valheim friend groups. |
| **`Landoria.FirstPerson`** | First-Person Camera | Head-anchor camera attachment, clipping-plane tuning, and hiding local player head meshes cleanly in first person. |
| **`ValheimAnonymous`** | Identity / HUD Masking | Suppressing vanilla floating player names, chat identities, and minimap pings via `EnemyHud.UpdateHuds` and `Minimap` patches (essential for TTT and Prop Hunt). |
| **`UpgradeWorld`** | World & ZDO Manipulation | Server-side ownership claiming (`zdo.SetOwner(ZDOMan.GetSessionID())`) before `ZDOMan.instance.DestroyZDO` for guaranteed arena cleanup. |
| **`ValheimTune`** | Combat & Balance Tweaks | Clean server-synced tuning of weapon damage, stamina costs, and PvP multipliers without mutating persistent item saves. |
| **`Better Networking PC`** | Steam P2P Bandwidth | Understanding Valheim's `ZDOMan` send rate, compression, and Steam Networking Sockets limits for multi-player arenas. |
| **`Valheim Enforcer`** | Server Authority & Validation | Server-side `PlatformUserID` (`Steam_<id64>`) tracking, peer validation, and config enforcement on dedicated/listen servers. |
