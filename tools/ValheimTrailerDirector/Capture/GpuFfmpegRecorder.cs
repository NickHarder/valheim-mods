#nullable disable
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using Debug = UnityEngine.Debug;

namespace ValheimTrailerDirector.Capture
{
    public sealed class TakeCaptureResult
    {
        public string TakeId { get; set; }
        public string Mp4Path { get; set; }
        public string PngPath { get; set; }
        public int FramesWritten { get; set; }
        public float DurationSec { get; set; }
        public float AudioPeakDbFs { get; set; }
        public float AudioRmsDbFs { get; set; }
        public bool Success { get; set; }
        public string Error { get; set; }
    }

    /// <summary>
    /// Wall-clock 30fps 1920x1080 GPU screen recorder using <see cref="ScreenCapture.CaptureScreenshotIntoRenderTexture"/>
    /// + <see cref="AsyncGPUReadback"/> piped into hardware-accelerated macOS VideoToolbox <c>ffmpeg</c>,
    /// paired with realtime <see cref="AudioListenerTap"/> WAV capture and final MP4 mux + contact-sheet PNG extraction.
    /// Never mutates <see cref="Time.timeScale"/> or <see cref="Time.captureFramerate"/>.
    /// </summary>
    public static class GpuFfmpegRecorder
    {
        public const int CaptureWidth = 1920;
        public const int CaptureHeight = 1080;
        public const int CaptureFps = 30;
        private const int FrameByteCount = CaptureWidth * CaptureHeight * 4;
        private const int RingCapacity = 24;
        private const int PendingRepeatRingCapacity = 64;
        private const string DefaultFfmpegPath = "/opt/homebrew/bin/ffmpeg";

        private static readonly object RingLock = new object();
        private static readonly AutoResetEvent FrameReadyEvent = new AutoResetEvent(false);

        // Fixed buffer pool + circular index rings (zero Queue<T>, zero per-frame byte[] allocations)
        private static byte[][] _buffers;
        private static readonly int[] FreeStack = new int[RingCapacity];
        private static int _freeCount;

        private static readonly int[] ReadyRing = new int[RingCapacity];
        private static readonly int[] ReadyRepeatRing = new int[RingCapacity];
        private static int _readyHead;
        private static int _readyTail;
        private static int _readyCount;

        // FIFO ring tracking repeat count for in-flight AsyncGPUReadback requests (main thread only)
        private static readonly int[] PendingRepeatRing = new int[PendingRepeatRingCapacity];
        private static int _pendingRepeatHead;
        private static int _pendingRepeatTail;
        private static int _pendingRepeatCount;

        private static readonly Action<AsyncGPUReadbackRequest> CachedReadbackCallback = OnReadbackComplete;

        private static RenderTexture _captureRt;
        private static MonoBehaviour _activeHost;
        private static Coroutine _captureCoroutine;

        private static volatile bool _isRecording;
        private static volatile bool _acceptingFrames;
        private static volatile bool _writerStopRequested;

        private static string _currentTakeId = string.Empty;
        private static string _outputDir = string.Empty;
        private static string _tempVideoMp4 = string.Empty;
        private static string _tempAudioWav = string.Empty;
        private static bool _recordAudio;

        private static readonly Stopwatch ElapsedStopwatch = new Stopwatch();
        private static int _inFlightReadbacks;
        private static int _framesWritten;
        private static int _droppedFrames;
        private static int _maxObservedRgbByte;

        private static Process _ffmpegProcess;
        private static Stream _ffmpegStdin;
        private static Thread _writerThread;
        private static readonly object StderrLock = new object();
        private static readonly List<string> FfmpegStderrTail = new List<string>(64);
        private static string _writerError = string.Empty;

        private static bool? _flipVerticalOverride;

        public static bool FlipVertical
        {
            get => _flipVerticalOverride ?? ResolveDefaultFlipVertical();
            set => _flipVerticalOverride = value;
        }

        public static bool IsRecording => _isRecording;

        public static string CurrentTakeId => _currentTakeId;

        public static float ElapsedSec => _isRecording ? (float)ElapsedStopwatch.Elapsed.TotalSeconds : 0f;

        public static void StartTake(MonoBehaviour host, string takeId, string outputDir, bool recordAudio = true)
        {
            if (host == null)
            {
                throw new ArgumentNullException(nameof(host));
            }

            if (string.IsNullOrWhiteSpace(takeId))
            {
                throw new ArgumentException("Take ID must not be empty.", nameof(takeId));
            }

            if (string.IsNullOrWhiteSpace(outputDir))
            {
                throw new ArgumentException("Output directory must not be empty.", nameof(outputDir));
            }

            if (_isRecording)
            {
                Debug.LogWarning("[ValheimTrailerDirector] StartTake called while already recording '" + _currentTakeId + "'.");
                return;
            }

            Directory.CreateDirectory(outputDir);
            EnsureRenderTexture();
            EnsureBufferPoolReset();

            _currentTakeId = takeId;
            _outputDir = outputDir;
            _recordAudio = recordAudio;
            _tempVideoMp4 = Path.Combine(outputDir, takeId + ".tmp_video.mp4");
            _tempAudioWav = Path.Combine(outputDir, takeId + ".tmp_audio.wav");

            _pendingRepeatHead = 0;
            _pendingRepeatTail = 0;
            _pendingRepeatCount = 0;
            _inFlightReadbacks = 0;
            _framesWritten = 0;
            _droppedFrames = 0;
            _maxObservedRgbByte = 0;
            _writerError = string.Empty;
            _writerStopRequested = false;

            lock (StderrLock)
            {
                FfmpegStderrTail.Clear();
            }

            string ffmpegBin = ResolveFfmpegPath();
            bool flip = FlipVertical;
            string vfArg = flip ? "-vf vflip " : string.Empty;
            string args = string.Format(
                CultureInfo.InvariantCulture,
                "-y -f rawvideo -pix_fmt rgba -s {0}x{1} -r {2} -i pipe:0 {3}-c:v h264_videotoolbox -b:v 22M -pix_fmt yuv420p -movflags +faststart \"{4}\"",
                CaptureWidth,
                CaptureHeight,
                CaptureFps,
                vfArg,
                _tempVideoMp4);

            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = ffmpegBin,
                Arguments = args,
                UseShellExecute = false,
                RedirectStandardInput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            _ffmpegProcess = new Process { StartInfo = psi };
            _ffmpegProcess.ErrorDataReceived += OnFfmpegErrorData;
            if (!_ffmpegProcess.Start())
            {
                DisposeFfmpegProcess();
                throw new InvalidOperationException("Failed to start ffmpeg process: " + ffmpegBin);
            }

            _ffmpegProcess.BeginErrorReadLine();
            _ffmpegStdin = _ffmpegProcess.StandardInput.BaseStream;

            _acceptingFrames = true;
            _isRecording = true;

            _writerThread = new Thread(WriterThreadMain)
            {
                IsBackground = true,
                Name = "VTD-FfmpegPipeWriter"
            };
            _writerThread.Start();

            if (_recordAudio)
            {
                AudioListenerTap.StartWavCapture(_tempAudioWav);
            }

            ElapsedStopwatch.Restart();
            _activeHost = host;
            _captureCoroutine = host.StartCoroutine(CaptureLoop());

            Debug.Log("[ValheimTrailerDirector] Started take '" + takeId + "' (1920x1080@30fps, vflip=" + flip + ", audio=" + recordAudio + ").");
        }

        public static TakeCaptureResult StopTakeAndMuxSync()
        {
            string takeId = _currentTakeId;
            string outputDir = _outputDir;
            string tempVideoMp4 = _tempVideoMp4;
            string tempAudioWav = _tempAudioWav;
            bool recordAudio = _recordAudio;

            TakeCaptureResult result = new TakeCaptureResult
            {
                TakeId = takeId,
                Mp4Path = !string.IsNullOrEmpty(outputDir) && !string.IsNullOrEmpty(takeId)
                    ? Path.Combine(outputDir, takeId + ".mp4")
                    : string.Empty,
                PngPath = !string.IsNullOrEmpty(outputDir) && !string.IsNullOrEmpty(takeId)
                    ? Path.Combine(outputDir, takeId + ".png")
                    : string.Empty,
                AudioPeakDbFs = -120f,
                AudioRmsDbFs = -120f,
                Success = false,
                Error = string.Empty
            };

            if (!_isRecording && _ffmpegProcess == null)
            {
                result.Error = "No active recording take.";
                return result;
            }

            _isRecording = false;
            ElapsedStopwatch.Stop();
            float wallDurationSec = (float)ElapsedStopwatch.Elapsed.TotalSeconds;

            if (_activeHost != null && _captureCoroutine != null)
            {
                try
                {
                    _activeHost.StopCoroutine(_captureCoroutine);
                }
                catch
                {
                    // Host may have been destroyed during shutdown
                }
            }

            _captureCoroutine = null;
            _activeHost = null;

            // Drain any pending GPU readbacks (up to 0.5s) before shutting down writer thread
            if (_inFlightReadbacks > 0)
            {
                Stopwatch drainSw = Stopwatch.StartNew();
                try
                {
                    AsyncGPUReadback.WaitAllRequests();
                }
                catch (Exception ex)
                {
                    Debug.LogWarning("[ValheimTrailerDirector] AsyncGPUReadback.WaitAllRequests warning: " + ex.Message);
                }

                while (_inFlightReadbacks > 0 && drainSw.ElapsedMilliseconds < 500)
                {
                    Thread.Sleep(5);
                }
            }

            _acceptingFrames = false;
            _writerStopRequested = true;
            FrameReadyEvent.Set();

            Thread writer = _writerThread;
            _writerThread = null;
            if (writer != null && writer.IsAlive)
            {
                try
                {
                    writer.Join(15000);
                }
                catch (Exception ex)
                {
                    Debug.LogWarning("[ValheimTrailerDirector] Pipe writer join warning: " + ex.Message);
                }
            }

            CloseFfmpegStdinSafe();

            int videoExitCode = -1;
            if (_ffmpegProcess != null)
            {
                try
                {
                    if (!_ffmpegProcess.WaitForExit(30000))
                    {
                        try
                        {
                            _ffmpegProcess.Kill();
                        }
                        catch
                        {
                            // Ignore kill race
                        }
                    }

                    videoExitCode = _ffmpegProcess.HasExited ? _ffmpegProcess.ExitCode : -1;
                }
                catch (Exception ex)
                {
                    result.Error = "ffmpeg video wait failed: " + ex.Message;
                }
                finally
                {
                    DisposeFfmpegProcess();
                }
            }

            AudioCaptureStats audioStats = null;
            if (recordAudio)
            {
                audioStats = AudioListenerTap.StopWavCapture();
                if (audioStats != null)
                {
                    result.AudioPeakDbFs = audioStats.PeakDbFs;
                    result.AudioRmsDbFs = audioStats.RmsDbFs;
                }
            }

            int framesWritten = _framesWritten;
            float computedDuration = framesWritten > 0
                ? framesWritten / (float)CaptureFps
                : wallDurationSec;

            result.FramesWritten = framesWritten;
            result.DurationSec = computedDuration;

            if (videoExitCode != 0 || !File.Exists(tempVideoMp4) || new FileInfo(tempVideoMp4).Length == 0)
            {
                result.Error = "Video encode failed (exit=" + videoExitCode + ", frames=" + framesWritten +
                               ", writerErr=" + _writerError + ", stderr=" + GetStderrTailSummary() + ")";
                TryDeleteFile(tempVideoMp4);
                TryDeleteFile(tempAudioWav);
                _currentTakeId = string.Empty;
                return result;
            }

            string ffmpegBin = ResolveFfmpegPath();
            bool hasValidWav = recordAudio &&
                               !string.IsNullOrEmpty(tempAudioWav) &&
                               File.Exists(tempAudioWav) &&
                               new FileInfo(tempAudioWav).Length > 44;

            if (hasValidWav)
            {
                string muxArgs = string.Format(
                    CultureInfo.InvariantCulture,
                    "-y -i \"{0}\" -i \"{1}\" -c:v copy -c:a aac -b:a 320k -shortest -movflags +faststart \"{2}\"",
                    tempVideoMp4,
                    tempAudioWav,
                    result.Mp4Path);

                if (!RunFfmpegSync(ffmpegBin, muxArgs, 60000, out string muxErr))
                {
                    result.Error = "Audio/video mux failed: " + muxErr;
                    TryDeleteFile(tempVideoMp4);
                    TryDeleteFile(tempAudioWav);
                    _currentTakeId = string.Empty;
                    return result;
                }
            }
            else
            {
                try
                {
                    if (File.Exists(result.Mp4Path))
                    {
                        File.Delete(result.Mp4Path);
                    }

                    File.Move(tempVideoMp4, result.Mp4Path);
                }
                catch (Exception ex)
                {
                    result.Error = "Failed to finalize video-only MP4: " + ex.Message;
                    TryDeleteFile(tempVideoMp4);
                    TryDeleteFile(tempAudioWav);
                    _currentTakeId = string.Empty;
                    return result;
                }
            }

            // Extract crisp mid-clip contact-sheet PNG
            float halfDur = Math.Max(0.1f, computedDuration * 0.5f);
            string pngArgs = string.Format(
                CultureInfo.InvariantCulture,
                "-y -ss {0:0.000} -i \"{1}\" -frames:v 1 \"{2}\"",
                halfDur,
                result.Mp4Path,
                result.PngPath);

            if (!RunFfmpegSync(ffmpegBin, pngArgs, 20000, out string pngErr) || !File.Exists(result.PngPath))
            {
                // Fallback to first frame if clip was very short
                string fallbackPngArgs = string.Format(
                    CultureInfo.InvariantCulture,
                    "-y -i \"{0}\" -frames:v 1 \"{1}\"",
                    result.Mp4Path,
                    result.PngPath);
                if (!RunFfmpegSync(ffmpegBin, fallbackPngArgs, 20000, out string fallbackErr))
                {
                    Debug.LogWarning("[ValheimTrailerDirector] Contact PNG extraction failed: " + pngErr + " / " + fallbackErr);
                }
            }

            TryDeleteFile(tempVideoMp4);
            TryDeleteFile(tempAudioWav);

            result.Success = File.Exists(result.Mp4Path) && new FileInfo(result.Mp4Path).Length > 0;
            if (!result.Success && string.IsNullOrEmpty(result.Error))
            {
                result.Error = "Final MP4 file missing or empty.";
            }

            Debug.Log(string.Format(
                CultureInfo.InvariantCulture,
                "[ValheimTrailerDirector] Finished take '{0}': frames={1}, dropped={2}, dur={3:0.00}s, maxRgb={4}, peak={5:0.1}dBFS, rms={6:0.1}dBFS, ok={7}",
                takeId,
                framesWritten,
                _droppedFrames,
                computedDuration,
                _maxObservedRgbByte,
                result.AudioPeakDbFs,
                result.AudioRmsDbFs,
                result.Success));

            _currentTakeId = string.Empty;
            return result;
        }

        public static void Cleanup()
        {
            if (_isRecording || _ffmpegProcess != null)
            {
                _isRecording = false;
                _acceptingFrames = false;
                _writerStopRequested = true;
                FrameReadyEvent.Set();

                if (_activeHost != null && _captureCoroutine != null)
                {
                    try
                    {
                        _activeHost.StopCoroutine(_captureCoroutine);
                    }
                    catch
                    {
                        // Ignore during teardown
                    }
                }

                _captureCoroutine = null;
                _activeHost = null;

                Thread writer = _writerThread;
                _writerThread = null;
                if (writer != null && writer.IsAlive)
                {
                    try
                    {
                        writer.Join(2000);
                    }
                    catch
                    {
                        // Ignore
                    }
                }

                CloseFfmpegStdinSafe();
                if (_ffmpegProcess != null)
                {
                    try
                    {
                        if (!_ffmpegProcess.HasExited)
                        {
                            _ffmpegProcess.Kill();
                        }
                    }
                    catch
                    {
                        // Ignore
                    }

                    DisposeFfmpegProcess();
                }

                if (AudioListenerTap.IsRecordingAudio)
                {
                    AudioListenerTap.StopWavCapture();
                }
            }

            if (_captureRt != null)
            {
                _captureRt.Release();
                UnityEngine.Object.Destroy(_captureRt);
                _captureRt = null;
            }

            lock (RingLock)
            {
                _buffers = null;
                _freeCount = 0;
                _readyHead = 0;
                _readyTail = 0;
                _readyCount = 0;
            }

            _currentTakeId = string.Empty;
        }

        private static IEnumerator CaptureLoop()
        {
            WaitForEndOfFrame waitEndOfFrame = new WaitForEndOfFrame();
            const double frameInterval = 1.0 / CaptureFps;
            double accum = 0.0;
            bool firstFrame = true;

            while (_isRecording)
            {
                yield return waitEndOfFrame;

                if (!_isRecording)
                {
                    yield break;
                }

                if (_recordAudio)
                {
                    AudioListenerTap.EnsureAttached();
                }

                int framesDue;
                if (firstFrame)
                {
                    firstFrame = false;
                    framesDue = 1;
                    accum = 0.0;
                }
                else
                {
                    double dt = Time.unscaledDeltaTime;
                    if (dt < 0.0) dt = 0.0;
                    if (dt > 0.20) dt = 0.20;

                    accum += dt;
                    framesDue = (int)(accum / frameInterval);
                    if (framesDue <= 0)
                    {
                        continue;
                    }

                    if (framesDue > 4)
                    {
                        framesDue = 4;
                    }

                    accum -= framesDue * frameInterval;
                    if (accum > frameInterval * 2.0)
                    {
                        accum = 0.0;
                    }
                }

                if (_captureRt == null)
                {
                    EnsureRenderTexture();
                }

                if (_pendingRepeatCount >= PendingRepeatRingCapacity - 1)
                {
                    _droppedFrames += framesDue;
                    continue;
                }

                RenderGameCamerasIntoTexture(_captureRt);

                PendingRepeatRing[_pendingRepeatTail] = framesDue;
                _pendingRepeatTail = (_pendingRepeatTail + 1) % PendingRepeatRingCapacity;
                _pendingRepeatCount++;
                _inFlightReadbacks++;

                AsyncGPUReadback.Request(_captureRt, 0, TextureFormat.RGBA32, CachedReadbackCallback);
            }
        }

        private static void OnReadbackComplete(AsyncGPUReadbackRequest req)
        {
            if (_inFlightReadbacks > 0)
            {
                _inFlightReadbacks--;
            }

            int repeatCount = 1;
            if (_pendingRepeatCount > 0)
            {
                repeatCount = PendingRepeatRing[_pendingRepeatHead];
                _pendingRepeatHead = (_pendingRepeatHead + 1) % PendingRepeatRingCapacity;
                _pendingRepeatCount--;
            }

            if (req.hasError || !_acceptingFrames)
            {
                return;
            }

            int slotIndex = -1;
            byte[] targetBuf = null;
            lock (RingLock)
            {
                if (_buffers != null && _freeCount > 0)
                {
                    slotIndex = FreeStack[--_freeCount];
                    targetBuf = _buffers[slotIndex];
                }
            }

            if (slotIndex < 0 || targetBuf == null)
            {
                _droppedFrames += repeatCount;
                return;
            }

            bool copied = false;
            try
            {
                NativeArray<byte> raw = req.GetData<byte>();
                if (raw.IsCreated && raw.Length == FrameByteCount)
                {
                    raw.CopyTo(targetBuf);
                    copied = true;

                    // Sample 64 evenly spaced RGB pixels (skipping alpha) to confirm non-black capture.
                    int step = (FrameByteCount / 4) / 64;
                    if (step < 1) step = 1;
                    int localMax = _maxObservedRgbByte;
                    for (int p = 0; p < 64; p++)
                    {
                        int baseIdx = (p * step) * 4;
                        if (baseIdx + 2 >= FrameByteCount) break;
                        byte r = targetBuf[baseIdx];
                        byte g = targetBuf[baseIdx + 1];
                        byte b = targetBuf[baseIdx + 2];
                        if (r > localMax) localMax = r;
                        if (g > localMax) localMax = g;
                        if (b > localMax) localMax = b;
                    }
                    _maxObservedRgbByte = localMax;
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning("[ValheimTrailerDirector] Readback CopyTo failed: " + ex.Message);
            }

            lock (RingLock)
            {
                if (!copied || !_acceptingFrames || _readyCount >= RingCapacity)
                {
                    FreeStack[_freeCount++] = slotIndex;
                    _droppedFrames += repeatCount;
                    return;
                }

                ReadyRing[_readyTail] = slotIndex;
                ReadyRepeatRing[_readyTail] = repeatCount;
                _readyTail = (_readyTail + 1) % RingCapacity;
                _readyCount++;
            }

            FrameReadyEvent.Set();
        }

        private static void WriterThreadMain()
        {
            while (true)
            {
                int slotIndex = -1;
                int repeatCount = 0;
                byte[] frameBuf = null;

                lock (RingLock)
                {
                    if (_readyCount > 0 && _buffers != null)
                    {
                        slotIndex = ReadyRing[_readyHead];
                        repeatCount = ReadyRepeatRing[_readyHead];
                        _readyHead = (_readyHead + 1) % RingCapacity;
                        _readyCount--;
                        frameBuf = _buffers[slotIndex];
                    }
                }

                if (slotIndex >= 0 && frameBuf != null)
                {
                    Stream stdin = _ffmpegStdin;
                    if (stdin != null)
                    {
                        try
                        {
                            for (int r = 0; r < repeatCount; r++)
                            {
                                stdin.Write(frameBuf, 0, FrameByteCount);
                                _framesWritten++;
                            }
                        }
                        catch (Exception ex)
                        {
                            _writerError = ex.Message;
                            lock (RingLock)
                            {
                                FreeStack[_freeCount++] = slotIndex;
                            }

                            CloseFfmpegStdinSafe();
                            return;
                        }
                    }

                    lock (RingLock)
                    {
                        if (_freeCount < RingCapacity)
                        {
                            FreeStack[_freeCount++] = slotIndex;
                        }
                    }

                    continue;
                }

                if (_writerStopRequested)
                {
                    CloseFfmpegStdinSafe();
                    return;
                }

                FrameReadyEvent.WaitOne(20);
            }
        }

        private static void RenderGameCamerasIntoTexture(RenderTexture rt)
        {
            GameCamera gc = GameCamera.instance;
            if (gc != null && gc.m_camera != null)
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
                return;
            }

            ScreenCapture.CaptureScreenshotIntoRenderTexture(rt);
        }

        private static void EnsureRenderTexture()
        {
            if (_captureRt != null && _captureRt.width == CaptureWidth && _captureRt.height == CaptureHeight)
            {
                return;
            }

            if (_captureRt != null)
            {
                _captureRt.Release();
                UnityEngine.Object.Destroy(_captureRt);
            }

            _captureRt = new RenderTexture(
                CaptureWidth,
                CaptureHeight,
                24,
                RenderTextureFormat.ARGB32,
                RenderTextureReadWrite.sRGB)
            {
                hideFlags = HideFlags.HideAndDontSave,
                antiAliasing = 1,
                useMipMap = false,
                autoGenerateMips = false,
                name = "VTD_CaptureRT_1080p"
            };
            _captureRt.Create();
        }

        private static void EnsureBufferPoolReset()
        {
            lock (RingLock)
            {
                if (_buffers == null)
                {
                    _buffers = new byte[RingCapacity][];
                    for (int i = 0; i < RingCapacity; i++)
                    {
                        _buffers[i] = new byte[FrameByteCount];
                    }
                }

                _freeCount = 0;
                for (int i = 0; i < RingCapacity; i++)
                {
                    FreeStack[_freeCount++] = i;
                }

                _readyHead = 0;
                _readyTail = 0;
                _readyCount = 0;
            }
        }

        private static bool ResolveDefaultFlipVertical()
        {
            string env = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_VFLIP");
            if (!string.IsNullOrWhiteSpace(env))
            {
                string trimmed = env.Trim();
                if (string.Equals(trimmed, "1", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(trimmed, "true", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(trimmed, "yes", StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }

                if (string.Equals(trimmed, "0", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(trimmed, "false", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(trimmed, "no", StringComparison.OrdinalIgnoreCase))
                {
                    return false;
                }
            }

            // AsyncGPUReadback on offscreen Camera.Render() RenderTextures returns bottom-to-top rows on Metal/OpenGL.
            return true;
        }

        private static string ResolveFfmpegPath()
        {
            string env = Environment.GetEnvironmentVariable("VALHEIM_TRAILER_FFMPEG");
            if (!string.IsNullOrWhiteSpace(env) && File.Exists(env))
            {
                return env;
            }

            if (File.Exists(DefaultFfmpegPath))
            {
                return DefaultFfmpegPath;
            }

            if (File.Exists("/usr/local/bin/ffmpeg"))
            {
                return "/usr/local/bin/ffmpeg";
            }

            return "ffmpeg";
        }

        private static void OnFfmpegErrorData(object sender, DataReceivedEventArgs e)
        {
            if (string.IsNullOrEmpty(e.Data))
            {
                return;
            }

            lock (StderrLock)
            {
                if (FfmpegStderrTail.Count >= 40)
                {
                    FfmpegStderrTail.RemoveAt(0);
                }

                FfmpegStderrTail.Add(e.Data);
            }
        }

        private static string GetStderrTailSummary()
        {
            lock (StderrLock)
            {
                if (FfmpegStderrTail.Count == 0)
                {
                    return string.Empty;
                }

                StringBuilder sb = new StringBuilder(512);
                int start = Math.Max(0, FfmpegStderrTail.Count - 8);
                for (int i = start; i < FfmpegStderrTail.Count; i++)
                {
                    if (sb.Length > 0) sb.Append(" | ");
                    sb.Append(FfmpegStderrTail[i]);
                }

                return sb.ToString();
            }
        }

        private static void CloseFfmpegStdinSafe()
        {
            Stream s = Interlocked.Exchange(ref _ffmpegStdin, null);
            if (s != null)
            {
                try
                {
                    s.Flush();
                }
                catch
                {
                    // Ignore broken pipe
                }

                try
                {
                    s.Close();
                }
                catch
                {
                    // Ignore
                }
            }
        }

        private static void DisposeFfmpegProcess()
        {
            Process proc = _ffmpegProcess;
            _ffmpegProcess = null;
            if (proc != null)
            {
                try
                {
                    proc.ErrorDataReceived -= OnFfmpegErrorData;
                    proc.Dispose();
                }
                catch
                {
                    // Ignore
                }
            }
        }

        private static bool RunFfmpegSync(string ffmpegBin, string arguments, int timeoutMs, out string errorSummary)
        {
            errorSummary = string.Empty;
            StringBuilder stderr = new StringBuilder(512);
            object errLock = new object();

            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = ffmpegBin,
                Arguments = arguments,
                UseShellExecute = false,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            try
            {
                using (Process proc = new Process { StartInfo = psi })
                {
                    proc.ErrorDataReceived += (_, e) =>
                    {
                        if (!string.IsNullOrEmpty(e.Data))
                        {
                            lock (errLock)
                            {
                                if (stderr.Length < 4096)
                                {
                                    if (stderr.Length > 0) stderr.Append(" | ");
                                    stderr.Append(e.Data);
                                }
                            }
                        }
                    };

                    if (!proc.Start())
                    {
                        errorSummary = "Failed to launch ffmpeg.";
                        return false;
                    }

                    proc.BeginErrorReadLine();
                    if (!proc.WaitForExit(timeoutMs))
                    {
                        try
                        {
                            proc.Kill();
                        }
                        catch
                        {
                            // Ignore
                        }

                        errorSummary = "ffmpeg timed out after " + timeoutMs + "ms.";
                        return false;
                    }

                    if (proc.ExitCode != 0)
                    {
                        lock (errLock)
                        {
                            errorSummary = "exit=" + proc.ExitCode + " " + stderr;
                        }

                        return false;
                    }

                    return true;
                }
            }
            catch (Exception ex)
            {
                errorSummary = ex.Message;
                return false;
            }
        }

        private static void TryDeleteFile(string path)
        {
            if (string.IsNullOrEmpty(path))
            {
                return;
            }

            try
            {
                if (File.Exists(path))
                {
                    File.Delete(path);
                }
            }
            catch
            {
                // Ignore temp file cleanup errors
            }
        }
    }
}
