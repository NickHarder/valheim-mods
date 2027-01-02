#nullable disable
using System;
using BepInEx;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using ValheimTrailerDirector.Camera;
using ValheimTrailerDirector.Capture;
using ValheimTrailerDirector.Staging;

namespace ValheimTrailerDirector
{
    [BepInPlugin(PluginGuid, PluginName, PluginVersion)]
    [BepInDependency("com.nharder.valheimprophunt", BepInDependency.DependencyFlags.SoftDependency)]
    [BepInDependency("com.valheimttt.mod", BepInDependency.DependencyFlags.SoftDependency)]
    [BepInDependency("com.nharder.valheimflood", BepInDependency.DependencyFlags.SoftDependency)]
    [BepInDependency("com.nharder.valheimdeathrun", BepInDependency.DependencyFlags.SoftDependency)]
    [BepInDependency("com.nharder.valheimpartyhub", BepInDependency.DependencyFlags.SoftDependency)]
    public sealed class Plugin : BaseUnityPlugin
    {
        public const string PluginGuid = "com.nharder.valheimtrailerdirector";
        public const string PluginName = "Valheim Trailer Director";
        public const string PluginVersion = "1.0.0";

        public static Plugin Instance { get; private set; }
        public static ManualLogSource Log => Instance != null ? Instance.Logger : null;

        private Harmony _harmony;
        private bool _modHudPatchesApplied;

        private void Awake()
        {
            Instance = this;
            Application.runInBackground = true;

            _harmony = new Harmony(PluginGuid);
            _harmony.PatchAll(typeof(Plugin).Assembly);

            AutoWorldBootstrapper.Initialize(this);
            if (AutoWorldBootstrapper.VerifyAnimationsEnabled || AutoWorldBootstrapper.ScreenshotsEnabled)
            {
                AudioListener.volume = 0f;
            }

            TrailerSceneChoreographer.Initialize(this);

            Logger.LogInfo($"{PluginName} v{PluginVersion} loaded (autoShoot={AutoWorldBootstrapper.AutoShootEnabled}, coDirect={AutoWorldBootstrapper.CoDirectEnabled}, verifyAnims={AutoWorldBootstrapper.VerifyAnimationsEnabled}, filter='{AutoWorldBootstrapper.FilterRaw}').");
        }

        private void Start()
        {
            if (!_modHudPatchesApplied && _harmony != null)
            {
                _modHudPatchesApplied = true;
                CinemaCameraRig.PatchModHudSuppressors(_harmony);
                AutoWorldBootstrapper.PatchRuntimeSafetyGuards(_harmony);
            }
        }

        private void Update()
        {
            AutoWorldBootstrapper.Tick(Time.unscaledDeltaTime);
            TrailerSceneChoreographer.Tick(Time.unscaledDeltaTime);
            AudioListenerTap.EnsureAttached();
        }

        private void OnDestroy()
        {
            try
            {
                GpuFfmpegRecorder.Cleanup();
                CinemaCameraRig.Release();
                _harmony?.UnpatchSelf();
            }
            catch (Exception ex)
            {
                Logger.LogWarning($"Cleanup error: {ex.Message}");
            }

            if (Instance == this)
            {
                Instance = null;
            }
        }
    }
}
