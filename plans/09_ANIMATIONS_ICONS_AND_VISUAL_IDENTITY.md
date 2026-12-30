# Phase-3 Track 2 Specification — Animations, Procedural SDF Icons & Cohesive 256×256 Visual Identity

> **Companion To:** [`plans/MASTER_ROADMAP_PHASE3.md`](./MASTER_ROADMAP_PHASE3.md)  
> **Target Runtime:** Valheim 1.0 (`net48`, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`)  
> **Scope:** All 5 suite mods (`ValheimPropHunt v1.7.0`, `ValheimTTT v3.6.0`, `ValheimFlood v1.2.0`, `ValheimDeathrun v1.2.0`, `ValheimPartyHub v1.1.0`) + root artwork pipeline (`scripts/generate-suite-icons.py`, `assets/icon-all-in-one.png`, `scripts/build-party-bundle.py`, `scripts/verify-coexistence.py`).  
> **Execution Contract:** Implementation-ready overnight autonomous specification. **Zero new `ConfigEntry<KeyCode>` hotkeys** (exact 31-hotkey matrix preserved), **zero `Time.timeScale` mutations**, **zero ZDO writes in `ValheimPartyHub`**, **zero unauthorized `zdo.Set(` in `ValheimTTT`**, and **zero GPU texture/sprite allocations under `GUIManager.IsHeadless()`**.

---

## 1. Verified Valheim 1.0 Animation & Emote Contract (`assembly_valheim.dll` CIL)

Every string hash, emote name, trigger, bool, and weapon-stance integer below has been statically verified against Valheim 1.0's `assembly_valheim.dll` (`Emote`, `Player.StartEmote`, `Attack.Start`, `CharacterAnimEvent`, `Player.UpdateMovement`, and `Player.m_animator` controller metadata). **Do not guess or invent Animator parameter strings** — Unity silently ignores unknown hashes, causing frozen arms, airborne-treadmill legs, or dead emotes.

### 1.1 Complete Verified 25-Entry Valheim 1.0 `Emotes` Table

Valheim 1.0 `Player.StartEmote(string emote, bool oneshot = true)` maps the short emote command name to `Animator` parameter `"emote_" + emote` (and stops active looping emotes via trigger `"emote_stop"`).

> [!CAUTION]
> **`"clap"` DOES NOT EXIST in Valheim 1.0!** Calling `localPlayer.StartEmote("clap", true)` or triggering `Animator.StringToHash("emote_clap")` is a silent no-op (currently a live bug at `valheim-party-hub/src/ValheimPartyHub/UI/VictoryPodiumController.cs:364`). **NEVER** emit `"clap"` or `"emote_clap"` anywhere in the suite.

| # | Command (`StartEmote`) | Animator Parameter | Type | `OneShot` | `FaceLookDirection` | Suite Usage |
|---:|---|---|---|---|---|---|
| 1 | `"wave"` | `"emote_wave"` | Trigger | `true` | `false` | TTT Hearth greet; PropHunt GuessWho ambient |
| 2 | `"sit"` | `"emote_sit"` | **Bool** | **`false`** | `false` | TTT Hearth bench; PropHunt GuessWho bench sit (toggle off via `SetBool(HashEmoteSit, false)` + `SetTrigger(HashEmoteStop)`) |
| 3 | `"challenge"` | `"emote_challenge"` | Trigger | `true` | `false` | Deathrun AI Loki taunt; Flood Drakkar deck taunt |
| 4 | `"cheer"` | `"emote_cheer"` | Trigger | `true` | `false` | PartyHub Podium Beat (1st/3rd); TTT Post winners |
| 5 | `"nonono"` | `"emote_nonono"` | Trigger | `true` | `false` | PropHunt GuessWho ambient denial |
| 6 | `"thumbsup"` | `"emote_thumbsup"` | Trigger | `true` | `false` | PartyHub Podium Beat 3 (3rd place); TTT Ally callout |
| 7 | `"point"` | `"emote_point"` | Trigger | `true` | **`true`** | TTT `[Z]` accuse / Traitor callout (faces accused target!) |
| 8 | `"blowkiss"` | `"emote_blowkiss"` | Trigger | `true` | `false` | PropHunt GuessWho tavern flourish |
| 9 | `"bow"` | `"emote_bow"` | Trigger | `true` | `false` | PartyHub Podium Beat 1 (4th+ place) |
| 10 | `"cower"` | `"emote_cower"` | Trigger | `true` | `false` | TTT bot corpse discovery reaction |
| 11 | `"cry"` | `"emote_cry"` | Trigger | `true` | `false` | Optional defeat reaction |
| 12 | `"despair"` | `"emote_despair"` | Trigger | `true` | `false` | Optional defeat / sunk raft reaction |
| 13 | `"flex"` | `"emote_flex"` | Trigger | `true` | `false` | PartyHub Podium Beat 1 (2nd place); TTT Post winners |
| 14 | `"comehere"` | `"emote_comehere"` | Trigger | `true` | `false` | TTT `[Z]` "To Tester" / PropHunt GuessWho tavern gesture |
| 15 | `"headbang"` | `"emote_headbang"` | Trigger | `true` | `false` | PartyHub Podium Beat 3 (2nd place); GuessWho tavern |
| 16 | `"kneel"` | `"emote_kneel"` | Trigger | `true` | `false` | Optional solemn gesture |
| 17 | `"laugh"` | `"emote_laugh"` | Trigger | `true` | `false` | Deathrun Loki killcam laugh; TTT Post winners; GuessWho tavern |
| 18 | `"roar"` | `"emote_roar"` | Trigger | `true` | `false` | PartyHub Podium Beat 1 (1st place); Flood `RagnarokArmada` wave horn |
| 19 | `"shrug"` | `"emote_shrug"` | Trigger | `true` | `false` | PropHunt GuessWho idle curiosity |
| 20 | `"dance"` | `"emote_dance"` | Trigger | `true` | `false` | PartyHub Podium Beat 3 (1st) / Beat 2 (3rd); TTT Post winners |
| 21 | `"relax"` | `"emote_relax"` | Trigger | `true` | `false` | PropHunt GuessWho hearth relaxation |
| 22 | `"toast"` | `"emote_toast"` | Trigger | `true` | `false` | PartyHub Podium Beat 2 (2nd/4th+); TTT Hearth toast; GuessWho tavern |
| 23 | `"rest"` | `"emote_rest"` | Trigger | `true` | `false` | PropHunt GuessWho hearth rest |
| 24 | `"vibe"` | `"emote_vibe"` | Trigger | `true` | `false` | PartyHub Podium Beat 3 (4th+); GuessWho tavern |
| 25 | `"loveyou"` | `"emote_loveyou"` | Trigger | `true` | `false` | PropHunt GuessWho friendly gesture |

**Emote Stop & Loop Rules:**
- Every looping emote (`"sit"`, `"rest"`, `"relax"`, `"kneel"`, `"dance"`, `"headbang"`, `"vibe"`, `"despair"`, `"cry"`, `"cower"`) on a real `Player` is cancelled by movement or `StartEmote` override; on stripped zero-ZDO `VikingVisualCloneFactory` bots, **always** clear `HashEmoteSit` (`SetBool(HashEmoteSit, false)`) and fire `SetTrigger(HashEmoteStop)` (`"emote_stop"`) before transitioning back to locomotion.
- When calling `Player.StartEmote(string emote, bool oneshot)` on a real `Player`: pass `oneshot: false` for `"sit"` and `oneshot: true` for all other 24 entries (or pass `oneshot: false` for sustained beats in Podium choreography that must persist until the next beat overrides them).

### 1.2 Exact `Attack.Start` Chain-Suffix Rule vs Single-Shot Triggers

In `assembly_valheim.dll`, `Attack.Start` appends the zero-based combo index (`0`, `1`, `2`, ...) to `m_attackAnimation` whenever `m_attackChainLevels > 1`. Consequently, **the bare un-indexed string does NOT exist as a trigger in Valheim's `Player` AnimatorController** for multi-hit chain attacks!

| Category | Animator Trigger Name(s) | Notes / Common Trap |
|---|---|---|
| **Chain-Indexed Attacks (`m_attackChainLevels > 1`)** | `"swing_longsword0"`, `"swing_longsword1"`, `"swing_longsword2"` | **TRAP:** Bare `"swing_longsword"` does NOT exist! Always use `"swing_longsword0"` (or cycle `0..2`). |
| | `"swing_axe0"`, `"swing_axe1"`, `"swing_axe2"` | 1H axes (`AxeBronze`, `AxeIron`, `TTT_Crowbar`). |
| | `"knife_stab0"`, `"knife_stab1"`, `"knife_stab2"` | **TRAP:** Bare `"knife_stab"` does NOT exist! Always use `"knife_stab0"` (or cycle `0..2`). |
| | `"unarmed_attack0"`, `"unarmed_attack1"` | Unarmed punches / brawling. |
| | `"atgeir_attack0"`, `"atgeir_attack1"`, `"atgeir_attack2"` | Polearms / Atgeirs. |
| | `"battleaxe_attack0"`, `"battleaxe_attack1"`, `"battleaxe_attack2"` | Two-handed battleaxes (`Battleaxe`, `TTT_Battleaxe`). |
| | `"dual_knives0"`, `"dual_knives1"`, `"dual_knives2"`, `"dual_knives3"` | `KnifeSkollAndHati` / `TTT_AssassinDagger` / `TTT_MurderKnife`. |
| **Single-Shot Triggers (`m_attackChainLevels <= 1` or Action)** | `"swing_hammer"` | Build hammer, plank repair, workbench crafting, `WardStone` placement. |
| | `"swing_sledge"` | Heavy 2H sledge slam (`SledgeStagbreaker`, `SledgeIron`). |
| | `"bow_fire"` | Bow release (`BowHuntsman`, `BowDraugrFang`, `TTT_SilencedBow`). |
| | `"crossbow_fire"` | Crossbow bolt release (`CrossbowArbalest`, all TTT crossbows). |
| | `"throw_bomb"` | **TRAP:** Bare `"throw"` does NOT exist! Use `"throw_bomb"` for `BombOoze`, `BombBile`, `TarFlask`, `BasaltBomb`, Derby bombs. |
| | `"spear_poke"` | Melee spear thrust (`SpearCarapace`, `TTT_SkirmishSpear`). |
| | `"spear_throw"` | Thrown spear / harpoon (`SpearChitin`, `TTT_Harpoon`, `TTT_ThrowingKnives`). |
| | `"staff_fireball"` | Ashlands / Mistlands staff cast. |
| | `"interact"` | Lever pull (`LokiTrapLever`), C4 plant/defuse, `PoisonedMead` lacing, chest/switch interaction. |
| | `"eat"` | Mead drinking (`PoisonedMead`), horn blowing (`OdinRavenHorn`, `RagnarokArmada` wave horn). |
| | `"gpower"` | Forsaken power activation (`PocketPortal` vortex open, Valkyrie Extraction ascension gesture). |
| | `"stagger"` | Hit stun / drowning flail on dunked Flood players & bots. |
| | `"dodge"` | Dodge roll. |
| | `"jump"` | Jump takeoff trigger. |

### 1.3 Case-Sensitive `Animator` Parameters & Upper-Body Weapon Stance (`"statei"` / `"statef"`)

Unity `Animator.StringToHash` is **strictly case-sensitive**. Every Valheim 1.0 `Player` locomotion/posture parameter below uses exact camelCase or snake_case:

| Parameter Name | Type | Verified Meaning & Usage |
|---|---|---|
| `"forward_speed"` | `Float` | Forward velocity in m/s (`-6f..8f`). |
| `"sideway_speed"` | `Float` | Strafe velocity in m/s (`-6f..6f`). |
| `"turn_speed"` | `Float` | Angular yaw velocity in rad/s (`-4f..4f`). |
| `"onGround"` | `Bool` | **CRITICAL:** Capital `G`! Previously misspelled `"onground"` in all 4 `VikingVisualCloneFactory.cs` files, causing bots to play falling/airborne leg loops on flat ground! |
| `"inWater"` | `Bool` | True when wading/swimming in Flood water or deep ocean. |
| `"crouching"` | `Bool` | True when crouched (`[P]` Flood plank repair, TTT C4 plant/defuse, `PoisonedMead` lacing, stealth). |
| `"grappling"` | `Bool` | True while suspended on Valheim 1.0 yardarm / Deathrun grapple rope (`Flood` boarding, `Deathrun` AI Runner grapple). |
| `"repell"` | `Bool` | True while rappelling/descending on rope (note Valheim's exact spelling `"repell"` with double `l`). |
| `"emote_sit"` | `Bool` | Looping seated posture bool (must be reset to `false` + `"emote_stop"` trigger when standing up). |
| `"attach_chair"` | `Bool` | Attached to bench/chair seat (`GuessWho` bench idle). |
| `"statei"` | `Int` | Upper-body equipped-weapon stance integer (`Humanoid.SetupAnimationState`). |
| `"statef"` | `Float` | Smoothed float mirror of `"statei"` used by Valheim's upper-body blend tree (`Mathf.Lerp(current, statei, dt * 10f)`). |

**Verified `"statei"` / `"statef"` Weapon Stance Table:**

| `statei` | Stance | Matching Valheim Prefabs / Suite Loadouts |
|---:|---|---|
| `0` | Unarmed / Empty | Unarmed villagers (`GuessWho`), empty hands |
| `1` | One-Handed (`1H`) | Swords, 1H Axes (`AxeBronze`, `TTT_Crowbar`), Maces, `Hammer`, `Tankard`, `Wishbone`, `Demister`, `SpearCarapace` |
| `2` | Two-Handed Club / Battleaxe (`2HClub`) | `Battleaxe`, `SledgeStagbreaker`, `SledgeIron`, `TTT_Battleaxe` |
| `3` | Bow (`Bow`) | `Bow`, `BowFineWood`, `BowHuntsman`, `BowDraugrFang`, `TTT_HuntsmanBow`, `TTT_SilencedBow` |
| `7` | Atgeir / Polearm (`Atgeir`) | `AtgeirBronze`, `AtgeirIron`, `AtgeirBlackmetal`, PropHunt `SweeperPolearm` |
| `10` | Crossbow (`Crossbow`) | `CrossbowArbalest`, `CrossbowRipper`, all 9 `TTT_*` crossbows |
| `11` | Knives (`Knives`) | `KnifeCopper`, `KnifeSilver`, `KnifeSkollAndHati`, `TTT_AssassinDagger`, `TTT_MurderKnife` |
| `12` | Staves (`Staves`) | `StaffFireball`, `StaffIceShards`, `StaffShield`, `StaffSkeleton` |

> [!IMPORTANT]
> **Weapon Stance Helper Rule:** Whenever `VisEquipment.SetRightItem(hash, variant)` changes on any `VikingVisualCloneFactory` bot across all 4 mods, immediately compute `int stance = ResolveWeaponStance(prefabName)` and drive **both** `Animator.SetInteger(HashStateI, stance)` and `Animator.SetFloat(HashStateF, stance)` (or damp `statef` toward `statei` each tick). Without `"statei"`/`"statef"`, bots hold crossbows, bows, knives, and battleaxes in the unarmed idle pose!

---

## 2. Cross-Suite AI 2.0 `VikingVisualCloneFactory` & Mythic Puppet Bugfixes

All 4 gamemode mods share the same zero-ZDO skinned-Viking architecture (`VikingVisualCloneFactory.cs`), and all 4 inherited identical Valheim 1.0 Animator hash bugs during Phase 2. Fix all 4 mods in lockstep during their respective Phase-3 milestones (`M1`..`M4`), plus the stripped-puppet `fireEvents` fix in `ValheimDeathrun`.

### 2.1 File-Level Patch Matrix (All 4 `VikingVisualCloneFactory.cs` Files)

| Mod & File | Current Bug(s) Found | Exact Required Fix |
|---|---|---|
| **ValheimPropHunt** `valheim-prop-hunt/src/ValheimPropHunt/Disguise/VikingVisualCloneFactory.cs` | `"onground"` (lowercase `g`), missing `"swing_longsword0"`, `"swing_hammer"`, `"bow_fire"`, `"crossbow_fire"`, `"throw_bomb"`, missing `"statei"`/`"statef"`, missing expanded GuessWho emote hashes (`"emote_rest"`, `"emote_relax"`, `"emote_toast"`, `"emote_laugh"`, `"emote_shrug"`, `"emote_headbang"`, `"emote_vibe"`, `"emote_comehere"`, `"emote_nonono"`). | Replace `"onground"` -> `"onGround"`; add `HashSwingLongsword0` (`"swing_longsword0"`), `HashSwingHammer` (`"swing_hammer"`), `HashBowFire` (`"bow_fire"`), `HashCrossbowFire` (`"crossbow_fire"`), `HashThrowBomb` (`"throw_bomb"`), `HashKnifeStab0` (`"knife_stab0"`), `HashStateI` (`"statei"`), `HashStateF` (`"statef"`), `HashAttachChair` (`"attach_chair"`); drive `"statei"`/`"statef"` on `SetRightItem` and every `ApplyPose`; expand `EmoteHashCache` with all 25 verified emotes. |
| **ValheimTTT** `valheim-ttt/src/ValheimTTT/Server/VikingVisualCloneFactory.cs` | Line 87: `HashOnGround = Animator.StringToHash("onground")`; Line 88: `HashSwingLongsword = Animator.StringToHash("swing_longsword")`; missing `"knife_stab0"`, `"throw_bomb"`, `"swing_hammer"`, `"crossbow_fire"`, `"statei"`, `"statef"`; `EmoteHashCache` only has 4 emotes (`wave`, `point`, `cheer`, `sit`). | Replace `"onground"` -> `"onGround"`; replace `"swing_longsword"` -> `"swing_longsword0"` (plus cycle `0..2` helper `TriggerMeleeAttack`); add `"knife_stab0"`, `"dual_knives0"`, `"battleaxe_attack0"`, `"spear_poke"`, `"spear_throw"`, `"swing_hammer"`, `"bow_fire"`, `"crossbow_fire"`, `"throw_bomb"`, `"interact"`, `"eat"`, `"gpower"`, `"crouching"`, `"statei"`, `"statef"`; expand `EmoteHashCache` to all 25 verified Valheim 1.0 emotes (specifically adding `"toast"`, `"cower"`, `"dance"`, `"flex"`, `"laugh"`, `"thumbsup"`, `"comehere"`). |
| **ValheimFlood** `valheim-flood/src/ValheimFlood/Visuals/VikingVisualCloneFactory.cs` | Line 21: `HashOnGround = Animator.StringToHash("onground")`; Line 24: `HashSwingLongsword = Animator.StringToHash("swing_longsword")`; Line 25: `HashThrow = Animator.StringToHash("throw")`; missing `"swing_hammer"`, `"crossbow_fire"`, `"knife_stab0"`, `"crouching"`, `"grappling"`, `"stagger"`, `"eat"`, `"emote_roar"`, `"statei"`, `"statef"`. | Replace `"onground"` -> `"onGround"`; replace `"swing_longsword"` -> `"swing_longsword0"`; replace `"throw"` -> `"throw_bomb"`; add `"swing_hammer"`, `"bow_fire"`, `"crossbow_fire"`, `"knife_stab0"`, `"crouching"`, `"grappling"`, `"stagger"`, `"eat"`, `"emote_roar"`, `"statei"`, `"statef"`; update `ApplyPose` to set `crouching` + `"swing_hammer"` during repair, `"stagger"` when dunked, `"grappling"` during boarding, and `"statei"`/`"statef"` on `SetEquipment` / `ApplyPose`. |
| **ValheimDeathrun** `valheim-deathrun/src/ValheimDeathrun/Visuals/VikingVisualCloneFactory.cs` | Line 30: `HashOnGround = Animator.StringToHash("onground")`; Line 34: `HashSwingLongsword = Animator.StringToHash("swing_longsword")`; Line 35: `HashKnifeStab = Animator.StringToHash("knife_stab")`; Line 36: `HashThrow = Animator.StringToHash("throw")`; missing `"swing_hammer"`, `"crossbow_fire"`, `"grappling"`, `"interact"`, `"gpower"`, `"jump"`, `"statei"`, `"statef"`. | Replace `"onground"` -> `"onGround"`; replace `"swing_longsword"` -> `"swing_longsword0"`; replace `"knife_stab"` -> `"knife_stab0"`; replace `"throw"` -> `"throw_bomb"`; add `"swing_hammer"`, `"bow_fire"`, `"crossbow_fire"`, `"grappling"`, `"interact"`, `"gpower"`, `"jump"`, `"statei"`, `"statef"`; update `ApplyPose` to drive `"grappling"` bool when `ActionFlagGrappling` is set, `"jump"` trigger on rising edge of `ActionFlagJumping`, `"swing_hammer"` during `ActionFlagRepairing`, `"throw_bomb"` on `ActionFlagBombThrow`, and `"statei"`/`"statef"` whenever weapon changes. |

### 2.2 Canonical Weapon-Stance & Trigger Resolution Contract

Every `VikingVisualCloneFactory` must implement the same deterministic pure-helper logic (zero allocations per frame, cached `HashSet<int> ValidAnimatorParams` guard on every `Animator.Set*` call):

```csharp
internal static int ResolveWeaponStance(string prefabName)
{
    if (string.IsNullOrEmpty(prefabName)) return 0;
    if (prefabName.IndexOf("Crossbow", StringComparison.OrdinalIgnoreCase) >= 0) return 10;
    if (prefabName.IndexOf("Bow", StringComparison.OrdinalIgnoreCase) >= 0) return 3;
    if (prefabName.IndexOf("Knife", StringComparison.OrdinalIgnoreCase) >= 0) return 11;
    if (prefabName.IndexOf("Atgeir", StringComparison.OrdinalIgnoreCase) >= 0) return 7;
    if (prefabName.IndexOf("Battleaxe", StringComparison.OrdinalIgnoreCase) >= 0 ||
        prefabName.IndexOf("Sledge", StringComparison.OrdinalIgnoreCase) >= 0) return 2;
    if (prefabName.IndexOf("Staff", StringComparison.OrdinalIgnoreCase) >= 0) return 12;
    return 1; // 1H sword, axe, mace, hammer, spear, tankard, gadget
}
```

**Weapon-Matched Attack Trigger Selection:**
- `stance == 10` -> `HashCrossbowFire` (`"crossbow_fire"`)
- `stance == 3` -> `HashBowFire` (`"bow_fire"`)
- `stance == 11` -> `HashKnifeStab0` (`"knife_stab0"`) (or `HashDualKnives0` if `KnifeSkollAndHati`)
- `stance == 7` -> `HashAtgeirAttack0` (`"atgeir_attack0"`)
- `stance == 2` -> `HashBattleaxeAttack0` (`"battleaxe_attack0"`) or `HashSwingSledge` (`"swing_sledge"`)
- `stance == 12` -> `HashStaffFireball` (`"staff_fireball"`)
- `Hammer` / Repair -> `HashSwingHammer` (`"swing_hammer"`)
- Throwable Bomb / Flask / Basalt -> `HashThrowBomb` (`"throw_bomb"`)
- Default 1H -> `HashSwingLongsword0` (`"swing_longsword0"`) (or `HashSpearPoke` for spears)

### 2.3 `ValheimDeathrun` Stripped Mythic Puppet `fireEvents = false` Fix

**File:** `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMythicTwistsController.cs` — method `SpawnStrippedMythicVisual(string prefabName, Vector3 worldPos, Quaternion rot)` (currently lines ~897–927).

**Bug:** `StripSingletonAndNetworkComponents(clone)` strips `Valkyrie`, `Raven`, `ZSyncAnimation`, `ZSyncTransform`, `ZNetView`, `Rigidbody`, and `Collider`, then calls `clone.SetActive(true)` **without disabling `animator.fireEvents` on child `Animator` components**. When `Valkyrie`, `Hugin`, or `Munin` animation clips hit embedded `AnimationEvent` callbacks (`OnFootStep`, `WingFlap`, etc.), Unity logs `AnimationEvent has no receiver!` errors every wingbeat.

**Required Fix:** Inside `SpawnStrippedMythicVisual`, **after** `StripSingletonAndNetworkComponents(clone)` and **strictly BEFORE** `clone.SetActive(true)`, iterate all `Animator` components in children (including inactive):

```csharp
Animator[] animators = clone.GetComponentsInChildren<Animator>(true);
for (int i = 0; i < animators.Length; i++)
{
    if (animators[i] != null)
    {
        animators[i].fireEvents = false;
        animators[i].applyRootMotion = false;
        animators[i].cullingMode = AnimatorCullingMode.CullUpdateTransforms;
    }
}
```

Apply the same `fireEvents = false` pre-activation guarantee to `ValheimTTT`'s zero-ZDO swooping `Hugin` puppet (Section 3.1).

---

## 3. Mod-by-Mod Signature Animations

All client VFX/animation controllers MUST check `if (GUIManager.IsHeadless()) return;`, use `ZNetView.m_forceDisableInit = true` in `try/finally` under an inactive staging holder when cloning any Valheim prefab, strip `ZNetView`/`ZSyncTransform`/`ZSyncAnimation`/`Rigidbody`/`Collider`, and set `animator.fireEvents = false` before `SetActive(true)`.

### 3.1 `ValheimTTT v3.6.0` — Distinct Gadget Triggers, World VFX & Synced Bot Emotes

**Target Files:**
- `valheim-ttt/src/ValheimTTT/Combat/ShopTransactionService.cs` (`TttRunicC4Behaviour`, gadget activation paths, `TttArsenalRuntime.PlayGadgetCueAt`)
- `valheim-ttt/src/ValheimTTT/Combat/TttValheimTwistsRuntime.cs` (`BifrostPocketPortalVisual`, `OdinRavenHorn` swooping `Hugin`, `TarFlask` arc, `WardStone` bobbing rune, `FramingVial` shimmer)
- `valheim-ttt/src/ValheimTTT/Server/TttBotManager.cs` & `valheim-ttt/src/ValheimTTT/Server/TttBotSuspicionEngine.cs` (`TTT_BotSync` `EmoteCode` emission)
- `valheim-ttt/src/ValheimTTT/Server/VikingVisualCloneFactory.cs` (emote playback + weapon stance + attack triggers)
- `valheim-ttt/src/ValheimTTT/Network/UnicastRpcBus.cs` (read/write `1-byte EmoteCode` in `TTT_BotSync`, backward-safe bounds check)

#### A. Distinct Gadget Trigger & World-Visual Matrix

Trigger animations on the acting `Player` via `player.m_zanim?.SetTrigger(...)` (which natively replicates via Valheim's `ZSyncAnimation` without adding custom ZDO keys!) and mirror locally on client-side zero-ZDO VFX:

| Gadget / Item | Player `ZSyncAnimation` / Posture | Zero-ZDO Client World VFX |
|---|---|---|
| **`TTT_TarFlask`** (`TarFlask`) | `m_zanim.SetTrigger("throw_bomb")` | Spawn `0.25s` arcing zero-ZDO dark-amber flask primitive (`Sphere` + neck `Cylinder`, `HideFlags.HideAndDontSave`) along quadratic Bezier from hand (`pos + Vector3.up * 1.4f`) to landing impact point, then burst dark tar splash particles (`vfx_tar_hit` stripped or procedural dark droplets). |
| **`TTT_PocketPortal`** (`PocketPortal`) | `m_zanim.SetTrigger("gpower")` | Attach `BifrostPocketPortalVisual` (`MonoBehaviour`) to each deployed Pocket Portal anchor: dual counter-rotating glowing cyan/gold torus/ring quads (`+95°/s` outer, `-140°/s` inner), sinusoidal scale pulse (`1.0 ± 0.08` at `3.2 Hz`), point `Light` (`range = 4.5f`), and `0.6s` shrinking implode + flash on expiry/destruction. |
| **`TTT_OdinRavenHorn`** (`OdinRavenHorn`) | `m_zanim.SetTrigger("eat")` | Fire `TttArsenalRuntime.PlayGadgetCueAt(pos, GadgetCueKind.Horn)` AND spawn a zero-ZDO stripped `Hugin` visual clone (`animator.fireEvents = false`, `Raven` + `ZNetView` stripped before `SetActive(true)`) that triggers `"flyin"` (if present in `Animator` params) and swoops upward in a `2.2s` spiral arc over the caller's shoulder before despawning. |
| **`TTT_PoisonedMead`** (`PoisonedMead`) | Lacing tankard: `player.SetCrouch(true)` (brief `0.65s` guard) + `m_zanim.SetTrigger("interact")`. Victim drinking: `m_zanim.SetTrigger("eat")`. | Subtle green-violet venom mist puff (`0.4s`, `0.35m` radius, visible only to the Traitor placer within `4m` on lacing; brief green stagger glint on victim when 8s alibi timer detonates). |
| **`TTT_FramingVial`** (`FramingVial`) | `m_zanim.SetTrigger("knife_stab0")` | `0.75s` swirling crimson-violet DNA shimmer ring rising around the tampered corpse (`LineRenderer` or billboard ring quad, zero ZDO). |
| **`TTT_WardStone`** (`WardStone`) | `m_zanim.SetTrigger("swing_hammer")` | Floating cyan rune octahedron/diamond mesh bobbing `±0.14m` at `2.0 Hz` and rotating `55°/s` above the ward stone; pulses bright amber-red (`1.4×` scale, `0.45s`) on proximity violence/tamper chime. |
| **`TttRunicC4Behaviour`** (`RunicC4`) | Planter & Defuser: `player.SetCrouch(true)` + `m_zanim.SetTrigger("interact")`. | **Accelerating fuse sparks:** emit procedural amber/red spark bursts above C4 casing whose interval scales smoothly with remaining fuse fraction `f = remaining / total` from `1.20s` (`f = 1.0`) down to `0.12s` (`f <= 0.15`), with matching emissive LED flash. **Wire-cut sparks:** safe defusal emits crisp **cyan-blue** spark shower (`#38D8FF`, `0.6s`); wrong-wire cut emits violent **crimson-red** arc flash (`#FF2B2B`, `0.35s`) immediately preceding detonation. |

#### B. Synced AI 2.0 Bot Emotes via `1-Byte EmoteCode` in `TTT_BotSync`

Extend each bot record inside the existing `TTT_BotSync` (`ZPackage`) packet by **1 byte** (`byte emoteCode`, `0` = none) — **zero new RPC channels** and **zero ZDO keys**:

| `EmoteCode` | Emote Name | Trigger Condition in `TttBotManager` / `TttBotSuspicionEngine` |
|---:|---|---|
| `0` | *(none)* | Default locomotion / combat |
| `1` | `"emote_point"` | Bot issues `[Z]` Traitor accusation or spots murderer (`FaceLookDirection` aligned toward target bot/player yaw!) |
| `2` | `"emote_wave"` | Bot greets another Viking during `Prep` or in Hearth social area |
| `3` | `"emote_toast"` | Bot celebrates at Hearth / tavern table during `Prep` |
| `4` | `"emote_sit"` | Bot rests at Hearth bench during `Prep` (bool emote; auto-cleared on `Active` start or movement) |
| `5` | `"emote_cower"` | Innocent bot discovers an unconfirmed corpse within `6m` (`1.6s` reaction cooldown) |
| `6` | `"emote_cheer"` | Winning-team bot during `RoundPhase.Post` |
| `7` | `"emote_dance"` | Winning-team bot during `RoundPhase.Post` (seeded per-bot hash variety) |
| `8` | `"emote_flex"` | Winning-team bot during `RoundPhase.Post` |
| `9` | `"emote_laugh"` | Winning-team Traitor/Jackal bot during `RoundPhase.Post` |

- **Wire Compatibility:** Writer appends `pkg.Write(bot.EmoteCode)` right after existing per-bot fields; reader checks `pkg.GetPos() < pkg.Size()` (or reads strictly per protocol version) and passes `emoteCode` to `VikingVisualCloneFactory.ApplyBotEmote(visual, emoteCode)` with edge detection so one-shot triggers fire once per `emoteCode` change (with `2.0s` re-trigger debounce) and `EmoteCode == 4` toggles `HashEmoteSit` cleanly.

---

### 3.2 `ValheimPropHunt v1.7.0` — `GuessWho` Villager Life, 360° Squash-Stretch Taunt & Mirage Ghost Trail

**Target Files:**
- `valheim-prop-hunt/src/ValheimPropHunt/Match/GuessWhoSimulation.cs` & `valheim-prop-hunt/src/ValheimPropHunt/Match/GuessWhoNpcController.cs`
- `valheim-prop-hunt/src/ValheimPropHunt/Disguise/VikingVisualCloneFactory.cs`
- `valheim-prop-hunt/src/ValheimPropHunt/Disguise/DisguiseVisualController.cs` & `valheim-prop-hunt/src/ValheimPropHunt/Disguise/HiderAbilityController.cs`
- `valheim-prop-hunt/src/ValheimPropHunt/Match/MatchStateMachine.cs` (broadcast taunt visual trigger & Mirage Swap echo positions)

#### A. `GuessWho` Ambient Villager Life + Hider Mimic Parity

Expand `GuessWhoNpcActivity` (pure C# in `GuessWhoSimulation.cs`) and `GuessWhoNpcController.cs` so ambient NPCs look alive and Hiders in `GuessWho` mode can trigger identical idle actions (without adding new hotkeys — reuse existing `[T]` Taunt / contextual bench/hearth/workbench `[E]` or automatic idle mimic when stationary near a POI):

1. **Bench Sitting:** When an NPC's `PointOfInterest` is a bench (`piece_bench01`, `wood_bench`, `sittable`), snap facing perpendicular to the bench seat, set `Animator.SetBool(HashEmoteSit, true)` (and `HashAttachChair` if present), hold for `6–14s`, then clear `HashEmoteSit = false` + `SetTrigger(HashEmoteStop)` before walking away.
2. **Workbench Hammering:** When an NPC stops at a `piece_workbench`, `forge`, or `piece_stonecutter`, temporarily equip `"Hammer"` via `VisEquipment.SetRightItem`, drive `statei = 1`, trigger `"swing_hammer"` every `1.35s`, and spawn zero-ZDO stripped `"vfx_SawDust"` burst at the workbench surface (`0.4m` forward, `0.9m` up, auto-destroyed after `1.5s`). Unequip `"Hammer"` (`SetRightItem(0, 0)`, `statei = 0`) when leaving the station.
3. **Expanded Tavern Emotes:** Near tavern tables, barrels, or other villagers, randomly sample from the verified tavern emote pool: `"emote_toast"`, `"emote_laugh"`, `"emote_wave"`, `"emote_shrug"`, `"emote_comehere"`, `"emote_nonono"`, `"emote_headbang"`, `"emote_vibe"`, `"emote_blowkiss"`, `"emote_loveyou"`.
4. **Hearth Rest & Relax:** Within `4.5m` of a `hearth`, `fire_pit`, or `bonfire`, alternate between `"emote_rest"` and `"emote_relax"` facing the fire.
5. **Hider Mimic Parity:** When a human Hider in `GuessWho` mode presses `[T]` (or remains stationary within `2.5m` of a bench/workbench/hearth during `ActiveHunt`), allow their villager avatar to perform the matching local `Player.StartEmote` (`"sit"` / `"rest"` / `"relax"` / tavern emote) or `"swing_hammer"` + zero-ZDO `"vfx_SawDust"`, keeping Hiders visually indistinguishable from NPCs.

#### B. Network-Synced 360° Pirouette + Volume-Preserving Squash-and-Stretch Prop Taunt

Whenever a disguised Hider triggers a manual or auto taunt (`[T]`, `PH_Taunt`), play a crisp `0.65s` physical prop animation on **every client** (synced through the existing taunt RPC — zero new RPC channels):

- **Works While `[F]` Position-Locked:** Apply the animation strictly to the **child prop visual wrapper (`DisguiseVisualController`'s `_propVisualRoot` local transform)**, NEVER mutating the locked player root world coordinates!
- **Exact Math (`t ∈ [0, 1]` over `0.65s`):**
  - **Vertical Hop:** `hopY = Mathf.Sin(t * Mathf.PI) * Mathf.Clamp(propHeight * 0.35f, 0.18f, 0.55f)`
  - **360° Pirouette:** `spinYaw = SmoothStep(0f, 360f, t)` applied cleanly as an additive `Quaternion.Euler(0f, spinYaw, 0f)` around local `Y`.
  - **Volume-Preserving Squash-and-Stretch:**
    - `0.00 <= t < 0.15` (anticipation squash): `sy = Lerp(1.0f, 0.78f, t / 0.15f)`
    - `0.15 <= t < 0.55` (apex stretch): `sy = Lerp(0.78f, 1.24f, (t - 0.15f) / 0.40f)`
    - `0.55 <= t < 0.85` (landing squash): `sy = Lerp(1.24f, 0.84f, (t - 0.55f) / 0.30f)`
    - `0.85 <= t <= 1.00` (elastic settle): `sy = Lerp(0.84f, 1.0f, (t - 0.85f) / 0.15f)`
    - Preserve exact 3D volume: `sxz = 1f / Mathf.Sqrt(Mathf.Max(0.25f, sy))`, `scale = new Vector3(baseScale.x * sxz, baseScale.y * sy, baseScale.z * sxz)`.
- **Clean Restore Guarantee:** Cache `(baseLocalPos, baseLocalRot, baseLocalScale)` at taunt start; on completion (`t >= 1f`), on re-disguise, on lock toggle, or on undisguise/round reset, restore exact `(baseLocalPos, baseLocalRot, baseLocalScale)` with zero drift.

#### C. `[Alt+X]` Mirage Swap — 3-Echo Translucent Bifrost Ghost Afterimage & Elastic Arrival Pop

When a Hider activates `[Alt+X]` Mirage Swap (swapping position with their active decoy), play a `0.45s` client-side zero-ZDO visual sequence on all clients (triggered from the existing Mirage Swap sync event):

1. **3-Echo Ghost Afterimage Trail:** Spawn **3 static zero-ZDO prop mesh echoes** at `25%`, `55%`, and `85%` along the linear segment from `originPos` to `destinationPos` (staggered by `0.04s` each). Clone only `MeshFilter` + `MeshRenderer` meshes (zero colliders/ZNetViews) using a cached translucent cyan-gold additive/fade Bifrost material (`#4CE8FF` -> `#FFD55A`, alpha `0.55 -> 0.0` over `0.45s`, `HideFlags.HideAndDontSave`), destroying all 3 GameObjects cleanly at `0.45s` (and immediately on round cleanup).
2. **Elastic Arrival Pop:** At the destination, drive the arrived prop's child visual scale from `0.62 -> 1.18 -> 1.0` over `0.28s` using `EaseOutBack(t, overshoot: 1.70158f)` and burst a small Bifrost sparkle ring.

---

### 3.3 `ValheimFlood v1.2.0` — Plank Repair Kneel, Raft-Sink Flail, Drakkar Catapult Recoil & Armada Boarding

**Target Files:**
- `valheim-flood/src/ValheimFlood/Combat/FloodBuildAndShopService.cs` (`[P]` Plank Repair posture & swing)
- `valheim-flood/src/ValheimFlood/Combat/DrakkarShipEngine.cs` (`Catapult.RPC_Shoot` postfix recoil + hull heel roll + Yardarm grapple animation)
- `valheim-flood/src/ValheimFlood/Arena/DynamicWaterController.cs` & `valheim-flood/src/ValheimFlood/Match/FloodStateMachine.cs` (raft-sink shudder + dunked `"stagger"` flail + `RagnarokArmada` wave horn)
- `valheim-flood/src/ValheimFlood/Match/FloodBotController.cs` & `valheim-flood/src/ValheimFlood/Visuals/VikingVisualCloneFactory.cs`

#### A. `[P]` Plank Repair Kneeling & Hammer Swings (Human + AI Bosun)

- **Human Player:** When `[P]` Plank Repair (`FloodUtilityKind.PlankRepair`) activates on a damaged raft piece or Drakkar hull/mast/rudder:
  1. Engage crouch briefly (`player.SetCrouch(true)` for `0.90s`, auto-released on movement or timer end) and trigger `player.m_zanim?.SetTrigger("swing_hammer")` twice (`t = 0.0s` and `t = 0.45s`).
  2. Spawn zero-ZDO wood-chip repair burst (`"vfx_SawDust"` stripped) + golden repair spark at the target piece center.
- **AI Bosun / Repair Bot:** In `VikingVisualCloneFactory.VikingVisualProxy.ApplyPose`, when `repairing == true`:
  1. Set `Animator.SetBool(HashCrouching, true)` and `Animator.SetInteger(HashStateI, 1)` (equip `"Hammer"` if not already in right hand).
  2. Fire `Animator.SetTrigger(HashSwingHammer)` (`"swing_hammer"`) on a `0.85s` rhythm.
  3. Clear `HashCrouching = false` as soon as `repairing == false`.

#### B. Raft-Sink Structural Shudder & Dunked `"stagger"` Flail

- **Pre-Sink Structural Shudder (`0.60s`):** When `VF_RaftSinkEvent` arrives on clients (before pieces drop below the boiling tide), apply a damped high-frequency structural jitter (`±0.08m` lateral X/Z, `24 Hz`) to the sinking cluster's visual root/pieces accompanied by wood-creak SFX and rising steam bubbles.
- **Dunked Player / Bot `"stagger"` Flail:** Whenever a player or bot drops into boiling water (`inWater == true` during `FloodPhase.Fight` / `FloodRise` with `y <= WaterY + 0.15f`) and takes boiling-tide damage, trigger `"stagger"` (`player.m_zanim?.SetTrigger("stagger")` on humans, `Animator.SetTrigger(HashStagger)` on bots) on a `1.4s` cadence so submerged Vikings visibly flail in the scalding waves instead of placidly treading water.

#### C. Drakkar Broadside Catapult Recoil & Hull Heel Roll (`Catapult.RPC_Shoot` Postfix)

Add a Harmony `[HarmonyPostfix]` in `DrakkarShipEngine.cs` targeting `Catapult.RPC_Shoot` (verify exact Valheim 1.0 signature statically via `Mono.Cecil` — `Catapult.RPC_Shoot(long sender)`):

1. **Match Mounted Catapult:** Look up the firing `Catapult` in `MountedCatapults` (server) and `ClientCachedMounts` (clients) — ignore unrelated world catapults when `!IsDrakkarMatchActive`.
2. **Carriage Recoil (`0.55m` Kickback):** Add `public float RecoilOffsetMeters` and `public float RecoilVelocity` to `MountedCatapult` / `ClientCachedMount`. On `RPC_Shoot`, kick `RecoilOffsetMeters = 0.55f` along `-localForward` (inward across the Drakkar beam) and spring-return cleanly to `0f` over `0.42s` (`Mathf.SmoothDamp` / critically damped spring) inside `Ship.CustomFixedUpdate`, so the anchored catapult physically slams backward on firing and rolls back into battery!
3. **Muzzle Flash & Smoke Puff:** Spawn a zero-ZDO stripped `"fx_firestaff_launch"` or procedural ember + white powder smoke puff at the catapult launch cup (`+1.1m` up, `+0.6m` forward, `1.2s` lifetime).
4. **Broadside Hull Heel Roll (Owner/Server Physics):** On the `Ship`'s ZDO owner (`ParentShip.m_nview.IsOwner()` and `ParentShip.m_body != null`), apply a realistic broadside impulse force at the catapult mount position:
   ```csharp
   Vector3 kickDir = -catapult.transform.forward;
   float heelImpulse = _activeShipClass == FloodShipClass.Karve ? 5200f : 9800f;
   ParentShip.m_body.AddForceAtPosition(kickDir * heelImpulse, catapult.transform.position, ForceMode.Impulse);
   ```
   This physically heels the Drakkar/Karve away from the firing broadside and creates visible rolling waves during cannon duels!

#### D. `RagnarokArmada` Wave Horn & Yardarm `"grappling"` Boarding

- **Wave Horn Start Cue:** At the start of each `RagnarokArmada` wave (`1..5`), trigger `localPlayer.m_zanim?.SetTrigger("eat")` (horn-to-lips gesture) for the captain/host and `"emote_roar"` on nearby AI crew bots, paired with the warhorn SFX and crimson sky flash.
- **Yardarm Boarding Grapple:** While a player or AI boarder is swinging across the Drakkar yardarm tether (`DrakkarShipEngine`), set `Animator.SetBool(HashGrappling, true)` on bots (and verify `m_zanim.SetBool("grappling", true)` during custom tether flight, resetting to `false` on deck landing).

---

### 3.4 `ValheimDeathrun v1.2.0` — Pivoting Lever, Killcam Loki Laugh, Spleef Crumble, HotPotato Core & Valkyrie Beam

**Target Files:**
- `valheim-deathrun/src/ValheimDeathrun/Arena/TrapController.cs` (`LokiTrapLever` physical pivoting arm)
- `valheim-deathrun/src/ValheimDeathrun/Camera/DeathrunKillcamController.cs` & `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunStateMachine.cs` (human/AI Loki `"interact"` + `"laugh"` on trap kills)
- `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMovementAndGadgets.cs` (Basalt clutch-save `"throw_bomb"` + `"CLUTCH SAVE!"` HUD flash; Runner grapple)
- `valheim-deathrun/src/ValheimDeathrun/Match/DeathrunBotController.cs` & `valheim-deathrun/src/ValheimDeathrun/Visuals/VikingVisualCloneFactory.cs` (AI Runner `"grappling"` + `LineRenderer` rope)
- `valheim-deathrun/src/ValheimDeathrun/Combat/DeathrunMythicTwistsController.cs` (continuous Valkyrie Extraction Pillar Beam + Survivor `"gpower"` ascension gesture)
- `valheim-deathrun/src/ValheimDeathrun/Arena/RunicSpleefController.cs` & `valheim-deathrun/src/ValheimDeathrun/Combat/HotPotatoController.cs` (Phase-3 Track 3 controllers; implement these exact visuals inside them)

#### A. Physical Pivoting `LokiTrapLever` Arm (`-38° -> +42°` Spring) & Loki Killcam Laugh

1. **Pivoting Lever Geometry (`TrapController.cs`):** Build `LokiTrapLever` with a stone/iron base plinth (`Cube`) and a distinct child `_armPivot` transform holding the angled wooden/runic lever shaft + glowing crystal pommel.
   - Rest/Ready angle: **`-38°`** around local `X`.
   - Activated/Pulled angle: **`+42°`** around local `X`.
   - On `ApplyState(isTelegraphing, isActive, ...)`: spring-interpolate `_armPivot.localRotation` rapidly from `-38° -> +42°` over `0.18s` (with slight overshoot), hold at `+42°` while `IsTelegraphing || IsActive`, and spring back to `-38°` when `CooldownRemaining <= 0.05f` (stay locked at `+42°` if `IsSpent`).
2. **Human & AI Loki `"interact"` Pull:** On trap activation, trigger `localPlayer.m_zanim?.SetTrigger("interact")` for human Loki and set `ActionFlagRepairing` / trigger `"interact"` on AI Loki facing the lever.
3. **Killcam Stationary `"laugh"` Emote:** Whenever a Loki trap kills a Runner, immediately trigger **stationary `"laugh"`** (`StartEmote("laugh", true)` on human Loki when standing still / speed `< 0.5 m/s`; set `ActionFlagEmoteLaugh` for `2.4s` on AI Loki while pausing AI Loki locomotion for `1.2s`) so the victim's `2.5s` `DeathrunKillcamController` pan clearly frames Loki laughing from the catwalk!

#### B. AI Runner `"grappling"` Bool + `LineRenderer` Grapple Rope

- When an AI Runner bot sets `ActionFlagGrappling` in `DeathrunBotController` (and transmits anchor target or projects forward-up grapple anchor `pos + forward * 6f + up * 5f`), `VikingVisualCloneFactory` sets `Animator.SetBool(HashGrappling, true)` and enables a cached zero-ZDO `LineRenderer` (2 vertices, `0.06m` width, braided-hemp tan `#C8A878` unlit material, `HideFlags.HideAndDontSave`) from the bot's right hand/shoulder bone to the grapple anchor, disabling both cleanly on landing.

#### C. Basalt Clutch-Save `"throw_bomb"` & `"CLUTCH SAVE!"` HUD Flash

- When a Runner or Derby/Spleef player deploys a Basalt Pad (`[;]`) while airborne (`!player.IsOnGround()` and falling `vel.y < -2.0f`) above a kill floor (`y < arenaFloorY + 0.5f`):
  1. Trigger `player.m_zanim?.SetTrigger("throw_bomb")` (or `ActionFlagBombThrow` on bots).
  2. Emit a celebratory **`"CLUTCH SAVE!"`** gold-amber HUD banner pulse (`1.4s`, scale pop `1.25 -> 1.0`, crisp anvil/chime SFX) in `DeathrunHudOverlay.cs`.

#### D. `RunicSpleef` `0.55s` Warning Glow/Jitter -> Tumbling Crumble Free-Fall

- The instant a player/bot steps onto a `RunicSpleef` sky tile, mark the tile `Warning` for **`0.55s`**:
  - Ramp tile emissive/tint from icy frost-blue -> glowing magma-amber (`#FF9B26`) -> cracked crimson (`#FF3B2F`).
  - Apply rapid local shake jitter (`±0.05m` X/Z, `±0.02m` Y at `32 Hz`) so players visually read the exact remaining footing time.
- At `t = 0.55s` (server destroys the real ZDO tile), spawn a **zero-ZDO client crumble proxy** (`1.1s` lifetime, `HideFlags.HideAndDontSave`, zero colliders/ZNetView) that accelerates downward under gravity (`-18 m/s²`) while tumbling (`angularVelocity = (140°, 210°, 95°)/s`) and shrinking from `1.0 -> 0.0` in the final `0.3s`, accompanied by stone-shatter dust.

#### E. `HotPotato` Overhead Spinning/Pulsing `SurtlingCore` & Quadratic-Bezier Fireball Pass Streak

- **Overhead Cursed Core:** Attach a zero-ZDO visual `SurtlingCore` (cloned with `ZNetView.m_forceDisableInit = true`, stripped of `ItemDrop`/`ZNetView`/`Rigidbody`/`Collider`, fallback glowing orange-red icosahedron/sphere + point `Light`) hovering `0.72m` above the current bomb carrier's head (`HeadBone` or `root.position + Vector3.up * 2.45f`).
  - Spin yaw continuously at `120°/s -> 540°/s` and pulse scale (`1.0 ± 0.22`) at `2.0 Hz -> 9.0 Hz` inversely proportional to remaining fuse time!
- **Quadratic-Bezier Fireball Pass Streak:** Whenever `[L]` Tag Pass transfers the Hot Potato from carrier `A` to target `B`, spawn a `0.28s` zero-ZDO blazing fireball orb + trailing `LineRenderer` / spark ribbon flying along `P(t) = (1-t)²·A + 2(1-t)t·M + t²·B` where apex `M = (A + B) * 0.5f + Vector3.up * 2.4f`.

#### F. Continuous Golden-Cyan Valkyrie Extraction Pillar Beam & Survivor `"gpower"` Ascension

- In `DeathrunMythicTwistsController.UpdateValkyrieExtractionClient`:
  1. While `isExtractionActive == true`, maintain a **continuous zero-ZDO vertical golden-cyan pillar beam** centered on `extractionWorldPos` (outer soft cyan cylinder `radius = 2.4m`, `height = 42m`, alpha `0.18`; inner bright gold core `radius = 0.75m`, `height = 42m`, alpha `0.42`; animated upward UV/ring scroll + rotating ground rune circle, `HideFlags.HideAndDontSave`, zero colliders).
  2. When a Survivor enters the `4.0m` extraction circle during `DeathrunPhase.Extraction`, trigger `player.m_zanim?.SetTrigger("gpower")` (ascending Valhalla salute) once per extraction entry and emit rising golden motes around them. Destroy the pillar cleanly in `ClearClientVisuals()`.

---

### 3.5 `ValheimPartyHub v1.1.0` — 3-Beat Victory Podium, Eased IMGUI & Zero-ZDO 3D Leader Crown

> [!IMPORTANT]
> **STRICT ZERO-ZDO GUARANTEE:** `ValheimPartyHub` MUST maintain **`0` ZDO writes, `0` ZDO keys, and `0` `ZNetView` instantiations** across the entire mod. Every visual below is 100% client-local pure Unity primitives / `ParticleSystem` / `Light` / IMGUI with `HideFlags.HideAndDontSave` and gated behind `!GUIManager.IsHeadless()`.

**Target Files:**
- `valheim-party-hub/src/ValheimPartyHub/UI/VictoryPodiumController.cs` (fix `"clap"` + 3-Beat choreography + zero-ZDO fireworks)
- `valheim-party-hub/src/ValheimPartyHub/UI/PartyIntermissionHud.cs` (zero-GC IMGUI animations)
- **NEW:** `valheim-party-hub/src/ValheimPartyHub/UI/LeaderCrownVisualController.cs` (zero-ZDO floating 3D Golden Viking Crown)
- `valheim-party-hub/src/ValheimPartyHub/Plugin.cs` (hook `LeaderCrownVisualController.Update()` / `Dispose()` and `VictoryPodiumController.Update()`)

#### A. Fix `"clap"` Bug & Upgrade to 3-Beat Synchronized Victory Podium Choreography

In `VictoryPodiumController.cs`:
1. **DELETE `"clap"`** (`line 364` and XML doc comment `line 17`). Replace with a pure-C# testable beat resolver `PickPodiumEmoteForBeat(int rank, int beatIndex)` (where `rank` is `1`, `2`, `3`, or `4` for 4th+, and `beatIndex` is `0`, `1`, `2`):

| Podium Rank | Beat 0 (`t = 0.0s`) | Beat 1 (`t = 3.2s`) | Beat 2 (`t = 6.4s`) | Extra Local Zero-ZDO VFX |
|---|---|---|---|---|
| **1st Place (Champion)** | `"roar"` | `"cheer"` | `"dance"` | Zero-ZDO Bifrost gold/cyan firework bursts (`ParticleSystem` spheres, `HideFlags.HideAndDontSave`) popping `3.5m` above `#1`'s head on Beat 0, Beat 1, and Beat 2! |
| **2nd Place (Silver)** | `"flex"` | `"toast"` | `"headbang"` | Subtle silver shimmer motes on Beat 0 |
| **3rd Place (Bronze)** | `"cheer"` | `"dance"` | `"thumbsup"` | Subtle bronze shimmer motes on Beat 0 |
| **4th+ Place (All Others)** | `"bow"` | `"toast"` | `"vibe"` | None (respectful Skål toast & celebration!) |

2. **Tick-Driven Beat Scheduler:** Add `VictoryPodiumController.Update(float dt)` invoked from `Plugin.Update()`. Track `_ceremonyElapsedSec` and `_lastPlayedBeatIndex` (`-1 -> 0 -> 1 -> 2` at `0.0s`, `3.2s`, `6.4s`). On each beat transition, invoke `localPlayer.StartEmote(emote, true)` (wrapped in `try/catch`, gated by `EnablePodiumEmotes.Value` and `!GUIManager.IsHeadless()`), update `_localEmotePlayed`, and spawn the champion's zero-ZDO firework burst above the `#1` player if present in `Player.GetAllPlayers()`. Every single emote string (`roar`, `cheer`, `dance`, `flex`, `toast`, `headbang`, `thumbsup`, `bow`, `vibe`) is in the verified 25-entry Valheim 1.0 table!

#### B. Smooth Zero-GC IMGUI Animations on `PartyIntermissionHud`

Add purely numeric float animation state to `PartyIntermissionHud.cs` (**zero allocations per `OnGUI()` frame**; use `Time.unscaledDeltaTime` tracked in `UpdateInput()` or `Event.current.type == EventType.Repaint`):

1. **`EaseOutBack` Panel Slide-In (`0.38s`):** When `_lastTransitionId` changes (new intermission begins), reset `_panelAnimT = 0f` and advance `_panelAnimT = Mathf.Clamp01(_panelAnimT + dt / 0.38f)`. Compute:
   ```csharp
   float s = 1.70158f;
   float inv = _panelAnimT - 1f;
   float eased = 1f + (s + 1f) * inv * inv * inv + s * inv * inv;
   float yOffset = (1f - eased) * -90f; // slides smoothly from above with gentle overshoot
   ```
   Offset the main `Rect.y += yOffset`.
2. **Exponential Vote-Bar Fill:** Maintain `private static readonly float[] _smoothedVoteFill = new float[3];` (reset to `0f` per transition). Each frame ease toward `targetRatio` via `1f - Mathf.Exp(-10f * dt)` so vote bars glide smoothly instead of snapping.
3. **Card Selection Pulse:** On vote click or `[1]`/`[2]`/`[3]` press, set `_cardPulseTimer[idx] = 0.28f` and draw a subtle gold highlight border expanding/fading (`alpha = pulse / 0.28f`) over the selected card.
4. **Rolling Crown Tally & `+Δ` Float Pill:** Cache `PreviousCrownsBySteamId` at leg start; during intermission, roll displayed crowns from `prev -> current` over `0.85s` (`Mathf.RoundToInt(Mathf.Lerp(prev, curr, t))`) and render a rising golden **`+N`** float pill beside players who gained Crowns that leg (fading out cleanly over `2.2s`, using pre-cached `"+1"`..`"+9"` string table for zero GC!).

#### C. Zero-ZDO Floating 3D Golden Viking Crown (`LeaderCrownVisualController.cs`)

**New File:** `valheim-party-hub/src/ValheimPartyHub/UI/LeaderCrownVisualController.cs`

Renders a regal floating 3D golden Viking Crown bobbing **`0.42m` above the `#1` All-Night Leader's head** while hanging out in the normal survival world between party legs!

- **Strict Visibility Gate:** Display ONLY when **ALL** of the following hold:
  1. `!GUIManager.IsHeadless()`
  2. `AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode")` is `null` or empty (`ActiveGamemode == null` — **NEVER leaks into PropHunt stealth, TTT anonymity, Flood, or Deathrun!**)
  3. `PartyHubConfig.Instance.EnableLeaderCrown.Value` is `true` (default `true`, non-hotkey boolean config)
  4. `PartyHubCoordinator.ClientStandings` has a clear `#1` leader with `TotalCrowns > 0`
  5. Matching live `Player` is found in `Player.GetAllPlayers()` (by normalized `SteamId` or `DisplayName` fallback) and is alive (`!player.IsDead()`).
- **Zero-ZDO Pure Unity Primitive Mesh Construction:**
  - Root `GameObject("ValheimPartyHub_LeaderCrown")` with `hideFlags = HideFlags.HideAndDontSave`.
  - **0 `ZNetView`**, **0 `Collider`** (immediately `DestroyImmediate` the auto-created `Collider` on every `GameObject.CreatePrimitive`), **0 `Rigidbody`**.
  - **Geometry:** Circlet ring composed of 8 beveled gold bar segments (`PrimitiveType.Cube` arranged around `radius = 0.16m`), 5 vertical Viking crown prongs (`PrimitiveType.Cube` / tapered spikes around the top rim, taller center prong at front), and 3 tiny Bifrost cyan/ruby jewel dots (`PrimitiveType.Sphere`, `0.025m`).
  - **Shader / Material:** Single cached metallic gold material (`#F5C542`, emissive `#7A5610`) + jewel material (`#4CE8FF`), stamped `HideFlags.HideAndDontSave` and destroyed in `Dispose()`.
  - **Lighting & Motes:** 1 gentle warm gold `Light` (`LightType.Point`, `range = 1.8f`, `intensity = 0.85f`, `shadows = LightShadows.None`) + 1 subtle `ParticleSystem` emitting 4–6 tiny golden motes/sec drifting upward (`0.03m` size, `0.9s` lifetime, `maxParticles = 16`).
- **Motion:** Positioned at `headAnchor + Vector3.up * (0.42f + Mathf.Sin(t * 2.6f) * 0.045f)` (resolving `player.GetHeadPoint()` or `player.transform.position + Vector3.up * 1.85f`) and rotating smoothly at `42°/s` around world `Y`.
- **Clean Teardown:** Instantly deactivate/hide the frame `ActiveGamemode != null` (or leader changes/dies/leaves), and `Destroy` all meshes/materials on `Plugin.OnDestroy` / `Dispose()`.

---

## 4. Procedural `4×-SSAA` SDF/Vector Icons, `m_icons` Sprites & `256×256` Package Artwork

### 4.1 Non-Negotiable Unity & Valheim 1.0 Icon API Guardrails

Every runtime icon atlas (`TttIconAtlas`, `PropHuntIconAtlas`, `FloodIconAtlas`, `DeathrunIconAtlas`, `PartyHubIconAtlas`) MUST follow all 7 guardrails:

1. **Headless Gate:** Wrap ALL `new Texture2D(...)`, `Sprite.Create(...)`, and pixel rasterization behind `if (GUIManager.IsHeadless()) return null;`. Dedicated headless servers MUST allocate **0** GPU textures/sprites.
2. **Texture Parameters:** Always create atlases/textures with:
   - `TextureFormat.RGBA32`, `mipChain: false`
   - `filterMode = FilterMode.Bilinear`
   - `wrapMode = TextureWrapMode.Clamp`
   - `hideFlags = HideFlags.HideAndDontSave`
   - Call `tex.Apply(updateMipmaps: false, makeNoLongerReadable: true)` after pixel upload so RAM copies are freed on the CPU side!
3. **Sprite Creation:** Always create uGUI / `m_icons` sprites with:
   - `Sprite.Create(tex, new Rect(x, y, 64f, 64f), new Vector2(0.5f, 0.5f), 100f, 0u, SpriteMeshType.FullRect)`
   - `sprite.hideFlags = HideFlags.HideAndDontSave`
4. **Zero-GC IMGUI Drawing:** For IMGUI modals/HUDs (`Flood`, `Deathrun`, `PartyHub`), pack all icons into a **single `Texture2D` atlas** (e.g., `512×512` holding up to `8×8 = 64` crisp `64×64` cells) and render via **`GUI.DrawTextureWithTexCoords(rect, atlasTex, uvRect, alphaBlend: true)`** using pre-computed `readonly Rect[]` UV lookup tables — **zero `Sprite` allocations or `new Rect` GC** per frame!
5. **`4×-SSAA` Procedural SDF Rasterizer:** Rasterize every `64×64` icon cell at **`256×256` (`4×4` subpixel grid = 16 samples/pixel)** using analytical signed distance fields (SDF circles, rounded boxes, oriented capsules/segments, triangles/polygons, rings, arcs, quadratic Beziers, Nordic rune strokes, drop shadows, radial bevel gradients, and role-accent border frames), then box-downsample cleanly into the `64×64` `Color32[]` buffer with premultiplied-alpha accuracy.
6. **CRITICAL `m_shared.m_icons` Isolation Rule:**
   > [!CAUTION]
   > **`ItemDrop.ItemData.Clone()` shallow-copies the `ItemDrop.ItemData.SharedData m_shared` reference!** Mutating `item.m_shared.m_icons` on a cloned vanilla `ObjectDB` item (such as `CrossbowArbalest`, `Hammer`, or `Tankard` granted in `PropHunt`, `Flood`, or `Deathrun`) **permanently corrupts the vanilla item's icon in every player's survival inventory!**
   > - **ALLOWED:** Mutating `m_shared.m_icons = new[] { customSprite }` ONLY on **`ValheimTTT`'s dedicated Jötunn `CustomItem` prefabs (`TTT_*`)**, where `VikingArsenalFactory` instantiates a distinct `GameObject` prefab with its own dedicated `ItemDrop.m_itemData.m_shared` instance!
   > - **FORBIDDEN:** Never mutate `m_shared.m_icons` on vanilla `ObjectDB` prefabs in `PropHunt`, `Flood`, `Deathrun`, or `PartyHub`. Use uGUI `Image.sprite` or IMGUI `GUI.DrawTextureWithTexCoords` in mod UIs instead.
7. **Deterministic Pure-C# Registry:** Separate the icon metadata/catalog (`IconId`, grid cell index, role color, tooltip) from Unity `Texture2D` generation so unit tests can assert 100% coverage and zero ID/cell collisions without needing a Unity graphics context!

---

### 4.2 `ValheimTTT v3.6.0` — `TttIconAtlas` (42 Unique `64×64` Sprites + Callouts + Status Badges)

**New File:** `valheim-ttt/src/ValheimTTT/UI/TttIconAtlas.cs`  
**Modified Files:** `VikingArsenalFactory.cs`, `BuyMenuModal.cs`, `TttQuickCalloutWheel.cs`, `TttHudOverlay.cs`

#### Exact Collision Audit Eliminated (All 30 Vanilla `m_icons` Collisions!)

Currently in `WeaponStatRegistry.cs`, 30 of the 37 `TTT_*` custom prefabs collide onto just 7 vanilla icons:
- **9-way `CrossbowArbalest` collision:** `TTT_Arbalest`, `TTT_DvergrRepeater`, `TTT_Blunderbuss`, `TTT_FrostCrossbow`, `TTT_GoldenCrossbow`, `TTT_FlareGun`, `TTT_MisfireCrossbow`, `TTT_MurderCrossbow`, `TTT_InstagibCrossbow`
- **6-way `Wishbone` collision:** `TTT_Teleporter`, `TTT_DnaScanner`, `TTT_HealingStation`, `TTT_Binoculars`, `TTT_PocketPortal`, `TTT_RuneShard`
- **4-way `Demister` collision:** `TTT_RunicC4`, `TTT_Decoy`, `TTT_CorpseMine`, `TTT_EclipseBlackout`
- **3-way `SpearCarapace` collision:** `TTT_SkirmishSpear`, `TTT_ThrowingKnives`, `TTT_Harpoon`
- **3-way `KnifeSkollAndHati` collision:** `TTT_AssassinDagger`, `TTT_DraugrClaws`, `TTT_MurderKnife`
- **3-way `BombOoze` collision:** `TTT_SmokeBomb`, `TTT_Discombobulator`, `TTT_TarFlask`
- **2-way `Tankard` collision:** `TTT_PoisonedMead`, `TTT_FramingVial`

#### Complete 42-Item `TttIconAtlas` `64×64` Sprite Catalog (Role-Accented Nordic Framing)

Each `64×64` `Sprite` uses a dark slate bevelled badge (`#141923`) with a crisp `3px` role-colored outer rune border:
- **Floor / Neutral:** Steel Silver (`#A8B8CC`)
- **Traitor:** Crimson Gold (`#E63946` border + `#FFD166` rune pips)
- **Detective:** Royal Azure (`#2D8CFF` border + `#7CE8FF` rune pips)
- **Shared Shop (`TraitorOrDetective`):** Bifrost Gold (`#F4B942`)
- **Mode-Only (Murder / Draugr / Instagib):** Mystic Violet (`#A855F7`)

| Group | Count | Exact Item IDs (`TttWeaponIds` / `TttShopItemIds`) & Distinct SDF Motif |
|---|---:|---|
| **Crossbow Family (9)** | 9 | `Arbalest` (sniper bolt + crosshair), `DvergrRepeater` (twin rapid bolts + gears), `Blunderbuss` (flared scatter barrel + 5-pellet cone), `FrostCrossbow` (ice snowflake + cryo bolt), `GoldenCrossbow` (radiant gold sun-bolt + crown), `FlareGun` (crimson signal flare star + smoke trail), `MisfireCrossbow` (cracked red crossbow + hazard spark), `MurderCrossbow` (purple duelist bolt), `InstagibCrossbow` (railgun lightning bolt) |
| **Wishbone / Arcane Family (6)** | 6 | `Teleporter` (Bifrost recall swirl + twin arrows), `DnaScanner` (cyan double-helix + radar rings), `HealingStation` (emerald rune cross + aura), `Binoculars` (twin brass lenses + rangefinder tick), `PocketPortal` (paired cyan/gold vortex rings), `RuneShard` (glowing violet elder-futhark shard) |
| **Demister / Trap Family (4)** | 4 | `RunicC4` (timed satchel + 4 colored wires + LED), `Decoy` (wooden Loki totem + fake radar waves), `CorpseMine` (skull + proximity mine spikes), `EclipseBlackout` (dark solar eclipse corona + crescent) |
| **Spear Family (3)** | 3 | `SkirmishSpear` (diagonal steel spear), `ThrowingKnives` (fan of 3 sleek throwing daggers), `Harpoon` (barbed abyssal harpoon + coiled rope) |
| **Knife Family (3)** | 3 | `AssassinDagger` (curved crimson backstab blade + blood drop), `DraugrClaws` (3 glowing green slash marks), `MurderKnife` (violet ritual stiletto) |
| **Bomb Family (3)** | 3 | `SmokeBomb` (silver canister + billowing smoke cloud), `Discombobulator` (cyan shockwave orb + outward arrows), `TarFlask` (dripping black-amber tar bottle) |
| **Tankard / Vial Family (2)** | 2 | `PoisonedMead` (foam tankard + green venom skull), `FramingVial` (crimson-violet apothecary phial + fingerprint ring) |
| **Unique-Base Weapons/Gadgets (7)** | 7 | `Crowbar` (hooked Viking iron prybar), `HuntsmanBow` (recurved ash bow + arrow), `Battleaxe` (double-bitted huskarl axe), `FireBomb` (flaming amber oil flask), `SilencedBow` (shadowed recurve + mute wave), `WardStone` (glowing runic obelisk + sound arcs), `OdinRavenHorn` (curved blowing horn + raven silhouette) |
| **Passive Shop Items (5)** | 5 | `BodyArmor` (riveted Viking lamellar chestplate + `+20`), `Disguiser` (hooded phantom mask), `Radar` (golden raven + sweeping compass arcs), `CorpseBag` (tied dark shroud sack + skull), `Defuser` (precision iron wire-cutters + blue spark) |
| **Subtotal (`m_icons` + Shop)** | **42** | **100% unique `64×64` `Sprite`s; `0` vanilla collisions** |

Plus **2 auxiliary UI icon rows** inside `TttIconAtlas`:
- **8 `[Z]` Callout Wheel Glyphs (`TttCalloutCatalog` IDs `1..8`):** `1` Crossed Swords (`UNDER ATTACK`), `2` Emerald Check-Shield (`PROVEN INNOCENT`), `3` Crimson Warning Skull (`TRAITOR!`), `4` Tombstone/Corpse (`BODY FOUND`), `5` Amber Narrowed Eye (`SUSPICIOUS`), `6` Linked Clasped Hands (`WITH ALLY`), `7` Cyan Rune Gate (`TO TESTER`), `8` Calm Beacon (`ALL CLEAR`).
- **6 HUD Status Badges:** Disguiser Active (mask), Body Armor Active (shield), Radar Pulse (raven-sweep), DNA Sample Held (helix), C4 Armed Warning (timer bomb), Eclipse Blackout (dark sun).

**Wiring Requirements:**
1. **`VikingArsenalFactory.cs`:** After cloning each `TTT_*` custom prefab in `RegisterSingleWeapon(...)`, if `!GUIManager.IsHeadless()`, assign `Sprite icon = TttIconAtlas.GetItemSprite(profile.PrefabId);` to `itemDrop.m_itemData.m_shared.m_icons = new[] { icon };`. (Safe because each `TTT_*` is a distinct Jötunn `CustomItem` prefab!)
2. **`BuyMenuModal.cs`:** Render a crisp `40×40` uGUI `Image` (`image.sprite = TttIconAtlas.GetItemSprite(item.ItemId)`) at the left of every shop row, a `4px` vertical role-accent bar (crimson/azure/gold), and a compact `[PASSIVE]` (teal) or `[ACTIVE]` (amber) pill badge beside the cost!
3. **`TttQuickCalloutWheel.cs`:** Draw the `24×24` callout glyph beside each of the 8 radial wheel slices.
4. **`TttHudOverlay.cs`:** Draw the crisp `20×20` HUD status badges in the active buff/equipment strip.

---

### 4.3 `ValheimPropHunt v1.7.0` — `PropHuntIconAtlas` (uGUI Ability Pills, Modes, Kits & Radar Legend)

**New File:** `valheim-prop-hunt/src/ValheimPropHunt/UI/PropHuntIconAtlas.cs`  
**Modified Files:** `PropHuntHud.cs`, `PropHuntMenuPanel.cs`, `PropHuntTacticalRadar.cs`

Because `PropHuntHud.cs` and `PropHuntMenuPanel.cs` are uGUI (`UnityEngine.UI.Image`), `PropHuntIconAtlas` exposes cached `Sprite` handles (`64×64`, `4×-SSAA`, `!GUIManager.IsHeadless()`):

| Category | Count | Exact Entries & SDF Motifs |
|---|---:|---|
| **9 Ability Cooldown Pills** | 9 | `[G]` Morph/Disguise (sparkling prop cube), `[F]` Position Lock (golden padlock), `[T]` Taunt (soundwave horn), `[X]` Decoy Drop (twin silhouette), `[Alt+X]` Mirage Swap (Bifrost swap arrows), `[C]` Smoke Puff (billowing cloud), `[R]` Hunter Echo/Recon (sonar pulse rings), `[K]` Ankle-Biter Tackle (charging boot/ram), `[U]` Forsaken Surge (golden lightning rune) |
| **12 `MatchMode` Badges** | 12 | `Standard` (oak barrel + magnifying glass), `PracticeHider` (wooden prop + compass), `PracticeSeeker` (axe + bullseye), `Infected` (green bio-rune skull), `PropRoulette` (spinning roulette wheel), `Doppelganger` (mirrored twin masks), `TagSwap` (circular swap arrows), `FreezeTag` (frost crystal), `HunterRevenge` (crossed blazing axes), `StormRoyale` (shrinking thunder ring), `WispHunt` (glowing blue wisp orb), `GuessWho` (hooded villager + `?`) |
| **4 Seeker Kit Icons** | 4 | `ScoutBlade` (fast bronze dagger), `WardenSword` (balanced Nordic sword), `BreakerMace` (spiked iron mace), `SweeperPolearm` (long bronze atgeir) |
| **Radar Legend Strip (`PropHuntTacticalRadar.cs`)** | 4 | Hider/Ally green dot, Seeker crimson chevron, Decoy cyan hollow diamond, Storm Ring amber dashed circle — rendered as a compact `16px`-tall legend strip directly under the minimap frame. |

**Wiring:**
- `PropHuntHud.cs`: Attach a `24×24` uGUI `Image` (`preserveAspect = true`) inside each ability cooldown pill and dim its color (`0.42` alpha) while on cooldown with a crisp numeric countdown overlay.
- `PropHuntMenuPanel.cs`: Show the `MatchMode` badge next to the mode selector and the 4 Seeker Kit icons on kit buttons.
- Do **NOT** mutate `m_shared.m_icons` on any vanilla Valheim weapon given to Seekers.

---

### 4.4 `ValheimFlood v1.2.0` — `FloodIconAtlas` (IMGUI Single-Atlas Shop, Rafts, Twists & HUD)

**New File:** `valheim-flood/src/ValheimFlood/UI/FloodIconAtlas.cs`  
**Modified Files:** `FloodShopModal.cs`, `FloodHudOverlay.cs`, `FloodHostMenuModal.cs`

Single `512×512` `RGBA32` atlas (`8×8` grid of `64×64` `4×-SSAA` cells -> `64` slots; **48 slots populated**, drawn via `GUI.DrawTextureWithTexCoords` with zero per-frame GC):

| Category | Count | Exact Entries |
|---|---:|---|
| **4 Shop Tabs** | 4 | `Weapons` (crossed axe & bow), `Raft Pieces` (timber hammer), `Starter Blueprints` (rolled scroll), `Utilities` (fire flask & wrench) |
| **9 Haldor Weapons** | 9 | All 9 Haldor shop weapons (`BowFineWood`, `BowHuntsman`, `BowDraugrFang`, `CrossbowArbalest`, `SpearChitin` Harpoon, `AxeIron`, `AtgeirIron`, `StaffFireball`, `BombOoze`/`BasaltBomb` — mapped 1:1 to `FloodModels.WeaponShopCatalog`) |
| **9 Raft Build Pieces** | 9 | All 9 `RaftPieceSpec` entries (`wood_floor`, `wood_wall`, `wood_logwall`, `wood_beam`, `wood_roof`, `stone_wall_2x1`, `blackmarble_floor`, `piece_banner`, `piece_chest` — mapped 1:1 to `FloodModels.RaftPieceCatalog`) |
| **4 Starter Raft Blueprints** | 4 | `pine_skiff`, `corewood_barge`, `marble_citadel`, `emergency_liferaft` (`StarterRaftCatalog`) |
| **5 Game Modes** | 5 | `ClassicFlood`, `TeamFlood`, `DrakkarWars`, `PracticeDockyard`, **`RagnarokArmada`** (Phase-3 co-op wave mode) |
| **10 Naval Twists** | 10 | Boiling Tide, Maelstrom Whirlpool, Harpoon Winch, Yardarm Grapple, Flotsam Supply Crates, Leviathan Awakening, Overtime Gjall, Ashlands Wind Squall, Powder Keg Sabotage, Broadside Catapults |
| **7 HUD Indicators** | 7 | Haldor Gold Coin, Buoyancy Anchor/Wave Gauge, Plank Repair Hammer, Drakkar **Hull** icon, Drakkar **Mast** icon, Drakkar **Rudder** icon, Drakkar **Powder Keg** icon |

---

### 4.5 `ValheimDeathrun v1.2.0` — `DeathrunIconAtlas` (Traps, Undead Classes, Derby Powerups, Finales & Modes)

**New File:** `valheim-deathrun/src/ValheimDeathrun/UI/DeathrunIconAtlas.cs`  
**Modified Files:** `DeathrunHudOverlay.cs`, `DeathrunFinaleVoteModal.cs`, `DeathrunHostMenuModal.cs`, `DeathrunKillcamController.cs`

Single `512×512` `RGBA32` atlas (`8×8` grid of `64×64` `4×-SSAA` cells -> **28 slots populated**, drawn via `GUI.DrawTextureWithTexCoords`):

| Category | Count | Exact Entries & Where Rendered |
|---|---:|---|
| **6 Loki Traps** | 6 | `DrawbridgeDrop` (splitting bridge planks), `TrollSpringTrap` (coiled spring launch), `DvergrBallistaVolley` (triple turret bolts), `RollingCrushers` (spiked log boulder), `ThorObliteratorStrike` (vertical lightning bolt), `AshlandsFlameJet` (rising flame geyser) — shown on Loki reticle hint, lever prompt, and `DeathrunKillcamController` killer card! |
| **4 Siege Undead Classes + 2 Siege Badges** | 6 | `FastDraugr` (green swift skull), `VenomOozer` (bubbling toxic blob), `FenringLeaper` (claws + leap arc), `SiegeBrute` (horned heavy axe), plus **Siege Nails** badge & **Meadhall Dome Ward** shield badge |
| **4 Derby / Spleef Powerups** | 4 | `+Bomb` (`ExtraBomb`), `+Range` (`BlastRange`), `+Skate` (`SkateSpeed`), `+Basalt` (Basalt Clutch Pad) |
| **5 Finale Duel Vote Cards** | 5 | `CrowbarShoveBridge`, `CatapultBasketDuel`, `InstagibArbalest`, `VikingKnifePit`, `AsksvinSkyJoust` — rendered as `48×48` crests on `DeathrunFinaleVoteModal` |
| **5 `DeathrunGameMode` Crests** | 5 | `LokisGauntlet`, `DraugrSiege`, `KnockbackDerby`, **`RunicSpleef`**, **`HotPotato`** |
| **2 Utility Badges** | 2 | Grapple Hook (`[L]`/`[;]`), Valkyrie Extraction Wings |

---

### 4.6 `ValheimPartyHub v1.1.0` — `PartyHubIconAtlas` & Inline HTML `<svg>` Crests

**New File:** `valheim-party-hub/src/ValheimPartyHub/UI/PartyHubIconAtlas.cs`  
**Modified Files:** `PartyHubModal.cs`, `PartyIntermissionHud.cs`, `VictoryPodiumController.cs`, `PartyNightRecapExporter.cs` (Track 3 HTML recap)

1. **`PartyHubIconAtlas.cs` (`256×256` `RGBA32` atlas = `4×4` grid of `64×64` `4×-SSAA` cells, `0` ZDO writes, `!GUIManager.IsHeadless()`):**
   - **Row 0 — 4 Gamemode Crests:** `PropHunt` (emerald/amber disguising barrel + eye), `TTT` (crimson/gold traitor dagger + detective star), `Flood` (ocean-blue/gold Drakkar prow + rising wave), `Deathrun` (magma-orange/cyan Loki rune lever + skull). Rendered on `[F2]` `PartyHubModal` quick-launch tiles AND on `PartyIntermissionHud` 3-Card Vote cards!
   - **Row 1 — 4 Crown & Medal Icons:** Gold Viking Crown (`1st`), Silver Horned Medal (`2nd`), Bronze Shield Medal (`3rd`), All-Night Champion Trophy (Bifrost star). Rendered on `VictoryPodiumController` and Crown Standings rows.
   - **Row 2 — 3 `/party doctor` Preflight Status Glyphs:** Green Checkmark (`PASS`), Amber Warning Triangle (`WARN`), Crimson Cross (`FAIL`), plus `2×` Final Leg Double-Crowns badge & Bounty Target badge.
2. **Matching Inline `<svg>` Vector Crests (`PartyHubSvgCrests` pure-C# static constants):**
   - Expose 4 self-contained `viewBox="0 0 64 64"` inline `<svg>` strings (one per gamemode, matching the exact color palette and silhouette of `PartyHubIconAtlas`) plus a Gold Viking Crown `<svg>` so `PartyNightRecapExporter` embeds crisp retina-sharp vector crests directly inside `PartyNight-YYYY-MM-DD_HHmmss.html` with **zero external URLs or CDN dependencies**.

---

### 4.7 All 6 Thunderstore `256×256` `packaging/icon.png` Crests (`scripts/generate-suite-icons.py`)

**New Script:** `/Users/nharder/Desktop/Games/valheim-mods/scripts/generate-suite-icons.py` (Python 3 **stdlib-only**: `math`, `struct`, `zlib`, `pathlib`, `argparse` — zero `PIL`/`Pillow` dependency so it runs identically on macOS, Linux, and GitHub Actions!)  
**Updated Scripts:** `scripts/build-party-bundle.py`, `scripts/verify-coexistence.py`  
**New Root Asset:** `/Users/nharder/Desktop/Games/valheim-mods/assets/icon-all-in-one.png`

#### Cohesive Nordic Shield Crest Design System (`4×-SSAA`: `1024×1024 -> 256×256` RGBA PNG)

Render every icon at **`1024×1024`** with analytical SDF anti-aliasing, then box-downsample `4×4` to **`256×256`** `8-bit RGBA` PNG (`color_type = 6`) with exact PNG header validation:

- **Shared Suite Framing:** Dark obsidian-slate backdrop with subtle radial aurora glow, a bold forged-iron & burnished-gold **pointed Nordic heater shield** rim with 6 corner rivets, subtle inner runic filigree ring, and a centered high-contrast emblem readable even at `32×32` in Thunderstore/r2modman!

| # | Output File | Palette | Signature Emblem & Specific Fix |
|---:|---|---|---|
| 1 | `valheim-prop-hunt/packaging/icon.png` | Emerald Forest (`#1B6B4F`) + Amber Oak (`#F4A236`) | Stylized banded oak barrel split with a glowing seeker spyglass / emerald rune eye peeking through the staves. |
| 2 | `valheim-ttt/packaging/icon.png` | Crimson (`#C92A37`) + Detective Azure (`#2B7DE9`) + Gold | Split crimson/azure shield behind crossed Assassin Dagger & Detective Arbalest bolt topped by a glowing Odin magnifying rune. |
| 3 | `valheim-flood/packaging/icon.png` | Deep Fjord Teal (`#145C8A`) + Boiling Magma Gold (`#FF8C24`) | Dragon-prow Drakkar silhouette riding a stylized curling tsunami crest above glowing boiling-tide embers. |
| 4 | `valheim-deathrun/packaging/icon.png` | Ashlands Magma (`#D9481E`) + Bifrost Cyan (`#38D8FF`) | Tilted Loki rune trap lever (`+32°`) crossing a glowing horned skull & jagged Thor lightning bolt. |
| 5 | `valheim-party-hub/packaging/icon.png` | Royal Midnight Indigo (`#1E224A`) + Burnished Gold (`#F5C542`) | Tall Viking Crown centered cleanly **inside** the shield with generous margin (`>= 18%` padding on all sides) — **explicitly fixes the existing clipped crown crossbar defect!** |
| 6 | **`assets/icon-all-in-one.png`** *(NEW 6th Crest!)* | Bifrost Aurora (`#151A36` + Rainbow Rim) + Forged Gold | **5-Gem Bifrost Suite Crest:** Royal Nordic Viking Crown encircled by a Bifrost arc studded with **5 distinct colored gems** (Emerald PropHunt, Crimson TTT, Ocean Flood, Magma Deathrun, and larger center Gold PartyHub gem). |

#### Bundle & Coexistence Integration

- **`scripts/build-party-bundle.py`:** Update `resolve_icon_png(root_dir)` to load `root_dir / "assets" / "icon-all-in-one.png"` FIRST (falling back to `generate_fallback_icon_png()` only if missing) instead of duplicating `valheim-party-hub/packaging/icon.png`.
- **`scripts/verify-coexistence.py`:** Verify that all 5 mod `packaging/icon.png` files AND `assets/icon-all-in-one.png` exist, are valid `256×256` RGBA PNGs, AND that `assets/icon-all-in-one.png` has a **distinct SHA-256 hash** from every individual mod's `packaging/icon.png` (specifically `!= valheim-party-hub/packaging/icon.png`)!

---

## 5. Parallel Subagent Ownership & Milestone Integration Plan

Follow `AGENTS.md` Section 1 (strict non-overlapping file ownership per wave; Coordinator owns `Plugin.cs`, `.csproj`, builds, tests, `git`, and `gh`):

| Milestone | Parallel Worker A (Animations & Factory Fixes) | Parallel Worker B (Procedural Icon Atlas & UI Wiring) | Coordinator |
|---|---|---|---|
| **M1 (`ValheimPropHunt v1.7.0`)** | `Disguise/VikingVisualCloneFactory.cs`, `Match/GuessWhoSimulation.cs`, `Match/GuessWhoNpcController.cs`, `Disguise/DisguiseVisualController.cs`, `Disguise/HiderAbilityController.cs` | **NEW** `UI/PropHuntIconAtlas.cs`, `UI/PropHuntHud.cs`, `UI/PropHuntMenuPanel.cs`, `UI/PropHuntTacticalRadar.cs` | Wire `Plugin.cs` / `MatchStateMachine.cs`, update `packaging/icon.png`, run build + Cecil tests, tag `v1.7.0`. |
| **M2 (`ValheimTTT v3.6.0`)** | `Server/VikingVisualCloneFactory.cs`, `Combat/TttValheimTwistsRuntime.cs`, `Combat/ShopTransactionService.cs`, `Server/TttBotManager.cs`, `Network/UnicastRpcBus.cs` | **NEW** `UI/TttIconAtlas.cs`, `Combat/VikingArsenalFactory.cs`, `UI/BuyMenuModal.cs`, `UI/TttQuickCalloutWheel.cs`, `UI/TttHudOverlay.cs` | Verify `0` unauthorized `zdo.Set(`, update `packaging/icon.png`, ILRepack + `3,850+` tests, tag `v3.6.0`. |
| **M3 (`ValheimFlood v1.2.0`)** | `Visuals/VikingVisualCloneFactory.cs`, `Combat/DrakkarShipEngine.cs`, `Combat/FloodBuildAndShopService.cs`, `Arena/DynamicWaterController.cs`, `Match/FloodBotController.cs` | **NEW** `UI/FloodIconAtlas.cs`, `UI/FloodShopModal.cs`, `UI/FloodHudOverlay.cs`, `UI/FloodHostMenuModal.cs` | Integrate `RagnarokArmada` horn cue, update `packaging/icon.png`, `140+` tests, tag `v1.2.0`. |
| **M4 (`ValheimDeathrun v1.2.0`)** | `Visuals/VikingVisualCloneFactory.cs`, `Combat/DeathrunMythicTwistsController.cs`, `Arena/TrapController.cs`, `Camera/DeathrunKillcamController.cs`, `Combat/DeathrunMovementAndGadgets.cs`, `Match/DeathrunBotController.cs` | **NEW** `UI/DeathrunIconAtlas.cs`, `UI/DeathrunHudOverlay.cs`, `UI/DeathrunFinaleVoteModal.cs`, `UI/DeathrunHostMenuModal.cs` | Integrate Spleef/HotPotato visuals, update `packaging/icon.png`, `140+` tests, tag `v1.2.0`. |
| **M5 (`ValheimPartyHub v1.1.0`)** | `UI/VictoryPodiumController.cs`, `UI/PartyIntermissionHud.cs`, **NEW** `UI/LeaderCrownVisualController.cs` | **NEW** `UI/PartyHubIconAtlas.cs`, `UI/PartyHubModal.cs`, HTML `<svg>` crest hooks | Wire `Plugin.cs`, verify `0` ZDO writes, update `packaging/icon.png`, `130+` tests, tag `v1.1.0`. |
| **M6 (Root `valheim-mods v1.1.0`)** | **NEW** `scripts/generate-suite-icons.py` -> regenerate all 5 mod `icon.png` + `assets/icon-all-in-one.png` | Update `scripts/build-party-bundle.py` & `scripts/verify-coexistence.py` | Full cross-mod verification (`4/4` PASS), release bundle `AllInOne-1.1.0.zip`, `12/12` green CI. |

---

## 6. Mandatory Verification & Static `Mono.Cecil` Audit Checklist

Every single item below MUST be enforced by automated unit tests (`Mono.Cecil 0.11.6` static IL inspection — **NEVER** `System.Reflection` loading `assembly_*`) and `scripts/verify-coexistence.py` before marking any milestone complete:

- [ ] **Zero `"onground"` Typos:** Static IL string-literal scan across all 4 gamemode DLLs (`ValheimPropHunt.dll`, `ValheimTTT.dll`, `ValheimFlood.dll`, `ValheimDeathrun.dll`) asserts **0** occurrences of lowercase `"onground"`; every `VikingVisualCloneFactory` hashes `"onGround"`.
- [ ] **Zero Invalid Attack Trigger Strings:** Static IL string-literal scan across all 4 `VikingVisualCloneFactory` types asserts **0** bare `"swing_longsword"`, **0** bare `"knife_stab"`, and **0** bare `"throw"` passed to `Animator.StringToHash` — only verified chain/single triggers (`"swing_longsword0"`, `"knife_stab0"`, `"throw_bomb"`, `"swing_hammer"`, `"bow_fire"`, `"crossbow_fire"`).
- [ ] **Zero `"clap"` Emotes Suite-Wide:** Static IL string-literal scan across all 5 mod DLLs asserts **0** occurrences of `"clap"` or `"emote_clap"`. Every emote literal passed to `StartEmote` or `Animator.StringToHash("emote_*")` belongs strictly to the verified 25-entry Valheim 1.0 `Emotes` allowlist (plus `"emote_stop"`).
- [ ] **Zero Unprotected `fireEvents` on Stripped Visual Clones:** Static IL check on `DeathrunMythicTwistsController.SpawnStrippedMythicVisual` and all 4 `VikingVisualCloneFactory` classes confirms `Animator.set_fireEvents(false)` is called prior to `GameObject.SetActive(true)`.
- [ ] **Zero `m_shared.m_icons` Corruption Outside `ValheimTTT`:** Static IL check confirms `ValheimPropHunt`, `ValheimFlood`, `ValheimDeathrun`, and `ValheimPartyHub` have **0** writes to `ItemDrop.ItemData.SharedData::m_icons`. In `ValheimTTT`, `TttIconAtlas` assigns 42 distinct sprites covering 100% of `WeaponStatRegistry` + 5 passive shop items (`0` duplicate IDs, `0` vanilla collisions).
- [ ] **Zero GPU Allocations in Headless Mode:** Every `*IconAtlas` and `LeaderCrownVisualController` calls `GUIManager.IsHeadless()` as its first guard before constructing any `Texture2D`, `Sprite`, `Material`, `Light`, or `GameObject` (verified via static IL audit + pure-C# unit tests).
- [ ] **Zero `System.Reflection` Loading of `assembly_*`:** Every test project inspects game DLLs exclusively via `Mono.Cecil 0.11.6`.
- [ ] **Zero ZDO Writes in `ValheimPartyHub`:** Static IL audit on `ValheimPartyHub.dll` confirms **0** references to `ZDO::Set`, `ZDOMan`, or `ZNetView` (including `LeaderCrownVisualController`, `VictoryPodiumController`, and `PartyHubIconAtlas`).
- [ ] **Zero Unauthorized `zdo.Set(` in `ValheimTTT`:** Existing `ValheimTTT.Tests` Cecil ZDO audit remains **100% green (`0` unauthorized `zdo.Set(`)** after adding gadget animations, `BifrostPocketPortalVisual`, `Hugin` swoop, C4 sparks, and `TTT_BotSync` `EmoteCode`.
- [ ] **Harmony Target Audit (`Catapult.RPC_Shoot` & All Patches):** `Mono.Cecil` Harmony target test verifies `Catapult.RPC_Shoot` and every `[HarmonyPatch]` method across all 5 mods resolves cleanly against Valheim 1.0 `assembly_valheim.dll`.
- [ ] **All 6 `icon.png` Verified `256×256` RGBA PNG:**
  - `valheim-prop-hunt/packaging/icon.png` (`256×256`, `color_type == 6`, valid PNG signature + `IHDR` + `IDAT` + `IEND`)
  - `valheim-ttt/packaging/icon.png` (`256×256`, RGBA PNG)
  - `valheim-flood/packaging/icon.png` (`256×256`, RGBA PNG)
  - `valheim-deathrun/packaging/icon.png` (`256×256`, RGBA PNG)
  - `valheim-party-hub/packaging/icon.png` (`256×256`, RGBA PNG, unclipped centered crown crossbar)
  - `assets/icon-all-in-one.png` (`256×256`, RGBA PNG, **distinct SHA-256** from all 5 mod icons, bundled as `icon.png` inside `ValheimPartySuite-AllInOne-1.1.0.zip`).
- [ ] **Exact 31-Hotkey Coexistence Preserved:** `scripts/verify-coexistence.py` passes **4/4** checks with **0** new `ConfigEntry<KeyCode>` bindings.
