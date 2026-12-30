# Plan 05 — AI 2.0 Overhaul: Zero-ZDO `VisEquipment` Vikings, `Y = 5600m` Sky NavMesh, and Tactical Brains

> **Document Scope:** Cross-suite AI 2.0 technical specification covering **ValheimPropHunt (`v1.6.0`)**, **ValheimTTT (`v3.5.0`)**, **ValheimFlood (`v1.1.0`)**, and **ValheimDeathrun (`v1.1.0`)**  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Prerequisites:** All 4 mods from Plans `01`–`03` built and passing `dotnet build -c Release` + `dotnet test` (including `Mono.Cecil 0.11.6` static Harmony & CIL audits).

---

## 1. Executive Summary & Architectural Principles

AI 1.0 shipped functional bots across all four mods, but relied on primitive Unity cylinder/cube mannequins, straight-line or waypoint-only steering without Recast NavMesh support at `Y = 5600m`, host-only visual rendering in Flood/Deathrun, and simplified heuristics (e.g., omniscient seekers/TTT targets, flat raft targeting, basic Loki trap triggers).

**AI 2.0** upgrades every bot across the entire 4-mod suite along three pillars:

1. **Shared Engine Pattern 1 — `VikingVisualCloneFactory` (Zero-ZDO `VisEquipment` + `Animator`):** Replaces primitive mannequins with real skinned Valheim 1.0 Viking (`Player`), `Dverger`, or `Draugr` meshes wearing authentic armor, capes, helmets, beards, hair, and weapons, driven by Valheim's real `Animator` locomotion, combat, and **all 25 emotes** — with **zero `ZNetView` / `ZDO` overhead**, zero `AnimationEvent` log spam, and dedicated-server visual parity via compact `VF_BotSync` (`10 Hz`) and `DR_BotSync` (`12 Hz`) RPCs.
2. **Shared Engine Pattern 2 — `Y = 5600m` Sky-Arena `Pathfinding` NavMesh Unlock:** A 12-line guarded Harmony patch on `Pathfinding.GetTilePos` and `Pathfinding.IsUnderTerrain` that shifts the vertical Recast tile window from `[-500m, +5500m]` to `[0m, +6000m]` **strictly inside active sky-arena `(X, Z)` quadrants**, leaving survival world pathfinding 100% untouched.
3. **Mod-by-Mod Pure-C# Tactical Brains + Runtime Integration:** Every complex decision engine (`GuessWhoSimulation` crowd realism, `TttBotSuspicionEngine`, `RaftTargetSelector`, `LokiTrapPredictor`, `DerbyBotBrain`) is implemented as **zero-UnityEngine pure C#** so it runs deterministically under `dotnet test` (`net8.0`), while thin server-authoritative runtime controllers bridge Valheim physics, RPCs, and combat.

### Cross-Suite Release & Contract Summary

| Mod | Target Version | New / Upgraded RPCs | New Pure-C# Brain / Sim Classes | Coexistence Invariants Preserved |
|---|---|---|---|---|
| **ValheimPropHunt** | `v1.6.0` | Reuses `PH_*` channels (extends `PH_GuessWhoNpcSync` state/emote nibble) | `GuessWhoSimulation` (v2 crowd + suspicion evaluator), `PropHuntBotTactics` | NE `(4096, 5600, 4096)`, `PH_*` / `ph_*`, 0 new hotkeys |
| **ValheimTTT** | `v3.5.0` | Reuses `TTT_*` channels (`TTT_SampleDna`, `TTT_QuickCallout`, bot avatar sync) | `TttBotSuspicionEngine`, `BotWaypointGraph` (multi-story + raycasted edges) | SW `(-4096, 5600, -4096)`, `TTT_*` / `ttt_*`, `0` unauthorized `zdo.Set(` |
| **ValheimFlood** | `v1.1.0` | Adds **#13** `VF_BotSync` (`10 Hz`, reusable `ZPackage`) | `RaftTargetSelector`, `DrakkarCrewTactics` | NW `(-4096, 5600/30, 4096)`, `VF_*` / `vf_*`, 0 new hotkeys |
| **ValheimDeathrun** | `v1.1.0` | Adds **#15** `DR_BotSync` (`12 Hz`, reusable `ZPackage`) | `LokiTrapPredictor`, `DerbyBotBrain` | SE `(4096, 5600, -4096)`, `DR_*` / `dr_*`, 0 new hotkeys |

### Hard Valheim 1.0 Guardrails (Mandatory Across All AI 2.0 Code)
- **No `Queue<T>`** anywhere in `net48` Valheim mod assemblies (`UseValheimNetStandard` forwarding hazard) — use `List<T>` with an explicit head index.
- **Headless & Authority Gating:** All visual cloning, `Animator` updates, and `VisEquipment` calls MUST be guarded behind `!GUIManager.IsHeadless()`. All authoritative simulation ticks and RPC triggers MUST be guarded behind `ZNet.instance != null && ZNet.instance.IsServer()` (never `ZNet.IsDedicated()`).
- **3-Method `Hoverable`:** Every custom `Hoverable` (`TttBotAvatar`, `DeathrunBotAvatar`, etc.) MUST implement `GetHoverText()`, `GetHoverName()`, and `GetHoverOffset()`.
- **Zero ZDO Leaks:** Visual bot clones NEVER register a `ZDO` (`ZNetView.m_forceDisableInit = true` + immediate strip of `ZNetView`). Ephemeral server entities (e.g., Siege Draugr, AI rival raft pieces, Basalt pads) MUST carry their mod's round-cleanup ZDO tag (`vf_round_piece`, `dr_course_piece`, etc.).
- **Zero Runtime Reflection of Game DLLs in Tests:** All new Harmony patches and `assembly_valheim.dll` member calls are verified statically by `Mono.Cecil 0.11.6`.

---

## 2. Shared Engine Pattern 1 — Zero-ZDO `VisEquipment` + `Animator` Viking Clone Factory (`VikingVisualCloneFactory`)

Because each of the 4 mods builds as an independent BepInEx DLL (so users can install any subset of the 4 mods standalone), each mod ships its own namespaced copy of `VikingVisualCloneFactory` (e.g., `ValheimPropHunt.Visuals.VikingVisualCloneFactory`, `ValheimTTT.Visuals.VikingVisualCloneFactory`, `ValheimFlood.Visuals.VikingVisualCloneFactory`, `ValheimDeathrun.Visuals.VikingVisualCloneFactory`) sharing the exact same CIL-verified contract.

### 2.1 CIL-Verified Valheim 1.0 `VisEquipment` Fallback Mechanics

Static CIL inspection of `assembly_valheim.dll` confirms that `VisEquipment.UpdateBaseModel()`, `VisEquipment.UpdateColors()`, and `VisEquipment.UpdateEquipmentVisuals()` check `if (m_nview != null && m_nview.GetZDO() != null)` to read networked equipment hashes, and **otherwise read directly from the component's local fields** (`m_modelIndex`, `m_skinColor`, `m_hairColor`, `m_chestItem`, `m_legItem`, `m_helmetItem`, `m_shoulderItem`, `m_beardItem`, `m_hairItem`, `m_rightItem`, `m_leftItem`, `m_rightBackItem`, `m_leftBackItem`).

Therefore, a stripped clone of the `"Player"` prefab with `visEq.m_nview = null` and `visEq.m_isPlayer = true`:
- Renders 100% authentic skinned Valheim armor, helmets, capes (including `Cloth` physics), beards, hair, shields, bows, swords, axes, and sledges.
- Allocates **zero ZDOs** and generates **zero `ZDOMan` / `ZNetScene` network traffic**.
- Runs cleanly on local clients, listen-server hosts, and dedicated-server clients alike.

### 2.2 Exact Instantiation & Strict Component-Stripping Recipe

```csharp
public sealed class VikingVisualHandle
{
    public GameObject Root;
    public Animator Animator;
    public VisEquipment VisEquipment;
    public Transform HeadPivot;      // Resolved from Animator.GetBoneTransform(HumanBodyBones.Head) or fallback
    public bool IsProceduralFallback;
    public float LastYawDeg;
    public string ActiveLoopEmote = string.Empty;
}

public sealed class VikingAppearanceSpec
{
    public string BasePrefabName = "Player"; // "Player", "Dverger", or "Draugr"
    public int ModelIndex;                   // 0 = male, 1 = female
    public Vector3 SkinColor = new Vector3(1.0f, 0.85f, 0.72f);
    public Vector3 HairColor = new Vector3(0.82f, 0.68f, 0.38f);
    public string ChestItem = string.Empty;
    public string LegItem = string.Empty;
    public string HelmetItem = string.Empty;
    public string ShoulderItem = string.Empty;
    public int ShoulderVariant;              // Cape color variant (e.g., CapeLinen 0..4)
    public string BeardItem = string.Empty;
    public string HairItem = string.Empty;
    public string RightItem = string.Empty;
    public string LeftItem = string.Empty;
    public int LeftItemVariant;              // Shield style variant
    public Color FallbackTint = Color.gray;  // Used only in procedural fallback
}
```

**Mandatory Instantiation Sequence (`CreateClone(string name, Vector3 pos, Quaternion rot, VikingAppearanceSpec spec)`):**

1. **Headless Guard:** If `GUIManager.IsHeadless()`, return `null` immediately (dedicated servers never allocate visual meshes or `Animator` rigs).
2. **Resolve Prefab:** Fetch `GameObject prefab = ZNetScene.instance != null ? ZNetScene.instance.GetPrefab(spec.BasePrefabName) : null;`. If `prefab == null`, fall back immediately to `CreateProceduralVikingFallback(name, pos, rot, spec)` (clean lightweight capsule/cloak rig with `HeadPivot` so unit/minimal environments never throw NRE).
3. **Inactive Staging Parent + `ZNetView.m_forceDisableInit`:**
   - Maintain a single hidden inactive staging parent (`_stagingParent`, `SetActive(false)`, `HideFlags.HideAndDontSave`).
   - Wrap `UnityEngine.Object.Instantiate(prefab, pos, rot, _stagingParent.transform)` inside:
     ```csharp
     bool prevForceDisable = ZNetView.m_forceDisableInit;
     ZNetView.m_forceDisableInit = true;
     GameObject clone = null;
     try
     {
         clone = UnityEngine.Object.Instantiate(prefab, pos, rot, _stagingParent.transform);
     }
     finally
     {
         ZNetView.m_forceDisableInit = prevForceDisable;
     }
     ```
   - Because `_stagingParent` is inactive, `Awake()` / `OnEnable()` on `Player`, `Humanoid`, `Character`, `ZNetView`, `FootStep`, `Talker`, etc. **never fire before stripping completes**.
4. **Strict Dependency-Ordered Stripping (using `DestroyImmediate` while inactive):**
   Strip in **exact reverse-dependency order** (avoiding Unity `RequireComponent` warnings and preventing orphaned `OnDestroy` hooks):
   - **Pass 1 — Gameplay & AI Brains:** `Player`, `Humanoid`, `MonsterAI`, `BaseAI`, `Character`, `SEMan` (if component), `Skills`, `PlayerController`, `Ragdoll`, `Humanoid` subclasses.
   - **Pass 2 — Animation/Audio/Network Bridges:** `CharacterAnimEvent`, `FootStep`, `Talker`, `ZSyncTransform`, `ZSyncAnimation`, `WaterVolume` receivers (`Floating`, `LiquidSurface` listeners), `AudioSource` (optional: mute or strip footsteps/breathing), `ImpactEffect`.
   - **Pass 3 — Network Identity:** `ZNetView` (must come *after* `ZSyncTransform` / `ZSyncAnimation` / `Character` which depend on it!).
   - **Pass 4 — Physics Colliders & Rigidbodies:** Strip all `Collider` and `Rigidbody` components on the visual clone **unless** the caller attaches its own controlled hit capsule on the parent wrapper (e.g., `TttBotAvatar` and `DeathrunBotAvatar` put their single `CapsuleCollider` on the outer `IDestructible` wrapper, keeping the visual child collider-free so bots never collide with themselves or jam player movement).
   - **Explicitly KEEP:** `VisEquipment`, `Animator`, `LODGroup`, `SkinnedMeshRenderer`, `MeshRenderer`, `MeshFilter`, `Cloth`, and bone hierarchy transforms.
5. **Configure `VisEquipment` & `Animator` Before Activation:**
   ```csharp
   VisEquipment visEq = clone.GetComponent<VisEquipment>();
   if (visEq != null)
   {
       visEq.m_nview = null;
       visEq.m_isPlayer = string.Equals(spec.BasePrefabName, "Player", StringComparison.Ordinal);

       visEq.SetModel(spec.ModelIndex);
       visEq.SetSkinColor(spec.SkinColor);
       visEq.SetHairColor(spec.HairColor);
       visEq.SetChestItem(spec.ChestItem ?? string.Empty);
       visEq.SetLegItem(spec.LegItem ?? string.Empty);
       visEq.SetHelmetItem(spec.HelmetItem ?? string.Empty);
       visEq.SetShoulderItem(spec.ShoulderItem ?? string.Empty, spec.ShoulderVariant);
       visEq.SetBeardItem(spec.BeardItem ?? string.Empty);
       visEq.SetHairItem(spec.HairItem ?? string.Empty);
       visEq.SetRightItem(spec.RightItem ?? string.Empty);
       visEq.SetLeftItem(spec.LeftItem ?? string.Empty, spec.LeftItemVariant);
   }

   Animator animator = clone.GetComponentInChildren<Animator>(true);
   if (animator != null)
   {
       // CRITICAL CIL FIX: Valheim Player clips emit AnimationEvents ("OnFootStep", "Hit", "TrailOn", etc.)
       // targeting CharacterAnimEvent. Since CharacterAnimEvent was stripped, leaving fireEvents = true
       // floods BepInEx logs with "AnimationEvent 'OnFootStep' has no receiver!" every stride.
       animator.fireEvents = false;
       animator.applyRootMotion = false;
       animator.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
   }
   ```
6. **Detach & Activate:** Reparent `clone.transform.SetParent(parentOrNull, worldPositionStays: true); clone.SetActive(true);`, then invoke `visEq.UpdateVisuals()` once active so instantiated armor/weapon sub-meshes bind cleanly to the active skeleton.

### 2.3 Locomotion, Combat Triggers & All 25 Valheim 1.0 Emotes

`VikingVisualCloneFactory` provides a zero-allocation `DriveLocomotion` helper called every frame on clients (using `Animator.StringToHash` cached constants):

| Parameter / Trigger | Type | Usage |
|---|---|---|
| `forward_speed` | `float` | Signed local Z velocity (`Vector3.Dot(worldVel, transform.forward)`), dampened with `dt * 10f` |
| `sideway_speed` | `float` | Signed local X strafe velocity (`Vector3.Dot(worldVel, transform.right)`) |
| `turn_speed` | `float` | Angular yaw delta in radians/sec clamped to `[-4f, +4f]` |
| `onground` | `bool` | `true` when grounded, `false` during hops/falls/grapple arcs |
| `crouching` | `bool` | `true` during stealth crouch, task inspection, or trap-ducking |
| `inWater` | `bool` | `true` when Flood bot is dunked in `Swimming` state |
| `swing_longsword` | `trigger` | Sword/axe/sledge melee swing |
| `bow_fire` | `trigger` | Bow/arbalest shot release (`bow_aim` bool while drawing) |
| `knife_stab` | `trigger` | Knife / dagger strike |
| `stagger` | `trigger` | Whiff stagger (`GuessWho`), hit stagger, or knockback impact |
| `emote_stop` | `trigger` | Cleanly cancels any active looping emote before walking or combat |

**All 25 Valheim 1.0 Emotes (CIL-verified against `Emotes` enum & `Player` AnimatorController):**
- **One-Shot Trigger Emotes (`animator.SetTrigger("emote_" + name)`):**
  1. `wave`, 2. `challenge`, 3. `cheer`, 4. `nonono`, 5. `thumbsup`, 6. `point`, 7. `blowkiss`, 8. `bow`, 9. `comehere`, 10. `headbang`, 11. `kneel`, 12. `laugh`, 13. `roar`, 14. `shrug`, 15. `dance`, 16. `despair`, 17. `flex`, 18. `toast`, 19. `cower`, 20. `cry`
- **Looping Bool Emotes (`animator.SetBool("emote_" + name, active)` + `SetTrigger("emote_stop")` on exit):**
  21. `sit`, 22. `rest`, 23. `sleep`, 24. `meditate`, 25. `idle` (handled via `emote_sit` / `emote_rest` / `emote_sleep` / `emote_meditate` / `emote_cower` fallback; helper `PlayEmote(handle, emoteName, bool isLoop)` maintains `handle.ActiveLoopEmote` and always clears previous bools + fires `emote_stop` when transitioning to locomotion `speed > 0.35f`).

> [!IMPORTANT]
> **Static CIL Safety:** Do not call `Emotes` enum members directly if any version drift exists; store the 25 lowercase string names in `VikingEmoteCatalog` and pre-hash `"emote_" + name` with `Animator.StringToHash` at static init. Validate parameter existence via a cached `HashSet<int>` built once from `animator.parameters` on first clone so no Unity warning can ever fire on an unrecognized parameter!

### 2.4 Dedicated-Server Parity & Cross-Mod Integration

| Mod | Sync Mechanism | Visual Integration |
|---|---|---|
| **ValheimFlood (`v1.1.0`)** | **New RPC #13: `VF_BotSync`** (`10 Hz` broadcast to `ZRoutedRpc.Everybody`, reusable `ZPackage`, zero per-tick allocs). Payload: `byte botCount`, per bot: `byte botId`, `byte teamId`, `byte role` (`0=RaftJarl, 1=Helmsman, 2=Gunner, 3=Bosun`), `byte outfitVariant`, `Vector3 pos`, `float yaw`, `byte stateFlags` (`bit0=alive, bit1=swimming, bit2=firing, bit3=repairing, bit4=bombLavaThrow`), `Vector3 fireTargetPos`. | Dedicated-server & co-op clients instantiate animated `VikingVisualCloneFactory` crews per `botId`, interpolate positions at 60 FPS, drive `forward_speed`/`inWater`/`bow_fire`/`swing_longsword` triggers, and spawn client-side arcing arrow/bomb visual trails from `pos` to `fireTargetPos` whenever `bit2` transitions high! |
| **ValheimDeathrun (`v1.1.0`)** | **New RPC #15: `DR_BotSync`** (`12 Hz` broadcast to `ZRoutedRpc.Everybody`, reusable `ZPackage`). Payload: `byte botCount`, per bot: `byte botId`, `byte role` (`Runner, Loki, DerbySkater, EinherjarGuard`), `byte outfitVariant`, `Vector3 pos`, `float yaw`, `Vector3 velocity`, `byte stateFlags` (`bit0=alive, bit1=grounded, bit2=grappling, bit3=skating, bit4=crouching`), `byte animTrigger` (`0=none, 1=swing_longsword, 2=bow_fire, 3=knife_stab, 4=stagger, 5=emote_cheer, 6=emote_laugh, 7=emote_challenge`). | Remote clients render real Viking AI Loki on the catwalk (laughing/pointing when springing traps!), animated AI Runners sprinting/grappling/dueling, skating AI Derby bots swinging sledges, and Einherjar Siege Hearth-Guards firing bows & hammering barricades. |
| **ValheimPropHunt (`v1.6.0`)** | Extends existing `PH_BotSync` (Seekers) and `PH_GuessWhoNpcSync` (`10 Hz`, adding `byte emoteId` + `byte gazeTargetFlags` to existing compact packet). | `PropHuntBotController` AI Seekers upgrade from primitives to armored `VikingVisualCloneFactory` hunters (wolf/bronze/iron/padded sets + axe/sword/sledge). `GuessWhoNpcController` villagers upgrade to 6 distinct `VikingVisualCloneFactory` villager outfits (`CapeLinen` variants + tunic/leather/rags/helmets). **Human Hiders in `GuessWho` keep their real animated `Player` body**, applying client-side `VisEquipment` villager overrides via `VisEquipmentPatches` so players visually match the crowd 1-to-1! |
| **ValheimTTT (`v3.5.0`)** | Reuses existing `TTT` bot position/state sync (`UnicastRpcBus`). | `TttBotAvatar` upgrades from primitives to `VikingVisualCloneFactory` driven by a shared deterministic `TttBotOutfitCatalog.GetOutfitForBot(ulong botSteamId)` matching `TttCorpsePrefab`'s `BotChestPrefabs` / `BotLegPrefabs` / `BotHelmetPrefabs` / `BotBeardPrefabs` / `BotHairPrefabs` / `BotHairColors` tables — guaranteeing **100% seamless visual continuity** when a living bot dies and spawns its `Player_ragdoll` corpse! Weapon `SetRightItem` updates live whenever a bot equips a melee weapon, bow, arbalest, or repeater. |

---

## 3. Shared Engine Pattern 2 — 12-Line `Y = 5600m` Sky-Arena `Pathfinding` NavMesh Unlock

### 3.1 CIL-Verified Root Cause in `assembly_valheim.dll`

Static CIL inspection of `Pathfinding` in Valheim 1.0 `assembly_valheim.dll` reveals why vanilla Recast NavMesh baking fails silently for all four sky arenas at `Y = 5600m`:
- `Pathfinding.m_tileHeight` is hardcoded to `6000.0f` (`±3000m` half-extents around tile center Y).
- `Pathfinding.GetTilePos(Vector3Int tile)` constructs `new Vector3(tile.x * m_tileSize, 2500.0f, tile.z * m_tileSize)`.
- Consequently, `BuildTile` bakes NavMesh geometry strictly inside **`Y ∈ [2500 - 3000, 2500 + 3000] = [-500m, +5500m]`** — missing our `Y = 5600m` sky arenas by exactly **`100m`**!
- Additionally, `Pathfinding.IsUnderTerrain(Vector3 p)` rejects high-altitude sky samples if heightmap comparison misfires against distant sea-floor terrain below the floating platform.

### 3.2 Guarded 12-Line Harmony Patch Specification

Each mod hosting a `Y = 5600m` sky arena (`ValheimPropHunt`, `ValheimTTT`, `ValheimFlood`, `ValheimDeathrun`) registers a lightweight `SkyArenaPathfindingPatches` class. All four mods check **only their own active arena quadrant** (strictly within `±128m` on `X` and `Z` of their active arena origin while a round is active), guaranteeing **zero interference** with each other and **zero impact on survival-world pathfinding**:

```csharp
[HarmonyPatch(typeof(Pathfinding))]
public static class SkyArenaPathfindingPatches
{
    public const float SkyArenaTileCenterY = 3000f;      // Shifts bake volume to [0m, +6000m]
    public const float SkyArenaAltitudeFloorY = 5400f;   // Guard threshold for IsUnderTerrain
    public const float ActiveArenaHalfExtentXZ = 128f;   // 2x2 zone column around arena origin

    public static bool IsSkyArenaActive;
    public static Vector3 ActiveArenaOrigin;

    [HarmonyPatch(nameof(Pathfinding.GetTilePos))]
    [HarmonyPostfix]
    private static void GetTilePos_Postfix(ref Vector3 __result)
    {
        if (IsSkyArenaActive &&
            Mathf.Abs(__result.x - ActiveArenaOrigin.x) <= ActiveArenaHalfExtentXZ &&
            Mathf.Abs(__result.z - ActiveArenaOrigin.z) <= ActiveArenaHalfExtentXZ)
        {
            __result.y = SkyArenaTileCenterY;
        }
    }

    [HarmonyPatch(nameof(Pathfinding.IsUnderTerrain))]
    [HarmonyPostfix]
    private static void IsUnderTerrain_Postfix(Vector3 p, ref bool __result)
    {
        if (__result && IsSkyArenaActive && p.y >= SkyArenaAltitudeFloorY &&
            Mathf.Abs(p.x - ActiveArenaOrigin.x) <= ActiveArenaHalfExtentXZ &&
            Mathf.Abs(p.z - ActiveArenaOrigin.z) <= ActiveArenaHalfExtentXZ)
        {
            __result = false;
        }
    }
}
```

### 3.3 Arena Bake Trigger & Path Query Contract (`SkyArenaNavService`)

1. **Activation & Poke:** Immediately after a sky arena blueprint finishes instantiating on the server (or local host):
   - Set `SkyArenaPathfindingPatches.ActiveArenaOrigin = arenaOrigin;`
   - Set `SkyArenaPathfindingPatches.IsSkyArenaActive = true;`
   - Invoke `Pathfinding.instance?.PokeArea(arenaOrigin, Pathfinding.AgentType.Humanoid);` (plus 4 corner offsets `±32m` on `(X, Z)` for large multi-room arenas such as TTT Citadel/Shipyard or Deathrun Gauntlet segments) so Valheim's async NavMesh tile builder bakes the sky floor, ramps, and stairs within `~0.5–1.5s`.
2. **Teardown:** On round end / arena cleanup / `OnDestroy()`, always reset `SkyArenaPathfindingPatches.IsSkyArenaActive = false;` so tiles outside matches remain untouched.
3. **Runtime Path Query with Graceful Fallback:**
   ```csharp
   public static bool TryComputeNavPath(Vector3 from, Vector3 to, List<Vector3> pathBuffer)
   {
       pathBuffer.Clear();
       if (Pathfinding.instance != null &&
           Pathfinding.instance.GetPath(from, to, pathBuffer, Pathfinding.AgentType.Humanoid, requireFullPath: false) &&
           pathBuffer.Count > 0)
       {
           return true;
       }
       // Fallback while async tile bake warms up or on detached platforms:
       // caller falls back to existing BotWaypointGraph / raycast steering.
       return false;
   }
   ```
4. **Static Audit Check:** Every mod's `HookCheckTests` (`Mono.Cecil 0.11.6`) automatically verifies `Pathfinding.GetTilePos(Vector3Int)`, `Pathfinding.IsUnderTerrain(Vector3)`, `Pathfinding.PokeArea(Vector3, Pathfinding.AgentType)`, and `Pathfinding.GetPath(Vector3, Vector3, List<Vector3>, Pathfinding.AgentType, bool, bool, bool)` (matching the exact Valheim 1.0 overload signature in `assembly_valheim.dll`).

---

## 4. Mod-by-Mod Tactical Brain Upgrades

---

### 4.1 `ValheimPropHunt v1.6.0` — AI 2.0 Specification

**Primary Files Modified / Added:**
- `src/ValheimPropHunt/Visuals/VikingVisualCloneFactory.cs` *(new)*
- `src/ValheimPropHunt/Arena/SkyArenaPathfindingPatches.cs` *(new)*
- `src/ValheimPropHunt/Match/GuessWhoSimulation.cs` *(expanded pure-C# crowd + suspicion engine)*
- `src/ValheimPropHunt/Match/GuessWhoNpcController.cs` *(VisEquipment villager clones + client Hider disguise sync)*
- `src/ValheimPropHunt/Match/PropHuntBotController.cs` *(VisEquipment Seekers, mode-aware Hider/Seeker AI, AI-vs-AI hunting)*
- `src/ValheimPropHunt/Disguise/VisEquipmentPatches.cs` *(client-side villager outfit override for human GuessWho Hiders)*

#### A. `GuessWho` Crowd Realism (`GuessWhoSimulation.cs` — Pure C#)

Extend `GuessWhoNpcAnimState` to include:
```csharp
public enum GuessWhoNpcAnimState : byte
{
    Idle = 0,
    Walk = 1,
    Emote = 2,
    Scatter = 3,
    InspectTask = 4,     // Fake Rune-Touch task channeling
    JogBurst = 5,        // Human-like short sprint burst
    Hop = 6,             // Rare playful hop
    SocialChat = 7       // Paired conversation cluster
}
```

Four deterministic crowd-believability behaviors (all ticked cleanly in `GuessWhoSimulation.Tick(float dt, float now, IReadOnlyList<GuessWhoSeekerObservation> seekers)`):

1. **Fake Rune-Touch Task Inspecting (`InspectTask`):**
   - When a villager arrives within `2.4m` of any active or inactive task beacon waypoint, roll `28%` chance to enter `InspectTask` for `2.2–3.8s`, facing the beacon, lowering into `crouching = true` or `emote_kneel` / `emote_point` channeling pose.
   - Prevents Seekers from trivially identifying any player standing still near a Rune-Touch beacon.
2. **Social Conversation Clusters (`SocialChat`):**
   - Every `4.0s`, idle villagers scan for 1–2 other idle/walking villagers within `2.2m` (max cluster size `3`).
   - Paired villagers turn smoothly to face the cluster centroid, stay locked for `4.0–7.5s`, and alternate authentic Valheim emotes (`toast`, `wave`, `laugh`, `thumbsup`, `shrug`, `cheer`) staggered by `1.4–2.4s` so they look like an organic tavern crowd.
3. **Seeker Reactive Gaze & Step-Aside:**
   - Pass active Seeker positions + speeds into `Tick(...)`.
   - Any villager within `5.0m` of a Seeker updates `GazeYawDeg` (driven on client via `HeadPivot` / subtle `turn_speed` look-at).
   - If a Seeker sprints (`speed >= 4.5 m/s`) within `1.8m` on an intersecting heading, the villager smoothly sidesteps `1.4m` perpendicular to the Seeker's velocity vector (`StepAside` micro-move) and triggers `emote_cower` or `emote_shrug`.
4. **Human-Like Cadence Variation:**
   - Walking villagers have a `14%` per-waypoint probability of a `1.2–2.2s` `JogBurst` at `4.8 m/s` (matching human Valheim jog speed), a `12%` chance of a mid-path waypoint redirect (turning abruptly toward a different waypoint), and a `4%` chance of a brief `0.45s` `Hop` (`onground = false`).
   - Result: A human Hider jogging briefly, changing direction, or accidentally tapping Space no longer instantly outs themselves as the only non-robotic entity!

#### B. `GuessWho` AI Hider Impostor Bots & Non-Omniscient AI Seeker Bots

- **AI Hider Impostor Bots (`GuessWhoSimulation` + `PropHuntBotController`):**
  - Navigate between their assigned Rune-Touch task beacons using `SkyArenaNavService` (with waypoint fallback), blend into `SocialChat` clusters when a Seeker approaches within `7m`, trigger body-swap when a Seeker's gaze locks onto them within `5m` (`DefaultBodySwapCooldownSec`), and complete tasks organically.
- **Non-Omniscient AI Seeker Suspicion Evaluator (`GuessWhoSuspicionEvaluator` in `GuessWhoSimulation.cs`, pure C#):**
  - **NEVER** reads `isHuman` or ground-truth Hider flags! Evaluates **every** visible entity (all 24–36 NPCs + all alive human/bot Hiders) identically using observable signals:
    - **Sprint Anomaly (`+32/s`):** Moving faster than `5.3 m/s` while `ScatterUntil` is not active.
    - **Isolated Task Hovering (`+25`):** Standing within `2.5m` of a task beacon with `0` other villagers within `4.5m` for `> 1.5s`.
    - **Unclustered Counter-Flow (`+18/s`):** Moving directly against an active crowd scatter vector or hugging arena perimeter corners (`> 92%` arena radius) alone.
    - **Sudden Facing / Snap-Turn (`+15`):** Yaw delta `> 150°` in `< 0.15s` while moving.
    - **Decay (`-10/s`):** Suspicion decays when blending in a `SocialChat` cluster or strolling smoothly.
  - When any entity's suspicion score crosses `>= 65.0f` within `16m` LOS, the AI Seeker pursues and swings at the suspect.
  - **Innocent-Hit Penalty Parity:** If the AI Seeker swings at an innocent NPC, it triggers the exact same wrong-hit penalty as a human Seeker: `stagger` animation (`1.5s` whiff recovery), `TriggerScatter(impactPos)` across nearby villagers, and clearing that NPC's suspicion score to `0` with a `10s` immunity cooldown!

#### C. Mode-Aware Prop Hunt Bots (`PropHuntBotController.cs`)

1. **`WispHunt` / Fog / Blizzard Vision Scaling & Wall LOS:**
   - Replace unlimited/flat detection range with mode-aware `EffectiveVisionRange`:
     - `MatchMode.WispHunt`: **`5.5m`** (matches Valheim Wisp demister radius).
     - Blizzard / Midnight weather mutators: **`6.5m`**.
     - Standard daylight modes: **`16.0m`**.
   - Require a clear `Physics.Linecast(seekerEyePos, targetCenterPos, PropHuntWallMask)` before acquiring or maintaining visual lock (taunt audio pings still allow hearing-based investigation through walls within `InvestigateRadius`).
2. **`FreezeTag` Rescue & Petrification Parity:**
   - `BotHiderAgent` gains `bool IsPetrified` and `float ThawProgressSec`.
   - When an AI Seeker hits an AI Hider in `MatchMode.FreezeTag`, the AI Hider freezes in place (petrified ice VFX) instead of dying.
   - Free AI Hider Bots scan for petrified teammates (both human and bot!), prioritize sprinting to the nearest petrified ally when no Seeker is within `7m`, and hold within `PropHuntBalanceConfig.Current.FreezeTagThawRadiusMeters` (`3.0m`) for `2.0s` to thaw them!
3. **`HunterRevenge` / Overdrive Ankle-Biter Tackle (`[K]`):**
   - Small-prop (`PropSizeTier.Small` / `Tiny`) AI Hider Bots in `HunterRevenge` or during final-minute Overdrive execute a `[K]` Ankle-Biter Tackle lunge when a Seeker enters `3.4m` (`14.0s` per-bot cooldown), applying standard lunge knockback + brief Seeker stagger before fleeing.
4. **Bifrost Portals & Fermenter Mead:**
   - Fleeing AI Hider Bots check for active Bifrost portals within `6.0m` and duck through them to break pursuit.
   - Pursuing AI Seeker Bots follow through recently used portals (`< 2.5s` window) or interact with nearby Ratatosk Fermenter Mead kegs (`< 5.0m`) when speed-buff is inactive.
5. **AI Seekers vs. AI Hiders (Mixed & Full-Bot Demo Matches):**
   - `TickServerSeekers` merges alive `ServerHiderBots` into `ScratchTargets` alongside human Hiders (subject to the same LOS, `EffectiveVisionRange`, and disguise-suspicion rules) so solo spectator/demo matches and mixed lobbies run complete, lively rounds end-to-end.

---

### 4.2 `ValheimTTT v3.5.0` — AI 2.0 Specification

**Primary Files Modified / Added:**
- `src/ValheimTTT/Visuals/VikingVisualCloneFactory.cs` *(new)*
- `src/ValheimTTT/Visuals/TttBotOutfitCatalog.cs` *(new — shared deterministic outfit palette for `TttBotAvatar` & `TttCorpsePrefab`)*
- `src/ValheimTTT/Arena/SkyArenaPathfindingPatches.cs` *(new)*
- `src/ValheimTTT/Server/TttBotSuspicionEngine.cs` *(new — pure C# evidence-driven suspicion matrix)*
- `src/ValheimTTT/Server/TttBotManager.cs` *(VisEquipment avatars, Detective/Traitor playbooks, ranged attacks, `[Z]` callouts, multi-story/trapdoor/weather nav)*
- `src/ValheimTTT/Death/TttCorpsePrefab.cs` *(reads `TttBotOutfitCatalog` for 1-to-1 outfit parity)*

#### A. Evidence-Driven Suspicion Matrix (`TttBotSuspicionEngine.cs` — Pure C#, Zero RDM)

Replaces omniscient `IsHostileTarget` role peeking whenever `BotCombatInClassic = true` (retaining team-deathmatch hostility only in non-deduction modes like `TeamDeathmatch` / `Juggernaut` / `Infectious`).

**Per-Observer Suspicion Table:** Each bot observer (`observerId`) maintains `Dictionary<ulong, float> _suspicion` (clamped `[-100f, +150f]`) and `HashSet<ulong> _confirmedHostiles`:

| Evidence Event (`SuspicionEventType`) | Delta | Sight / Range Condition | Notes |
|---|---:|---|---|
| `WitnessedUnprovokedViolence` | **`+100`** | Observer within `24m` + clear LOS; victim was not already `>= 80` suspect | Immediate hostile lock for Innocents/Detectives |
| `WitnessedContrabandHeld` | **`+85`** | Observer within `18m` + LOS; target openly holding `AssassinDagger`, `RunicC4`, `FlareGun`, or `CorpseBag` | Instant kill-on-sight threshold (`>= 80`) |
| `WitnessedC4PlantOrCorpseTamper` | **`+95`** | Observer within `20m` + LOS; planting C4 or burning/mining/bagging a corpse | Instant hostile lock + triggers `[Z]` callout |
| `DvergrTesterRedFlash` | **`+100`** | Broadcast to all bots within `28m` or relayed via radio | Hard Traitor confirmation |
| `DvergrTesterGreenClear` | **`-100`** | Broadcast to all bots within `28m` | Hard Innocent clearance (immune to soft suspicion unless caught red-handed!) |
| `DetectiveRadioCallout` | **`+70`** | Any confirmed Detective emits `"X is a Traitor!"` via `[Z]` callout | Stacks with any minor suspicion (`+15`) to authorize engagement |
| `DnaRadarPingConfirmed` | **`+100`** | Detective bot's own DNA sample locks onto killer | Detective marks suspect hostile & broadcasts callout |
| `SelfDefenseHitReceived` | **`+100`** | Target damaged this bot directly | Immediate self-defense authorization |

- **Hostility Threshold (`HostileThreshold = 80.0f`):**
  - Innocent & Detective bots **NEVER** attack any player/bot with `suspicion < 80f` (**Zero RDM guarantee**).
  - Innocent & Detective bots **NEVER** attack confirmed Innocents (`GreenClear` unless overridden by fresh `+100` witnessed violence/self-defense).
  - Traitor bots know fellow Traitors (via role roster) and never attack teammates, but maintain cover — only initiating ambushes when isolated (`<= 1` non-Traitor witness within `16m`) or during `FenrirEclipse` / endgame clutch.

#### B. Detective Bot Toolkit

- **Corpse Investigation & DNA Sampling:** When an unconfirmed corpse enters `18m`, Detective bots path to it, confirm the body, and invoke `fsm.HandleServerSampleDna(bot.SteamId, corpse.CorpseUid)`.
- **DNA Radar Tracking:** Upon receiving a DNA scan pulse direction/position from `DnaTracker`, the Detective bot updates its pursuit waypoint toward the killer and raises `DnaRadarPingConfirmed (+100)` once within visual range of the matching suspect.
- **Dvergr Tester Operation:** When a suspect (`suspicion >= 30f` or unverified) steps inside an arena `DvergrTester` chamber, the Detective bot paths to the tester lever and activates it; all observing bots ingest the resulting `RedFlash (+100)` or `GreenClear (-100)`.
- **Smart Credit Spending:** Detective bots spend available credits via `ShopTransactionService`:
  - `Runic Healing Station` when `>= 2` confirmed Innocents/Detectives are below `75 HP` (placed in a sheltered room).
  - `Hugin's Ward Stone` placed near central choke points or Tester entrance.
  - `Defuser` purchased immediately when an armed `Runic C4` beep is detected within `24m`, then paths straight to defuse!

#### C. Traitor Bot Playbook

- **Covert Gadget Execution (`0` non-Traitor witnesses within `16m` + LOS):**
  - Plants `Runic C4` (`45s` fuse) in high-traffic rooms (Meadhall / Tester corridor) and retreats `> 18m` before detonation.
  - Poisons nearby `Banquet Mead` kegs when unobserved.
  - Triggers `Fenrir Eclipse` blackout right before launching a coordinated ambush on a 2-player group.
  - Presses arena `TraitorButton` trap switches (trapdoors, spike walls, fire jets) via `TrapAndTesterController` specifically when an Innocent/Detective crosses the linked trap trigger volume!
- **Survival & Sustenance:**
  - Hurt Traitor bots (`HP < 60`) drink safe (unpoisoned) Banquet Mead.
  - Hurt or poisoned Innocent/Detective bots actively path to the nearest active `Runic Healing Station`.

#### D. Bot `[Z]` Callouts & Ranged Weapon Combat

- **Authentic Quick Callouts:** Bots invoke `fsm.HandleServerQuickCallout(bot.SteamId, calloutId, targetName, isTeamRadio)` with a `6.0s` per-bot anti-spam cooldown:
  - *"Found a body!"* upon discovering an unconfirmed corpse.
  - *"<Name> is a Traitor!"* when a suspect crosses `>= 80` suspicion (propagates `+70` `DetectiveRadioCallout` when spoken by a Detective!).
  - *"Help!"* when attacked while below `65 HP`.
  - Traitor-only team radio (`isTeamRadio: true`) when planting C4 or triggering `Fenrir Eclipse`.
- **Ranged Combat (`18.0m` Range + LOS Raycast):**
  - Bots holding `TTT_HuntsmanBow`, `TTT_Arbalest`, or `TTT_DvergrRepeater` no longer wait to close to `2.2m` melee!
  - At `3.0m < dist <= 18.0m` with clear `Physics.Linecast` LOS, the bot strafes laterally, aims with configurable spread (`±4°` Innocents, `±2.5°` Detective/Traitor), triggers `bow_fire`, and resolves damage through `ShadowHpAuditor` / `CombatMath` using `WeaponStatRegistry` values (respecting reload cadence and ammo limits).
  - At `dist <= 2.4m` (or with melee weapons), falls back to `2.2m` melee swings (`swing_longsword` / `knife_stab`).

#### E. Environmental & Multi-Story Navigation

- **Weather & Mutator Awareness:**
  - During `AshlandsCinderStorm`, bots query `fsm.IsPositionUnderActiveArenaRoof(x, y, z)`; if exposed outdoors, they immediately path to the nearest sheltered waypoint (`IsPositionUnderActiveArenaRoof == true`) before resuming patrol.
  - During `FenrirEclipse` blackout, Innocent bots buddy up within `5.0m` of the Detective or a `GreenClear` Innocent (breaking isolation against Traitor ambushes).
- **Multi-Story `BotWaypointGraph` + Physics Validation:**
  - Validate candidate graph edges during arena load with `Physics.Linecast` (blocking through-wall edges) while explicitly inserting intermediate stair/ladder transition nodes where vertical delta `1.5m < |dy| <= 6.0m` and a walkable stair/ladder collider exists.
  - When a bot's active path crosses a closed `Door` within `2.0m`, open the door cleanly (respecting Traitor-locked doors).
  - **Live Trapdoor Gravity Check:** Every server tick, cast a `1.4m` downward ray under each `TttBotAvatar`. If a `TraitorButton` trapdoor opens beneath a bot, the bot stops snapping to waypoint Y and **falls with real gravity (`-18 m/s²`)** until landing on a lower floor or dying in a lava/void pit!

---

### 4.3 `ValheimFlood v1.1.0` — AI 2.0 Specification

**Primary Files Modified / Added:**
- `src/ValheimFlood/Visuals/VikingVisualCloneFactory.cs` *(new)*
- `src/ValheimFlood/Arena/SkyArenaPathfindingPatches.cs` *(new)*
- `src/ValheimFlood/Core/RaftTargetSelector.cs` *(new — pure C# cut-vertex articulation vulnerability scorer)*
- `src/ValheimFlood/Core/DrakkarCrewTactics.cs` *(new — pure C# helmsman/gunner/bosun decision logic)*
- `src/ValheimFlood/Core/FloodEnums.cs` *(adds `FloodRpcNames.BotSync = "VF_BotSync"`)*
- `src/ValheimFlood/Match/FloodRpcBus.cs` *(registers & broadcasts `VF_BotSync` at `10 Hz`)*
- `src/ValheimFlood/Match/FloodBotController.cs` *(multi-mode slot-filling Jarls, component-anchored movement, `[P]` `BombLava` saves, `DrakkarAiCrewController`, client visual sync)*
- `src/ValheimFlood/Combat/DrakkarShipEngine.cs` *(exposes AI rudder/sail input hook and deck catapult AI fire trigger)*

#### A. Multi-Mode Slot-Filling AI Jarls

- Expand `FloodBotController` beyond `PracticeDockyard` so host-configured AI Jarls fill unoccupied dry-dock bays `1..4` in **`ClassicFlood`**, **`TeamFlood`**, and **`PracticeDockyard`**.
- **Full Economy & Scoreboard Registration:**
  - Register each bot in `FloodEconomyEngine` with `isBot: true` (synthetic peer ID `"bot_jarl_1..3"`, team IDs matching bay slot or opposing team in `TeamFlood`).
  - Bots appear live on the `[O]` Scoreboard with real piece counts, gold earned, eliminations, and raft buoyancy status.
- **Cross-Round Progression:**
  - Between rounds, each AI Jarl spends its earned gold from `FloodEconomyEngine` to upgrade across 4 raft templates (Tier 1: `10`-piece Pine Raft -> Tier 2: `14`-piece Corewood Catamaran -> Tier 3: `18`-piece Darkwood Bulwark Fortress -> Tier 4: `22`-piece Turret & Shield Bastion) and upgrades its combat weapon (`BowFineWood` -> `BowDraugrFang` -> `CrossbowArbalest` -> `BombSiege`).

#### B. `RaftStructuralGraph` Cut-Vertex Vulnerability Targeter (`RaftTargetSelector.cs` — Pure C#)

Replaces random piece targeting with an exact structural-graph vulnerability engine operating directly on `RaftStructuralGraph`:

1. **Articulation / Cut-Vertex Simulation (Pure C#, No `Queue<T>`):**
   - For each non-allied living raft node `v` belonging to an enemy team:
     - Temporarily evaluate connectivity & net buoyancy of `v`'s connected component if `v` were removed (using iterative DFS / `List<int>` BFS).
     - Compute `cascadeSunkCount`: the number of additional sibling pieces whose resulting sub-components drop to `NetBuoyancy < 0` or lose all hull foundations!
2. **Composite Target Priority Score:**
   ```csharp
   float baseScore = 10.0f;
   if (cascadeSunkCount > 0)
       baseScore *= 4.0f * (1.0f + 0.25f * Math.Min(cascadeSunkCount, 8)); // Cut-vertex cascade multiplier (x4.0+)
   if (node.IsHullFoundation)
       baseScore *= 2.5f;                                                 // Load-bearing pontoon / hull foundation
   if (IsHighValueWeaponOrShield(node.PrefabName))                        // piece_turret, piece_shieldgenerator
       baseScore *= 2.2f;
   if (node.CurrentHp < node.MaxHp * 0.65f)
       baseScore *= 1.8f;                                                 // Focus-fire wounded pieces
   // Mild distance tie-breaker so bots finish close threats before distant ones:
   float finalScore = baseScore / (1.0f + horizontalDistance * 0.015f);
   ```
3. **Output:** Returns the highest-scoring `RaftTargetCandidate` (`PieceId`, `TeamId`, `WorldPos`, `Score`, `PredictedCascadeSinks`) so AI Jarls systematically snap enemy bridges, sink overloaded towers, and neutralize turrets/shields first.

#### C. Component-Anchored Movement & `[P]` `BombLava` Survival

- **Fixes Mid-Water Levitation:** Previously, bots stood at the static centroid of all their pieces — floating in empty water if a raft split into two islands!
  - Now, every tick `FloodBotController` queries `RaftStructuralGraph` for the bot's connected components, selects the **highest-net-buoyancy connected component**, and anchors the bot's standing position onto the deck surface of a surviving piece inside that component (`NavMesh` / piece-to-piece stepping across connected decks).
- **Water Dunk & `[P]` `BombLava` Clutch Save:**
  - If the bot's anchored piece sinks or water rises above its deck (`waterY > footY + 0.65f`), the bot transitions to `Swimming` state (`inWater = true`, taking `25 HP/s` toxic flood damage, matching human players!).
  - Each AI Jarl carries **`1` `BombLava` charge** per round. Within `0.8s` of entering `Swimming`, if another friendly island OR the central `Leviathan` island is within `14m`, the bot aims at the water midpoint and invokes `DynamicWaterController.TrySpawnBasaltPadServer(aimPos, balance.BasaltPadLifetimeSec)` (marking `bit4=bombLavaThrow` in `VF_BotSync`) and hops onto the basalt pad to reach safety!

#### D. 3-Role Drakkar AI Warship Crew (`DrakkarAiCrewController`)

Runs server-authoritatively for solo/co-op vs AI warship matches and dedicated servers (`DrakkarShipEngine` + `FloodBotController`):

1. **AI Helmsman (`Role = 1`):**
   - Drives the AI ship's rudder & sail speed state directly through `DrakkarShipEngine` (respecting Mast stage speed caps and Rudder damage penalties!).
   - Orbits `_oceanCenter` (`ArenaMaxDriftRadiusMeters = 260m`) maintaining an optimal **`65–85m` broadside engagement band** relative to the opposing ship so port/starboard catapults stay on target while avoiding arena boundary drift.
2. **AI Broadside Gunners (`Role = 2`, 1–2 crew):**
   - Stand at mounted deck `Catapult` stations (`MountedCatapult`).
   - Continuously compute relative bearing to the enemy ship; when bearing is within **`±35°` of the catapult's broadside arc** and `ReloadTimer <= 0`, fire a loaded `BombSiege` / explosive shot with lead-angle compensation for ship velocity.
   - Between catapult reloads, draw bows (`bow_fire` via `VF_BotSync`) to harass enemy deck crew or incoming boarders.
3. **AI Bosun (`Role = 3`):**
   - Patrols the mid-deck directly above the below-deck `PowderKegMarker`.
   - Engages any human boarder who steps onto the AI ship within `12m` (melee axe/sword + bow).
   - Channels **`[P]` Deck Plank Repair** (`15.0s` cooldown, matching human cooldown) whenever `shipState.HullRatio < 0.65f` OR `shipState.MastStage < 2`, playing hammer repair animation (`bit3=repairing`).

---

### 4.4 `ValheimDeathrun v1.1.0` — AI 2.0 Specification

**Primary Files Modified / Added:**
- `src/ValheimDeathrun/Visuals/VikingVisualCloneFactory.cs` *(new)*
- `src/ValheimDeathrun/Arena/SkyArenaPathfindingPatches.cs` *(new)*
- `src/ValheimDeathrun/Core/LokiTrapPredictor.cs` *(new — pure C# velocity-leading + anti-bait trap brain)*
- `src/ValheimDeathrun/Core/DerbyBotBrain.cs` *(new — pure C# `float[11,11]` danger heatmap + powerup/clutch-save AI)*
- `src/ValheimDeathrun/Core/DeathrunEnums.cs` *(adds `DeathrunRpcNames.BotSync = "DR_BotSync"`)*
- `src/ValheimDeathrun/Match/DeathrunRpcBus.cs` *(registers & broadcasts `DR_BotSync` at `12 Hz`)*
- `src/ValheimDeathrun/Arena/TrapController.cs` *(adds `CanTriggerTrap(string trapKey, out float telegraphSec, out bool isSingleUse)` and extends all 6 traps to damage `DeathrunBotAvatar`)*
- `src/ValheimDeathrun/Match/DeathrunBotController.cs` *(upgrades to `DeathrunBotAvatar` physical runners, AI Loki predictor, FinaleDuel AI, Derby ice-physics bots, and Solo Siege Einherjar Hearth-Guards)*

#### A. Velocity-Leading + Anti-Bait AI Loki TrapBot (`LokiTrapPredictor.cs` — Pure C#)

Replaces static zone-overlap triggering with predictive, human-like trap play:

1. **Velocity-Leading Interception:**
   - Tracks smoothed `(pos, vel, prevSpeed)` for every alive Runner (human and bot).
   - Queries `TrapController.CanTriggerTrap(trapKey, out float telegraphSec, out bool isSingleUse)` before scheduling any trigger.
   - Projects each runner's future position:
     ```csharp
     float leadSec = reactionDelaySec + telegraphSec * 0.85f;
     Vec3 predictedPos = runnerPos + runnerVel * leadSec;
     ```
   - Evaluates whether `predictedPos` falls inside the trap's hazard volume (`TrapZoneBounds`).
2. **Anti-Bait Deceleration Detection:**
   - Tracks each runner's speed delta over the last `0.35s`.
   - If a runner rapidly decelerates (`speedDrop >= 3.2 m/s` just outside the trap entry edge — classic GMod Deathrun trap-baiting!), AI Loki applies a **`15%` fake-out hold** (withholding trigger for `0.6–1.1s` or until the runner re-accelerates past `4.0 m/s` into the zone).
3. **Single-Use Trap Economy (Cluster Conservation):**
   - For single-use traps (`isSingleUse == true`, e.g., `DrawbridgeDrop` or high-impact `ThorObliteratorStrike`), when `>= 3` runners are alive and `>= 2` runners are within `18m` behind the leader, AI Loki waits up to `1.8s` to catch a **runner cluster (`>= 2` runners)** rather than wasting the trap on a lone bait scout (immediately overriding wait if the lone runner is about to exit the hazard zone untouched).
4. **Expressive Catwalk Presence:**
   - AI Loki's `VikingVisualCloneFactory` avatar walks along Loki's elevated catwalk tracking the leading runner, firing `emote_laugh` on trap kills and `emote_challenge` when runners dodge a trap.

#### B. Physical Destructible AI Runner Bots (`DeathrunBotAvatar`)

Upgrade `DeathrunBotController` Runner bots from non-physical floating capsules to full **`DeathrunBotAvatar : MonoBehaviour, IDestructible, Hoverable`** (implementing all **3** Valheim 1.0 `Hoverable` methods: `GetHoverText()`, `GetHoverName()`, `GetHoverOffset()`):

- **Physics & Traversal:**
  - Real vertical velocity + gravity (`-18 m/s²`) + downward ground raycast (bots fall off ledges and dropped drawbridges instead of hovering!).
  - **`GrapplingPoint` Swing Arcs:** When approaching a chasm tagged with a `GrapplingPoint`, the bot computes a parabolic pendulum swing arc across the gap (`bit2=grappling` in `DR_BotSync`).
  - **`m_iceShoes` Drift:** Applies authentic low-friction acceleration/deceleration on ice sections.
  - **`BombLava` Bridge Recovery:** If a `DrawbridgeDrop` opens ahead of a bot carrying a Basalt charge, the bot throws `DeathrunMovementAndGadgets.TrySpawnBasaltPadServer(...)` onto the gap and hops across.
  - **Telegraph-Aware Caution:** Detects active `TrapController` telegraphing zones ahead and halts **`1.2m` outside the armed hazard edge**, resuming sprint as soon as the hazard clears (or baiting forward briefly like a real player).
- **Full Vulnerability to All 6 Traps:**
  - `DrawbridgeDrop` (floor disappears -> falls to void), `TrollSpringTrap` (upward/sideways knockback velocity), `DvergrBallistaVolley` (pierce damage via `IDestructible.Damage`), `RollingCrushers` (impact crush), `ThorObliteratorStrike` (AoE lightning strike), and `AshlandsFlameJet` (burn damage).
- **Active AI Duelist Combat in ALL 4 `DeathrunFinaleMode` Arenas:**
  1. `CrowbarShoveBridge`: Advances toward opponent along narrow bridge, timing heavy `swing_longsword` sledge shoves to knock the opponent off the side while dodging edge angles.
  2. `CatapultBasketDuel`: Aims arcing catapult rock lobs with target-velocity lead and sidesteps incoming impact shadows.
  3. `InstagibArbalest`: Uses `SkyArenaNavService` / pillar cover peeking, stepping out to fire aimed `bow_fire` arbalest bolts (`1.4s` aim windup) and ducking back behind cover during reload.
  4. `VikingKnifePit`: Aggressive circle-strafing (`sideway_speed`), short lunge bursts, and `knife_stab` combos with occasional `0.4s` dodge-roll retreats when opponent winds up.

#### C. Danger-Heatmap AI Derby Skaters (`DerbyBotBrain.cs` — Pure C#)

Pure-C# tactical solver operating on `DerbyGridSimulation`'s **`11 × 11` tile grid**:

1. **`float[11, 11]` Blast-Lane Danger Heatmap:**
   - Every tick, zeroes `dangerMap[11, 11]`.
   - For every shattered/missing tile: marks `dangerMap[r, c] = +1000f` (impassable void).
   - For every active `MelonBomb` at `(br, bc)` with `blastRange` and `fuseRemainingSec`:
     - Computes urgency weight `w = 100f / Math.Max(0.25f, fuseRemainingSec)`.
     - Paints `(br, bc)` and all 4 orthogonal cross-blast lanes up to `blastRange` (stopping at solid cover if applicable) with `+= w`.
2. **Tile Utility Evaluation (BFS Reachable Tiles Within 3 Steps, Using `List<int>`):**
   - For each reachable safe tile `(r, c)`:
     - `score = -dangerMap[r, c]`
     - `+ 45.0f` if a `DerbyPowerupType` (`ExtraBomb`, `BlastRange`, `SkateSpeed`) sits on `(r, c)`
     - `+ 8.0f * openSafeNeighborCount(r, c)` (prevents cornering itself!)
     - `- 2.5f * distFromCenter` (mild center-control bias so bots don't skate onto outer edge tiles needlessly)
   - Places a bomb when adjacent to an opponent or destructible crate **only if** at least one escape tile with `dangerMap == 0f` remains reachable after adding the bot's own prospective bomb cross-lanes!
3. **Physical Ice-Friction & Sledge Combat:**
   - Bot velocity integrates with real ice-skating friction (`drag = 1.6f`), sliding physically when struck by bomb blast waves or knockback sledges.
   - Swings knockback sledge (`swing_longsword`) when an opponent skates within `2.6m` near a shattered-tile edge.
4. **Clutch Tier-2 `[;]` `BombLava` Pad Save (`65%` Probability):**
   - When knocked off an intact tile over void (`!IsTileIntact(botRow, botCol)` and `botTier >= 2` with Basalt save off cooldown), rolls a **`65%` reaction check** (`0.20–0.45s` reaction delay) to trigger `TrySpawnBasaltPadServer` beneath itself and skate back onto an intact tile!

#### D. Solo `DraugrSiege` AI Einherjar Hearth-Guards

- When playing `DeathrunGameMode.DraugrSiege` solo (or with host option `SiegeEinherjarCount = 1..2`), spawn 1–2 allied Viking **Einherjar Hearth-Guard** bots (`VikingVisualCloneFactory` with wolf/padded armor + bow + repair hammer, synced via `DR_BotSync`).
- **Patrol & Fire:** Patrol inside the Meadhall perimeter along `SkyArenaNavService` waypoints, prioritizing incoming `Fenring` and `Draugr` (`SpawnedSiegeZdos`) within `22m` LOS with bow volleys (`bow_fire`, `28` pierce damage, `1.8s` cadence).
- **Autonomous Barricade Repair:** Every **`8.0s`**, scan all active `dr_barricade_piece` barricades; if any barricade is below `85% HP`, path to the lowest-HP barricade and channel a hammer repair restoring `+18%` HP (`swing_longsword` repair swing VFX) while holding off breaches.

---

## 5. Pure-C# Unit Test Suite & Static `Mono.Cecil` Audit Matrix

Every AI 2.0 pure-C# brain is verified deterministically via `dotnet test` with **zero Unity runtime dependencies**, paired with `Mono.Cecil 0.11.6` static verification across all 4 test assemblies.

### 5.1 `ValheimPropHunt.Tests` (`Ai20GuessWhoAndBotTests.cs`)

| Test Case | Verifies |
|---|---|
| `GuessWho_InspectTask_TriggersNearTaskBeacon` | Villagers arriving within `2.4m` of a task beacon enter `GuessWhoNpcAnimState.InspectTask` with deterministic seed and face the beacon. |
| `GuessWho_SocialCluster_PairsVillagersFacingCentroid` | Two to three idle villagers within `2.2m` form a `SocialChat` cluster, orient inward toward the centroid, and alternate emotes cleanly. |
| `GuessWho_SeekerReactiveGaze_AndStepAside` | Villager within `5.0m` updates `GazeYawDeg` toward Seeker; sprinting Seeker within `1.8m` causes perpendicular sidestep without exiting arena bounds. |
| `GuessWho_CadenceVariation_ProducesJogBurstsAndHops` | Over a 60s seeded simulation, villagers produce bounded `1.2–2.2s` `4.8 m/s` `JogBurst` intervals, mid-path redirects, and rare `Hop` states. |
| `GuessWho_NonOmniscientSeeker_FlagsSprintAnomalyNotGroundTruth` | Passing identical state for a strolling human Hider vs. a sprinting dummy yields suspicion `< 65` for the strolling Hider and `>= 65` for the sprinting suspect (proving zero ground-truth peeking). |
| `GuessWho_SeekerWrongHit_TriggersWhiffStaggerAndCrowdScatter` | Swinging at an innocent NPC applies `1.5s` stagger, resets NPC suspicion with `10s` immunity, and triggers crowd `Scatter`. |
| `PropHunt_VisionRange_ScalesByModeAndWeather` | `WispHunt` returns `5.5m`, `Blizzard`/`Midnight` returns `6.5m`, daylight returns `16.0m`. |
| `PropHunt_FreezeTag_BotPrioritizesThawingPetrifiedAlly` | Free AI Hider selects nearest petrified ally within safe radius and completes `2.0s` thaw at `<= 3.0m`. |
| `HookCheck_SkyArenaPathfindingAndVisEquipment_ResolveInValheim10` | `Mono.Cecil` verifies `Pathfinding.GetTilePos`, `Pathfinding.IsUnderTerrain`, `Pathfinding.PokeArea`, `Pathfinding.GetPath`, `VisEquipment.UpdateVisuals`, and `Animator.set_fireEvents`. |

### 5.2 `ValheimTTT.Tests` (`TttBotSuspicionAndNavTests.cs`)

| Test Case | Verifies |
|---|---|
| `Suspicion_ZeroRdm_InnocentNeverAttacksUnprovokedTraitor` | Even when `candidate.Role == Traitor`, an Innocent bot with `suspicion == 0` returns `IsHostile == false` (**Zero RDM invariant**). |
| `Suspicion_WitnessedViolence_CrossesHostileThresholdImmediately` | `WitnessedUnprovokedViolence (+100)` locks suspect hostile (`>= 80`) for observing Innocents/Detectives. |
| `Suspicion_ContrabandAndCorpseTamper_FlagHostile` | Holding `AssassinDagger`/`RunicC4`/`FlareGun`/`CorpseBag` (`+85`) or planting C4/burning corpse (`+95`) immediately crosses `>= 80`. |
| `Suspicion_DvergrTester_RedConfirmsHostile_GreenClearsInnocent` | `DvergrTesterRedFlash (+100)` locks hostile; `DvergrTesterGreenClear (-100)` clears target and protects against soft suspicion. |
| `Suspicion_DetectiveCallout_StacksWithMinorEvidence` | `DetectiveRadioCallout (+70)` alone stays below `80` (cautious watch) and crosses `>= 80` once paired with any additional evidence (`+15`). |
| `TraitorBot_CovertActionGate_RefusesWithNearbyWitness` | Traitor bot refuses to plant C4 or poison Banquet Mead when a non-Traitor has LOS within `16m`, and executes when witness count is `0`. |
| `BotOutfitCatalog_MatchesCorpsePrefabTablesDeterministically` | Same `botSteamId` always produces identical chest/legs/helmet/beard/hair/color indices for both living `TttBotAvatar` and `TttCorpsePrefab`. |
| `HookCheck_SkyArenaPathfindingAndVisEquipment_ResolveInValheim10` | `Mono.Cecil` Harmony + CIL + `0` unauthorized `zdo.Set(` audit passes. |

### 5.3 `ValheimFlood.Tests` (`RaftTargetSelectorAndCrewTests.cs`)

| Test Case | Verifies |
|---|---|
| `RaftTargetSelector_PrioritizesCutVertexBridgeOverLeafWall` | Given a 2-island raft connected by a single bridge piece whose removal sinks 4 pieces, `RaftTargetSelector` scores the cut-vertex bridge highest (`×4.0` cascade bonus). |
| `RaftTargetSelector_RanksHullFoundationAndTurretAboveStandardWall` | With equal connectivity, `IsHullFoundation` (`×2.5`) and `piece_turret` / `piece_shieldgenerator` (`×2.2`) outrank plain `wood_wall`. |
| `RaftTargetSelector_FocusFiresWoundedPieces` | Damaged piece (`< 65% HP`) receives `×1.8` multiplier and beats an identical full-HP twin. |
| `ComponentAnchor_RelocatesBotToHighestBuoyancyIslandAfterSplit` | Splitting a bot's raft into a `+9.0` island and a `+2.0` island anchors the bot onto the `+9.0` island (never mid-water centroid). |
| `DrakkarCrewTactics_HelmsmanMaintains65To85mBroadsideOrbit` | Simulated ship trajectories converge smoothly to `65–85m` range inside `260m` arena radius. |
| `DrakkarCrewTactics_GunnerFiresOnlyWithin35DegBroadsideArc` | Bearing `20°` with `reload == 0` fires; bearing `55°` holds fire and requests rudder turn. |
| `DrakkarCrewTactics_BosunRepairsBelow65HullOrDamagedMastWith15sCd` | Triggers `[P]` repair at `60%` hull or `MastStage == 1`, respects `15.0s` cooldown. |
| `HookCheck_VfBotSyncAndSkyPathfinding_AuditPasses` | `Mono.Cecil` verifies `VF_BotSync` prefix compliance, `Pathfinding` hooks, and zero `Queue<T>` usage. |

### 5.4 `ValheimDeathrun.Tests` (`LokiPredictorAndDerbyBrainTests.cs`)

| Test Case | Verifies |
|---|---|
| `LokiTrapPredictor_LeadsMovingRunnerByReactionPlusTelegraph` | Runner moving at `7.2 m/s` approaching a trap with `0.3s` reaction + `0.6s` telegraph triggers when `pos + vel * (0.3 + 0.6 * 0.85)` enters hazard bounds. |
| `LokiTrapPredictor_DetectsBaitDecelerationAndHolds` | Runner braking abruptly (`speedDrop >= 3.2 m/s`) before trap edge invokes the anti-bait hold instead of wasting the trigger. |
| `LokiTrapPredictor_SavesSingleUseTrapForRunnerCluster` | With `3` alive runners and a trailing pair `10m` behind leader, single-use trap delays for multi-kill cluster capture. |
| `DerbyBotBrain_EvadesActiveBombCrossBlastLanes` | Placing a bomb at `(5, 5)` with `blastRange = 3` marks row `5` and col `5` lethal on `float[11,11]` and steers bot diagonally off both lanes. |
| `DerbyBotBrain_AvoidsSelfTrappingWhenDroppingBomb` | Bot in a 1-exit dead-end tile refuses to drop a bomb that blocks its only escape lane. |
| `DerbyBotBrain_PrioritizesSafePowerupOverEmptyTile` | Safe tile containing `DerbyPowerupType.ExtraBomb` outscores adjacent empty safe tiles. |
| `DerbyBotBrain_ClutchTier2BasaltSave_TriggersOverVoidAt65PctRate` | Over 1,000 deterministic seeded trials knocked off-grid at Tier 2, clutch `[;]` `BombLava` save fires within `[60%, 70%]` rate and never fires at Tier `< 2`. |
| `HookCheck_DrBotSyncAndThreeMethodHoverable_AuditPasses` | `Mono.Cecil` verifies `DR_BotSync` prefix, `DeathrunBotAvatar` implements all 3 `Hoverable` methods (`GetHoverText`, `GetHoverName`, `GetHoverOffset`), `Pathfinding` patches, and zero `Queue<T>`. |

---

## 6. Execution & Verification Sequence

1. **Parallel Fan-Out (Strict Non-Overlapping Ownership):**
   - **Worker A (`valheim-prop-hunt/`):** `VikingVisualCloneFactory`, `SkyArenaPathfindingPatches`, `GuessWhoSimulation` v2 + `GuessWhoNpcController` + `PropHuntBotController` AI 2.0 + `Ai20GuessWhoAndBotTests.cs`.
   - **Worker B (`valheim-ttt/`):** `VikingVisualCloneFactory`, `TttBotOutfitCatalog`, `SkyArenaPathfindingPatches`, `TttBotSuspicionEngine` + `TttBotManager` AI 2.0 + `TttCorpsePrefab` parity + `TttBotSuspicionAndNavTests.cs`.
   - **Worker C (`valheim-flood/`):** `VikingVisualCloneFactory`, `SkyArenaPathfindingPatches`, `RaftTargetSelector`, `DrakkarCrewTactics`, `VF_BotSync` (`FloodEnums` + `FloodRpcBus`), `FloodBotController` + `DrakkarShipEngine` AI 2.0 + `RaftTargetSelectorAndCrewTests.cs`.
   - **Worker D (`valheim-deathrun/`):** `VikingVisualCloneFactory`, `SkyArenaPathfindingPatches`, `LokiTrapPredictor`, `DerbyBotBrain`, `DR_BotSync` (`DeathrunEnums` + `DeathrunRpcBus`), `TrapController` + `DeathrunBotController` AI 2.0 + `LokiPredictorAndDerbyBrainTests.cs`.
2. **Coordinator Verification Gate (Mandatory Before Release):**
   - Run `dotnet build -c Release` and `dotnet test` across all 4 mods (`valheim-prop-hunt`, `valheim-ttt`, `valheim-flood`, `valheim-deathrun`).
   - Run `python3 scripts/verify-coexistence.py` to confirm `30` unique hotkeys (`0` overlap), `VF_BotSync` / `DR_BotSync` prefix compliance, quadrant isolation, and mutex integrity.
   - Verify zero `AnimationEvent` log spam and live `VisEquipment` rendering on local client + dedicated server smoke launch.
