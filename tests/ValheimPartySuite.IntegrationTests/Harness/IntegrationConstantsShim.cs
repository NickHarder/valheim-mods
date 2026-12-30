#if SUITE_INTEGRATION_TESTS
namespace ValheimTTT.Core
{
    /// <summary>
    /// Minimal compile-only shim supplying TttConstants.PluginVersion for the linked
    /// ValheimTTT/Core/PartyHubBridge.cs without pulling in Unity-coupled or full TttModels types.
    /// </summary>
    internal static class TttConstants
    {
        public const string PluginGuid = "com.valheimttt.mod";
        public const string PluginName = "ValheimTTT";
        public const string PluginVersion = "3.6.0";
    }
}
#endif
