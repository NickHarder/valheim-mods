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
            Cursor.visible = false;
            CinemaCameraRig.SuppressAllHuds = false;
            HideJotunnDebugInfoPanel();
            HideTutorialRavens();
            EnsureHeroFedAndHealthy(Player.m_localPlayer);
            Directory.CreateDirectory(AutoWorldBootstrapper.OutputDir);

            int captured = 0;
            int requested = 0;

            // Shot 1: Custom 3D Carved Gather Totem & Hanging Gjallarhorn + Single Right-Side Campfire + Dark-Timber Escape Card
            if (ShouldCaptureScreenshotShot(1, "hub") || ShouldCaptureScreenshotShot(2, "hub"))
            {
                yield return StopAllAndSettle(1.0f);
                // Bright sunlit golden-hour Meadows (tod=0.42 hits front-left of totem cleanly without twilight blue cast!)
                SetMood("Clear", 0.42f, 0.08f);
                AutoWorldBootstrapper.PrepareHeroActor(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                AutoWorldBootstrapper.HolsterHandItems(Player.m_localPlayer);
                HideJotunnDebugInfoPanel();
                HideTutorialRavens();
                FlushMessageHudToasts();
                RunCommand("party totem");
                yield return new WaitForSecondsRealtime(0.75f);

                Vector3 hubCenter = GetLocalPlayerCenter();
                Vector3 totemPos = TryFindGatherTotemPosition(hubCenter + GetLocalPlayerForward() * 2.5f);
                Vector3 pFwd = GetLocalPlayerForward();
                pFwd.y = 0f;
                if (pFwd.sqrMagnitude < 0.001f) pFwd = Vector3.forward;
                pFwd.Normalize();
                Vector3 pRight = Vector3.Cross(Vector3.up, pFwd).normalized;
                float pYaw = Mathf.Atan2(pFwd.x, pFwd.z) * Mathf.Rad2Deg;

                // Clear ALL preexisting fireplaces AND zero-ZDO GatherTotem_Campfire/FirePit clones so ZERO campfire ever sits under the Viking's boots on the left!
                DisableAllCampfiresNear(totemPos, 28f, keep: null);
                ClearNearbyVegetation(totemPos, 14.0f);
                ClearClutterSystemSafe();

                // Place STRICTLY ONE crackling stone-ring campfire cleanly on the RIGHT side of the Gather Totem (well clear of the Viking on the left & right-docked card!)
                Vector3 firePos = ResolveGroundNear(totemPos + pRight * 1.25f + pFwd * 0.35f);
                GameObject campFire = SpawnStagePrefab("fire_pit", firePos, Quaternion.identity);
                if (campFire != null)
                {
                    Fireplace fp = campFire.GetComponent<Fireplace>();
                    if (fp != null) { try { fp.m_startFuel = 12f; } catch { } }
                    ZNetView fnv = campFire.GetComponent<ZNetView>();
                    if (fnv != null && fnv.IsValid() && fnv.GetZDO() != null) { fnv.GetZDO().Set(ZDOVars.s_fuel, 12f); }
                }

                Player localHero = Player.m_localPlayer;
                Vector3 heroStand = ResolveGroundNear(totemPos - pRight * 2.55f - pFwd * 2.65f);
                ClearNearbyVegetation(heroStand, 8.5f);
                if (localHero != null)
                {
                    // Closer 3/4 over-the-shoulder hero pose on left-foreground facing Gather Totem + campfire (> 4.8m clear of fire, zero bush sprouts near knees!)
                    localHero.transform.position = heroStand;
                    Vector3 heroFocus = Vector3.Lerp(totemPos, firePos, 0.25f);
                    Vector3 toTotem = heroFocus - heroStand;
                    toTotem.y = 0f;
                    if (toTotem.sqrMagnitude > 0.01f)
                    {
                        localHero.transform.rotation = Quaternion.LookRotation(toTotem.normalized, Vector3.up);
                    }
                    if (localHero.m_body != null)
                    {
                        localHero.m_body.position = heroStand;
                        localHero.m_body.linearVelocity = Vector3.zero;
                        localHero.m_body.angularVelocity = Vector3.zero;
                    }
                    AutoWorldBootstrapper.HolsterHandItems(localHero);
                    EnsureHeroFedAndHealthy(localHero);
                    Physics.SyncTransforms();
                }

                // Shift camera aim left so Gather Totem projects cleanly into the right-middle third (~69% X), completely clear of centered ESC CONTINUE/QUIT gold bar AND right-docked Party Night card!
                Vector3 shot1Target = totemPos - pRight * 1.68f;
                float shot1CamYaw = pYaw + 175f;
                Vector3 estCamPos = shot1Target + Quaternion.Euler(0f, shot1CamYaw, 0f) * new Vector3(0f, 1.90f, 5.90f);
                ClearNearbyVegetation(estCamPos, 8.0f);
                yield return new WaitForSecondsRealtime(0.45f);
                FlushMessageHudToasts();

                SetClearOrbitShot(shot1Target, 5.90f, 1.90f, shot1CamYaw, 46f, 1.38f, orbitTargetGetter: () => shot1Target);
                yield return new WaitForSecondsRealtime(0.70f);

                if (ShouldCaptureScreenshotShot(1, "hub"))
                {
                    requested++;
                    SetMood("Clear", 0.42f, 0.08f);
                    EnsureHeroFedAndHealthy(Player.m_localPlayer);
                    // Re-clear any stray grass clutter/bush sprouts near hero knees and extra campfires/GatherTotem_Campfire clones so ONLY our single right-side campfire burns!
                    ClearNearbyVegetation(heroStand, 8.5f);
                    ClearClutterSystemSafe();
                    DisableAllCampfiresNear(totemPos, 28f, keep: campFire);
                    FlushMessageHudToasts();
                    try { Menu.instance?.Show(); } catch { }
                    yield return new WaitForSecondsRealtime(0.65f);
                    ClearClutterSystemSafe();
                    FlushMessageHudToasts();
                    yield return CapturePngWithFallbackCoroutine("ingame_01_escape_menu_launcher.png", preferCompositeUi: true, onSuccess: () => captured++);
                    try { Menu.instance?.Hide(); } catch { }
                    yield return new WaitForSecondsRealtime(0.35f);
                }

                // Shot 2: Custom 9-Slice Dark-Timber & Riveted-Iron [F2] Party Night Hub + 4 3D Relief Medallions
                if (ShouldCaptureScreenshotShot(2, "hub"))
                {
                    requested++;
                    SetMood("Clear", 0.42f, 0.08f);
                    EnsureHeroFedAndHealthy(Player.m_localPlayer);
                    // Move local hero cleanly behind camera so sunlit Meadows clearing, Gather Totem & crackling campfire shine cleanly behind the [F2] modal
                    if (localHero != null)
                    {
                        Vector3 awayPos = ResolveGroundNear(totemPos - pFwd * 18f + pRight * 12f);
                        localHero.transform.position = awayPos;
                        if (localHero.m_body != null)
                        {
                            localHero.m_body.position = awayPos;
                            localHero.m_body.linearVelocity = Vector3.zero;
                        }
                        Physics.SyncTransforms();
                    }
                    // Pick an elevated, terrain-cleared, obstacle-free sunlit Meadows vista camera (NEVER pressed up against a brick wall or dirt mound!)
                    Vector3 shot2Focus = Vector3.Lerp(totemPos, firePos, 0.50f);
                    Vector3 shot2CamPos = ResolveClearElevatedMeadowsCamera(shot2Focus, pYaw + 168f, 9.2f, 3.55f);
                    ClearNearbyVegetation(shot2CamPos, 8.0f);
                    ClearNearbyVegetation(shot2Focus, 14.0f);
                    ClearClutterSystemSafe();
                    DisableAllCampfiresNear(totemPos, 28f, keep: campFire);
                    CinemaCameraRig.SetStaticLookShot(shot2CamPos, () => shot2Focus + Vector3.up * 1.15f, 52f, 52f, 3.5f);
                    yield return new WaitForSecondsRealtime(0.40f);
                    FlushMessageHudToasts();
                    TrySetPartyHubModalOpen(true);
                    yield return new WaitForSecondsRealtime(0.75f);
                    FlushMessageHudToasts();
                    yield return CapturePngWithFallbackCoroutine("ingame_02_party_hub_modal.png", preferCompositeUi: true, onSuccess: () => captured++);
                    TrySetPartyHubModalOpen(false);
                    yield return new WaitForSecondsRealtime(0.35f);
                }

                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 3: Prop Hunt — Living Sunlit Open-World Meadows Camp with Centered piece_beehive Hider + Patrolling Armored Seeker Bot
            if (ShouldCaptureScreenshotShot(3, "prophunt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.45f, 0.12f);
                RunCommand("ph bots 2");
                RunCommand("ph hiderbots 3");
                RunCommand("ph practice hider OpenWorldMeadows");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();

                Vector3 phPos = ResolveGroundNear(GetLocalPlayerPos());
                Vector3 phFwd = GetLocalPlayerForward();
                phFwd.y = 0f;
                if (phFwd.sqrMagnitude < 0.001f) phFwd = Vector3.forward;
                phFwd.Normalize();
                Vector3 phRight = Vector3.Cross(Vector3.up, phFwd).normalized;
                float phYaw = Mathf.Atan2(phFwd.x, phFwd.z) * Mathf.Rad2Deg;

                // Clear any campfire, Stubbe tree stumps, or dense shrubs within 12.5m so ZERO stump ever crowds the disguised beehive
                DisableAllCampfiresNear(phPos, 14f, keep: null);
                ClearNearbyVegetation(phPos, 12.5f);
                ClearClutterSystemSafe();

                // Stage recognizable rustic Meadows camp/village vignette in mid/background (wooden hut frame, fence line, barrels, wood stack, companion beehive stand)
                StagePropHuntMeadowsCampVignette(phPos, phFwd, phRight);

                // Explicitly force-disguise the local Hider as a human-scale piece_beehive (bypassing OpenWorldMeadows wilderness Stubbe randomizer!)
                string hivePrefab = (ZNetScene.instance != null && ZNetScene.instance.GetPrefab("piece_beehive") != null)
                    ? "piece_beehive"
                    : "Beehive";
                TryPropHuntMorphIntoProp(hivePrefab, forceExactPrefab: true);

                // Spawn & position 1 armored Seeker bot cleanly patrolling mid-ground so Prop Hunt reads instantaneously!
                Vector3 seekerPatrolPos = ResolveGroundNear(phPos + phFwd * 5.2f + phRight * 1.85f);
                TryPositionPropHuntSeekerBotInMidground(seekerPatrolPos, phPos);

                // Pull camera back cleanly (~5.2m distance, ~1.9m height) showing the disguised Beehive nestled beside hut, fence, barrels, wood stack & patrolling Seeker bot
                float shot3CamRad = (phYaw + 174f) * Mathf.Deg2Rad;
                Vector3 shot3Horiz = new Vector3(Mathf.Sin(shot3CamRad) * 5.2f, 0f, Mathf.Cos(shot3CamRad) * 5.2f);
                Vector3 shot3CamXZ = phPos + shot3Horiz;
                float shot3CamGroundY = ResolveGroundNear(shot3CamXZ).y;
                float shot3MidGroundY = ResolveGroundNear(phPos + shot3Horiz * 0.5f).y;
                float shot3CamY = Mathf.Max(phPos.y + 1.90f, shot3CamGroundY + 1.55f, shot3MidGroundY + 1.35f);
                Vector3 shot3CamPos = new Vector3(shot3CamXZ.x, shot3CamY, shot3CamXZ.z);
                ClearNearbyVegetation(shot3CamPos, 6.5f);
                ClearClutterSystemSafe();
                CinemaCameraRig.SuppressAllHuds = false;
                CinemaCameraRig.SetStaticLookShot(shot3CamPos, () => phPos + phFwd * 1.15f + Vector3.up * 0.78f, 48f, 48f, 3.5f);
                yield return new WaitForSecondsRealtime(0.45f);
                TryPositionPropHuntSeekerBotInMidground(seekerPatrolPos, phPos);
                yield return new WaitForSecondsRealtime(0.10f);
                TryPositionPropHuntSeekerBotInMidground(seekerPatrolPos, phPos);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_03_prophunt_openworld_meadows.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 4: Prop Hunt — GuessWho inside Enclosed 2-Story VikingGreatHall (Elevated Nave Camera, Zero Cape Block, Zero Motion Blur, Zero Overlapping NPCs)
            if (ShouldCaptureScreenshotShot(4, "prophunt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.44f, 0.10f);
                // Launch GuessWho directly on VikingGreatHall via AppDomain bus (avoids ph practice 'hunter' fallback to TavernCourtyard!)
                StartModLeg("PropHunt", "GuessWho", "VikingGreatHall", 6);
                yield return WaitForClearScreenAndSettle(4.8f, 22.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                // Verify real VikingGreatHall floor exists and position local player cleanly along the south-west banquet aisle
                Vector3 hallOrigin = Vector3.zero;
                float hallFloorY = 0f;
                float hallDeadline = Time.realtimeSinceStartup + 5.5f;
                bool positionedInHall = false;
                while (!positionedInHall && Time.realtimeSinceStartup < hallDeadline)
                {
                    positionedInHall = TryPositionPlayerInGreatHallGrandNave(out hallOrigin, out hallFloorY);
                    if (!positionedInHall)
                    {
                        yield return new WaitForSecondsRealtime(0.35f);
                    }
                }
                yield return new WaitForSecondsRealtime(0.55f);
                // Hide any glowing cyan Bifrost portal rim (PH_BifrostPortal_A / PH_BifrostPortal_B / portal_wood) on the right side of the hall!
                HidePropHuntPortalsNear(positionedInHall ? hallOrigin : GetLocalPlayerCenter(), 50f);
                CinemaCameraRig.SuppressAllHuds = false;
                // Nudge elevated nave camera +0.75m forward & pitched slightly up so NO cropped foreground hearth/brazier edge sits beneath the bottom ability bar!
                if (positionedInHall)
                {
                    Vector3 naveCamPos = new Vector3(hallOrigin.x - 8.65f, hallFloorY + 3.95f, hallOrigin.z + 1.25f);
                    Vector3 naveLookTarget = new Vector3(hallOrigin.x + 3.4f, hallFloorY + 2.88f, hallOrigin.z - 0.30f);
                    ClearForegroundActorsNearCamera(naveCamPos, hallOrigin + new Vector3(2.0f, 0.15f, -3.2f), 3.6f);
                    SpreadOverlappingGuessWhoNpcs(hallOrigin, hallFloorY, minSeparationMeters: 1.65f);
                    CinemaCameraRig.SetStaticLookShot(naveCamPos, () => naveLookTarget, 62f, 62f, 3.5f);
                }
                else
                {
                    Vector3 fallbackPos = GetLocalPlayerCenter();
                    CinemaCameraRig.SetOrbitShot(
                        () => fallbackPos,
                        5.2f,
                        5.2f,
                        3.75f,
                        3.75f,
                        -90f,
                        0f,
                        3.5f,
                        62f,
                        2.35f);
                }
                yield return new WaitForSecondsRealtime(0.60f);
                HidePropHuntPortalsNear(positionedInHall ? hallOrigin : GetLocalPlayerCenter(), 50f);
                if (positionedInHall)
                {
                    SpreadOverlappingGuessWhoNpcs(hallOrigin, hallFloorY, minSeparationMeters: 1.65f);
                }
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_04_prophunt_guesswho_meadhall.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 5: Valheim TTT — Open Village Clearing Blood-Oath Runestone & 4 Static Watchful Vikings at Atmospheric Twilight Dusk
            if (ShouldCaptureScreenshotShot(5, "ttt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                // Rich blue-amber twilight dusk (tod=0.69 reveals thatched village roofs, palisades & birches instead of pitch-black midnight!)
                SetMood("Clear", 0.69f, 0.12f);
                RunCommand("ttt_config set PrepSeconds 2");
                StartModLeg("TTT", "ClassicTtt", "OpenWorldRealVillage", 6);
                yield return WaitForClearScreenAndSettle(4.0f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                bool framedShrine = TryFrameTttBloodOathShrine(out Vector3 shrineCenter, out float shrineCameraYaw, out float shrineCameraDist);
                yield return new WaitForSecondsRealtime(0.35f);
                CinemaCameraRig.SuppressAllHuds = false;
                List<MonoBehaviour> frozenTttBots = new List<MonoBehaviour>(8);
                if (framedShrine)
                {
                    ClearClutterSystemSafe();
                    float tunedDist = Mathf.Clamp(shrineCameraDist + 1.05f, 6.2f, 7.1f);
                    float camRad = shrineCameraYaw * Mathf.Deg2Rad;
                    Vector3 camDirXZ = new Vector3(Mathf.Sin(camRad), 0f, Mathf.Cos(camRad));
                    // Measure terrain height at midpoint and camera so foreground dirt mound NEVER hides the stepped mossy plinth base!
                    float midGroundY = ResolveGroundNear(shrineCenter + camDirXZ * (tunedDist * 0.50f)).y;
                    float camGroundY = ResolveGroundNear(shrineCenter + camDirXZ * tunedDist).y;
                    float camHeight = Mathf.Max(
                        2.60f,
                        (midGroundY - shrineCenter.y) + 2.25f,
                        (camGroundY - shrineCenter.y) + 2.15f);
                    Vector3 estShrineCam = shrineCenter + new Vector3(camDirXZ.x * tunedDist, camHeight, camDirXZ.z * tunedDist);
                    ClearNearbyVegetation(estShrineCam, 6.0f);
                    CinemaCameraRig.SetOrbitShot(
                        () => shrineCenter,
                        tunedDist,
                        tunedDist,
                        camHeight,
                        camHeight,
                        shrineCameraYaw,
                        0f,
                        3.5f,
                        52f,
                        1.15f);
                    yield return new WaitForSecondsRealtime(0.35f);
                    // Pose 4 Vikings in clean, well-spaced static watchful standoff stances (2 left, 2 right, non-overlapping silhouettes, no horizontal tray shields) & freeze!
                    TryPoseTttActorsAroundShrine(shrineCenter, shrineCameraYaw, freezeBotsForCapture: true, frozenOut: frozenTttBots);
                    // Wait 4 stationary frames after locking camera & freezing bots so zero motion-blur hits the front-left Viking!
                    for (int f = 0; f < 4; f++)
                    {
                        yield return null;
                    }
                }
                else
                {
                    SetClearOrbitShot(GetLocalPlayerCenter(), 9.5f, 5.8f, GetLocalPlayerYaw() + 35f, 52f, 1.4f);
                    yield return new WaitForSecondsRealtime(0.65f);
                }

                FlushMessageHudToasts();
                try
                {
                    yield return CapturePngWithFallbackCoroutine("ingame_05_ttt_real_village_fog.png", preferCompositeUi: true, onSuccess: () => captured++);
                }
                finally
                {
                    RestoreFrozenBehaviours(frozenTttBots);
                }
                CinemaCameraRig.Release();
            }

            // Shot 6: Valheim TTT — Torchlit FjordKeep Active TRAITOR State + Glowing Blue Astrolabe + Courtyard Vikings (~25% Floor)
            if (ShouldCaptureScreenshotShot(6, "ttt"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.64f, 0.12f);
                RunCommand("ttt_config set PrepSeconds 2");
                StartModLeg("TTT", "ClassicTtt", "FjordKeep", 6);
                yield return WaitForClearScreenAndSettle(3.6f, 20.0f);
                // Force Active phase (NOT PREPARING!) + Traitor role so bottom-left TTT card shows crimson TRAITOR badge!
                TryForceTttActivePhase();
                yield return new WaitForSecondsRealtime(0.45f);
                RunCommand("ttt_forcerole Traitor");
                yield return new WaitForSecondsRealtime(0.75f);
                // Re-equip full armored iron Viking gear & fed HP AFTER role assignment so hero never appears bald or 25 HP!
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                CinemaCameraRig.SuppressAllHuds = false;

                List<MonoBehaviour> frozenFjordBots = new List<MonoBehaviour>(8);
                bool stagedFjordKeep = TryStageFjordKeepAstrolabeCourtyard(out Vector3 fjordFocus, out float fjordCamYaw, frozenFjordBots);
                if (stagedFjordKeep)
                {
                    // Lower camera pitch (height=1.95m, lookHeightOffset=2.05m) so stone floor occupies ~25% of frame instead of 45%!
                    SetClearOrbitShot(
                        fjordFocus,
                        8.6f,
                        1.95f,
                        fjordCamYaw,
                        54f,
                        2.05f,
                        allowHighFallback: false,
                        orbitTargetGetter: () => fjordFocus);
                }
                else
                {
                    SetClearOrbitShot(GetLocalPlayerCenter(), 8.6f, 1.95f, GetLocalPlayerYaw() + 28f, 54f, 2.05f, allowHighFallback: false);
                }
                yield return new WaitForSecondsRealtime(0.65f);
                FlushMessageHudToasts();
                try
                {
                    yield return CapturePngWithFallbackCoroutine("ingame_06_ttt_fjord_keep_grounded.png", preferCompositeUi: true, onSuccess: () => captured++);
                }
                finally
                {
                    RestoreFrozenBehaviours(frozenFjordBots);
                }
                CinemaCameraRig.Release();
            }

            // Shot 7: Valheim Flood — Blender-Sculpted Dragon-Prow Viking Log-Raft + Wide Red-and-White Sail (ZERO Serpent Photobomb!)
            if (ShouldCaptureScreenshotShot(7, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.40f, 0.14f);
                StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                TryInvokeFloodShipwrightRequest("corewood_barge");
                yield return new WaitForSecondsRealtime(1.0f);
                RunCommand("flood skip");
                // Wait cleanly past the FloodRise transition & brief start callout so HUD is sleek and mast/sail have full sky clearance
                yield return new WaitForSecondsRealtime(8.0f);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                TrySeatLocalPlayerOnNearestShip(isLongship: false);
                Vector3 shipCenter = GetLocalShipOrPlayerCenter();
                float shipYaw = GetLocalShipOrPlayerYaw();
                // Move & deactivate BOTH Character Serpents AND zero-ZDO ValheimFlood_VisualSerpent_* clones >= 85m away!
                HideAmbientSerpents(shipCenter, 240f);

                // Stage distant rival War Longship in OPEN DEEP BAY WATER (upper-right fjord, zero shore boulders clipping hull!)
                float camYawDeg = shipYaw + 46f;
                float camRad = camYawDeg * Mathf.Deg2Rad;
                Vector3 camOffset = new Vector3(Mathf.Sin(camRad) * 10.6f, 3.65f, Mathf.Cos(camRad) * 10.6f);
                Vector3 estCamPos = shipCenter + camOffset;
                Vector3 camFwd = (shipCenter - estCamPos);
                camFwd.y = 0f;
                camFwd.Normalize();
                Vector3 camRight = Vector3.Cross(Vector3.up, camFwd).normalized;
                Vector3 rivalPos = FindOpenDeepWaterSpot(estCamPos + camFwd * 52.0f + camRight * 18.5f, camFwd, camRight, shipCenter.y);
                DisableBouldersNear(rivalPos, 14f);
                SpawnStagePrefab("VikingShip", rivalPos, Quaternion.Euler(0f, camYawDeg - 108f, 0f));
                yield return new WaitForSecondsRealtime(0.45f);
                CinemaCameraRig.SuppressAllHuds = false;
                // Crisp 3/4 bow-quarter hero angle placing Dragon Raft lower-left & distant War Longship cleanly separated in upper-right bay
                SetClearOrbitShot(
                    shipCenter,
                    10.6f,
                    3.65f,
                    camYawDeg,
                    46f,
                    1.85f,
                    allowHighFallback: false,
                    orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.65f);
                HideAmbientSerpents(GetLocalShipOrPlayerCenter(), 240f);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_07_flood_coastal_raft_build.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 8: Valheim Flood — War Longship + Rival Combat Ship (~26m off Bow/Starboard Quarter) in Active Naval Combat
            if (ShouldCaptureScreenshotShot(8, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.40f, 0.16f);
                StartModLeg("Flood", "ClassicFlood", "MeadhallBasin", 3, "HighTide");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                TryGrantLocalFloodGold(1500);
                yield return new WaitForSecondsRealtime(0.35f);
                TryInvokeFloodShipwrightRequest("shipwright_hull:longship");
                yield return new WaitForSecondsRealtime(1.1f);
                TryInvokeFloodShipwrightRequest("shipwright_mount:turret");
                yield return new WaitForSecondsRealtime(0.65f);
                TryInvokeFloodShipwrightRequest("shipwright_mount:ward");
                yield return new WaitForSecondsRealtime(0.85f);
                RunCommand("flood skip");
                // Wait cleanly into active Fight phase past any start announcement banner
                yield return new WaitForSecondsRealtime(8.0f);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                TrySeatLocalPlayerOnNearestShip(isLongship: true);
                Vector3 shipCenter = GetLocalShipOrPlayerCenter();
                float shipYaw = GetLocalShipOrPlayerYaw();
                HideAmbientSerpents(shipCenter, 240f);
                DisableStrayWaterArtifacts(shipCenter, 45f);

                // Bring/orient a second rival ship cleanly into mid-ground coastal fjord (~26m off bow/starboard quarter) for active naval combat!
                float shot8CamYaw = shipYaw + 52f;
                float shot8Rad = shot8CamYaw * Mathf.Deg2Rad;
                Vector3 estCam8 = shipCenter + new Vector3(Mathf.Sin(shot8Rad) * 24.0f, 6.6f, Mathf.Cos(shot8Rad) * 24.0f);
                Vector3 camFwd8 = shipCenter - estCam8;
                camFwd8.y = 0f;
                if (camFwd8.sqrMagnitude < 0.001f) camFwd8 = Vector3.forward;
                camFwd8.Normalize();
                Vector3 camRight8 = Vector3.Cross(Vector3.up, camFwd8).normalized;
                Vector3 rivalTarget8 = FindOpenDeepWaterSpot(shipCenter + camFwd8 * 17.0f + camRight8 * 19.5f, camFwd8, camRight8, shipCenter.y);
                DisableBouldersNear(rivalTarget8, 14f);
                Vector3 rivalToHero8 = shipCenter - rivalTarget8;
                rivalToHero8.y = 0f;
                Quaternion rivalRot8 = rivalToHero8.sqrMagnitude > 0.01f
                    ? Quaternion.LookRotation(rivalToHero8.normalized, Vector3.up) * Quaternion.Euler(0f, 34f, 0f)
                    : Quaternion.Euler(0f, shot8CamYaw - 115f, 0f);
                SpawnStagePrefab("VikingShip", rivalTarget8, rivalRot8);
                yield return new WaitForSecondsRealtime(0.35f);

                CinemaCameraRig.SuppressAllHuds = false;
                // Pulled-back 24.0m elevated 3/4 view: ENTIRE War Longship + rival combat ship cleanly framed in coastal fjord!
                SetClearOrbitShot(
                    shipCenter,
                    24.0f,
                    6.6f,
                    shot8CamYaw,
                    50f,
                    3.35f,
                    allowHighFallback: false,
                    orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.65f);
                HideAmbientSerpents(GetLocalShipOrPlayerCenter(), 240f);
                DisableStrayWaterArtifacts(GetLocalShipOrPlayerCenter(), 45f);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_08_flood_coastal_combat.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 9: Valheim Flood — 100% Upright Ashlands Drakkar Armada on Turquoise Arctic Fjord Water (~16% Pullback + Clear Foreground + Escort Ship)
            if (ShouldCaptureScreenshotShot(9, "flood"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Clear", 0.44f, 0.34f);
                StartModLeg("Flood", "RagnarokArmada", "Drakkar", 3);
                yield return WaitForClearScreenAndSettle(4.4f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();

                Vector3 drakkarCenter = GetLocalShipOrPlayerCenter();
                float drakkarYaw = GetLocalShipOrPlayerYaw();
                HideAmbientSerpents(drakkarCenter, 240f);
                DisableStrayWaterArtifacts(drakkarCenter, 45f);

                // Pull back ~16% (28.5m radius, 9.8m height) and clear any foreground ship prow/mast/rigging sticking into bottom-left or top-right!
                float shot9CamYaw = drakkarYaw + 124f;
                float shot9Rad = shot9CamYaw * Mathf.Deg2Rad;
                Vector3 estCam9 = drakkarCenter + new Vector3(Mathf.Sin(shot9Rad) * 28.5f, 9.8f, Mathf.Cos(shot9Rad) * 28.5f);
                Vector3 camFwd9 = drakkarCenter - estCam9;
                camFwd9.y = 0f;
                if (camFwd9.sqrMagnitude < 0.001f) camFwd9 = Vector3.forward;
                camFwd9.Normalize();
                Vector3 camRight9 = Vector3.Cross(Vector3.up, camFwd9).normalized;
                Vector3 escortPos9 = FindOpenDeepWaterSpot(drakkarCenter + camFwd9 * 23.0f + camRight9 * 25.5f, camFwd9, camRight9, drakkarCenter.y);
                EnsureDrakkarForegroundClearAndEscortVisible(drakkarCenter, estCam9, escortPos9, drakkarYaw);
                yield return new WaitForSecondsRealtime(0.35f);

                CinemaCameraRig.SuppressAllHuds = false;
                SetClearOrbitShot(
                    drakkarCenter,
                    28.5f,
                    9.8f,
                    shot9CamYaw,
                    50f,
                    2.80f,
                    allowHighFallback: false,
                    orbitTargetGetter: GetLocalShipOrPlayerCenter);
                yield return new WaitForSecondsRealtime(0.75f);
                HideAmbientSerpents(GetLocalShipOrPlayerCenter(), 240f);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_09_flood_drakkar_armada.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
                CleanupStageObjects();
            }

            // Shot 10: Valheim Deathrun — Sunlit Coastal Stone-and-Timber Viaduct (BifrostRun) with Viking LEFT & LokiPedestal_Command 100% Unobstructed RIGHT
            if (ShouldCaptureScreenshotShot(10, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                // Crisp sunlit coastal morning matching mockup_v2_05L (zero dark muddy fog!)
                SetMood("Clear", 0.36f, 0.12f);
                RunCommand("dr practice loki BifrostRun");
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                // Wait cleanly 3.4s past WaitForClearScreenAndSettle (total ~7.5s, past the 4s Prep->Active teleport & 'GO!' banner while all runner bots are still alive!)
                yield return new WaitForSecondsRealtime(3.4f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                CinemaCameraRig.SuppressAllHuds = false;
                // Classic elevated 3/4 catwalk angle: camera moved 1.55m LEFT & 1.05m HIGHER, Viking on LEFT catwalk, LokiPedestal_Command 100% unobstructed RIGHT foreground!
                if (TryResolveDeathrunLokiPedestalShot(out Vector3 lokiCamPos, out Vector3 lokiLookTarget))
                {
                    CinemaCameraRig.SetStaticLookShot(lokiCamPos, () => lokiLookTarget, 56f, 56f, 3.5f);
                }
                else
                {
                    Vector3 lokiFocus = TryResolveDeathrunLokiPedestalFocus(out float bridgeYaw);
                    CinemaCameraRig.SetOrbitShot(
                        () => lokiFocus,
                        3.85f,
                        3.85f,
                        3.00f,
                        3.00f,
                        bridgeYaw + 14f,
                        0f,
                        3.5f,
                        56f,
                        1.45f);
                }
                yield return new WaitForSecondsRealtime(0.35f);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_10_deathrun_coastal_viaduct.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 11: Valheim Deathrun — Organic Voronoi Sea-Ice Floe Archipelago + 4 Exposed Frost-Obelisks (Orbited +14 deg Clockwise -> Lower-Right Third!)
            if (ShouldCaptureScreenshotShot(11, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                SetMood("Snow", 0.40f, 0.18f);
                StartModLeg("Deathrun", "RunicSpleef", "DeepNorthShatterRink", 5);
                yield return WaitForClearScreenAndSettle(3.8f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                CinemaCameraRig.SuppressAllHuds = false;
                Vector3 spleefCenter = TryResolveDeathrunCourseOriginOrPlayer();
                SnapSpleefFightersOntoIceFloes(spleefCenter);
                // Orbit +14 deg clockwise around arena center (52 -> 66 deg): closest Runic Obelisk sits cleanly in LOWER-RIGHT THIRD, 100% clear of bottom-center HUD pill!
                CinemaCameraRig.SetOrbitShot(
                    () => spleefCenter,
                    29.8f,
                    29.8f,
                    13.0f,
                    13.0f,
                    66f,
                    0f,
                    3.5f,
                    50f,
                    1.65f);
                yield return new WaitForSecondsRealtime(0.45f);
                SnapSpleefFightersOntoIceFloes(spleefCenter);
                yield return new WaitForSecondsRealtime(0.10f);
                SnapSpleefFightersOntoIceFloes(spleefCenter);
                FlushMessageHudToasts();
                yield return CapturePngWithFallbackCoroutine("ingame_11_deathrun_runic_spleef.png", preferCompositeUi: true, onSuccess: () => captured++);
                CinemaCameraRig.Release();
            }

            // Shot 12: Valheim Deathrun — Nighttime Meadhall Draugr Siege (Zero Photobombing Foreground Bot + Clear Palisade & Draugr Lane Depth)
            if (ShouldCaptureScreenshotShot(12, "deathrun"))
            {
                requested++;
                yield return StopAllAndSettle(1.0f);
                StartModLeg("Deathrun", "DraugrSiege", "MeadhallHoldout", 4);
                yield return WaitForClearScreenAndSettle(4.2f, 20.0f);
                AutoWorldBootstrapper.EquipHeroVikingGear(Player.m_localPlayer);
                EnsureHeroFedAndHealthy(Player.m_localPlayer);
                HideTutorialRavens();
                FlushMessageHudToasts();
                CinemaCameraRig.SuppressAllHuds = false;
                // Frame fortified courtyard, Viking defender, and hero deathrun_siege_aegis_pyre cleanly with clear palisade & Draugr siege lane depth!
                Vector3 siegeFocus = TryFindSiegeAegisPyreOrPlayer();
                float siegeYaw = 148f;
                float siegeRad = siegeYaw * Mathf.Deg2Rad;
                Vector3 estSiegeCam = siegeFocus + new Vector3(Mathf.Sin(siegeRad) * 11.4f, 3.55f, Mathf.Cos(siegeRad) * 11.4f);
                List<MonoBehaviour> frozenSiegeBots = new List<MonoBehaviour>(8);
                StageSiegeCourtyardActorsCleanly(siegeFocus, estSiegeCam, freezeBotsForCapture: false, frozenOut: null);
                SetClearOrbitShot(siegeFocus, 11.4f, 3.55f, siegeYaw, 52f, 1.45f, allowHighFallback: false, orbitTargetGetter: () => siegeFocus);
                yield return new WaitForSecondsRealtime(0.55f);
                // Re-clear any bot or Draugr wandering near the bottom-center camera edge and freeze bots cleanly for capture!
                StageSiegeCourtyardActorsCleanly(siegeFocus, CinemaCameraRig.CurrentPosition.sqrMagnitude > 1f ? CinemaCameraRig.CurrentPosition : estSiegeCam, freezeBotsForCapture: true, frozenOut: frozenSiegeBots);
                yield return new WaitForSecondsRealtime(0.08f);
                FlushMessageHudToasts();
                try
                {
                    yield return CapturePngWithFallbackCoroutine("ingame_12_deathrun_grounded_siege.png", preferCompositeUi: true, onSuccess: () => captured++);
                }
                finally
                {
                    RestoreFrozenBehaviours(frozenSiegeBots);
                }
                CinemaCameraRig.Release();
            }

            yield return StopAllAndSettle(1.0f);
            LogInfo($"=== [Screenshots] Complete: {captured}/{requested} real in-game screenshots saved to '{AutoWorldBootstrapper.OutputDir}' ===");
            Application.Quit(0);
        }

        private struct CameraPostFxSnapshot
        {
            public object CameraEffectsObj;
            public bool HadMotionBlurField;
            public bool PrevMotionBlur;
            public bool HadDofField;
            public bool PrevDof;
            public bool HadForceDofField;
            public bool PrevForceDof;
            public object PostMotionBlurModel;
            public bool PrevPostMotionBlurEnabled;
            public object PostDofModel;
            public bool PrevPostDofEnabled;
        }

        private static CameraPostFxSnapshot SuppressCameraMotionBlurAndDof()
        {
            CameraPostFxSnapshot snap = default;
            try
            {
                object camFx = null;
                Type camFxType = FindLoadedType("CameraEffects");
                if (camFxType != null)
                {
                    PropertyInfo pInst = camFxType.GetProperty("instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (pInst != null) camFx = pInst.GetValue(null);
                    if (camFx == null)
                    {
                        FieldInfo fInst = camFxType.GetField("m_instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static)
                            ?? camFxType.GetField("instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                        if (fInst != null) camFx = fInst.GetValue(null);
                    }
                    if (camFx == null && GameCamera.instance != null)
                    {
                        camFx = GameCamera.instance.GetComponent(camFxType) ?? GameCamera.instance.GetComponentInChildren(camFxType, true);
                    }
                }

                object postBeh = null;
                if (camFx != null)
                {
                    snap.CameraEffectsObj = camFx;
                    Type t = camFx.GetType();
                    FieldInfo fMb = t.GetField("m_motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    if (fMb != null && fMb.FieldType == typeof(bool))
                    {
                        snap.HadMotionBlurField = true;
                        snap.PrevMotionBlur = (bool)fMb.GetValue(camFx);
                        fMb.SetValue(camFx, false);
                    }
                    MethodInfo mSetMb = t.GetMethod("SetMotionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance, null, new[] { typeof(bool) }, null);
                    if (mSetMb != null)
                    {
                        try { mSetMb.Invoke(camFx, new object[] { false }); } catch { }
                    }

                    FieldInfo fDof = t.GetField("m_dof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    if (fDof != null && fDof.FieldType == typeof(bool))
                    {
                        snap.HadDofField = true;
                        snap.PrevDof = (bool)fDof.GetValue(camFx);
                        fDof.SetValue(camFx, false);
                    }
                    FieldInfo fForceDof = t.GetField("m_forceDof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    if (fForceDof != null && fForceDof.FieldType == typeof(bool))
                    {
                        snap.HadForceDofField = true;
                        snap.PrevForceDof = (bool)fForceDof.GetValue(camFx);
                        fForceDof.SetValue(camFx, false);
                    }
                    MethodInfo mSetDof = t.GetMethod("SetDof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance, null, new[] { typeof(bool) }, null);
                    if (mSetDof != null)
                    {
                        try { mSetDof.Invoke(camFx, new object[] { false }); } catch { }
                    }

                    FieldInfo fPost = t.GetField("m_postProcessing", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    postBeh = fPost?.GetValue(camFx);
                }

                // Also directly toggle UnityEngine.PostProcessing.PostProcessingBehaviour profile models (motionBlur + depthOfField) even if CameraEffects wasn't resolved
                if (postBeh == null && GameCamera.instance != null && GameCamera.instance.m_camera != null)
                {
                    postBeh = GameCamera.instance.m_camera.GetComponent("PostProcessingBehaviour");
                }

                if (postBeh != null)
                {
                    Type pt = postBeh.GetType();
                    object profile = pt.GetField("profile", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(postBeh)
                        ?? pt.GetProperty("profile", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(postBeh);
                    if (profile != null)
                    {
                        Type prt = profile.GetType();
                        object mbModel = prt.GetField("motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(profile)
                            ?? prt.GetProperty("motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(profile);
                        if (mbModel != null)
                        {
                            PropertyInfo pEn = mbModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                            if (pEn != null && pEn.CanRead && pEn.CanWrite && pEn.PropertyType == typeof(bool))
                            {
                                snap.PostMotionBlurModel = mbModel;
                                snap.PrevPostMotionBlurEnabled = (bool)pEn.GetValue(mbModel);
                                pEn.SetValue(mbModel, false);
                            }
                        }

                        object dofModel = prt.GetField("depthOfField", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(profile)
                            ?? prt.GetProperty("depthOfField", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(profile);
                        if (dofModel != null)
                        {
                            PropertyInfo pEn = dofModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                            if (pEn != null && pEn.CanRead && pEn.CanWrite && pEn.PropertyType == typeof(bool))
                            {
                                snap.PostDofModel = dofModel;
                                snap.PrevPostDofEnabled = (bool)pEn.GetValue(dofModel);
                                pEn.SetValue(dofModel, false);
                            }
                        }
                    }
                }
            }
            catch { }

            return snap;
        }

        private static void RestoreCameraMotionBlurAndDof(CameraPostFxSnapshot snap)
        {
            try
            {
                if (snap.PostMotionBlurModel != null)
                {
                    PropertyInfo pEn = snap.PostMotionBlurModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                    if (pEn != null && pEn.CanWrite) pEn.SetValue(snap.PostMotionBlurModel, snap.PrevPostMotionBlurEnabled);
                }
                if (snap.PostDofModel != null)
                {
                    PropertyInfo pEn = snap.PostDofModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                    if (pEn != null && pEn.CanWrite) pEn.SetValue(snap.PostDofModel, snap.PrevPostDofEnabled);
                }
                if (snap.CameraEffectsObj != null)
                {
                    Type t = snap.CameraEffectsObj.GetType();
                    if (snap.HadForceDofField)
                    {
                        t.GetField("m_forceDof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.SetValue(snap.CameraEffectsObj, snap.PrevForceDof);
                    }
                    if (snap.HadMotionBlurField)
                    {
                        t.GetField("m_motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.SetValue(snap.CameraEffectsObj, snap.PrevMotionBlur);
                        MethodInfo mSetMb = t.GetMethod("SetMotionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance, null, new[] { typeof(bool) }, null);
                        if (mSetMb != null) { try { mSetMb.Invoke(snap.CameraEffectsObj, new object[] { snap.PrevMotionBlur }); } catch { } }
                    }
                    if (snap.HadDofField)
                    {
                        t.GetField("m_dof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.SetValue(snap.CameraEffectsObj, snap.PrevDof);
                        MethodInfo mSetDof = t.GetMethod("SetDof", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance, null, new[] { typeof(bool) }, null);
                        if (mSetDof != null) { try { mSetDof.Invoke(snap.CameraEffectsObj, new object[] { snap.PrevDof }); } catch { } }
                    }
                }
            }
            catch { }
        }

        private static IEnumerator CapturePngWithFallbackCoroutine(string fileName, bool preferCompositeUi, Action onSuccess = null)
        {
            string outPath = Path.Combine(AutoWorldBootstrapper.OutputDir, fileName);
            bool saved = false;

            // Global Capture Hygiene: hide white mouse pointer, disable vanilla '+' crosshair, and suppress MotionBlur/DOF while settling stationary frames so Unity's temporal motion-vector buffer clears to ZERO velocity!
            Cursor.visible = false;
            CameraPostFxSnapshot postFxSnap = SuppressCameraMotionBlurAndDof();
            GameObject crosshairGo = null;
            bool prevCrosshairActive = false;
            bool prevCrosshairEnabled = false;
            Behaviour crosshairComp = null;
            try
            {
                if (Hud.instance != null && Hud.instance.m_crosshair != null)
                {
                    crosshairComp = Hud.instance.m_crosshair;
                    crosshairGo = crosshairComp.gameObject;
                    prevCrosshairActive = crosshairGo.activeSelf;
                    prevCrosshairEnabled = crosshairComp.enabled;
                    crosshairComp.enabled = false;
                    crosshairGo.SetActive(false);
                }
            }
            catch { }

            try
            {
                // Settle 0.25s + 6 stationary frames with camera locked so Unity temporal motion vectors & post-FX clear completely
                yield return new WaitForSecondsRealtime(0.25f);
                for (int settleFrame = 0; settleFrame < 6; settleFrame++)
                {
                    Cursor.visible = false;
                    yield return null;
                }

                if (preferCompositeUi)
                {
                    bool eofCompleted = false;
                    byte[] eofPng = null;
                    int eofMaxRgb = 0;

                    IEnumerator CaptureEof()
                    {
                        Cursor.visible = false;
                        if (crosshairComp != null) { try { crosshairComp.enabled = false; } catch { } }
                        if (crosshairGo != null) { try { crosshairGo.SetActive(false); } catch { } }
                        yield return new WaitForEndOfFrame();
                        try
                        {
                            Cursor.visible = false;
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
                        Cursor.visible = false;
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
                        Cursor.visible = false;
                        saved = CaptureCameraRenderFallback(outPath, fileName);
                    }
                    catch (Exception ex)
                    {
                        LogWarning($"[Screenshots] Camera fallback failed for '{fileName}': {ex.Message}");
                    }
                }
            }
            finally
            {
                RestoreCameraMotionBlurAndDof(postFxSnap);
                try
                {
                    if (crosshairGo != null)
                    {
                        crosshairGo.SetActive(prevCrosshairActive);
                    }

                    if (crosshairComp != null)
                    {
                        crosshairComp.enabled = prevCrosshairEnabled;
                    }
                }
                catch { }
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

        private static bool TryPositionPlayerInGreatHallGrandNave(out Vector3 hallOrigin, out float hallFloorY)
        {
            hallOrigin = Vector3.zero;
            hallFloorY = 0f;
            try
            {
                Player local = Player.m_localPlayer;
                if (local == null) return false;
                Vector3 pPos = local.transform.position;

                // Ground-truth anchor: find the two spawned VikingGreatHall central stone 'hearth' Fireplaces near the player
                // (located at origin + (-2, 0, 0) and origin + (+4, 0, 0) -> midpoint is exact origin + (+1, 0, 0)!).
                List<Vector3> hearths = new List<Vector3>(4);
                Fireplace[] fires = UnityEngine.Object.FindObjectsByType<Fireplace>(FindObjectsSortMode.None);
                for (int i = 0; i < fires.Length; i++)
                {
                    if (fires[i] == null || fires[i].gameObject == null) continue;
                    if (fires[i].gameObject.name.IndexOf("hearth", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    if (Vector3.Distance(fires[i].transform.position, pPos) <= 36f)
                    {
                        hearths.Add(fires[i].transform.position);
                    }
                }

                Vector3 origin = Vector3.zero;
                if (hearths.Count >= 2)
                {
                    Vector3 sum = Vector3.zero;
                    for (int i = 0; i < hearths.Count; i++) sum += hearths[i];
                    Vector3 mid = sum / hearths.Count;
                    origin = new Vector3(mid.x - 1.0f, mid.y, mid.z);
                }
                else if (hearths.Count == 1)
                {
                    origin = new Vector3(hearths[0].x, hearths[0].y, hearths[0].z);
                }
                else
                {
                    // Fallback: inspect SkyArenaManager.ArenaOrigin
                    Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
                    for (int i = 0; i < assemblies.Length; i++)
                    {
                        Type phState = assemblies[i].GetType("ValheimPropHunt.Core.PropHuntState", false);
                        if (phState == null) continue;
                        PropertyInfo pStateOrigin = phState.GetProperty("ArenaOrigin", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                        if (pStateOrigin?.GetValue(null) is Vector3 v1 && v1.sqrMagnitude > 1f)
                        {
                            origin = v1;
                            break;
                        }
                    }
                }

                if (origin.sqrMagnitude <= 1f)
                {
                    return false;
                }

                hallOrigin = origin;
                hallFloorY = origin.y;
                // Place hero Viking cleanly along the south-west banquet aisle (Z = -4.6m, >= 2.2m clear laterally from our elevated nave camera at Z = +1.35m)
                // so the local Viking's cape NEVER blocks the central stone hearth!
                Vector3 target = new Vector3(origin.x - 5.2f, origin.y + 0.15f, origin.z - 4.6f);
                local.transform.position = target;
                local.transform.rotation = Quaternion.Euler(0f, 55f, 0f);
                if (local.m_body != null)
                {
                    local.m_body.position = target;
                    local.m_body.linearVelocity = Vector3.zero;
                }
                Physics.SyncTransforms();
                LogInfo($"[Screenshots] Positioned player in VikingGreatHall grand nave at {target} (origin={origin}, hearths={hearths.Count}).");
                return true;
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryPositionPlayerInGreatHallGrandNave warning: {ex.Message}");
            }

            return false;
        }

        private static void EnsureHeroFedAndHealthy(Player player)
        {
            if (player == null || ObjectDB.instance == null)
            {
                return;
            }

            try
            {
                if (player.m_foods == null)
                {
                    return;
                }

                // Populate 3 authentic Valheim Viking foods so HUD NEVER shows an unfed 25 HP starter bar!
                string[] primaryFoods = { "SerpentStew", "LoxPie", "TurnipStew" };
                string[] fallbackFoods = { "Sausages", "CookedMeat", "Honey", "QueensJam" };
                int maxSlots = Math.Max(1, Player.m_maxFoods);
                player.m_foods.Clear();

                List<string> candidates = new List<string>(primaryFoods.Length + fallbackFoods.Length);
                candidates.AddRange(primaryFoods);
                candidates.AddRange(fallbackFoods);

                for (int i = 0; i < candidates.Count && player.m_foods.Count < maxSlots; i++)
                {
                    string foodPrefabName = candidates[i];
                    GameObject prefab = ObjectDB.instance.GetItemPrefab(foodPrefabName);
                    if (prefab == null) continue;
                    ItemDrop itemDrop = prefab.GetComponent<ItemDrop>();
                    if (itemDrop == null || itemDrop.m_itemData == null) continue;

                    ItemDrop.ItemData cloned = itemDrop.m_itemData.Clone();
                    if (cloned == null) continue;
                    cloned.m_dropPrefab = prefab;
                    ItemDrop.ItemData.SharedData shared = cloned.m_shared;
                    if (shared == null) continue;

                    // Pre-register material so Valheim never queues unlock toasts for foods
                    if (!string.IsNullOrEmpty(shared.m_name) && player.m_knownMaterial != null)
                    {
                        player.m_knownMaterial.Add(shared.m_name);
                    }

                    float foodTime = shared.m_foodBurnTime > 0f ? shared.m_foodBurnTime : 1500f;
                    float foodHp = shared.m_food > 0f ? shared.m_food : 55f;
                    float foodStamina = shared.m_foodStamina > 0f ? shared.m_foodStamina : 45f;
                    float foodEitr = shared.m_foodEitr > 0f ? shared.m_foodEitr : 0f;

                    player.m_foods.Add(new Player.Food
                    {
                        m_name = !string.IsNullOrEmpty(shared.m_name) ? shared.m_name : foodPrefabName,
                        m_item = cloned,
                        m_time = foodTime,
                        m_health = foodHp,
                        m_stamina = foodStamina,
                        m_eitr = foodEitr
                    });
                }

                player.GetTotalFoodValue(out float totalHp, out float totalStamina, out float _);
                float targetHp = Mathf.Max(totalHp, 175f);
                float targetStamina = Mathf.Max(totalStamina, 125f);
                player.SetMaxHealth(targetHp, false);
                player.Heal(targetHp, false);
                player.SetMaxStamina(targetStamina, false);
                player.AddStamina(targetStamina);
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] EnsureHeroFedAndHealthy warning: {ex.Message}");
            }
        }

        private static void DisableAllCampfiresNear(Vector3 center, float radius, GameObject keep)
        {
            try
            {
                float rSq = radius * radius;
                Fireplace[] fires = UnityEngine.Object.FindObjectsByType<Fireplace>(FindObjectsSortMode.None);
                for (int i = 0; i < fires.Length; i++)
                {
                    if (fires[i] == null || fires[i].gameObject == null) continue;
                    if (keep != null && (fires[i].gameObject == keep || fires[i].transform.IsChildOf(keep.transform))) continue;
                    if ((fires[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        fires[i].gameObject.SetActive(false);
                    }
                }

                // Also catch zero-ZDO visual campfire clones (e.g. GatherTotem_Campfire / GatherTotem_FirePit) that stripped Fireplace!
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < transforms.Length; i++)
                {
                    Transform tf = transforms[i];
                    if (tf == null || tf.gameObject == null) continue;
                    if (keep != null && (tf.gameObject == keep || tf.IsChildOf(keep.transform))) continue;
                    if ((tf.position - center).sqrMagnitude > rSq) continue;
                    string n = tf.name;
                    if (n.IndexOf("GatherTotem_Campfire", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("GatherTotem_FirePit", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("fire_pit", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        tf.gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static Vector3 ResolveClearElevatedMeadowsCamera(Vector3 focusTarget, float preferredYawDeg, float radius, float baseHeight)
        {
            Vector3 lookPoint = focusTarget + Vector3.up * 1.15f;
            float[] yawOffsets = { 0f, 28f, -28f, 60f, -60f, 105f, -105f, 155f, 180f };
            Vector3 bestPos = focusTarget + Quaternion.Euler(0f, preferredYawDeg, 0f) * new Vector3(0f, baseHeight, radius);
            float bestScore = float.NegativeInfinity;

            for (int i = 0; i < yawOffsets.Length; i++)
            {
                float yaw = preferredYawDeg + yawOffsets[i];
                float rad = yaw * Mathf.Deg2Rad;
                Vector3 horiz = new Vector3(Mathf.Sin(rad) * radius, 0f, Mathf.Cos(rad) * radius);
                Vector3 candXZ = focusTarget + horiz;
                float camGroundY = ResolveGroundNear(candXZ).y;
                float midGroundY = ResolveGroundNear(focusTarget + horiz * 0.5f).y;
                float candY = Mathf.Max(focusTarget.y + baseHeight, camGroundY + 2.75f, midGroundY + 2.10f);
                Vector3 candPos = new Vector3(candXZ.x, candY, candXZ.z);

                Vector3 ray = candPos - lookPoint;
                float dist = ray.magnitude;
                if (dist < 1f) continue;

                bool blocked = false;
                float minHitDist = dist;
                RaycastHit[] hits = Physics.SphereCastAll(lookPoint, 0.45f, ray / dist, dist, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
                for (int h = 0; h < hits.Length; h++)
                {
                    Collider col = hits[h].collider;
                    if (col == null || col.isTrigger) continue;
                    if (col.GetComponentInParent<Player>() != null) continue;
                    if (hits[h].distance < 1.0f) continue;
                    if (hits[h].distance < dist - 0.35f)
                    {
                        blocked = true;
                        if (hits[h].distance < minHitDist) minHitDist = hits[h].distance;
                    }
                }

                // Prefer unobstructed open-air Meadows vantage close to preferredYawDeg
                float score = (blocked ? -50f : 50f) + minHitDist * 2f - Mathf.Abs(yawOffsets[i]) * 0.08f;
                if (score > bestScore)
                {
                    bestScore = score;
                    bestPos = candPos;
                    if (!blocked && i == 0)
                    {
                        return candPos;
                    }
                }
            }

            return bestPos;
        }

        private static void StagePropHuntMeadowsCampVignette(Vector3 center, Vector3 fwd, Vector3 right)
        {
            try
            {
                Quaternion facingCam = Quaternion.LookRotation(-fwd, Vector3.up);
                Quaternion sideRight = Quaternion.LookRotation(-right, Vector3.up);
                Quaternion angledLeft = Quaternion.LookRotation((-fwd + right * 0.45f).normalized, Vector3.up);

                // Rustic wooden hut backdrop (back-left mid-ground) so OpenWorldMeadows unmistakably reads as a Meadows village camp
                Vector3 hutBase = ResolveGroundNear(center + fwd * 7.6f - right * 3.2f);
                SpawnStagePrefab("wood_floor", hutBase, angledLeft);
                SpawnStagePrefab("wood_floor", hutBase + (angledLeft * Vector3.right) * 2.0f, angledLeft);
                SpawnStagePrefab("wood_wall", hutBase + (angledLeft * Vector3.forward) * 1.0f, angledLeft);
                SpawnStagePrefab("wood_wall", hutBase + (angledLeft * Vector3.forward) * 1.0f + (angledLeft * Vector3.right) * 2.0f, angledLeft);
                SpawnStagePrefab("wood_wall_half", hutBase + (angledLeft * Vector3.left) * 1.0f, angledLeft * Quaternion.Euler(0f, 90f, 0f));
                SpawnStagePrefab("wood_roof", hutBase + Vector3.up * 2.05f + (angledLeft * Vector3.forward) * 0.2f, angledLeft);
                SpawnStagePrefab("wood_roof", hutBase + Vector3.up * 2.05f + (angledLeft * Vector3.forward) * 0.2f + (angledLeft * Vector3.right) * 2.0f, angledLeft);

                // Recognizable rustic camp props: wooden fence segments, barrels, wood stack, bench & companion beehive stand!
                SpawnStagePrefab("wood_fence", ResolveGroundNear(center + fwd * 4.4f - right * 3.6f), facingCam * Quaternion.Euler(0f, 18f, 0f));
                SpawnStagePrefab("wood_fence", ResolveGroundNear(center + fwd * 5.0f - right * 1.2f), facingCam * Quaternion.Euler(0f, 8f, 0f));
                SpawnStagePrefab("wood_fence", ResolveGroundNear(center + fwd * 5.2f + right * 4.2f), facingCam * Quaternion.Euler(0f, -15f, 0f));
                SpawnStagePrefab("piece_beehive", ResolveGroundNear(center + fwd * 3.5f - right * 2.8f), facingCam * Quaternion.Euler(0f, 22f, 0f));
                SpawnStagePrefab("piece_beehive", ResolveGroundNear(center + fwd * 4.0f + right * 3.4f), facingCam * Quaternion.Euler(0f, -28f, 0f));
                SpawnStagePrefab("piece_chest_barrel", ResolveGroundNear(center + fwd * 3.8f - right * 1.7f), facingCam);
                SpawnStagePrefab("piece_chest_barrel", ResolveGroundNear(center + fwd * 4.5f + right * 0.6f), facingCam);
                SpawnStagePrefab("wood_stack", ResolveGroundNear(center + fwd * 3.4f + right * 4.4f), sideRight);
                SpawnStagePrefab("wood_bench", ResolveGroundNear(center + fwd * 2.8f - right * 3.8f), facingCam * Quaternion.Euler(0f, 35f, 0f));
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] StagePropHuntMeadowsCampVignette warning: {ex.Message}");
            }
        }

        private static void TryPositionPropHuntSeekerBotInMidground(Vector3 seekerPos, Vector3 lookTarget)
        {
            try
            {
                Type botCtrl = FindLoadedType("ValheimPropHunt.Match.PropHuntBotController");
                if (botCtrl == null) return;

                Vector3 lookDir = lookTarget - seekerPos;
                lookDir.y = 0f;
                float yawDeg = lookDir.sqrMagnitude > 0.001f
                    ? Mathf.Atan2(lookDir.x, lookDir.z) * Mathf.Rad2Deg
                    : 0f;

                FieldInfo fServerBots = botCtrl.GetField("ServerBots", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                FieldInfo fClientVisuals = botCtrl.GetField("ClientVisuals", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);

                IList serverBots = fServerBots?.GetValue(null) as IList;
                if (serverBots == null || serverBots.Count == 0)
                {
                    // PracticeHider is non-competitive so SpawnBotsServer was skipped; explicitly spawn 1 real AI Seeker Bot!
                    MethodInfo spawnBotsMi = botCtrl.GetMethod("SpawnBotsServer", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (spawnBotsMi != null)
                    {
                        spawnBotsMi.Invoke(null, new object[] { 1, seekerPos, lookTarget, 24f, true });
                        serverBots = fServerBots?.GetValue(null) as IList;
                    }
                }

                int firstBotId = -1;
                if (serverBots != null && serverBots.Count > 0)
                {
                    object firstBot = serverBots[0];
                    if (firstBot != null)
                    {
                        Type bt = firstBot.GetType();
                        bt.GetField("Position", BindingFlags.Public | BindingFlags.Instance)?.SetValue(firstBot, seekerPos);
                        bt.GetField("Yaw", BindingFlags.Public | BindingFlags.Instance)?.SetValue(firstBot, yawDeg);
                        bt.GetField("TargetWaypoint", BindingFlags.Public | BindingFlags.Instance)?.SetValue(firstBot, seekerPos + (lookDir.sqrMagnitude > 0.01f ? lookDir.normalized * 2.0f : Vector3.forward * 2.0f));
                        object idObj = bt.GetField("BotId", BindingFlags.Public | BindingFlags.Instance)?.GetValue(firstBot);
                        if (idObj is int id) firstBotId = id;
                    }
                }

                IDictionary clientVisuals = fClientVisuals?.GetValue(null) as IDictionary;
                if ((clientVisuals == null || clientVisuals.Count == 0) && serverBots != null && serverBots.Count > 0)
                {
                    // Sync newly spawned server Seeker Bot into ClientVisuals so its real armored Viking clone renders immediately!
                    MethodInfo writePkgMi = botCtrl.GetMethod("WriteBotSyncPackage", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    MethodInfo applyPkgMi = botCtrl.GetMethod("ApplyClientBotSync", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (writePkgMi != null && applyPkgMi != null)
                    {
                        ZPackage pkg = new ZPackage();
                        writePkgMi.Invoke(null, new object[] { pkg });
                        pkg.SetPos(0);
                        applyPkgMi.Invoke(null, new object[] { pkg });
                        clientVisuals = fClientVisuals?.GetValue(null) as IDictionary;
                    }
                }

                if (clientVisuals != null && clientVisuals.Count > 0)
                {
                    object chosenVisual = (firstBotId >= 0 && clientVisuals.Contains(firstBotId)) ? clientVisuals[firstBotId] : null;
                    if (chosenVisual == null)
                    {
                        foreach (DictionaryEntry de in clientVisuals)
                        {
                            chosenVisual = de.Value;
                            break;
                        }
                    }

                    if (chosenVisual != null)
                    {
                        Type vt = chosenVisual.GetType();
                        vt.GetField("TargetPos", BindingFlags.Public | BindingFlags.Instance)?.SetValue(chosenVisual, seekerPos);
                        vt.GetField("TargetYaw", BindingFlags.Public | BindingFlags.Instance)?.SetValue(chosenVisual, yawDeg);
                        if (vt.GetField("Root", BindingFlags.Public | BindingFlags.Instance)?.GetValue(chosenVisual) is GameObject rootGo && rootGo != null)
                        {
                            rootGo.SetActive(true);
                            rootGo.transform.position = seekerPos;
                            rootGo.transform.rotation = Quaternion.Euler(0f, yawDeg, 0f);
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryPositionPropHuntSeekerBotInMidground warning: {ex.Message}");
            }
        }

        private static void SpreadOverlappingGuessWhoNpcs(Vector3 hallOrigin, float hallFloorY, float minSeparationMeters = 1.65f)
        {
            try
            {
                Type gwCtrl = FindLoadedType("ValheimPropHunt.Match.GuessWhoNpcController");
                if (gwCtrl == null) return;

                FieldInfo fClientNpcs = gwCtrl.GetField("ClientNpcs", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                FieldInfo fServerSim = gwCtrl.GetField("ServerSim", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                MethodInfo pushOutMi = gwCtrl.GetMethod("PushOutOfGreatHallBlockedFootprint", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);

                IDictionary clientNpcs = fClientNpcs?.GetValue(null) as IDictionary;
                if (clientNpcs == null || clientNpcs.Count == 0) return;

                var entries = new List<(byte Id, object Visual, GameObject Root, Vector3 Pos)>(clientNpcs.Count);
                foreach (DictionaryEntry de in clientNpcs)
                {
                    if (de.Value == null) continue;
                    Type vt = de.Value.GetType();
                    GameObject rootGo = vt.GetProperty("Root", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(de.Value) as GameObject;
                    if (rootGo == null) continue;
                    byte id = de.Key is byte b ? b : (byte)0;
                    entries.Add((id, de.Value, rootGo, rootGo.transform.position));
                }

                if (entries.Count < 2) return;

                Vector3 localPos = Player.m_localPlayer != null ? Player.m_localPlayer.transform.position : new Vector3(9999f, 0f, 9999f);
                float minSepSq = minSeparationMeters * minSeparationMeters;

                // Iterative XZ relaxation so ZERO GuessWho Vikings clip within 1.65m of each other (or the local hero!)
                for (int pass = 0; pass < 5; pass++)
                {
                    bool movedAny = false;
                    for (int i = 0; i < entries.Count; i++)
                    {
                        Vector3 pi = entries[i].Pos;

                        // Keep clear of local Viking
                        Vector3 dLocal = new Vector3(pi.x - localPos.x, 0f, pi.z - localPos.z);
                        if (dLocal.sqrMagnitude < minSepSq)
                        {
                            Vector3 dir = dLocal.sqrMagnitude > 0.0001f ? dLocal.normalized : new Vector3(1f, 0f, 0f);
                            pi.x = localPos.x + dir.x * (minSeparationMeters + 0.1f);
                            pi.z = localPos.z + dir.z * (minSeparationMeters + 0.1f);
                            movedAny = true;
                        }

                        for (int j = i + 1; j < entries.Count; j++)
                        {
                            Vector3 pj = entries[j].Pos;
                            float dx = pj.x - pi.x;
                            float dz = pj.z - pi.z;
                            float distSq = dx * dx + dz * dz;
                            if (distSq >= minSepSq) continue;

                            float dist = Mathf.Sqrt(distSq);
                            float nx = dist > 0.001f ? dx / dist : ((i % 2 == 0) ? 1f : -1f);
                            float nz = dist > 0.001f ? dz / dist : 0.35f;
                            float push = (minSeparationMeters - dist) * 0.55f + 0.05f;
                            pi.x -= nx * push;
                            pi.z -= nz * push;
                            pj.x += nx * push;
                            pj.z += nz * push;
                            entries[j] = (entries[j].Id, entries[j].Visual, entries[j].Root, pj);
                            movedAny = true;
                        }

                        // Clamp inside VikingGreatHall interior & push outside central hearth/table footprints
                        float lx = Mathf.Clamp(pi.x - hallOrigin.x, -12.6f, 12.6f);
                        float lz = Mathf.Clamp(pi.z - hallOrigin.z, -8.6f, 8.6f);
                        if (pushOutMi != null)
                        {
                            object[] args = { lx, lz, 0f, 0f };
                            try
                            {
                                pushOutMi.Invoke(null, args);
                                lx = (float)args[2];
                                lz = (float)args[3];
                            }
                            catch { }
                        }

                        pi.x = hallOrigin.x + lx;
                        pi.y = hallFloorY + 0.05f;
                        pi.z = hallOrigin.z + lz;
                        entries[i] = (entries[i].Id, entries[i].Visual, entries[i].Root, pi);
                    }

                    if (!movedAny) break;
                }

                // Apply relaxed positions to BOTH ClientNpcs visuals and ServerSim._npcs (with zero speed so 10Hz sync won't pull them back!)
                var byId = new Dictionary<byte, Vector3>(entries.Count);
                for (int i = 0; i < entries.Count; i++)
                {
                    var e = entries[i];
                    byId[e.Id] = e.Pos;
                    e.Root.transform.position = e.Pos;
                    Type vt = e.Visual.GetType();
                    vt.GetField("TargetPos", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.SetValue(e.Visual, e.Pos);
                }

                object serverSim = fServerSim?.GetValue(null);
                if (serverSim != null)
                {
                    FieldInfo fNpcs = serverSim.GetType().GetField("_npcs", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    if (fNpcs?.GetValue(serverSim) is IList simNpcs)
                    {
                        Type vec3Type = FindLoadedType("ValheimPropHunt.Match.GuessWhoVec3");
                        for (int i = 0; i < simNpcs.Count; i++)
                        {
                            object npc = simNpcs[i];
                            if (npc == null) continue;
                            Type nt = npc.GetType();
                            object idObj = nt.GetField("Id", BindingFlags.Public | BindingFlags.Instance)?.GetValue(npc);
                            if (idObj is byte nid && byId.TryGetValue(nid, out Vector3 relaxed))
                            {
                                if (vec3Type != null)
                                {
                                    object gwVec = Activator.CreateInstance(vec3Type, new object[] { relaxed.x, relaxed.y, relaxed.z });
                                    nt.GetField("Position", BindingFlags.Public | BindingFlags.Instance)?.SetValue(npc, gwVec);
                                }
                                nt.GetField("CurrentSpeed", BindingFlags.Public | BindingFlags.Instance)?.SetValue(npc, 0f);
                            }
                        }
                    }
                }

                Physics.SyncTransforms();
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] SpreadOverlappingGuessWhoNpcs warning: {ex.Message}");
            }
        }

        private static void HidePropHuntPortalsNear(Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                Transform[] all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    Transform tf = all[i];
                    if (tf == null || tf.gameObject == null) continue;
                    if ((tf.position - center).sqrMagnitude > rSq) continue;
                    string n = tf.name;
                    if (n.IndexOf("PH_BifrostPortal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("BifrostPortal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("portal_wood", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        tf.gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static void ClearForegroundActorsNearCamera(Vector3 camPos, Vector3 fallbackDest, float clearanceRadius)
        {
            try
            {
                float rSq = clearanceRadius * clearanceRadius;
                Player local = Player.m_localPlayer;
                if (local != null && (local.transform.position - camPos).sqrMagnitude < rSq)
                {
                    local.transform.position = fallbackDest;
                    if (local.m_body != null)
                    {
                        local.m_body.position = fallbackDest;
                        local.m_body.linearVelocity = Vector3.zero;
                    }
                }

                // Also keep any GuessWho villager clone well clear of the camera lens so no cape fills the frame!
                Transform[] all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    Transform tf = all[i];
                    if (tf == null || tf.parent != null) continue;
                    string n = tf.name;
                    if (n.IndexOf("GuessWho", StringComparison.OrdinalIgnoreCase) < 0 &&
                        n.IndexOf("PH_Bot", StringComparison.OrdinalIgnoreCase) < 0 &&
                        n.IndexOf("PropHunt_Bot", StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        continue;
                    }

                    if ((tf.position - camPos).sqrMagnitude < rSq)
                    {
                        tf.position = fallbackDest;
                    }
                }

                Physics.SyncTransforms();
            }
            catch { }
        }

        private static void RestoreFrozenBehaviours(List<MonoBehaviour> list)
        {
            if (list == null) return;
            for (int i = 0; i < list.Count; i++)
            {
                try
                {
                    if (list[i] != null)
                    {
                        list[i].enabled = true;
                    }
                }
                catch { }
            }
            list.Clear();
        }

        private static void TryForceTttActivePhase()
        {
            try
            {
                Type rsmType = FindLoadedType("ValheimTTT.Server.RoundStateMachine");
                if (rsmType == null) return;
                PropertyInfo pInst = rsmType.GetProperty("Instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                object fsm = pInst?.GetValue(null);
                if (fsm == null) return;

                PropertyInfo pPhase = rsmType.GetProperty("CurrentPhase", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                object phaseObj = pPhase?.GetValue(fsm);
                if (phaseObj != null && string.Equals(phaseObj.ToString(), "Active", StringComparison.OrdinalIgnoreCase))
                {
                    return;
                }

                MethodInfo forceActive = rsmType.GetMethod("ForceStartActiveForTest", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                if (forceActive != null)
                {
                    forceActive.Invoke(fsm, null);
                    LogInfo("[Screenshots] Forced ValheimTTT RoundStateMachine into Active phase via ForceStartActiveForTest().");
                }
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryForceTttActivePhase warning: {ex.Message}");
            }
        }

        private static bool TryStageFjordKeepAstrolabeCourtyard(out Vector3 focusPoint, out float preferredCamYaw, List<MonoBehaviour> frozenOut)
        {
            focusPoint = GetLocalPlayerCenter();
            preferredCamYaw = GetLocalPlayerYaw() + 28f;
            try
            {
                Transform astrolabe = null;
                Transform[] all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] != null &&
                        all[i].name.IndexOf("DetectiveAstrolabe", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        astrolabe = all[i];
                        break;
                    }
                }

                if (astrolabe == null)
                {
                    return false;
                }

                // Resolve courtyard stone floor right beside the glowing blue Detective Astrolabe
                Vector3 astroPos = astrolabe.position;
                float floorY = astroPos.y - 0.98f;
                if (Physics.Raycast(new Vector3(astroPos.x + 2.4f, astroPos.y + 3.0f, astroPos.z + 1.5f), Vector3.down, out RaycastHit floorHit, 8.0f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore))
                {
                    floorY = floorHit.point.y;
                }

                Vector3 astroFloor = new Vector3(astroPos.x, floorY, astroPos.z);

                // Position hero Traitor Viking in courtyard foreground-right of astrolabe looking across the torchlit courtyard
                Player local = Player.m_localPlayer;
                Vector3 heroPos = new Vector3(astroFloor.x + 2.85f, floorY + 0.08f, astroFloor.z + 1.65f);
                if (local != null)
                {
                    local.transform.position = heroPos;
                    Vector3 toAstro = astroFloor - heroPos;
                    toAstro.y = 0f;
                    if (toAstro.sqrMagnitude > 0.01f)
                    {
                        local.transform.rotation = Quaternion.LookRotation(toAstro.normalized, Vector3.up);
                    }
                    if (local.m_body != null)
                    {
                        local.m_body.position = heroPos;
                        local.m_body.linearVelocity = Vector3.zero;
                        local.m_body.angularVelocity = Vector3.zero;
                    }
                }

                // Position 3 armored Viking bots cleanly across the torchlit FjordKeep courtyard near the glowing blue astrolabe!
                Vector3[] botSlots =
                {
                    new Vector3(astroFloor.x - 2.35f, floorY + 0.08f, astroFloor.z + 2.95f),
                    new Vector3(astroFloor.x + 1.45f, floorY + 0.08f, astroFloor.z + 4.85f),
                    new Vector3(astroFloor.x + 4.95f, floorY + 0.08f, astroFloor.z + 3.35f)
                };
                string[] helmets = { "HelmetIron", "HelmetBronze", "HelmetPadded" };
                MonoBehaviour[] monos = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                int slotIdx = 0;
                for (int i = 0; i < monos.Length; i++)
                {
                    if (monos[i] == null || monos[i].gameObject == null) continue;
                    if (monos[i].GetType().Name.IndexOf("TttBotAvatar", StringComparison.OrdinalIgnoreCase) < 0) continue;

                    if (slotIdx < botSlots.Length)
                    {
                        Vector3 dst = botSlots[slotIdx];
                        if (Physics.Raycast(new Vector3(dst.x, floorY + 3.0f, dst.z), Vector3.down, out RaycastHit bHit, 6.0f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore))
                        {
                            dst.y = bHit.point.y + 0.05f;
                        }

                        Vector3 look = astroFloor - dst;
                        look.y = 0f;
                        float yawDeg = look.sqrMagnitude > 0.01f ? Mathf.Atan2(look.x, look.z) * Mathf.Rad2Deg : 0f;
                        monos[i].transform.position = dst;
                        monos[i].transform.rotation = Quaternion.Euler(0f, yawDeg, 0f);

                        MethodInfo syncMi = monos[i].GetType().GetMethod("SyncTransform", BindingFlags.Public | BindingFlags.Instance);
                        if (syncMi != null)
                        {
                            try { syncMi.Invoke(monos[i], new object[] { dst.x, dst.y, dst.z, yawDeg, false, false, (byte)0, (byte)0, false, (byte)0 }); } catch { }
                        }

                        Animator botAnim = monos[i].GetComponentInChildren<Animator>(true);
                        if (botAnim != null && botAnim.isActiveAndEnabled)
                        {
                            try
                            {
                                botAnim.SetFloat("forward_speed", 0f);
                                botAnim.SetFloat("sideway_speed", 0f);
                                botAnim.SetFloat("turn_speed", 0f);
                                botAnim.SetBool("onGround", true);
                                botAnim.Play("Movement", 0, 0f);
                                botAnim.Update(0f);
                            }
                            catch { }
                        }

                        VisEquipment ve = monos[i].GetComponentInChildren<VisEquipment>(true);
                        if (ve != null)
                        {
                            try
                            {
                                ve.m_isPlayer = true;
                                ve.SetHelmetItem(StringExtensionMethods.GetStableHashCode(helmets[slotIdx % helmets.Length]));
                                ve.SetShoulderItem(StringExtensionMethods.GetStableHashCode("CapeLox"), 0, 1);
                                ve.SetLeftItem(StringExtensionMethods.GetStableHashCode("ShieldBanded"), 0, 1);
                                ve.SetRightItem(StringExtensionMethods.GetStableHashCode("AxeIron"), 1);
                                ve.UpdateVisuals();
                            }
                            catch { }
                        }

                        if (frozenOut != null && monos[i].enabled)
                        {
                            monos[i].enabled = false;
                            frozenOut.Add(monos[i]);
                        }
                    }
                    slotIdx++;
                }

                Physics.SyncTransforms();
                focusPoint = Vector3.Lerp(astroFloor, heroPos, 0.35f) + new Vector3(0f, 0f, 1.25f);
                // Look from south-east courtyard toward the glowing blue astrolabe, torches, Viking bots, and stone keep arches!
                preferredCamYaw = 152f;
                LogInfo($"[Screenshots] Staged FjordKeep courtyard around '{astrolabe.name}'@{astroPos} with {Math.Min(slotIdx, botSlots.Length)} courtyard Viking bots.");
                return true;
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryStageFjordKeepAstrolabeCourtyard warning: {ex.Message}");
                return false;
            }
        }

        private static void EnsureDrakkarForegroundClearAndEscortVisible(Vector3 drakkarCenter, Vector3 camPos, Vector3 escortTarget, float drakkarYaw)
        {
            try
            {
                Ship[] ships = UnityEngine.Object.FindObjectsByType<Ship>(FindObjectsSortMode.None);
                Ship heroShip = null;
                float bestHeroDist = 18f;
                for (int i = 0; i < ships.Length; i++)
                {
                    if (ships[i] == null) continue;
                    float d = Vector3.Distance(ships[i].transform.position, drakkarCenter);
                    if (d < bestHeroDist)
                    {
                        bestHeroDist = d;
                        heroShip = ships[i];
                    }
                }

                bool hasMidgroundEscort = false;
                for (int i = 0; i < ships.Length; i++)
                {
                    Ship s = ships[i];
                    if (s == null || s == heroShip) continue;
                    float distToCam = Vector3.Distance(s.transform.position, camPos);
                    float distToHero = Vector3.Distance(s.transform.position, drakkarCenter);

                    // Move any ship within 22m of the camera lens (prow/timber spar sticking into bottom-left or mast rigging in top-right!) into the clean mid-distance escort lane!
                    if (distToCam < 22f)
                    {
                        s.transform.position = escortTarget;
                        s.transform.rotation = Quaternion.Euler(0f, drakkarYaw + 12f, 0f);
                        Rigidbody rb = s.GetComponent<Rigidbody>();
                        if (rb != null)
                        {
                            rb.position = escortTarget;
                            rb.linearVelocity = Vector3.zero;
                            rb.angularVelocity = Vector3.zero;
                        }
                        hasMidgroundEscort = true;
                    }
                    else if (distToHero >= 20f && distToHero <= 75f)
                    {
                        hasMidgroundEscort = true;
                    }
                }

                if (!hasMidgroundEscort)
                {
                    DisableBouldersNear(escortTarget, 14f);
                    SpawnStagePrefab("VikingShip", escortTarget, Quaternion.Euler(0f, drakkarYaw + 16f, 0f));
                }

                Physics.SyncTransforms();
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] EnsureDrakkarForegroundClearAndEscortVisible warning: {ex.Message}");
            }
        }

        private static bool TryResolveDeathrunLokiPedestalShot(out Vector3 camPos, out Vector3 lookTarget)
        {
            camPos = Vector3.zero;
            lookTarget = Vector3.zero;
            try
            {
                Vector3 playerPos = GetLocalPlayerCenter();
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                Transform commandBest = null;
                Transform fallbackBest = null;
                float bestDist = 45f;
                for (int i = 0; i < transforms.Length; i++)
                {
                    if (transforms[i] == null) continue;
                    string n = transforms[i].name;
                    if (n.IndexOf("Light", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                    if (n.IndexOf("LokiPedestal_Command", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        commandBest = transforms[i];
                        break;
                    }
                    if (n.IndexOf("LokiPedestal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("loki_pedestal", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        float d = Vector3.Distance(transforms[i].position, playerPos);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            fallbackBest = transforms[i];
                        }
                    }
                }

                Transform best = commandBest ?? fallbackBest;
                if (best == null)
                {
                    return false;
                }

                // Place armored Viking cleanly on the open center of Loki's viaduct catwalk (X = best.x - 2.50m, stepped 0.55m LEFT from R7)
                // ahead of the pedestal (+3.15m Z) for crisp breathing room from Deathrun_LokiPedestal_Command and the right stone parapet!
                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Vector3 standPos = new Vector3(best.position.x - 2.50f, best.position.y + 0.15f, best.position.z + 3.15f);
                    Quaternion standRot = Quaternion.Euler(0f, 14f, 0f);
                    try { local.TeleportTo(standPos, standRot, false); } catch { }
                    local.transform.position = standPos;
                    local.transform.rotation = standRot;
                    if (local.m_body != null)
                    {
                        local.m_body.position = standPos;
                        local.m_body.linearVelocity = Vector3.zero;
                        local.m_body.angularVelocity = Vector3.zero;
                    }
                    Physics.SyncTransforms();
                    LogInfo($"[Screenshots] Positioned Loki LEFT of BifrostRun viaduct: pedestal='{best.name}'@{best.position}, viking={standPos}.");
                }

                // Classic elevated 3/4 catwalk angle: moved 1.55m LEFT (-X) & 1.05m HIGHER (+Y) vs R6 (-1.66, +2.30, -2.70),
                // giving full uncropped stepped plinth + horned emblem + green runes + lever on RIGHT foreground and stone castle keep downrange!
                camPos = best.position + new Vector3(-3.21f, 3.35f, -3.25f);
                lookTarget = best.position + new Vector3(-1.20f, 1.85f, 2.60f);
                return true;
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryResolveDeathrunLokiPedestalShot warning: {ex.Message}");
                return false;
            }
        }

        private static void StageSiegeCourtyardActorsCleanly(Vector3 pyrePos, Vector3 camPos, bool freezeBotsForCapture, List<MonoBehaviour> frozenOut)
        {
            try
            {
                Vector3 camFwd = pyrePos - camPos;
                camFwd.y = 0f;
                if (camFwd.sqrMagnitude < 0.001f) camFwd = Vector3.forward;
                camFwd.Normalize();
                Vector3 camRight = Vector3.Cross(Vector3.up, camFwd).normalized;
                float camToPyreDist = Vector3.Distance(new Vector3(camPos.x, 0f, camPos.z), new Vector3(pyrePos.x, 0f, pyrePos.z));

                Vector3 SnapToCourtyardFloor(Vector3 raw)
                {
                    if (Physics.Raycast(new Vector3(raw.x, pyrePos.y + 4.0f, raw.z), Vector3.down, out RaycastHit hit, 10.0f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore))
                    {
                        return new Vector3(raw.x, hit.point.y + 0.06f, raw.z);
                    }
                    return ResolveGroundNear(raw);
                }

                // Position local Viking defender cleanly beside the hero War Pyre looking down the Draugr siege lane
                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Vector3 heroSpot = SnapToCourtyardFloor(pyrePos - camRight * 2.45f - camFwd * 0.95f);
                    local.transform.position = heroSpot;
                    local.transform.rotation = Quaternion.LookRotation((camFwd + camRight * 0.18f).normalized, Vector3.up);
                    if (local.m_body != null)
                    {
                        local.m_body.position = heroSpot;
                        local.m_body.linearVelocity = Vector3.zero;
                    }
                }

                // Relocate any photobombing DeathrunBotAvatar near the bottom-center camera edge into clean flanking defender stances!
                Vector3[] defenderSlots =
                {
                    pyrePos + camRight * 3.05f + camFwd * 0.65f,
                    pyrePos - camRight * 3.75f + camFwd * 2.15f,
                    pyrePos + camRight * 2.25f + camFwd * 3.25f,
                    pyrePos - camRight * 1.45f + camFwd * 3.85f
                };

                MonoBehaviour[] monos = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                int slotIdx = 0;
                for (int i = 0; i < monos.Length; i++)
                {
                    if (monos[i] == null || monos[i].gameObject == null) continue;
                    if (!string.Equals(monos[i].GetType().Name, "DeathrunBotAvatar", StringComparison.Ordinal)) continue;

                    Vector3 cur = monos[i].transform.position;
                    float distFromCam = Vector3.Distance(new Vector3(cur.x, 0f, cur.z), new Vector3(camPos.x, 0f, camPos.z));
                    float alongCam = Vector3.Dot(new Vector3(cur.x - camPos.x, 0f, cur.z - camPos.z), camFwd);

                    // Any bot near camera edge or in front of the pyre gets moved cleanly to flanking defender lane
                    if (distFromCam < 7.2f || alongCam < camToPyreDist - 1.6f)
                    {
                        Vector3 dst = SnapToCourtyardFloor(defenderSlots[slotIdx % defenderSlots.Length]);
                        slotIdx++;
                        monos[i].transform.position = dst;
                        monos[i].transform.rotation = Quaternion.LookRotation(camFwd, Vector3.up);
                        PropertyInfo pState = monos[i].GetType().GetProperty("State", BindingFlags.Public | BindingFlags.Instance);
                        object st = pState?.GetValue(monos[i]);
                        if (st != null)
                        {
                            st.GetType().GetField("Position", BindingFlags.Public | BindingFlags.Instance)?.SetValue(st, dst);
                            st.GetType().GetField("Velocity", BindingFlags.Public | BindingFlags.Instance)?.SetValue(st, Vector3.zero);
                        }
                    }

                    if (freezeBotsForCapture && frozenOut != null && monos[i].enabled)
                    {
                        monos[i].enabled = false;
                        frozenOut.Add(monos[i]);
                    }
                }

                // Also clear any Draugr/monster standing right at the camera edge into the siege approach lane downrange!
                Character[] chars = UnityEngine.Object.FindObjectsByType<Character>(FindObjectsSortMode.None);
                int draugrRelocated = 0;
                for (int i = 0; i < chars.Length; i++)
                {
                    if (chars[i] == null || chars[i].IsPlayer()) continue;
                    Vector3 cp = chars[i].transform.position;
                    float distFromCam = Vector3.Distance(new Vector3(cp.x, 0f, cp.z), new Vector3(camPos.x, 0f, camPos.z));
                    if (distFromCam < 6.8f)
                    {
                        Vector3 laneSpot = SnapToCourtyardFloor(pyrePos + camFwd * (8.5f + draugrRelocated * 1.6f) + camRight * ((draugrRelocated % 2 == 0 ? 1f : -1f) * 2.1f));
                        chars[i].transform.position = laneSpot;
                        if (chars[i].m_body != null)
                        {
                            chars[i].m_body.position = laneSpot;
                            chars[i].m_body.linearVelocity = Vector3.zero;
                        }
                        draugrRelocated++;
                    }
                }

                Physics.SyncTransforms();
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] StageSiegeCourtyardActorsCleanly warning: {ex.Message}");
            }
        }

        private static void DisableOtherFireplacesExcept(GameObject keep, Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                Fireplace[] fires = UnityEngine.Object.FindObjectsByType<Fireplace>(FindObjectsSortMode.None);
                for (int i = 0; i < fires.Length; i++)
                {
                    if (fires[i] == null || fires[i].gameObject == null) continue;
                    if (keep != null && (fires[i].gameObject == keep || fires[i].transform.IsChildOf(keep.transform))) continue;
                    if ((fires[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        fires[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static Vector3 TryFindGatherTotemPosition(Vector3 fallback)
        {
            try
            {
                Transform[] all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] != null &&
                        (all[i].name.IndexOf("GatherTotem", StringComparison.OrdinalIgnoreCase) >= 0 ||
                         all[i].name.IndexOf("MidgardTotem", StringComparison.OrdinalIgnoreCase) >= 0))
                    {
                        return all[i].position;
                    }
                }
            }
            catch { }

            return fallback;
        }

        private static void DisableExistingFireplacesNear(Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                Fireplace[] fires = UnityEngine.Object.FindObjectsByType<Fireplace>(FindObjectsSortMode.None);
                for (int i = 0; i < fires.Length; i++)
                {
                    if (fires[i] != null && (fires[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        fires[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static void ClearClutterSystemSafe()
        {
            try
            {
                if (ClutterSystem.instance != null)
                {
                    ClutterSystem.instance.ClearAll();
                }
            }
            catch { }
        }

        private static void TrySeatLocalPlayerOnNearestShip(bool isLongship)
        {
            try
            {
                Player local = Player.m_localPlayer;
                if (local == null) return;
                Ship[] ships = UnityEngine.Object.FindObjectsByType<Ship>(FindObjectsSortMode.None);
                Ship best = null;
                float bestDist = 40f;
                for (int i = 0; i < ships.Length; i++)
                {
                    if (ships[i] == null) continue;
                    string sn = ships[i].name ?? string.Empty;
                    bool matchesType = isLongship
                        ? sn.IndexOf("VikingShip", StringComparison.OrdinalIgnoreCase) >= 0
                        : sn.IndexOf("Raft", StringComparison.OrdinalIgnoreCase) >= 0;
                    float d = Vector3.Distance(ships[i].transform.position, local.transform.position) + (matchesType ? 0f : 15f);
                    if (d < bestDist)
                    {
                        bestDist = d;
                        best = ships[i];
                    }
                }

                if (best != null)
                {
                    Vector3 deckOffset = isLongship ? new Vector3(0f, 1.45f, -5.2f) : new Vector3(0f, 0.92f, -0.75f);
                    Vector3 worldDeck = best.transform.TransformPoint(deckOffset);
                    local.transform.position = worldDeck;
                    local.transform.rotation = best.transform.rotation;
                    if (local.m_body != null)
                    {
                        local.m_body.position = worldDeck;
                        local.m_body.linearVelocity = Vector3.zero;
                    }
                    Physics.SyncTransforms();
                }
            }
            catch { }
        }

        private static void HideAmbientSerpents(Vector3 center, float radius)
        {
            try
            {
                Vector3 banishOffset = new Vector3(95f, -18f, 95f);

                // 1. Deactivate & move away any real Character Serpents (e.g. Serpent(Clone))
                Character[] chars = UnityEngine.Object.FindObjectsByType<Character>(FindObjectsSortMode.None);
                for (int i = 0; i < chars.Length; i++)
                {
                    if (chars[i] == null || chars[i].IsPlayer()) continue;
                    if (chars[i].name.IndexOf("Serpent", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    if (Vector3.Distance(chars[i].transform.position, center) <= radius)
                    {
                        chars[i].transform.position = center + banishOffset;
                        chars[i].gameObject.SetActive(false);
                    }
                }

                // 2. Deactivate & move away zero-ZDO ValheimFlood_VisualSerpent_* clones (which have Character stripped!)
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < transforms.Length; i++)
                {
                    Transform tf = transforms[i];
                    if (tf == null || tf.gameObject == null) continue;
                    string n = tf.name;
                    if (n.IndexOf("ValheimFlood_VisualSerpent", StringComparison.OrdinalIgnoreCase) < 0 &&
                        n.IndexOf("Serpent(Clone)", StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        continue;
                    }

                    if (Vector3.Distance(tf.position, center) <= radius)
                    {
                        tf.position = center + banishOffset;
                        tf.gameObject.SetActive(false);
                    }
                }

                // 3. Directly clear/hide ValheimFlood.Arena.DynamicWaterController.VisualSerpents list so no serpent fin photobombs Shot 07/08/09!
                Type dwc = FindLoadedType("ValheimFlood.Arena.DynamicWaterController");
                if (dwc != null)
                {
                    FieldInfo fSerpents = dwc.GetField("VisualSerpents", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (fSerpents?.GetValue(null) is IList list)
                    {
                        for (int i = 0; i < list.Count; i++)
                        {
                            if (list[i] is GameObject go && go != null)
                            {
                                go.transform.position = center + banishOffset;
                                go.SetActive(false);
                            }
                        }
                    }
                }
            }
            catch { }
        }

        private static Vector3 FindOpenDeepWaterSpot(Vector3 preferred, Vector3 camFwd, Vector3 camRight, float waterY = 30.0f)
        {
            Vector3 best = new Vector3(preferred.x, waterY, preferred.z);
            try
            {
                if (ZoneSystem.instance == null) return best;
                float[] fwdOffsets = { 0f, -8f, -14f, 6f, -18f };
                float[] rightOffsets = { 0f, 6f, -6f, 12f, -10f };
                float deepestGround = 999f;
                for (int fi = 0; fi < fwdOffsets.Length; fi++)
                {
                    for (int ri = 0; ri < rightOffsets.Length; ri++)
                    {
                        Vector3 cand = preferred + camFwd * fwdOffsets[fi] + camRight * rightOffsets[ri];
                        cand.y = waterY;
                        if (ZoneSystem.instance.GetGroundHeight(cand, out float gH) && gH < deepestGround)
                        {
                            deepestGround = gH;
                            best = cand;
                            if (gH <= waterY - 4.0f) return best;
                        }
                    }
                }
            }
            catch { }

            return best;
        }

        private static void DisableBouldersNear(Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                Destructible[] dests = UnityEngine.Object.FindObjectsByType<Destructible>(FindObjectsSortMode.None);
                for (int i = 0; i < dests.Length; i++)
                {
                    if (dests[i] == null || dests[i].gameObject == null) continue;
                    if ((dests[i].transform.position - center).sqrMagnitude > rSq) continue;
                    string n = dests[i].gameObject.name;
                    if (n.IndexOf("Rock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Boulder", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Stone", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        dests[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static void DisableStrayWaterArtifacts(Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                ItemDrop[] drops = UnityEngine.Object.FindObjectsByType<ItemDrop>(FindObjectsSortMode.None);
                for (int i = 0; i < drops.Length; i++)
                {
                    if (drops[i] != null && (drops[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        drops[i].gameObject.SetActive(false);
                    }
                }

                Projectile[] projs = UnityEngine.Object.FindObjectsByType<Projectile>(FindObjectsSortMode.None);
                for (int i = 0; i < projs.Length; i++)
                {
                    if (projs[i] != null && (projs[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        projs[i].gameObject.SetActive(false);
                    }
                }

                Fish[] fishes = UnityEngine.Object.FindObjectsByType<Fish>(FindObjectsSortMode.None);
                for (int i = 0; i < fishes.Length; i++)
                {
                    if (fishes[i] != null && (fishes[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        fishes[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static void SnapSpleefFightersOntoIceFloes(Vector3 spleefCenter)
        {
            try
            {
                List<Vector3> floeTops = new List<Vector3>(32);
                Transform[] all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] == null) continue;
                    string n = all[i].name;
                    if (n.IndexOf("GlacierFloe", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("SpleefFloe", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("deathrun_glacier_floe", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        Vector3 p = all[i].position;
                        // Strictly interior floes (<= 10.5m) so ZERO fighters land on perimeter watchtower rock islets!
                        if (Vector3.Distance(new Vector3(p.x, spleefCenter.y, p.z), spleefCenter) <= 10.5f)
                        {
                            floeTops.Add(new Vector3(p.x, p.y + 0.50f, p.z));
                        }
                    }
                }

                floeTops.Sort((a, b) =>
                {
                    float da = (a - spleefCenter).sqrMagnitude;
                    float db = (b - spleefCenter).sqrMagnitude;
                    return da.CompareTo(db);
                });

                Player local = Player.m_localPlayer;
                Vector3 heroPos = floeTops.Count > 0 ? floeTops[0] : new Vector3(spleefCenter.x, spleefCenter.y + 0.55f, spleefCenter.z);
                if (local != null)
                {
                    local.transform.position = heroPos;
                    if (local.m_body != null)
                    {
                        local.m_body.position = heroPos;
                        local.m_body.linearVelocity = Vector3.zero;
                    }
                }

                // Snap every DeathrunBotAvatar cleanly onto distinct interior ice floes (never on outer rock islets or water!)
                MonoBehaviour[] monos = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                int idx = 1;
                int[] preferredOffsets = { 1, 3, 5, 7, 9, 2, 4, 6 };
                for (int i = 0; i < monos.Length; i++)
                {
                    if (monos[i] == null) continue;
                    if (!string.Equals(monos[i].GetType().Name, "DeathrunBotAvatar", StringComparison.Ordinal)) continue;
                    if (floeTops.Count <= 1) break;
                    int floeIdx = preferredOffsets[(idx - 1) % preferredOffsets.Length] % floeTops.Count;
                    if (floeIdx == 0) floeIdx = Mathf.Min(1, floeTops.Count - 1);
                    idx++;
                    Vector3 dst = floeTops[floeIdx];
                    monos[i].transform.position = dst;
                    Vector3 look = heroPos - dst;
                    look.y = 0f;
                    if (look.sqrMagnitude > 0.01f)
                    {
                        monos[i].transform.rotation = Quaternion.LookRotation(look.normalized, Vector3.up);
                    }
                    PropertyInfo pState = monos[i].GetType().GetProperty("State", BindingFlags.Public | BindingFlags.Instance);
                    object st = pState?.GetValue(monos[i]);
                    if (st != null)
                    {
                        FieldInfo fPos = st.GetType().GetField("Position", BindingFlags.Public | BindingFlags.Instance);
                        fPos?.SetValue(st, dst);
                        FieldInfo fVel = st.GetType().GetField("Velocity", BindingFlags.Public | BindingFlags.Instance);
                        fVel?.SetValue(st, Vector3.zero);
                    }
                }

                Physics.SyncTransforms();
            }
            catch { }
        }

        private static void FlushMessageHudToasts()
        {
            try
            {
                MessageHud mh = MessageHud.instance;
                if (mh == null) return;
                try { mh.HideAll(); } catch { }
                if (mh.m_msgQeue != null) mh.m_msgQeue.Clear();
                if (mh.m_messageText != null) mh.m_messageText.text = string.Empty;
                if (mh.m_messageCenterText != null) mh.m_messageCenterText.text = string.Empty;
                mh.m_msgQueueTimer = 99f;

                // Clear Valheim 1.0 unlock / biome / icon toast queues & destroy any active 'New item' popups!
                FieldInfo[] fields = typeof(MessageHud).GetFields(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                for (int i = 0; i < fields.Length; i++)
                {
                    string fn = fields[i].Name;
                    if (fn.IndexOf("unlock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        fn.IndexOf("biome", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        fn.IndexOf("Queue", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        fn.IndexOf("Qeue", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        object val = fields[i].GetValue(mh);
                        if (val != null)
                        {
                            MethodInfo clearMi = val.GetType().GetMethod("Clear", BindingFlags.Public | BindingFlags.Instance, null, Type.EmptyTypes, null);
                            if (clearMi != null)
                            {
                                try { clearMi.Invoke(val, null); } catch { }
                            }
                        }
                    }
                }

                Transform[] children = mh.GetComponentsInChildren<Transform>(true);
                for (int i = 0; i < children.Length; i++)
                {
                    if (children[i] == null || children[i] == mh.transform) continue;
                    string cn = children[i].name;
                    if (cn.IndexOf("Unlock", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        cn.IndexOf("NewItem", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        cn.IndexOf("ItemUnlock", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        children[i].gameObject.SetActive(false);
                    }
                }
            }
            catch { }
        }

        private static void ClearNearbyVegetation(Vector3 center, float radius)
        {
            try
            {
                float rSq = radius * radius;
                TreeBase[] trees = UnityEngine.Object.FindObjectsByType<TreeBase>(FindObjectsSortMode.None);
                for (int i = 0; i < trees.Length; i++)
                {
                    if (trees[i] != null && (trees[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        trees[i].gameObject.SetActive(false);
                    }
                }

                TreeLog[] logs = UnityEngine.Object.FindObjectsByType<TreeLog>(FindObjectsSortMode.None);
                for (int i = 0; i < logs.Length; i++)
                {
                    if (logs[i] != null && (logs[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        logs[i].gameObject.SetActive(false);
                    }
                }

                Pickable[] pickables = UnityEngine.Object.FindObjectsByType<Pickable>(FindObjectsSortMode.None);
                for (int i = 0; i < pickables.Length; i++)
                {
                    if (pickables[i] != null && (pickables[i].transform.position - center).sqrMagnitude <= rSq)
                    {
                        pickables[i].gameObject.SetActive(false);
                    }
                }

                Destructible[] dests = UnityEngine.Object.FindObjectsByType<Destructible>(FindObjectsSortMode.None);
                for (int i = 0; i < dests.Length; i++)
                {
                    if (dests[i] == null || dests[i].gameObject == null) continue;
                    if ((dests[i].transform.position - center).sqrMagnitude > rSq) continue;
                    string n = dests[i].gameObject.name;
                    if (n.IndexOf("Bush", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Sapling", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Stub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Shrub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Fern", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Hazel", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Berry", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Beech", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Birch", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Fir", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("Pine", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        dests[i].gameObject.SetActive(false);
                    }
                }

                // Also catch non-Destructible Valheim shrubs/saplings/bushes/stumps (e.g. Bush01, shrub_2, Beech_Sapling, Stubbe)!
                Renderer[] rends = UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None);
                for (int i = 0; i < rends.Length; i++)
                {
                    if (rends[i] == null || rends[i].gameObject == null) continue;
                    if ((rends[i].transform.position - center).sqrMagnitude > rSq) continue;
                    Transform root = rends[i].transform.root;
                    if (root == null) continue;
                    string rn = root.name;
                    if (rn.IndexOf("Bush", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Shrub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Sapling", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Fern", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Stub", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Stump", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Plant", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Sprout", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Hazel", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Raspberry", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        rn.IndexOf("Blueberry", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        root.gameObject.SetActive(false);
                    }
                }

                Physics.SyncTransforms();
            }
            catch { }
        }

        private static bool TryFrameTttBloodOathShrine(out Vector3 shrineCenter, out float cameraYaw, out float cameraDist)
        {
            shrineCenter = GetLocalPlayerCenter();
            cameraYaw = GetLocalPlayerYaw() + 35f;
            cameraDist = 5.2f;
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

                // Clear nearby Draugr and vegetation/trees so ZERO bark or bushes ever block the Blood-Oath Shrine!
                ClearNearbyVegetation(shrineCenter, 9.0f);
                MonsterAI[] monsters = UnityEngine.Object.FindObjectsByType<MonsterAI>(FindObjectsSortMode.None);
                for (int m = 0; m < monsters.Length; m++)
                {
                    if (monsters[m] != null && monsters[m].gameObject != null &&
                        Vector3.Distance(monsters[m].transform.position, shrineCenter) <= 45f)
                    {
                        monsters[m].gameObject.SetActive(false);
                    }
                }

                Vector3 front = foundRot * Vector3.forward;
                front.y = 0f;
                if (front.sqrMagnitude < 0.001f) front = Vector3.forward;
                front.Normalize();
                float frontYawDeg = Mathf.Atan2(front.x, front.z) * Mathf.Rad2Deg;

                // 16-angle SphereCast sweep from monolith crimson-rune face to guarantee 100% unobstructed sightline!
                Vector3 rayOrigin = shrineCenter + Vector3.up * 1.45f;
                int terrainLayer = LayerMask.NameToLayer("terrain");
                float bestScore = float.NegativeInfinity;
                float bestYaw = frontYawDeg;
                float bestDist = 5.2f;

                for (int a = 0; a < 16; a++)
                {
                    float offsetDeg = (a == 0) ? 0f : ((a % 2 == 1 ? 1f : -1f) * ((a + 1) / 2) * 18f);
                    float yaw = frontYawDeg + offsetDeg;
                    float rad = yaw * Mathf.Deg2Rad;
                    Vector3 dir = new Vector3(Mathf.Sin(rad), 0.10f, Mathf.Cos(rad)).normalized;
                    float clearDist = 7.4f;

                    RaycastHit[] hits = Physics.SphereCastAll(rayOrigin, 0.48f, dir, 7.4f, Physics.DefaultRaycastLayers, QueryTriggerInteraction.Ignore);
                    for (int h = 0; h < hits.Length; h++)
                    {
                        Collider col = hits[h].collider;
                        if (col == null || col.isTrigger) continue;
                        if (terrainLayer >= 0 && col.gameObject.layer == terrainLayer) continue;
                        if (col.GetComponentInParent<Player>() != null || col.GetComponentInParent<Character>() != null) continue;
                        if (hits[h].distance < 0.85f) continue; // Ignore monolith's own base
                        if (hits[h].distance < clearDist)
                        {
                            clearDist = hits[h].distance;
                        }
                    }

                    // Strongly prefer facing the crimson-rune front face (|offsetDeg| <= 45 deg) with >= 5.2m clear sightline
                    float frontBonus = Mathf.Cos(offsetDeg * Mathf.Deg2Rad) * 3.5f;
                    float score = Mathf.Min(clearDist, 6.6f) * 2.0f + frontBonus;
                    if (score > bestScore)
                    {
                        bestScore = score;
                        bestYaw = yaw;
                        bestDist = Mathf.Clamp(clearDist - 1.15f, 3.6f, 5.8f);
                    }
                }

                cameraYaw = bestYaw;
                cameraDist = bestDist;
                TryPoseTttActorsAroundShrine(shrineCenter, cameraYaw);
                LogInfo($"[Screenshots] Framed TTT Blood-Oath Shrine at {shrineCenter} (camYaw={cameraYaw:F1}, camDist={cameraDist:F2}m).");
                return true;
            }
            catch (Exception ex)
            {
                LogWarning($"[Screenshots] TryFrameTttBloodOathShrine warning: {ex.Message}");
                return false;
            }
        }

        private static void TryPoseTttActorsAroundShrine(Vector3 shrineCenter, float cameraYawDeg, bool freezeBotsForCapture = false, List<MonoBehaviour> frozenOut = null)
        {
            try
            {
                float rad = cameraYawDeg * Mathf.Deg2Rad;
                Vector3 camForward = new Vector3(Mathf.Sin(rad), 0f, Mathf.Cos(rad)).normalized; // From shrine toward camera
                Vector3 screenRight = Vector3.Cross(Vector3.up, -camForward).normalized;          // True camera screen-right vector!

                // 4 clean, well-spaced static watchful standoff stances (2 left, 2 right) with distinct screen X angles (~21.5%, ~36%, ~64.5%, ~79%) & 3.0m depth stagger -> ZERO overlapping silhouettes!
                Vector3[] slots =
                {
                    shrineCenter - screenRight * 2.65f + camForward * 1.35f, // Front-left flank (hero Viking, relaxed holstered pose)
                    shrineCenter + screenRight * 2.75f + camForward * 1.25f, // Front-right flank
                    shrineCenter - screenRight * 2.05f - camForward * 1.65f, // Back-left flank (3.06m behind/inward from front-left!)
                    shrineCenter + screenRight * 2.15f - camForward * 1.75f  // Back-right flank (3.06m behind/inward from front-right!)
                };

                Player local = Player.m_localPlayer;
                if (local != null)
                {
                    Vector3 pPos = ResolveGroundNear(slots[0]);
                    local.transform.position = pPos;
                    Vector3 heroLook = shrineCenter - pPos;
                    heroLook.y = 0f;
                    if (heroLook.sqrMagnitude > 0.01f)
                    {
                        local.transform.rotation = Quaternion.LookRotation(heroLook.normalized, Vector3.up);
                    }
                    if (local.m_body != null)
                    {
                        local.m_body.position = pPos;
                        local.m_body.linearVelocity = Vector3.zero;
                        local.m_body.angularVelocity = Vector3.zero;
                    }

                    // Sheathe shield onto back & axe at hip so front-left Viking NEVER holds his round shield flat/horizontal like a tray!
                    AutoWorldBootstrapper.HolsterHandItems(local);

                    Animator heroAnim = local.GetComponentInChildren<Animator>(true);
                    if (heroAnim != null && heroAnim.isActiveAndEnabled)
                    {
                        try
                        {
                            heroAnim.SetFloat("forward_speed", 0f);
                            heroAnim.SetFloat("sideway_speed", 0f);
                            heroAnim.SetFloat("turn_speed", 0f);
                            heroAnim.SetBool("onGround", true);
                            heroAnim.Play("Movement", 0, 0f);
                            heroAnim.Update(0f);
                        }
                        catch { }
                    }
                }

                // Pose TTT bot avatars cleanly in frozen watchful standoff stances via SyncTransform & enforce full Viking helmets + sheathed back shields + clean side-held axes!
                string[] tribunalHelmets = { "HelmetIron", "HelmetBronze", "HelmetPadded" };
                MonoBehaviour[] all = UnityEngine.Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
                int slotIdx = 1;
                for (int i = 0; i < all.Length; i++)
                {
                    if (all[i] == null || all[i].gameObject == null) continue;
                    string tn = all[i].GetType().Name;
                    if (tn.IndexOf("TttBotAvatar", StringComparison.OrdinalIgnoreCase) < 0)
                    {
                        continue;
                    }

                    Transform tf = all[i].transform;
                    Vector3 dest = slotIdx < slots.Length
                        ? ResolveGroundNear(slots[slotIdx])
                        : ResolveGroundNear(shrineCenter + camForward * 14.5f + screenRight * ((slotIdx - 3) * 2.8f));
                    Vector3 look = shrineCenter - dest;
                    look.y = 0f;
                    float yawDeg = look.sqrMagnitude > 0.01f ? Mathf.Atan2(look.x, look.z) * Mathf.Rad2Deg : 0f;

                    tf.position = dest;
                    tf.rotation = Quaternion.Euler(0f, yawDeg, 0f);
                    Rigidbody botRb = all[i].GetComponent<Rigidbody>();
                    if (botRb != null)
                    {
                        botRb.position = dest;
                        botRb.linearVelocity = Vector3.zero;
                        botRb.angularVelocity = Vector3.zero;
                    }

                    MethodInfo syncMi = all[i].GetType().GetMethod("SyncTransform", BindingFlags.Public | BindingFlags.Instance);
                    if (syncMi != null)
                    {
                        try
                        {
                            syncMi.Invoke(all[i], new object[] { dest.x, dest.y, dest.z, yawDeg, false, false, (byte)0, (byte)0, false, (byte)0 });
                        }
                        catch { }
                    }

                    // Snap static watchful idle guard stance immediately via Animator.Update(0f) (ZERO running motion-blur!)
                    Animator botAnim = all[i].GetComponentInChildren<Animator>(true);
                    if (botAnim != null && botAnim.isActiveAndEnabled)
                    {
                        try
                        {
                            botAnim.SetFloat("forward_speed", 0f);
                            botAnim.SetFloat("sideway_speed", 0f);
                            botAnim.SetFloat("turn_speed", 0f);
                            botAnim.SetBool("onGround", true);
                            botAnim.Play("Movement", 0, 0f);
                            botAnim.Update(0f);
                        }
                        catch { }
                    }

                    if (slotIdx < slots.Length)
                    {
                        VisEquipment ve = all[i].GetComponentInChildren<VisEquipment>(true);
                        if (ve != null)
                        {
                            try
                            {
                                string helmName = tribunalHelmets[(slotIdx - 1) % tribunalHelmets.Length];
                                ve.m_isPlayer = true;
                                ve.SetHelmetItem(StringExtensionMethods.GetStableHashCode(helmName));
                                ve.SetShoulderItem(StringExtensionMethods.GetStableHashCode("CapeLox"), 0, 1);
                                // Clear left hand (prevents flat/horizontal "tray" shield pose in idle!) and sling shield cleanly onto back + keep axe cleanly held at right side!
                                ve.SetLeftItem(0, 0, 1);
                                TrySetVisEquipmentLeftBackItem(ve, "ShieldBanded", 0);
                                ve.SetRightItem(StringExtensionMethods.GetStableHashCode("AxeIron"), 1);
                                ve.UpdateVisuals();
                            }
                            catch { }
                        }
                    }

                    if (freezeBotsForCapture && frozenOut != null && all[i].enabled)
                    {
                        all[i].enabled = false;
                        frozenOut.Add(all[i]);
                    }

                    slotIdx++;
                }

                Physics.SyncTransforms();
            }
            catch { }
        }

        private static void TrySetVisEquipmentLeftBackItem(VisEquipment ve, string itemName, int variant)
        {
            if (ve == null) return;
            try
            {
                MethodInfo[] methods = typeof(VisEquipment).GetMethods(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                for (int i = 0; i < methods.Length; i++)
                {
                    if (!string.Equals(methods[i].Name, "SetLeftBackItem", StringComparison.Ordinal)) continue;
                    ParameterInfo[] ps = methods[i].GetParameters();
                    if (ps.Length == 2 && ps[0].ParameterType == typeof(string) && ps[1].ParameterType == typeof(int))
                    {
                        methods[i].Invoke(ve, new object[] { itemName, variant });
                        return;
                    }
                    if (ps.Length == 2 && ps[0].ParameterType == typeof(int) && ps[1].ParameterType == typeof(int))
                    {
                        methods[i].Invoke(ve, new object[] { StringExtensionMethods.GetStableHashCode(itemName), variant });
                        return;
                    }
                }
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

        private static Vector3 TryFindSiegeAegisPyreOrPlayer()
        {
            try
            {
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                Vector3 playerPos = GetLocalPlayerCenter();
                Transform best = null;
                float bestDist = 45f;
                for (int i = 0; i < transforms.Length; i++)
                {
                    if (transforms[i] == null) continue;
                    string n = transforms[i].name;
                    if (n.IndexOf("SiegeAegisPyre", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("siege_aegis_pyre", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("HearthPyre", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        float d = Vector3.Distance(transforms[i].position, playerPos);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            best = transforms[i];
                        }
                    }
                }
                if (best != null) return best.position;
            }
            catch { }

            return GetLocalPlayerCenter();
        }

        private static Vector3 TryResolveDeathrunLokiPedestalFocus(out float bridgeYaw)
        {
            Vector3 playerPos = GetLocalPlayerCenter();
            bridgeYaw = 200f;
            try
            {
                Transform[] transforms = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None);
                Transform commandBest = null;
                Transform fallbackBest = null;
                float bestDist = 40f;
                for (int i = 0; i < transforms.Length; i++)
                {
                    if (transforms[i] == null) continue;
                    string n = transforms[i].name;
                    if (n.IndexOf("Light", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                    if (n.IndexOf("LokiPedestal_Command", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        commandBest = transforms[i];
                        break;
                    }
                    if (n.IndexOf("LokiPedestal", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        n.IndexOf("loki_pedestal", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        float d = Vector3.Distance(transforms[i].position, playerPos);
                        if (d < bestDist)
                        {
                            bestDist = d;
                            fallbackBest = transforms[i];
                        }
                    }
                }

                Transform best = commandBest ?? fallbackBest;
                if (best != null)
                {
                    // Guaranteed Z_cam < Z_pedestal < Z_viking geometry using Valheim's TeleportTo + transform sync!
                    // Hero Viking stands 3.55m AHEAD (+Z) and 1.35m LEFT (-X) of Pedestal #1 so Pedestal #1 is 100% UNOBSTRUCTED!
                    Player local = Player.m_localPlayer;
                    if (local != null)
                    {
                        Vector3 standPos = new Vector3(best.position.x - 2.50f, best.position.y + 0.15f, best.position.z + 3.55f);
                        Quaternion standRot = Quaternion.Euler(0f, 6f, 0f);
                        try { local.TeleportTo(standPos, standRot, false); } catch { }
                        local.transform.position = standPos;
                        local.transform.rotation = standRot;
                        if (local.m_body != null)
                        {
                            local.m_body.position = standPos;
                            local.m_body.linearVelocity = Vector3.zero;
                        }
                        Physics.SyncTransforms();
                        LogInfo($"[Screenshots] Positioned Loki on BifrostRun: pedestal='{best.name}'@{best.position}, viking={standPos}.");
                    }

                    bridgeYaw = 200f;
                    return new Vector3(best.position.x - 0.55f, best.position.y + 0.35f, best.position.z + 0.35f);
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

        private static void TryPropHuntMorphIntoProp(string prefabName, bool forceExactPrefab = false)
        {
            Player local = Player.m_localPlayer;
            if (local == null)
            {
                return;
            }

            try
            {
                Type samplerType = FindLoadedType("ValheimPropHunt.Disguise.PropSampler");
                if (samplerType == null)
                {
                    return;
                }

                if (forceExactPrefab && !string.IsNullOrEmpty(prefabName))
                {
                    // Bypass TryApplyFallbackDisguise's OpenWorldMeadows wilderness-only Stubbe randomizer and IsDisguised early-out!
                    int prefabHash = StringExtensionMethods.GetStableHashCode(prefabName);
                    Type wlType = FindLoadedType("ValheimPropHunt.Config.PropWhitelist");
                    Type entryType = FindLoadedType("ValheimPropHunt.Config.PropWhitelistEntry");
                    Type tierType = FindLoadedType("ValheimPropHunt.Core.PropSizeTier");

                    object entry = null;
                    if (wlType != null)
                    {
                        MethodInfo tryGetMi = wlType.GetMethod("TryGetEntry", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                        if (tryGetMi != null)
                        {
                            object[] args = { prefabHash, null };
                            object okObj = tryGetMi.Invoke(null, args);
                            if (okObj is bool ok && ok)
                            {
                                entry = args[1];
                            }
                        }
                    }

                    if (entry == null && entryType != null && tierType != null)
                    {
                        object smallTier = Enum.Parse(tierType, "Small");
                        entry = Activator.CreateInstance(entryType, new object[] { prefabName, prefabHash, smallTier, 60f, 0.36f, 0.85f });
                        if (entry != null && wlType != null)
                        {
                            MethodInfo regMi = wlType.GetMethod("RegisterDynamicOpenWorldEntry", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                            try { regMi?.Invoke(null, new object[] { entry }); } catch { }
                        }
                    }

                    MethodInfo applyEntryMi = samplerType.GetMethod("TryApplyFallbackEntry", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
                    if (applyEntryMi != null && entry != null)
                    {
                        object appliedObj = applyEntryMi.Invoke(null, new object[] { local, prefabHash, entry });
                        if (appliedObj is bool applied && applied)
                        {
                            LogInfo($"[Screenshots] Force-disguised local Hider as exact prefab '{prefabName}' (hash={prefabHash}) via PropSampler.TryApplyFallbackEntry.");
                            return;
                        }
                    }
                }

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
