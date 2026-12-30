using System;
using ValheimPartyHub.Core;
using Xunit;

namespace ValheimPartySuite.IntegrationTests.Harness
{
    /// <summary>
    /// Serial xUnit collection guarding process-global AppDomain.CurrentDomain bus slots
    /// ("ValheimPartyMods.ActiveGamemode", "ValheimPartyMods.Providers", "ValheimPartyMods.OnRoundCompleted").
    /// </summary>
    [CollectionDefinition("SharedAppDomainBus", DisableParallelization = true)]
    public sealed class SharedAppDomainBusCollection : ICollectionFixture<SharedAppDomainFixture>
    {
    }

    /// <summary>
    /// Shared collection fixture and deterministic reset helper for AppDomain bus keys.
    /// </summary>
    public sealed class SharedAppDomainFixture : IDisposable
    {
        public SharedAppDomainFixture()
        {
            ClearAppDomainBus();
        }

        public static void ClearAppDomainBus()
        {
            AppDomain.CurrentDomain.SetData(PartyHubConstants.ActiveGamemodeKey, null);
            AppDomain.CurrentDomain.SetData(PartyHubConstants.ProvidersKey, null);
            AppDomain.CurrentDomain.SetData(PartyHubConstants.RoundCompletedKey, null);
        }

        public void Dispose()
        {
            ClearAppDomainBus();
        }
    }
}
