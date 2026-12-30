using System;
using System.Collections.Generic;
using System.Linq;
using ValheimDeathrun.Core;
using ValheimFlood.Core;
using ValheimPartyHub.Core;
using ValheimPartySuite.IntegrationTests.Harness;
using Xunit;

namespace ValheimPartySuite.IntegrationTests
{
    /// <summary>
    /// Cross-mod AppDomain bus contract tests covering 4-mod mutex contention, partial-install leg skipping,
    /// PartyDoctorAnalyzer 5-mod matrix checks, Ocean&lt;-&gt;Sky barrier timeout &amp; disconnects,
    /// duplicate RoundCompleted guards, synthetic bot isolation, vote tie-breakers, and recap sanitization.
    /// </summary>
    [Collection("SharedAppDomainBus")]
    public sealed class CrossModBusContractTests
    {
        [Fact]
        public void CrossModMutex_ContentionAcrossAllFourBridges_BlocksConcurrentStarts()
        {
            SharedAppDomainFixture.ClearAppDomainBus();
            var propHunt = SimulatedGamemodeProvider.CreatePropHunt();
            var ttt = SimulatedGamemodeProvider.CreateTtt();
            var flood = SimulatedGamemodeProvider.CreateFlood();
            var deathrun = SimulatedGamemodeProvider.CreateDeathrun();
            SimulatedGamemodeProvider[] all = { propHunt, ttt, flood, deathrun };

            try
            {
                foreach (SimulatedGamemodeProvider p in all) p.Register();

                foreach (SimulatedGamemodeProvider owner in all)
                {
                    Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                    Assert.True(PartyAppDomainBus.TryStartLegServer(owner.ModId, new PlaylistLegSpec { ModId = owner.ModId, Rounds = 1 }, out _));
                    Assert.Equal(owner.ModId, PartyAppDomainBus.GetActiveGamemode());
                    Assert.True(owner.IsActive);

                    foreach (SimulatedGamemodeProvider contender in all)
                    {
                        if (ReferenceEquals(contender, owner)) continue;

                        bool rivalStarted = PartyAppDomainBus.TryStartLegServer(
                            contender.ModId,
                            new PlaylistLegSpec { ModId = contender.ModId, Rounds = 1 },
                            out string err);
                        Assert.False(rivalStarted);
                        Assert.NotEmpty(err);
                        Assert.False(contender.IsActive);
                        Assert.Equal(owner.ModId, PartyAppDomainBus.GetActiveGamemode());
                    }

                    // Verify real FloodCrossModMutex & DeathrunCrossModMutex observe the same AppDomain mutex
                    if (owner.ModId != "Flood")
                    {
                        Assert.True(FloodCrossModMutex.IsOtherModActive(out string blocking));
                        Assert.Equal(owner.ModId, blocking);
                        Assert.False(FloodCrossModMutex.TryAcquire(out _));
                    }

                    if (owner.ModId != "Deathrun")
                    {
                        Assert.True(DeathrunCrossModMutex.IsOtherModActive(out string blocking));
                        Assert.Equal(owner.ModId, blocking);
                        Assert.False(DeathrunCrossModMutex.TryAcquire(out _));
                    }

                    Assert.True(PartyAppDomainBus.TryStopLegServer(owner.ModId, "ContentionTestDone"));
                    Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                    Assert.False(owner.IsActive);
                }
            }
            finally
            {
                foreach (SimulatedGamemodeProvider p in all) p.Unregister();
                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }

        [Fact]
        public void CrossModMutex_SequentialHandoff_AllFourMods_ClearsBetweenLegs()
        {
            SharedAppDomainFixture.ClearAppDomainBus();
            var providers = new[]
            {
                SimulatedGamemodeProvider.CreatePropHunt(),
                SimulatedGamemodeProvider.CreateTtt(),
                SimulatedGamemodeProvider.CreateFlood(),
                SimulatedGamemodeProvider.CreateDeathrun()
            };

            try
            {
                foreach (SimulatedGamemodeProvider p in providers) p.Register();

                for (int cycle = 0; cycle < 3; cycle++)
                {
                    foreach (SimulatedGamemodeProvider p in providers)
                    {
                        Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                        Assert.True(PartyAppDomainBus.TryStartLegServer(p.ModId, new PlaylistLegSpec { ModId = p.ModId, Rounds = 1 }, out _));
                        Assert.Equal(p.ModId, PartyAppDomainBus.GetActiveGamemode());
                        Assert.True(PartyAppDomainBus.TryStopLegServer(p.ModId, "CycleComplete"));
                        Assert.Null(PartyAppDomainBus.GetActiveGamemode());
                    }
                }
            }
            finally
            {
                foreach (SimulatedGamemodeProvider p in providers) p.Unregister();
                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }

        [Theory]
        [InlineData(new[] { "PropHunt", "TTT", "Flood" }, 5, 1)]
        [InlineData(new[] { "PropHunt", "Flood" }, 4, 2)]
        [InlineData(new[] { "TTT" }, 1, 3)]
        [InlineData(new string[0], 0, 4)]
        public void PartialInstall_MissingOneTwoThreeOrFourMods_SkipsUnavailableLegs(
            string[] installedModIds,
            int expectedRemainingLegs,
            int expectedSkippedModCount)
        {
            SharedAppDomainFixture.ClearAppDomainBus();
            var created = new List<SimulatedGamemodeProvider>();

            try
            {
                foreach (string id in installedModIds)
                {
                    SimulatedGamemodeProvider provider = id switch
                    {
                        "PropHunt" => SimulatedGamemodeProvider.CreatePropHunt(),
                        "TTT" => SimulatedGamemodeProvider.CreateTtt(),
                        "Flood" => SimulatedGamemodeProvider.CreateFlood(),
                        "Deathrun" => SimulatedGamemodeProvider.CreateDeathrun(),
                        _ => throw new ArgumentOutOfRangeException(nameof(installedModIds))
                    };
                    provider.Register();
                    created.Add(provider);
                }

                List<string> discoveredIds = PartyAppDomainBus.GetInstalledProviders().Select(m => m.ModId).ToList();
                var engine = new PartyPlaylistEngine();
                bool started = engine.StartPreset(
                    PartyPlaylistEngine.PresetClassicVarietyNight,
                    discoveredIds,
                    out List<string> skippedMods,
                    out string error);

                Assert.Equal(expectedSkippedModCount, skippedMods.Count);
                if (expectedRemainingLegs == 0)
                {
                    Assert.False(started);
                    Assert.NotEmpty(error);
                    Assert.Equal(PartyPlaylistPhase.Idle, engine.Phase);
                }
                else
                {
                    Assert.True(started, error);
                    Assert.Equal(expectedRemainingLegs, engine.Legs.Count);
                    foreach (PlaylistLegSpec leg in engine.Legs)
                    {
                        Assert.Contains(leg.ModId, discoveredIds, StringComparer.OrdinalIgnoreCase);
                    }
                }
            }
            finally
            {
                foreach (SimulatedGamemodeProvider p in created) p.Unregister();
                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }

        [Fact]
        public void PartyDoctorAnalyzer_FiveModMatrix_AllPassWhenParityMatches()
        {
            var versions = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["PropHunt"] = "1.7.0",
                ["TTT"] = "3.6.0",
                ["Flood"] = "1.2.0",
                ["Deathrun"] = "1.2.0",
                ["PartyHub"] = "1.1.0"
            };

            var server = new DoctorPeerSnapshot
            {
                SteamId = "Steam_76561198000000001",
                PeerName = "OdinHost",
                IsServer = true,
                IsAdmin = true,
                WorldName = "PartyWorld",
                TttWorldActivationMode = "Always",
                ModVersions = new Dictionary<string, string>(versions, StringComparer.OrdinalIgnoreCase)
            };

            var peers = new List<DoctorPeerSnapshot>
            {
                new DoctorPeerSnapshot
                {
                    SteamId = "Steam_76561198000000002",
                    PeerName = "Freya",
                    Responded = true,
                    ModVersions = new Dictionary<string, string>(versions, StringComparer.OrdinalIgnoreCase)
                },
                new DoctorPeerSnapshot
                {
                    SteamId = "Steam_76561198000000003",
                    PeerName = "Thor",
                    Responded = true,
                    ModVersions = new Dictionary<string, string>(versions, StringComparer.OrdinalIgnoreCase)
                }
            };

            PartyDoctorReport report = PartyDoctorAnalyzer.Analyze(
                server,
                peers,
                new[] { "Steam_76561198000000002", "Steam_76561198000000003" },
                activeMutexOwner: string.Empty,
                isDedicatedWorld: false,
                requestId: 42);

            Assert.Equal(DoctorSeverity.Pass, report.OverallSeverity);
            Assert.Equal(0, report.FailCount);
            Assert.Equal(0, report.WarnCount);
            Assert.True(report.PassCount >= 4);

            // Round-trip JSON serialization
            string json = PartyDoctorAnalyzer.SerializeReport(report);
            PartyDoctorReport? roundTripped = PartyDoctorAnalyzer.DeserializeReport(json);
            Assert.NotNull(roundTripped);
            Assert.Equal(DoctorSeverity.Pass, roundTripped!.OverallSeverity);
            Assert.Equal(report.Checks.Count, roundTripped.Checks.Count);
        }

        [Fact]
        public void PartyDoctorAnalyzer_FiveModMatrix_DetectsMissingModMajorMinorPatchDriftMutexBusyAndNoReply()
        {
            var server = new DoctorPeerSnapshot
            {
                SteamId = "Steam_76561198000000001",
                PeerName = "DedicatedHost",
                IsServer = true,
                IsHeadless = true,
                WorldName = "DedicatedParty",
                TttWorldActivationMode = "Always",
                ModVersions = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
                {
                    ["PropHunt"] = "1.7.0",
                    ["TTT"] = "3.6.0",
                    ["Flood"] = "1.2.0",
                    ["Deathrun"] = "1.2.0",
                    ["PartyHub"] = "1.1.0"
                }
            };

            var peerWithIssues = new DoctorPeerSnapshot
            {
                SteamId = "Steam_76561198000000002",
                PeerName = "LokiClient",
                Responded = true,
                ModVersions = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
                {
                    ["PropHunt"] = "1.7.2",  // Patch drift -> WARN
                    ["TTT"] = "3.5.0",       // Major.Minor mismatch -> FAIL
                    ["Flood"] = "1.2.0",
                    // Deathrun missing -> FAIL
                    ["PartyHub"] = "1.1.0"
                }
            };

            PartyDoctorReport report = PartyDoctorAnalyzer.Analyze(
                server,
                new[] { peerWithIssues },
                new[] { "Steam_76561198000000002", "Steam_76561198000000099" },
                activeMutexOwner: "Flood",
                isDedicatedWorld: true,
                requestId: 7,
                hasConfiguredAdminSteamIds: false);

            Assert.Equal(DoctorSeverity.Fail, report.OverallSeverity);
            Assert.Contains(report.Checks, c => c.Code == "MOD_MISSING" && c.ModId == "Deathrun" && c.Severity == DoctorSeverity.Fail);
            Assert.Contains(report.Checks, c => c.Code == "VER_MISMATCH" && c.ModId == "TTT" && c.Severity == DoctorSeverity.Fail);
            Assert.Contains(report.Checks, c => c.Code == "VER_PATCH_DRIFT" && c.ModId == "PropHunt" && c.Severity == DoctorSeverity.Warn);
            Assert.Contains(report.Checks, c => c.Code == "MUTEX_BUSY" && c.ModId == "Flood" && c.Severity == DoctorSeverity.Warn);
            Assert.Contains(report.Checks, c => c.Code == "PEER_NO_REPLY" && c.Severity == DoctorSeverity.Fail);
            Assert.Contains(report.Checks, c => c.Code == "ADMIN_NONE" && c.Severity == DoctorSeverity.Warn);
        }

        [Fact]
        public void PartyDoctorAnalyzer_TttWorldActivationMode_FlagsDedicatedOnlyOnP2pWorld()
        {
            var server = new DoctorPeerSnapshot
            {
                SteamId = "Steam_76561198000000001",
                PeerName = "P2pHost",
                IsServer = true,
                IsAdmin = true,
                WorldName = "MeadowsChill",
                TttWorldActivationMode = "DedicatedOnly",
                ModVersions = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
                {
                    ["TTT"] = "3.6.0",
                    ["PartyHub"] = "1.1.0"
                }
            };

            PartyDoctorReport report = PartyDoctorAnalyzer.Analyze(
                server,
                Array.Empty<DoctorPeerSnapshot>(),
                Array.Empty<string>(),
                activeMutexOwner: string.Empty,
                isDedicatedWorld: false);

            Assert.Equal(DoctorSeverity.Fail, report.OverallSeverity);
            Assert.Contains(report.Checks, c => c.Code == "TTT_WORLD_GATE" && c.Severity == DoctorSeverity.Fail);
        }

        [Fact]
        public void OceanToSkyBarrier_EnforcesActiveGamemodeNull_BeforeClearing()
        {
            var barrier = new PartyIntermissionBarrier();
            barrier.Begin(
                legTransitionId: 10,
                intermissionSec: 10f,
                barrierTimeoutSec: 6f,
                minVotingFloorSec: 3f,
                cards: PartyVoteGenerator.GenerateCards(
                    new PlaylistLegSpec { ModId = "PropHunt", SubMode = "Standard", Arena = "DeepNorthMeadhall" },
                    SuiteCatalog.PropHuntMaps));

            string[] humans = { "Steam_76561198000000001", "Steam_76561198000000002" };
            foreach (string h in humans)
            {
                Assert.True(barrier.RecordRestoreAck(10, h));
            }

            // Even with 100% acks & all ZDOs below ceiling, barrier MUST refuse to clear while Flood holds mutex.
            bool clearedWhileHeld = barrier.EvaluateBarrier(
                activeGamemode: "Flood",
                connectedHumanSteamIds: humans,
                allHumanZdosBelowCeiling: true,
                dt: 1.0f,
                out bool barrierCleared,
                out bool abortedMutexBusy);

            Assert.False(clearedWhileHeld);
            Assert.False(barrierCleared);
            Assert.False(abortedMutexBusy);

            // Once Flood releases mutex (activeGamemode == null), barrier clears immediately.
            bool clearedAfterRelease = barrier.EvaluateBarrier(
                activeGamemode: null,
                connectedHumanSteamIds: humans,
                allHumanZdosBelowCeiling: false,
                dt: 0.5f,
                out barrierCleared,
                out abortedMutexBusy);

            Assert.True(clearedAfterRelease);
            Assert.True(barrierCleared);
            Assert.False(abortedMutexBusy);
            Assert.False(barrier.TimedOutOnRestore);
        }

        [Fact]
        public void OceanToSkyBarrier_DisconnectMidIntermission_DoesNotDeadlock()
        {
            var barrier = new PartyIntermissionBarrier();
            barrier.Begin(11, 10f, 6f, 3f, Array.Empty<PartyVoteCard>());

            // 3 players start intermission; player 1 & 2 ack, player 3 disconnects before acking.
            barrier.RecordRestoreAck(11, "Steam_76561198000000001");
            barrier.RecordRestoreAck(11, "Steam_76561198000000002");

            // While player 3 is still listed as connected, barrier waits
            Assert.False(barrier.EvaluateBarrier(
                null,
                new[] { "Steam_76561198000000001", "Steam_76561198000000002", "Steam_76561198000000003" },
                allHumanZdosBelowCeiling: false,
                dt: 1.0f,
                out _,
                out _));

            // Player 3 disconnects -> connected roster shrinks to {1, 2} -> barrier clears immediately without waiting for timeout
            Assert.True(barrier.EvaluateBarrier(
                null,
                new[] { "Steam_76561198000000001", "Steam_76561198000000002" },
                allHumanZdosBelowCeiling: false,
                dt: 0.25f,
                out bool cleared,
                out bool aborted));

            Assert.True(cleared);
            Assert.False(aborted);
            Assert.False(barrier.TimedOutOnRestore);
        }

        [Fact]
        public void OceanToSkyBarrier_AbortsWhenMutexStaysHeldPastTimeout()
        {
            var barrier = new PartyIntermissionBarrier();
            barrier.Begin(12, 10f, 6f, 3f, Array.Empty<PartyVoteCard>());

            bool aborted = false;
            for (int i = 0; i < 14; i++)
            {
                barrier.EvaluateBarrier(
                    activeGamemode: "TTT",
                    connectedHumanSteamIds: new[] { "Steam_76561198000000001" },
                    allHumanZdosBelowCeiling: true,
                    dt: 0.5f,
                    out bool cleared,
                    out aborted);
                Assert.False(cleared);
                if (aborted) break;
            }

            Assert.True(aborted);
            Assert.True(barrier.IsAbortedMutexBusy);
            Assert.False(barrier.IsBarrierCleared);
        }

        [Fact]
        public void DuplicateRoundCompletedGuard_DoesNotDoubleCreditCrowns()
        {
            SharedAppDomainFixture.ClearAppDomainBus();
            var flood = SimulatedGamemodeProvider.CreateFlood();
            var ledger = new VikingCrownLedger("DupGuardTest");
            var seenRounds = new HashSet<string>(StringComparer.Ordinal);
            Action<IDictionary<string, object>>? handler = null;

            try
            {
                flood.Register();
                handler = raw =>
                {
                    RoundSummaryDto? dto = RoundSummaryDto.FromDictionary(raw);
                    if (dto == null) return;
                    string key = $"{dto.ModId}:{dto.RoundIndex}";
                    if (!seenRounds.Add(key)) return;
                    ledger.IngestRoundCompleted(dto);
                };
                PartyAppDomainBus.SubscribeRoundCompleted(handler);

                var players = new List<IDictionary<string, object>>
                {
                    // Also include duplicate entry for the same player within one payload
                    ValheimFlood.Core.PartyHubBridge.BuildPlayerEntry(76561198000000010UL, "Bjorn", true, 1, 500f, true, "Admiral"),
                    ValheimFlood.Core.PartyHubBridge.BuildPlayerEntry(76561198000000010UL, "Bjorn", true, 1, 500f, true, "Admiral"),
                    ValheimFlood.Core.PartyHubBridge.BuildPlayerEntry(76561198000000011UL, "Astrid", false, 2, 300f, false, "")
                };

                IDictionary<string, object> payload = ValheimFlood.Core.PartyHubBridge.BuildRoundCompletedPayload(
                    "RagnarokArmada", "Drakkar", 1, 1, true, players);

                // Publish identical payload 3 times
                ValheimFlood.Core.PartyHubBridge.PublishRoundCompleted(payload);
                ValheimFlood.Core.PartyHubBridge.PublishRoundCompleted(payload);
                ValheimFlood.Core.PartyHubBridge.PublishRoundCompleted(payload);

                Assert.Equal(1, ledger.RoundsPlayed);
                List<CrownPlayerRecord> standings = ledger.GetSortedStandings();
                Assert.Equal(2, standings.Count);
                Assert.Equal(4, standings[0].TotalCrowns); // 3 (1st) + 1 (MVP) = 4, NOT 8 or 12
                Assert.Equal(2, standings[1].TotalCrowns); // 2 (2nd)
            }
            finally
            {
                if (handler != null) PartyAppDomainBus.UnsubscribeRoundCompleted(handler);
                flood.Unregister();
                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }

        [Fact]
        public void SyntheticBots_NeverLeakIntoLedgerOrRecap()
        {
            var ledger = new VikingCrownLedger("BotFilterTest");
            var entries = new List<IDictionary<string, object>>
            {
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("Bot_Loki", "Bot Loki", true, 1, 999f, true, "Bot MVP"),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("AI_Runner", "AI Runner", false, 2, 800f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("NPC_Villager", "NPC Villager", false, 3, 700f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("Synthetic_4", "Synthetic 4", false, 4, 600f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("-1", "NegOne", false, 5, 500f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("0", "Zero", false, 6, 400f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry("Steam_0", "SteamZero", false, 7, 300f, false, ""),
                ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry(76561198000000777UL, "RealHuman", false, 8, 200f, false, "")
            };

            IDictionary<string, object> payload = ValheimDeathrun.Core.PartyHubBridge.BuildRoundCompletedPayload(
                "RunicSpleef", "GlacierDerbyGrid", 1, 1, true, entries);
            ledger.IngestRoundCompleted(payload);

            List<CrownPlayerRecord> standings = ledger.GetSortedStandings();
            Assert.Single(standings);
            Assert.Equal("Steam_76561198000000777", standings[0].SteamId);
            Assert.Equal("RealHuman", standings[0].DisplayName);

            PartyCrownStandingsSnapshot snap = ledger.BuildSnapshot();
            string html = PartyNightRecapExporter.RenderHtml(snap, snap.LegHistory, "Bot Check", new DateTime(2026, 12, 30, 0, 0, 0, DateTimeKind.Utc));
            string md = PartyNightRecapExporter.RenderMarkdown(snap, snap.LegHistory, "Bot Check", new DateTime(2026, 12, 30, 0, 0, 0, DateTimeKind.Utc));

            Assert.DoesNotContain("Bot Loki", html, StringComparison.Ordinal);
            Assert.DoesNotContain("AI Runner", html, StringComparison.Ordinal);
            Assert.DoesNotContain("NPC Villager", md, StringComparison.Ordinal);
            Assert.Contains("RealHuman", html, StringComparison.Ordinal);
            Assert.Contains("RealHuman", md, StringComparison.Ordinal);
        }

        [Fact]
        public void FullProviderUnregister_AndBusUnsubscribe_LeavesAppDomainClean()
        {
            SharedAppDomainFixture.ClearAppDomainBus();
            var providers = new[]
            {
                SimulatedGamemodeProvider.CreatePropHunt(),
                SimulatedGamemodeProvider.CreateTtt(),
                SimulatedGamemodeProvider.CreateFlood(),
                SimulatedGamemodeProvider.CreateDeathrun()
            };

            int callbackCount = 0;
            Action<IDictionary<string, object>> listener = _ => callbackCount++;

            try
            {
                foreach (SimulatedGamemodeProvider p in providers) p.Register();
                PartyAppDomainBus.SubscribeRoundCompleted(listener);

                Assert.Equal(4, PartyAppDomainBus.GetInstalledProviders().Count);

                foreach (SimulatedGamemodeProvider p in providers) p.Unregister();
                PartyAppDomainBus.UnsubscribeRoundCompleted(listener);

                Assert.Empty(PartyAppDomainBus.GetInstalledProviders());
                Assert.Null(PartyAppDomainBus.GetActiveGamemode());

                // Publishing after unsubscribe invokes 0 callbacks
                ValheimPropHunt.Core.PartyHubBridge.PublishRoundCompleted(
                    ValheimPropHunt.Core.PartyHubBridge.BuildRoundCompletedPayload("Standard", "TavernCourtyard", 1, 1, true, null));
                Assert.Equal(0, callbackCount);
            }
            finally
            {
                PartyAppDomainBus.UnsubscribeRoundCompleted(listener);
                foreach (SimulatedGamemodeProvider p in providers) p.Unregister();
                SharedAppDomainFixture.ClearAppDomainBus();
            }
        }

        [Fact]
        public void VoteTieBreaker_TwoWayAndThreeWayTies_DeterministicAndValidForSubMode()
        {
            // Verify Deathrun LokisGauntlet never gets Siege or SkyGrid maps in vote cards
            List<PartyVoteCard> gauntletCards = PartyVoteGenerator.GenerateCards(
                new PlaylistLegSpec { ModId = "Deathrun", SubMode = "LokisGauntlet", Arena = "BifrostRun" },
                SuiteCatalog.DeathrunAllMaps);

            Assert.Equal(3, gauntletCards.Count);
            foreach (PartyVoteCard c in gauntletCards)
            {
                Assert.False(PartyVoteGenerator.IsDraugrSiegeArena(c.Arena));
                Assert.False(PartyVoteGenerator.IsSkyGridArena(c.Arena));
                Assert.True(PartyVoteGenerator.IsArenaAllowedForLeg("Deathrun", "LokisGauntlet", c.Arena));
            }

            // 3-way tie -> deterministic lowest index (0)
            var barrier = new PartyIntermissionBarrier();
            barrier.Begin(20, 10f, 6f, 3f, gauntletCards);
            barrier.RecordVote(20, "Steam_76561198000000001", 0);
            barrier.RecordVote(20, "Steam_76561198000000002", 1);
            barrier.RecordVote(20, "Steam_76561198000000003", 2);
            Assert.Equal(0, barrier.ResolveWinningCardIndex());

            // 2-way tie between card 1 and card 2 -> deterministic lowest index (1)
            barrier.RecordVote(20, "Steam_76561198000000001", 1);
            barrier.RecordVote(20, "Steam_76561198000000004", 2);
            Assert.Equal(1, barrier.ResolveWinningCardIndex());
        }

        [Fact]
        public void RecapExporter_HostileXssAndMarkdownInjection_SanitizedWithZeroExternalUrls()
        {
            var ledger = new VikingCrownLedger("XssAudit");
            var payload = ValheimTTT.Core.PartyHubBridge.BuildRoundCompletedPayload(
                "ClassicTtt",
                "DeepNorthBastion",
                1,
                1,
                true,
                new List<IDictionary<string, object>>
                {
                    ValheimTTT.Core.PartyHubBridge.BuildPlayerEntry(
                        76561198000000101UL,
                        "<script>alert('xss')</script>",
                        true,
                        1,
                        420f,
                        true,
                        "\" onclick=\"alert(1)\""),
                    ValheimTTT.Core.PartyHubBridge.BuildPlayerEntry(
                        76561198000000102UL,
                        "| Pipe | Table | `backticks` & <img src=x onerror=alert(1)>",
                        false,
                        2,
                        210f,
                        false,
                        string.Empty)
                });
            ledger.IngestRoundCompleted(payload);

            PartyCrownStandingsSnapshot snap = ledger.BuildSnapshot();
            DateTime fixedUtc = new DateTime(2026, 12, 30, 12, 30, 0, DateTimeKind.Utc);
            string htmlA = PartyNightRecapExporter.RenderHtml(snap, snap.LegHistory, "Hostile <script> Night", fixedUtc);
            string htmlB = PartyNightRecapExporter.RenderHtml(snap, snap.LegHistory, "Hostile <script> Night", fixedUtc);
            string mdA = PartyNightRecapExporter.RenderMarkdown(snap, snap.LegHistory, "Hostile | Night", fixedUtc);
            string mdB = PartyNightRecapExporter.RenderMarkdown(snap, snap.LegHistory, "Hostile | Night", fixedUtc);

            Assert.Equal(htmlA, htmlB);
            Assert.Equal(mdA, mdB);

            Assert.DoesNotContain("<script>", htmlA, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("<img ", htmlA, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("\" onclick=", htmlA, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("http://", htmlA, StringComparison.OrdinalIgnoreCase);
            Assert.DoesNotContain("https://", htmlA, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("&lt;script&gt;", htmlA, StringComparison.Ordinal);
            Assert.Contains("&lt;img ", htmlA, StringComparison.Ordinal);
            Assert.Contains("&amp;", htmlA, StringComparison.Ordinal);
            Assert.Contains("&quot;", htmlA, StringComparison.Ordinal);
            Assert.Contains("&#39;", htmlA, StringComparison.Ordinal);
            Assert.Contains("\\| Pipe \\|", mdA, StringComparison.Ordinal);
        }
    }
}
