#nullable disable
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using UnityEngine;
using ValheimTrailerDirector.Camera;
using ValheimTrailerDirector.Capture;

namespace ValheimTrailerDirector.Staging
{
    /// <summary>
    /// Automated 3-music-stem + 16-take Valheim trailer director and live [F10]/[F11]/[F12]
    /// interactive co-director rig. Zero compile-time references to any of the 5 party mods:
    /// drives every mod through the AppDomain "ValheimPartyMods.Providers" bus and console commands.
    /// </summary>
    public static class TrailerSceneChoreographer
    {
        private const string ProvidersAppDomainKey = "ValheimPartyMods.Providers";

        private static readonly string[] AllGameplayTakeIds =
        {
            "suite_campfire",
            "suite_podium",
            "ph_morph",
            "ph_closecall",
            "ph_escape",
            "ph_crowd",
            "ttt_paranoia",
            "ttt_sabotage",
            "ttt_detective",
            "flood_build",
            "flood_boil_sink",
            "flood_drakkar",
            "dr_lever_drop",
            "dr_crushers",
            "dr_spleef",
            "dr_potato_siege"
        };

        private static readonly MusicStemSpec[] AllMusicStems =
        {
            new MusicStemSpec("music_meadows", 22.0f, new[] { "meadows", "home", "Meadows" }, false),
            new MusicStemSpec("music_sailing", 42.0f, new[] { "sailing", "ocean", "Sailing" }, false),
            new MusicStemSpec("music_combat", 50.0f, new[] { "combat", "boss_eikthyr", "boss_moder", "boss_bonemass", "Combat" }, true)
        };

        private sealed class MusicStemSpec
        {
            public readonly string Id;
            public readonly float DurationSec;
            public readonly string[] CandidateNames;
            public readonly bool IsCombatTrack;

            public MusicStemSpec(string id, float durationSec, string[] candidateNames, bool isCombatTrack)
            {
                Id = id;
                DurationSec = durationSec;
                CandidateNames = candidateNames;
                IsCombatTrack = isCombatTrack;
            }
        }

        private sealed class MusicStemManifestEntry
        {
            public string Id;
            public string TrackName;
            public string Path;
            public float DurationSec;
            public int SampleRate;
            public float PeakDbFs;
            public float RmsDbFs;
            public long TotalSamples;
        }

        private static MonoBehaviour _host;
        private static bool _autoShootStarted;
        private static bool _coDirectAnnounced;
        private static bool _coDirectStagingBusy;
        private static bool _coDirectCinemaActive;
        private static int _coDirectSceneIndex = -1;
        private static int _coDirectTakeCounter;

        private static readonly List<GameObject> SpawnedStageObjects = new List<GameObject>();
        private static readonly List<MusicStemManifestEntry> RecordedMusicStems = new List<MusicStemManifestEntry>();
        private static readonly List<TakeCaptureResult> RecordedTakes = new List<TakeCaptureResult>();

        public static void Initialize(MonoBehaviour host)
        {
            _host = host;
            _autoShootStarted = false;
            _coDirectAnnounced = false;
            _coDirectStagingBusy = false;
            _coDirectCinemaActive = false;
            _coDirectSceneIndex = -1;
            _coDirectTakeCounter = 0;

            SpawnedStageObjects.Clear();
            RecordedMusicStems.Clear();
            RecordedTakes.Clear();
        }

        public static void Tick(float unscaledDeltaTime)
        {
            if (_host == null || !AutoWorldBootstrapper.IsWorldReady)
            {
                return;
            }

            if (AutoWorldBootstrapper.VerifyGameModesEnabled)
            {
                if (!_autoShootStarted)
                {
                    _autoShootStarted = true;
                    _host.StartCoroutine(RunGameModeVerificationPipeline());
                }

                return;
            }

            if (AutoWorldBootstrapper.ScreenshotsEnabled)
            {
                if (!_autoShootStarted)
                {
                    _autoShootStarted = true;
                    _host.StartCoroutine(RunInGameScreenshotGalleryPipeline());
                }

                return;
            }

            if (AutoWorldBootstrapper.AutoShootEnabled)
            {
                if (!_autoShootStarted)
                {
                    _autoShootStarted = true;
                    _host.StartCoroutine(RunAutoShootPipeline());
                }

                return;
            }

            // Interactive Co-Director Mode (active whenever CoDirectEnabled or manual in-world play).
            if (AutoWorldBootstrapper.CoDirectEnabled && !_coDirectAnnounced)
            {
                _coDirectAnnounced = true;
                ShowDirectorToast(
                    "Trailer Co-Director Ready: [F10] Record Take  |  [F11] Cinema Cam  |  [F12] Next Scene");
            }

            HandleCoDirectorHotkeys();
        }

        private static IEnumerator RunGameModeVerificationPipeline()
        {
            LogInfo("=== Starting 20-Scenario Standalone Game-Mode Verification Pass (ZERO video recording, ZERO bug masks) ===");
            CinemaCameraRig.SuppressAllHuds = false;

            const string survivalMarkerPrefab = "FineWood";
            const int survivalMarkerMinCount = 7;
            if (Player.m_localPlayer != null && ObjectDB.instance != null)
            {
                Inventory inv = Player.m_localPlayer.GetInventory();
                if (inv != null && CountInventoryPrefab(inv, survivalMarkerPrefab) < survivalMarkerMinCount)
                {
                    GameObject markerPrefab = ObjectDB.instance.GetItemPrefab(survivalMarkerPrefab);
                    if (markerPrefab != null)
                    {
                        inv.AddItem(markerPrefab, survivalMarkerMinCount);
                    }
                }

                int seededCount = inv != null ? CountInventoryPrefab(inv, survivalMarkerPrefab) : 0;
                LogInfo($"[VerifyGameModes] Seeded survival marker '{survivalMarkerPrefab}' count={seededCount} at pos={Player.m_localPlayer.transform.position}.");
            }

            var cases = new[]
            {
                ("PropHunt", "Standard", "OpenWorldRealVillage", 3, ""),
                ("PropHunt", "Standard", "OpenWorldMeadows", 3, ""),
                ("PropHunt", "Standard", "TavernCourtyard", 3, ""),
                ("PropHunt", "GuessWho", "VikingMeadhall", 4, ""),
                ("PropHunt", "Infection", "DeepNorthMeadhall", 3, ""),
                ("TTT", "ClassicTtt", "OpenWorldRealVillage", 6, ""),
                ("TTT", "ClassicTtt", "FjordKeep", 6, ""),
                ("TTT", "ClassicTtt", "DrakkarSkyFleet", 6, ""),
                ("TTT", "JackalHunt", "DeepNorthBastion", 6, ""),
                ("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide"),
                ("Flood", "TeamFlood", "OpenWorldCoast", 3, ""),
                ("Flood", "DrakkarWars", "Drakkar", 3, ""),
                ("Flood", "RagnarokArmada", "Drakkar", 3, ""),
                ("Deathrun", "LokisGauntlet", "BifrostRun", 4, ""),
                ("Deathrun", "RunicSpleef", "DeepNorthShatterRink", 4, ""),
                ("Deathrun", "HotPotato", "GlacierDerbyGrid", 4, ""),
                ("Deathrun", "DraugrSiege", "MeadhallHoldout", 4, ""),
                ("Deathrun", "DraugrSiege", "OpenWorldRealVillage", 4, "")
            };

            const int totalScenarios = 20;
            int passed = 0;
            for (int i = 0; i < cases.Length; i++)
            {
                var c = cases[i];
                LogInfo($"[VerifyGameModes] [{i + 1}/{totalScenarios}] Launching {c.Item1} / {c.Item2} / {c.Item3} (bots={c.Item4})...");
                StopAllActiveModes();
                yield return new WaitForSecondsRealtime(1.2f);

                StartModLeg(c.Item1, c.Item2, c.Item3, c.Item4, c.Item5);
                if (string.Equals(c.Item1, "Flood", StringComparison.OrdinalIgnoreCase) &&
                    string.Equals(c.Item2, "ClassicFlood", StringComparison.OrdinalIgnoreCase))
                {
                    yield return new WaitForSecondsRealtime(4.0f);
                    RunCommand("flood skip");
                    yield return new WaitForSecondsRealtime(3.0f);
                }
                else if (string.Equals(c.Item1, "TTT", StringComparison.OrdinalIgnoreCase) &&
                         string.Equals(c.Item3, "OpenWorldRealVillage", StringComparison.OrdinalIgnoreCase))
                {
                    yield return new WaitForSecondsRealtime(3.0f);
                    RunCommand("ttt_fog");
                    yield return new WaitForSecondsRealtime(2.5f);
                }
                else
                {
                    yield return new WaitForSecondsRealtime(5.0f);
                }

                Player local = Player.m_localPlayer;
                bool alive = local != null && !local.IsDead();
                Vector3 pos = local != null ? local.transform.position : Vector3.zero;
                bool grounded = pos.y > 25f && pos.y < 1000f;
                LogInfo(
                    $"[VerifyGameModes] [{i + 1}/{totalScenarios}] Result {c.Item1}/{c.Item2}/{c.Item3}: " +
                    $"playerAlive={alive}, pos={pos}, nonSky={grounded}.");
                if (alive && grounded)
                {
                    passed++;
                }
            }

            // Scenario 19: Live PartyHub Midgard Open-World Tour + Gjallarhorn + Party Doctor + Multi-Leg Transition
            LogInfo($"[VerifyGameModes] [19/{totalScenarios}] Launching PartyHub / MidgardOpenWorldTour (horn + doctor + leg1 -> Bifrost Intermission -> leg2)...");
            StopAllActiveModes();
            yield return new WaitForSecondsRealtime(1.5f);

            RunCommand("party horn");
            RunCommand("party doctor");
            RunCommand("party start midgard_open_world_tour");
            yield return new WaitForSecondsRealtime(5.5f);

            string leg1Mutex = AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode") as string ?? string.Empty;
            Player p19a = Player.m_localPlayer;
            bool leg1Alive = p19a != null && !p19a.IsDead();
            Vector3 leg1Pos = p19a != null ? p19a.transform.position : Vector3.zero;
            bool leg1Grounded = leg1Pos.y > 25f && leg1Pos.y < 1000f;

            RunCommand("party next");
            yield return new WaitForSecondsRealtime(13.0f);

            string leg2Mutex = AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode") as string ?? string.Empty;
            Player p19b = Player.m_localPlayer;
            bool leg2Alive = p19b != null && !p19b.IsDead();
            Vector3 leg2Pos = p19b != null ? p19b.transform.position : Vector3.zero;
            bool leg2Grounded = leg2Pos.y > 25f && leg2Pos.y < 1000f;
            bool s19Ok = leg1Alive && leg1Grounded && leg2Alive && leg2Grounded &&
                         !string.IsNullOrEmpty(leg1Mutex) && !string.IsNullOrEmpty(leg2Mutex);
            LogInfo(
                $"[VerifyGameModes] [19/{totalScenarios}] Result PartyHub/MidgardOpenWorldTour: " +
                $"leg1=({leg1Mutex}, alive={leg1Alive}, pos={leg1Pos}), leg2=({leg2Mutex}, alive={leg2Alive}, pos={leg2Pos}), pass={s19Ok}.");
            if (s19Ok)
            {
                passed++;
            }

            // Scenario 20: PartyHub Emergency Reset All + Survival Inventory & World Restoration
            LogInfo($"[VerifyGameModes] [20/{totalScenarios}] Executing PartyHub / party reset-all & verifying survival snapshot restoration...");
            RunCommand("party reset-all");
            yield return new WaitForSecondsRealtime(2.5f);

            object postResetMutexObj = AppDomain.CurrentDomain.GetData("ValheimPartyMods.ActiveGamemode");
            bool mutexCleared = postResetMutexObj == null || string.IsNullOrEmpty(postResetMutexObj.ToString());
            Player p20 = Player.m_localPlayer;
            bool p20Alive = p20 != null && !p20.IsDead();
            Vector3 p20Pos = p20 != null ? p20.transform.position : Vector3.zero;
            bool p20Grounded = p20Pos.y > 25f && p20Pos.y < 1000f;
            int restoredMarkerCount = (p20 != null && p20.GetInventory() != null)
                ? CountInventoryPrefab(p20.GetInventory(), survivalMarkerPrefab)
                : 0;
            bool s20Ok = mutexCleared && p20Alive && p20Grounded && restoredMarkerCount >= survivalMarkerMinCount;
            LogInfo(
                $"[VerifyGameModes] [20/{totalScenarios}] Result PartyHub/EmergencyResetAll+SnapshotRestore: " +
                $"mutexCleared={mutexCleared}, playerAlive={p20Alive}, pos={p20Pos}, nonSky={p20Grounded}, " +
                $"marker('{survivalMarkerPrefab}')={restoredMarkerCount}/{survivalMarkerMinCount}, pass={s20Ok}.");
            if (s20Ok)
            {
                passed++;
            }

            LogInfo($"=== Standalone Game-Mode Verification Complete: {passed}/{totalScenarios} grounded/alive checks passed ===");
            Application.Quit(0);
        }

        private static bool ShouldCaptureScreenshotShot(int shotNumber, string modTag)
        {
            string raw = AutoWorldBootstrapper.FilterRaw;
            if (string.IsNullOrWhiteSpace(raw) ||
                string.Equals(raw, "all", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(raw, "screenshots", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }

            string numStr = shotNumber.ToString(CultureInfo.InvariantCulture);
            string paddedStr = shotNumber.ToString("D2", CultureInfo.InvariantCulture);
            string[] tokens = raw.Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < tokens.Length; i++)
            {
                string tok = tokens[i].Trim();
                if (string.Equals(tok, numStr, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(tok, paddedStr, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(tok, "shot" + numStr, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(tok, "ingame_" + paddedStr, StringComparison.OrdinalIgnoreCase) ||
                    (!string.IsNullOrEmpty(modTag) && string.Equals(tok, modTag, StringComparison.OrdinalIgnoreCase)))
                {
                    return true;
                }
            }

            return false;
        }

        private static void HideTutorialRavens()
        {
            try
            {
                Raven[] ravens = UnityEngine.Object.FindObjectsByType<Raven>(FindObjectsSortMode.None);
                for (int i = 0; i < ravens.Length; i++)
                {
                    if (ravens[i] != null && ravens[i].gameObject != null)
                    {
                        ravens[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static Vector3 GetLocalShipOrPlayerCenter()
        {
            try
            {
                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Ship standing = local.GetStandingOnShip();
                    if (standing != null)
                    {
                        return standing.transform.position;
                    }

                    Ship[] ships = UnityEngine.Object.FindObjectsByType<Ship>(FindObjectsSortMode.None);
                    Ship best = null;
                    float bestDist = 28f;
                    Vector3 p = local.transform.position;
                    for (int i = 0; i < ships.Length; i++)
                    {
                        if (ships[i] == null) continue;
                        float d = Vector3.Distance(ships[i].transform.position, p);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            best = ships[i];
                        }
                    }

                    if (best != null)
                    {
                        return best.transform.position;
                    }
                }
            }
            catch { }

            return GetLocalPlayerCenter();
        }

        private static float GetLocalShipOrPlayerYaw()
        {
            try
            {
                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Ship standing = local.GetStandingOnShip();
                    if (standing != null)
                    {
                        return standing.transform.eulerAngles.y;
                    }

                    Ship[] ships = UnityEngine.Object.FindObjectsByType<Ship>(FindObjectsSortMode.None);
                    Ship best = null;
                    float bestDist = 28f;
                    Vector3 p = local.transform.position;
                    for (int i = 0; i < ships.Length; i++)
                    {
                        if (ships[i] == null) continue;
                        float d = Vector3.Distance(ships[i].transform.position, p);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            best = ships[i];
                        }
                    }

                    if (best != null)
                    {
                        return best.transform.eulerAngles.y;
                    }
                }
            }
            catch { }

            return GetLocalPlayerYaw();
        }

        private static IEnumerator RunInGameScreenshotGalleryPipeline()
        {
            LogInfo($"=== Starting Silent Real In-Game Valheim 1.0 Screenshot Gallery Capture (filter='{AutoWorldBootstrapper.FilterRaw}') ===");
            AudioListener.volume = 0f;
            CinemaCameraRig.SuppressAllHuds = false;
            HideJotunnDebugInfoPanel();
            HideTutorialRavens();
            Directory.CreateDirectory(AutoWorldBootstrapper.OutputDir);

            int captured = 0;
            int requested = 0;

            // Shot 1: Custom 3D Carved Gather Totem & Hanging Gjallarhorn + Native Wood Escape Card
            if (ShouldCaptureScreenshotShot(1, "hub") || ShouldCaptureScreenshotShot(2, "hub"))
            {
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.45f, 0.12f);
                AutoWorldBootstrapper.PrepareHeroActor(Player.m_localPlayer);
                HideJotunnDebugInfoPanel();
                HideTutorialRavens();
                RunCommand("party totem");
                yield return new WaitForSecondsRealtime(0.75f);
                SetClearOrbitShot(GetLocalPlayerCenter(), 4.35f, 1.85f, GetLocalPlayerYaw() + 148f, 46f, 1.45f);
                yield return new WaitForSecondsRealtime(0.8f);

                if (ShouldCaptureScreenshotShot(1, "hub"))
                {
                    requested++;
                    try { Menu.instance?.Show(); } catch { }
                    yield return new WaitForSecondsRealtime(0.65f);
                    yield return CapturePngWithFallbackCoroutine("ingame_01_escape_menu_launcher.png", preferCompositeUi: true, onSuccess: () => captured++);
                    try { Menu.instance?.Hide(); } catch { }
                    yield return new WaitForSecondsRealtime(0.35f);
                }

                // Shot 2: Custom 9-Slice Dark-Timber & Riveted-Iron [F2] Party Night Hub + 4 3D Relief Medallions
                if (ShouldCaptureScreenshotShot(2, "hub"))
                {
                    requested++;
                    TrySetPartyHubModalOpen(true);
                    yield return new WaitForSecondsRealtime(0.75f);
                    yield return CapturePngWithFallbackCoroutine("ingame_02_party_hub_modal.png", preferCompositeUi: true, onSuccess: () => captured++);
                    TrySetPartyHubModalOpen(false);
                    yield return new WaitForSecondsRealtime(0.35f);
                }

                CinemaCameraRig.Release();
            }

            // Shot 3: Prop Hunt — Living Sunlit Open-World Meadows
            if (ShouldCaptureScreenshotShot(3, "prophunt"))
            {
                requested++;
                SetMood("Clear", 0.45f, 0.12f);
                RunCommand("ph bots 2");
                RunCommand("ph hiderbots 3");
                RunCommand("ph practice hider OpenWorldMeadows");
                yield return WaitForClearScreenAndSettle(3.6f, 20.0f);
                Vector3 phPos = GetLocalPlayerPos();
                Vector3 rockPos = ResolveGroundNear(phPos + GetLocalPlayerForward() * 2.3f);
                SpawnStagePrefab("Rock_4", rockPos, Quaternion.identity);
                TryPropHuntMorphIntoProp("Rock_4");
                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(GetLocalPlayerCenter(), 6.2f, 2.6f, GetLocalPlayerYaw() + 32f, 48f, 0.9f);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_03_prophunt_openworld_meadows.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 4: Prop Hunt — GuessWho inside Enclosed 2-Story VikingGreatHall
            if (ShouldCaptureScreenshotShot(4, "prophunt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.46f, 0.10f);
                RunCommand("ph mode guesswho");
                RunCommand("ph bots 3");
                RunCommand("ph hiderbots 4");
                RunCommand("ph start VikingGreatHall");
                yield return WaitForClearScreenAndSettle(4.8f, 22.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                TryPositionPlayerInGreatHallGrandNave();
                yield return new WaitForSecondsRealtime(0.45f);
                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(GetLocalPlayerCenter(), 5.4f, 2.35f, -90f, 60f, 1.85f, allowHighFallback: false);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_04_prophunt_guesswho_meadhall.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 5: Valheim TTT — Open Village Clearing Blood-Oath Runestone & Slim Iron Pole Torches at Golden Dusk
            if (ShouldCaptureScreenshotShot(5, "ttt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.74f, 0.14f);
                RunCommand("ttt_config set PrepSeconds 2");
                StartModLeg("TTT", "ClassicTtt", "OpenWorldRealVillage", 6);
                yield return WaitForClearScreenAndSettle(4.0f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                bool framedShrine = TryFrameTttBloodOathShrine(out Vector3 shrineCenter, out float shrineCameraYaw);
                yield return new WaitForSecondsRealtime(0.35f);
                CinemaCameraRig.SuppressAllHuds = false;
                if (framedShrine)
                {
                    // Re-pose actors right before capture so zero wandering bots walk across the front lens.
                    TryPoseTttActorsAroundShrine(shrineCenter, shrineCameraYaw);
                    SetClearOrbitShot(
                        shrineCenter,
                        4.95f,
                        1.72f,
                        shrineCameraYaw,
                        50f,
                        1.35f,
                        allowHighFallback: false,
                        orbitTargetGetter: () => shrineCenter);
                    yield return new WaitForSecondsRealtime(0.35f);
                    TryPoseTttActorsAroundShrine(shrineCenter, shrineCameraYaw);
                    yield return new WaitForSecondsRealtime(0.15f);
                }
                else
                {
                    SetClearOrbitShot(GetLocalPlayerCenter(), 9.5f, 5.8f, GetLocalPlayerYaw() + 35f, 52f, 1.4f);
                    yield return new WaitForSecondsRealtime(0.65f);
                }

                yield return CapturePngWithFallbackCoroutine("ingame_05_ttt_real_village_fog.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 6: Valheim TTT — Torchlit FjordKeep Sabotage Fixtures + Wood Role Crest
            if (ShouldCaptureScreenshotShot(6, "ttt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.48f, 0.14f);
                RunCommand("ttt_config set PrepSeconds 2");
                StartModLeg("TTT", "ClassicTtt", "FjordKeep", 6);
                yield return WaitForClearScreenAndSettle(3.5f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                RunCommand("ttt_forcerole Traitor");
                yield return new WaitForSecondsRealtime(0.8f);
                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(GetLocalPlayerCenter(), 7.4f, 3.4f, GetLocalPlayerYaw() + 25f, 50f, 1.35f);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_06_ttt_fjord_keep_grounded.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 7: Valheim Flood — Blender-Sculpted Dragon-Prow Viking Log-Raft + Wide Red-and-White Sail on Deep Fjord Water
            if (ShouldCaptureScreenshotShot(7, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.42f, 0.16f);
                StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                TryInvokeFloodShipwrightRequest("corewood_barge");
                yield return new WaitForSecondsRealtime(1.0f);
                RunCommand("flood skip");
                yield return new WaitForSecondsRealtime(4.2f);
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                Vector3 shipCenter = GetLocalShipOrPlayerCenter();
                float shipYaw = GetLocalShipOrPlayerYaw();
                SetClearOrbitShot(
                    shipCenter,
                    8.4f,
                    3.05f,
                    shipYaw + 46f,
                    48f,
                    1.55f,
                    allowHighFallback: false,
                    orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_07_flood_coastal_raft_build.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 8: Valheim Flood — War Longship + 12 Exterior Painted Gunwale Shields + Foredeck Ballista + Clean Translucent Ward Dome
            if (ShouldCaptureScreenshotShot(8, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.45f, 0.18f);
                StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                TryGrantLocalFloodGold(1500);
                yield return new WaitForSecondsRealtime(0.35f);
                TryInvokeFloodShipwrightRequest("shipwright_hull:longship");
                yield return new WaitForSecondsRealtime(1.1f);
                TryInvokeFloodShipwrightRequest("shipwright_mount:turret");
                yield return new WaitForSecondsRealtime(0.65f);
                TryInvokeFloodShipwrightRequest("shipwright_mount:ward");
                yield return new WaitForSecondsRealtime(3.2f); // Let transient purchase toast fade cleanly
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                Vector3 shipCenter = GetLocalShipOrPlayerCenter();
                float shipYaw = GetLocalShipOrPlayerYaw();
                SetClearOrbitShot(
                    shipCenter,
                    12.2f,
                    3.85f,
                    shipYaw + 112f,
                    48f,
                    1.35f,
                    allowHighFallback: false,
                    orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_08_flood_coastal_combat.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 9: Valheim Flood — 100% Upright Ashlands Drakkar Armada on Real Ocean Waves
            if (ShouldCaptureScreenshotShot(9, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.50f, 0.38f);
                StartModLeg("Flood", "RagnarokArmada", "Drakkar", 3);
                yield return WaitForClearScreenAndSettle(4.4f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(GetLocalShipOrPlayerCenter(), 19.0f, 7.6f, GetLocalShipOrPlayerYaw() + 115f, 50f, 2.0f, orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.75f);
                yield return CapturePngWithFallbackCoroutine("ingame_09_flood_drakkar_armada.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 10: Valheim Deathrun — Cliff-Framed Coastal Stone-and-Timber Viaduct (BifrostRun) with Blender Loki Lever Pedestal
            if (ShouldCaptureScreenshotShot(10, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.42f, 0.16f);
                RunCommand("dr practice loki BifrostRun");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                Vector3 lokiFocus = TryResolveDeathrunLokiPedestalFocus(out float bridgeYaw);
                SetClearOrbitShot(
                    lokiFocus,
                    5.8f,
                    2.65f,
                    bridgeYaw,
                    52f,
                    1.15f,
                    allowHighFallback: false,
                    orbitTargetGetter: () => lokiFocus);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_10_deathrun_coastal_viaduct.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 11: Valheim Deathrun — Organic Voronoi Sea-Ice Floe Archipelago + Stone-Plinth Frost-Obelisks
            if (ShouldCaptureScreenshotShot(11, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Snow", 0.46f, 0.22f);
                StartModLeg("Deathrun", "RunicSpleef", "DeepNorthShatterRink", 5);
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                Vector3 spleefCenter = TryResolveDeathrunCourseOriginOrPlayer();
                SetClearOrbitShot(
                    spleefCenter,
                    18.5f,
                    7.8f,
                    42f,
                    52f,
                    0.95f,
                    allowHighFallback: false,
                    orbitTargetGetter: () => spleefCenter);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_11_deathrun_runic_spleef.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 12: Valheim Deathrun — Nighttime Meadhall Draugr Siege under Glowing Blue Hearth Dome
            if (ShouldCaptureScreenshotShot(12, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                StartModLeg("Deathrun", "DraugrSiege", "MeadhallHoldout", 4);
                yield return WaitForClearScreenAndSettle(4.2f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                HideTutorialRavens();
                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(GetLocalPlayerCenter(), 14.5f, 6.6f, -35f, 50f, 1.4f);
                yield return new WaitForSecondsRealtime(0.65f);
                yield return CapturePngWithFallbackCoroutine("ingame_12_deathrun_grounded_siege.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            yield return StopAllAndSettle(1.0f);
            LogInfo($"=== [Screenshots] Complete: {captured}/{requested} real in-game screenshots saved to '{AutoWorldBootstrapper.OutputDir}' ===");
            Application.Quit(0);
        }

        private static IEnumerator CapturePngWithFallbackCoroutine(string fileName, bool preferCompositeUi, Action onSuccess = null)
        {
            string outPath = Path.Combine(AutoWorldBootstrapper.OutputDir, fileName);
            bool saved = false;

            if (preferCompositeUi)
            {
                bool eofCompleted = false;
                byte[] eofPng = null;
                int eofMaxRgb = 0;

                IEnumerator CaptureEof()
                {
                    yield return new WaitForEndOfFrame();
                    try
                    {
                        Texture2D screenTex = ScreenCapture.CaptureScreenshotAsTexture();
                        if (screenTex != null)
                        {
                            eofMaxRgb = SampleMaxRgb(screenTex);
                            if (eofMaxRgb > 16)
                            {
                                eofPng = ImageConversion.EncodeToPNG(screenTex);
                            }

                            UnityEngine.Object.Destroy(screenTex);
                        }
                    }
                    catch (Exception ex)
                    {
                        LogWarning($"[Screenshots] CaptureScreenshotAsTexture('{fileName}') failed: {ex.Message}");
                    }

                    eofCompleted = true;
                }

                Coroutine co = _host.StartCoroutine(CaptureEof());
                float deadline = Time.realtimeSinceStartup + 0.85f;
                while (!eofCompleted && Time.realtimeSinceStartup < deadline)
                {
                    yield return null;
                }

                if (!eofCompleted && co != null)
                {
                    try { _host.StopCoroutine(co); } catch { }
                }

                if (eofPng != null && eofPng.Length > 1024)
                {
                    File.WriteAllBytes(outPath, eofPng);
                    saved = true;
                    LogInfo($"[Screenshots] Captured composite UI+World '{fileName}' ({eofPng.Length / 1024} KB, maxRgb={eofMaxRgb}).");
                }
                else
                {
                    LogWarning($"[Screenshots] Composite capture fallback for '{fileName}' (eofCompleted={eofCompleted}, maxRgb={eofMaxRgb}).");
                }
            }

            if (!saved)
            {
                try
                {
                    saved = CaptureCameraRenderFallback(outPath, fileName);
                }
                catch (Exception ex)
                {
                    LogWarning($"[Screenshots] Camera fallback failed for '{fileName}': {ex.Message}");
                }
            }

            if (saved && onSuccess != null)
            {
                onSuccess();
            }
        }

        private static bool CaptureCameraRenderFallback(string outPath, string fileName)
        {
            GameCamera gc = GameCamera.instance;
            if (gc == null || gc.m_camera == null)
            {
                LogWarning($"[Screenshots] GameCamera unavailable for '{fileName}'.");
                return false;
            }

            const int w = 1920;
            const int h = 1080;
            RenderTexture rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)
            {
                hideFlags = HideFlags.HideAndDontSave,
                antiAliasing = 1
            };
            rt.Create();

            Texture2D tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                hideFlags = HideFlags.HideAndDontSave
            };

            RenderTexture prevActive = RenderTexture.active;
            try
            {
                UnityEngine.Camera skyCam = gc.m_skyCamera;
                if (skyCam != null && skyCam.gameObject.activeInHierarchy)
                {
                    RenderTexture prevSky = skyCam.targetTexture;
                    skyCam.targetTexture = rt;
                    skyCam.Render();
                    skyCam.targetTexture = prevSky;
                }

                UnityEngine.Camera mainCam = gc.m_camera;
                RenderTexture prevMain = mainCam.targetTexture;
                mainCam.targetTexture = rt;
                mainCam.Render();
                mainCam.targetTexture = prevMain;

                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, w, h), 0, 0, false);
                tex.Apply(false, false);

                int maxRgb = SampleMaxRgb(tex);
                byte[] png = ImageConversion.EncodeToPNG(tex);
                if (png != null && png.Length > 1024)
                {
                    File.WriteAllBytes(outPath, png);
                    LogInfo($"[Screenshots] Captured camera-RT '{fileName}' ({png.Length / 1024} KB, maxRgb={maxRgb}).");
                    return true;
                }

                return false;
            }
            finally
            {
                RenderTexture.active = prevActive;
                rt.Release();
                UnityEngine.Object.Destroy(rt);
                UnityEngine.Object.Destroy(tex);
            }
        }

        private static int SampleMaxRgb(Texture2D tex)
        {
            if (tex == null || tex.width <= 0 || tex.height <= 0)
            {
                return 0;
            }

            int maxRgb = 0;
            for (int y = 0; y < 8; y++)
            {
                int py = Mathf.Clamp((y * tex.height) / 8 + tex.height / 16, 0, tex.height - 1);
                for (int x = 0; x < 8; x++)
                {
                    int px = Mathf.Clamp((x * tex.width) / 8 + tex.width / 16, 0, tex.width - 1);
                    Color32 c = tex.GetPixel(px, py);
                    if (c.r > maxRgb) maxRgb = c.r;
                    if (c.g > maxRgb) maxRgb = c.g;
                    if (c.b > maxRgb) maxRgb = c.b;
                }
            }

            return maxRgb;
        }

        private static void SetClearOrbitShot(
            Vector3 targetCenter,
            float radius,
            float height,
            float preferredYawDeg,
            float fov,
            float lookHeightOffset,
            bool allowHighFallback = true,
            Func<Vector3> orbitTargetGetter = null)
        {
            Vector3 lookTarget = targetCenter + Vector3.up * lookHeightOffset;
            float[] yawOffsets = { 0f, 60f, -60f, 120f, -120f, 180f };
            float chosenYaw = preferredYawDeg;
            float chosenHeight = height;
            float chosenRadius = radius;
            bool foundClear = false;

            for (int elevAttempt = 0; elevAttempt < 2 && !foundClear; elevAttempt++)
            {
                float h = elevAttempt == 0
                    ? height
                    : (allowHighFallback ? height + 3.2f : Mathf.Max(1.4f, height - 0.35f));
                float r = (!allowHighFallback && elevAttempt > 0) ? Mathf.Max(3.4f, radius * 0.72f) : radius;
                for (int i = 0; i < yawOffsets.Length; i++)
                {
                    float yaw = preferredYawDeg + yawOffsets[i];
                    float rad = yaw * Mathf.Deg2Rad;
                    Vector3 offset = new Vector3(Mathf.Sin(rad) * r, h, Mathf.Cos(rad) * r);
                    Vector3 candPos = targetCenter + offset;
                    Vector3 dir = candPos - lookTarget;
                    float dist = dir.magnitude;
                    if (dist < 0.25f)
                    {
                        continue;
                    }

                    bool blocked = false;
                    RaycastHit[] hits = Physics.RaycastAll(lookTarget, dir / dist, dist, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
                    for (int hi = 0; hi < hits.Length; hi++)
                    {
                        Collider col = hits[hi].collider;
                        if (col == null || col.GetComponentInParent<Player>() != null)
                        {
                            continue;
                        }

                        if (hits[hi].distance < dist - 0.35f)
                        {
                            blocked = true;
                            break;
                        }
                    }

                    if (!blocked)
                    {
                        chosenYaw = yaw;
                        chosenHeight = h;
                        chosenRadius = r;
                        foundClear = true;
                        break;
                    }
                }
            }

            if (!foundClear)
            {
                chosenHeight = allowHighFallback ? height + 4.5f : Mathf.Max(1.5f, height - 0.2f);
                chosenRadius = Mathf.Max(3.4f, radius * 0.68f);
            }

            CinemaCameraRig.SetOrbitShot(
                orbitTargetGetter ?? GetLocalPlayerCenter,
                chosenRadius,
                chosenRadius,
                chosenHeight,
                chosenHeight,
                chosenYaw,
                0f,
                3.5f,
                fov,
                lookHeightOffset);
        }

        private static void HideJotunnDebugInfoPanel()
        {
            try
            {
                Player.m_debugMode = false;
                MonoBehaviour[] all = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] == null) continue;
                    string tn = all[i].GetType().FullName ?? string.Empty;
                    if (tn.IndexOf("Jotunn.DebugUtils.DebugInfo", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        tn.IndexOf("Jotunn.DebugUtils.HoverInfo", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        all[i].enabled = false;
                        if (all[i].gameObject != null && all[i].gameObject.name.IndexOf("Debug", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            all[i].gameObject.SetActive(false);
                        }
                    }
                }
            }
            catch { }
        }

        private static void TryPositionPlayerInGreatHallGrandNave()
        {
            try
            {
                Player local = Player.m_localPlayer;
                if (local == null) return;
                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type sam = assemblies[i].GetType("ValheimPropHunt.Arena.SkyArenaManager", false);
                    if (sam == null) continue;
                    PropertyInfo pOrigin = sam.GetProperty("ArenaOrigin", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    object val = pOrigin?.GetValue(null);
                    if (val is Vector3 origin && origin.sqrMagnitude > 1f)
                    {
                        Vector3 target = new Vector3(origin.x - 8.2f, origin.y + 0.55f, origin.z);
                        local.transform.position = target;
                        local.transform.rotation = Quaternion.Euler(0f, 90f, 0f);
                        if (local.m_body != null) local.m_body.position = target;
                        Physics.SyncTransforms();
                        LogInfo($"[Screenshots] Positioned player in VikingGreatHall grand nave at {target} (origin={origin}).");
                        return;
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryPositionPlayerInGreatHallGrandNave warning: {ex.Message}");
            }
        }

        private static bool TryFrameTttBloodOathShrine(out Vector3 shrineCenter, out float cameraYaw)
        {
            shrineCenter = GetLocalPlayerCenter();
            cameraYaw = GetLocalPlayerYaw() + 35f;
            try
            {
                Vector3? foundPos = null;
                Quaternion foundRot = Quaternion.identity;

                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type sam = assemblies[i].GetType("ValheimTTT.Arena.SkyArenaManager", false);
                    if (sam == null) continue;
                    PropertyInfo pInst = sam.GetProperty("Instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    object inst = pInst?.GetValue(null);
                    if (inst == null) break;
                    PropertyInfo pPos = sam.GetProperty("PrimaryBloodOathShrinePos", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    PropertyInfo pRot = sam.GetProperty("PrimaryBloodOathShrineRot", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    object posVal = pPos?.GetValue(inst);
                    if (posVal is Vector3 v && v.sqrMagnitude > 1f)
                    {
                        foundPos = v;
                        if (pRot?.GetValue(inst) is Quaternion q) foundRot = q;
                    }
                    break;
                }

                if (!foundPos.HasValue) return false;
                shrineCenter = foundPos.Value;

                // Clear nearby vanilla Draugr/monsters so they never photobomb the village Blood-Oath Shrine.
                MonsterAI[] monsters = UnityEngine.Object.FindObjectsByType<MonsterAI>(FindObjectsSortMode.None);
                for (int m = 0; m < monsters.Length; m++)
                {
                    if (monsters[m] != null && monsters[m].gameObject != null &&
                        Vector3.Distance(monsters[m].transform.position, shrineCenter) <= 40f)
                    {
                        monsters[m].gameObject.SetActive(false);
                    }
                }

                Vector3 front = foundRot * Vector3.forward;
                Vector3 right = foundRot * Vector3.right;
                front.y = 0f;
                if (front.sqrMagnitude < 0.001f) front = Vector3.forward;
                front.Normalize();

                Vector3 camDir = (front * 0.96f + right * 0.24f).normalized;
                cameraYaw = Mathf.Atan2(camDir.x, camDir.z) * Mathf.Rad2Deg;
                TryPoseTttActorsAroundShrine(shrineCenter, cameraYaw);
                LogInfo($"[Screenshots] Framed TTT Blood-Oath Shrine at {shrineCenter} (camYaw={cameraYaw:F1}).");
                return true;
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryFrameTttBloodOathShrine warning: {ex.Message}");
                return false;
            }
        }

        private static void TryPoseTttActorsAroundShrine(Vector3 shrineCenter, float cameraYawDeg)
        {
            try
            {
                float rad = cameraYawDeg * Mathf.Deg2Rad;
                Vector3 camForward = new Vector3(Mathf.Sin(rad), 0f, Mathf.Cos(rad)).normalized; // From shrine toward camera
                Vector3 camRight = new Vector3(camForward.z, 0f, -camForward.x);

                // 4 respectful flanking positions outside the +-42 deg front camera corridor (matches mockup_v2_03!)
                Vector3[] slots =
                {
                    shrineCenter - camRight * 3.25f + camForward * 1.15f, // Left foreground flank
                    shrineCenter + camRight * 3.35f + camForward * 1.10f, // Right foreground flank
                    shrineCenter - camRight * 2.75f - camForward * 1.85f, // Back-left flank
                    shrineCenter + camRight * 2.85f - camForward * 1.85f  // Back-right flank
                };

                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Vector3 pPos = ResolveGroundNear(slots[0]);
                    local.transform.position = pPos;
                    local.transform.rotation = Quaternion.LookRotation((shrineCenter - pPos).normalized, Vector3.up);
                    if (local.m_body != null) local.m_body.position = pPos;
                }

                // Pose TTT bot avatars cleanly onto the remaining flanking slots, pushing extras out of frame.
                MonoBehaviour[] all = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                int slotIdx = 1;
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] == null || all[i].gameObject == null) continue;
                    string tn = all[i].GetType().Name;
                    if (tn.IndexOf("BotVisual", StringComparison.OrdinalIgnoreCase) < 0 &&
                        tn.IndexOf("TttBot", StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        continue;
                    }

                    Transform tf = all[i].transform;
                    Vector3 dest = slotIdx < slots.Length
                        ? ResolveGroundNear(slots[slotIdx++])
                        : ResolveGroundNear(shrineCenter + camForward * 9.5f + camRight * ((slotIdx++ - 3) * 2.5f));
                    tf.position = dest;
                    Vector3 look = shrineCenter - dest;
                    look.y = 0f;
                    if (look.sqrMagnitude > 0.01f)
                    {
                        tf.rotation = Quaternion.LookRotation(look.normalized, Vector3.up);
                    }
                }

                Physics.SyncTransforms();
            }
            catch { }
        }

        private static Vector3 TryResolveDeathrunCourseOriginOrPlayer()
        {
            try
            {
                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type cm = assemblies[i].GetType("ValheimDeathrun.Arena.DeathrunCourseManager", false);
                    if (cm == null) continue;
                    PropertyInfo pOrigin = cm.GetProperty("CourseOrigin", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (pOrigin?.GetValue(null) is Vector3 v && v.sqrMagnitude > 1f)
                    {
                        return new Vector3(v.x, v.y + 24.0f, v.z);
                    }
                }
            }
            catch { }

            return GetLocalPlayerCenter();
        }

        private static Vector3 TryResolveDeathrunLokiPedestalFocus(out float bridgeYaw)
        {
            Vector3 playerPos = GetLocalPlayerCenter();
            bridgeYaw = GetLocalPlayerYaw() + 168f;
            try
            {
                // Find the closest active Deathrun_LokiPedestal or keep player + bridge center in frame
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                Transform best = null;
                float bestDist = 35f;
                for (int i = 0; i < transforms.Length; i++)
                {
                    if (transforms[i] == null) continue;
                    if (transforms[i].name.IndexOf("LokiPedestal", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        float d = Vector3.Distance(transforms[i].position, playerPos);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            best = transforms[i];
                        }
                    }
                }

                if (best != null)
                {
                    Vector3 focus = Vector3.Lerp(playerPos, best.position, 0.55f);
                    Vector3 toBridge = (best.position - playerPos);
                    toBridge.y = 0f;
                    if (toBridge.sqrMagnitude > 0.05f)
                    {
                        bridgeYaw = Mathf.Atan2(-toBridge.x, -toBridge.z) * Mathf.Rad2Deg - 28f;
                    }
                    return focus;
                }
            }
            catch { }

            return playerPos;
        }

        private static void TryGrantLocalFloodGold(int amount)
        {
            try
            {
                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type st = assemblies[i].GetType("ValheimFlood.Match.FloodStateMachine", false);
                    if (st == null) continue;
                    MethodInfo grantTest = st.GetMethod("GrantBonusGoldForTestingServer", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (grantTest != null)
                    {
                        grantTest.Invoke(null, new object[] { amount });
                        LogInfo($"[Screenshots] Granted +{amount}g via FloodStateMachine.GrantBonusGoldForTestingServer.");
                        return;
                    }
                    return;
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryGrantLocalFloodGold({amount}) warning: {ex.Message}");
            }
        }

        private static void TryInvokeFloodShipwrightRequest(string templateId)
        {
            try
            {
                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type t = assemblies[i].GetType("ValheimFlood.Match.FloodStateMachine", false);
                    if (t != null)
                    {
                        MethodInfo mi = t.GetMethod("RequestStarterRaftClient", BindingFlags.Public | BindingFlags.Static);
                        mi?.Invoke(null, new object[] { templateId, false });
                        LogInfo($"[Screenshots] Requested Shipwright upgrade '{templateId}'.");
                        return;
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryInvokeFloodShipwrightRequest('{templateId}') warning: {ex.Message}");
            }
        }

        private static void TrySetPartyHubModalOpen(bool open)
        {
            try
            {
                Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                for (int i = 0; i < assemblies.Length; i++)
                {
                    Type t = assemblies[i].GetType("ValheimPartyHub.UI.PartyHubModal", false);
                    if (t != null)
                    {
                        MethodInfo mi = t.GetMethod(open ? "Open" : "Close", BindingFlags.Public | BindingFlags.Static);
                        mi?.Invoke(null, null);
                        return;
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TrySetPartyHubModalOpen({open}) warning: {ex.Message}");
            }
        }

        private static int CountInventoryPrefab(Inventory inv, string prefabName)
        {
            if (inv == null || string.IsNullOrEmpty(prefabName))
            {
                return 0;
            }

            int total = 0;
            var items = inv.GetAllItems();
            if (items == null)
            {
                return 0;
            }

            for (int i = 0; i < items.Count; i++)
            {
                ItemDrop.ItemData item = items[i];
                if (item == null || item.m_dropPrefab == null)
                {
                    continue;
                }

                string name = item.m_dropPrefab.name;
                if (name.EndsWith("(Clone)", StringComparison.Ordinal))
                {
                    name = name.Substring(0, name.Length - 7).Trim();
                }

                if (string.Equals(name, prefabName, StringComparison.OrdinalIgnoreCase))
                {
                    total += item.m_stack;
                }
            }

            return total;
        }

        // ====================================================================
        // Interactive Co-Director Hotkeys ([F10] / [F11] / [F12])
        // ====================================================================

        private static void HandleCoDirectorHotkeys()
        {
            if (Input.GetKeyDown(KeyCode.F10))
            {
                ToggleManualRecording();
            }

            if (Input.GetKeyDown(KeyCode.F11))
            {
                ToggleCoDirectCinemaCamera();
            }

            if (Input.GetKeyDown(KeyCode.F12) && !_coDirectStagingBusy)
            {
                _coDirectSceneIndex = (_coDirectSceneIndex + 1) % AllGameplayTakeIds.Length;
                string nextTakeId = AllGameplayTakeIds[_coDirectSceneIndex];
                _host.StartCoroutine(StageCoDirectPresetCoroutine(nextTakeId, _coDirectSceneIndex + 1));
            }
        }

        private static void ToggleManualRecording()
        {
            try
            {
                if (GpuFfmpegRecorder.IsRecording)
                {
                    TakeCaptureResult result = GpuFfmpegRecorder.StopTakeAndMuxSync();
                    LogTakeResult(result);
                    string status = result.Success
                        ? $"Saved {result.TakeId}.mp4 ({result.DurationSec:F1}s, {result.FramesWritten}f, peak {result.AudioPeakDbFs:F1}dB)"
                        : $"Recording failed: {result.Error}";
                    ShowDirectorToast(status);
                }
                else
                {
                    Directory.CreateDirectory(AutoWorldBootstrapper.RawTakesDir);
                    string takeId = AllocateNextCoDirectTakeId();
                    AudioListenerTap.SoloMusicMode = false;
                    AudioListenerTap.MusicMutedForGameplay = true;
                    AudioListenerTap.EnsureAttached();

                    GpuFfmpegRecorder.StartTake(_host, takeId, AutoWorldBootstrapper.RawTakesDir, recordAudio: true);
                    LogInfo($"[CoDirector] Started manual recording '{takeId}' -> {AutoWorldBootstrapper.RawTakesDir}");
                    ShowDirectorToast($"REC ● {takeId}.mp4 — Press [F10] to Stop");
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[CoDirector] ToggleManualRecording error: {ex.Message}");
            }
        }

        private static void ToggleCoDirectCinemaCamera()
        {
            _coDirectCinemaActive = !_coDirectCinemaActive;
            if (_coDirectCinemaActive)
            {
                CinemaCameraRig.SuppressAllHuds = true;
                CinemaCameraRig.SetOrbitShot(
                    GetLocalPlayerCenter,
                    radiusStart: 7.5f,
                    radiusEnd: 6.5f,
                    heightStart: 3.2f,
                    heightEnd: 2.6f,
                    startYawDeg: GetLocalPlayerYaw() + 145f,
                    sweepYawDeg: 360f,
                    durationSec: 28f,
                    fov: 44f,
                    lookHeightOffset: 1.35f);
                ShowDirectorToast("Cinema Camera ON (HUD hidden) — [F11] to release");
            }
            else
            {
                CinemaCameraRig.SuppressAllHuds = false;
                CinemaCameraRig.Release();
                ShowDirectorToast("Cinema Camera OFF — Gameplay Camera Restored");
            }
        }

        private static IEnumerator StageCoDirectPresetCoroutine(string takeId, int ordinal)
        {
            _coDirectStagingBusy = true;
            try
            {
                if (GpuFfmpegRecorder.IsRecording)
                {
                    GpuFfmpegRecorder.StopTakeAndMuxSync();
                }

                CinemaCameraRig.Release();
                _coDirectCinemaActive = false;
                CinemaCameraRig.SuppressAllHuds = false;

                ShowDirectorToast($"Staging {ordinal}/{AllGameplayTakeIds.Length}: {takeId}...");
                yield return StageTakeSceneOnly(takeId);
                ShowDirectorToast(
                    $"Staged {ordinal}/{AllGameplayTakeIds.Length}: {takeId}  |  [F10] Record  [F11] Cinema Cam");
            }
            finally
            {
                _coDirectStagingBusy = false;
            }
        }

        private static string AllocateNextCoDirectTakeId()
        {
            int next = Math.Max(1, _coDirectTakeCounter + 1);
            try
            {
                while (File.Exists(Path.Combine(AutoWorldBootstrapper.RawTakesDir, $"codirect_{next:00}.mp4")))
                {
                    next++;
                }
            }
            catch
            {
                // Ignore IO lookup issues and proceed with counter.
            }

            _coDirectTakeCounter = next;
            return $"codirect_{next:00}";
        }

        // ====================================================================
        // Automated Capture Pipeline (Smoke + Full 3-Music + 16-Take Slate)
        // ====================================================================

        private static IEnumerator RunAutoShootPipeline()
        {
            string filter = AutoWorldBootstrapper.FilterRaw ?? "all";
            LogInfo($"=== Starting AutoShoot Pipeline (filter='{filter}') ===");

            Directory.CreateDirectory(AutoWorldBootstrapper.OutputDir);
            Directory.CreateDirectory(AutoWorldBootstrapper.AudioDir);

            AudioListenerTap.EnsureAttached();

            yield return new WaitForSecondsRealtime(1.0f);

            if (string.Equals(filter, "smoke", StringComparison.OrdinalIgnoreCase))
            {
                yield return RunSmokeTestPipeline();
            }
            else
            {
                yield return RunFilteredFullSlatePipeline(filter);
            }

            WriteManifestJson(filter);

            CinemaCameraRig.SuppressAllHuds = false;
            CinemaCameraRig.Release();
            StopAllActiveModes();

            LogInfo("=== AutoShoot Pipeline Complete — Exiting Valheim Cleanly ===");
            yield return new WaitForSecondsRealtime(0.75f);
            Application.Quit();
        }

        private static IEnumerator RunSmokeTestPipeline()
        {
            LogInfo("[Smoke] Step 1/2: Capturing 5.0s real Valheim meadows music stem -> music_test.wav");
            yield return RecordMusicStem(
                new MusicStemSpec("music_test", 5.0f, new[] { "meadows", "home", "Meadows" }, false));

            LogInfo("[Smoke] Step 2/2: Staging golden-hour Meadows campfire + Viking emote -> smoke.mp4 (4.0s)");
            AudioListenerTap.SoloMusicMode = false;
            AudioListenerTap.MusicMutedForGameplay = true;

            yield return StopAllAndSettle(1.0f);

            yield return StreamAndPlaceOnGroundCoroutine(AutoWorldBootstrapper.MeadowsAnchorPos, Quaternion.identity);

            AutoWorldBootstrapper.PrepareHeroActor(Player.m_localPlayer);
            SetMood("Clear", 0.42f, 0.15f);
            yield return new WaitForSecondsRealtime(0.6f);

            Vector3 heroPos = ResolveGroundNear(GetLocalPlayerPos());
            Vector3 firePos = ResolveGroundNear(heroPos + GetLocalPlayerForward() * 2.5f);
            ClearNearbyFoliage(firePos, 9.5f);
            SpawnStagePrefab("fire_pit", firePos, Quaternion.identity);
            FaceLocalPlayerToward(firePos);

            yield return new WaitForSecondsRealtime(0.8f);

            TriggerPlayerEmote("cheer");

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => Vector3.Lerp(GetLocalPlayerPos(), firePos, 0.35f),
                radiusStart: 4.8f,
                radiusEnd: 3.9f,
                heightStart: 1.9f,
                heightEnd: 1.5f,
                startYawDeg: GetLocalPlayerYaw() + 38f,
                sweepYawDeg: 58f,
                durationSec: 4.2f,
                fov: 44f,
                lookHeightOffset: 1.15f);

            GpuFfmpegRecorder.StartTake(_host, "smoke", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(4.0f);

            TakeCaptureResult res = GpuFfmpegRecorder.StopTakeAndMuxSync();
            RecordedTakes.Add(res);
            LogTakeResult(res);

            CinemaCameraRig.Release();
            CinemaCameraRig.SuppressAllHuds = false;
            CleanupStageObjects();
        }

        private static IEnumerator RunFilteredFullSlatePipeline(string filterRaw)
        {
            List<string> filterTokens = ParseFilterTokens(filterRaw);
            bool runAll = filterTokens.Count == 0 ||
                          ContainsIgnoreCase(filterTokens, "all");
            bool runAllMusic = runAll || ContainsIgnoreCase(filterTokens, "music");

            // Part 1: Capture 3 authentic Valheim music stems into trailers/public/real-audio/
            for (int i = 0; i < AllMusicStems.Length; i++)
            {
                MusicStemSpec stem = AllMusicStems[i];
                if (runAllMusic || ContainsIgnoreCase(filterTokens, stem.Id))
                {
                    yield return RecordMusicStem(stem);
                }
            }

            // Part 2: Capture gameplay takes with music muted so our stems mix cleanly in post.
            AudioListenerTap.SoloMusicMode = false;
            AudioListenerTap.MusicMutedForGameplay = true;
            StopGameMusicSafe();

            for (int i = 0; i < AllGameplayTakeIds.Length; i++)
            {
                string takeId = AllGameplayTakeIds[i];
                if (!runAll && !ContainsIgnoreCase(filterTokens, takeId))
                {
                    continue;
                }

                LogInfo($"--- Shooting Take [{i + 1}/{AllGameplayTakeIds.Length}]: {takeId} ---");
                yield return ExecuteSingleTake(takeId);
            }
        }

        // ====================================================================
        // Real Valheim Music Stem Recording
        // ====================================================================

        private static IEnumerator RecordMusicStem(MusicStemSpec spec)
        {
            string wavPath = Path.Combine(AutoWorldBootstrapper.AudioDir, spec.Id + ".wav");
            LogInfo($"[MusicStem] Recording '{spec.Id}' ({spec.DurationSec:F1}s) -> {wavPath}");

            AudioListenerTap.MusicMutedForGameplay = false;
            AudioListenerTap.SoloMusicMode = true;
            AudioListenerTap.EnsureAttached();

            string resolvedTrackName = StartBestValheimMusic(spec.CandidateNames, spec.IsCombatTrack);
            yield return new WaitForSecondsRealtime(0.75f);

            AudioListenerTap.StartWavCapture(wavPath);

            float elapsed = 0f;
            float combatRefresh = 0f;
            while (elapsed < spec.DurationSec)
            {
                float step = Mathf.Min(0.25f, spec.DurationSec - elapsed);
                yield return new WaitForSecondsRealtime(step);
                elapsed += step;
                combatRefresh += step;

                if (spec.IsCombatTrack && combatRefresh >= 3.0f)
                {
                    combatRefresh = 0f;
                    try
                    {
                        MusicMan.instance?.ResetCombatTimer();
                    }
                    catch
                    {
                        // Non-fatal.
                    }
                }
            }

            AudioCaptureStats stats = AudioListenerTap.StopWavCapture();
            AudioListenerTap.SoloMusicMode = false;
            AudioListenerTap.MusicMutedForGameplay = true;
            StopGameMusicSafe();

            RecordedMusicStems.Add(new MusicStemManifestEntry
            {
                Id = spec.Id,
                TrackName = resolvedTrackName,
                Path = stats.Path ?? wavPath,
                DurationSec = stats.DurationSec,
                SampleRate = stats.SampleRate,
                PeakDbFs = stats.PeakDbFs,
                RmsDbFs = stats.RmsDbFs,
                TotalSamples = stats.TotalSamples
            });

            LogInfo(
                $"[MusicStem] Done '{spec.Id}' (track='{resolvedTrackName}'): " +
                $"dur={stats.DurationSec:F2}s, sr={stats.SampleRate}Hz, samples={stats.TotalSamples}, " +
                $"peak={stats.PeakDbFs:F1} dBFS, rms={stats.RmsDbFs:F1} dBFS.");

            yield return new WaitForSecondsRealtime(0.4f);
        }

        private static string StartBestValheimMusic(string[] candidates, bool isCombat)
        {
            MusicMan music = MusicMan.instance;
            if (music == null)
            {
                LogWarning("MusicMan.instance is null; cannot trigger Valheim track.");
                return "none";
            }

            try
            {
                music.Reset();

                MusicMan.NamedMusic chosen = FindValidNamedMusic(music, candidates);
                if (chosen != null)
                {
                    music.LocationMusic(chosen.m_name);
                    if (isCombat)
                    {
                        music.ResetCombatTimer();
                        music.TriggerMusic(chosen.m_name);
                    }

                    music.StartMusic(chosen);
                    return chosen.m_name;
                }

                if (candidates != null && candidates.Length > 0)
                {
                    music.StartMusic(candidates[0]);
                    return candidates[0];
                }
            }
            catch (Exception ex)
            {
                LogWarning($"StartBestValheimMusic error: {ex.Message}");
            }

            return "unknown";
        }

        private static MusicMan.NamedMusic FindValidNamedMusic(MusicMan music, string[] candidates)
        {
            List<MusicMan.NamedMusic> list = music.m_music;
            if (list == null || list.Count == 0)
            {
                return null;
            }

            // Pass 1: exact name match with non-null AudioClip.
            if (candidates != null)
            {
                for (int c = 0; c < candidates.Length; c++)
                {
                    string target = candidates[c];
                    for (int i = 0; i < list.Count; i++)
                    {
                        MusicMan.NamedMusic entry = list[i];
                        if (entry != null &&
                            HasValidClip(entry) &&
                            string.Equals(entry.m_name, target, StringComparison.OrdinalIgnoreCase))
                        {
                            return entry;
                        }
                    }
                }

                // Pass 2: substring match with non-null AudioClip.
                for (int c = 0; c < candidates.Length; c++)
                {
                    string target = candidates[c];
                    for (int i = 0; i < list.Count; i++)
                    {
                        MusicMan.NamedMusic entry = list[i];
                        if (entry != null &&
                            HasValidClip(entry) &&
                            !string.IsNullOrEmpty(entry.m_name) &&
                            entry.m_name.IndexOf(target, StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            return entry;
                        }
                    }
                }
            }

            // Pass 3: first valid clip in MusicMan so we never record silence.
            for (int i = 0; i < list.Count; i++)
            {
                if (list[i] != null && HasValidClip(list[i]))
                {
                    return list[i];
                }
            }

            return null;
        }

        private static bool HasValidClip(MusicMan.NamedMusic entry)
        {
            if (entry.m_clips == null || entry.m_clips.Length == 0)
            {
                return false;
            }

            for (int i = 0; i < entry.m_clips.Length; i++)
            {
                if (entry.m_clips[i] != null)
                {
                    return true;
                }
            }

            return false;
        }

        private static void StopGameMusicSafe()
        {
            try
            {
                if (MusicMan.instance != null)
                {
                    MusicMan.instance.LocationMusic(string.Empty);
                    MusicMan.instance.StopMusic();
                    MusicMan.instance.Reset();
                }
            }
            catch
            {
                // Ignore.
            }
        }

        // ====================================================================
        // Individual Take Execution & Choreography (All 16 Takes)
        // ====================================================================

        private static IEnumerator ExecuteSingleTake(string takeId)
        {
            yield return StopAllAndSettle(1.5f);

            AudioListenerTap.SoloMusicMode = false;
            AudioListenerTap.MusicMutedForGameplay = true;
            StopGameMusicSafe();

            switch (takeId.ToLowerInvariant())
            {
                case "suite_campfire":
                    yield return Shoot_SuiteCampfire();
                    break;
                case "suite_podium":
                    yield return Shoot_SuitePodium();
                    break;
                case "ph_morph":
                    yield return Shoot_PropHuntMorph();
                    break;
                case "ph_closecall":
                    yield return Shoot_PropHuntCloseCall();
                    break;
                case "ph_escape":
                    yield return Shoot_PropHuntEscape();
                    break;
                case "ph_crowd":
                    yield return Shoot_PropHuntCrowd();
                    break;
                case "ttt_paranoia":
                    yield return Shoot_TttParanoia();
                    break;
                case "ttt_sabotage":
                    yield return Shoot_TttSabotage();
                    break;
                case "ttt_detective":
                    yield return Shoot_TttDetective();
                    break;
                case "flood_build":
                    yield return Shoot_FloodBuild();
                    break;
                case "flood_boil_sink":
                    yield return Shoot_FloodBoilSink();
                    break;
                case "flood_drakkar":
                    yield return Shoot_FloodDrakkar();
                    break;
                case "dr_lever_drop":
                    yield return Shoot_DeathrunLeverDrop();
                    break;
                case "dr_crushers":
                    yield return Shoot_DeathrunCrushers();
                    break;
                case "dr_spleef":
                    yield return Shoot_DeathrunSpleef();
                    break;
                case "dr_potato_siege":
                    yield return Shoot_DeathrunPotatoSiege();
                    break;
                default:
                    LogWarning($"Unknown takeId '{takeId}' — skipping.");
                    break;
            }

            CinemaCameraRig.Release();
            CinemaCameraRig.SuppressAllHuds = false;
            CleanupStageObjects();
        }

        private static IEnumerator StageTakeSceneOnly(string takeId)
        {
            yield return StopAllAndSettle(1.2f);
            switch (takeId.ToLowerInvariant())
            {
                case "suite_campfire":
                    yield return StreamAndPlaceOnGroundCoroutine(AutoWorldBootstrapper.MeadowsAnchorPos, Quaternion.identity);
                    StageMeadowsCampfireProps(out _);
                    break;
                case "suite_podium":
                    yield return StreamAndPlaceOnGroundCoroutine(AutoWorldBootstrapper.MeadowsAnchorPos, Quaternion.identity);
                    StageMeadowsPodiumProps(out _);
                    break;
                case "ph_morph":
                case "ph_closecall":
                    SetMood("Clear", 0.66f, 0.15f);
                    StartModLeg("PropHunt", "Standard", "TavernCourtyard", 3);
                    yield return new WaitForSecondsRealtime(3.0f);
                    break;
                case "ph_escape":
                    SetMood("Clear", 0.70f, 0.2f);
                    StartModLeg("PropHunt", "Standard", "DvergrDockyard", 3);
                    yield return new WaitForSecondsRealtime(3.0f);
                    break;
                case "ph_crowd":
                    SetMood("Clear", 0.45f, 0.1f);
                    StartModLeg("PropHunt", "GuessWho", "VikingMeadhall", 3);
                    yield return new WaitForSecondsRealtime(3.0f);
                    break;
                case "ttt_paranoia":
                case "ttt_sabotage":
                    SetMood("Misty", 0.68f, 0.25f);
                    RunCommand("ttt_config set PrepSeconds 2");
                    StartModLeg("TTT", "ClassicTtt", "FjordKeep", 6);
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
                case "ttt_detective":
                    SetMood("Clear", 0.78f, 0.15f);
                    RunCommand("ttt_config set PrepSeconds 2");
                    StartModLeg("TTT", "ClassicTtt", "MeadhallVillage", 6);
                    yield return new WaitForSecondsRealtime(3.2f);
                    RunCommand("ttt_forcerole Detective");
                    break;
                case "flood_build":
                    SetMood("Clear", 0.42f, 0.25f);
                    StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3);
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
                case "flood_boil_sink":
                    SetMood("ThunderStorm", 0.62f, 0.75f);
                    StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");
                    yield return new WaitForSecondsRealtime(3.0f);
                    RunCommand("flood skip");
                    break;
                case "flood_drakkar":
                    SetMood("ThunderStorm", 0.58f, 0.85f);
                    StartModLeg("Flood", "RagnarokArmada", "Drakkar", 3);
                    yield return new WaitForSecondsRealtime(3.5f);
                    break;
                case "dr_lever_drop":
                    SetMood("Clear", 0.38f, 0.2f);
                    RunCommand("dr practice loki BifrostRun");
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
                case "dr_crushers":
                    SetMood("Ashlands_ashrain", 0.60f, 0.45f);
                    StartModLeg("Deathrun", "LokisGauntlet", "AshlandsForgeRun", 5, "Chaos");
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
                case "dr_spleef":
                    SetMood("Snow", 0.48f, 0.35f);
                    StartModLeg("Deathrun", "RunicSpleef", "DeepNorthShatterRink", 6);
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
                case "dr_potato_siege":
                    SetMood("Clear", 0.73f, 0.2f);
                    StartModLeg("Deathrun", "HotPotato", "BifrostIslandPads", 6);
                    yield return new WaitForSecondsRealtime(3.2f);
                    break;
            }
        }

        // ---- 1. suite_campfire (6.0s) ----
        private static IEnumerator Shoot_SuiteCampfire()
        {
            yield return StreamAndPlaceOnGroundCoroutine(AutoWorldBootstrapper.MeadowsAnchorPos, Quaternion.identity);

            StageMeadowsCampfireProps(out Vector3 fireCenter);
            yield return new WaitForSecondsRealtime(1.2f);

            TriggerPlayerEmote("cheer");

            Vector3 p0 = fireCenter + new Vector3(-6.2f, 2.4f, -4.8f);
            Vector3 p1 = fireCenter + new Vector3(-1.4f, 1.9f, -5.2f);
            Vector3 p2 = fireCenter + new Vector3(4.5f, 2.2f, -3.4f);
            Vector3 lookA = fireCenter + Vector3.up * 1.15f;
            Vector3 lookB = GetLocalPlayerPos() + Vector3.up * 1.35f;

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetSplineShot(
                new[] { p0, p1, p2 },
                new[] { lookA, lookB, lookA },
                durationSec: 6.2f,
                fovStart: 46f,
                fovEnd: 40f,
                swayAmplitude: 0.035f);

            GpuFfmpegRecorder.StartTake(_host, "suite_campfire", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(2.8f);
            TriggerPlayerEmote("wave");
            yield return new WaitForSecondsRealtime(3.2f);

            FinishAndRecordTake();
        }

        // ---- 2. suite_podium (6.0s) ----
        private static IEnumerator Shoot_SuitePodium()
        {
            yield return StreamAndPlaceOnGroundCoroutine(AutoWorldBootstrapper.MeadowsAnchorPos, Quaternion.identity);

            StageMeadowsPodiumProps(out Vector3 podiumCenter);
            yield return new WaitForSecondsRealtime(1.2f);

            TriggerPlayerEmote("roar");
            SpawnStageVfx("vfx_LevelUp", podiumCenter + Vector3.up * 1.2f);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => podiumCenter,
                radiusStart: 6.4f,
                radiusEnd: 4.5f,
                heightStart: 1.8f,
                heightEnd: 2.9f,
                startYawDeg: GetLocalPlayerYaw() - 42f,
                sweepYawDeg: 86f,
                durationSec: 6.2f,
                fov: 43f,
                lookHeightOffset: 1.45f);

            GpuFfmpegRecorder.StartTake(_host, "suite_podium", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(2.0f);
            TriggerPlayerEmote("cheer");
            SpawnStageVfx("vfx_spawn", podiumCenter + new Vector3(-2.1f, 1.4f, 0.5f));
            SpawnStageVfx("vfx_spawn", podiumCenter + new Vector3(2.1f, 1.4f, 0.5f));
            yield return new WaitForSecondsRealtime(2.1f);
            TriggerPlayerEmote("dance");
            yield return new WaitForSecondsRealtime(1.9f);

            FinishAndRecordTake();
        }

        // ---- 3. ph_morph (4.5s) ----
        private static IEnumerator Shoot_PropHuntMorph()
        {
            SetMood("Clear", 0.44f, 0.12f);
            RunCommand("ph bots 2");
            RunCommand("ph hiderbots 3");
            RunCommand("ph practice hider OpenWorldMeadows");

            yield return WaitForClearScreenAndSettle(4.2f, 45.0f);

            Vector3 heroPos = GetLocalPlayerPos();
            Vector3 barrelPos = ResolveGroundNear(heroPos + GetLocalPlayerForward() * 2.0f);
            SpawnStagePrefab("piece_chest_barrel", barrelPos, Quaternion.identity);
            FaceLocalPlayerToward(barrelPos);

            yield return new WaitForSecondsRealtime(0.4f);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                GetLocalPlayerCenter,
                radiusStart: 5.2f,
                radiusEnd: 3.6f,
                heightStart: 2.2f,
                heightEnd: 1.5f,
                startYawDeg: GetLocalPlayerYaw() + 28f,
                sweepYawDeg: 62f,
                durationSec: 4.7f,
                fov: 45f,
                lookHeightOffset: 0.9f);

            GpuFfmpegRecorder.StartTake(_host, "ph_morph", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.2f);

            TryPropHuntMorphIntoProp("piece_chest_barrel");
            SpawnStageVfx("vfx_Place_wood_floor", GetLocalPlayerPos() + Vector3.up * 0.35f);

            yield return new WaitForSecondsRealtime(3.3f);
            FinishAndRecordTake();
        }

        // ---- 4. ph_closecall (5.5s) ----
        private static IEnumerator Shoot_PropHuntCloseCall()
        {
            SetMood("Clear", 0.46f, 0.15f);
            RunCommand("ph bots 2");
            RunCommand("ph hiderbots 3");
            StartModLeg("PropHunt", "Standard", "TavernCourtyard", 3);

            yield return WaitForClearScreenAndSettle(4.5f, 45.0f);

            TryPropHuntMorphIntoProp("piece_chest_barrel");
            yield return new WaitForSecondsRealtime(0.5f);

            Vector3 origin = GetLocalPlayerPos();
            Vector3 fwd = GetLocalPlayerForward();
            Vector3 right = Vector3.Cross(Vector3.up, fwd).normalized;

            Vector3 p0 = origin + right * -2.6f + fwd * 2.6f + Vector3.up * 2.1f;
            Vector3 p1 = origin + right * 0.4f + fwd * 2.9f + Vector3.up * 1.9f;
            Vector3 p2 = origin + right * 2.7f + fwd * 1.8f + Vector3.up * 2.3f;
            Vector3 lookTarget = origin + Vector3.up * 0.75f;

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetSplineShot(
                new[] { p0, p1, p2 },
                new[] { lookTarget, lookTarget, lookTarget + fwd * 1.2f },
                durationSec: 5.7f,
                fovStart: 45f,
                fovEnd: 39f,
                swayAmplitude: 0.04f);

            GpuFfmpegRecorder.StartTake(_host, "ph_closecall", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(2.4f);
            RunCommand("ph taunt");
            yield return new WaitForSecondsRealtime(3.1f);

            FinishAndRecordTake();
        }

        // ---- 5. ph_escape (6.0s) ----
        private static IEnumerator Shoot_PropHuntEscape()
        {
            SetMood("Clear", 0.46f, 0.22f);
            RunCommand("ph bots 2");
            RunCommand("ph hiderbots 3");
            RunCommand("ph practice hider OpenWorldMeadows");

            yield return WaitForClearScreenAndSettle(4.2f, 45.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            TryPropHuntMorphIntoProp("piece_chest_barrel");
            yield return new WaitForSecondsRealtime(0.4f);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetFollowShot(
                GetLocalPlayerCenter,
                worldOffsetStart: new Vector3(-3.8f, 2.3f, -4.0f),
                worldOffsetEnd: new Vector3(3.8f, 2.6f, -3.5f),
                durationSec: 6.2f,
                fov: 46f,
                lookHeightOffset: 0.95f,
                swayAmplitude: 0.06f);

            GpuFfmpegRecorder.StartTake(_host, "ph_escape", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.1f);

            RunCommand("ph taunt");
            yield return new WaitForSecondsRealtime(0.5f);
            TryPropHuntSmokePuff(GetLocalPlayerPos());

            // Lively barrel dash across sunlit Valheim Meadows grass.
            yield return GlideLocalPlayerForward(durationSec: 1.8f, speedMetersPerSec: 2.6f);
            yield return new WaitForSecondsRealtime(2.6f);

            FinishAndRecordTake();
        }

        // ---- 6. ph_crowd (5.0s) ----
        private static IEnumerator Shoot_PropHuntCrowd()
        {
            SetMood("Clear", 0.44f, 0.1f);
            RunCommand("ph mode guesswho");
            RunCommand("ph bots 3");
            RunCommand("ph hiderbots 4");
            RunCommand("ph start VikingMeadhall");

            yield return WaitForClearScreenAndSettle(4.5f, 45.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Vector3 center = GetLocalPlayerPos();
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => center,
                radiusStart: 6.8f,
                radiusEnd: 5.0f,
                heightStart: 3.1f,
                heightEnd: 2.2f,
                startYawDeg: GetLocalPlayerYaw() + 25f,
                sweepYawDeg: 85f,
                durationSec: 5.2f,
                fov: 48f,
                lookHeightOffset: 1.35f);

            GpuFfmpegRecorder.StartTake(_host, "ph_crowd", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(5.0f);

            FinishAndRecordTake();
        }

        // ---- 7. ttt_paranoia (5.5s) ----
        private static IEnumerator Shoot_TttParanoia()
        {
            SetMood("Misty", 0.45f, 0.25f);
            RunCommand("ttt_config set PrepSeconds 2");
            StartModLeg("TTT", "ClassicTtt", "OpenWorldMeadowsVillage", 6);

            yield return WaitForClearScreenAndSettle(4.5f, 45.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                GetLocalPlayerCenter,
                radiusStart: 5.4f,
                radiusEnd: 4.0f,
                heightStart: 2.4f,
                heightEnd: 1.9f,
                startYawDeg: GetLocalPlayerYaw() + 35f,
                sweepYawDeg: 75f,
                durationSec: 5.7f,
                fov: 45f,
                lookHeightOffset: 1.35f);

            GpuFfmpegRecorder.StartTake(_host, "ttt_paranoia", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(5.5f);

            FinishAndRecordTake();
        }

        // ---- 8. ttt_sabotage (5.5s) ----
        private static IEnumerator Shoot_TttSabotage()
        {
            SetMood("Clear", 0.48f, 0.22f);
            RunCommand("ttt_config set PrepSeconds 2");
            StartModLeg("TTT", "ClassicTtt", "FjordKeep", 6);

            yield return WaitForClearScreenAndSettle(3.5f, 45.0f);
            RunCommand("ttt_forcerole Traitor");
            yield return new WaitForSecondsRealtime(0.8f);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                GetLocalPlayerCenter,
                radiusStart: 5.2f,
                radiusEnd: 9.8f,
                heightStart: 2.0f,
                heightEnd: 5.2f,
                startYawDeg: GetLocalPlayerYaw() + 20f,
                sweepYawDeg: 75f,
                durationSec: 5.7f,
                fov: 45f,
                lookHeightOffset: 1.4f);

            GpuFfmpegRecorder.StartTake(_host, "ttt_sabotage", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.3f);

            // Trigger authentic Fenrir Eclipse blackout sabotage!
            RunCommand("ttt_eclipse");
            SpawnStageVfx("vfx_HitSparks", GetLocalPlayerPos() + Vector3.up * 1.2f);
            SetMood("Crypt", 0.04f, 0.7f);

            yield return new WaitForSecondsRealtime(4.2f);
            FinishAndRecordTake();
        }

        // ---- 9. ttt_detective (6.0s) ----
        private static IEnumerator Shoot_TttDetective()
        {
            SetMood("Clear", 0.50f, 0.16f);
            RunCommand("ttt_config set PrepSeconds 2");
            StartModLeg("TTT", "ClassicTtt", "MeadhallVillage", 6);

            yield return WaitForClearScreenAndSettle(3.5f, 45.0f);
            RunCommand("ttt_forcerole Detective");
            yield return new WaitForSecondsRealtime(0.6f);

            // Clean cinema frames throughout detective hunt.
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetFollowShot(
                GetLocalPlayerCenter,
                worldOffsetStart: new Vector3(-3.8f, 2.3f, -4.5f),
                worldOffsetEnd: new Vector3(4.2f, 2.8f, -5.6f),
                durationSec: 6.2f,
                fov: 44f,
                lookHeightOffset: 1.35f,
                swayAmplitude: 0.04f);

            GpuFfmpegRecorder.StartTake(_host, "ttt_detective", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.5f);
            yield return GlideLocalPlayerForward(durationSec: 2.5f, speedMetersPerSec: 3.4f);
            yield return new WaitForSecondsRealtime(2.0f);

            FinishAndRecordTake();
        }

        // ---- 10. flood_build (5.5s) ----
        private static IEnumerator Shoot_FloodBuild()
        {
            SetMood("Clear", 0.42f, 0.25f);
            StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3);

            yield return WaitForClearScreenAndSettle(3.4f, 45.0f);

            Vector3 raftBase = GetLocalPlayerPos();
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => raftBase,
                radiusStart: 8.8f,
                radiusEnd: 6.6f,
                heightStart: 4.5f,
                heightEnd: 3.2f,
                startYawDeg: GetLocalPlayerYaw() + 30f,
                sweepYawDeg: 78f,
                durationSec: 5.7f,
                fov: 46f,
                lookHeightOffset: 1.2f);

            GpuFfmpegRecorder.StartTake(_host, "flood_build", AutoWorldBootstrapper.OutputDir, recordAudio: true);

            // Rapidly snap raft planks with authentic Valheim hammer build VFX + SFX.
            Vector3[] offsets =
            {
                new Vector3(2.0f, 0.2f, 2.0f),
                new Vector3(-2.0f, 0.2f, 2.0f),
                new Vector3(0.0f, 0.2f, 4.0f),
                new Vector3(2.0f, 1.2f, 2.0f)
            };
            string[] pieces = { "wood_floor", "wood_floor", "wood_floor", "wood_wall_half" };

            for (int i = 0; i < offsets.Length; i++)
            {
                yield return new WaitForSecondsRealtime(0.95f);
                Vector3 pos = raftBase + offsets[i];
                SpawnStagePrefab(pieces[i], pos, Quaternion.identity);
                SpawnStageVfx("vfx_Place_wood_floor", pos);
                SpawnStageVfx("sfx_build_hammer_wood", pos);
            }

            yield return new WaitForSecondsRealtime(1.7f);
            FinishAndRecordTake();
        }

        // ---- 11. flood_boil_sink (6.5s) ----
        private static IEnumerator Shoot_FloodBoilSink()
        {
            SetMood("ThunderStorm", 0.46f, 0.78f);
            StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");

            yield return WaitForClearScreenAndSettle(4.2f, 45.0f);
            RunCommand("flood skip");
            yield return new WaitForSecondsRealtime(3.2f);

            Vector3 basinCenter = GetLocalPlayerPos();
            Vector3 p0 = basinCenter + new Vector3(-14.0f, 5.8f, -11.5f);
            Vector3 p1 = basinCenter + new Vector3(-2.0f, 4.4f, -13.5f);
            Vector3 p2 = basinCenter + new Vector3(13.0f, 5.4f, -8.5f);
            Vector3 look = basinCenter + Vector3.up * 1.0f;

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetSplineShot(
                new[] { p0, p1, p2 },
                new[] { look, look, look },
                durationSec: 6.7f,
                fovStart: 48f,
                fovEnd: 43f,
                swayAmplitude: 0.06f);

            GpuFfmpegRecorder.StartTake(_host, "flood_boil_sink", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.5f);
            DamageNearbyRivalRaftPieces(basinCenter, minRadius: 5.5f, maxRadius: 42f, damageAmount: 180f);
            yield return new WaitForSecondsRealtime(1.8f);
            DamageNearbyRivalRaftPieces(basinCenter, minRadius: 5.5f, maxRadius: 42f, damageAmount: 350f);
            yield return new WaitForSecondsRealtime(3.2f);

            FinishAndRecordTake();
        }

        // ---- 12. flood_drakkar (6.5s) ----
        private static IEnumerator Shoot_FloodDrakkar()
        {
            SetMood("ThunderStorm", 0.44f, 0.85f);
            StartModLeg("Flood", "RagnarokArmada", "Drakkar", 3);

            yield return WaitForClearScreenAndSettle(4.2f, 45.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Ship activeShip = UnityEngine.Object.FindFirstObjectByType<Ship>();
            Vector3 shipPos = activeShip != null ? activeShip.transform.position : GetLocalPlayerPos();
            Vector3 shipFwd = activeShip != null ? activeShip.transform.forward : GetLocalPlayerForward();
            shipFwd.y = 0f;
            if (shipFwd.sqrMagnitude < 0.01f) shipFwd = Vector3.forward;
            shipFwd.Normalize();

            if (activeShip != null && Player.m_localPlayer != null)
            {
                Player.m_localPlayer.transform.position = activeShip.transform.position + Vector3.up * 2.2f;
                if (Player.m_localPlayer.m_body != null) Player.m_localPlayer.m_body.linearVelocity = Vector3.zero;
            }

            Vector3 serpentPos = shipPos + shipFwd * 24f;
            serpentPos.y = ZoneSystem.instance != null ? ZoneSystem.instance.m_waterLevel : 30f;

            GameObject serpent = FindNearestCreatureByName("Serpent", shipPos, 90f);
            if (serpent == null)
            {
                serpent = SpawnStagePrefab("Serpent", serpentPos, Quaternion.LookRotation(-shipFwd));
            }

            Func<Vector3> shipCenterProvider = () =>
                activeShip != null ? activeShip.transform.position : GetLocalPlayerPos();

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                shipCenterProvider,
                radiusStart: 22.0f,
                radiusEnd: 16.0f,
                heightStart: 8.5f,
                heightEnd: 5.5f,
                startYawDeg: (activeShip != null ? activeShip.transform.eulerAngles.y : GetLocalPlayerYaw()) + 75f,
                sweepYawDeg: 55f,
                durationSec: 6.7f,
                fov: 48f,
                lookHeightOffset: 2.0f);

            GpuFfmpegRecorder.StartTake(_host, "flood_drakkar", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.6f);

            // Fire dramatic broadside / catapult burst toward the Serpent!
            Vector3 curShipPos = shipCenterProvider();
            Vector3 muzzle = curShipPos + Vector3.up * 3.0f + shipFwd * 4.5f;
            Vector3 impact = serpent != null ? serpent.transform.position + Vector3.up * 1.5f : serpentPos + Vector3.up * 1.5f;
            SpawnFirstAvailableVfx(muzzle, "vfx_catapult_fire", "vfx_FireAddFuel", "vfx_spawn");
            SpawnFirstAvailableVfx(muzzle, "sfx_catapult_launch", "sfx_siege_ram_hit", "sfx_rock_destroyed");

            yield return new WaitForSecondsRealtime(0.9f);
            SpawnFirstAvailableVfx(impact, "fx_fireball_explosion", "vfx_troll_rock_destroyed", "vfx_spawn");
            SpawnFirstAvailableVfx(impact, "sfx_rock_destroyed", "sfx_troll_rock_destroyed");

            yield return new WaitForSecondsRealtime(1.6f);
            SpawnFirstAvailableVfx(impact + Vector3.right * 2.5f, "fx_fireball_explosion", "vfx_spawn");

            yield return new WaitForSecondsRealtime(2.4f);
            FinishAndRecordTake();
        }

        // ---- 13. dr_lever_drop (5.5s) ----
        private static IEnumerator Shoot_DeathrunLeverDrop()
        {
            SetMood("Clear", 0.42f, 0.22f);
            StartModLeg("Deathrun", "LokisGauntlet", "BifrostRun", 4);

            yield return WaitForClearScreenAndSettle(3.5f, 12.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Vector3 anchor = FindNearestBuiltPieceCentroid(GetLocalPlayerPos(), 65f, GetLocalPlayerPos());
            Vector3 p0 = anchor + new Vector3(-11.5f, 6.2f, -10.5f);
            Vector3 p1 = anchor + new Vector3(0.0f, 7.2f, -12.5f);
            Vector3 p2 = anchor + new Vector3(11.5f, 5.8f, -7.5f);

            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetSplineShot(
                new[] { p0, p1, p2 },
                new[] { anchor + Vector3.up * 1.4f, anchor + Vector3.up * 1.2f, anchor + Vector3.up * 1.0f },
                durationSec: 5.7f,
                fovStart: 50f,
                fovEnd: 46f,
                swayAmplitude: 0.05f);

            GpuFfmpegRecorder.StartTake(_host, "dr_lever_drop", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(1.1f);
            TriggerPlayerEmote("point");
            TryTriggerDeathrunTraps(1, 3);
            yield return new WaitForSecondsRealtime(1.8f);
            TryTriggerDeathrunTraps(2, 5);
            yield return new WaitForSecondsRealtime(2.6f);

            FinishAndRecordTake();
        }

        // ---- 14. dr_crushers (5.0s) ----
        private static IEnumerator Shoot_DeathrunCrushers()
        {
            SetMood("Ashlands_ashrain", 0.48f, 0.45f);
            StartModLeg("Deathrun", "LokisGauntlet", "AshlandsForgeRun", 4, "Chaos");

            yield return WaitForClearScreenAndSettle(3.5f, 12.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Vector3 anchor = FindNearestBuiltPieceCentroid(GetLocalPlayerPos(), 65f, GetLocalPlayerPos());
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => anchor,
                radiusStart: 14.5f,
                radiusEnd: 10.5f,
                heightStart: 6.4f,
                heightEnd: 4.2f,
                startYawDeg: 35f,
                sweepYawDeg: 85f,
                durationSec: 5.2f,
                fov: 50f,
                lookHeightOffset: 1.5f);

            GpuFfmpegRecorder.StartTake(_host, "dr_crushers", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(0.9f);
            TryTriggerDeathrunTraps(1, 6);
            yield return new WaitForSecondsRealtime(1.8f);
            TryTriggerDeathrunTraps(3, 8);
            yield return new WaitForSecondsRealtime(2.3f);

            FinishAndRecordTake();
        }

        // ---- 15. dr_spleef (6.0s) ----
        private static IEnumerator Shoot_DeathrunSpleef()
        {
            SetMood("Snow", 0.48f, 0.32f);
            StartModLeg("Deathrun", "RunicSpleef", "DeepNorthShatterRink", 4);

            yield return WaitForClearScreenAndSettle(3.5f, 12.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Vector3 rinkCenter = GetLocalPlayerPos();
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => rinkCenter,
                radiusStart: 14.5f,
                radiusEnd: 10.0f,
                heightStart: 8.5f,
                heightEnd: 5.2f,
                startYawDeg: 25f,
                sweepYawDeg: 95f,
                durationSec: 6.2f,
                fov: 50f,
                lookHeightOffset: 0.6f);

            GpuFfmpegRecorder.StartTake(_host, "dr_spleef", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(6.0f);

            FinishAndRecordTake();
        }

        // ---- 16. dr_potato_siege (5.5s) ----
        private static IEnumerator Shoot_DeathrunPotatoSiege()
        {
            SetMood("Clear", 0.46f, 0.2f);
            StartModLeg("Deathrun", "DraugrSiege", "MeadhallHoldout", 4);

            yield return WaitForClearScreenAndSettle(3.5f, 12.0f);
            AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);

            Vector3 arenaCenter = GetLocalPlayerPos();
            CinemaCameraRig.SuppressAllHuds = true;
            CinemaCameraRig.SetOrbitShot(
                () => arenaCenter,
                radiusStart: 13.0f,
                radiusEnd: 9.0f,
                heightStart: 6.8f,
                heightEnd: 4.4f,
                startYawDeg: -35f,
                sweepYawDeg: 105f,
                durationSec: 5.7f,
                fov: 49f,
                lookHeightOffset: 1.4f);

            GpuFfmpegRecorder.StartTake(_host, "dr_potato_siege", AutoWorldBootstrapper.OutputDir, recordAudio: true);
            yield return new WaitForSecondsRealtime(5.5f);

            FinishAndRecordTake();
        }

        private static Vector3 FindNearestBuiltPieceCentroid(Vector3 origin, float maxRadius, Vector3 fallback)
        {
            try
            {
                WearNTear[] pieces = UnityEngine.Object.FindObjectsByType<WearNTear>(FindObjectsSortMode.None);
                if (pieces == null || pieces.Length == 0)
                {
                    return fallback;
                }

                Vector3 sum = Vector3.zero;
                int count = 0;
                float maxSq = maxRadius * maxRadius;
                for (int i = 0; i < pieces.Length; i++)
                {
                    WearNTear w = pieces[i];
                    if (w == null) continue;
                    Vector3 p = w.transform.position;
                    if (Mathf.Abs(p.y - origin.y) > 30f) continue;
                    if ((p - origin).sqrMagnitude <= maxSq)
                    {
                        sum += p;
                        count++;
                    }
                }

                if (count > 0)
                {
                    Vector3 centroid = sum / count;
                    LogInfo($"[CameraAnchor] Centroid of {count} built pieces near {origin}: {centroid}");
                    return centroid;
                }
            }
            catch
            {
                // Non-fatal fallback.
            }

            return fallback;
        }

        private static void FinishAndRecordTake()
        {
            TakeCaptureResult result = GpuFfmpegRecorder.StopTakeAndMuxSync();
            RecordedTakes.Add(result);
            LogTakeResult(result);
        }

        // ====================================================================
        // Staging Helpers (Meadows Campfire & Victory Podium)
        // ====================================================================

        private static void StageMeadowsCampfireProps(out Vector3 fireCenter)
        {
            Vector3 anchor = ResolveGroundNear(GetLocalPlayerPos());
            AutoWorldBootstrapper.PrepareHeroActor(Player.m_localPlayer);
            SetMood("Clear", 0.44f, 0.14f);

            Vector3 fwd = GetLocalPlayerForward();
            Vector3 right = Vector3.Cross(Vector3.up, fwd).normalized;
            fireCenter = ResolveGroundNear(anchor + fwd * 3.0f);
            ClearNearbyFoliage(fireCenter, 10.0f);

            SpawnStagePrefab("bonfire", fireCenter, Quaternion.identity);
            SpawnStagePrefab("wood_bench", ResolveGroundNear(fireCenter - fwd * 2.8f + right * 2.0f), Quaternion.LookRotation(fwd - right));
            SpawnStagePrefab("wood_bench", ResolveGroundNear(fireCenter - fwd * 2.8f - right * 2.0f), Quaternion.LookRotation(fwd + right));
            SpawnStagePrefab("piece_groundtorch_wood", ResolveGroundNear(fireCenter + right * 3.8f + fwd * 1.2f), Quaternion.identity);
            SpawnStagePrefab("piece_groundtorch_wood", ResolveGroundNear(fireCenter - right * 3.8f + fwd * 1.2f), Quaternion.identity);
            SpawnStagePrefab("piece_chest_barrel", ResolveGroundNear(fireCenter + right * 3.2f - fwd * 1.5f), Quaternion.identity);

            FaceLocalPlayerToward(fireCenter);
        }

        private static void StageMeadowsPodiumProps(out Vector3 podiumCenter)
        {
            Vector3 anchor = ResolveGroundNear(GetLocalPlayerPos());
            Vector3 fwd = Vector3.forward;
            Vector3 right = Vector3.right;
            podiumCenter = ResolveGroundNear(anchor + fwd * 4.0f);
            ClearNearbyFoliage(podiumCenter, 10.5f);

            SetMood("Clear", 0.48f, 0.12f);

            // Build a crisp 3-tier stone Viking victory dais.
            SpawnStagePrefab("stone_floor_2x2", podiumCenter + Vector3.up * 0.5f, Quaternion.identity);
            SpawnStagePrefab("stone_floor_2x2", podiumCenter + right * -2.2f + Vector3.up * 0.15f, Quaternion.identity);
            SpawnStagePrefab("stone_floor_2x2", podiumCenter + right * 2.2f + Vector3.up * 0.0f, Quaternion.identity);
            SpawnStagePrefab("piece_brazier_standing01", ResolveGroundNear(podiumCenter + right * -3.6f + fwd * 1.4f), Quaternion.identity);
            SpawnStagePrefab("piece_brazier_standing01", ResolveGroundNear(podiumCenter + right * 3.6f + fwd * 1.4f), Quaternion.identity);
            SpawnStagePrefab("bonfire", ResolveGroundNear(podiumCenter + fwd * 4.8f), Quaternion.identity);

            Player local = Player.m_localPlayer;
            if (local != null)
            {
                local.transform.position = podiumCenter + Vector3.up * 1.25f;
                local.transform.rotation = Quaternion.LookRotation(-fwd, Vector3.up);
            }
            AutoWorldBootstrapper.PrepareHeroActor(local);
        }

        private static IEnumerator StreamAndPlaceOnGroundCoroutine(Vector3 xzPos, Quaternion rot)
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                yield break;
            }

            // Use Valheim's official distant teleport so ZNet shifts its reference position without destroying local player.
            local.m_teleporting = false;
            local.m_teleportTimer = 0f;
            local.m_teleportCooldown = 10f;

            Vector3 targetPos = new Vector3(xzPos.x, 45f, xzPos.z);
            local.TeleportTo(targetPos, rot, true);

            float waited = 0f;
            float areaReadyHold = 0f;
            while (waited < 45.0f)
            {
                local = Player.m_localPlayer;
                if (local == null)
                {
                    yield return new WaitForSecondsRealtime(0.25f);
                    waited += 0.25f;
                    continue;
                }

                bool areaReady = ZNetScene.instance == null || ZNetScene.instance.IsAreaReady(targetPos);
                if (areaReady)
                {
                    areaReadyHold += 0.25f;
                }
                else
                {
                    areaReadyHold = 0f;
                }

                if (areaReady && areaReadyHold >= 1.0f)
                {
                    break;
                }

                yield return new WaitForSecondsRealtime(0.25f);
                waited += 0.25f;
            }

            // Find dry solid Meadows ground (water level is 30f).
            Vector3 chosenPos = targetPos;
            float groundY = 35f;
            Vector3[] probeOffsets =
            {
                Vector3.zero,
                new Vector3(18f, 0f, 18f),
                new Vector3(-18f, 0f, 18f),
                new Vector3(18f, 0f, -18f),
                new Vector3(-18f, 0f, -18f),
                new Vector3(36f, 0f, 0f),
                new Vector3(-36f, 0f, 0f)
            };

            if (ZoneSystem.instance != null)
            {
                for (int i = 0; i < probeOffsets.Length; i++)
                {
                    Vector3 probe = new Vector3(xzPos.x + probeOffsets[i].x, 140f, xzPos.z + probeOffsets[i].z);
                    float y = ZoneSystem.instance.GetSolidHeight(probe);
                    if (y < 31f && ZoneSystem.instance.GetGroundHeight(probe, out float gy))
                    {
                        y = gy;
                    }

                    if (y >= 31f)
                    {
                        chosenPos = probe;
                        groundY = y;
                        break;
                    }
                }
            }

            local = Player.m_localPlayer;
            if (local != null)
            {
                Vector3 finalPos = new Vector3(chosenPos.x, Mathf.Max(31.2f, groundY + 0.15f), chosenPos.z);
                local.transform.position = finalPos;
                local.transform.rotation = rot;
                local.m_maxAirAltitude = finalPos.y;
                if (local.m_body != null)
                {
                    local.m_body.isKinematic = false;
                    local.m_body.linearVelocity = Vector3.zero;
                }
                local.m_teleporting = false;
                local.m_teleportTimer = 0f;
                local.m_teleportCooldown = 10f;
            }

            ClearHudLoadingScreenImmediate();
            yield return new WaitForSecondsRealtime(0.8f);

            LogInfo(
                $"[StreamAndPlaceOnGround] Ready: playerPos={GetLocalPlayerPos()}, waited={waited:F1}s, " +
                $"areaReady={(ZNetScene.instance != null && ZNetScene.instance.IsAreaReady(GetLocalPlayerPos()))}.");
        }

        private static IEnumerator WaitForClearScreenAndSettle(float minWaitSec, float maxWaitSec = 45.0f)
        {
            if (minWaitSec > 0f)
            {
                yield return new WaitForSecondsRealtime(minWaitSec);
            }

            float waited = 0f;
            float areaReadyHoldSec = 0f;
            while (waited < maxWaitSec)
            {
                Player local = Player.m_localPlayer;
                if (local == null)
                {
                    if (Game.instance != null && !Game.instance.m_shuttingDown && !Game.instance.m_requestRespawn)
                    {
                        Game.instance.RequestRespawn(0.1f, false);
                    }

                    yield return new WaitForSecondsRealtime(0.25f);
                    waited += 0.25f;
                    continue;
                }

                Vector3 checkPos = local.m_teleporting
                    ? local.m_teleportTargetPos
                    : local.transform.position;

                bool areaReady = ZNetScene.instance == null || ZNetScene.instance.IsAreaReady(checkPos);
                if (areaReady)
                {
                    areaReadyHoldSec += 0.25f;
                }
                else
                {
                    areaReadyHoldSec = 0f;
                }

                // Un-stick sky-arena teleports once the destination area has been loaded for >= 1.25s.
                if (local != null && local.m_teleporting && areaReady && areaReadyHoldSec >= 1.25f)
                {
                    local.transform.position = local.m_teleportTargetPos;
                    local.transform.rotation = local.m_teleportTargetRot;
                    if (local.m_body != null)
                    {
                        local.m_body.linearVelocity = Vector3.zero;
                    }
                    local.m_maxAirAltitude = local.transform.position.y;
                    local.m_teleporting = false;
                    local.m_teleportTimer = 0f;
                    local.m_teleportCooldown = 10f;
                    LogInfo($"[WaitForClearScreen] Completed teleport cleanly at {local.transform.position}.");
                }

                bool stillTeleporting = local != null && local.IsTeleporting();
                if (areaReady && !stillTeleporting)
                {
                    break;
                }

                yield return new WaitForSecondsRealtime(0.25f);
                waited += 0.25f;
            }

            ClearHudLoadingScreenImmediate();
            yield return new WaitForSecondsRealtime(0.75f);

            float loadingAlpha = (Hud.instance != null && Hud.instance.m_loadingScreen != null)
                ? Hud.instance.m_loadingScreen.alpha
                : -1f;
            bool finalAreaReady = ZNetScene.instance != null && ZNetScene.instance.IsAreaReady(GetLocalPlayerPos());
            LogInfo(
                $"[WaitForClearScreen] Ready: playerPos={GetLocalPlayerPos()}, areaReady={finalAreaReady}, " +
                $"loadingAlpha={loadingAlpha:F2}, waited={waited:F1}s.");
        }

        private static void ClearNearbyFoliage(Vector3 center, float radius = 8.5f)
        {
            try
            {
                Collider[] cols = Physics.OverlapSphere(center, radius);
                var seen = new HashSet<int>();
                for (int i = 0; i < cols.Length; i++)
                {
                    Collider col = cols[i];
                    if (col == null) continue;
                    Transform root = col.transform.root;
                    if (root == null) continue;
                    GameObject go = root.gameObject;
                    int id = go.GetInstanceID();
                    if (!seen.Add(id)) continue;

                    if (go.GetComponent<Player>() != null) continue;

                    bool isFoliage = go.GetComponent<TreeBase>() != null ||
                                     go.GetComponent<TreeLog>() != null ||
                                     (go.GetComponent<Destructible>() != null && MatchesFoliageName(go.name)) ||
                                     (go.GetComponent<Pickable>() != null && MatchesFoliageName(go.name));
                    if (!isFoliage) continue;

                    ZNetView znv = go.GetComponent<ZNetView>();
                    if (znv != null && znv.IsValid() && ZNetScene.instance != null)
                    {
                        znv.ClaimOwnership();
                        ZNetScene.instance.Destroy(go);
                    }
                    else
                    {
                        UnityEngine.Object.Destroy(go);
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"ClearNearbyFoliage warning: {ex.Message}");
            }
        }

        private static bool MatchesFoliageName(string name)
        {
            if (string.IsNullOrEmpty(name)) return false;
            return name.IndexOf("Tree", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Birch", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Beech", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Bush", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Shrub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Stub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Fir", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   name.IndexOf("Pine", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static void ClearHudLoadingScreenImmediate()
        {
            Hud hud = Hud.instance;
            if (hud != null && hud.m_loadingScreen != null)
            {
                hud.m_loadingScreen.alpha = 0f;
                if (hud.m_loadingScreen.gameObject.activeSelf)
                {
                    hud.m_loadingScreen.gameObject.SetActive(false);
                }
            }
        }

        // ====================================================================
        // Mood, AppDomain Provider Bus, Console & Reflection Helpers
        // ====================================================================

        public static void SetMood(string envName, float dayTime01, float windIntensity = -1f)
        {
            EnvMan env = EnvMan.instance;
            if (env == null)
            {
                return;
            }

            try
            {
                env.m_debugEnv = envName ?? string.Empty;
                env.m_debugTimeOfDay = true;
                env.m_debugTime = Mathf.Clamp01(dayTime01);

                if (windIntensity >= 0f)
                {
                    env.SetDebugWind(225f, Mathf.Clamp01(windIntensity));
                }
                else
                {
                    env.ResetDebugWind();
                }

                env.ForceInstantEnvironmentSwitch();
            }
            catch (Exception ex)
            {
                LogWarning($"SetMood('{envName}', {dayTime01:F2}) warning: {ex.Message}");
            }
        }

        public static void StopAllActiveModes()
        {
            // 1. Stop via AppDomain provider bus ("StopLegServer" / "StopLeg").
            try
            {
                object raw = AppDomain.CurrentDomain.GetData(ProvidersAppDomainKey);
                if (raw is IEnumerable<KeyValuePair<string, IDictionary<string, object>>> entries)
                {
                    foreach (KeyValuePair<string, IDictionary<string, object>> kv in entries)
                    {
                        IDictionary<string, object> provider = kv.Value;
                        if (provider == null)
                        {
                            continue;
                        }

                        Action<string> stopDelegate = FindActionDelegate(provider, "StopLegServer") ??
                                                      FindActionDelegate(provider, "StopLeg");
                        if (stopDelegate != null)
                        {
                            try
                            {
                                stopDelegate("TrailerDirectorReset");
                            }
                            catch (Exception ex)
                            {
                                LogWarning($"Provider '{kv.Key}' StopLeg failed: {ex.Message}");
                            }
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"StopAllActiveModes AppDomain sweep warning: {ex.Message}");
            }

            // 2. Also send direct console stop commands for practice/non-leg sessions.
            RunCommand("party stop");
            RunCommand("ph stop");
            RunCommand("flood stop");
            RunCommand("dr stop");
            RunCommand("ttt_stop");

            // 3. Ensure cross-mod mutex is cleanly cleared so the next mod leg never gets blocked.
            try
            {
                AppDomain.CurrentDomain.SetData("ValheimPartyMods.ActiveGamemode", null);
            }
            catch
            {
                // Non-fatal.
            }
        }

        private static IEnumerator StopAllAndSettle(float settleSec)
        {
            CleanupStageObjects();
            StopAllActiveModes();
            yield return new WaitForSecondsRealtime(Mathf.Max(0.5f, settleSec));
        }

        public static bool StartModLeg(
            string modId,
            string subMode,
            string arena,
            int bots,
            string twist = "",
            int rounds = 1)
        {
            if (TryStartLegViaAppDomain(modId, subMode, arena, bots, twist, rounds))
            {
                LogInfo($"Started mod leg via AppDomain bus: mod={modId}, subMode={subMode}, arena={arena}, bots={bots}, twist={twist}");
                return true;
            }

            // Fallback to verified console commands for each mod.
            LogWarning($"AppDomain StartLegServer unavailable/rejected for '{modId}'; invoking console fallback.");
            if (string.Equals(modId, "PropHunt", StringComparison.OrdinalIgnoreCase))
            {
                if (!string.IsNullOrEmpty(subMode))
                {
                    RunCommand("ph mode " + subMode.ToLowerInvariant());
                }

                RunCommand("ph bots " + Mathf.Clamp(bots, 0, 4).ToString(CultureInfo.InvariantCulture));
                RunCommand(string.IsNullOrEmpty(arena) ? "ph start" : "ph start " + arena);
                return true;
            }

            if (string.Equals(modId, "TTT", StringComparison.OrdinalIgnoreCase))
            {
                if (!string.IsNullOrEmpty(subMode))
                {
                    RunCommand("ttt_mode " + subMode);
                }

                RunCommand("ttt_bots " + Mathf.Clamp(bots, 0, 12).ToString(CultureInfo.InvariantCulture));
                if (!string.IsNullOrEmpty(arena))
                {
                    RunCommand("ttt_map " + arena);
                }
                else
                {
                    RunCommand("ttt_start");
                }

                return true;
            }

            if (string.Equals(modId, "Flood", StringComparison.OrdinalIgnoreCase))
            {
                string modeArg = MapFloodSubModeToCli(subMode);
                RunCommand("flood mode " + modeArg);
                RunCommand("flood bots " + Mathf.Clamp(bots, 0, 3).ToString(CultureInfo.InvariantCulture));
                if (!string.IsNullOrEmpty(arena))
                {
                    if (string.Equals(arena, "Drakkar", StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(arena, "Karve", StringComparison.OrdinalIgnoreCase))
                    {
                        RunCommand("flood ship " + arena.ToLowerInvariant());
                    }
                    else
                    {
                        RunCommand("flood basin " + arena);
                    }
                }

                RunCommand("flood start");
                return true;
            }

            if (string.Equals(modId, "Deathrun", StringComparison.OrdinalIgnoreCase))
            {
                string modeArg = MapDeathrunSubModeToCli(subMode);
                string courseArg = string.IsNullOrEmpty(arena) ? "BifrostRun" : arena;
                RunCommand($"dr start {modeArg} {courseArg} {Mathf.Clamp(bots, 0, 11)}");
                return true;
            }

            return false;
        }

        private static bool TryStartLegViaAppDomain(
            string modId,
            string subMode,
            string arena,
            int bots,
            string twist,
            int rounds)
        {
            try
            {
                object raw = AppDomain.CurrentDomain.GetData(ProvidersAppDomainKey);
                if (!(raw is IEnumerable<KeyValuePair<string, IDictionary<string, object>>> entries))
                {
                    return false;
                }

                IDictionary<string, object> provider = null;
                foreach (KeyValuePair<string, IDictionary<string, object>> kv in entries)
                {
                    if (string.Equals(kv.Key, modId, StringComparison.OrdinalIgnoreCase) && kv.Value != null)
                    {
                        provider = kv.Value;
                        break;
                    }
                }

                if (provider == null)
                {
                    return false;
                }

                Func<IDictionary<string, object>, bool> startDelegate =
                    FindStartDelegate(provider, "StartLegServer") ??
                    FindStartDelegate(provider, "StartLeg");

                if (startDelegate == null)
                {
                    return false;
                }

                var spec = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase)
                {
                    ["SubMode"] = subMode ?? string.Empty,
                    ["Arena"] = arena ?? string.Empty,
                    ["Rounds"] = Mathf.Clamp(rounds, 1, 10),
                    ["Bots"] = Mathf.Clamp(bots, 0, 12),
                    ["TwistPreset"] = twist ?? string.Empty
                };

                return startDelegate(spec);
            }
            catch (Exception ex)
            {
                LogWarning($"TryStartLegViaAppDomain('{modId}') failed: {ex.Message}");
                return false;
            }
        }

        private static Func<IDictionary<string, object>, bool> FindStartDelegate(
            IDictionary<string, object> dict,
            string key)
        {
            foreach (KeyValuePair<string, object> kv in dict)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase) &&
                    kv.Value is Func<IDictionary<string, object>, bool> fn)
                {
                    return fn;
                }
            }

            return null;
        }

        private static Action<string> FindActionDelegate(IDictionary<string, object> dict, string key)
        {
            foreach (KeyValuePair<string, object> kv in dict)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase) &&
                    kv.Value is Action<string> act)
                {
                    return act;
                }
            }

            return null;
        }

        private static void RunCommand(string command)
        {
            if (string.IsNullOrWhiteSpace(command))
            {
                return;
            }

            string trimmed = command.Trim();
            string noSlash = trimmed.StartsWith("/", StringComparison.Ordinal)
                ? trimmed.Substring(1).Trim()
                : trimmed;

            try
            {
                if (global::Console.instance != null)
                {
                    global::Console.instance.TryRunCommand(noSlash, false, true);
                    return;
                }

                if (Chat.instance != null)
                {
                    Chat.instance.SendText(Talker.Type.Normal, "/" + noSlash);
                }
            }
            catch (Exception ex)
            {
                LogWarning($"RunCommand('{noSlash}') warning: {ex.Message}");
            }
        }

        private static string MapFloodSubModeToCli(string subMode)
        {
            if (string.Equals(subMode, "RagnarokArmada", StringComparison.OrdinalIgnoreCase)) return "armada";
            if (string.Equals(subMode, "DrakkarWars", StringComparison.OrdinalIgnoreCase)) return "drakkar";
            if (string.Equals(subMode, "TeamFlood", StringComparison.OrdinalIgnoreCase)) return "team";
            if (string.Equals(subMode, "PracticeDockyard", StringComparison.OrdinalIgnoreCase)) return "practice";
            return "classic";
        }

        private static string MapDeathrunSubModeToCli(string subMode)
        {
            if (string.Equals(subMode, "RunicSpleef", StringComparison.OrdinalIgnoreCase)) return "spleef";
            if (string.Equals(subMode, "HotPotato", StringComparison.OrdinalIgnoreCase)) return "hotpotato";
            if (string.Equals(subMode, "KnockbackDerby", StringComparison.OrdinalIgnoreCase)) return "derby";
            if (string.Equals(subMode, "DraugrSiege", StringComparison.OrdinalIgnoreCase)) return "siege";
            return "gauntlet";
        }

        // ---- Zero-Compile-Reference Runtime Action Triggers ----

        private static void TryPropHuntMorphIntoProp(string prefabName)
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                return;
            }

            try
            {
                Type samplerType = FindLoadedType("ValheimPropHunt.Disguise.PropSampler");
                if (samplerType != null)
                {
                    MethodInfo fallback = samplerType.GetMethod(
                        "TryApplyFallbackDisguise",
                        BindingFlags.Public | BindingFlags.Static);
                    if (fallback != null)
                    {
                        fallback.Invoke(null, new object[] { local, prefabName });
                        LogInfo($"Triggered PropHunt morph into '{prefabName}' via PropSampler.");
                        return;
                    }

                    MethodInfo sample = samplerType.GetMethod(
                        "TrySampleAndDisguiseLocalPlayer",
                        BindingFlags.Public | BindingFlags.Static);
                    if (sample != null)
                    {
                        sample.Invoke(null, Array.Empty<object>());
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"TryPropHuntMorphIntoProp warning: {ex.Message}");
            }
        }

        private static void TryPropHuntSmokePuff(Vector3 worldPos)
        {
            try
            {
                Type abilityType = FindLoadedType("ValheimPropHunt.Disguise.HiderAbilityController");
                if (abilityType != null)
                {
                    MethodInfo smokeMethod = abilityType.GetMethod(
                        "PlaySmokePuffAt",
                        BindingFlags.Public | BindingFlags.Static);
                    if (smokeMethod != null)
                    {
                        smokeMethod.Invoke(null, new object[] { worldPos });
                        return;
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"TryPropHuntSmokePuff warning: {ex.Message}");
            }

            SpawnStageVfx("vfx_spawn", worldPos + Vector3.up * 0.6f);
        }

        private static void TryTriggerDeathrunTraps(int minTrapId, int maxTrapId)
        {
            try
            {
                Type trapCtrl = FindLoadedType("ValheimDeathrun.Arena.TrapController");
                Type balConfig = FindLoadedType("ValheimDeathrun.Config.DeathrunBalanceConfig");
                if (trapCtrl != null)
                {
                    object currentBalance = null;
                    if (balConfig != null)
                    {
                        PropertyInfo curProp = balConfig.GetProperty("Current", BindingFlags.Public | BindingFlags.Static);
                        currentBalance = curProp != null ? curProp.GetValue(null, null) : null;
                    }

                    MethodInfo[] methods = trapCtrl.GetMethods(BindingFlags.Public | BindingFlags.Static);
                    MethodInfo triggerByInt = null;
                    for (int i = 0; i < methods.Length; i++)
                    {
                        if (methods[i].Name == "TryTriggerTrapServer")
                        {
                            ParameterInfo[] ps = methods[i].GetParameters();
                            if (ps.Length == 3 && ps[0].ParameterType == typeof(int))
                            {
                                triggerByInt = methods[i];
                                break;
                            }
                        }
                    }

                    if (triggerByInt != null)
                    {
                        for (int id = minTrapId; id <= maxTrapId; id++)
                        {
                            object[] args = { id, currentBalance, null };
                            triggerByInt.Invoke(null, args);
                        }

                        return;
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"TryTriggerDeathrunTraps warning: {ex.Message}");
            }
        }

        private static void DamageNearbyRivalRaftPieces(
            Vector3 localOrigin,
            float minRadius,
            float maxRadius,
            float damageAmount)
        {
            try
            {
                WearNTear[] pieces = UnityEngine.Object.FindObjectsByType<WearNTear>(FindObjectsSortMode.None);
                if (pieces == null || pieces.Length == 0)
                {
                    return;
                }

                int hitCount = 0;
                for (int i = 0; i < pieces.Length && hitCount < 18; i++)
                {
                    WearNTear wnt = pieces[i];
                    if (wnt == null)
                    {
                        continue;
                    }

                    float dist = Vector3.Distance(wnt.transform.position, localOrigin);
                    if (dist < minRadius || dist > maxRadius)
                    {
                        continue;
                    }

                    // Only target wooden/raft pieces above basin floor.
                    if (Mathf.Abs(wnt.transform.position.y - localOrigin.y) > 12f)
                    {
                        continue;
                    }

                    HitData hit = new HitData();
                    hit.m_damage.m_chop = damageAmount;
                    hit.m_damage.m_blunt = damageAmount * 0.6f;
                    hit.m_point = wnt.transform.position;
                    hit.m_dir = Vector3.down;
                    wnt.Damage(hit);
                    hitCount++;
                }

                if (hitCount > 0)
                {
                    LogInfo($"Damaged {hitCount} rival raft pieces for dramatic Flood sinking beat.");
                }
            }
            catch (Exception ex)
            {
                LogWarning($"DamageNearbyRivalRaftPieces warning: {ex.Message}");
            }
        }

        private static Type FindLoadedType(string fullName)
        {
            Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
            for (int i = 0; i < assemblies.Length; i++)
            {
                Type t = assemblies[i].GetType(fullName, throwOnError: false);
                if (t != null)
                {
                    return t;
                }
            }

            return null;
        }

        // ====================================================================
        // World, Player, Prefab & VFX Helpers
        // ====================================================================

        private static GameObject SpawnStagePrefab(string prefabName, Vector3 pos, Quaternion rot)
        {
            if (ZNetScene.instance == null || string.IsNullOrEmpty(prefabName))
            {
                return null;
            }

            try
            {
                GameObject prefab = ZNetScene.instance.GetPrefab(prefabName);
                if (prefab == null)
                {
                    return null;
                }

                GameObject instance = UnityEngine.Object.Instantiate(prefab, pos, rot);
                if (instance != null)
                {
                    SpawnedStageObjects.Add(instance);
                }

                return instance;
            }
            catch (Exception ex)
            {
                LogWarning($"SpawnStagePrefab('{prefabName}') failed: {ex.Message}");
                return null;
            }
        }

        private static void SpawnStageVfx(string prefabName, Vector3 pos)
        {
            if (ZNetScene.instance == null || string.IsNullOrEmpty(prefabName))
            {
                return;
            }

            try
            {
                GameObject prefab = ZNetScene.instance.GetPrefab(prefabName);
                if (prefab != null)
                {
                    UnityEngine.Object.Instantiate(prefab, pos, Quaternion.identity);
                }
            }
            catch
            {
                // Ignore optional VFX failures.
            }
        }

        private static void SpawnFirstAvailableVfx(Vector3 pos, params string[] prefabNames)
        {
            if (ZNetScene.instance == null || prefabNames == null)
            {
                return;
            }

            for (int i = 0; i < prefabNames.Length; i++)
            {
                GameObject prefab = ZNetScene.instance.GetPrefab(prefabNames[i]);
                if (prefab != null)
                {
                    UnityEngine.Object.Instantiate(prefab, pos, Quaternion.identity);
                    return;
                }
            }
        }

        private static void CleanupStageObjects()
        {
            for (int i = SpawnedStageObjects.Count - 1; i >= 0; i--)
            {
                GameObject go = SpawnedStageObjects[i];
                if (go == null)
                {
                    continue;
                }

                try
                {
                    ZNetView znv = go.GetComponent<ZNetView>();
                    if (znv != null && znv.IsValid() && ZNetScene.instance != null)
                    {
                        znv.ClaimOwnership();
                        ZNetScene.instance.Destroy(go);
                    }
                    else
                    {
                        UnityEngine.Object.Destroy(go);
                    }
                }
                catch
                {
                    // Ignore cleanup errors on already-destroyed objects.
                }
            }

            SpawnedStageObjects.Clear();
        }

        private static GameObject FindNearestCreatureByName(string nameSubstring, Vector3 origin, float maxDist)
        {
            try
            {
                List<Character> chars = Character.GetAllCharacters();
                if (chars == null)
                {
                    return null;
                }

                GameObject best = null;
                float bestDist = maxDist;
                for (int i = 0; i < chars.Count; i++)
                {
                    Character ch = chars[i];
                    if (ch == null || ch.IsPlayer())
                    {
                        continue;
                    }

                    if (ch.name.IndexOf(nameSubstring, StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        continue;
                    }

                    float d = Vector3.Distance(ch.transform.position, origin);
                    if (d < bestDist)
                    {
                        bestDist = d;
                        best = ch.gameObject;
                    }
                }

                return best;
            }
            catch
            {
                return null;
            }
        }

        private static IEnumerator GlideLocalPlayerForward(float durationSec, float speedMetersPerSec)
        {
            float elapsed = 0f;
            while (elapsed < durationSec)
            {
                Player local = Player.m_localPlayer;
                if (local == null)
                {
                    yield break;
                }

                float dt = Time.deltaTime;
                Vector3 fwd = local.transform.forward;
                fwd.y = 0f;
                if (fwd.sqrMagnitude < 0.001f)
                {
                    fwd = Vector3.forward;
                }

                fwd.Normalize();
                local.transform.position += fwd * (speedMetersPerSec * dt);
                elapsed += Time.unscaledDeltaTime;
                yield return null;
            }
        }

        private static void TeleportLocalPlayer(Vector3 pos, Quaternion rot)
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                return;
            }

            try
            {
                local.TeleportTo(pos, rot, false);
            }
            catch (Exception ex)
            {
                LogWarning($"TeleportLocalPlayer warning: {ex.Message}");
            }
        }

        private static void FaceLocalPlayerToward(Vector3 targetPos)
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                return;
            }

            Vector3 dir = targetPos - local.transform.position;
            dir.y = 0f;
            if (dir.sqrMagnitude > 0.01f)
            {
                local.transform.rotation = Quaternion.LookRotation(dir.normalized, Vector3.up);
            }
        }

        private static void TriggerPlayerEmote(string emote)
        {
            Player local = Player.m_localPlayer;
            if (local == null || string.IsNullOrEmpty(emote))
            {
                return;
            }

            try
            {
                local.StartEmote(emote, true);
            }
            catch (Exception ex)
            {
                LogWarning($"StartEmote('{emote}') warning: {ex.Message}");
            }
        }

        private static Vector3 ResolveGroundNear(Vector3 pos)
        {
            if (ZoneSystem.instance != null &&
                ZoneSystem.instance.GetGroundHeight(pos, out float groundY))
            {
                return new Vector3(pos.x, groundY + 0.05f, pos.z);
            }

            return pos;
        }

        private static Vector3 GetLocalPlayerPos()
        {
            Player local = Player.m_localPlayer;
            return local != null ? local.transform.position : AutoWorldBootstrapper.MeadowsAnchorPos;
        }

        private static Vector3 GetLocalPlayerCenter()
        {
            return GetLocalPlayerPos();
        }

        private static Vector3 GetLocalPlayerForward()
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                return Vector3.forward;
            }

            Vector3 fwd = local.transform.forward;
            fwd.y = 0f;
            return fwd.sqrMagnitude > 0.001f ? fwd.normalized : Vector3.forward;
        }

        private static float GetLocalPlayerYaw()
        {
            Player local = Player.m_localPlayer;
            return local != null ? local.transform.eulerAngles.y : 0f;
        }

        private static void ShowDirectorToast(string message)
        {
            LogInfo(message);
            try
            {
                MessageHud.instance?.ShowMessage(
                    MessageHud.MessageType.TopLeft,
                    "[TrailerDirector] " + message,
                    0,
                    null,
                    true,
                    false);
            }
            catch
            {
                // Ignore if MessageHud isn't active yet.
            }
        }

        // ====================================================================
        // Filter Parsing, Logging & Manifest JSON Writer
        // ====================================================================

        private static List<string> ParseFilterTokens(string raw)
        {
            var tokens = new List<string>();
            if (string.IsNullOrWhiteSpace(raw))
            {
                return tokens;
            }

            string[] parts = raw.Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < parts.Length; i++)
            {
                string t = parts[i].Trim();
                if (!string.IsNullOrEmpty(t))
                {
                    tokens.Add(t);
                }
            }

            return tokens;
        }

        private static bool ContainsIgnoreCase(List<string> items, string target)
        {
            for (int i = 0; i < items.Count; i++)
            {
                if (string.Equals(items[i], target, StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }
            }

            return false;
        }

        private static void LogTakeResult(TakeCaptureResult res)
        {
            LogInfo(
                $"[TakeResult] id='{res.TakeId}' success={res.Success} frames={res.FramesWritten} " +
                $"dur={res.DurationSec:F2}s peak={res.AudioPeakDbFs:F1}dBFS rms={res.AudioRmsDbFs:F1}dBFS " +
                $"mp4='{res.Mp4Path}' png='{res.PngPath}'" +
                (string.IsNullOrEmpty(res.Error) ? string.Empty : $" err='{res.Error}'"));
        }

        private static void WriteManifestJson(string filter)
        {
            try
            {
                Directory.CreateDirectory(AutoWorldBootstrapper.OutputDir);
                string manifestPath = Path.Combine(AutoWorldBootstrapper.OutputDir, "manifest.json");

                var sb = new StringBuilder(4096);
                sb.AppendLine("{");
                sb.AppendLine($"  \"generatedAtUtc\": \"{JsonEscape(DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture))}\",");
                sb.AppendLine($"  \"filter\": \"{JsonEscape(filter ?? "all")}\",");
                sb.AppendLine($"  \"world\": \"{JsonEscape(AutoWorldBootstrapper.StageWorldName)}\",");
                sb.AppendLine($"  \"profile\": \"{JsonEscape(AutoWorldBootstrapper.ActorProfileName)}\",");
                sb.AppendLine("  \"resolution\": \"1920x1080\",");

                var musicList = new List<MusicStemManifestEntry>(RecordedMusicStems);
                for (int i = 0; i < AllMusicStems.Length; i++)
                {
                    string stemId = AllMusicStems[i].Id;
                    bool existsInList = false;
                    for (int j = 0; j < musicList.Count; j++)
                    {
                        if (string.Equals(musicList[j].Id, stemId, StringComparison.OrdinalIgnoreCase))
                        {
                            existsInList = true;
                            break;
                        }
                    }

                    string diskPath = Path.Combine(AutoWorldBootstrapper.AudioDir, stemId + ".wav");
                    if (!existsInList && File.Exists(diskPath))
                    {
                        long byteLen = new FileInfo(diskPath).Length;
                        float estDur = byteLen > 44 ? (float)((byteLen - 44) / (48000.0 * 4.0)) : 0f;
                        musicList.Add(new MusicStemManifestEntry
                        {
                            Id = stemId,
                            TrackName = stemId,
                            Path = diskPath,
                            DurationSec = estDur,
                            SampleRate = 48000,
                            PeakDbFs = 0f,
                            RmsDbFs = -12f,
                            TotalSamples = Math.Max(0L, (byteLen - 44) / 2)
                        });
                    }
                }

                var takeList = new List<TakeCaptureResult>(RecordedTakes);
                for (int i = 0; i < AllGameplayTakeIds.Length; i++)
                {
                    string takeId = AllGameplayTakeIds[i];
                    bool existsInList = false;
                    for (int j = 0; j < takeList.Count; j++)
                    {
                        if (string.Equals(takeList[j].TakeId, takeId, StringComparison.OrdinalIgnoreCase))
                        {
                            existsInList = true;
                            break;
                        }
                    }

                    string mp4Disk = Path.Combine(AutoWorldBootstrapper.OutputDir, takeId + ".mp4");
                    string pngDisk = Path.Combine(AutoWorldBootstrapper.OutputDir, takeId + ".png");
                    if (!existsInList && File.Exists(mp4Disk) && new FileInfo(mp4Disk).Length > 0)
                    {
                        takeList.Add(new TakeCaptureResult
                        {
                            TakeId = takeId,
                            Mp4Path = mp4Disk,
                            PngPath = File.Exists(pngDisk) ? pngDisk : string.Empty,
                            FramesWritten = 0,
                            DurationSec = 0f,
                            AudioPeakDbFs = 0f,
                            AudioRmsDbFs = 0f,
                            Success = true,
                            Error = string.Empty
                        });
                    }
                }

                sb.AppendLine("  \"musicStems\": [");
                for (int i = 0; i < musicList.Count; i++)
                {
                    MusicStemManifestEntry m = musicList[i];
                    string comma = i + 1 < musicList.Count ? "," : string.Empty;
                    sb.AppendLine("    {");
                    sb.AppendLine($"      \"id\": \"{JsonEscape(m.Id)}\",");
                    sb.AppendLine($"      \"trackName\": \"{JsonEscape(m.TrackName)}\",");
                    sb.AppendLine($"      \"path\": \"{JsonEscape(m.Path)}\",");
                    sb.AppendLine($"      \"durationSec\": {FormatJsonFloat(m.DurationSec)},");
                    sb.AppendLine($"      \"sampleRate\": {m.SampleRate},");
                    sb.AppendLine($"      \"peakDbFs\": {FormatJsonFloat(m.PeakDbFs)},");
                    sb.AppendLine($"      \"rmsDbFs\": {FormatJsonFloat(m.RmsDbFs)},");
                    sb.AppendLine($"      \"totalSamples\": {m.TotalSamples}");
                    sb.AppendLine("    }" + comma);
                }

                sb.AppendLine("  ],");

                sb.AppendLine("  \"takes\": [");
                for (int i = 0; i < takeList.Count; i++)
                {
                    TakeCaptureResult t = takeList[i];
                    string comma = i + 1 < takeList.Count ? "," : string.Empty;
                    sb.AppendLine("    {");
                    sb.AppendLine($"      \"takeId\": \"{JsonEscape(t.TakeId)}\",");
                    sb.AppendLine($"      \"mp4Path\": \"{JsonEscape(t.Mp4Path)}\",");
                    sb.AppendLine($"      \"pngPath\": \"{JsonEscape(t.PngPath)}\",");
                    sb.AppendLine($"      \"framesWritten\": {t.FramesWritten},");
                    sb.AppendLine($"      \"durationSec\": {FormatJsonFloat(t.DurationSec)},");
                    sb.AppendLine($"      \"audioPeakDbFs\": {FormatJsonFloat(t.AudioPeakDbFs)},");
                    sb.AppendLine($"      \"audioRmsDbFs\": {FormatJsonFloat(t.AudioRmsDbFs)},");
                    sb.AppendLine($"      \"success\": {(t.Success ? "true" : "false")},");
                    sb.AppendLine($"      \"error\": \"{JsonEscape(t.Error)}\"");
                    sb.AppendLine("    }" + comma);
                }

                sb.AppendLine("  ]");
                sb.AppendLine("}");

                File.WriteAllText(manifestPath, sb.ToString(), new UTF8Encoding(false));
                LogInfo($"Wrote trailer manifest -> {manifestPath} (musicStems={musicList.Count}, takes={takeList.Count}).");
            }
            catch (Exception ex)
            {
                LogWarning($"WriteManifestJson failed: {ex.Message}");
            }
        }

        private static string FormatJsonFloat(float val)
        {
            if (float.IsNaN(val) || float.IsInfinity(val))
            {
                return "-120.0";
            }

            return val.ToString("0.###", CultureInfo.InvariantCulture);
        }

        private static string JsonEscape(string value)
        {
            if (string.IsNullOrEmpty(value))
            {
                return string.Empty;
            }

            return value
                .Replace("\\", "\\\\")
                .Replace("\"", "\\\"")
                .Replace("\r", "\\r")
                .Replace("\n", "\\n")
                .Replace("\t", "\\t");
        }

        private static void LogInfo(string message)
        {
            Plugin.Log?.LogInfo("[TrailerSceneChoreographer] " + message);
        }

        private static void LogWarning(string message)
        {
            Plugin.Log?.LogWarning("[TrailerSceneChoreographer] " + message);
        }
    }
}
