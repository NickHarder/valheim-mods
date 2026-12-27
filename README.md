# Valheim 1.0 Party Gamemodes Workspace

Workspace hub for PC/Steam friend-group party gamemode mods built for **Valheim 1.0** (`Unity 6000.0.x` Mono, `-crossplay` disabled, BepInEx + Jötunn 2.30.3).

Both mods share a single anonymous Valheim 1.0 Managed DLL cache, identical `net48` headless build tooling, and `Mono.Cecil 0.11.6` static Harmony hook verification.

## Workspace Map

| Path | Repository / Purpose |
| --- | --- |
| [`valheim-prop-hunt/`](./valheim-prop-hunt/) | **Valheim Prop Hunt** ([`NickHarder/valheim-prop-hunt`](https://github.com/NickHarder/valheim-prop-hunt)) — Asymmetric hide-and-seek with visual-only prefab morphing, orbit camera, taunt audio, sky arenas, and crash-safe character sandboxing. |
| [`valheim-ttt/`](./valheim-ttt/) | **Valheim Trouble in Terrorist Town (TTT)** ([`NickHarder/valheim-ttt`](https://github.com/NickHarder/valheim-ttt)) — Social deduction with Innocent/Traitor/Detective roles, inspectable corpses, Opus (`Concentus`) proximity & channel VOIP, role shop, headshots, and PvP backstabs. |
| [`RESEARCH.md`](./RESEARCH.md) | Authoritative Valheim 1.0 technical research, NuGet pin matrix, verified 1.0 API breaking-change table, shared engine patterns, and mod precedent index. |
| [`AGENTS.md`](./AGENTS.md) | Always-on engineering rules, Valheim 1.0 API guardrails, and mandatory build/Cecil verification gates. |
| [`scripts/fetch-valheim-managed.sh`](./scripts/fetch-valheim-managed.sh) | One-time anonymous `DepotDownloader` script fetching live Valheim 1.0 Managed DLLs (`AppID 896660` / `Depot 896662`) into `.valheim-server/`. |

## Quickstart

### 1. Clone with Submodules
```bash
git clone --recurse-submodules https://github.com/NickHarder/valheim-mods.git
cd valheim-mods
```

### 2. Fetch Shared Valheim 1.0 Managed DLLs (One-Time)
Requires [`DepotDownloader`](https://github.com/SteamRE/DepotDownloader) (`brew tap steamre/tools && brew install depotdownloader` on macOS). No Steam login is required.

```bash
./scripts/fetch-valheim-managed.sh
export MANAGED_DIR="$PWD/.valheim-server/valheim_server_Data/Managed"
```

### 3. Build, Test & Kick Off Autonomous Development
Each submodule includes its own `PROMPTS.md` with phased autonomous build prompts, architecture specs, and verification commands:
- Prop Hunt: [`valheim-prop-hunt/PROMPTS.md`](./valheim-prop-hunt/PROMPTS.md)
- TTT: [`valheim-ttt/PROMPTS.md`](./valheim-ttt/PROMPTS.md)

To build and run the static `Mono.Cecil` Harmony hook & IL verification suite in either mod:
```bash
cd valheim-prop-hunt   # or valheim-ttt
dotnet build -c Release
dotnet test
```

## Friend-Group Setup (r2modman / Gale)

All friends should run Valheim on **PC / Steam** with **`-crossplay` disabled** on the host/dedicated server.

1. **Base Dependencies via Profile Code**: Create a Valheim profile in **r2modman** or **Gale** with:
   - `denikson-BepInExPack_Valheim` `5.4.2360`
   - `ValheimModding-Jotunn` `2.30.3`
   Share this base Profile Code with the group.
2. **Install the Gamemode Mod**:
   - **Recommended**: Publish/install directly from **Thunderstore** so a single Profile Code installs the mod and all dependencies automatically.
   - **Local Testing**: Remember that r2modman/Gale Profile Codes **do not include locally imported `.zip` mods**. Share the built `.zip` from `dist/` and have each friend import it via **Settings -> Import local mod** (r2modman) or **Import -> Local mod** (Gale).
