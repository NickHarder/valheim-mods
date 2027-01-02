#nullable disable
using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ValheimTrailerDirector.Camera
{
    /// <summary>
    /// Cinema camera rig &amp; global HUD suppression controller for ValheimTrailerDirector.
    /// Overrides <see cref="GameCamera"/> via a low-priority <see cref="GameCamera.UpdateCamera"/> postfix
    /// (without touching player physics), syncs <see cref="GameCamera.m_skyCamera"/> and
    /// <see cref="GameCamera.m_listner"/> for 3D spatial camera-perspective audio, and cleanly suppresses/restores
    /// vanilla + all 5 mod HUD overlays.
    /// </summary>
    public static class CinemaCameraRig
    {
        private enum ShotMode
        {
            None = 0,
            Spline = 1,
            Orbit = 2,
            Follow = 3,
            StaticLook = 4
        }

        private struct SavedCanvasState
        {
            public Canvas Canvas;
            public bool OriginalEnabled;
        }

        private struct ModHudPatchTarget
        {
            public string TypeFullName;
            public string[] MethodNames;
        }

        private static readonly string[] SuppressedHudNameTokens =
        {
            "PropHuntHud",
            "TttHud",
            "PartyHud"
        };

        private static readonly ModHudPatchTarget[] ModHudPatchTargets =
        {
            new ModHudPatchTarget { TypeFullName = "ValheimFlood.UI.FloodHudOverlay", MethodNames = new[] { "OnGuiDraw" } },
            new ModHudPatchTarget { TypeFullName = "ValheimDeathrun.UI.DeathrunHudOverlay", MethodNames = new[] { "OnGuiDraw" } },
            new ModHudPatchTarget { TypeFullName = "ValheimTTT.UI.TttHudOverlay", MethodNames = new[] { "OnGUI", "OnGuiDraw" } },
            new ModHudPatchTarget { TypeFullName = "ValheimPartyHub.UI.PartyIntermissionHud", MethodNames = new[] { "OnGuiDraw" } },
            new ModHudPatchTarget { TypeFullName = "ValheimPropHunt.UI.PropHuntHud", MethodNames = new[] { "UpdateHud", "OnGuiDraw" } }
        };

        private const float HudSweepIntervalSec = 0.35f;

        private static bool _active;
        private static bool _suppressAllHuds;
        private static bool _suppressPostFxBlur;
        private static bool _suppressStaminaBar;
        private static bool _modHudsPatched;
        private static bool _postFxPatched;

        // Cached reflection handles for CameraEffects.m_postProcessing -> profile -> depthOfField / motionBlur
        private static bool _postFxReflectionResolved;
        private static FieldInfo _camFxPostProcessingField;
        private static FieldInfo _postBehProfileField;
        private static PropertyInfo _postBehProfileProp;
        private static FieldInfo _profileDofField;
        private static PropertyInfo _profileDofProp;
        private static FieldInfo _profileMotionBlurField;
        private static PropertyInfo _profileMotionBlurProp;
        private static PropertyInfo _dofEnabledProp;
        private static PropertyInfo _motionBlurEnabledProp;
        private static CameraEffects _cachedCameraEffects;

        // Saved vanilla camera FOV for clean restoration
        private static bool _hasSavedVanillaFov;
        private static float _savedVanillaFov = 65f;

        // Saved HUD states for clean restoration
        private static bool _hasSavedMessageHudAlpha;
        private static float _savedMessageHudAlpha = 1f;
        private static CanvasGroup _savedMessageHudCanvasGroup;
        private static bool _hasSavedHudRootActive;
        private static bool _savedHudRootActive;
        private static bool _hasSavedEnemyHudActive;
        private static bool _savedEnemyHudActive;
        private static bool _hasSavedChatWindowActive;
        private static bool _savedChatWindowActive;
        private static bool _hasSavedSmallMapActive;
        private static bool _savedSmallMapActive;
        private static bool _hasSavedLargeMapActive;
        private static bool _savedLargeMapActive;
        private static float _lastHudSweepUnscaledTime = -100f;

        private static readonly Dictionary<int, SavedCanvasState> SavedCanvases =
            new Dictionary<int, SavedCanvasState>(16);

        // Active shot parameters
        private static ShotMode _shotMode = ShotMode.None;
        private static float _shotElapsed;
        private static float _shotDuration = 1f;
        private static float _fovStart = 46f;
        private static float _fovEnd = 42f;
        private static float _swayAmplitude;
        private static float _lookHeightOffset = 1.2f;

        // Spline state
        private static Vector3[] _splinePoints;
        private static Vector3[] _splineLookTargets;

        // Orbit state
        private static Func<Vector3> _centerProvider;
        private static float _radiusStart;
        private static float _radiusEnd;
        private static float _heightStart;
        private static float _heightEnd;
        private static float _startYawDeg;
        private static float _sweepYawDeg;

        // Follow state
        private static Func<Vector3> _targetProvider;
        private static Vector3 _worldOffsetStart;
        private static Vector3 _worldOffsetEnd;

        // Static look state
        private static Vector3 _staticPos;
        private static Func<Vector3> _lookProvider;

        // Fallback & diagnostics
        private static Vector3 _lastValidTarget = Vector3.zero;
        private static Vector3 _currentPosition = Vector3.zero;
        private static Quaternion _currentRotation = Quaternion.identity;
        private static float _currentFov = 46f;

        public static bool Active
        {
            get => _active;
            set
            {
                if (_active == value)
                {
                    return;
                }

                _active = value;
                if (value)
                {
                    CaptureVanillaFovIfNeeded(GameCamera.instance);
                }
            }
        }

        public static bool SuppressAllHuds
        {
            get => _suppressAllHuds;
            set
            {
                if (_suppressAllHuds == value)
                {
                    return;
                }

                _suppressAllHuds = value;
                if (value)
                {
                    ApplyHudSuppression(forceCanvasSweep: true);
                }
                else
                {
                    RestoreAllHuds();
                }
            }
        }

        public static bool SuppressPostFxBlur
        {
            get => _suppressPostFxBlur;
            set
            {
                _suppressPostFxBlur = value;
                if (value)
                {
                    EnforcePostFxBlurSuppression(ResolveCameraEffects());
                }
            }
        }

        public static bool SuppressStaminaBar
        {
            get => _suppressStaminaBar;
            set
            {
                _suppressStaminaBar = value;
                if (value)
                {
                    EnforceStaminaBarSuppression();
                }
            }
        }

        public static Vector3 CurrentPosition => _currentPosition;

        public static Quaternion CurrentRotation => _currentRotation;

        public static float CurrentFov => _currentFov;

        public static float ShotElapsedSec => _shotElapsed;

        public static float ShotDurationSec => _shotDuration;

        public static bool IsShotComplete => _active && _shotDuration > 0f && _shotElapsed >= _shotDuration;

        public static void PatchModHudSuppressors(Harmony harmony)
        {
            if (harmony == null)
            {
                return;
            }

            PatchCameraEffectsPostFxLock(harmony);

            if (_modHudsPatched)
            {
                return;
            }

            _modHudsPatched = true;

            MethodInfo prefixMethod = typeof(CinemaCameraRig).GetMethod(
                nameof(SuppressModHudPrefix),
                BindingFlags.Static | BindingFlags.NonPublic);

            if (prefixMethod == null)
            {
                return;
            }

            HarmonyMethod prefix = new HarmonyMethod(prefixMethod);
            Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();

            for (int t = 0; t < ModHudPatchTargets.Length; t++)
            {
                string typeFullName = ModHudPatchTargets[t].TypeFullName;
                string[] methodNames = ModHudPatchTargets[t].MethodNames;
                Type targetType = FindLoadedType(assemblies, typeFullName);
                if (targetType == null)
                {
                    continue;
                }

                for (int m = 0; m < methodNames.Length; m++)
                {
                    try
                    {
                        MethodInfo mi = targetType.GetMethod(
                            methodNames[m],
                            BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance);

                        if (mi == null)
                        {
                            continue;
                        }

                        harmony.Patch(mi, prefix: prefix);
                        Debug.Log("[ValheimTrailerDirector] Patched HUD suppressor: " + typeFullName + "." + methodNames[m]);
                    }
                    catch (Exception ex)
                    {
                        Debug.LogWarning("[ValheimTrailerDirector] Skipping HUD patch " + typeFullName + "." + methodNames[m] + ": " + ex.Message);
                    }
                }
            }
        }

        public static void SetSplineShot(
            Vector3[] controlPoints,
            Vector3[] lookTargets,
            float durationSec,
            float fovStart = 46f,
            float fovEnd = 42f,
            float swayAmplitude = 0.04f)
        {
            if (controlPoints == null || controlPoints.Length == 0)
            {
                Debug.LogWarning("[ValheimTrailerDirector] SetSplineShot ignored: controlPoints empty.");
                return;
            }

            CaptureVanillaFovIfNeeded(GameCamera.instance);
            _splinePoints = (Vector3[])controlPoints.Clone();
            _splineLookTargets = (lookTargets != null && lookTargets.Length > 0)
                ? (Vector3[])lookTargets.Clone()
                : null;
            _shotDuration = Mathf.Max(0.05f, durationSec);
            _shotElapsed = 0f;
            _fovStart = Mathf.Clamp(fovStart, 15f, 110f);
            _fovEnd = Mathf.Clamp(fovEnd, 15f, 110f);
            _swayAmplitude = Mathf.Max(0f, swayAmplitude);
            _shotMode = ShotMode.Spline;
            _active = true;
        }

        public static void SetOrbitShot(
            Func<Vector3> centerProvider,
            float radiusStart,
            float radiusEnd,
            float heightStart,
            float heightEnd,
            float startYawDeg,
            float sweepYawDeg,
            float durationSec,
            float fov = 44f,
            float lookHeightOffset = 1.3f)
        {
            CaptureVanillaFovIfNeeded(GameCamera.instance);
            _centerProvider = centerProvider;
            _radiusStart = radiusStart;
            _radiusEnd = radiusEnd;
            _heightStart = heightStart;
            _heightEnd = heightEnd;
            _startYawDeg = startYawDeg;
            _sweepYawDeg = sweepYawDeg;
            _shotDuration = Mathf.Max(0.05f, durationSec);
            _shotElapsed = 0f;
            _fovStart = Mathf.Clamp(fov, 15f, 110f);
            _fovEnd = _fovStart;
            _lookHeightOffset = lookHeightOffset;
            _swayAmplitude = 0f;
            _shotMode = ShotMode.Orbit;
            _active = true;
        }

        public static void SetFollowShot(
            Func<Vector3> targetProvider,
            Vector3 worldOffsetStart,
            Vector3 worldOffsetEnd,
            float durationSec,
            float fov = 45f,
            float lookHeightOffset = 1.2f,
            float swayAmplitude = 0.06f)
        {
            CaptureVanillaFovIfNeeded(GameCamera.instance);
            _targetProvider = targetProvider;
            _worldOffsetStart = worldOffsetStart;
            _worldOffsetEnd = worldOffsetEnd;
            _shotDuration = Mathf.Max(0.05f, durationSec);
            _shotElapsed = 0f;
            _fovStart = Mathf.Clamp(fov, 15f, 110f);
            _fovEnd = _fovStart;
            _lookHeightOffset = lookHeightOffset;
            _swayAmplitude = Mathf.Max(0f, swayAmplitude);
            _shotMode = ShotMode.Follow;
            _active = true;
        }

        public static void SetStaticLookShot(
            Vector3 pos,
            Func<Vector3> lookProvider,
            float fovStart = 46f,
            float fovEnd = 40f,
            float durationSec = 5f)
        {
            CaptureVanillaFovIfNeeded(GameCamera.instance);
            _staticPos = pos;
            _lookProvider = lookProvider;
            _shotDuration = Mathf.Max(0.05f, durationSec);
            _shotElapsed = 0f;
            _fovStart = Mathf.Clamp(fovStart, 15f, 110f);
            _fovEnd = Mathf.Clamp(fovEnd, 15f, 110f);
            _swayAmplitude = 0f;
            _shotMode = ShotMode.StaticLook;
            _active = true;
        }

        public static void Release()
        {
            _active = false;
            _shotMode = ShotMode.None;
            _splinePoints = null;
            _splineLookTargets = null;
            _centerProvider = null;
            _targetProvider = null;
            _lookProvider = null;

            GameCamera cam = GameCamera.instance;
            if (_hasSavedVanillaFov && cam != null)
            {
                if (cam.m_camera != null)
                {
                    cam.m_camera.fieldOfView = _savedVanillaFov;
                }

                if (cam.m_skyCamera != null)
                {
                    cam.m_skyCamera.fieldOfView = _savedVanillaFov;
                }

                cam.m_fov = _savedVanillaFov;
            }

            _hasSavedVanillaFov = false;
            SuppressAllHuds = false;
            SuppressPostFxBlur = false;
            SuppressStaminaBar = false;
        }

        internal static void ApplyCameraPostfix(GameCamera cam)
        {
            if (_suppressPostFxBlur)
            {
                EnforcePostFxBlurSuppression(cam != null ? (cam.GetComponent<CameraEffects>() ?? ResolveCameraEffects()) : ResolveCameraEffects());
            }

            if (_suppressStaminaBar)
            {
                EnforceStaminaBarSuppression();
            }

            if (_suppressAllHuds)
            {
                ApplyHudSuppression(forceCanvasSweep: false);
            }

            if (!_active || cam == null || _shotMode == ShotMode.None)
            {
                return;
            }

            CaptureVanillaFovIfNeeded(cam);

            float dt = Time.unscaledDeltaTime;
            if (dt > 0f && dt < 0.5f)
            {
                _shotElapsed += dt;
            }

            float t = _shotDuration > 0f ? Mathf.Clamp01(_shotElapsed / _shotDuration) : 1f;

            if (!EvaluateShot(t, _shotElapsed, out Vector3 pos, out Vector3 lookTarget, out float fov))
            {
                return;
            }

            if (!IsFinite(pos) || !IsFinite(lookTarget))
            {
                return;
            }

            Vector3 forward = lookTarget - pos;
            if (forward.sqrMagnitude < 1e-6f)
            {
                forward = cam.transform.forward;
                if (forward.sqrMagnitude < 1e-6f)
                {
                    forward = Vector3.forward;
                }
            }

            Quaternion rot = Quaternion.LookRotation(forward.normalized, Vector3.up);

            if (_swayAmplitude > 0f)
            {
                float rollDeg = Mathf.Sin(_shotElapsed * 1.13f) * (_swayAmplitude * 6.5f);
                rot = rot * Quaternion.Euler(0f, 0f, rollDeg);
            }

            _currentPosition = pos;
            _currentRotation = rot;
            _currentFov = fov;

            cam.transform.position = pos;
            cam.transform.rotation = rot;

            if (cam.m_camera != null)
            {
                cam.m_camera.fieldOfView = fov;
            }

            if (cam.m_skyCamera != null)
            {
                cam.m_skyCamera.transform.rotation = rot;
                cam.m_skyCamera.fieldOfView = fov;
            }

            if (cam.m_listner != null)
            {
                cam.m_listner.transform.position = pos;
                cam.m_listner.transform.rotation = rot;
            }
        }

        private static bool EvaluateShot(float t, float elapsed, out Vector3 pos, out Vector3 lookTarget, out float fov)
        {
            pos = _currentPosition;
            lookTarget = _lastValidTarget;
            fov = Mathf.Lerp(_fovStart, _fovEnd, t);

            switch (_shotMode)
            {
                case ShotMode.Spline:
                {
                    if (_splinePoints == null || _splinePoints.Length == 0)
                    {
                        return false;
                    }

                    pos = EvaluateCatmullRom(_splinePoints, t);
                    if (_splineLookTargets != null && _splineLookTargets.Length > 0)
                    {
                        lookTarget = EvaluateCatmullRom(_splineLookTargets, t);
                    }
                    else
                    {
                        float lookAheadT = Mathf.Clamp01(t + 0.05f);
                        Vector3 ahead = EvaluateCatmullRom(_splinePoints, lookAheadT);
                        lookTarget = (ahead - pos).sqrMagnitude > 1e-4f
                            ? ahead
                            : pos + Vector3.forward * 5f;
                    }

                    pos += ComputeHandheldSway(pos, lookTarget, elapsed, _swayAmplitude);
                    return true;
                }

                case ShotMode.Orbit:
                {
                    Vector3 center = SafeInvokeProvider(_centerProvider, _lastValidTarget);
                    _lastValidTarget = center;

                    float radius = Mathf.Lerp(_radiusStart, _radiusEnd, t);
                    float height = Mathf.Lerp(_heightStart, _heightEnd, t);
                    float yawRad = (_startYawDeg + _sweepYawDeg * t) * Mathf.Deg2Rad;

                    pos = center + new Vector3(Mathf.Sin(yawRad) * radius, height, Mathf.Cos(yawRad) * radius);
                    lookTarget = center + Vector3.up * _lookHeightOffset;
                    return true;
                }

                case ShotMode.Follow:
                {
                    Vector3 target = SafeInvokeProvider(_targetProvider, _lastValidTarget);
                    _lastValidTarget = target;

                    Vector3 offset = Vector3.Lerp(_worldOffsetStart, _worldOffsetEnd, t);
                    lookTarget = target + Vector3.up * _lookHeightOffset;
                    pos = target + offset;
                    pos += ComputeHandheldSway(pos, lookTarget, elapsed, _swayAmplitude);
                    return true;
                }

                case ShotMode.StaticLook:
                {
                    pos = _staticPos;
                    lookTarget = SafeInvokeProvider(_lookProvider, _staticPos + Vector3.forward * 10f);
                    _lastValidTarget = lookTarget;
                    return true;
                }

                default:
                    return false;
            }
        }

        private static Vector3 EvaluateCatmullRom(Vector3[] points, float t)
        {
            int count = points.Length;
            if (count == 1)
            {
                return points[0];
            }

            if (count == 2)
            {
                return Vector3.Lerp(points[0], points[1], t);
            }

            float scaled = Mathf.Clamp01(t) * (count - 1);
            int seg = Mathf.Min(Mathf.FloorToInt(scaled), count - 2);
            float u = scaled - seg;

            Vector3 p0 = points[Mathf.Max(0, seg - 1)];
            Vector3 p1 = points[seg];
            Vector3 p2 = points[seg + 1];
            Vector3 p3 = points[Mathf.Min(count - 1, seg + 2)];

            float u2 = u * u;
            float u3 = u2 * u;

            return 0.5f * (
                (2f * p1) +
                (-p0 + p2) * u +
                (2f * p0 - 5f * p1 + 4f * p2 - p3) * u2 +
                (-p0 + 3f * p1 - 3f * p2 + p3) * u3);
        }

        private static Vector3 ComputeHandheldSway(Vector3 pos, Vector3 lookTarget, float elapsed, float amplitude)
        {
            if (amplitude <= 0f)
            {
                return Vector3.zero;
            }

            Vector3 fwd = lookTarget - pos;
            if (fwd.sqrMagnitude < 1e-6f)
            {
                fwd = Vector3.forward;
            }
            else
            {
                fwd.Normalize();
            }

            Vector3 right = Vector3.Cross(Vector3.up, fwd);
            if (right.sqrMagnitude < 1e-6f)
            {
                right = Vector3.right;
            }
            else
            {
                right.Normalize();
            }

            Vector3 up = Vector3.Cross(fwd, right).normalized;

            float sx = (Mathf.Sin(elapsed * 1.7f) + 0.5f * Mathf.Sin(elapsed * 3.1f)) * amplitude;
            float sy = (Mathf.Cos(elapsed * 1.3f) + 0.4f * Mathf.Cos(elapsed * 2.6f)) * (amplitude * 0.7f);
            return right * sx + up * sy;
        }

        private static Vector3 SafeInvokeProvider(Func<Vector3> provider, Vector3 fallback)
        {
            if (provider == null)
            {
                return fallback;
            }

            try
            {
                Vector3 v = provider();
                return IsFinite(v) ? v : fallback;
            }
            catch
            {
                return fallback;
            }
        }

        private static void CaptureVanillaFovIfNeeded(GameCamera cam)
        {
            if (_hasSavedVanillaFov || cam == null)
            {
                return;
            }

            if (cam.m_camera != null && cam.m_camera.fieldOfView > 10f)
            {
                _savedVanillaFov = cam.m_camera.fieldOfView;
                _hasSavedVanillaFov = true;
            }
            else if (cam.m_fov > 10f)
            {
                _savedVanillaFov = cam.m_fov;
                _hasSavedVanillaFov = true;
            }
        }

        private static void ApplyHudSuppression(bool forceCanvasSweep)
        {
            // Never toggle Hud.m_userHidden = true here: Valheim 1.0.32's MessageHud.Update()
            // invokes MessageHud.HideAll() every frame when m_userHidden is true, triggering a
            // vanilla ArgumentOutOfRangeException spam loop when messages are queued.
            // Hiding m_rootObject + MessageHud CanvasGroup alpha suppresses the full HUD cleanly.
            Hud hud = Hud.instance;
            if (hud != null)
            {
                if (hud.m_rootObject != null)
                {
                    if (!_hasSavedHudRootActive)
                    {
                        _savedHudRootActive = hud.m_rootObject.activeSelf;
                        _hasSavedHudRootActive = true;
                    }

                    if (hud.m_rootObject.activeSelf)
                    {
                        hud.m_rootObject.SetActive(false);
                    }
                }
            }

            MessageHud messageHud = MessageHud.instance;
            if (messageHud != null)
            {
                try
                {
                    CanvasGroup cg = messageHud.GetComponent<CanvasGroup>();
                    if (cg == null)
                    {
                        cg = messageHud.gameObject.AddComponent<CanvasGroup>();
                    }

                    if (!_hasSavedMessageHudAlpha)
                    {
                        _savedMessageHudCanvasGroup = cg;
                        _savedMessageHudAlpha = cg.alpha;
                        _hasSavedMessageHudAlpha = true;
                    }

                    if (cg.alpha > 0.001f)
                    {
                        cg.alpha = 0f;
                    }

                    if (messageHud.m_msgQeue != null && messageHud.m_msgQeue.Count > 0)
                    {
                        messageHud.m_msgQeue.Clear();
                    }

                    if (messageHud.m_messageText != null)
                    {
                        messageHud.m_messageText.text = string.Empty;
                    }

                    if (messageHud.m_messageCenterText != null)
                    {
                        messageHud.m_messageCenterText.text = string.Empty;
                    }
                }
                catch
                {
                    // Non-fatal HUD suppression guard
                }
            }

            EnemyHud enemyHud = EnemyHud.instance;
            if (enemyHud != null && enemyHud.m_hudRoot != null)
            {
                if (!_hasSavedEnemyHudActive)
                {
                    _savedEnemyHudActive = enemyHud.m_hudRoot.activeSelf;
                    _hasSavedEnemyHudActive = true;
                }

                if (enemyHud.m_hudRoot.activeSelf)
                {
                    enemyHud.m_hudRoot.SetActive(false);
                }
            }

            Chat chat = Chat.instance;
            if (chat != null && chat.m_chatWindow != null)
            {
                GameObject chatGo = chat.m_chatWindow.gameObject;
                if (!_hasSavedChatWindowActive)
                {
                    _savedChatWindowActive = chatGo.activeSelf;
                    _hasSavedChatWindowActive = true;
                }

                if (chatGo.activeSelf)
                {
                    chatGo.SetActive(false);
                }
            }

            Minimap minimap = Minimap.instance;
            if (minimap != null)
            {
                if (minimap.m_smallRoot != null)
                {
                    if (!_hasSavedSmallMapActive)
                    {
                        _savedSmallMapActive = minimap.m_smallRoot.activeSelf;
                        _hasSavedSmallMapActive = true;
                    }

                    if (minimap.m_smallRoot.activeSelf)
                    {
                        minimap.m_smallRoot.SetActive(false);
                    }
                }

                if (minimap.m_largeRoot != null)
                {
                    if (!_hasSavedLargeMapActive)
                    {
                        _savedLargeMapActive = minimap.m_largeRoot.activeSelf;
                        _hasSavedLargeMapActive = true;
                    }

                    if (minimap.m_largeRoot.activeSelf)
                    {
                        minimap.m_largeRoot.SetActive(false);
                    }
                }
            }

            float now = Time.unscaledTime;
            if (!forceCanvasSweep && (now - _lastHudSweepUnscaledTime) < HudSweepIntervalSec)
            {
                return;
            }

            _lastHudSweepUnscaledTime = now;

            Canvas[] canvases = UnityEngine.Object.FindObjectsByType<Canvas>(FindObjectsSortMode.None);
            for (int i = 0; i < canvases.Length; i++)
            {
                Canvas c = canvases[i];
                if (c == null)
                {
                    continue;
                }

                if (MatchesSuppressedHudToken(c.gameObject.name))
                {
                    int id = c.GetInstanceID();
                    if (!SavedCanvases.ContainsKey(id))
                    {
                        SavedCanvases[id] = new SavedCanvasState
                        {
                            Canvas = c,
                            OriginalEnabled = c.enabled
                        };
                    }

                    if (c.enabled)
                    {
                        c.enabled = false;
                    }
                }
            }
        }

        private static void RestoreAllHuds()
        {
            if (_hasSavedMessageHudAlpha)
            {
                if (_savedMessageHudCanvasGroup != null)
                {
                    _savedMessageHudCanvasGroup.alpha = _savedMessageHudAlpha;
                }

                _savedMessageHudCanvasGroup = null;
                _hasSavedMessageHudAlpha = false;
            }

            if (_hasSavedHudRootActive)
            {
                if (Hud.instance != null && Hud.instance.m_rootObject != null)
                {
                    Hud.instance.m_rootObject.SetActive(_savedHudRootActive);
                }

                _hasSavedHudRootActive = false;
            }

            if (_hasSavedEnemyHudActive)
            {
                if (EnemyHud.instance != null && EnemyHud.instance.m_hudRoot != null)
                {
                    EnemyHud.instance.m_hudRoot.SetActive(_savedEnemyHudActive);
                }

                _hasSavedEnemyHudActive = false;
            }

            if (_hasSavedChatWindowActive)
            {
                if (Chat.instance != null && Chat.instance.m_chatWindow != null)
                {
                    Chat.instance.m_chatWindow.gameObject.SetActive(_savedChatWindowActive);
                }

                _hasSavedChatWindowActive = false;
            }

            if (_hasSavedSmallMapActive)
            {
                if (Minimap.instance != null && Minimap.instance.m_smallRoot != null)
                {
                    Minimap.instance.m_smallRoot.SetActive(_savedSmallMapActive);
                }

                _hasSavedSmallMapActive = false;
            }

            if (_hasSavedLargeMapActive)
            {
                if (Minimap.instance != null && Minimap.instance.m_largeRoot != null)
                {
                    Minimap.instance.m_largeRoot.SetActive(_savedLargeMapActive);
                }

                _hasSavedLargeMapActive = false;
            }

            foreach (KeyValuePair<int, SavedCanvasState> kvp in SavedCanvases)
            {
                SavedCanvasState state = kvp.Value;
                if (state.Canvas != null)
                {
                    state.Canvas.enabled = state.OriginalEnabled;
                }
            }

            SavedCanvases.Clear();
        }

        private static bool MatchesSuppressedHudToken(string name)
        {
            if (string.IsNullOrEmpty(name))
            {
                return false;
            }

            for (int i = 0; i < SuppressedHudNameTokens.Length; i++)
            {
                if (name.IndexOf(SuppressedHudNameTokens[i], StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    return true;
                }
            }

            return false;
        }

        private static Type FindLoadedType(Assembly[] assemblies, string fullName)
        {
            for (int i = 0; i < assemblies.Length; i++)
            {
                Assembly asm = assemblies[i];
                if (asm == null)
                {
                    continue;
                }

                try
                {
                    Type found = asm.GetType(fullName, throwOnError: false);
                    if (found != null)
                    {
                        return found;
                    }
                }
                catch
                {
                    // Ignore dynamic or unloadable assemblies
                }
            }

            return null;
        }

        private static bool SuppressModHudPrefix()
        {
            return !_suppressAllHuds;
        }

        private static void PatchCameraEffectsPostFxLock(Harmony harmony)
        {
            if (harmony == null || _postFxPatched)
            {
                return;
            }

            _postFxPatched = true;
            try
            {
                MethodInfo updateDof = AccessTools.Method(typeof(CameraEffects), "UpdateDOF");
                if (updateDof == null)
                {
                    Debug.LogWarning("[ValheimTrailerDirector] CameraEffects.UpdateDOF not found; skipping zero-DOF Harmony lock.");
                    return;
                }

                MethodInfo prefixMi = typeof(CinemaCameraRig).GetMethod(
                    nameof(SuppressCameraEffectsDofPrefix),
                    BindingFlags.Static | BindingFlags.NonPublic);
                if (prefixMi == null)
                {
                    return;
                }

                harmony.Patch(updateDof, prefix: new HarmonyMethod(prefixMi));
                Debug.Log("[ValheimTrailerDirector] Patched CameraEffects.UpdateDOF zero-DOF & zero-MotionBlur Harmony lock.");
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[ValheimTrailerDirector] Failed to patch CameraEffects.UpdateDOF: " + ex.Message);
            }
        }

        private static bool SuppressCameraEffectsDofPrefix(CameraEffects __instance)
        {
            if (!_suppressPostFxBlur)
            {
                return true;
            }

            EnforcePostFxBlurSuppression(__instance);
            return false;
        }

        private static CameraEffects ResolveCameraEffects()
        {
            if (_cachedCameraEffects != null)
            {
                return _cachedCameraEffects;
            }

            try
            {
                GameCamera gc = GameCamera.instance;
                if (gc != null)
                {
                    _cachedCameraEffects = gc.GetComponent<CameraEffects>() ?? gc.GetComponentInChildren<CameraEffects>(true);
                }

                if (_cachedCameraEffects == null)
                {
                    CameraEffects[] found = UnityEngine.Object.FindObjectsByType<CameraEffects>(FindObjectsSortMode.None);
                    if (found != null && found.Length > 0)
                    {
                        _cachedCameraEffects = found[0];
                    }
                }
            }
            catch
            {
                // Non-fatal fallback
            }

            return _cachedCameraEffects;
        }

        private static void EnforcePostFxBlurSuppression(CameraEffects camFx)
        {
            if (camFx == null)
            {
                return;
            }

            _cachedCameraEffects = camFx;

            try
            {
                if (!_postFxReflectionResolved)
                {
                    _camFxPostProcessingField = typeof(CameraEffects).GetField(
                        "m_postProcessing",
                        BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    _postFxReflectionResolved = true;
                }

                object postBeh = _camFxPostProcessingField?.GetValue(camFx);
                if (postBeh == null)
                {
                    return;
                }

                Type postBehType = postBeh.GetType();
                if (_postBehProfileField == null && _postBehProfileProp == null)
                {
                    _postBehProfileField = postBehType.GetField("profile", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    _postBehProfileProp = postBehType.GetProperty("profile", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                }

                object profile = _postBehProfileField != null
                    ? _postBehProfileField.GetValue(postBeh)
                    : _postBehProfileProp?.GetValue(postBeh);
                if (profile == null)
                {
                    return;
                }

                Type profileType = profile.GetType();
                if (_profileDofField == null && _profileDofProp == null)
                {
                    _profileDofField = profileType.GetField("depthOfField", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    _profileDofProp = profileType.GetProperty("depthOfField", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                }

                object dofModel = _profileDofField != null
                    ? _profileDofField.GetValue(profile)
                    : _profileDofProp?.GetValue(profile);
                if (dofModel != null)
                {
                    if (_dofEnabledProp == null)
                    {
                        _dofEnabledProp = dofModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                    }

                    if (_dofEnabledProp != null && _dofEnabledProp.CanWrite && _dofEnabledProp.PropertyType == typeof(bool))
                    {
                        _dofEnabledProp.SetValue(dofModel, false);
                    }
                }

                if (_profileMotionBlurField == null && _profileMotionBlurProp == null)
                {
                    _profileMotionBlurField = profileType.GetField("motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                    _profileMotionBlurProp = profileType.GetProperty("motionBlur", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                }

                object mbModel = _profileMotionBlurField != null
                    ? _profileMotionBlurField.GetValue(profile)
                    : _profileMotionBlurProp?.GetValue(profile);
                if (mbModel != null)
                {
                    if (_motionBlurEnabledProp == null)
                    {
                        _motionBlurEnabledProp = mbModel.GetType().GetProperty("enabled", BindingFlags.Public | BindingFlags.Instance);
                    }

                    if (_motionBlurEnabledProp != null && _motionBlurEnabledProp.CanWrite && _motionBlurEnabledProp.PropertyType == typeof(bool))
                    {
                        _motionBlurEnabledProp.SetValue(mbModel, false);
                    }
                }
            }
            catch
            {
                // Ignore transient post-processing profile nulls during scene load
            }
        }

        private static void EnforceStaminaBarSuppression()
        {
            try
            {
                Hud hud = Hud.instance;
                if (hud == null)
                {
                    return;
                }

                object rootObj = hud.m_staminaBar2Root;
                GameObject go = rootObj as GameObject ?? (rootObj as Component)?.gameObject;
                if (go != null && go.activeSelf)
                {
                    go.SetActive(false);
                }
            }
            catch
            {
                // Ignore transient HUD states
            }
        }

        private static bool IsFinite(Vector3 v)
        {
            return !float.IsNaN(v.x) && !float.IsInfinity(v.x) &&
                   !float.IsNaN(v.y) && !float.IsInfinity(v.y) &&
                   !float.IsNaN(v.z) && !float.IsInfinity(v.z);
        }
    }

    [HarmonyPatch(typeof(GameCamera), nameof(GameCamera.UpdateCamera), new[] { typeof(float) })]
    [HarmonyPriority(Priority.Last)]
    internal static class CinemaCameraGameCameraPatch
    {
        [HarmonyPostfix]
        private static void Postfix(GameCamera __instance)
        {
            CinemaCameraRig.ApplyCameraPostfix(__instance);
        }
    }

    [HarmonyPatch(typeof(MessageHud), nameof(MessageHud.UpdateMessage))]
    internal static class CinemaCameraMessageHudPatch
    {
        [HarmonyPrefix]
        private static bool Prefix(MessageHud __instance)
        {
            if (!CinemaCameraRig.SuppressAllHuds || __instance == null)
            {
                return true;
            }

            if (__instance.m_messageText != null)
            {
                __instance.m_messageText.text = string.Empty;
                __instance.m_messageText.CrossFadeAlpha(0f, 0f, true);
            }

            if (__instance.m_messageCenterText != null)
            {
                __instance.m_messageCenterText.text = string.Empty;
                __instance.m_messageCenterText.CrossFadeAlpha(0f, 0f, true);
            }

            return false;
        }
    }

    [HarmonyPatch(typeof(MessageHud), nameof(MessageHud.HideAll))]
    internal static class CinemaCameraMessageHudHideAllPatch
    {
        [HarmonyPrefix]
        private static bool Prefix(MessageHud __instance)
        {
            if (!CinemaCameraRig.SuppressAllHuds)
            {
                return true;
            }

            if (__instance != null)
            {
                if (__instance.m_msgQeue != null && __instance.m_msgQeue.Count > 0)
                {
                    __instance.m_msgQeue.Clear();
                }

                if (__instance.m_messageText != null)
                {
                    __instance.m_messageText.text = string.Empty;
                }

                if (__instance.m_messageCenterText != null)
                {
                    __instance.m_messageCenterText.text = string.Empty;
                }
            }

            return false;
        }
    }

    [HarmonyPatch(typeof(Hud), nameof(Hud.UpdateBlackScreen))]
    internal static class CinemaCameraHudBlackScreenPatch
    {
        [HarmonyPrefix]
        private static bool Prefix(Hud __instance)
        {
            if (!CinemaCameraRig.SuppressAllHuds || __instance == null)
            {
                return true;
            }

            if (__instance.m_loadingScreen != null)
            {
                __instance.m_loadingScreen.alpha = 0f;
                if (__instance.m_loadingScreen.gameObject.activeSelf)
                {
                    __instance.m_loadingScreen.gameObject.SetActive(false);
                }
            }

            return false;
        }
    }
}
