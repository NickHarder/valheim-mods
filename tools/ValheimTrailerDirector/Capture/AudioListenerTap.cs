#nullable disable
using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using HarmonyLib;
using UnityEngine;
using UnityEngine.Audio;

namespace ValheimTrailerDirector.Capture
{
    public sealed class AudioCaptureStats
    {
        public string Path { get; set; }
        public float DurationSec { get; set; }
        public int SampleRate { get; set; }
        public float PeakDbFs { get; set; }
        public float RmsDbFs { get; set; }
        public long TotalSamples { get; set; }
    }

    /// <summary>
    /// Attaches to Valheim's active <see cref="AudioListener"/> to capture lossless 16-bit stereo PCM WAV
    /// directly from Unity's DSP mixer via <see cref="OnAudioFilterRead"/>.
    /// Uses a lock-minimal circular byte ring buffer drained on a dedicated background writer thread
    /// so the audio DSP thread never blocks on disk I/O and allocates zero managed memory per callback.
    /// </summary>
    public sealed class AudioListenerTap : MonoBehaviour
    {
        private const int OutputChannels = 2;
        private const int BytesPerSample = 2;
        private const int RingCapacityBytes = 2 * 1024 * 1024; // ~10.9s @ 48kHz stereo 16-bit
        private const int RingCapacityMask = RingCapacityBytes - 1;
        private const int WriterChunkBytes = 65536;
        private const float SweepIntervalSec = 0.25f;

        private struct SavedMixerEntry
        {
            public AudioSource Source;
            public AudioMixerGroup OriginalGroup;
        }

        private struct SavedMuteEntry
        {
            public AudioSource Source;
            public bool OriginalMute;
        }

        private static readonly object RingLock = new object();
        private static readonly byte[] RingBuffer = new byte[RingCapacityBytes];
        private static readonly AutoResetEvent DataAvailableEvent = new AutoResetEvent(false);

        private static int _ringReadPos;
        private static int _ringWritePos;
        private static int _ringCount;

        private static byte[] _dspScratch = new byte[32768];
        private static readonly byte[] WriterScratch = new byte[WriterChunkBytes];

        private static AudioListenerTap _instance;
        private static volatile bool _isRecording;
        private static volatile bool _writerStopRequested;
        private static bool _musicMutedForGameplay;
        private static bool _soloMusicMode;
        private static bool _bypassMixersForCapture;

        private static string _currentWavPath = string.Empty;
        private static int _captureSampleRate = 48000;
        private static FileStream _wavStream;
        private static Thread _writerThread;
        private static long _writtenDataBytes;
        private static long _totalFrames;
        private static long _totalSamples;
        private static float _peakAbs;
        private static double _sumSquares;

        private static float _lastSweepUnscaledTime = -100f;

        // Saved audio states for clean restoration
        private static bool _hasSavedMasterMusicVolume;
        private static float _savedMasterMusicVolume = 1f;
        private static bool _hasSavedMusicSourceVolume;
        private static float _savedMusicSourceVolume = 1f;
        private static bool _hasSavedSfxVolume;
        private static float _savedSfxVolume = 1f;

        private static readonly Dictionary<int, SavedMixerEntry> SavedMixerGroups =
            new Dictionary<int, SavedMixerEntry>(128);

        private static readonly Dictionary<int, SavedMuteEntry> SavedMuteStates =
            new Dictionary<int, SavedMuteEntry>(128);

        public static bool IsRecordingAudio => _isRecording;

        public static bool BypassMixersForCapture => _bypassMixersForCapture || _isRecording || _soloMusicMode;

        public static bool MusicMutedForGameplay
        {
            get => _musicMutedForGameplay;
            set
            {
                if (_musicMutedForGameplay == value)
                {
                    return;
                }

                _musicMutedForGameplay = value;
                if (value)
                {
                    SaveMasterMusicVolumeIfNeeded();
                    SaveMusicSourceVolumeIfNeeded();
                    if (!_soloMusicMode)
                    {
                        ApplyGameplayMusicMute();
                    }
                }
                else
                {
                    if (!_soloMusicMode)
                    {
                        RestoreMusicVolumes();
                    }
                }
            }
        }

        public static bool SoloMusicMode
        {
            get => _soloMusicMode;
            set
            {
                if (_soloMusicMode == value)
                {
                    return;
                }

                _soloMusicMode = value;
                if (value)
                {
                    _bypassMixersForCapture = true;
                    SaveMasterMusicVolumeIfNeeded();
                    SaveMusicSourceVolumeIfNeeded();
                    SaveSfxVolumeIfNeeded();
                    ApplySoloMusicModeImmediate();
                    SweepAudioSources(force: true);
                }
                else
                {
                    RestoreSoloMusicMutes();
                    RestoreSfxVolumeIfSaved();

                    if (_musicMutedForGameplay)
                    {
                        ApplyGameplayMusicMute();
                    }
                    else
                    {
                        RestoreMusicVolumes();
                    }

                    if (!_isRecording)
                    {
                        _bypassMixersForCapture = false;
                        RestoreAllMixerGroups();
                    }
                }
            }
        }

        public static void EnsureAttached()
        {
            GameObject listenerGo = ResolveActiveListenerGameObject();
            if (listenerGo != null)
            {
                if (_instance == null || _instance.gameObject != listenerGo)
                {
                    if (_instance != null)
                    {
                        Destroy(_instance);
                        _instance = null;
                    }

                    AudioListenerTap existing = listenerGo.GetComponent<AudioListenerTap>();
                    _instance = existing != null ? existing : listenerGo.AddComponent<AudioListenerTap>();
                }

                if (_instance != null && !_instance.enabled)
                {
                    _instance.enabled = true;
                }
            }

            ApplyLiveMixEnforcement();
            SweepAudioSources(force: false);
        }

        public static void StartWavCapture(string wavPath)
        {
            if (string.IsNullOrWhiteSpace(wavPath))
            {
                throw new ArgumentException("WAV path must not be empty.", nameof(wavPath));
            }

            if (_isRecording)
            {
                StopWavCapture();
            }

            string dir = Path.GetDirectoryName(wavPath);
            if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
            {
                Directory.CreateDirectory(dir);
            }

            _bypassMixersForCapture = true;
            EnsureAttached();
            SweepAudioSources(force: true);

            int sampleRate = AudioSettings.outputSampleRate;
            if (sampleRate <= 0)
            {
                sampleRate = 48000;
            }

            lock (RingLock)
            {
                _ringReadPos = 0;
                _ringWritePos = 0;
                _ringCount = 0;
                _totalFrames = 0;
                _totalSamples = 0;
                _peakAbs = 0f;
                _sumSquares = 0.0;
            }

            _currentWavPath = wavPath;
            _captureSampleRate = sampleRate;
            _writtenDataBytes = 0;
            _writerStopRequested = false;

            _wavStream = new FileStream(wavPath, FileMode.Create, FileAccess.Write, FileShare.Read, 65536);
            WriteWavHeader(_wavStream, _captureSampleRate, OutputChannels, 0);
            _wavStream.Flush();

            _isRecording = true;

            _writerThread = new Thread(WriterThreadMain)
            {
                IsBackground = true,
                Name = "VTD-AudioWavWriter"
            };
            _writerThread.Start();
        }

        public static AudioCaptureStats StopWavCapture()
        {
            bool wasRecording = _isRecording;
            _isRecording = false;
            _writerStopRequested = true;
            DataAvailableEvent.Set();

            Thread writer = _writerThread;
            _writerThread = null;
            if (writer != null && writer.IsAlive)
            {
                try
                {
                    writer.Join(3000);
                }
                catch (Exception ex)
                {
                    Debug.LogWarning("[ValheimTrailerDirector] AudioListenerTap writer join warning: " + ex.Message);
                }
            }

            long totalFrames;
            long totalSamples;
            float peakAbs;
            double sumSquares;
            lock (RingLock)
            {
                totalFrames = _totalFrames;
                totalSamples = _totalSamples;
                peakAbs = _peakAbs;
                sumSquares = _sumSquares;
            }

            FileStream fs = _wavStream;
            _wavStream = null;
            if (fs != null)
            {
                try
                {
                    fs.Flush();
                    long clampedDataBytes = Math.Min(_writtenDataBytes, (long)uint.MaxValue - 36L);
                    fs.Seek(0, SeekOrigin.Begin);
                    WriteWavHeader(fs, _captureSampleRate, OutputChannels, (uint)clampedDataBytes);
                    fs.Flush();
                }
                catch (Exception ex)
                {
                    Debug.LogError("[ValheimTrailerDirector] AudioListenerTap header finalize failed: " + ex.Message);
                }
                finally
                {
                    try
                    {
                        fs.Dispose();
                    }
                    catch
                    {
                        // Ignore stream dispose errors on shutdown
                    }
                }
            }

            if (!_soloMusicMode)
            {
                _bypassMixersForCapture = false;
                RestoreAllMixerGroups();
            }

            float durationSec = _captureSampleRate > 0
                ? (float)((double)totalFrames / _captureSampleRate)
                : 0f;

            float peakDbFs = peakAbs > 1e-6f
                ? 20f * Mathf.Log10(peakAbs)
                : -120f;

            float rmsDbFs = (totalSamples > 0 && sumSquares > 1e-12)
                ? (float)(10.0 * Math.Log10(sumSquares / totalSamples))
                : -120f;

            return new AudioCaptureStats
            {
                Path = wasRecording ? _currentWavPath : string.Empty,
                DurationSec = durationSec,
                SampleRate = _captureSampleRate,
                PeakDbFs = peakDbFs,
                RmsDbFs = rmsDbFs,
                TotalSamples = totalSamples
            };
        }

        internal static void RegisterAndBypassSource(AudioSource source)
        {
            if (source == null)
            {
                return;
            }

            if (BypassMixersForCapture)
            {
                BypassMixerGroupForSource(source);
            }

            if (_soloMusicMode)
            {
                AudioSource musicSource = GetMusicSource();
                if (source == musicSource)
                {
                    source.mute = false;
                    source.volume = 1.0f;
                }
                else
                {
                    MuteSourceForSolo(source);
                }
            }
        }

        private void LateUpdate()
        {
            ApplyLiveMixEnforcement();
            if (BypassMixersForCapture)
            {
                SweepAudioSources(force: false);
            }
        }

        private void OnDestroy()
        {
            if (_instance == this)
            {
                _instance = null;
            }
        }

        private void OnAudioFilterRead(float[] data, int channels)
        {
            if (!_isRecording || data == null || data.Length == 0 || channels <= 0)
            {
                return;
            }

            int frameCount = data.Length / channels;
            if (frameCount <= 0)
            {
                return;
            }

            int pcmByteCount = frameCount * OutputChannels * BytesPerSample;
            byte[] scratch = _dspScratch;
            if (scratch == null || scratch.Length < pcmByteCount)
            {
                scratch = new byte[Math.Max(pcmByteCount, 32768)];
                _dspScratch = scratch;
            }

            float localPeak = 0f;
            double localSumSq = 0.0;
            int outOffset = 0;

            for (int f = 0; f < frameCount; f++)
            {
                int srcIdx = f * channels;
                float left;
                float right;

                if (channels == 2)
                {
                    left = data[srcIdx];
                    right = data[srcIdx + 1];
                }
                else if (channels == 1)
                {
                    left = data[srcIdx];
                    right = left;
                }
                else if (channels >= 6)
                {
                    // 5.1 / 7.1 downmix to stereo: L/R + Center + Surrounds
                    float c = data[srcIdx + 2] * 0.70710678f;
                    left = data[srcIdx] + c + data[srcIdx + 4] * 0.5f;
                    right = data[srcIdx + 1] + c + data[srcIdx + 5] * 0.5f;
                }
                else
                {
                    left = data[srcIdx];
                    right = data[srcIdx + 1];
                }

                if (left > 1f) left = 1f;
                else if (left < -1f) left = -1f;
                if (right > 1f) right = 1f;
                else if (right < -1f) right = -1f;

                float absL = left >= 0f ? left : -left;
                float absR = right >= 0f ? right : -right;
                if (absL > localPeak) localPeak = absL;
                if (absR > localPeak) localPeak = absR;

                localSumSq += (double)left * left + (double)right * right;

                short sL = (short)(left * 32767f);
                short sR = (short)(right * 32767f);

                scratch[outOffset++] = (byte)(sL & 0xFF);
                scratch[outOffset++] = (byte)((sL >> 8) & 0xFF);
                scratch[outOffset++] = (byte)(sR & 0xFF);
                scratch[outOffset++] = (byte)((sR >> 8) & 0xFF);
            }

            lock (RingLock)
            {
                if (localPeak > _peakAbs)
                {
                    _peakAbs = localPeak;
                }

                _sumSquares += localSumSq;
                _totalFrames += frameCount;
                _totalSamples += (long)frameCount * OutputChannels;

                int freeSpace = RingCapacityBytes - _ringCount;
                if (pcmByteCount <= freeSpace)
                {
                    int firstPart = Math.Min(pcmByteCount, RingCapacityBytes - _ringWritePos);
                    Buffer.BlockCopy(scratch, 0, RingBuffer, _ringWritePos, firstPart);
                    int secondPart = pcmByteCount - firstPart;
                    if (secondPart > 0)
                    {
                        Buffer.BlockCopy(scratch, firstPart, RingBuffer, 0, secondPart);
                    }

                    _ringWritePos = (_ringWritePos + pcmByteCount) & RingCapacityMask;
                    _ringCount += pcmByteCount;
                }
            }

            DataAvailableEvent.Set();
        }

        private static void WriterThreadMain()
        {
            while (true)
            {
                int bytesRead = DrainRingChunk(WriterScratch);
                if (bytesRead > 0)
                {
                    FileStream fs = _wavStream;
                    if (fs != null)
                    {
                        try
                        {
                            fs.Write(WriterScratch, 0, bytesRead);
                            _writtenDataBytes += bytesRead;
                        }
                        catch (Exception ex)
                        {
                            Debug.LogError("[ValheimTrailerDirector] AudioListenerTap disk write error: " + ex.Message);
                            return;
                        }
                    }

                    continue;
                }

                if (_writerStopRequested)
                {
                    break;
                }

                DataAvailableEvent.WaitOne(20);
            }
        }

        private static int DrainRingChunk(byte[] destination)
        {
            lock (RingLock)
            {
                if (_ringCount <= 0)
                {
                    return 0;
                }

                int toCopy = Math.Min(_ringCount, destination.Length);
                int firstPart = Math.Min(toCopy, RingCapacityBytes - _ringReadPos);
                Buffer.BlockCopy(RingBuffer, _ringReadPos, destination, 0, firstPart);
                int secondPart = toCopy - firstPart;
                if (secondPart > 0)
                {
                    Buffer.BlockCopy(RingBuffer, 0, destination, firstPart, secondPart);
                }

                _ringReadPos = (_ringReadPos + toCopy) & RingCapacityMask;
                _ringCount -= toCopy;
                return toCopy;
            }
        }

        private static GameObject ResolveActiveListenerGameObject()
        {
            AudioMan audioMan = AudioMan.instance;
            if (audioMan != null)
            {
                AudioListener active = audioMan.GetActiveAudioListener();
                if (active != null)
                {
                    return active.gameObject;
                }
            }

            GameCamera gameCam = GameCamera.instance;
            if (gameCam != null && gameCam.m_listner != null)
            {
                return gameCam.m_listner.gameObject;
            }

            AudioListener fallback = UnityEngine.Object.FindFirstObjectByType<AudioListener>();
            return fallback != null ? fallback.gameObject : null;
        }

        private static AudioSource GetMusicSource()
        {
            MusicMan mm = MusicMan.instance;
            return mm != null ? mm.m_musicSource : null;
        }

        private static void SaveMasterMusicVolumeIfNeeded()
        {
            if (!_hasSavedMasterMusicVolume)
            {
                _savedMasterMusicVolume = MusicMan.m_masterMusicVolume;
                _hasSavedMasterMusicVolume = true;
            }
        }

        private static void SaveMusicSourceVolumeIfNeeded()
        {
            if (!_hasSavedMusicSourceVolume)
            {
                AudioSource musicSource = GetMusicSource();
                if (musicSource != null)
                {
                    _savedMusicSourceVolume = musicSource.volume;
                    _hasSavedMusicSourceVolume = true;
                }
            }
        }

        private static void SaveSfxVolumeIfNeeded()
        {
            if (!_hasSavedSfxVolume)
            {
                _savedSfxVolume = AudioMan.GetSFXVolume();
                _hasSavedSfxVolume = true;
            }
        }

        private static void ApplyGameplayMusicMute()
        {
            MusicMan.m_masterMusicVolume = 0f;
            AudioSource musicSource = GetMusicSource();
            if (musicSource != null)
            {
                musicSource.volume = 0f;
                musicSource.mute = true;
            }
        }

        private static void ApplySoloMusicModeImmediate()
        {
            AudioMan.SetSFXVolume(0f);

            AudioMan am = AudioMan.instance;
            if (am != null)
            {
                MuteSourceForSolo(am.m_oceanAmbientSource);
                MuteSourceForSolo(am.m_ambientLoopSource);
                MuteSourceForSolo(am.m_windLoopSource);
                MuteSourceForSolo(am.m_shieldHumSource);
            }

            MusicMan.m_masterMusicVolume = 1.0f;
            AudioSource musicSource = GetMusicSource();
            if (musicSource != null)
            {
                BypassMixerGroupForSource(musicSource);
                musicSource.mute = false;
                musicSource.volume = 1.0f;
            }
        }

        private static void ApplyLiveMixEnforcement()
        {
            if (_soloMusicMode)
            {
                ApplySoloMusicModeImmediate();
            }
            else if (_musicMutedForGameplay)
            {
                ApplyGameplayMusicMute();
            }
        }

        private static void RestoreMusicVolumes()
        {
            if (_hasSavedMasterMusicVolume)
            {
                MusicMan.m_masterMusicVolume = _savedMasterMusicVolume;
                _hasSavedMasterMusicVolume = false;
            }

            if (_hasSavedMusicSourceVolume)
            {
                AudioSource musicSource = GetMusicSource();
                if (musicSource != null)
                {
                    musicSource.mute = false;
                    musicSource.volume = _savedMusicSourceVolume;
                }

                _hasSavedMusicSourceVolume = false;
            }
        }

        private static void RestoreSfxVolumeIfSaved()
        {
            if (_hasSavedSfxVolume)
            {
                AudioMan.SetSFXVolume(_savedSfxVolume);
                _hasSavedSfxVolume = false;
            }
        }

        private static void SweepAudioSources(bool force)
        {
            if (!BypassMixersForCapture && !_soloMusicMode)
            {
                return;
            }

            float now = Time.unscaledTime;
            if (!force && (now - _lastSweepUnscaledTime) < SweepIntervalSec)
            {
                return;
            }

            _lastSweepUnscaledTime = now;

            AudioSource[] sources = UnityEngine.Object.FindObjectsByType<AudioSource>(FindObjectsSortMode.None);
            AudioSource musicSource = GetMusicSource();

            for (int i = 0; i < sources.Length; i++)
            {
                AudioSource src = sources[i];
                if (src == null)
                {
                    continue;
                }

                if (BypassMixersForCapture)
                {
                    BypassMixerGroupForSource(src);
                }

                if (_soloMusicMode)
                {
                    if (src == musicSource)
                    {
                        src.mute = false;
                        src.volume = 1.0f;
                    }
                    else
                    {
                        MuteSourceForSolo(src);
                    }
                }
            }
        }

        private static void BypassMixerGroupForSource(AudioSource src)
        {
            if (src == null)
            {
                return;
            }

            AudioMixerGroup group = src.outputAudioMixerGroup;
            if (group == null)
            {
                return;
            }

            int id = src.GetInstanceID();
            if (!SavedMixerGroups.ContainsKey(id))
            {
                SavedMixerGroups[id] = new SavedMixerEntry
                {
                    Source = src,
                    OriginalGroup = group
                };
            }

            src.outputAudioMixerGroup = null;
        }

        private static void RestoreAllMixerGroups()
        {
            if (SavedMixerGroups.Count == 0)
            {
                return;
            }

            foreach (KeyValuePair<int, SavedMixerEntry> kvp in SavedMixerGroups)
            {
                SavedMixerEntry entry = kvp.Value;
                if (entry.Source != null && entry.OriginalGroup != null)
                {
                    entry.Source.outputAudioMixerGroup = entry.OriginalGroup;
                }
            }

            SavedMixerGroups.Clear();
        }

        private static void MuteSourceForSolo(AudioSource src)
        {
            if (src == null)
            {
                return;
            }

            int id = src.GetInstanceID();
            if (!SavedMuteStates.ContainsKey(id))
            {
                SavedMuteStates[id] = new SavedMuteEntry
                {
                    Source = src,
                    OriginalMute = src.mute
                };
            }

            if (!src.mute)
            {
                src.mute = true;
            }
        }

        private static void RestoreSoloMusicMutes()
        {
            if (SavedMuteStates.Count == 0)
            {
                return;
            }

            foreach (KeyValuePair<int, SavedMuteEntry> kvp in SavedMuteStates)
            {
                SavedMuteEntry entry = kvp.Value;
                if (entry.Source != null)
                {
                    entry.Source.mute = entry.OriginalMute;
                }
            }

            SavedMuteStates.Clear();
        }

        private static void WriteWavHeader(Stream stream, int sampleRate, int channels, uint dataBytes)
        {
            byte[] header = new byte[44];
            uint byteRate = (uint)(sampleRate * channels * BytesPerSample);
            ushort blockAlign = (ushort)(channels * BytesPerSample);
            ushort bitsPerSample = (ushort)(BytesPerSample * 8);
            uint chunkSize = 36u + dataBytes;

            // "RIFF"
            header[0] = (byte)'R';
            header[1] = (byte)'I';
            header[2] = (byte)'F';
            header[3] = (byte)'F';
            WriteUInt32LE(header, 4, chunkSize);

            // "WAVE"
            header[8] = (byte)'W';
            header[9] = (byte)'A';
            header[10] = (byte)'V';
            header[11] = (byte)'E';

            // "fmt "
            header[12] = (byte)'f';
            header[13] = (byte)'m';
            header[14] = (byte)'t';
            header[15] = (byte)' ';
            WriteUInt32LE(header, 16, 16u); // PCM subchunk size
            WriteUInt16LE(header, 20, 1);   // PCM format = 1
            WriteUInt16LE(header, 22, (ushort)channels);
            WriteUInt32LE(header, 24, (uint)sampleRate);
            WriteUInt32LE(header, 28, byteRate);
            WriteUInt16LE(header, 32, blockAlign);
            WriteUInt16LE(header, 34, bitsPerSample);

            // "data"
            header[36] = (byte)'d';
            header[37] = (byte)'a';
            header[38] = (byte)'t';
            header[39] = (byte)'a';
            WriteUInt32LE(header, 40, dataBytes);

            stream.Write(header, 0, header.Length);
        }

        private static void WriteUInt16LE(byte[] buf, int offset, ushort value)
        {
            buf[offset] = (byte)(value & 0xFF);
            buf[offset + 1] = (byte)((value >> 8) & 0xFF);
        }

        private static void WriteUInt32LE(byte[] buf, int offset, uint value)
        {
            buf[offset] = (byte)(value & 0xFF);
            buf[offset + 1] = (byte)((value >> 8) & 0xFF);
            buf[offset + 2] = (byte)((value >> 16) & 0xFF);
            buf[offset + 3] = (byte)((value >> 24) & 0xFF);
        }
    }

    [HarmonyPatch(typeof(ZSFX), nameof(ZSFX.Awake))]
    internal static class ZSFXAudioTapPatch
    {
        private static void Postfix(ZSFX __instance)
        {
            if (__instance == null || !AudioListenerTap.BypassMixersForCapture)
            {
                return;
            }

            AudioSource src = __instance.m_audioSource != null
                ? __instance.m_audioSource
                : __instance.GetComponent<AudioSource>();

            if (src != null)
            {
                AudioListenerTap.RegisterAndBypassSource(src);
            }
        }
    }
}
