import io
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf

from .config import DEFAULT_WHISPER_MODEL, HF_HOME_DIR, find_ffmpeg_exe


def get_ffmpeg_binary() -> Optional[str]:
    """Return portable ffmpeg from D:\\Krishna\\tools\\ffmpeg or bundled imageio-ffmpeg."""
    local_bin = find_ffmpeg_exe()
    if local_bin:
        return local_bin
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def decode_audio_to_wav_pyav(
    input_path: str,
    output_wav: str,
    sample_rate: int = 16000,
    start_sec: float = 0.0,
    max_duration_sec: Optional[float] = None,
) -> bool:
    """Decode any audio container (mp3, webm, ogg, wav) to mono PCM16 WAV via bundled PyAV."""
    try:
        import av  # type: ignore

        chunks = []
        total_samples = 0
        start_samples = int(start_sec * sample_rate)
        max_samples = int(max_duration_sec * sample_rate) if max_duration_sec else None

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=sample_rate)
        with av.open(input_path) as container:
            stream = container.streams.audio[0]
            for frame in container.decode(stream):
                out_frames = resampler.resample(frame)
                if not isinstance(out_frames, list):
                    out_frames = [out_frames]
                for rf in out_frames:
                    arr = rf.to_ndarray()
                    if arr.ndim > 1:
                        arr = arr[0]
                    arr = np.asarray(arr, dtype=np.float32)
                    n = len(arr)
                    if total_samples + n <= start_samples:
                        total_samples += n
                        continue
                    if total_samples < start_samples:
                        arr = arr[start_samples - total_samples :]
                        total_samples = start_samples
                    chunks.append(arr)
                    total_samples += len(arr)
                    if max_samples is not None and (total_samples - start_samples) >= max_samples:
                        break
                if max_samples is not None and (total_samples - start_samples) >= max_samples:
                    break

        if not chunks:
            return False
        audio = np.concatenate(chunks)
        if max_samples is not None and len(audio) > max_samples:
            audio = audio[:max_samples]
        sf.write(output_wav, audio, sample_rate, format="WAV", subtype="PCM_16")
        return True
    except Exception:
        return False


class OfflineVietnameseSTT:
    """
    Offline Vietnamese STT using faster-whisper running on CPU (int8)
    so the RTX 3050 4GB VRAM remains free for the local LLM and 3D VRM stage.
    """

    def __init__(self, model_size: str = DEFAULT_WHISPER_MODEL) -> None:
        self.model_size = model_size
        self._model = None
        self._load_error: Optional[str] = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def ensure_loaded(self) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel  # type: ignore

            download_root = str(HF_HOME_DIR / "whisper")
            Path(download_root).mkdir(parents=True, exist_ok=True)
            self._model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type="int8",
                download_root=download_root,
                cpu_threads=max(4, (os.cpu_count() or 8) // 2),
            )
            self._load_error = None
        except Exception as exc:
            self._load_error = str(exc)
            raise

    def transcribe_bytes(self, audio_bytes: bytes, suffix: str = ".webm", language: str = "vi") -> str:
        """Convert uploaded audio bytes to 16kHz mono WAV via PyAV/ffmpeg and transcribe in Vietnamese."""
        self.ensure_loaded()
        assert self._model is not None

        tmp_in = None
        tmp_wav = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f_in:
                f_in.write(audio_bytes)
                tmp_in = f_in.name

            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f_wav:
                tmp_wav = f_wav.name

            decoded = decode_audio_to_wav_pyav(tmp_in, tmp_wav, sample_rate=16000)
            if not decoded:
                ffmpeg = get_ffmpeg_binary()
                if not ffmpeg:
                    raise RuntimeError("Không giải mã được audio (PyAV/ffmpeg đều không khả dụng).")
                cmd = [
                    ffmpeg,
                    "-y",
                    "-i",
                    tmp_in,
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    tmp_wav,
                ]
                proc = subprocess.run(cmd, capture_output=True, timeout=30)
                if proc.returncode != 0:
                    raise RuntimeError(f"Lỗi chuyển đổi audio: {proc.stderr.decode('utf-8', 'ignore')[:200]}")

            audio_np, sr = sf.read(tmp_wav, dtype="float32")
            if audio_np.ndim > 1:
                audio_np = audio_np.mean(axis=-1)
            audio_np = np.ascontiguousarray(audio_np, dtype=np.float32)

            segments, _ = self._model.transcribe(
                audio_np,
                language=language or "vi",
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 350},
                beam_size=2,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            return text
        finally:
            for p in (tmp_in, tmp_wav):
                if p and os.path.exists(p):
                    try:
                        os.unlink(p)
                    except OSError:
                        pass
