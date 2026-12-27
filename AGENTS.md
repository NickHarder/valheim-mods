# Valheim Mods Workspace — Always-On Engineering Rules

Always-on architecture, build, API, and verification guardrails for `/Users/nharder/Desktop/Games/valheim-mods` (covering `valheim-prop-hunt`, `valheim-ttt`, and shared tooling).

## 1. Parallel Subagent Default
- Whenever a task spans **2 or more independent files, modules, or review angles**, automatically fan out parallel subagents (`invoke_subagent`) with **strict non-overlapping file ownership** so parallel workers never collide.
- Keep cross-module integration and final `dotnet build` / `dotnet test` verification in the coordinator.

## 2. Valheim 1.0 Build & Verification Gate
- **Target Framework & Compiler Settings**:
  - Target `net48` (`<LangVersion>latest</LangVersion>`, `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>`).
  - Reference `Microsoft.NETFramework.ReferenceAssemblies` `1.0.3` so macOS and Linux builds resolve .NET Framework 4.8 cleanly without Mono SDK hacks.
  - Configure dual NuGet feeds: `https://api.nuget.org/v3/index.json` and `https://nuget.bepinex.dev/v3/index.json`.
- **Pinned Package Matrix**:
  - `JotunnLib` `2.30.3` with `ExcludeAssets="build;buildTransitive" PrivateAssets="all"` (prevents MSBuild targets from searching for local Steam installs on headless CI/macOS).
  - `BepInEx.Core` `5.4.21`
  - `HarmonyX` `2.10.2` — **NEVER** upgrade to `2.13+` / `2.16.x` (breaks compatibility with `BepInExPack_Valheim 5.4.2360` runtime).
  - `BepInEx.AssemblyPublicizer.MSBuild` `0.4.3`
  - `BepInEx.Analyzers` `1.0.8`
- **Managed Assemblies Source**:
  - **NEVER** use the `ValheimGameLibs` NuGet package (stale `0.221.4`, pre-1.0, missing 1.0 API changes).
  - Always fetch fresh Valheim 1.0 Managed DLLs anonymously from Steam AppID `896660` / Depot `896662` via `./scripts/fetch-valheim-managed.sh` and point `MANAGED_DIR` at `.valheim-server/valheim_server_Data/Managed`.
- **Mandatory Pre-Completion Verification Gate**:
  - Before concluding any C# change, run both:
    1. `dotnet build -c Release`
    2. `dotnet test` — including the `Mono.Cecil 0.11.6` static Harmony hook target & full CIL `assembly_*` member-reference audit.
  - **NEVER** load `assembly_valheim.dll` (or any game assembly) via `System.Reflection` inside tests; always inspect statically with `Mono.Cecil`.

## 3. Valheim 1.0 Non-Negotiable API Guardrails
- **`Hoverable` interface (3 methods in 1.0)**: Any custom `Hoverable` implementation MUST implement all three methods: `GetHoverText()`, `GetHoverName()`, and `GetHoverOffset()`.
- **`ZInput` right-stick getters**: `ZInput.GetJoyRightStickX()` and `ZInput.GetJoyRightStickY()` are **parameterless** in Valheim 1.0.14+.
- **`Character.Message`**: Takes **5 arguments** in 1.0 (`bool log = false` fifth parameter); do not bind Harmony patches or calls to the legacy 4-arg signature.
- **`ZoneSystem.GetZone`**: Uses 16-bit `Vector2s` and is **strictly 2D `(X, Z)`** (`y` is ignored). Vertical separation alone does NOT isolate zones or ZDO subscriptions.
- **Player / Peer identity**: `peer.m_socket.GetHostName()` returns the `"Steam_<id64>"` `PlatformUserID` string format in 1.0 (not bare Steam64 digits). Normalize consistently when keying players or allowlists.
- **Broadcast RPC target**: `ZRoutedRpc.Everybody` is `public const long Everybody = 0L`.
- **Headless & Server Authority Gating**:
  - Gate headless server `Awake()` / UI initialization with `GUIManager.IsHeadless()`.
  - Gate runtime server authority checks with `ZNet.instance.IsServer()` — avoid the Valheim 1.0.12 `ZNet.IsDedicated()` false-return trap when running listen/dedicated authority logic.

## 4. Browser & Audio Rules
- Always pass `--mute-audio` to every automated or headless Chrome/Chromium launch.
- Always open review, gallery, and local preview pages in **Google Chrome** (`open -a "Google Chrome" <path>`), never Safari.
