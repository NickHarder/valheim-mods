# Valheim 1.0 Party Gamemodes Workspace

Workspace hub for PC/Steam friend-group party gamemode mods built for **Valheim 1.0** (`Unity 6000.0.x` Mono, `-crossplay` disabled, BepInEx + Jötunn `2.30.3`).

Both mods share a single anonymous Valheim 1.0 Managed DLL cache, identical `net48` headless build tooling, `Mono.Cecil 0.11.6` static Harmony hook verification, and **turnkey 1-command dual-mod setup**.

## Dual-Mod Coexistence — Install Both Together!

**Valheim Prop Hunt (`v1.4.0`)** and **Valheim TTT (`v3.3.0`)** are engineered to live side-by-side in the **exact same r2modman/Gale profile or dedicated server** with **zero DLL swapping**, **zero hotkey collisions**, and **zero sky-arena collisions**:

| Mod | Version | Host Menu | Sky Arena Origin | Verified Tests | Isolation & Coexistence |
| --- | --- | --- | --- | --- | --- |
| **[Valheim Prop Hunt](./valheim-prop-hunt/)** | **`v1.4.0`** | **`[F4]`** 3-Tab Panel | `(4096, 5600, 4096)` | `387` passing | Inactive until `/ph start` or `[F4]`; blocks start if TTT is active; crash-safe inventory/character snapshots & late-joiner survival isolation. |
| **[Valheim TTT](./valheim-ttt/)** | **`v3.3.0`** | **`[F6]`** Host Wizard | `(-4096, 5600, -4096)` | `3,811` passing | Dormant by default (`WorldActivationMode = TttWorldNamesOnly`) with dormant-safe mic; toggle live via `[F6]`, `/ttt enable`, or `/ttt disable`. |

### Dual-Mod Hotkey Isolation (Zero Overlap — 0 Collisions)

| Mod | Count | Default Hotkeys | Key Bindings Summary |
| --- | --- | --- | --- |
| **Valheim Prop Hunt (`v1.4.0`)** | **12** | `F4`, `F3`, `G`, `Q`, `E`, `F`, `T`, `X`, `C`, `R`, `K`, `U` | `F4` Menu, `F3` Scoreboard, `G` Copy/Possess Prop, `Q`/`E` Rotate Prop, `F` Lock Position, `T` Taunt, `X` Booby-Trap Decoy, `C` Smoke Puff, `R` Seeker Echo Pulse, `K` (`TackleKey`) Ankle-Biter Tackle, `U` (`ForsakenSurgeKey`) Forsaken Surge |
| **Valheim TTT (`v3.3.0`)** | **10** | `V`, `Y`, `M`, `B`, `I`, `H`, `J`, `F6`, `F1`, `Z` | `V` Proximity Voice PTT, `Y` Traitor Radio PTT, `M` Buy Menu, `B` Disguiser/Cloak, `I` TTT Inventory, `H` Drag Corpse, `J` Body Bag, `F6` Host Wizard, `F1` Role Guide, `Z` Quick-Callout Wheel |

Switch between Prop Hunt and TTT on the same server or world without restarting Valheim or swapping mod profiles.

---

## 1-Command Setup & Tooling

### Root CLI (`scripts/party-mods.sh` & `Makefile`)

```bash
# 1. Clone with submodules
git clone --recurse-submodules https://github.com/NickHarder/valheim-mods.git
cd valheim-mods

# 2. One-time Valheim 1.0 Managed DLL fetch (anonymous DepotDownloader, no Steam login)
./scripts/party-mods.sh setup          # or: make setup

# 3. Build, run full xUnit + Mono.Cecil audits, and package Thunderstore zips
./scripts/party-mods.sh build          # or: make build
./scripts/party-mods.sh test           # or: make test
./scripts/party-mods.sh package        # or: make package

# 4. Launch macOS non-destructive modded Valheim with BOTH mods installed
./scripts/party-mods.sh launch-macos --mod all

# 5. Stage a Linux/Windows dedicated server directory with BOTH mods
./scripts/party-mods.sh stage-server /path/to/valheim-server --mod all
```

> Requires [`DepotDownloader`](https://github.com/SteamRE/DepotDownloader) (`brew tap steamre/tools && brew install depotdownloader` on macOS) for `./scripts/party-mods.sh setup` / `./scripts/fetch-valheim-managed.sh`.

### Windows 1-Click Installer (`scripts/install-windows.ps1`)

Auto-discovers active **r2modman** / **Gale** profiles or Steam Valheim and installs/updates one or both mods (PowerShell 5.1+ or 7):

```powershell
# Install/update BOTH ValheimPropHunt v1.4.0 and ValheimTTT v3.3.0 together:
.\scripts\install-windows.ps1 -Mods All

# Or install a single mod:
.\scripts\install-windows.ps1 -Mods PropHunt
.\scripts\install-windows.ps1 -Mods TTT
```

### Turnkey Dual-Mod Docker Dedicated Server

Launch a ready-to-play headless dedicated server running **both** `ValheimPropHunt v1.4.0` and `ValheimTTT v3.3.0` (`-crossplay` disabled, UDP `2456–2458` exposed for game + TTT 3D Opus voice):

```bash
docker compose up -d
```

---

## Friend-Group Setup (r2modman / Gale)

All friends should run Valheim on **PC / Steam** with **`-crossplay` disabled** on the host/dedicated server.

1. Create a fresh Valheim profile in **r2modman** or **Gale** with:
   - `denikson-BepInExPack_Valheim` `5.4.2360`
   - `ValheimModding-Jotunn` `2.30.3`
2. Install both mods into that single profile via `.\scripts\install-windows.ps1 -Mods All` (or import `valheim-prop-hunt/dist/ValheimPropHunt-1.4.0.zip` and `valheim-ttt/dist/ValheimTTT-3.3.0.zip` via **Settings -> Import local mod**).
3. **1-Click Friend Sharing (`.r2z` Profile File)**:
   > **Tip:** r2modman/Gale **Profile Codes** do **not** include locally imported `.zip` mods! Instead, export your finished profile via **Settings -> Export profile as a file** (`.r2z`) and send that single `.r2z` file to your friends. Everyone imports it in 1 click (**Import / Update -> Import new profile -> From file**) and gets BepInEx, Jötunn, both mods, and matching configs automatically — or everyone can simply run `.\scripts\install-windows.ps1 -Mods All`.

---

## Workspace Map

| Path | Repository / Purpose |
| --- | --- |
| [`valheim-prop-hunt/`](./valheim-prop-hunt/) | **Valheim Prop Hunt v1.4.0** ([`NickHarder/valheim-prop-hunt`](https://github.com/NickHarder/valheim-prop-hunt)) — **11 modes** (9 competitive + 2 practice, adding `WispHunt` *"Wisplight Hunt"*), Odin Ravens (`Hugin`/`Munin`), Forsaken Surges (`Eikthyr`/`Bonemass` `[U]`), Bifrost Portals & Mead Taps, Freeze Tag ice statues, 60+ FPS Odin Storm Ring, procedural prop & bot animations, zero-GC syncs & disconnect/RPC hardening, AI Hider & Seeker bots, 3-tab `[F4]` woodpanel, **8 built-in sky arenas**, crash-safe snapshots, and **`387` passing unit & Valheim 1.0 static audit tests**. |
| [`valheim-ttt/`](./valheim-ttt/) | **Valheim TTT v3.3.0** ([`NickHarder/valheim-ttt`](https://github.com/NickHarder/valheim-ttt)) — Zero-console `[F6]` Host Wizard, `[Z]` quick-callout wheel, **6 game modes**, **12 roles**, **22 shop items** (adding `TTT_WardStone`, `TTT_PoisonedMead`, `TTT_OdinRavenHorn`), **8 Chaos mutators** (adding `AshlandsCinderStorm`, `ForsakenEikthyrRush`, `DraugrValkyriePact`), smooth 60–144 Hz animated bots & 3D Medium Spirit Wisps, fixed corpse-burn shader, zero-GC UI & 50 Hz voice TX, Swapper/Jester disconnect & RPC hardening, inspectable corpses, DNA tracking, `2458/UDP` 3D Opus voice, **6 built-in sky arenas**, and **`3,811` passing unit & Valheim 1.0 static audit tests**. |
| [`scripts/party-mods.sh`](./scripts/party-mods.sh) | Unified CLI for `setup`, `build`, `test`, `package`, `launch-macos`, and `stage-server`. |
| [`scripts/install-windows.ps1`](./scripts/install-windows.ps1) | Windows 1-click installer for r2modman, Gale, or direct Steam installs (`-Mods All \| PropHunt \| TTT`). |
| [`scripts/fetch-valheim-managed.sh`](./scripts/fetch-valheim-managed.sh) | One-time anonymous `DepotDownloader` script fetching live Valheim 1.0 Managed DLLs (`AppID 896660` / `Depot 896662`) into `.valheim-server/`. |
| [`docker-compose.yml`](./docker-compose.yml) | Turnkey dual-mod dedicated server stack (`2456–2458/UDP`, BepInEx enabled, `-crossplay` disabled). |
| [`RESEARCH.md`](./RESEARCH.md) | Authoritative Valheim 1.0 technical research, NuGet pin matrix, verified 1.0 API breaking-change table, and shared engine patterns. |
| [`AGENTS.md`](./AGENTS.md) | Always-on engineering rules, Valheim 1.0 API guardrails, and mandatory build/Cecil verification gates. |
