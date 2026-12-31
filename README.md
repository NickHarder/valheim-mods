# Valheim 1.0 Party Gamemodes Suite (`v1.1.0`)

Workspace hub for the complete **5-Mod Valheim 1.0 Party Gamemodes Suite** (`Suite v1.1.0`) engineered for PC/Steam friend groups (`Unity 6000.0.x` Mono, `-crossplay` disabled, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`).

All five mods share a single anonymous Valheim 1.0 Managed DLL cache, identical `net48` headless build tooling, **`5,200+` automated tests** (including per-mod **`Mono.Cecil 0.11.6` Valheim 1.0 Harmony & CIL audit suites** plus the root **`tests/ValheimPartySuite.IntegrationTests`** 5-mod shared-`AppDomain` marathon fuzz & simultaneous 5-DLL audit harness), **36 built-in maps** across 4 gamemode mods (`>= 3` per submode), **31 unique zero-overlap hotkeys**, **4 isolated 2D quadrants (`>= 8,192m` apart) + a zero-ZDO coordinator**, a pure-BCL **`AppDomain` coordination bus** (`"ValheimPartyMods.ActiveGamemode"`, `"ValheimPartyMods.Providers"`, `"ValheimPartyMods.OnRoundCompleted"`), **6 cohesive `4×-SSAA` `256×256` package crests**, and **1-command Friend Bundling** (`dist/ValheimPartySuite-AllInOne-1.1.0.zip` + `dist/ValheimPartyNight-Profile.r2z`).

---

## Seamless Grounded, Open-World & Real-Village Valheim 1.0 Experience

- **Play on Real Valheim Terrain, Real Villages & Real Ocean Waves:** All 4 game mods now ground by default on real biome clearings, `Y=30m` coastal harbors/viaducts/sea-coliseums, 1-click **`Play Right Here (Open World)`** (`/ph here`, `/ttt_here`, `/flood here`, `/dr here`), and real vanilla Valheim villages (`OpenWorldRealVillage`), with legacy `SkyPlatform` / `SkyBasinFallback` / `SkyCourseFallback` still selectable in config or `[F4]` / `[F6]` / `[F7]` / `[F8]`.
- **Native Norse Discovery via `[F2]` Party Hub:** Launch straight from the Escape-Menu **`Viking Party Night [F2]`** button, summon friends with the **Gjallarhorn Rally** (`/party horn`), run the flagship 5-leg **`Midgard Open-World Tour`** (`midgard_open_world_tour`) playlist, inspect live biome/village/coast readiness strips across all 5 modals, and rely on `/party doctor` + **`/party reset-all`** for instant preflight checks and emergency survival-gear rescue.
- **100% Survival-Safe World Sandbox:** Suppresses vanilla `RandEventSystem` raids during matches, guarantees zero death pins, zero skill drain, and zero tombstones, delivers full crash-safe inventory/food/Eitr/status-effect restoration, enforces tamed-pet & player-ward immunity, and powers realistic terrain-aware **Grounded Bot AI 3.0**.
- **Verified End-to-End:** Backed by **`5,200+` automated xUnit + `Mono.Cecil` tests**, **`4/4` 5-mod coexistence checks**, and a **20-scenario unmasked live Valheim 1.0.32 gameplay verification suite** (`20/20` PASS, `0` mod errors).

---

## Featured Coordinator: `ValheimPartyHub v1.1.0` (`[F2]`)

**`ValheimPartyHub v1.1.0`** (`com.nharder.valheimpartyhub`) is a lightweight, **zero-ZDO** (`0` spawned prefabs, `0` ZDO writes, `0` terrain edits) 5th coordinator mod that turns all 4 gamemodes into one seamless party night:

- **Single `[F2]` Party Night Command Center (`[Shift+F2]` Vanilla Pass-Through):** Discovers whichever subset (`0..4`) of Prop Hunt, TTT, Flood, and Deathrun is installed at runtime via pure-BCL `AppDomain` providers — zero compile-time cross-mod DLL dependencies. Holding **`[Shift+F2]`** passes straight through `ConnectPanel.Update()` to vanilla Valheim's network/ping diagnostics panel.
- **1-Click Variety Playlists, 36-Map Catalog & Custom Queues:** Launch **Classic Variety Night**, **Chaos Gauntlet**, **Social Deduction Night**, **Ragnarok & Ruin**, **Arcade Chaos Sprint**, or a custom multi-leg queue from `[F2]` or `/party`. Automatically skips any uninstalled mod with a clear host notice and **runtime-activates `ValheimTTT` directly on `PartyWorld`** (and cleanly deactivates it afterward) with **zero world swapping**!
- **10-Second Bifrost Intermission Snapshot-Restore Barrier & 3-Card Map/Twist Vote:** Between every playlist leg, enforces a safe barrier confirming `"ValheimPartyMods.ActiveGamemode" == null` and human inventory restoration / sky-arena exit (`Y < 4500m`, `6s` safety cap) before starting the next leg — while players view live standings (`EaseOutBack` animations) and vote **`[1]` / `[2]` / `[3]`** on 3 Next-Leg Map/Twist Cards across all **36** built-in maps (`>= 3` per submode).
- **`/party doctor` Preflight Diagnostics & Comeback Viking Crowns:** Run **`/party doctor`** (or `[F2]` Tab 4) to diff every connected client's 5-mod versions, TTT `WorldActivationMode`, and admin permissions via `PHUB_PreflightPing` / `PHUB_PreflightReport`. Tracks human-only **Viking Crowns** (`+3` Win/1st, `+2` 2nd–3rd/Winning Team, `+1` Participation, `+1` stackable Round MVP bonus) with admin-synced comeback rules (**`FinalLegDoubleCrowns`** `2×` final leg on `3+`-leg playlists & **`CrownLeaderBounty`** `+1` Crown for dethroning `#1`), persisted atomically to `BepInEx/config/ValheimPartyHub/PartyNightStandings.json`, plus a zero-ZDO floating 3D Golden Viking Crown above the `#1` All-Night Leader in the survival hub.
- **3-Beat Victory Podium Choreography & XSS-Safe HTML/Markdown Recaps:** Concludes every Party Night with a 3-Beat **Victory Podium Ceremony** triggering CIL-verified Valheim 1.0 `Player.StartEmote` celebrations (`roar`, `cheer`, `flex`, `dance`, `toast`, `bow`) with zero spawned ZDOs, and auto-exports self-contained offline **HTML (with inline `<svg>` crests) & Discord Markdown Party Night Recaps** (`PartyNight-YYYY-MM-DD_HHmmss.html` / `.md`).

---

## 5-Mod Suite Lineup & Coexistence Matrix — Install All 5 Together!

**Valheim Party Hub (`v1.1.0`)**, **Valheim Prop Hunt (`v1.7.0`)**, **Valheim TTT (`v3.6.0`)**, **Valheim Flood (`v1.2.0`)**, and **Valheim Deathrun (`v1.2.0`)** run side-by-side in the **exact same r2modman/Gale profile or dedicated server** with **zero DLL swapping**, **zero hotkey collisions**, **zero 2D zone/ZDO overlap**, **zero RPC/ZDO prefix conflicts**, and **zero permanent world or character corruption**:

| Mod | Version | BepInEx GUID | Mutex Token | Host Menu & Chat | Quadrant & Sky Coordinates | RPC / ZDO Prefix | Hotkeys | Core Highlights & Isolation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **[Valheim Party Hub](./valheim-party-hub/)** | **`v1.1.0`** | `com.nharder.valheimpartyhub` | *(Coordinator — reads mutex)* | **`[F2]`** (`[Shift+F2]` vanilla) / `/party` | **None (`0` arenas, `0` ZDOs)** | `PHUB_*` / **None (`0` ZDOs)** | **1** | 1-click Variety Playlists (incl. **Ragnarok & Ruin** & **Arcade Chaos Sprint**), 36-map 3-Card Vote (`[1]/[2]/[3]`), `/party doctor` Preflight Diagnostics, Comeback Crowns (`FinalLegDoubleCrowns`, `CrownLeaderBounty`), zero-ZDO floating Leader Crown, 3-Beat Victory Podium (`roar`/`cheer`/`flex`/`dance`/`toast`/`bow`), XSS-safe HTML/MD Recaps, runtime TTT activation on `PartyWorld`. |
| **[Valheim Prop Hunt](./valheim-prop-hunt/)** | **`v1.7.0`** | `com.nharder.valheimprophunt` | `"PropHunt"` | **`[F4]`** / `/ph` | **NE** `(4096, 5600, 4096)` | `PH_*` / `ph_*` | **12** | **12 modes** (incl. **Guess Who** v2 crowd realism & ambient villager life), **9 sky arenas** (incl. `DeepNorthMeadhall`), AI 2.0 (`VisEquipment` + `Y=5600m` Sky NavMesh + verified Valheim 1.0 animations), network-synced 360° squash-stretch taunt + 3-echo Mirage Swap, `PropHuntIconAtlas`, `MusicMan` + `128×128` Tactical Radar, **4 Valheim 1.0 twists**, Live Balance Studio (`PropHuntBalance.json`). |
| **[Valheim TTT](./valheim-ttt/)** | **`v3.6.0`** | `com.valheimttt.mod` | `"TTT"` | **`[F6]`** / `/ttt` | **SW** `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)` | `TTT_*` / `ttt_*` | **10** | Native `2458/UDP` Opus 3D proximity + Traitor radio voice, **8 sky arenas** (incl. `DeepNorthBastion`, `SunkenCatacombs`), **42-sprite `TttIconAtlas`** (`0` vanilla `m_icons` collisions), **25-item shop & 40+ weapons/siege gadgets** w/ distinct animations & Pocket Portal swirl / C4 sparks, AI 2.0 + synced bot emotes + zero-RDM `TttBotSuspicionEngine`, `MusicMan` + `128×128` Tactical Radar, **4 Valheim 1.0 twists**, **`0` unauthorized `zdo.Set(`**. |
| **[Valheim Flood](./valheim-flood/)** | **`v1.2.0`** | `com.nharder.valheimflood` | `"Flood"` | **`[F7]`** / `/flood` | **NW** `(-4096, 5600, 4096)` (+ NW deep-ocean locator) | `VF_*` / `vf_*` | **4** | **Classic Flood** (**6 Sky Basins** incl. `DeepNorthIceFjord`, `SunkenSwampCrypts`, `PlainsFulingLagoon`), **Team Flood**, **Drakkar Ship Wars** (4-zone Hull/Mast/Rudder/Powder Keg + recoiling Catapults & hull heel), **`RagnarokArmada`** (5-wave co-op naval horde survival), **Practice Dockyard**, AI 2.0 (`VisEquipment` + cut-vertex `RaftTargetSelector` + 3-role Drakkar crew), `FloodIconAtlas`, 1-click Starter Rafts, `/flood capture`, Tactical Radar, **6 Naval Twists**. |
| **[Valheim Deathrun](./valheim-deathrun/)** | **`v1.2.0`** | `com.nharder.valheimdeathrun` | `"Deathrun"` | **`[F8]`** / `/dr` | **SE** `(4096, 5600, -4096)` | `DR_*` / `dr_*` | **4** | **13 courses/arenas** (**5** Loki's Gauntlet, **4** Draugr Barricade Siege w/ Valkyrie extraction beam, **4** carved Derby/Spleef/Potato grids), **`RunicSpleef`** (`0.55s` crumbling 363-tile grid + Frost-Pick `[L]` / Basalt `[;]`), **`HotPotato`** (overhead spinning Surtling Core + `[L]` tag / `[;]` Smoke Juke Dash), **Knockback Derby**, AI 2.0 (`LokiTrapPredictor`, Runners, `DerbyBotBrain`, Einherjar guards), `DeathrunIconAtlas`, `/dr capture`, 6-DOF spectator, `2.5s` killcam, `10 Hz` PB Ghost Wisp. |
| **Suite Total** | **`v1.1.0` (5 Mods)** | **5 Unique GUIDs** | **Pure-BCL `AppDomain` Bus** | **`F2 / F4 / F6 / F7 / F8`** | **4 Quadrants (`>= 8,192m`) + `0`-ZDO Hub** | **5 Disjoint RPC / 4+0 ZDO** | **31** | **36 maps**, **`5,200+` tests** (`Mono.Cecil 0.11.6` + `tests/ValheimPartySuite.IntegrationTests`), **6 `256×256` crests**, verified by `scripts/verify-coexistence.py`; switch gamemodes seamlessly on one server with zero world restarts. |

---

## Phase-3 Highlights (`Suite v1.1.0`)

1. **36 Built-In Maps Across 4 Gamemode Mods (`>= 3` Per Submode):**
   - Added **14 new biome-themed maps** spanning Valheim 1.0 **Deep North**, **Ashlands**, **Mistlands**, **Swamp**, and **Plains**: `PropHunt` (**9** arenas incl. `DeepNorthMeadhall`), `TTT` (**8** arenas incl. `DeepNorthBastion` & `SunkenCatacombs`), `Flood` (**6** Sky Basins incl. `DeepNorthIceFjord`, `SunkenSwampCrypts`, `PlainsFulingLagoon`), and `Deathrun` (**13** courses/arenas: **5** Gauntlet, **4** Siege with verified continuous causeways, **4** carved Derby/Spleef/HotPotato grids).
   - Fixed Valheim 1.0 prefab case-sensitivity aliases (`Piece_grausten_*` capital `P` & `woodwall` -> `wood_wall`) across `ValheimFlood` and `ValheimDeathrun`.
2. **Valheim 1.0 Animations, 42-Sprite `TttIconAtlas` & 6 Cohesive `4×-SSAA` `256×256` Crests:**
   - Fixed CIL-audited Valheim 1.0 `Animator` & `Emotes` traps across all 5 mods (`"onground"` -> `"onGround"`, exact attack chain triggers `"swing_longsword0"` / `"knife_stab0"` / `"throw_bomb"` / `"swing_hammer"`, `animator.fireEvents = false` on stripped mythic puppets, and replacing non-existent `"clap"` with verified Valheim 1.0 emotes `roar`, `cheer`, `flex`, `dance`, `toast`, `bow`).
   - Added **42 unique `4×-SSAA` `64×64` procedural `Sprite`s** in `TttIconAtlas` (eliminating all 30 vanilla `m_icons` collisions) plus headless-guarded icon atlases in `PropHunt`, `Flood`, `Deathrun`, and `PartyHub`, and generated **6 pairwise-distinct `4×-SSAA` `256×256` Thunderstore crests** via `scripts/generate-suite-icons.py` — including a dedicated **5-Gem Bifrost Suite Crest** (`assets/icon-all-in-one.png`) for `ValheimPartySuite-AllInOne-1.1.0.zip`.
   - Added rich gameplay & HUD visual life: TTT gadget actions, AI bot emotes, Pocket Portal swirl & C4 sparks; PropHunt `GuessWho` villager animations, 360° squash-stretch taunt & 3-echo Mirage Swap; Flood kneeling repair, recoiling Catapults & Drakkar heel roll; Deathrun pivoting levers, killcam Loki laugh, Spleef tile shake, HotPotato overhead `SurtlingCore` & golden Valkyrie extraction beam; PartyHub `EaseOutBack` intermission/tally motion, 3-Beat Podium Choreography & zero-ZDO floating 3D Leader Crown (`ActiveGamemode == null`).
3. **3 New Bonus Party Submodes (`0` New Hotkeys):**
   - **`RunicSpleef`** (`ValheimDeathrun`): `0.55s` crumbling 3-tier `363`-tile sky rink with Frost-Pick shove (`[L]`) and Basalt clutch rescue pads (`[;]`).
   - **`HotPotato`** (`ValheimDeathrun`): escalating-fuse `Cursed Surtling Core` overhead bomb with `0.75s` pass-back immunity, `[L]` tag pass, and `[;]` Smoke Juke Dash.
   - **`RagnarokArmada`** (`ValheimFlood`): 5-wave cooperative Drakkar/Karve naval horde survival against Serpents, Draugr/Charred boarders, Bonemaw, Gjall, Fallen Valkyrie, and Leviathan with friendly AI Bosun/Gunner crew.
4. **`/party doctor`, Comeback Rules & XSS-Safe HTML/Markdown Recaps (`ValheimPartyHub v1.1.0`):**
   - **`/party doctor`** & `[F2]` Tab 4 Preflight Diagnostics (`PHUB_PreflightPing` / `PHUB_PreflightReport`) verify every peer's 5-mod version parity, TTT `WorldActivationMode`, and admin list before launch.
   - Admin-synced comeback mechanics: **`FinalLegDoubleCrowns`** (`2×` placement Crowns on the final leg of `3+`-leg playlists) and **`CrownLeaderBounty`** (`+1` Bounty Crown for dethroning the entering `#1` leader), plus 2 new curated playlists (**`"Ragnarok & Ruin"`** & **`"Arcade Chaos Sprint"`**).
   - Auto-exported self-contained offline **HTML (inline `<svg>`, zero external URLs, strict XSS escaping) & Discord Markdown Party Night Recaps**.
5. **`4,750+` Tests & 5-Mod Cross-DLL `AppDomain` Fuzz Harness (`tests/ValheimPartySuite.IntegrationTests`):**
   - Expanded `Flood`, `Deathrun`, and `PartyHub` test parity with seeded property fuzzers, malformed `ZPackage` decode fuzzers, and expanded `Mono.Cecil 0.11.6` CIL audits (`0` `Queue<T>`, `0` `"onground"`, `0` `"clap"`, `0` ZDO writes in PartyHub, `0` unauthorized `zdo.Set(` in TTT).
   - Added root **`tests/ValheimPartySuite.IntegrationTests`** executing **50+ randomized multi-leg 5-mod Party Night marathon simulations (`1,000+` transitions)** inside one shared `AppDomain` alongside a simultaneous **5-DLL static `Mono.Cecil 0.11.6` suite audit**.

---

## Phase-2 Highlights Across All 5 Mods

1. **Multiplayer Hardening & Survival-World Protection:**
   - **Minimap Fog-of-War Isolation:** All 4 gamemode mods patch `Minimap.UpdateExplore` while active so sky arenas at `(±4096, ±4096)` never stain your survival world map.
   - **Ephemeral Sky ZDOs (`zdo.Persistent = false`) & `SavedUtcTicks` Snapshots:** Arena pieces, props, rafts, traps, and decoys are marked non-persistent and swept on teardown; pre-match character snapshots stamp `SavedUtcTicks` staleness guards and block `Game.SavePlayerProfile(bool, bool)` / `Skills.OnDeath()` / `Player.CreateTombStone()` during matches.
   - **Dedicated & Listen-Server Sync Fixes:** Remote Guess Who villager disguises (`ph_gw_variant`), unified `TttCalloutCatalog` `[Z]` callouts + `JackalHunt` buttons/testers, `VF_RegisterPieceReq` O(1) raft sync + `SetLiquidLevel` sky swimming + Drakkar PvP/self-hull immunity, and `DR_TeleportPeer` + client `LokiTrapLever`/`LineRenderer` grapple ropes + zero-ZDO `363`-tile Derby bitmask sync.
2. **AI 2.0 (`VisEquipment` + `Y = 5600m` Sky NavMesh + Tactical Brains):**
   - Authentic zero-ZDO skinned Valheim 1.0 `VisEquipment` + `Animator` Viking bots across Prop Hunt, TTT, Flood, and Deathrun.
   - Guarded `SkyArenaPathfindingPatches` unlocking Recast NavMesh baking at `Y = 5600m` strictly inside active sky quadrants without touching survival world pathfinding.
   - Role-aware tactical brains: Guess Who v2 crowd routines & non-omniscient Seeker suspicion (`PropHunt`), zero-RDM evidence-driven `TttBotSuspicionEngine` + Detective/Traitor gadgets & ranged bows/arbalests (`TTT`), articulation cut-vertex `RaftTargetSelector` & 3-role Drakkar warship crews (`Flood`), and `LokiTrapPredictor`, physical Runner bots across all traps/finales, `DerbyBotBrain` danger-heatmaps, and solo `DraugrSiege` Einherjar Hearth-Guards (`Deathrun`).
3. **Audio, Dynamic `MusicMan`, Tactical Radar, Custom Capture & Spectator Polish:**
   - Dynamic `MusicMan` climax/tension stingers + `AudioMan.SetIndoor(true)` high-altitude sky wind suppression (cleanly restored on exit).
   - Zero-GC `4 Hz` `128×128` Tactical Minimap Radars with strict role/team privacy filtering.
   - Zero-JSON in-game custom map capture & sync (`/flood capture`, `/dr capture`), 1-click Starter Raft Blueprints, 6-DOF `GameCamera` spectator, `2.5s` multiplayer-safe killcam, `10 Hz` PB Ghost Wisp, and MatchOver Podium superlative awards.
4. **Authentic Valheim 1.0 Signature Twists:**
   - Biome- and Norse-authentic toggleable mechanics across every mod (Hearth Drying, Mirage Swap, Angry Beehives, Dvergr Ward Bell, Bifrost Pocket Portals, Gjall Tar Flask, Loki's Framing Vial, Leviathan Breach, Maelstrom Whirlpool, Boiling Scald Tide, Asksvin Lava Rodeo & Sky Joust, Siege Shield Dome Ward & Valkyrie Extraction, Mistlands Demister Leader-Draft) — all controllable via each mod's Live Balance Studio JSON and Host Menu.

---

## Coexistence Guarantees & Complete 31-Hotkey Isolation Table

Statically verified across all 5 mods by `scripts/verify-coexistence.py` and each mod's `Mono.Cecil 0.11.6` test suite:

- **Pure-BCL `AppDomain` Coordination Bus:** Zero cross-mod DLL dependencies. All 4 gamemode mods arbitrate exclusive match ownership via `"ValheimPartyMods.ActiveGamemode"`, register metadata + start/stop delegates in `"ValheimPartyMods.Providers"`, and emit human-only round summaries to `"ValheimPartyMods.OnRoundCompleted"` for `ValheimPartyHub`.
- **Strict 2D `(X, Z)` Spatial Isolation:** Because Valheim 1.0's `ZoneSystem.GetZone` ignores `Y`, all 4 primary arenas sit in opposite quadrants at `(±4096, 5600, ±4096)` — **`8,192m` (`128` zones)** between adjacent quadrants, **`11,585.2m` (`181` zones)** across diagonals, and **`5,792.6m` (`90.5` zones)** from `(0, 0)` spawn. `ValheimTTT`'s Holding cell `(5504, 5200, 5504)` is `1,991.2m` (`31.1` zones) NE of Prop Hunt, `ValheimFlood`'s deep-ocean locator searches strictly inside NW, and `ValheimPartyHub` spawns **`0` ZDOs**.

| Mod | Count | Default Hotkeys | Key Bindings Summary |
| --- | --- | --- | --- |
| **Valheim Party Hub (`v1.1.0`)** | **1** | `F2` | `F2` Party Night Command Center (Quick Launch, Variety Playlists, Viking Crowns, Preflight Doctor Tab, 31-Hotkey Reference); **`[Shift+F2]`** passes through untouched to vanilla Valheim `ConnectPanel` network diagnostics |
| **Valheim Prop Hunt (`v1.7.0`)** | **12** | `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U` | `F4` Menu & Balance Studio, `F3` Scoreboard, `G` Copy/Possess Prop / Guess Who Swap, `Q`/`E` Rotate Prop, `F` Lock Position, `T` Taunt (double-tap Hugin Bait), `X` Booby-Trap Decoy (`[Alt+X]` Loki's Mirage Swap), `C` Smoke Puff, `R` Seeker Echo Pulse, `K` Ankle-Biter Tackle, `U` Forsaken Surge |
| **Valheim TTT (`v3.6.0`)** | **10** | `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z` | `V` Proximity Voice PTT, `Y` Traitor Radio PTT, `M` Buy Menu, `B` Disguiser/Cloak, `I` TTT Inventory, `H` Drag Corpse, `J` Body Bag, `F6` Host Wizard & Balance Studio, `F1` Role Guide, `Z` Quick-Callout Wheel |
| **Valheim Flood (`v1.2.0`)** | **4** | `F7`, `N`, `O`, `P` | `F7` Host Menu & Balance Studio, `N` Haldor Gold Build & Weapon Shop (+ Starter Rafts), `O` Match Scoreboard, `P` Basalt Bomb (Flood) / Deck Plank Repair (Drakkar Ship Wars & Ragnarok Armada) |
| **Valheim Deathrun (`v1.2.0`)** | **4** | `F8`, `F9`, `L`, `;` | `F8` Host Setup & Live Balance Studio, `F9` Scoreboard & Speedrun PBs, `L` Context Action (Loki Trap Lever / Runner Grapple / Siege Barricade Repair / Derby MelonBomb / Spleef Frost-Pick Shove / HotPotato Tag Pass), `;` (`Semicolon`) Secondary Action (Spectator Cycle / Siege Undead Class / Derby & Spleef Clutch `BombLava` Save / HotPotato Smoke Juke Dash) |
| **Total Unique Suite Hotkeys** | **31** | **0 Collisions** | Leaves vanilla `W, A, S, D`, `Space`, `Tab`, `Esc`, `F5` (console), `F10–F12`, and `0–9` hotbar untouched (`[1]/[2]/[3]` map vote only activates during the 10s Bifrost Intermission overlay when chat/console are closed). |

---

## 1-Command Friend Onboarding (All-in-One Zip & `.r2z` Profile)

**Direct 1-Click GitHub Release Downloads (Latest):**
- **Offline All-in-One Zip (`ValheimPartySuite-AllInOne-1.1.0.zip`):** [Download Latest All-in-One Zip](https://github.com/NickHarder/valheim-mods/releases/latest/download/ValheimPartySuite-AllInOne-1.1.0.zip)
- **r2modman / Gale `.r2z` Profile (`ValheimPartyNight-Profile.r2z`):** [Download Latest `.r2z` Profile](https://github.com/NickHarder/valheim-mods/releases/latest/download/ValheimPartyNight-Profile.r2z)

All friends should run Valheim on **PC / Steam** with **`-crossplay` disabled** on the host or dedicated server.

Generate **both** shareable friend bundles locally in one command from the workspace root:

```bash
./scripts/party-mods.sh bundle-party-pack        # or: make bundle-party-pack
```

This emits two verified artifacts (with `.sha256` sidecars) into `./dist/`:

### Option A — 100% Offline All-in-One Zip (`dist/ValheimPartySuite-AllInOne-1.1.0.zip`) *(Works Today, Zero Upload Required)*

Download [`ValheimPartySuite-AllInOne-1.1.0.zip`](https://github.com/NickHarder/valheim-mods/releases/latest/download/ValheimPartySuite-AllInOne-1.1.0.zip) (or share your local `dist/ValheimPartySuite-AllInOne-1.1.0.zip` over Discord/Drive). In **r2modman** or **Gale**:
1. Create (or open) a Valheim profile with `denikson-BepInExPack_Valheim` (`5.4.2360`) and `ValheimModding-Jotunn` (`2.30.3`).
2. Click **Settings -> Import local mod -> Select `ValheimPartySuite-AllInOne-1.1.0.zip`**.
3. Click **Start modded** — all **5 mod DLLs** (`ValheimPartyHub`, `ValheimPropHunt`, `ValheimTTT`, `ValheimFlood`, `ValheimDeathrun`), the dedicated **5-Gem Bifrost Suite Crest**, and all **5 pre-configured coexistence `.cfg` files** (including `WorldActivationMode = TttWorldNamesOnly` and PartyHub `v1.1.0` comeback & `[F2]` defaults) are installed in one step!

### Option B — 1-Click r2modman / Gale Profile Import (`dist/ValheimPartyNight-Profile.r2z`) *(Thunderstore Profile)*

Once the 5 individual packages are published on Thunderstore, download [`ValheimPartyNight-Profile.r2z`](https://github.com/NickHarder/valheim-mods/releases/latest/download/ValheimPartyNight-Profile.r2z) (or share `dist/ValheimPartyNight-Profile.r2z`):
1. In **r2modman** or **Gale**, click **Import / Update -> Import new profile -> From file**.
2. Select **`ValheimPartyNight-Profile.r2z`**.
3. Click **Start modded** — automatically installs all 7 pinned packages (`BepInExPack_Valheim 5.4.2360`, `Jotunn 2.30.3`, `ValheimPropHunt 1.7.0`, `ValheimTTT 3.6.0`, `ValheimFlood 1.2.0`, `ValheimDeathrun 1.2.0`, `ValheimPartyHub 1.1.0`) along with all 5 `.cfg` files and all 4 Live Balance Studio JSON presets!

> **Note:** r2modman/Gale online *Profile Codes* do **not** include locally imported `.zip` mods; use **Option A** (`ValheimPartySuite-AllInOne-1.1.0.zip`) for offline sharing, **Option B** (`ValheimPartyNight-Profile.r2z`) for Thunderstore profile sharing, or **Option C** (`.\scripts\install-windows.ps1 -Mods All`) for direct Windows installation.

---

## 1-Command Setup & Tooling

### Root CLI (`scripts/party-mods.sh`) & `Makefile`

Every workspace command supports `--mod all|prophunt|ttt|flood|deathrun|partyhub` (or `MOD=all|prophunt|ttt|flood|deathrun|partyhub` in `make`):

```bash
# 1. Clone with all 5 mod submodules
git clone --recurse-submodules https://github.com/NickHarder/valheim-mods.git
cd valheim-mods

# 2. One-time Valheim 1.0 Managed DLL fetch (anonymous DepotDownloader, no Steam login)
./scripts/party-mods.sh setup                                 # or: make setup

# 3. Build Release DLLs, run all 5,200+ xUnit + Mono.Cecil + 5-mod integration tests, and package Thunderstore zips
./scripts/party-mods.sh build --mod all                       # or: make build MOD=all
./scripts/party-mods.sh test --mod all                        # or: make test MOD=all
./scripts/party-mods.sh package --mod all                     # or: make package MOD=all

# 4. Build both 5-mod friend onboarding bundles (AllInOne zip + .r2z profile + .sha256)
./scripts/party-mods.sh bundle-party-pack                     # or: make bundle-party-pack

# Target a single mod anytime:
./scripts/party-mods.sh build --mod partyhub                  # or: make build MOD=partyhub
./scripts/party-mods.sh test --mod deathrun                   # or: make test MOD=deathrun

# 5. Run the full 5-mod coexistence & bundle parity audit (31 hotkeys, 4 quadrants + 0-ZDO Hub, RPC/ZDO/bus, 5 zips + bundles)
./scripts/party-mods.sh verify-coexistence                    # or: make verify-coexistence

# 6. Dry-run Thunderstore publish readiness across all 5 mods
./scripts/party-mods.sh publish-thunderstore --mod all --dry-run  # or: make publish-thunderstore MOD=all DRY_RUN=1

# 7. Stage a Linux/Windows dedicated server directory with all 5 mods + Jotunn + starter configs
./scripts/party-mods.sh stage-server ./server-config/bepinex --mod all --force
                                                              # or: make stage-server TARGET=./server-config/bepinex MOD=all FORCE=1
```

> Requires [`DepotDownloader`](https://github.com/SteamRE/DepotDownloader) (`brew tap steamre/tools && brew install depotdownloader` on macOS) for `./scripts/party-mods.sh setup` / `./scripts/fetch-valheim-managed.sh`.

### macOS Non-Destructive Modded Launcher

Launch Valheim on macOS with an isolated BepInEx profile containing all 5 mods (or any single mod) without modifying your base Steam installation:

```bash
# Launch macOS Valheim with all 5 party mods staged cleanly:
./scripts/party-mods.sh launch-macos --mod all                # or: make launch-macos MOD=all

# Dry-run verification of staged DLLs, Jotunn, and launch arguments:
./scripts/party-mods.sh launch-macos --mod all --dry-run      # or: make launch-macos MOD=all DRY_RUN=1

# Rebuild + refresh profile before launching a specific mod:
./scripts/party-mods.sh launch-macos --mod partyhub --build --refresh
```

### Windows 1-Click Installer (`scripts/install-windows.ps1`)

Auto-discovers active **r2modman** / **Gale** profiles or Steam Valheim, installs/updates all 5 mods or any individual mod with SHA-256 verification, and writes non-destructive starter coexistence configs (including `com.nharder.valheimpartyhub.cfg`) on PowerShell 5.1+ or 7:

```powershell
# Install/update ALL 5 mods (PartyHub v1.1.0, PropHunt v1.7.0, TTT v3.6.0, Flood v1.2.0, Deathrun v1.2.0):
.\scripts\install-windows.ps1 -Mods All

# Or install/update a single mod:
.\scripts\install-windows.ps1 -Mods PartyHub
.\scripts\install-windows.ps1 -Mods PropHunt
.\scripts\install-windows.ps1 -Mods TTT
.\scripts\install-windows.ps1 -Mods Flood
.\scripts\install-windows.ps1 -Mods Deathrun
```

### Turnkey 5-Mod Docker Dedicated Server

Launch a ready-to-play headless Valheim 1.0 dedicated server running **all 5 mods together** (`-crossplay` disabled, UDP `2456–2458` exposed for game traffic + `ValheimTTT` 3D Opus proximity & Traitor radio voice). Hosts can launch **Prop Hunt, Flood, Deathrun, AND ValheimTTT directly on `PartyWorld`** via `[F2]` / `/party` without changing `WORLD_NAME`:

```bash
# 1. Stage Jotunn + all 5 plugin DLLs + all 5 starter BepInEx configs into ./server-config/bepinex
#    (mounted at /config/bepinex in lloesche/valheim-server with BEPINEX=true):
./scripts/party-mods.sh stage-server ./server-config/bepinex --mod all

# 2. (Optional for external NAT / internet play) Set VoicePublicHost in:
#    ./server-config/bepinex/config/com.valheimttt.mod.cfg
#    and add host SteamID64s (one per line) to ./server-config/adminlist.txt

# 3. Forward UDP 2456-2458 and start the container:
docker compose up -d
docker compose logs -f valheim-party
```

Staged server plugins & configs under `./server-config/bepinex/`:
- `plugins/Jotunn/Jotunn.dll`
- `plugins/ValheimPartyHub/ValheimPartyHub.dll` + `config/com.nharder.valheimpartyhub.cfg`
- `plugins/ValheimPropHunt/ValheimPropHunt.dll` + `config/com.nharder.valheimprophunt.cfg`
- `plugins/ValheimTTT/ValheimTTT.dll` + `config/com.valheimttt.mod.cfg` (`WorldActivationMode = TttWorldNamesOnly`)
- `plugins/ValheimFlood/ValheimFlood.dll` + `config/com.nharder.valheimflood.cfg`
- `plugins/ValheimDeathrun/ValheimDeathrun.dll` + `config/com.nharder.valheimdeathrun.cfg`

---

## Workspace Map

| Path | Repository / Purpose |
| --- | --- |
| [`valheim-party-hub/`](./valheim-party-hub/) | **Valheim Party Hub `v1.1.0`** ([`NickHarder/valheim-party-hub`](https://github.com/NickHarder/valheim-party-hub)) — Zero-ZDO 5th coordinator mod (`[F2]`, `[Shift+F2]` vanilla `ConnectPanel` pass-through, `/party`, `PHUB_*` RPCs), 1-click Variety Playlists (incl. **Ragnarok & Ruin** & **Arcade Chaos Sprint**), 36-map 3-Card Vote, `/party doctor` Preflight Diagnostics, Comeback Crowns (`FinalLegDoubleCrowns`, `CrownLeaderBounty`), zero-ZDO floating 3D Leader Crown, 3-Beat Victory Podium Choreography, and XSS-safe HTML/MD Party Night Recaps. |
| [`valheim-prop-hunt/`](./valheim-prop-hunt/) | **Valheim Prop Hunt `v1.7.0`** ([`NickHarder/valheim-prop-hunt`](https://github.com/NickHarder/valheim-prop-hunt)) — **12 modes** (incl. **Guess Who** v2 ambient crowd life), **9 sky arenas** (incl. `DeepNorthMeadhall`), AI 2.0 (`VisEquipment` + Sky NavMesh + Valheim 1.0 animations), 360° squash-stretch taunt + 3-echo Mirage Swap, `PropHuntIconAtlas`, `MusicMan` + `128×128` Tactical Radar, **4 Valheim 1.0 twists**, Live Balance Studio (`PropHuntBalance.json`), `PartyHubBridge`, NE `(4096, 5600, 4096)`. |
| [`valheim-ttt/`](./valheim-ttt/) | **Valheim TTT `v3.6.0`** ([`NickHarder/valheim-ttt`](https://github.com/NickHarder/valheim-ttt)) — Trouble in Terrorist Town with native `2458/UDP` Opus proximity + Traitor radio voice, **8 sky arenas** (incl. `DeepNorthBastion`, `SunkenCatacombs`), **42-sprite `TttIconAtlas`** (`0` vanilla `m_icons` collisions), **25-item shop & 40+ weapons/siege gadgets**, AI 2.0 + synced bot emotes + zero-RDM `TttBotSuspicionEngine`, `MusicMan` + Tactical Radar, **4 Valheim 1.0 twists**, `WeaponAndGadgetBalance.json`, `PartyHubBridge` runtime activation, SW `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)`, **`0` unauthorized `zdo.Set(`**. |
| [`valheim-flood/`](./valheim-flood/) | **Valheim Flood `v1.2.0`** ([`NickHarder/valheim-flood`](https://github.com/NickHarder/valheim-flood)) — **Classic Flood** (**6 Sky Basins**), **Team Flood**, **Drakkar Ship Wars** (recoiling Catapults & hull heel), **`RagnarokArmada`** (5-wave co-op naval horde survival), **Practice Dockyard**, AI 2.0 (`VisEquipment` + Sky NavMesh + cut-vertex `RaftTargetSelector` + 3-role Drakkar crew), `FloodIconAtlas`, 1-click Starter Rafts, `/flood capture` Custom Harbors, Tactical Radar, **6 Naval Twists**, `FloodBalance.json`, `PartyHubBridge`, `[F7]` / `/flood`, NW `(-4096, 5600, 4096)`. |
| [`valheim-deathrun/`](./valheim-deathrun/) | **Valheim Deathrun `v1.2.0`** ([`NickHarder/valheim-deathrun`](https://github.com/NickHarder/valheim-deathrun)) — **13 courses/arenas** (**5** Loki's Gauntlet, **4** Draugr Barricade Siege w/ Valkyrie extraction beam, **4** carved Derby/Spleef/Potato grids), **`RunicSpleef`**, **`HotPotato`**, **Knockback Derby**, AI 2.0 (`VisEquipment` + Sky NavMesh + `LokiTrapPredictor` + physical Runners + `DerbyBotBrain` + Einherjar guards), `DeathrunIconAtlas`, `/dr capture`, 6-DOF spectator, `2.5s` killcam, `10 Hz` PB Ghost Wisp, `DeathrunBalance.json`, `PartyHubBridge`, `[F8]` / `/dr`, SE `(4096, 5600, -4096)`. |
| [`tests/ValheimPartySuite.IntegrationTests/`](./tests/ValheimPartySuite.IntegrationTests/) | Root `net8.0` **5-mod cross-DLL `AppDomain` marathon fuzz harness** (`50+` multi-leg scenarios / `1,000+` transitions across all 5 mods' real bridges, mutex, barrier, ledger & recaps) + simultaneous **5-DLL static `Mono.Cecil 0.11.6` suite audit**. |
| [`plans/`](./plans/) | Phase-1, Phase-2 & Phase-3 architecture roadmaps and engineering specifications: [`MASTER_ROADMAP.md`](./plans/MASTER_ROADMAP.md), [`MASTER_ROADMAP_PHASE2.md`](./plans/MASTER_ROADMAP_PHASE2.md), [`MASTER_ROADMAP_PHASE3.md`](./plans/MASTER_ROADMAP_PHASE3.md), [`01`](./plans/01_HARDENING_LIVE_BALANCE_AND_GUESS_WHO.md)–[`07`](./plans/07_VALHEIM_PARTY_HUB_AND_FRIEND_BUNDLE.md), [`08`](./plans/08_MAP_AND_BIOME_EXPANSION_PACK.md), [`09`](./plans/09_ANIMATIONS_ICONS_AND_VISUAL_IDENTITY.md), [`10`](./plans/10_BONUS_SUBMODES_PARTY_DOCTOR_AND_RECAPS.md), [`11`](./plans/11_CROSS_MOD_FUZZ_HARNESS_AND_RELEASE.md). |
| [`assets/icon-all-in-one.png`](./assets/icon-all-in-one.png) | Dedicated `4×-SSAA` `256×256` **5-Gem Bifrost Suite Crest** packaged into `ValheimPartySuite-AllInOne-1.1.0.zip` (distinct SHA-256 from all 5 individual mod crests). |
| [`scripts/party-mods.sh`](./scripts/party-mods.sh) | Unified 5-mod CLI for `setup`, `build`, `test` (all 5 mod suites + `ValheimPartySuite.IntegrationTests`), `package`, `bundle-party-pack`, `verify-coexistence`, `publish-thunderstore`, `launch-macos`, and `stage-server` (`--mod all\|prophunt\|ttt\|flood\|deathrun\|partyhub`). |
| [`scripts/generate-suite-icons.py`](./scripts/generate-suite-icons.py) | Deterministic `4×-SSAA` `256×256` RGBA PNG crest generator producing all 6 cohesive Thunderstore & All-in-One suite icons. |
| [`scripts/build-party-bundle.py`](./scripts/build-party-bundle.py) | Zero-dependency Python 3 friend bundler emitting verified `dist/ValheimPartySuite-AllInOne-1.1.0.zip` and `dist/ValheimPartyNight-Profile.r2z` (+ `.sha256` sidecars). |
| [`scripts/verify-coexistence.py`](./scripts/verify-coexistence.py) | Automated 5-mod coexistence & bundle parity auditor (31 unique hotkeys, 4 quadrants + `0`-ZDO PartyHub, `PH_*`/`TTT_*`/`VF_*`/`DR_*`/`PHUB_*` RPCs, ZDO namespaces, pure-BCL `AppDomain` bus, 5 Thunderstore zips + distinct `AllInOne` icon + friend bundles + 5-DLL staging parity). |
| [`scripts/install-windows.ps1`](./scripts/install-windows.ps1) | Windows 1-click installer (`v1.3`) for r2modman, Gale, or direct Steam installs (`-Mods All \| PropHunt \| TTT \| Flood \| Deathrun \| PartyHub`) with SHA-256 verification and `v1.1.0` starter configs. |
| [`scripts/fetch-valheim-managed.sh`](./scripts/fetch-valheim-managed.sh) | One-time anonymous `DepotDownloader` script fetching live Valheim 1.0 Managed DLLs (`AppID 896660` / `Depot 896662`) into `.valheim-server/`. |
| [`Makefile`](./Makefile) | Convenience wrapper around `scripts/party-mods.sh` supporting `MOD=all\|prophunt\|ttt\|flood\|deathrun\|partyhub` and `make bundle-party-pack`. |
| [`docker-compose.yml`](./docker-compose.yml) | Turnkey 5-mod dedicated server stack (`Suite v1.1.0`, `2456–2458/UDP`, BepInEx enabled, `-crossplay` disabled). |
| [`RESEARCH.md`](./RESEARCH.md) | Authoritative Valheim 1.0 technical research, NuGet pin matrix, verified 1.0 API breaking-change table, and shared engine patterns. |
| [`AGENTS.md`](./AGENTS.md) | Always-on engineering rules, Valheim 1.0 API guardrails, and mandatory build/`Mono.Cecil` verification gates. |
