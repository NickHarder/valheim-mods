#nullable disable
using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ValheimTrailerDirector.Staging
{
    /// <summary>
    /// Isolated, non-destructive Valheim 1.0 auto-boot harness for trailer capture and co-directing.
    /// Strictly uses FileHelpers.FileSource.Local with dedicated profile ("party_trailer_actor")
    /// and world ("TTT_PartyTrailerStage") so player saves and Steam Cloud are never touched.
    /// </summary>
    public static class AutoWorldBootstrapper
    {
        public const string ActorProfileName = "party_trailer_actor";
        public const string ActorDisplayName = "Ragnar";
        public const string StageWorldName = "TTT_PartyTrailerStage";

        public const string DefaultOutputDir = "/Users/nharder/Desktop/Games/valheim-mods/trailers/public/takes";
        public const string DefaultAudioDir = "/Users/nharder/Desktop/Games/valheim-mods/trailers/public/real-audio";
        public const string DefaultRawTakesDir = "/Users/nharder/Desktop/Games/valheim-mods/trailers/raw-takes";
        public const string DefaultAnimStripsDir = "/Users/nharder/.gemini/antigravity-cli/brain/51749724-5de4-483b-ab28-87a4518f9adb/scratch/anim_strips";

        private static readonly string[] HeroGearPrefabs =
        {
            "HelmetIron",
            "ArmorIronChest",
            "ArmorIronLegs",
            "CapeLox",
            "AxeIron",
            "ShieldBanded"
        };

        private static readonly string[] LegacyGearToUnequip =
        {
            "HelmetDrake",
            "ArmorWolfChest",
            "ArmorWolfLegs",
            "CapeWolf",
            "SwordSilver",
            "ShieldSilver",
            "Demister"
        };

        private static MonoBehaviour _host;
        private static bool _fejdStartNotified;
        private static bool _bootTriggered;
        private static bool _worldEnteredLogged;
        private static bool _resolutionEnforcedInWorld;
        private static bool _safetyGuardsPatched;
        private static float _fejdWaitTimer;
        private static float _bootRetryCooldown;
        private static int _bootAttempts;
        private static float _worldSettleTimer;
        private static float _autoShootWatchdogElapsed;

        public static bool AutoShootEnabled { get; private set; }
        public static bool CoDirectEnabled { get; private set; }
        public static bool VerifyGameModesEnabled { get; private set; }
        public static bool ScreenshotsEnabled { get; private set; }
        public static bool VerifyAnimationsEnabled { get; private set; }
        public static bool AutoBootEnabled => AutoShootEnabled || CoDirectEnabled || VerifyGameModesEnabled || ScreenshotsEnabled || VerifyAnimationsEnabled;
        public static string FilterRaw { get; private set; } = "all";
        public static string AnimOnlyRaw { get; private set; } = string.Empty;
        public static string OutputDir { get; private set; } = DefaultOutputDir;
        public static string AudioDir { get; private set; } = DefaultAudioDir;
        public static string RawTakesDir { get; private set; } = DefaultRawTakesDir;
        public static string AnimOutDir { get; private set; } = DefaultAnimStripsDir;

        public static bool IsWorldReady { get; private set; }
        public static Vector3 MeadowsAnchorPos { get; private set; }

        public static void Initialize(MonoBehaviour host)
        {
            _host = host;

            AutoShootEnabled = ReadEnvFlag("VALHEIM_TRAILER_AUTOSHOOT");
            CoDirectEnabled = ReadEnvFlag("VALHEIM_TRAILER_CODIRECT");
            VerifyGameModesEnabled = ReadEnvFlag("VALHEIM_TRAILER_VERIFY_GAMEMODES");
            ScreenshotsEnabled = ReadEnvFlag("VALHEIM_TRAILER_SCREENSHOTS");
            VerifyAnimationsEnabled = ReadEnvFlag("VALHEIM_TRAILER_VERIFY_ANIMATIONS");

            if (ScreenshotsEnabled || VerifyAnimationsEnabled)
            {
                AudioListener.volume = 0f;
            }

            string filter = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_FILTER");
            FilterRaw = string.IsNullOrWhiteSpace(filter) ? "all" : filter.Trim();

            string animOnly = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_ANIM_ONLY");
            AnimOnlyRaw = string.IsNullOrWhiteSpace(animOnly) ? string.Empty : animOnly.Trim();

            string outDir = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_OUT_DIR");
            OutputDir = string.IsNullOrWhiteSpace(outDir) ? DefaultOutputDir : outDir.Trim();

            string audioDir = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_AUDIO_DIR");
            AudioDir = string.IsNullOrWhiteSpace(audioDir) ? DefaultAudioDir : audioDir.Trim();

            string rawDir = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_RAW_DIR");
            RawTakesDir = string.IsNullOrWhiteSpace(rawDir) ? DefaultRawTakesDir : rawDir.Trim();

            string animOutDir = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_ANIM_OUT_DIR");
            AnimOutDir = string.IsNullOrWhiteSpace(animOutDir) ? DefaultAnimStripsDir : animOutDir.Trim();

            _fejdStartNotified = false;
            _bootTriggered = false;
            _worldEnteredLogged = false;
            _resolutionEnforcedInWorld = false;
            _fejdWaitTimer = 0f;
            _bootRetryCooldown = 0f;
            _bootAttempts = 0;
            _worldSettleTimer = 0f;
            _autoShootWatchdogElapsed = 0f;
            IsWorldReady = false;

            Application.runInBackground = true;
            if (AutoBootEnabled)
            {
                EnforceCaptureWindowResolution();
            }

            LogInfo(
                $"Initialized (autoShoot={AutoShootEnabled}, coDirect={CoDirectEnabled}, verify={VerifyGameModesEnabled}, screenshots={ScreenshotsEnabled}, verifyAnimations={VerifyAnimationsEnabled}, animOnly='{AnimOnlyRaw}', filter='{FilterRaw}', " +
                $"outDir='{OutputDir}', animOutDir='{AnimOutDir}', audioDir='{AudioDir}').");
        }

        public static void Tick(float unscaledDeltaTime)
        {
            if (ScreenshotsEnabled || VerifyAnimationsEnabled)
            {
                AudioListener.volume = 0f;
            }

            float dt = Mathf.Clamp(unscaledDeltaTime, 0f, 0.25f);

            if (AutoShootEnabled || VerifyGameModesEnabled || ScreenshotsEnabled || VerifyAnimationsEnabled)
            {
                _autoShootWatchdogElapsed += dt;
                float hardLimitSec = VerifyAnimationsEnabled
                    ? 480f
                    : ((VerifyGameModesEnabled || ScreenshotsEnabled || string.Equals(FilterRaw, "smoke", StringComparison.OrdinalIgnoreCase))
                        ? 240f
                        : 960f);
                if (_autoShootWatchdogElapsed >= hardLimitSec)
                {
                    LogWarning($"Hard watchdog timeout ({hardLimitSec:F0}s) reached; quitting cleanly.");
                    Application.Quit(1);
                    return;
                }
            }

            // Phase 1: Main menu auto-boot when FejdStartup is active.
            if (AutoBootEnabled && !_bootTriggered)
            {
                FejdStartup fejd = FejdStartup.instance;
                if (fejd != null)
                {
                    if (!_fejdStartNotified)
                    {
                        _fejdStartNotified = true;
                        EnforceCaptureWindowResolution();
                    }

                    if (_bootRetryCooldown > 0f)
                    {
                        _bootRetryCooldown -= dt;
                        return;
                    }

                    _fejdWaitTimer += dt;
                    if (_fejdWaitTimer >= 1.5f)
                    {
                        TryAutoLaunchStageWorld(fejd);
                    }

                    return;
                }
            }

            // Phase 2: In-world readiness, Valkyrie intro skip, god mode, and hero Viking loadout.
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                if (IsWorldReady &&
                    Game.instance != null &&
                    !Game.instance.m_shuttingDown &&
                    !Game.instance.m_requestRespawn)
                {
                    LogWarning("Player.m_localPlayer became null while in stage world; triggering immediate respawn.");
                    Game.instance.RequestRespawn(0.1f, false);
                }

                if (!IsWorldReady)
                {
                    _worldSettleTimer = 0f;
                }

                return;
            }

            if (ZNet.instance == null ||
                ZNetScene.instance == null ||
                EnvMan.instance == null ||
                ObjectDB.instance == null)
            {
                IsWorldReady = false;
                _worldSettleTimer = 0f;
                return;
            }

            if (AutoBootEnabled && !_resolutionEnforcedInWorld)
            {
                _resolutionEnforcedInWorld = true;
                EnforceCaptureWindowResolution();
            }

            if (!_worldEnteredLogged)
            {
                _worldEnteredLogged = true;
                LogInfo($"Entered stage world '{ZNet.instance.GetWorldName()}' as '{local.GetPlayerName()}'.");
            }

            // Skip Valkyrie intro drop immediately if active on first spawn.
            if (TrySkipValkyrieIntro(local))
            {
                _worldSettleTimer = 0f;
                return;
            }

            if (!IsWorldReady)
            {
                if (local.IsTeleporting() || IsHudLoadingBlackScreen())
                {
                    _worldSettleTimer = 0f;
                    return;
                }

                _worldSettleTimer += dt;
                if (_worldSettleTimer < 1.6f)
                {
                    return;
                }

                PrepareHeroActor(local);
                // Release any auto-activated TTT session mutex on TTT_PartyTrailerStage before filming starts.
                TrailerSceneChoreographer.StopAllActiveModes();
                // Anchor Meadows staging at world origin (0, y, 0); exact ground Y is resolved after zone stream.
                MeadowsAnchorPos = new Vector3(0f, 60f, 0f);
                IsWorldReady = true;
                LogInfo($"Stage world ready (player={local.transform.position}, MeadowsAnchor={MeadowsAnchorPos}).");
            }
            else if (AutoShootEnabled || VerifyAnimationsEnabled)
            {
                // Keep our director actor invulnerable and hydrated across mod arena transitions.
                if (!local.InGodMode())
                {
                    local.SetGodMode(true);
                }

                if (local.GetHealth() < local.GetMaxHealth() * 0.5f)
                {
                    local.Heal(local.GetMaxHealth(), false);
                }
            }
        }

        public static void PrepareHeroActor(Player player)
        {
            if (player == null)
            {
                return;
            }

            try
            {
                player.SetGodMode(true);
                player.SetMaxHealth(250f, false);
                player.Heal(250f, false);
                EquipHeroVikingGear(player);
            }
            catch (Exception ex)
            {
                LogWarning($"PrepareHeroActor warning: {ex.Message}");
            }
        }

        public static void EquipHeroVikingGear(Player player)
        {
            if (player == null || ObjectDB.instance == null)
            {
                return;
            }

            Inventory inv = player.GetInventory();
            if (inv == null)
            {
                return;
            }

            // Unequip legacy bright-white Wolf/Demister pieces from older profile runs so iron + warm fur Lox cape always wins.
            for (int u = 0; u < LegacyGearToUnequip.Length; u++)
            {
                try
                {
                    ItemDrop.ItemData oldItem = FindInventoryItem(inv, LegacyGearToUnequip[u], string.Empty);
                    if (oldItem != null && player.IsItemEquiped(oldItem))
                    {
                        player.UnequipItem(oldItem, false);
                    }
                }
                catch { }
            }

            for (int i = 0; i < HeroGearPrefabs.Length; i++)
            {
                string prefabName = HeroGearPrefabs[i];
                try
                {
                    GameObject prefab = ObjectDB.instance.GetItemPrefab(prefabName);
                    if (prefab == null)
                    {
                        LogWarning($"Hero gear prefab '{prefabName}' not found in ObjectDB.");
                        continue;
                    }

                    ItemDrop itemDrop = prefab.GetComponent<ItemDrop>();
                    if (itemDrop == null || itemDrop.m_itemData == null)
                    {
                        continue;
                    }

                    string sharedName = itemDrop.m_itemData.m_shared != null
                        ? itemDrop.m_itemData.m_shared.m_name
                        : string.Empty;

                    // Pre-register material so Valheim never queues 'New item' unlock toasts over trailer/gallery shots!
                    if (!string.IsNullOrEmpty(sharedName) && player.m_knownMaterial != null)
                    {
                        player.m_knownMaterial.Add(sharedName);
                    }

                    ItemDrop.ItemData existing = FindInventoryItem(inv, prefabName, sharedName);
                    if (existing == null)
                    {
                        ItemDrop.ItemData cloned = itemDrop.m_itemData.Clone();
                        cloned.m_dropPrefab = prefab;
                        cloned.m_stack = 1;
                        if (inv.AddItem(cloned))
                        {
                            existing = cloned;
                        }
                    }

                    if (existing != null)
                    {
                        existing.m_quality = Math.Max(existing.m_quality, 3);
                        existing.m_durability = existing.GetMaxDurability();
                        if (!player.IsItemEquiped(existing))
                        {
                            player.EquipItem(existing, false);
                        }
                    }
                }
                catch (Exception ex)
                {
                    LogWarning($"EquipHeroVikingGear('{prefabName}') failed: {ex.Message}");
                }
            }
        }

        public static void HolsterHandItems(Player player)
        {
            if (player == null)
            {
                return;
            }

            try
            {
                player.HideHandItems();
            }
            catch { }
        }

        private static ItemDrop.ItemData FindInventoryItem(Inventory inv, string prefabName, string sharedName)
        {
            List<ItemDrop.ItemData> items = inv.GetAllItems();
            if (items == null)
            {
                return null;
            }

            for (int i = 0; i < items.Count; i++)
            {
                ItemDrop.ItemData item = items[i];
                if (item == null)
                {
                    continue;
                }

                if (item.m_dropPrefab != null &&
                    string.Equals(item.m_dropPrefab.name, prefabName, StringComparison.OrdinalIgnoreCase))
                {
                    return item;
                }

                if (!string.IsNullOrEmpty(sharedName) &&
                    item.m_shared != null &&
                    string.Equals(item.m_shared.m_name, sharedName, StringComparison.Ordinal))
                {
                    return item;
                }
            }

            return null;
        }

        private static void TryAutoLaunchStageWorld(FejdStartup fejd)
        {
            _bootAttempts++;
            try
            {
                EnforceCaptureWindowResolution();

                // 1. Ensure isolated local actor profile exists (NEVER touches Steam Cloud or user saves).
                PlayerProfile profile = new PlayerProfile(ActorProfileName, FileHelpers.FileSource.Local);
                try
                {
                    profile.Load();
                }
                catch
                {
                    // First-time creation is expected if local file does not yet exist.
                }

                profile.SetName(ActorDisplayName);
                profile.m_firstSpawn = false;
                profile.Save();

                fejd.SelectCharacter(ActorProfileName, FileHelpers.FileSource.Local);
                Game.SetProfile(ActorProfileName, FileHelpers.FileSource.Local);

                // 2. Ensure isolated local stage world exists (strictly FileSource.Local).
                World world = World.GetCreateWorld(StageWorldName, FileHelpers.FileSource.Local);
                if (world == null)
                {
                    throw new InvalidOperationException("World.GetCreateWorld returned null.");
                }

                // 3. Configure local listen-server host and transition straight into gameplay scene.
                ZNet.m_onlineBackend = fejd.GetOnlineBackend(false);
                ZNet.SetServer(true, false, false, world.m_name, string.Empty, world);
                ZNet.ResetServerHost();

                fejd.m_world = world;
                fejd.m_startingWorld = true;
                fejd.m_instantStart = true;
                FejdStartup.retries = 0;
                _bootTriggered = true;

                LogInfo(
                    $"Auto-booting local stage world '{world.m_name}' with local profile '{ActorProfileName}' " +
                    $"(display='{ActorDisplayName}', attempt={_bootAttempts}).");

                fejd.TransitionToMainScene();
            }
            catch (Exception ex)
            {
                _bootTriggered = false;
                _bootRetryCooldown = 1.5f;
                LogWarning($"Auto-boot attempt {_bootAttempts} failed: {ex.Message}");
                if (_bootAttempts >= 5)
                {
                    LogWarning("Reached max auto-boot retries; giving up on FejdStartup auto-launch.");
                    _bootTriggered = true;
                }
            }
        }

        private static bool TrySkipValkyrieIntro(Player local)
        {
            bool skipped = false;
            try
            {
                if (Valkyrie.m_instance != null)
                {
                    Valkyrie.m_instance.DropPlayer(true);
                    skipped = true;
                    LogInfo("Skipped Valkyrie intro drop via Valkyrie.m_instance.DropPlayer(true).");
                }
                else
                {
                    Valkyrie valk = UnityEngine.Object.FindFirstObjectByType<Valkyrie>();
                    if (valk != null)
                    {
                        valk.DropPlayer(true);
                        skipped = true;
                        LogInfo("Skipped Valkyrie intro drop via FindFirstObjectByType<Valkyrie>.");
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"Valkyrie skip warning: {ex.Message}");
            }

            return skipped;
        }

        public static bool IsHudLoadingBlackScreen()
        {
            Hud hud = Hud.instance;
            if (hud == null)
            {
                return false;
            }

            if (hud.m_loadingScreen != null &&
                hud.m_loadingScreen.gameObject.activeInHierarchy &&
                hud.m_loadingScreen.alpha > 0.02f)
            {
                return true;
            }

            return false;
        }

        private static Vector3 ResolveSafeGroundPos(Vector3 pos)
        {
            if (ZoneSystem.instance != null &&
                ZoneSystem.instance.GetGroundHeight(pos, out float groundY))
            {
                return new Vector3(pos.x, groundY + 0.1f, pos.z);
            }

            return pos;
        }

        private static void EnforceCaptureWindowResolution()
        {
            try
            {
                Application.runInBackground = true;
                if (Screen.width != 1920 || Screen.height != 1080 || Screen.fullScreenMode != FullScreenMode.Windowed)
                {
                    Screen.SetResolution(1920, 1080, FullScreenMode.Windowed);
                }
            }
            catch (Exception ex)
            {
                LogWarning($"Screen.SetResolution(1920, 1080, Windowed) warning: {ex.Message}");
            }
        }

        private static bool ReadEnvFlag(string name)
        {
            string val = Environment.GetEnvironmentVariable(name);
            if (string.IsNullOrWhiteSpace(val))
            {
                return false;
            }

            string trimmed = val.Trim();
            return string.Equals(trimmed, "1", StringComparison.Ordinal) ||
                   string.Equals(trimmed, "true", StringComparison.OrdinalIgnoreCase) ||
                   string.Equals(trimmed, "yes", StringComparison.OrdinalIgnoreCase);
        }

        private static void LogInfo(string message)
        {
            Plugin.Log?.LogInfo("[AutoWorldBootstrapper] " + message);
        }

        private static void LogWarning(string message)
        {
            Plugin.Log?.LogWarning("[AutoWorldBootstrapper] " + message);
        }

        public static void PatchRuntimeSafetyGuards(Harmony harmony)
        {
            if (_safetyGuardsPatched)
            {
                return;
            }

            _safetyGuardsPatched = true;
            // Intentionally zero mod-bug-masking Harmony patches: all VisEquipment, teleport ZDO sync,
            // GrapplingPoint, ZNetScene, and listen-server loopback guards live inside the 5 shipped
            // mods themselves so standalone Valheim 1.0 gameplay is identical to verification runs.
            LogInfo("Runtime bug-masking patches disabled (zero trailer-only workarounds).");
        }

        [HarmonyPatch(typeof(FejdStartup), nameof(FejdStartup.Start))]
        private static class FejdStartupStartPatch
        {
            [HarmonyPostfix]
            private static void Postfix()
            {
                _fejdStartNotified = true;
                if (AutoBootEnabled && _bootTriggered && _bootAttempts < 3)
                {
                    _bootTriggered = false;
                    _fejdWaitTimer = 0.5f;
                }
                else
                {
                    _fejdWaitTimer = 0f;
                }

                if (AutoBootEnabled)
                {
                    EnforceCaptureWindowResolution();
                }
            }
        }
    }
}
