# Valheim 1.0 Party Gamemodes Suite

Workspace hub for the complete **4-Mod Valheim 1.0 Party Gamemodes Suite** engineered for PC/Steam friend groups (`Unity 6000.0.x` Mono, `-crossplay` disabled, `BepInExPack_Valheim 5.4.2360`, `JotunnLib 2.30.3`, `HarmonyX 2.10.2`).

All four mods share a single anonymous Valheim 1.0 Managed DLL cache, identical `net48` headless build tooling, **`4,275` passing automated tests** (including full `Mono.Cecil 0.11.6` Valheim 1.0 Harmony & CIL audits), **30 unique zero-overlap hotkeys**, **4 isolated 2D quadrants (`>= 8,192m` apart)**, a single shared **`"ValheimPartyMods.ActiveGamemode"`** AppDomain mutex (`"PropHunt"`, `"TTT"`, `"Flood"`, `"Deathrun"`), and **turnkey 1-command 4-mod setup**.

---

## 4-Mod Suite Lineup & Coexistence Matrix — Install All 4 Together!

**Valheim Prop Hunt (`v1.5.0`)**, **Valheim TTT (`v3.4.0`)**, **Valheim Flood (`v1.0.0`)**, and **Valheim Deathrun (`v1.0.0`)** run side-by-side in the **exact same r2modman/Gale profile or dedicated server** with **zero DLL swapping**, **zero hotkey collisions**, **zero 2D zone/ZDO overlap**, **zero RPC/ZDO prefix conflicts**, and **zero permanent world or character corruption**:

| Mod | Version | BepInEx GUID | Mutex Token | Host Menu & Chat | Quadrant & Sky Coordinates | RPC / ZDO Prefix | Verified Tests | Core Highlights & Isolation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **[Valheim Prop Hunt](./valheim-prop-hunt/)** | **`v1.5.0`** | `com.nharder.valheimprophunt` | `"PropHunt"` | **`[F4]`** / `/ph` | **NE** `(4096, 5600, 4096)` | `PH_*` / `ph_*` | **`397` passing** (`0` errors, `0` DLL warnings) | **12 modes** (10 competitive incl. **Guess Who** crowd stealth + 2 solo practice), **8 sky arenas**, Live Balance Studio (`PropHuntBalance.json` + `/ph profile`), AI Seeker & Hider bots; crash-safe snapshots & ephemeral sky ZDOs. |
| **[Valheim TTT](./valheim-ttt/)** | **`v3.4.0`** | `com.valheimttt.mod` | `"TTT"` | **`[F6]`** / `/ttt` | **SW** `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)` | `TTT_*` / `ttt_*` | **`3,820` passing** (`0` warnings/errors, `0` unauthorized `zdo.Set(`) | Trouble in Terrorist Town with native `2458/UDP` Opus proximity + Traitor radio voice, **40+ items & Valheim siege gadgets**, Live Balance Studio (`WeaponAndGadgetBalance.json` + `/ttt profile`), dynamic anti-cheat ceilings; dormant by default (`WorldActivationMode = TttWorldNamesOnly`). |
| **[Valheim Flood](./valheim-flood/)** | **`v1.0.0`** | `com.nharder.valheimflood` | `"Flood"` | **`[F7]`** / `/flood` | **NW** `(-4096, 5600, 4096)` (+ NW deep-ocean locator) | `VF_*` / `vf_*` | **`32` passing** (`0` warnings/errors) | **Classic Flood** (Build-a-Raft with server-authoritative BFS buoyancy graph), **Team Flood**, **Drakkar Ship Wars** (NW deep-ocean 4-zone Hull/Mast/Rudder/Powder Keg + kinematic broadside Catapults), **Practice Dockyard** with AI rival rafts, **3 embedded basins**, `FloodBalance.json` Live Balance Studio. |
| **[Valheim Deathrun](./valheim-deathrun/)** | **`v1.0.0`** | `com.nharder.valheimdeathrun` | `"Deathrun"` | **`[F8]`** / `/dr` | **SE** `(4096, 5600, -4096)` | `DR_*` / `dr_*` | **`26` passing** (`0` warnings/errors) | **Loki's Gauntlet** (6 Valheim 1.0 trap archetypes, native `GrapplingPoint` & `m_iceShoes`, 4 Finale Duels, Speedrun PBs, AI bots), **Draugr Barricade Siege** (`60s` Fortify / `180s` Midnight Storm 4-wave + 4 Playable Undead classes / `25s` Extraction), **Ice-Skate & Basalt Knockback Derby** (`BombSiege` MelonBombs + `BombLava` saves), **5 embedded courses**, `DeathrunBalance.json` Live Balance Studio. |
| **Suite Total** | **4 Mods** | **4 Unique GUIDs** | **`"ValheimPartyMods.ActiveGamemode"`** | **`F4 / F6 / F7 / F8`** | **4 Quadrants (`>= 8,192m` / `128` zones apart)** | **4 Disjoint Prefixes** | **`4,275` passing** | Full `Mono.Cecil 0.11.6` Valheim 1.0 Harmony & CIL audits; switch gamemodes live on one server without restarting or swapping profiles. |

### Coexistence Guarantees (Statically Verified by `scripts/verify-coexistence.py`)

- **AppDomain Gamemode Mutex**: All four mods arbitrate exclusive match ownership via `AppDomain.CurrentDomain.GetData/SetData("ValheimPartyMods.ActiveGamemode")` using tokens `"PropHunt"`, `"TTT"`, `"Flood"`, and `"Deathrun"`. Attempting to start a second gamemode while another is running cleanly rejects the start and reports the active mode.
- **Strict 2D `(X, Z)` Spatial Isolation**: Because Valheim 1.0's `ZoneSystem.GetZone` is strictly 2D (`Y` is ignored), all four primary arenas live in opposite quadrants at `(±4096, 5600, ±4096)` — **`8,192m` (`128` zones)** between adjacent quadrants, **`11,585.2m` (`181` zones)** across diagonals, and **`5,792.6m` (`90.5` zones)** from `(0, 0)` world spawn. `ValheimTTT`'s Holding cell `(5504, 5200, 5504)` sits **`1,991.2m` (`31.1` zones)** NE of Prop Hunt, and `ValheimFlood`'s *Drakkar Ship Wars* deep-ocean locator searches strictly inside the NW quadrant.
- **Zero World & Character Corruption**: Every mod takes a pre-match character/inventory snapshot, blocks `Game.SavePlayerProfile(bool, bool)` / `Skills.OnDeath()` / `Player.CreateTombStone()` during matches, performs zero terrain edits, and sweeps all ephemeral arena ZDOs on round end, abort, or server startup.

### Complete 30-Hotkey Isolation Table (Zero Overlap — 0 Collisions)

| Mod | Count | Default Hotkeys | Key Bindings Summary |
| --- | --- | --- | --- |
| **Valheim Prop Hunt (`v1.5.0`)** | **12** | `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U` | `F4` Menu & Balance Studio, `F3` Scoreboard, `G` Copy/Possess Prop, `Q`/`E` Rotate Prop, `F` Lock Position, `T` Taunt, `X` Booby-Trap Decoy, `C` Smoke Puff, `R` Seeker Echo Pulse, `K` Ankle-Biter Tackle, `U` Forsaken Surge |
| **Valheim TTT (`v3.4.0`)** | **10** | `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z` | `V` Proximity Voice PTT, `Y` Traitor Radio PTT, `M` Buy Menu, `B` Disguiser/Cloak, `I` TTT Inventory, `H` Drag Corpse, `J` Body Bag, `F6` Host Wizard & Balance Studio, `F1` Role Guide, `Z` Quick-Callout Wheel |
| **Valheim Flood (`v1.0.0`)** | **4** | `F7`, `N`, `O`, `P` | `F7` Host Menu & Balance Studio, `N` Haldor Gold Build & Weapon Shop, `O` Match Scoreboard, `P` Basalt Bomb (Flood) / Deck Plank Repair (Drakkar Ship Wars) |
| **Valheim Deathrun (`v1.0.0`)** | **4** | `F8`, `F9`, `L`, `;` | `F8` Host Setup & Live Balance Studio, `F9` Scoreboard & Speedrun PBs, `L` Context Action (Loki Trap Lever / Runner Grapple / Siege Barricade Repair / Derby MelonBomb), `;` (`Semicolon`) Secondary Action (Spectator Cycle / Siege Undead Class / Derby Clutch `BombLava` Save) |
| **Total Unique Suite Hotkeys** | **30** | **0 Collisions** | Leaves vanilla `W, A, S, D`, `Space`, `Tab`, `Esc`, `F2`, `F5` (console), `F10–F12`, and `0–9` hotbar untouched. |

---

## 1-Command Setup & Tooling

### Root CLI (`scripts/party-mods.sh`) & `Makefile`

Every workspace command supports `--mod all|prophunt|ttt|flood|deathrun` (or `MOD=all|prophunt|ttt|flood|deathrun` in `make`):

```bash
# 1. Clone with all 4 mod submodules
git clone --recurse-submodules https://github.com/NickHarder/valheim-mods.git
cd valheim-mods

# 2. One-time Valheim 1.0 Managed DLL fetch (anonymous DepotDownloader, no Steam login)
./scripts/party-mods.sh setup                                 # or: make setup

# 3. Build Release DLLs, run all 4,275 xUnit + Mono.Cecil tests, and package Thunderstore zips
./scripts/party-mods.sh build --mod all                       # or: make build MOD=all
./scripts/party-mods.sh test --mod all                        # or: make test MOD=all
./scripts/party-mods.sh package --mod all                     # or: make package MOD=all

# Target a single mod anytime:
./scripts/party-mods.sh build --mod flood                     # or: make build MOD=flood
./scripts/party-mods.sh test --mod deathrun                   # or: make test MOD=deathrun

# 4. Run the full 4-mod coexistence & release parity audit (30 hotkeys, 4 quadrants, RPC/ZDO/mutex, 4 zips)
./scripts/party-mods.sh verify-coexistence                    # or: make verify-coexistence

# 5. Dry-run Thunderstore publish readiness across all 4 mods
./scripts/party-mods.sh publish-thunderstore --mod all --dry-run  # or: make publish-thunderstore MOD=all DRY_RUN=1

# 6. Stage a Linux/Windows dedicated server directory with all 4 mods + Jotunn + starter configs
./scripts/party-mods.sh stage-server ./server-data/BepInEx --mod all --force
                                                              # or: make stage-server TARGET=./server-data/BepInEx MOD=all FORCE=1
```

> Requires [`DepotDownloader`](https://github.com/SteamRE/DepotDownloader) (`brew tap steamre/tools && brew install depotdownloader` on macOS) for `./scripts/party-mods.sh setup` / `./scripts/fetch-valheim-managed.sh`.

### macOS Non-Destructive Modded Launcher

Launch Valheim on macOS with an isolated BepInEx profile containing all 4 mods (or any single mod) without modifying your base Steam installation:

```bash
# Launch macOS Valheim with all 4 party mods staged cleanly:
./scripts/party-mods.sh launch-macos --mod all                # or: make launch-macos MOD=all

# Dry-run verification of staged DLLs, Jotunn, and launch arguments:
./scripts/party-mods.sh launch-macos --mod all --dry-run      # or: make launch-macos MOD=all DRY_RUN=1

# Rebuild + refresh profile before launching a specific mod:
./scripts/party-mods.sh launch-macos --mod deathrun --build --refresh
```

### Windows 1-Click Installer (`scripts/install-windows.ps1`)

Auto-discovers active **r2modman** / **Gale** profiles or Steam Valheim and installs/updates all 4 mods or any individual mod with SHA-256 verification (PowerShell 5.1+ or 7):

```powershell
# Install/update ALL 4 mods (ValheimPropHunt v1.5.0, ValheimTTT v3.4.0, ValheimFlood v1.0.0, ValheimDeathrun v1.0.0):
.\scripts\install-windows.ps1 -Mods All

# Or install/update a single mod:
.\scripts\install-windows.ps1 -Mods PropHunt
.\scripts\install-windows.ps1 -Mods TTT
.\scripts\install-windows.ps1 -Mods Flood
.\scripts\install-windows.ps1 -Mods Deathrun
```

### Turnkey 4-Mod Docker Dedicated Server

Launch a ready-to-play headless Valheim 1.0 dedicated server running **all 4 mods together** (`-crossplay` disabled, UDP `2456–2458` exposed for game traffic + `ValheimTTT` 3D Opus proximity & Traitor radio voice):

```bash
# 1. Stage Jotunn + all 4 plugin DLLs + all 4 starter BepInEx configs into ./server-data/BepInEx:
./scripts/party-mods.sh stage-server ./server-data/BepInEx --mod all

# 2. (Optional for external NAT / internet play) Set VoicePublicHost in:
#    ./server-data/BepInEx/config/com.valheimttt.mod.cfg
#    and add host SteamID64s (one per line) to ./server-config/adminlist.txt

# 3. Forward UDP 2456-2458 and start the container:
docker compose up -d
docker compose logs -f valheim-party
```

Staged server plugins & configs under `./server-data/BepInEx/`:
- `plugins/Jotunn/Jotunn.dll`
- `plugins/ValheimPropHunt/ValheimPropHunt.dll` + `config/com.nharder.valheimprophunt.cfg`
- `plugins/ValheimTTT/ValheimTTT.dll` + `config/com.valheimttt.mod.cfg` (`WorldActivationMode = TttWorldNamesOnly`)
- `plugins/ValheimFlood/ValheimFlood.dll` + `config/com.nharder.valheimflood.cfg`
- `plugins/ValheimDeathrun/ValheimDeathrun.dll` + `config/com.nharder.valheimdeathrun.cfg`

---

## Friend-Group Setup (r2modman / Gale & `.r2z` Sharing)

All friends should run Valheim on **PC / Steam** with **`-crossplay` disabled** on the host or dedicated server.

1. Create a fresh Valheim profile in **r2modman** or **Gale** with:
   - `denikson-BepInExPack_Valheim` `5.4.2360`
   - `ValheimModding-Jotunn` `2.30.3`
2. Install all 4 mods into that single profile via `.\scripts\install-windows.ps1 -Mods All`, or import the 4 local archives via **Settings -> Import local mod**:
   - `valheim-prop-hunt/dist/ValheimPropHunt-1.5.0.zip`
   - `valheim-ttt/dist/ValheimTTT-3.4.0.zip`
   - `valheim-flood/dist/ValheimFlood-1.0.0.zip`
   - `valheim-deathrun/dist/ValheimDeathrun-1.0.0.zip`
3. **1-Click Friend Sharing (`.r2z` Profile File)**:
   > **Tip:** r2modman/Gale **Profile Codes** do **not** include locally imported `.zip` mods! Instead, export your finished 4-mod profile via **Settings -> Export profile as a file** (`.r2z`) and send that single `.r2z` file to your friends. Everyone imports it in 1 click (**Import / Update -> Import new profile -> From file**) and gets BepInEx, Jötunn, all 4 mods, and matching configs automatically — or everyone can simply run `.\scripts\install-windows.ps1 -Mods All`.

---

## Workspace Map

| Path | Repository / Purpose |
| --- | --- |
| [`valheim-prop-hunt/`](./valheim-prop-hunt/) | **Valheim Prop Hunt `v1.5.0`** ([`NickHarder/valheim-prop-hunt`](https://github.com/NickHarder/valheim-prop-hunt)) — **12 modes** (10 competitive incl. **Guess Who** crowd stealth + 2 solo practice), **8 sky arenas**, Live Balance Studio (`PropHuntBalance.json` + `/ph profile` + `[F4]` steppers), AI Seeker & Hider bots, NE `(4096, 5600, 4096)`, crash-safe snapshots, and **`397` passing tests** (`0` errors, `0` DLL warnings). |
| [`valheim-ttt/`](./valheim-ttt/) | **Valheim TTT `v3.4.0`** ([`NickHarder/valheim-ttt`](https://github.com/NickHarder/valheim-ttt)) — Trouble in Terrorist Town with native `2458/UDP` Opus proximity + Traitor radio voice, **40+ items & Valheim siege gadgets**, Live Balance Studio (`WeaponAndGadgetBalance.json` + `/ttt profile` + `[F6]` steppers), dynamic anti-cheat ceilings, SW `(-4096, 5600, -4096)` + Holding `(5504, 5200, 5504)`, and **`3,820` passing tests** (`0` warnings/errors, `0` unauthorized `zdo.Set(`). |
| [`valheim-flood/`](./valheim-flood/) | **Valheim Flood `v1.0.0`** ([`NickHarder/valheim-flood`](https://github.com/NickHarder/valheim-flood)) — **Classic Flood** (Build-a-Raft with server-authoritative BFS buoyancy graph), **Team Flood**, **Drakkar Ship Wars** (NW deep-ocean 4-zone Hull/Mast/Rudder/Powder Keg + kinematic broadside Catapults), **Practice Dockyard** with AI rival rafts, **3 embedded basins**, `FloodBalance.json` Live Balance Studio, `[F7]` menu / `/flood`, NW `(-4096, 5600, 4096)`, and **`32` passing tests** (`0` warnings/errors). |
| [`valheim-deathrun/`](./valheim-deathrun/) | **Valheim Deathrun `v1.0.0`** ([`NickHarder/valheim-deathrun`](https://github.com/NickHarder/valheim-deathrun)) — **Loki's Gauntlet** (6 Valheim 1.0 trap archetypes, native `GrapplingPoint` & `m_iceShoes`, 4 Finale Duels, Speedrun PBs, AI bots), **Draugr Barricade Siege** (`60s` Fortify / `180s` Midnight Storm 4-wave + 4 Playable Undead classes / `25s` Extraction), **Ice-Skate & Basalt Knockback Derby** (`BombSiege` MelonBombs + `BombLava` saves), **5 embedded courses**, `DeathrunBalance.json` Live Balance Studio, `[F8]` menu / `/dr`, SE `(4096, 5600, -4096)`, and **`26` passing tests** (`0` warnings/errors). |
| [`plans/`](./plans/) | Suite architecture roadmap & engineering specifications: [`MASTER_ROADMAP.md`](./plans/MASTER_ROADMAP.md), [`01_HARDENING_LIVE_BALANCE_AND_GUESS_WHO.md`](./plans/01_HARDENING_LIVE_BALANCE_AND_GUESS_WHO.md), [`02_VALHEIM_FLOOD_RAFT_AND_DRAKKAR_WARS.md`](./plans/02_VALHEIM_FLOOD_RAFT_AND_DRAKKAR_WARS.md), and [`03_VALHEIM_DEATHRUN_SIEGE_AND_DERBY.md`](./plans/03_VALHEIM_DEATHRUN_SIEGE_AND_DERBY.md). |
| [`scripts/party-mods.sh`](./scripts/party-mods.sh) | Unified 4-mod CLI for `setup`, `build`, `test`, `package`, `verify-coexistence`, `publish-thunderstore`, `launch-macos`, and `stage-server` (`--mod all\|prophunt\|ttt\|flood\|deathrun`). |
| [`scripts/verify-coexistence.py`](./scripts/verify-coexistence.py) | Automated 4-mod coexistence & release parity auditor (30 hotkeys, 4 quadrants + Holding room, `PH_*`/`TTT_*`/`VF_*`/`DR_*` RPCs & ZDOs, AppDomain mutex, 4 Thunderstore zips + staging parity). |
| [`scripts/install-windows.ps1`](./scripts/install-windows.ps1) | Windows 1-click installer for r2modman, Gale, or direct Steam installs (`-Mods All \| PropHunt \| TTT \| Flood \| Deathrun`). |
| [`scripts/fetch-valheim-managed.sh`](./scripts/fetch-valheim-managed.sh) | One-time anonymous `DepotDownloader` script fetching live Valheim 1.0 Managed DLLs (`AppID 896660` / `Depot 896662`) into `.valheim-server/`. |
| [`Makefile`](./Makefile) | Convenience wrapper around `scripts/party-mods.sh` supporting `MOD=all\|prophunt\|ttt\|flood\|deathrun`. |
| [`docker-compose.yml`](./docker-compose.yml) | Turnkey 4-mod dedicated server stack (`2456–2458/UDP`, BepInEx enabled, `-crossplay` disabled). |
| [`RESEARCH.md`](./RESEARCH.md) | Authoritative Valheim 1.0 technical research, NuGet pin matrix, verified 1.0 API breaking-change table, and shared engine patterns. |
| [`AGENTS.md`](./AGENTS.md) | Always-on engineering rules, Valheim 1.0 API guardrails, and mandatory build/`Mono.Cecil` verification gates. |
