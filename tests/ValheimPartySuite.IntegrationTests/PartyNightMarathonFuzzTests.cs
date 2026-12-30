using System;
using System.Collections.Generic;
using System.Linq;
using ValheimPartyHub.Core;
using ValheimPartySuite.IntegrationTests.Harness;
using Xunit;

namespace ValheimPartySuite.IntegrationTests
{
    /// <summary>
    /// 58 deterministic multi-leg Party Night marathon fuzz &amp; preset scenarios (1,000+ state/round/intermission transitions)
    /// executing all 5 mods' REAL pure-C# coordination bus, bridges, ledger, barrier, vote generator, and recap exporter
    /// simultaneously inside a single shared .NET AppDomain.
    /// </summary>
    [Collection("SharedAppDomainBus")]
    public sealed class PartyNightMarathonFuzzTests
    {
        private static readonly string[] CanonicalModOrder = { "PropHunt", "TTT", "Flood", "Deathrun" };

        public static IEnumerable<object[]> GetFuzzSeeds()
        {
            for (int seed = 5000; seed <= 5049; seed++)
            {
                yield return new object[] { seed };
            }
        }

        [Theory]
        [MemberData(nameof(GetFuzzSeeds))]
        public void SeededMarathon_MultiLegChaosFuzz_PreservesAllSuiteInvariants(int seed)
        {
            var rng = new Random(seed);
            int legCount = rng.Next(3, 9); // 3..8 legs
            bool enableDoubleCrowns = (seed % 2) == 0;
            bool enableLeaderBounty = (seed % 3) != 0;
            bool allowMidLegDisconnects = true;
            bool allowExternalStops = (seed % 5) == 0;
            bool injectHostileNames = (seed % 7) == 0;

            List<PlaylistLegSpec> queue = BuildRandomCustomQueue(rng, legCount);
            int humanCount = rng.Next(2, 11); // 2..10 humans
            int botCount = rng.Next(0, 7);    // 0..6 synthetic bots

            MarathonResult result = RunMarathonScenario(
                playlistName: "FuzzNight_" + seed,
                presetId: null,
                customQueue: queue,
                rng: rng,
                humanCount: humanCount,
                botCount: botCount,
                enableDoubleCrowns: enableDoubleCrowns,
                enableLeaderBounty: enableLeaderBounty,
                allowMidLegDisconnects: allowMidLegDisconnects,
                allowExternalStops: allowExternalStops,
                injectHostileNames: injectHostileNames);

            Assert.True(result.TotalTransitions >= 5, $"Seed {seed} produced unexpectedly few transitions ({result.TotalTransitions}).");
        }

        [Fact]
        public void PresetMarathon_ClassicVarietyNight_CompletesAllSevenLegsWithZeroLeaks()
        {
            MarathonResult result = RunMarathonScenario(
                playlistName: "Classic Variety Night",
                presetId: PartyPlaylistEngine.PresetClassicVarietyNight,
                customQueue: null,
                rng: new Random(7001),
                humanCount: 6,
                botCount: 3,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: true,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(7, result.LegsLaunched);
            Assert.Equal(8, result.AcceptedRounds);
            Assert.True(result.CompletedNormally);
            Assert.True(result.OceanToSkyTransitions >= 1);
        }

        [Fact]
        public void PresetMarathon_ChaosGauntlet_CompletesAllFourLegsWithZeroLeaks()
        {
            MarathonResult result = RunMarathonScenario(
                playlistName: "Chaos Gauntlet",
                presetId: PartyPlaylistEngine.PresetChaosGauntlet,
                customQueue: null,
                rng: new Random(7002),
                humanCount: 5,
                botCount: 2,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: true,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(4, result.LegsLaunched);
            Assert.Equal(4, result.AcceptedRounds);
            Assert.True(result.CompletedNormally);
        }

        [Fact]
        public void PresetMarathon_SocialDeductionNight_CompletesAllThreeLegsWithZeroLeaks()
        {
            MarathonResult result = RunMarathonScenario(
                playlistName: "Social Deduction Night",
                presetId: PartyPlaylistEngine.PresetSocialDeductionNight,
                customQueue: null,
                rng: new Random(7003),
                humanCount: 8,
                botCount: 4,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: false,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(3, result.LegsLaunched);
            Assert.Equal(5, result.AcceptedRounds);
            Assert.True(result.CompletedNormally);
        }

        [Fact]
        public void PresetMarathon_RagnarokAndRuin_CompletesAllFivePhase3LegsWithZeroLeaks()
        {
            MarathonResult result = RunMarathonScenario(
                playlistName: "Ragnarok & Ruin",
                presetId: PartyPlaylistEngine.PresetRagnarokAndRuin,
                customQueue: null,
                rng: new Random(7004),
                humanCount: 7,
                botCount: 3,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: true,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(5, result.LegsLaunched);
            Assert.Equal(5, result.AcceptedRounds);
            Assert.True(result.CompletedNormally);
            Assert.True(result.OceanToSkyTransitions >= 1);
        }

        [Fact]
        public void PresetMarathon_ArcadeChaosSprint_CompletesAllFourPhase3ArcadeLegsWithZeroLeaks()
        {
            MarathonResult result = RunMarathonScenario(
                playlistName: "Arcade Chaos Sprint",
                presetId: PartyPlaylistEngine.PresetArcadeChaosSprint,
                customQueue: null,
                rng: new Random(7005),
                humanCount: 6,
                botCount: 2,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: true,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(4, result.LegsLaunched);
            Assert.Equal(4, result.AcceptedRounds);
            Assert.True(result.CompletedNormally);
        }

        [Fact]
        public void OceanToSkyQuadrantLoop_FloodDrakkarToPropHuntToTttToDeathrun_BarrierEnforcesCleanMutex()
        {
            var queue = new List<PlaylistLegSpec>
            {
                new PlaylistLegSpec { ModId = "Flood", SubMode = "DrakkarWars", Arena = "Drakkar", Rounds = 2, Bots = 2 },
                new PlaylistLegSpec { ModId = "PropHunt", SubMode = "Standard", Arena = "DeepNorthMeadhall", Rounds = 2, Bots = 2 },
                new PlaylistLegSpec { ModId = "Flood", SubMode = "RagnarokArmada", Arena = "Longship", Rounds = 1, Bots = 2 },
                new PlaylistLegSpec { ModId = "TTT", SubMode = "ClassicTtt", Arena = "DeepNorthBastion", Rounds = 2, Bots = 2 },
                new PlaylistLegSpec { ModId = "Deathrun", SubMode = "RunicSpleef", Arena = "GlacierDerbyGrid", Rounds = 1, Bots = 2 },
                new PlaylistLegSpec { ModId = "Deathrun", SubMode = "HotPotato", Arena = "BifrostIslandPads", Rounds = 1, Bots = 2 }
            };

            MarathonResult result = RunMarathonScenario(
                playlistName: "Four-Quadrant Ocean-Sky Loop",
                presetId: null,
                customQueue: queue,
                rng: new Random(8001),
                humanCount: 6,
                botCount: 3,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: true,
                allowExternalStops: false,
                injectHostileNames: false);

            Assert.Equal(6, result.LegsLaunched);
            Assert.Equal(9, result.AcceptedRounds);
            Assert.True(result.OceanToSkyTransitions >= 2);
            Assert.True(result.CompletedNormally);
        }

        [Fact]
        public void ExternalStopInterrupt_MidLegAcrossAllFourMods_ZeroMutexLeakAndCleanRestart()
        {
            var queue = new List<PlaylistLegSpec>
            {
                new PlaylistLegSpec { ModId = "PropHunt", SubMode = "GuessWho", Arena = "TavernCourtyard", Rounds = 2 },
                new PlaylistLegSpec { ModId = "TTT", SubMode = "JackalHunt", Arena = "SunkenCatacombs", Rounds = 2 },
                new PlaylistLegSpec { ModId = "Flood", SubMode = "RagnarokArmada", Arena = "Drakkar", Rounds = 2 },
                new PlaylistLegSpec { ModId = "Deathrun", SubMode = "LokisGauntlet", Arena = "MistlandsSpireRun", Rounds = 2 }
            };

            MarathonResult result = RunMarathonScenario(
                playlistName: "External Stop Stress",
                presetId: null,
                customQueue: queue,
                rng: new Random(8002),
                humanCount: 4,
                botCount: 2,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: false,
                allowExternalStops: true,
                injectHostileNames: false,
                forceExternalStopOnLegIndex: 2);

            Assert.True(result.ExternalStopTriggered);
            Assert.False(result.CompletedNormally);
            Assert.Null(PartyAppDomainBus.GetActiveGamemode());
        }

        [Fact]
        public void ComebackScoring_FinalLegDoubleCrownsAndLeaderBounty_MatchesOracleExactTotals()
        {
            var queue = new List<PlaylistLegSpec>
            {
                new PlaylistLegSpec { ModId = "PropHunt", SubMode = "Standard", Arena = "VikingMeadhall", Rounds = 2 },
                new PlaylistLegSpec { ModId = "Flood", SubMode = "ClassicFlood", Arena = "MeadhallBasin", Rounds = 2 },
                new PlaylistLegSpec { ModId = "Deathrun", SubMode = "RunicSpleef", Arena = "DeepNorthShatterRink", Rounds = 2 },
                new PlaylistLegSpec { ModId = "TTT", SubMode = "ClassicTtt", Arena = "FjordKeep", Rounds = 3 }
            };

            MarathonResult result = RunMarathonScenario(
                playlistName: "Comeback Scoring Oracle Audit",
                presetId: null,
                customQueue: queue,
                rng: new Random(8003),
                humanCount: 8,
                botCount: 4,
                enableDoubleCrowns: true,
                enableLeaderBounty: true,
                allowMidLegDisconnects: false,
                allowExternalStops: false,
                injectHostileNames: true);

            Assert.Equal(4, result.LegsLaunched);
            Assert.Equal(9, result.AcceptedRounds);
            Assert.True(result.DoubleCrownRoundsObserved >= 3);
            Assert.True(result.CompletedNormally);
        }

        private sealed class MarathonResult
        {
            public int LegsLaunched { get; set; }
            public int AcceptedRounds { get; set; }
            public int TotalTransitions { get; set; }
            public int OceanToSkyTransitions { get; set; }
            public int DoubleCrownRoundsObserved { get; set; }
            public bool ExternalStopTriggered { get; set; }
            public bool CompletedNormally { get; set; }
        }

        private static List<PlaylistLegSpec> BuildRandomCustomQueue(Random rng, int legCount)
        {
            var legs = new List<PlaylistLegSpec>(legCount);

            for (int i = 0; i < legCount; i++)
            {
                string modId;
                string subMode;

                // Ensure Ocean<->Sky diversity on multi-leg queues
                if (i == 0 && legCount >= 4)
                {
                    modId = "Flood";
                    subMode = rng.Next(2) == 0 ? "DrakkarWars" : "RagnarokArmada";
                }
                else if (i == 1 && legCount >= 4)
                {
                    modId = CanonicalModOrder[rng.Next(0, 2) == 0 ? 0 : 1]; // PropHunt or TTT (sky)
                    subMode = PickRandomSubMode(modId, rng);
                }
                else
                {
                    modId = CanonicalModOrder[rng.Next(CanonicalModOrder.Length)];
                    subMode = PickRandomSubMode(modId, rng);
                }

                string[] validArenas = SuiteCatalog.GetValidArenasForSubMode(modId, subMode);
                string arena = rng.Next(4) == 0 ? "Random" : validArenas[rng.Next(validArenas.Length)];
                int rounds = rng.Next(1, 5); // 1..4 rounds/leg

                legs.Add(new PlaylistLegSpec
                {
                    ModId = modId,
                    SubMode = subMode,
                    Arena = arena,
                    Rounds = rounds,
                    Bots = rng.Next(0, 5),
                    TwistPreset = string.Empty
                });
            }

            return legs;
        }

        private static string PickRandomSubMode(string modId, Random rng)
        {
            string[] pool = modId switch
            {
                "PropHunt" => SuiteCatalog.PropHuntSubModes,
                "TTT" => SuiteCatalog.TttSubModes,
                "Flood" => SuiteCatalog.FloodSubModes,
                "Deathrun" => SuiteCatalog.DeathrunSubModes,
                _ => new[] { "Standard" }
            };
            return pool[rng.Next(pool.Length)];
        }

        private static List<SimulatedPlayer> BuildParticipants(
            Random rng,
            int humanCount,
            int botCount,
            bool injectHostileNames)
        {
            var players = new List<SimulatedPlayer>(humanCount + botCount);
            string[] hostileNames =
            {
                "<script>alert('xss')</script>",
                "Ragnar & Lagertha <img src=x onerror=alert(1)>",
                "| Pipe | Breaker | `ticks`",
                "\" onclick=\"alert(1)\" data-x=\""
            };

            for (int i = 0; i < humanCount; i++)
            {
                ulong id64 = 76561198000010000UL + (ulong)(i * 17 + rng.Next(1, 10));
                string name = (injectHostileNames && i < hostileNames.Length)
                    ? hostileNames[i]
                    : "Viking_" + (i + 1);
                players.Add(new SimulatedPlayer
                {
                    SteamId64 = id64,
                    RawSteamId = "Steam_" + id64,
                    DisplayName = name,
                    IsBot = false,
                    Connected = true
                });
            }

            string[] botIds =
            {
                "Bot_Skald",
                "AI_Berserker",
                "NPC_Townsfolk",
                "Synthetic_Loki",
                "-1",
                "0",
                "Steam_0"
            };

            for (int b = 0; b < botCount; b++)
            {
                string rawId = b < botIds.Length ? botIds[b] : ("Bot_Extra_" + b);
                players.Add(new SimulatedPlayer
                {
                    SteamId64 = 0UL,
                    RawSteamId = rawId,
                    DisplayName = "Bot_" + (b + 1),
                    IsBot = true,
                    Connected = true
                });
            }

            return players;
        }

        private static MarathonResult RunMarathonScenario(
            string playlistName,
            string? presetId,
            List<PlaylistLegSpec>? customQueue,
            Random rng,
            int humanCount,
            int botCount,
            bool enableDoubleCrowns,
            bool enableLeaderBounty,
            bool allowMidLegDisconnects,
            bool allowExternalStops,
            bool injectHostileNames,
            int? forceExternalStopOnLegIndex = null)
        {
            SharedAppDomainFixture.ClearAppDomainBus();

            var propHunt = SimulatedGamemodeProvider.CreatePropHunt();
            var ttt = SimulatedGamemodeProvider.CreateTtt();
            var flood = SimulatedGamemodeProvider.CreateFlood();
            var deathrun = SimulatedGamemodeProvider.CreateDeathrun();
            var providers = new Dictionary<string, SimulatedGamemodeProvider>(StringComparer.OrdinalIgnoreCase)
            {
                ["PropHunt"] = propHunt,
                ["TTT"] = ttt,
                ["Flood"] = flood,
                ["Deathrun"] = deathrun
            };

            Action<IDictionary<string, object>>? busHandler = null;

            try
            {
                Assert.Equal(36, SuiteCatalog.TotalCanonicalMapCount);

                foreach (SimulatedGamemodeProvider p in providers.Values)
                {
                    p.Register();
                }

                List<InstalledModInfo> installed = PartyAppDomainBus.GetInstalledProviders();
                Assert.Equal(4, installed.Count);
                List<string> installedIds = installed.Select(m => m.ModId).ToList();

                var engine = new PartyPlaylistEngine();
                var barrier = new PartyIntermissionBarrier();
                var ledger = new VikingCrownLedger("Night_" + playlistName.Replace(' ', '_'));
                var oracle = new OracleCrownLedger();
                var ingestedKeys = new HashSet<string>(StringComparer.Ordinal);
                var result = new MarathonResult();

                bool legCompletedSignal = false;

                busHandler = rawSummary =>
                {
                    if (rawSummary == null || engine.Phase != PartyPlaylistPhase.RunningLeg || engine.CurrentLeg == null)
                    {
                        return;
                    }

                    RoundSummaryDto? summary = RoundSummaryDto.FromDictionary(rawSummary);
                    if (summary == null)
                    {
                        return;
                    }

                    if (!string.Equals(summary.ModId, engine.CurrentLeg.ModId, StringComparison.OrdinalIgnoreCase))
                    {
                        return;
                    }

                    string dedupeKey = $"{engine.LegTransitionId}:{engine.CurrentLegIndex}:{summary.RoundIndex}";
                    if (!ingestedKeys.Add(dedupeKey))
                    {
                        // Duplicate RoundCompleted for same (LegIndex, RoundIndex) must NOT double-credit Crowns.
                        return;
                    }

                    bool isDoubleCrowns =
                        enableDoubleCrowns &&
                        engine.Legs.Count >= 3 &&
                        engine.CurrentLegIndex == engine.Legs.Count - 1;

                    if (isDoubleCrowns)
                    {
                        result.DoubleCrownRoundsObserved++;
                    }

                    var options = new CrownScoringOptions
                    {
                        DoublePlacementCrowns = isDoubleCrowns,
                        EnableLeaderBounty = enableLeaderBounty,
                        TwistPreset = engine.CurrentLeg.TwistPreset ?? string.Empty,
                        LegNumber = engine.CurrentLegIndex + 1,
                        TotalLegs = engine.Legs.Count
                    };

                    ledger.IngestRoundCompleted(summary, options);
                    oracle.RecordRound(rawSummary, isDoubleCrowns, enableLeaderBounty);
                    result.AcceptedRounds++;
                    result.TotalTransitions++;

                    engine.CurrentLegRoundIndex = summary.RoundIndex;
                    if (summary.IsLegComplete || summary.RoundIndex >= Math.Max(1, engine.CurrentLeg.Rounds))
                    {
                        legCompletedSignal = true;
                    }
                };

                PartyAppDomainBus.SubscribeRoundCompleted(busHandler);

                bool started = !string.IsNullOrEmpty(presetId)
                    ? engine.StartPreset(presetId, installedIds, out _, out string startErr)
                    : engine.StartCustomQueue(playlistName, customQueue!, installedIds, out _, out startErr);
                Assert.True(started, startErr);
                result.TotalTransitions++;

                List<SimulatedPlayer> roster = BuildParticipants(rng, humanCount, botCount, injectHostileNames);
                bool prevLegWasOcean = false;
                bool hasPreviousLeg = false;
                int? stopLegIdx = forceExternalStopOnLegIndex ??
                    (allowExternalStops ? rng.Next(Math.Min(1, engine.Legs.Count - 1), engine.Legs.Count) : (int?)null);

                while (engine.Phase == PartyPlaylistPhase.RunningLeg && engine.CurrentLeg != null)
                {
                    PlaylistLegSpec activeLeg = engine.CurrentLeg;
                    SimulatedGamemodeProvider provider = providers[activeLeg.ModId];
                    bool currentLegIsOcean = SuiteCatalog.IsOceanSubMode(activeLeg.ModId, activeLeg.SubMode);

                    if (hasPreviousLeg && (prevLegWasOcean != currentLegIsOcean))
                    {
                        result.OceanToSkyTransitions++;
                    }

                    // ActiveGamemode MUST be null before launching the leg.
                    Assert.Null(PartyAppDomainBus.GetActiveGamemode());

                    bool launched = PartyAppDomainBus.TryStartLegServer(activeLeg.ModId, activeLeg, out string launchErr);
                    Assert.True(launched, launchErr);
                    Assert.Equal(activeLeg.ModId, PartyAppDomainBus.GetActiveGamemode());
                    Assert.True(provider.IsActive);

                    result.LegsLaunched++;
                    result.TotalTransitions++;
                    legCompletedSignal = false;

                    // Verify concurrent mutex rejection while this leg owns the bus
                    string rivalModId = CanonicalModOrder.First(m => !string.Equals(m, activeLeg.ModId, StringComparison.OrdinalIgnoreCase));
                    Assert.False(PartyAppDomainBus.TryStartLegServer(rivalModId, new PlaylistLegSpec { ModId = rivalModId, Rounds = 1 }, out _));
                    Assert.Equal(activeLeg.ModId, PartyAppDomainBus.GetActiveGamemode());

                    int roundsToPlay = Math.Max(1, activeLeg.Rounds);
                    bool abortedByExternalStop = false;

                    for (int r = 1; r <= roundsToPlay; r++)
                    {
                        // Optional external /stop interrupt mid-leg
                        if (stopLegIdx.HasValue && engine.CurrentLegIndex == stopLegIdx.Value && r == 1)
                        {
                            provider.ForceExternalAbort("HostExternalStop");
                            Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                            Assert.False(provider.IsActive);

                            float emptyElapsed = 0f;
                            for (int tick = 0; tick < 6; tick++)
                            {
                                emptyElapsed = PartyHubRules.UpdateConsecutiveEmptyMutexElapsed(
                                    emptyElapsed,
                                    PartyAppDomainBus.GetActiveGamemode(),
                                    1.0f);
                            }

                            Assert.True(PartyHubRules.ShouldAbortExternalStop(emptyElapsed));
                            engine.Stop();
                            barrier.Reset();
                            result.ExternalStopTriggered = true;
                            result.TotalTransitions++;
                            abortedByExternalStop = true;
                            break;
                        }

                        // Optional mid-leg human disconnect (keep at least 1 connected human)
                        List<SimulatedPlayer> connectedHumans = roster.Where(p => !p.IsBot && p.Connected).ToList();
                        if (allowMidLegDisconnects && connectedHumans.Count > 2 && rng.Next(4) == 0)
                        {
                            connectedHumans[rng.Next(connectedHumans.Count)].Connected = false;
                        }

                        List<SimulatedPlayer> activeParticipants = roster.Where(p => p.IsBot || p.Connected).ToList();
                        bool isLastRoundOfLeg = r == roundsToPlay;

                        IDictionary<string, object> payload = provider.CompleteRoundAndPublish(
                            roundIndex: r,
                            targetRounds: roundsToPlay,
                            isLegComplete: isLastRoundOfLeg,
                            participants: activeParticipants,
                            rng: rng,
                            releaseMutexOnLegComplete: isLastRoundOfLeg);

                        // Inject duplicate RoundCompleted callback for same (LegIndex, RoundIndex) -> must NOT double-credit!
                        int roundsBeforeDup = ledger.RoundsPlayed;
                        provider.PublishPayload(payload);
                        Assert.Equal(roundsBeforeDup, ledger.RoundsPlayed);
                    }

                    if (abortedByExternalStop)
                    {
                        break;
                    }

                    Assert.True(legCompletedSignal);
                    Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                    Assert.False(provider.IsActive);

                    prevLegWasOcean = currentLegIsOcean;
                    hasPreviousLeg = true;

                    bool advanced = engine.AdvanceToIntermission(out bool isFinalLegComplete, out PlaylistLegSpec? upcomingLeg);
                    Assert.True(advanced);
                    result.TotalTransitions++;

                    List<PartyVoteCard> voteCards = new List<PartyVoteCard>();
                    if (!isFinalLegComplete && upcomingLeg != null)
                    {
                        string[] upcomingArenas = providers[upcomingLeg.ModId].Arenas;
                        voteCards = PartyVoteGenerator.GenerateCards(upcomingLeg, upcomingArenas);
                        Assert.Equal(3, voteCards.Count);
                        foreach (PartyVoteCard card in voteCards)
                        {
                            Assert.True(
                                PartyVoteGenerator.IsArenaAllowedForLeg(upcomingLeg.ModId, upcomingLeg.SubMode, card.Arena),
                                $"Vote card arena '{card.Arena}' is invalid for {upcomingLeg.ModId}/{upcomingLeg.SubMode}.");
                        }
                    }

                    barrier.Begin(
                        engine.LegTransitionId,
                        PartyHubConstants.DefaultIntermissionSeconds,
                        PartyHubConstants.DefaultBarrierTimeoutSeconds,
                        PartyHubConstants.MinVotingFloorSeconds,
                        voteCards);
                    result.TotalTransitions++;

                    // Verify barrier NEVER clears while ActiveGamemode is non-null
                    bool clearedWhileBusy = barrier.EvaluateBarrier(
                        activeLeg.ModId,
                        roster.Where(p => !p.IsBot && p.Connected).Select(p => p.RawSteamId).ToList(),
                        allHumanZdosBelowCeiling: true,
                        dt: 0.5f,
                        out bool busyCleared,
                        out bool busyAborted);
                    Assert.False(clearedWhileBusy);
                    Assert.False(busyCleared);
                    Assert.False(busyAborted);

                    // Simulate mid-barrier disconnect + remaining peers acking PHUB_RestoreAck
                    List<SimulatedPlayer> barrierHumans = roster.Where(p => !p.IsBot && p.Connected).ToList();
                    if (allowMidLegDisconnects && barrierHumans.Count > 2 && rng.Next(3) == 0)
                    {
                        // Disconnect a player BEFORE they ack -> barrier must not deadlock!
                        barrierHumans[barrierHumans.Count - 1].Connected = false;
                        barrierHumans.RemoveAt(barrierHumans.Count - 1);
                    }

                    // Cast votes (including deliberate ties on every 3rd transition)
                    bool forceTie = (result.LegsLaunched % 3) == 0 && barrierHumans.Count >= 2;
                    for (int h = 0; h < barrierHumans.Count; h++)
                    {
                        string steamId = barrierHumans[h].RawSteamId;
                        Assert.True(barrier.RecordRestoreAck(engine.LegTransitionId, steamId));

                        if (voteCards.Count == 3)
                        {
                            int cardChoice = forceTie ? (h % 2) : rng.Next(3);
                            Assert.True(barrier.RecordVote(engine.LegTransitionId, steamId, cardChoice));
                        }
                    }

                    // Stale transition ID votes/acks must be rejected
                    Assert.False(barrier.RecordRestoreAck(engine.LegTransitionId - 1, "Steam_76561198999999999"));
                    Assert.False(barrier.RecordVote(engine.LegTransitionId - 1, "Steam_76561198999999999", 0));

                    // Evaluate barrier with real AppDomain mutex (must be null)
                    bool cleared = barrier.EvaluateBarrier(
                        PartyAppDomainBus.GetActiveGamemode(),
                        barrierHumans.Select(p => p.RawSteamId).ToList(),
                        allHumanZdosBelowCeiling: !currentLegIsOcean,
                        dt: 0.5f,
                        out bool barrierCleared,
                        out bool abortedMutexBusy);
                    Assert.True(cleared);
                    Assert.True(barrierCleared);
                    Assert.False(abortedMutexBusy);

                    engine.EnterIntermissionVoting();
                    result.TotalTransitions++;

                    // Tick voting to completion
                    bool intermissionDone = false;
                    for (int t = 0; t < 40 && !intermissionDone; t++)
                    {
                        intermissionDone = barrier.TickVoting(0.5f);
                    }
                    Assert.True(intermissionDone);

                    if (isFinalLegComplete)
                    {
                        engine.EnterVictoryPodium();
                        result.CompletedNormally = true;
                        result.TotalTransitions++;
                        break;
                    }

                    int winIdx = barrier.ResolveWinningCardIndex();
                    if (forceTie && barrierHumans.Count % 2 == 0)
                    {
                        // Deterministic tie-break favors lowest card index (0)
                        Assert.Equal(0, winIdx);
                    }

                    PartyVoteCard? winningCard = voteCards.Count > winIdx ? voteCards[winIdx] : null;
                    PlaylistLegSpec? nextPrepared = engine.CompleteIntermissionAndPrepareNextLeg(winningCard);
                    Assert.NotNull(nextPrepared);
                    result.TotalTransitions++;
                }

                // Fire stale post-marathon RoundCompleted -> must NOT affect standings
                int finalRoundsSnapshot = ledger.RoundsPlayed;
                IDictionary<string, object> stalePayload = ValheimPropHunt.Core.PartyHubBridge.BuildRoundCompletedPayload(
                    "Standard",
                    "TavernCourtyard",
                    99,
                    99,
                    true,
                    new List<IDictionary<string, object>>
                    {
                        ValheimPropHunt.Core.PartyHubBridge.BuildPlayerEntry("Steam_76561198000010001", "StaleGhost", true, 1, 999f, true, "Ghost")
                    });
                ValheimPropHunt.Core.PartyHubBridge.PublishRoundCompleted(stalePayload);
                Assert.Equal(finalRoundsSnapshot, ledger.RoundsPlayed);

                // HARD END-OF-MARATHON ASSERTIONS
                Assert.Null(AppDomain.CurrentDomain.GetData(PartyHubConstants.ActiveGamemodeKey));
                Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                foreach (SimulatedGamemodeProvider p in providers.Values)
                {
                    Assert.False(p.IsActive);
                }

                // Exact independent oracle verification
                Assert.Equal(oracle.RoundsPlayed, ledger.RoundsPlayed);
                List<CrownPlayerRecord> standings = ledger.GetSortedStandings();
                Assert.Equal(oracle.Records.Count, standings.Count);

                foreach (CrownPlayerRecord rec in standings)
                {
                    // Zero synthetic bot leakage
                    Assert.False(rec.SteamId.StartsWith("Bot_", StringComparison.OrdinalIgnoreCase));
                    Assert.False(rec.SteamId.StartsWith("AI_", StringComparison.OrdinalIgnoreCase));
                    Assert.False(rec.SteamId.StartsWith("NPC_", StringComparison.OrdinalIgnoreCase));
                    Assert.False(rec.SteamId.StartsWith("Synthetic_", StringComparison.OrdinalIgnoreCase));
                    Assert.NotEqual("-1", rec.SteamId);
                    Assert.NotEqual("0", rec.SteamId);
                    Assert.NotEqual("Steam_0", rec.SteamId);

                    Assert.True(oracle.Records.TryGetValue(rec.SteamId, out OracleCrownLedger.OracleRecord? expected));
                    Assert.Equal(expected!.TotalCrowns, rec.TotalCrowns);
                    Assert.Equal(expected.RoundWins, rec.RoundWins);
                    Assert.Equal(expected.MvpCount, rec.MvpCount);
                    Assert.Equal(expected.BountyCrowns, rec.BountyCrowns);
                    Assert.Equal(expected.RoundsPlayed, rec.RoundsPlayed);
                    foreach (KeyValuePair<string, int> modKv in expected.CrownsByMod)
                    {
                        Assert.True(rec.CrownsByMod.TryGetValue(modKv.Key, out int actualModCrowns));
                        Assert.Equal(modKv.Value, actualModCrowns);
                    }
                }

                // Verify HTML and Markdown recap export security & integrity
                PartyCrownStandingsSnapshot snap = ledger.BuildSnapshot();
                DateTime fixedUtc = new DateTime(2026, 12, 30, 20, 0, 0, DateTimeKind.Utc);
                string html = PartyNightRecapExporter.RenderHtml(snap, snap.LegHistory, playlistName, fixedUtc);
                string md = PartyNightRecapExporter.RenderMarkdown(snap, snap.LegHistory, playlistName, fixedUtc);

                Assert.Contains("<!DOCTYPE html>", html, StringComparison.Ordinal);
                Assert.DoesNotContain("<script>", html, StringComparison.OrdinalIgnoreCase);
                Assert.DoesNotContain("<img ", html, StringComparison.OrdinalIgnoreCase);
                Assert.DoesNotContain("\" onclick=", html, StringComparison.OrdinalIgnoreCase);
                Assert.DoesNotContain("http://", html, StringComparison.OrdinalIgnoreCase);
                Assert.DoesNotContain("https://", html, StringComparison.OrdinalIgnoreCase);
                Assert.DoesNotContain("Bot_Skald", html, StringComparison.Ordinal);
                Assert.DoesNotContain("AI_Berserker", md, StringComparison.Ordinal);
                Assert.DoesNotContain("NPC_Townsfolk", md, StringComparison.Ordinal);

                // Deterministic cleanup: unregister all 4 bridges & unsubscribe listener
                foreach (SimulatedGamemodeProvider p in providers.Values)
                {
                    p.Unregister();
                }

                PartyAppDomainBus.UnsubscribeRoundCompleted(busHandler);
                busHandler = null;

                Assert.Empty(PartyAppDomainBus.GetInstalledProviders());
                var listeners = AppDomain.CurrentDomain.GetData(PartyHubConstants.RoundCompletedKey) as IList<Action<IDictionary<string, object>>>;
                Assert.True(listeners == null || listeners.Count == 0);

                return result;
            }
            finally
            {
                if (busHandler != null)
                {
                    PartyAppDomainBus.UnsubscribeRoundCompleted(busHandler);
                }

                foreach (SimulatedGamemodeProvider p in providers.Values)
                {
                    p.Unregister();
                }

                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }
    }
}
