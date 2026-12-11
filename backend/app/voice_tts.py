import base64
import io
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import soundfile as sf

from .config import VOICE_DIR, VOICE_REF_DIR
from .voice_stt import decode_audio_to_wav_pyav, get_ffmpeg_binary


class OfflineVietnameseTTS:
    """
    100% Offline Northern Vietnamese female voice synthesizer.
    Primary engine: VieNeu-TTS v3 Nano (fast realtime ONNX CPU, 24 kHz) or v3 Turbo (48 kHz studio).
    Clones Northern Vietnamese female voice from Bao Yen reference samples in D:\\Krishna\\data\\voice.
    Offline fallback: Windows SAPI (.NET offline speech). Never calls any cloud API.
    """

    def __init__(self) -> None:
        self._engine_name: str = "uninitialized"
        self._active_mode: str = "v3nano"
        self._vieneu = None
        self._load_error: Optional[str] = None
        self._prepared_ref_wav: Optional[Path] = None
        self._lock = threading.Lock()

    @property
    def engine_name(self) -> str:
        return self._engine_name

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def list_voice_samples(self) -> List[str]:
        if not VOICE_DIR.exists():
            return []
        files = []
        for ext in ("*.mp3", "*.wav", "*.flac", "*.ogg"):
            files.extend(p.name for p in VOICE_DIR.glob(ext))
        return sorted(files)

    def prepare_reference_clip(self, source_filename: Optional[str] = None) -> Optional[Path]:
        VOICE_REF_DIR.mkdir(parents=True, exist_ok=True)
        samples = self.list_voice_samples()
        if not samples:
            return None

        chosen_name = source_filename if (source_filename and source_filename in samples) else samples[0]
        src_path = VOICE_DIR / chosen_name
        safe_stem = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in src_path.stem)[:48]
        out_wav = VOICE_REF_DIR / f"{safe_stem}_ref7s.wav"

        if out_wav.exists() and out_wav.stat().st_size > 10_000:
            self._prepared_ref_wav = out_wav
            return out_wav

        if decode_audio_to_wav_pyav(str(src_path), str(out_wav), sample_rate=24000, start_sec=1.0, max_duration_sec=7.0):
            self._prepared_ref_wav = out_wav
            return out_wav

        ffmpeg = get_ffmpeg_binary()
        if not ffmpeg:
            return None

        cmd = [
            ffmpeg,
            "-y",
            "-ss",
            "00:00:01",
            "-t",
            "7",
            "-i",
            str(src_path),
            "-ar",
            "24000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=30)
        if proc.returncode == 0 and out_wav.exists():
            self._prepared_ref_wav = out_wav
            return out_wav
        return None

    def ensure_loaded(self, mode: str = "v3nano") -> str:
        desired = mode if mode in ("v3nano", "v3turbo") else "v3nano"
        with self._lock:
            if self._vieneu is not None and self._active_mode == desired:
                return self._engine_name

            try:
                from vieneu import Vieneu  # type: ignore

                if desired == "v3nano":
                    self._vieneu = Vieneu(mode="v3nano")
                    self._engine_name = "vieneu-tts-v3nano"
                else:
                    self._vieneu = Vieneu(mode="v3turbo", device="cpu", backend="onnx")
                    self._engine_name = "vieneu-tts-v3turbo"
                self._active_mode = desired
                self._load_error = None
                return self._engine_name
            except Exception as exc:
                self._load_error = f"VieNeu-TTS ({desired}) chưa sẵn sàng ({exc}); dùng Windows Offline dự phòng."
                self._engine_name = "windows-sapi-offline"
                return self._engine_name

    def prewarm(self, mode: str = "v3nano", active_voice_ref: Optional[str] = None) -> None:
        """Warm up TTS weights & reference clip at startup so first chat turn has minimal latency."""
        try:
            self.prepare_reference_clip(active_voice_ref)
            self.ensure_loaded(mode=mode)
        except Exception:
            pass

    def synthesize_wav_bytes(
        self,
        text: str,
        active_voice_ref: Optional[str] = None,
        mode: str = "v3nano",
        language: str = "vi",
    ) -> Optional[bytes]:
        clean = text.strip()
        if not clean:
            return None

        # Use native VieNeu-TTS voice cloning for Vietnamese (and EN/VI code-switching)
        if language == "vi":
            engine = self.ensure_loaded(mode=mode)
            if engine.startswith("vieneu-tts") and self._vieneu is not None:
                with self._lock:
                    try:
                        ref_wav = self.prepare_reference_clip(active_voice_ref)
                        if ref_wav and ref_wav.exists():
                            try:
                                audio = self._vieneu.infer(text=clean, ref_audio=str(ref_wav), denoise=True)
                            except TypeError:
                                audio = self._vieneu.infer(text=clean, ref_audio=str(ref_wav))
                        else:
                            audio = self._vieneu.infer(text=clean)
                        default_sr = int(getattr(self._vieneu, "sample_rate", 24000 if self._active_mode == "v3nano" else 48000))
                        return self._audio_to_wav_bytes(audio, default_sr=default_sr)
                    except Exception as exc:
                        self._load_error = f"Lỗi VieNeu infer: {exc}"
                        return self._synthesize_windows_sapi(clean, language=language)

        return self._synthesize_windows_sapi(clean, language=language)

    def _audio_to_wav_bytes(self, audio_obj, default_sr: int = 24000) -> Optional[bytes]:
        if audio_obj is None:
            return None
        if isinstance(audio_obj, (bytes, bytearray)):
            return bytes(audio_obj)

        sr = default_sr
        arr = audio_obj
        if isinstance(audio_obj, tuple) and len(audio_obj) == 2:
            arr, sr = audio_obj[0], int(audio_obj[1])

        np_arr = np.asarray(arr, dtype=np.float32)
        if np_arr.ndim > 1:
            np_arr = np_arr.mean(axis=-1)
        buf = io.BytesIO()
        sf.write(buf, np_arr, sr, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def _synthesize_windows_sapi(self, text: str, language: str = "vi") -> Optional[bytes]:
        tmp_wav = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
                tmp_wav = f.name

            env = dict(os.environ)
            env["KRISHNA_TTS_TEXT"] = text
            env["KRISHNA_TTS_OUT"] = tmp_wav
            env["KRISHNA_TTS_LANG"] = language
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$lang = $env:KRISHNA_TTS_LANG; "
                "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like ($lang + '*') } | Select-Object -First 1; "
                "if (-not $v) { $prefix = ($lang -split '-')[0]; $v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like ($prefix + '*') } | Select-Object -First 1 }; "
                "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) } "
                "else { $fem = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Gender -eq 'Female' } | Select-Object -First 1; if ($fem) { $s.SelectVoice($fem.VoiceInfo.Name) } }; "
                "$s.SetOutputToWaveFile($env:KRISHNA_TTS_OUT); "
                "$s.Speak($env:KRISHNA_TTS_TEXT); "
                "$s.Dispose();"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                env=env,
                capture_output=True,
                timeout=20,
            )
            if proc.returncode == 0 and os.path.exists(tmp_wav) and os.path.getsize(tmp_wav) > 100:
                with open(tmp_wav, "rb") as rf:
                    return rf.read()
            return None
        except Exception:
            return None
        finally:
            if tmp_wav and os.path.exists(tmp_wav):
                try:
                    os.unlink(tmp_wav)
                except OSError:
                    pass

    def synthesize_base64(
        self,
        text: str,
        active_voice_ref: Optional[str] = None,
        mode: str = "v3nano",
        language: str = "vi",
    ) -> Optional[str]:
        raw = self.synthesize_wav_bytes(text, active_voice_ref=active_voice_ref, mode=mode, language=language)
        if not raw:
            return None
        return base64.b64encode(raw).decode("ascii")

    def status(self) -> Dict[str, object]:
        return {
            "engine": self._engine_name,
            "mode": self._active_mode,
            "samples_count": len(self.list_voice_samples()),
            "samples": self.list_voice_samples(),
            "error": self._load_error,
        }
