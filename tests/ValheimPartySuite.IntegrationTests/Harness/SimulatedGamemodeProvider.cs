using System;
using System.Collections.Generic;
using System.Linq;
using ValheimDeathrun.Core;
using ValheimFlood.Core;
using ValheimPartyHub.Core;

namespace ValheimPartySuite.IntegrationTests.Harness
{
    /// <summary>
    /// Canonical Phase-3 submodes and 36 built-in maps across all 4 gamemode mods.
    /// </summary>
    public static class SuiteCatalog
    {
        public static readonly string[] PropHuntSubModes =
        {
            "Standard",
            "GuessWho",
            "Infected",
            "PropRoulette",
            "Doppelganger",
            "TagSwap",
            "FreezeTag",
            "HunterRevenge",
            "StormRoyale",
            "WispHunt"
        };

        public static readonly string[] PropHuntMaps =
        {
            "TavernCourtyard",
            "BlackForestOutpost",
            "VikingMeadhall",
            "MountainKeep",
            "DvergrDockyard",
            "AshlandsCitadel",
            "MistlandsLibrary",
            "SunkenCryptCourtyard",
            "DeepNorthMeadhall"
        };

        public static readonly string[] TttSubModes =
        {
            "ClassicTtt",
            "JackalHunt",
            "Murder",
            "Infection",
            "Hunter",
            "Duel"
        };

        public static readonly string[] TttMaps =
        {
            "FjordKeep",
            "MeadhallVillage",
            "DvergrExcavation",
            "DrakkarSkyFleet",
            "AshlandsCitadel",
            "MistlandsSanctum",
            "DeepNorthBastion",
            "SunkenCatacombs"
        };

        public static readonly string[] FloodSubModes =
        {
            "ClassicFlood",
            "TeamFlood",
            "DrakkarWars",
            "PracticeDockyard",
            "RagnarokArmada"
        };

        public static readonly string[] FloodBasinMaps =
        {
            "MeadhallBasin",
            "DvergrAtoll",
            "AshlandsCaldera",
            "DeepNorthIceFjord",
            "SunkenSwampCrypts",
            "PlainsFulingLagoon"
        };

        public static readonly string[] FloodShipClasses =
        {
            "Drakkar",
            "Karve",
            "Longship"
        };

        public static readonly string[] DeathrunSubModes =
        {
            "LokisGauntlet",
            "DraugrSiege",
            "KnockbackDerby",
            "RunicSpleef",
            "HotPotato"
        };

        public static readonly string[] DeathrunGauntletMaps =
        {
            "BifrostRun",
            "AshlandsForgeRun",
            "DeepNorthGlacierRun",
            "MistlandsSpireRun",
            "SunkenCryptRun"
        };

        public static readonly string[] DeathrunSiegeMaps =
        {
            "MeadhallHoldout",
            "AshlandsCharredBastion",
            "MistlandsDvergrKeep",
            "DeepNorthFrosthold"
        };

        public static readonly string[] DeathrunSkyGridMaps =
        {
            "GlacierDerbyGrid",
            "AshlandsMagmaDonut",
            "BifrostIslandPads",
            "DeepNorthShatterRink"
        };

        public static readonly string[] DeathrunAllMaps =
            DeathrunGauntletMaps
                .Concat(DeathrunSiegeMaps)
                .Concat(DeathrunSkyGridMaps)
                .ToArray();

        /// <summary>
        /// Total canonical maps across all 4 gamemodes (9 + 8 + 6 + 13 = 36).
        /// </summary>
        public static int TotalCanonicalMapCount =>
            PropHuntMaps.Length + TttMaps.Length + FloodBasinMaps.Length + DeathrunAllMaps.Length;

        public static bool IsOceanSubMode(string modId, string subMode)
        {
            return string.Equals(modId, "Flood", StringComparison.OrdinalIgnoreCase) &&
                   PartyVoteGenerator.IsFloodShipSubMode(subMode);
        }

        public static string[] GetValidArenasForSubMode(string modId, string subMode)
        {
            if (string.Equals(modId, "PropHunt", StringComparison.OrdinalIgnoreCase))
            {
                return (string[])PropHuntMaps.Clone();
            }

            if (string.Equals(modId, "TTT", StringComparison.OrdinalIgnoreCase))
            {
                return (string[])TttMaps.Clone();
            }

            if (string.Equals(modId, "Flood", StringComparison.OrdinalIgnoreCase))
            {
                return PartyVoteGenerator.IsFloodShipSubMode(subMode)
                    ? (string[])FloodShipClasses.Clone()
                    : (string[])FloodBasinMaps.Clone();
            }

            if (string.Equals(modId, "Deathrun", StringComparison.OrdinalIgnoreCase))
            {
                if (string.Equals(subMode, "DraugrSiege", StringComparison.OrdinalIgnoreCase))
                {
                    return (string[])DeathrunSiegeMaps.Clone();
                }

                if (PartyVoteGenerator.IsSkyGridSubMode(subMode))
                {
                    return (string[])DeathrunSkyGridMaps.Clone();
                }

                return (string[])DeathrunGauntletMaps.Clone();
            }

            return Array.Empty<string>();
        }
    }

    public sealed class SimulatedPlayer
    {
        public ulong SteamId64 { get; set; }
        public string RawSteamId { get; set; } = string.Empty;
        public string DisplayName { get; set; } = string.Empty;
        public bool IsBot { get; set; }
        public bool Connected { get; set; } = true;
    }

    /// <summary>
    /// Wraps one of the 4 REAL mod PartyHubBridge adapters with cross-mod mutex enforcement
    /// (using the real FloodCrossModMutex and DeathrunCrossModMutex for Flood &amp; Deathrun, and the
    /// exact ValheimPartyMods.ActiveGamemode contract for PropHunt &amp; TTT).
    /// </summary>
    public sealed class SimulatedGamemodeProvider
    {
        private readonly object _sync = new object();
        private bool _active;
        private bool _registered;
        private string _activeSubMode = string.Empty;
        private string _activeArena = string.Empty;
        private int _targetRounds = 1;
        private int _completedRounds;

        public string ModId { get; }
        public string DisplayName { get; }
        public string Version { get; }
        public string MenuKey { get; }
        public string[] SubModes { get; }
        public string[] Arenas { get; }

        public int StartCallCount { get; private set; }
        public int StopCallCount { get; private set; }
        public int RejectedMutexCount { get; private set; }
        public string LastStopReason { get; private set; } = string.Empty;
        public IDictionary<string, object>? LastStartSpec { get; private set; }
        public string ActiveSubMode => _activeSubMode;
        public string ActiveArena => _activeArena;
        public int TargetRounds => _targetRounds;
        public int CompletedRounds => _completedRounds;

        public bool IsActive
        {
            get
            {
                lock (_sync)
                {
                    return _active && IsMutexOwnedBySelf();
                }
            }
        }

        public bool IsRegistered => _registered;

        public bool IsCurrentLegOcean =>
            _active && SuiteCatalog.IsOceanSubMode(ModId, _activeSubMode);

        private SimulatedGamemodeProvider(
            string modId,
            string displayName,
            string version,
            string menuKey,
            string[] subModes,
            string[] arenas)
        {
            ModId = modId;
            DisplayName = displayName;
            Version = version;
            MenuKey = menuKey;
            SubModes = subModes;
            Arenas = arenas;
        }

        public static SimulatedGamemodeProvider CreatePropHunt() =>
            new SimulatedGamemodeProvider(
                ValheimPropHunt.Core.PartyHubBridge.ModId,
                "Prop Hunt",
                "1.7.0",
                "F4",
                SuiteCatalog.PropHuntSubModes,
                SuiteCatalog.PropHuntMaps);

        public static SimulatedGamemodeProvider CreateTtt() =>
            new SimulatedGamemodeProvider(
                ValheimTTT.Core.PartyHubBridge.ModId,
                "Trouble in Valheim (TTT)",
                "3.6.0",
                "F6",
                SuiteCatalog.TttSubModes,
                SuiteCatalog.TttMaps);

        public static SimulatedGamemodeProvider CreateFlood() =>
            new SimulatedGamemodeProvider(
                ValheimFlood.Core.PartyHubBridge.ModId,
                "Valheim Flood & Drakkar Wars",
                FloodConstants.PluginVersion,
                "F7",
                SuiteCatalog.FloodSubModes,
                SuiteCatalog.FloodBasinMaps);

        public static SimulatedGamemodeProvider CreateDeathrun() =>
            new SimulatedGamemodeProvider(
                ValheimDeathrun.Core.PartyHubBridge.ModId,
                "Valheim Deathrun, Siege & Derby",
                DeathrunConstants.PluginVersion,
                "F8",
                SuiteCatalog.DeathrunSubModes,
                SuiteCatalog.DeathrunAllMaps);

        public void Register()
        {
            Func<string[]> getArenas = () => (string[])Arenas.Clone();
            Func<IDictionary<string, object>, bool> startLeg = StartLegServer;
            Action<string> stopLeg = StopLegServer;
            Func<bool> isActive = () => IsActive;

            switch (ModId)
            {
                case "PropHunt":
                    ValheimPropHunt.Core.PartyHubBridge.Register(
                        DisplayName, Version, MenuKey, SubModes, getArenas, startLeg, stopLeg, isActive);
                    break;
                case "TTT":
                    ValheimTTT.Core.PartyHubBridge.Register(
                        DisplayName, Version, MenuKey, SubModes, getArenas, startLeg, stopLeg, isActive);
                    break;
                case "Flood":
                    ValheimFlood.Core.PartyHubBridge.Register(
                        DisplayName, Version, MenuKey, SubModes, getArenas, startLeg, stopLeg, isActive);
                    break;
                case "Deathrun":
                    ValheimDeathrun.Core.PartyHubBridge.Register(
                        DisplayName, Version, MenuKey, SubModes, getArenas, startLeg, stopLeg, isActive);
                    break;
                default:
                    throw new InvalidOperationException("Unsupported ModId: " + ModId);
            }

            _registered = true;
        }

        public void Unregister()
        {
            if (IsActive)
            {
                StopLegServer("UnregisterCleanup");
            }

            switch (ModId)
            {
                case "PropHunt":
                    ValheimPropHunt.Core.PartyHubBridge.Unregister();
                    break;
                case "TTT":
                    ValheimTTT.Core.PartyHubBridge.Unregister();
                    break;
                case "Flood":
                    ValheimFlood.Core.PartyHubBridge.Unregister();
                    break;
                case "Deathrun":
                    ValheimDeathrun.Core.PartyHubBridge.Unregister();
                    break;
            }

            _registered = false;
        }

        public bool StartLegServer(IDictionary<string, object> spec)
        {
            lock (_sync)
            {
                if (!TryAcquireMutex())
                {
                    RejectedMutexCount++;
                    return false;
                }

                string subMode = spec != null && spec.TryGetValue("SubMode", out object? sm) && sm != null
                    ? sm.ToString() ?? string.Empty
                    : (SubModes.Length > 0 ? SubModes[0] : string.Empty);
                string arena = spec != null && spec.TryGetValue("Arena", out object? ar) && ar != null
                    ? ar.ToString() ?? string.Empty
                    : string.Empty;
                int rounds = 1;
                if (spec != null && spec.TryGetValue("Rounds", out object? rd) && rd != null)
                {
                    rounds = Convert.ToInt32(rd);
                }

                if (rounds < 1) rounds = 1;

                string[] validArenas = SuiteCatalog.GetValidArenasForSubMode(ModId, subMode);
                if (string.IsNullOrWhiteSpace(arena) ||
                    string.Equals(arena, "Random", StringComparison.OrdinalIgnoreCase) ||
                    !PartyVoteGenerator.IsArenaAllowedForLeg(ModId, subMode, arena))
                {
                    arena = validArenas.Length > 0 ? validArenas[0] : (Arenas.Length > 0 ? Arenas[0] : "DefaultArena");
                }

                _active = true;
                _activeSubMode = subMode;
                _activeArena = arena;
                _targetRounds = rounds;
                _completedRounds = 0;
                StartCallCount++;
                LastStartSpec = spec != null
                    ? new Dictionary<string, object>(spec, StringComparer.OrdinalIgnoreCase)
                    : null;
                return true;
            }
        }

        public void StopLegServer(string reason)
        {
            lock (_sync)
            {
                StopCallCount++;
                LastStopReason = reason ?? string.Empty;
                _active = false;
                ReleaseMutexIfOwned();
            }
        }

        /// <summary>
        /// Simulates an external host /stop or provider-side abort mid-leg, releasing its mutex.
        /// </summary>
        public void ForceExternalAbort(string reason = "ExternalHostStop")
        {
            StopLegServer(reason);
        }

        /// <summary>
        /// Builds a real mod-formatted RoundCompleted payload through the mod's own PartyHubBridge
        /// and publishes it on the shared AppDomain bus. Releases the mutex when isLegComplete is true.
        /// </summary>
        public IDictionary<string, object> CompleteRoundAndPublish(
            int roundIndex,
            int targetRounds,
            bool isLegComplete,
            IReadOnlyList<SimulatedPlayer> participants,
            Random rng,
            bool releaseMutexOnLegComplete = true)
        {
            var playerEntries = BuildPlayerEntries(participants, rng);
            IDictionary<string, object> payload;

            switch (ModId)
            {
                case "PropHunt":
                    payload = ValheimPropHunt.Core.PartyHubBridge.BuildRoundCompletedPayload(
                        _activeSubMode, _activeArena, roundIndex, targetRounds, isLegComplete, playerEntries);
                    break;
                case "TTT":
                    payload = ValheimTTT.Core.PartyHubBridge.BuildRoundCompletedPayload(
                        _activeSubMode, _activeArena, roundIndex, targetRounds, isLegComplete, playerEntries);
                    break;
                case "Flood":
                    payload = ValheimFlood.Core.PartyHubBridge.BuildRoundCompletedPayload(
                        _activeSubMode, _activeArena, roundIndex, targetRounds, isLegComplete, playerEntries);
                    break;
                case "Deathrun":
                    payload = ValheimDeathrun.Core.PartyHubBridge.BuildRoundCompletedPayload(
                        _activeSubMode, _activeArena, roundIndex, targetRounds, isLegComplete, playerEntries);
                    break;
                default:
                    throw new InvalidOperationException("Unsupported ModId: " + ModId);
            }

            lock (_sync)
            {
                _completedRounds = roundIndex;
                if (isLegComplete && releaseMutexOnLegComplete)
                {
                    _active = false;
                    ReleaseMutexIfOwned();
                }
            }

            PublishPayload(payload);
            return payload;
        }

        public void PublishPayload(IDictionary<string, object> payload)
        {
            switch (ModId)
            {
                case "PropHunt":
                    ValheimPropHunt.Core.PartyHubBridge.PublishRoundCompleted(payload);
                    break;
                case "TTT":
                    ValheimTTT.Core.PartyHubBridge.PublishRoundCompleted(payload);
                    break;
                case "Flood":
                    ValheimFlood.Core.PartyHubBridge.PublishRoundCompleted(payload);
                    break;
                case "Deathrun":
                    ValheimDeathrun.Core.PartyHubBridge.PublishRoundCompleted(payload);
                    break;
            }
        }

        private List<IDictionary<string, object>> BuildPlayerEntries(
            IReadOnlyList<SimulatedPlayer> participants,
            Random rng)
        {
            // Shuffle participants deterministically to assign placements 1..N
            var shuffled = new List<SimulatedPlayer>(participants);
            for (int i = shuffled.Count - 1; i > 0; i--)
            {
                int j = rng.Next(i + 1);
                (shuffled[i], shuffled[j]) = (shuffled[j], shuffled[i]);
            }

            // Pick a human MVP (or any participant if none, though bots are filtered by ledger)
            int mvpIdx = rng.Next(shuffled.Count);
            string[] mvpTitles =
            {
                "Master of Disguise",
                "Sharp-Eyed Sleuth",
                "Admiral of the Fjord",
                "Loki's Bane",
                "Bifrost Champion"
            };
            string chosenMvpTitle = mvpTitles[rng.Next(mvpTitles.Length)];

            var entries = new List<IDictionary<string, object>>(shuffled.Count);
            for (int i = 0; i < shuffled.Count; i++)
            {
                SimulatedPlayer p = shuffled[i];
                int placement = i + 1;
                bool wonRound = placement == 1 || (placement == 2 && rng.Next(4) == 0);
                float rawScore = Math.Max(10f, (shuffled.Count - i) * 100f + rng.Next(0, 95));
                bool isMvp = i == mvpIdx;
                string mvpTitle = isMvp ? chosenMvpTitle : string.Empty;

                IDictionary<string, object> entry = ModId switch
                {
                    "PropHunt" => ValheimPropHunt.Core.PartyHubBridge.BuildPlayerEntry(
                        p.RawSteamId, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle),
                    "TTT" => p.IsBot
                        ? ValheimTTT.Core.PartyHubBridge.BuildPlayerEntry(
                            p.RawSteamId, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle)
                        : ValheimTTT.Core.PartyHubBridge.BuildPlayerEntry(
                            p.SteamId64, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle),
                    "Flood" => p.IsBot
                        ? ValheimFlood.Core.PartyHubBridge.BuildPlayerEntry(
                            p.RawSteamId, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle)
                        : ValheimFlood.Core.PartyHubBridge.BuildPlayerEntry(
                            p.SteamId64, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle),
                    "Deathrun" => p.IsBot
                        ? ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry(
                            p.RawSteamId, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle)
                        : ValheimDeathrun.Core.PartyHubBridge.BuildPlayerEntry(
                            p.SteamId64, p.DisplayName, wonRound, placement, rawScore, isMvp, mvpTitle),
                    _ => throw new InvalidOperationException("Unsupported ModId: " + ModId)
                };

                entries.Add(entry);
            }

            return entries;
        }

        private bool TryAcquireMutex()
        {
            if (ModId == "Flood")
            {
                return FloodCrossModMutex.TryAcquire(out _);
            }

            if (ModId == "Deathrun")
            {
                return DeathrunCrossModMutex.TryAcquire(out _);
            }

            string? current = AppDomain.CurrentDomain.GetData(PartyHubConstants.ActiveGamemodeKey) as string;
            if (!string.IsNullOrWhiteSpace(current) &&
                !string.Equals(current.Trim(), ModId, StringComparison.OrdinalIgnoreCase))
            {
                return false;
            }

            AppDomain.CurrentDomain.SetData(PartyHubConstants.ActiveGamemodeKey, ModId);
            return true;
        }

        private void ReleaseMutexIfOwned()
        {
            if (ModId == "Flood")
            {
                FloodCrossModMutex.ReleaseIfOwned();
                return;
            }

            if (ModId == "Deathrun")
            {
                DeathrunCrossModMutex.ReleaseIfOwned();
                return;
            }

            string? current = AppDomain.CurrentDomain.GetData(PartyHubConstants.ActiveGamemodeKey) as string;
            if (!string.IsNullOrWhiteSpace(current) &&
                string.Equals(current.Trim(), ModId, StringComparison.OrdinalIgnoreCase))
            {
                AppDomain.CurrentDomain.SetData(PartyHubConstants.ActiveGamemodeKey, null);
            }
        }

        private bool IsMutexOwnedBySelf()
        {
            if (ModId == "Flood")
            {
                return FloodCrossModMutex.IsOwnedByFlood();
            }

            if (ModId == "Deathrun")
            {
                return DeathrunCrossModMutex.IsOwnedByDeathrun();
            }

            string? current = AppDomain.CurrentDomain.GetData(PartyHubConstants.ActiveGamemodeKey) as string;
            return !string.IsNullOrWhiteSpace(current) &&
                   string.Equals(current.Trim(), ModId, StringComparison.OrdinalIgnoreCase);
        }
    }

    /// <summary>
    /// Independent oracle ledger mirroring VikingCrownLedger's scoring rules from raw round events
    /// to cross-verify TotalCrowns, RoundWins, MvpCount, BountyCrowns, RoundsPlayed, and bot filtering.
    /// </summary>
    public sealed class OracleCrownLedger
    {
        public sealed class OracleRecord
        {
            public string SteamId { get; set; } = string.Empty;
            public string DisplayName { get; set; } = string.Empty;
            public int TotalCrowns { get; set; }
            public int RoundWins { get; set; }
            public int MvpCount { get; set; }
            public int BountyCrowns { get; set; }
            public int RoundsPlayed { get; set; }
            public float TotalRawScore { get; set; }
            public Dictionary<string, int> CrownsByMod { get; } =
                new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        }

        private readonly Dictionary<string, OracleRecord> _records =
            new Dictionary<string, OracleRecord>(StringComparer.Ordinal);

        public int RoundsPlayed { get; private set; }
        public IReadOnlyDictionary<string, OracleRecord> Records => _records;

        public void RecordRound(
            IDictionary<string, object> rawSummary,
            bool doublePlacementCrowns,
            bool enableLeaderBounty)
        {
            RoundSummaryDto? dto = RoundSummaryDto.FromDictionary(rawSummary);
            if (dto == null)
            {
                return;
            }

            string enteringLeaderId = string.Empty;
            bool leaderEligibleForBounty = false;
            if (enableLeaderBounty && RoundsPlayed >= 1 && _records.Count >= 2 && dto.Players.Count > 0)
            {
                var sorted = _records.Values.ToList();
                sorted.Sort(CompareOracle);
                OracleRecord top = sorted[0];
                if (top.TotalCrowns > 0)
                {
                    enteringLeaderId = top.SteamId;
                    bool participated = false;
                    bool placedFirst = false;
                    foreach (RoundPlayerSummaryDto p in dto.Players)
                    {
                        string norm = VikingCrownLedger.NormalizeSteamId(p.SteamId);
                        if (string.Equals(norm, enteringLeaderId, StringComparison.Ordinal))
                        {
                            participated = true;
                            if (p.Placement == 1 || (p.WonRound && p.Placement <= 1))
                            {
                                placedFirst = true;
                            }
                            break;
                        }
                    }

                    leaderEligibleForBounty = participated && !placedFirst;
                }
            }

            RoundsPlayed++;
            string modId = (dto.ModId ?? string.Empty).Trim();
            var seen = new HashSet<string>(StringComparer.Ordinal);

            foreach (RoundPlayerSummaryDto p in dto.Players)
            {
                string norm = VikingCrownLedger.NormalizeSteamId(p.SteamId);
                if (string.IsNullOrEmpty(norm) || !seen.Add(norm))
                {
                    continue;
                }

                if (!_records.TryGetValue(norm, out OracleRecord? rec))
                {
                    rec = new OracleRecord
                    {
                        SteamId = norm,
                        DisplayName = string.IsNullOrWhiteSpace(p.DisplayName) ? norm : p.DisplayName.Trim()
                    };
                    _records[norm] = rec;
                }
                else if (!string.IsNullOrWhiteSpace(p.DisplayName))
                {
                    rec.DisplayName = p.DisplayName.Trim();
                }

                int baseCrowns;
                if (p.Placement == 1 || (p.WonRound && p.Placement <= 1))
                {
                    baseCrowns = 3;
                }
                else if (p.WonRound || p.Placement == 2 || p.Placement == 3)
                {
                    baseCrowns = 2;
                }
                else
                {
                    baseCrowns = 1;
                }

                int placementCrowns = doublePlacementCrowns ? baseCrowns * 2 : baseCrowns;
                int mvpBonus = p.IsMvp ? 1 : 0;
                int bountyBonus = 0;
                if (leaderEligibleForBounty &&
                    !string.Equals(norm, enteringLeaderId, StringComparison.Ordinal) &&
                    p.Placement == 1)
                {
                    bountyBonus = 1;
                    rec.BountyCrowns++;
                }

                int totalAwarded = placementCrowns + mvpBonus + bountyBonus;
                rec.TotalCrowns += totalAwarded;
                rec.RoundsPlayed++;
                if (p.Placement == 1 || p.WonRound) rec.RoundWins++;
                if (p.IsMvp) rec.MvpCount++;
                rec.TotalRawScore += (!float.IsNaN(p.RawScore) && !float.IsInfinity(p.RawScore)) ? p.RawScore : 0f;

                if (!string.IsNullOrEmpty(modId))
                {
                    rec.CrownsByMod[modId] = (rec.CrownsByMod.TryGetValue(modId, out int prev) ? prev : 0) + totalAwarded;
                }
            }
        }

        private static int CompareOracle(OracleRecord a, OracleRecord b)
        {
            int cmp = b.TotalCrowns.CompareTo(a.TotalCrowns);
            if (cmp != 0) return cmp;
            cmp = b.RoundWins.CompareTo(a.RoundWins);
            if (cmp != 0) return cmp;
            cmp = b.MvpCount.CompareTo(a.MvpCount);
            if (cmp != 0) return cmp;
            cmp = b.TotalRawScore.CompareTo(a.TotalRawScore);
            if (cmp != 0) return cmp;
            return string.Compare(a.SteamId, b.SteamId, StringComparison.Ordinal);
        }
    }
}
