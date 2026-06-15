"""
Text-to-Speech GUI for the Novel Scraper application using CoquiTTS.
"""

import customtkinter as ctk
import logging
import threading
import os
import shutil
from pathlib import Path
from typing import Optional, List, Tuple
import tkinter as tk
from tkinter import filedialog, messagebox
import re
import json
import time
import traceback
import unicodedata
from contextlib import contextmanager

from onnxruntime.capi.onnxruntime_inference_collection import check_and_normalize_provider_args

logger = logging.getLogger(__name__)
DEBUG_AGENT_LOG_PATH = Path(".cursor/debug.log")


def _write_agent_debug_log(location: str, message: str, data: dict, run_id: str, hypothesis_id: str) -> None:
    """Append a single NDJSON debug log entry for runtime investigation."""
    try:
        payload = {
            "id": f"log_{int(time.time() * 1000)}_{hypothesis_id}",
            "timestamp": int(time.time() * 1000),
            "location": location,
            "message": message,
            "data": data,
            "runId": run_id,
            "hypothesisId": hypothesis_id,
        }
        DEBUG_AGENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with DEBUG_AGENT_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        pass

# Constants
DEFAULT_MALE_VOICE = "en-US-GuyNeural"
DEFAULT_FEMALE_VOICE = "en-US-AriaNeural"
KOKORO_DEFAULT_NARRATOR_VOICE = "am_liam"
KOKORO_DEFAULT_MALE_VOICE = "am_adam"
KOKORO_DEFAULT_FEMALE_VOICE = "af_heart"
CHATTERBOX_MALE_VOICE = "male"
CHATTERBOX_FEMALE_VOICE = "female"
CHATTERBOX_NARRATOR_VOICE = "narrator"
CHATTERBOX_REFERENCE_DIR = "chatterbox_voices"
MAX_TEXT_LENGTH = 50000
MAX_TEXT_LENGTH_WARNING = 30000
DEFAULT_CHUNK_SIZE = 400
MULTI_VOICE_CHUNK_SIZE = 1500
MULTI_VOICE_MIN_TEXT_LENGTH = 500
CHATGPT_MAX_LENGTH = 30000
EDGE_TTS_CHUNK_DELAY_SECONDS = 1.5
# Single-voice can be faster than multi-voice if we use larger chunks and avoid per-chunk throttling.
SINGLE_VOICE_CHUNK_SIZE = 9000
SINGLE_VOICE_CHUNK_DELAY_SECONDS = 0.0
# If text is under this, do a single request (fastest).
SINGLE_VOICE_DIRECT_MAX_CHARS = 12000
# Kokoro one-shot synth: keep 0 to disable (recommended). Medium/long inputs often stall for minutes then hit timeout.
KOKORO_SINGLE_VOICE_DIRECT_MAX_CHARS = 0
# Chars per Kokoro chunk (CPU inference scales ~linearly — too large often exceeds synth timeout).
KOKORO_SINGLE_VOICE_CHUNK_SIZE = 3500
# Inner chunk size per dialogue segment in Kokoro multi-voice.
KOKORO_MULTI_VOICE_INNER_CHUNK_SIZE = 2000
# Final file for Kokoro: WAV skips per-utterance and final ffmpeg MP3 encode (much faster than .mp3).
KOKORO_OUTPUT_FILE_EXTENSION = ".mp3"
EDGE_TTS_RETRY_BASE_SECONDS = 2.0
EDGE_TTS_MAX_RETRIES = 4
KOKORO_SPLIT_PATTERN = r"(?<=[\.\!\?])\s+|\n+"
# Allow long chunks to finish on slower CPUs (direct path is capped; chunk path uses KOKORO_SINGLE_VOICE_CHUNK_SIZE).
# Allow slow CPUs to finish a ~2k-char Kokoro chunk (raise if you still see timeouts).
KOKORO_SYNTH_TIMEOUT_SECONDS = 600
# Single-voice Kokoro: synthesize this many chunks at once (each worker loads its own KPipeline).
# Use 1 to disable. On one GPU, 2 is usually the best tradeoff; higher may OOM or slow down.
KOKORO_PARALLEL_WORKERS = 2
# Fallback list (used if kokoro doesn't expose voices programmatically)
KOKORO_FALLBACK_VOICES = [
    "af_heart",
    "af_bella",
    "af_sarah",
    "af_sky",
    "af_nova",
    "am_michael",
    "am_adam",
    "am_liam",
]
OUTPUT_DIR = "tts_output"
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 850

# Unicode blocks that are decorative / non-speech (fancy fonts, ancient scripts, etc.)
_TTS_DISALLOWED_BLOCK_RANGES: Tuple[Tuple[int, int], ...] = (
    (0x1D00, 0x1DBF),   # Phonetic Extensions Supplement (IPA ok but often misread — keep narrow)
    (0x1D400, 0x1D7FF), # Mathematical Alphanumeric Symbols (ℕ, 𝖔, etc.)
    (0x1F000, 0x1FFFF), # Supplemental Symbols and Pictographs / emoji
    (0x10280, 0x1039F), # Old Italic, Ugaritic, … (𐌔)
    (0x10400, 0x1077F), # Deseret, Shavian, Osmanya, …
    (0x1D300, 0x1D3FF), # Tai Xuan Jing Symbols
    (0x2460, 0x24FF),   # Enclosed Alphanumerics
    (0x2100, 0x214F),   # Letterlike Symbols (℞, ™, …)
    (0x2300, 0x23FF),   # Miscellaneous Technical
    (0x25A0, 0x25FF),   # Geometric Shapes
    (0x2600, 0x27BF),   # Misc symbols / dingbats
    (0x2B00, 0x2BFF),   # Misc Symbols and Arrows
    (0xFE00, 0xFE0F),   # Variation selectors
    (0xE0000, 0xE007F), # Tags
)

# Latin letters used in English/European novel text (incl. accents)
_TTS_LATIN_LETTER_RANGES: Tuple[Tuple[int, int], ...] = (
    (0x0041, 0x005A),
    (0x0061, 0x007A),
    (0x00C0, 0x00FF),
    (0x0100, 0x024F),
    (0x1E00, 0x1EFF),
)

# Typographic punctuation often found in scraped novels (non-ASCII but TTS-safe)
_TTS_EXTRA_PUNCTUATION = frozenset(
    "\u2010\u2011\u2012\u2013\u2014\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f"
    "\u2026\u00ab\u00bb\u00b7"
)


def _codepoint_in_ranges(cp: int, ranges: Tuple[Tuple[int, int], ...]) -> bool:
    return any(start <= cp <= end for start, end in ranges)


def _is_latin_letter_codepoint(cp: int) -> bool:
    return _codepoint_in_ranges(cp, _TTS_LATIN_LETTER_RANGES)


def _is_tts_allowed_character(ch: str) -> bool:
    """Return True if the character is safe to send to English-oriented TTS engines."""
    if ch in "\n\t":
        return True
    if ch == " ":
        return True

    cp = ord(ch)
    if _codepoint_in_ranges(cp, _TTS_DISALLOWED_BLOCK_RANGES):
        return False

    cat = unicodedata.category(ch)

    if cat.startswith("L"):
        return _is_latin_letter_codepoint(cp)

    if cat == "Mn" and _codepoint_in_ranges(cp, ((0x0300, 0x036F), (0x1AB0, 0x1AFF), (0x1DC0, 0x1DFF))):
        return True

    if cat == "Nd" or (cp < 128 and ch.isdigit()):
        return True

    if ch in _TTS_EXTRA_PUNCTUATION:
        return True

    if cp < 128:
        return ch.isprintable() and (cat.startswith("P") or cat.startswith("S") or cat == "Po")

    return False


def _remove_unsupported_tts_characters(text: str) -> Tuple[str, int]:
    """
    Drop decorative / non-Latin characters that TTS engines cannot speak reliably.
    Strips known bad blocks before NFKC so stylized letters are not expanded into ASCII lookalikes.
    """
    removed = 0
    pre_nfkc: List[str] = []
    for ch in text:
        if _codepoint_in_ranges(ord(ch), _TTS_DISALLOWED_BLOCK_RANGES):
            removed += 1
        else:
            pre_nfkc.append(ch)
    text = unicodedata.normalize("NFKC", "".join(pre_nfkc))
    out: List[str] = []
    for ch in text:
        if _is_tts_allowed_character(ch):
            out.append(ch)
        else:
            removed += 1
    return "".join(out), removed


class TTSGUI(ctk.CTk):
    """
    Text-to-Speech GUI application supporting multiple TTS engines.
    
    Supports:
    - Edge-TTS (cloud-based, high quality)
    - Piper TTS (local, high quality)
    - pyttsx3 (system voices, basic quality)
    - CoquiTTS (local, high quality - legacy support)
    
    Features:
    - Multi-voice generation with ChatGPT speaker detection
    - Queue processing for batch file conversion
    - Text chunking for large files
    - Automatic file naming based on input files
    """
    def _debug_dir(self) -> Path:
        """Create and return the debug output directory."""
        debug_dir = Path(OUTPUT_DIR) / "_debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        return debug_dir

    def _save_debug_text(self, prefix: str, suffix: str, content: str) -> Path:
        """Persist debug text to a timestamped file."""
        ts = int(time.time() * 1000)
        path = self._debug_dir() / f"{prefix}_{ts}.{suffix}"
        path.write_text(content, encoding="utf-8")
        logger.debug("Saved debug file: %s", path)
        return path

    def _save_debug_json(self, prefix: str, payload: dict) -> Path:
        """Persist debug JSON to a timestamped file."""
        ts = int(time.time() * 1000)
        path = self._debug_dir() / f"{prefix}_{ts}.json"
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.debug("Saved debug JSON: %s", path)
        return path

    def _format_exception_details(self, e: Exception) -> str:
        """Format a full exception traceback for debug logs."""
        return f"{type(e).__name__}: {e}\n{traceback.format_exc()}"

    def _segment_output_dir(self, output_file: Path) -> Path:
        """Create and return a dedicated folder for preserved segment/chunk files."""
        segment_dir = output_file.parent / "_segments" / output_file.stem
        segment_dir.mkdir(parents=True, exist_ok=True)
        return segment_dir

    def _get_kokoro_voice_ids(self, pipeline) -> List[str]:
        """
        Best-effort discovery of Kokoro voice IDs for the current installation.
        Falls back to `KOKORO_FALLBACK_VOICES` if the library doesn't expose a list.
        """
        candidates: List[str] = []

        # Common attribute names across libs/versions
        for attr in ("voices", "voice_ids", "voice_names", "available_voices", "available_voice_ids"):
            try:
                value = getattr(pipeline, attr, None)
            except Exception:
                value = None
            if not value:
                continue

            if isinstance(value, (list, tuple, set)):
                candidates = [str(v) for v in value if str(v).strip()]
                break
            if isinstance(value, dict):
                candidates = [str(k) for k in value.keys() if str(k).strip()]
                break

        if not candidates:
            candidates = list(KOKORO_FALLBACK_VOICES)

        # De-dupe while preserving order
        seen = set()
        out: List[str] = []
        for v in candidates:
            if v not in seen:
                seen.add(v)
                out.append(v)
        return out

    def _refresh_voice_dropdown_values(self, new_values: List[str]) -> None:
        """Safely replace dropdown values and keep current selection if possible."""
        current = self.voice_var.get() if hasattr(self, "voice_var") else None
        self.voice_dropdown.configure(values=new_values)
        if current in new_values:
            self.voice_var.set(current)
        else:
            # keep UX stable: prefer current engine choice if possible, otherwise first entry
            if new_values:
                self.voice_var.set(new_values[0])

    def _pick_kokoro_voice(self, preferred: str, available_voice_ids: List[str], fallback_prefix: str) -> str:
        """
        Choose a Kokoro voice that exists in the current installation.
        - preferred: desired voice id, e.g. "am_liam"
        - available_voice_ids: discovered voice ids
        - fallback_prefix: "am_" or "af_" to pick a reasonable alternative
        """
        if preferred in available_voice_ids:
            return preferred
        for v in available_voice_ids:
            if v.startswith(fallback_prefix):
                return v
        return available_voice_ids[0] if available_voice_ids else preferred

    def _kokoro_chunk_voice_candidates(self, primary: str) -> List[str]:
        """
        Ordered list of Kokoro voice IDs to try for a chunk when the primary fails
        (no audio / timeout). Includes role voices, loaded base, then all discovered IDs.
        """
        seen = set()
        out: List[str] = []

        def add(v: Optional[str]) -> None:
            if v and str(v).strip() and v not in seen:
                seen.add(v)
                out.append(v)

        add(primary)
        add(getattr(self, "tts_voice", None))
        add(getattr(self, "male_voice", None))
        add(getattr(self, "female_voice", None))
        add(getattr(self, "narrator_voice", None))
        for v in getattr(self, "_kokoro_voice_ids", None) or []:
            add(v)
        for v in KOKORO_FALLBACK_VOICES:
            add(v)
        return out

    def _get_kokoro_lang_code(self, voice_name: str) -> str:
        """Infer Kokoro language code from the voice identifier."""
        prefix = voice_name.split("_", 1)[0]
        return prefix[0] if prefix else "a"

    def _get_kokoro_pipeline(self, voice_name: str):
        """Load or reuse a Kokoro pipeline for the selected language."""
        from kokoro import KPipeline

        lang_code = self._get_kokoro_lang_code(voice_name)
        if (
            getattr(self, "tts_engine_type", None) != "kokoro"
            or getattr(self, "_kokoro_lang_code", None) != lang_code
            or self.tts_model is None
        ):
            self.tts_model = KPipeline(lang_code=lang_code)
            self.tts_engine_type = "kokoro"
            self._kokoro_lang_code = lang_code
        return self.tts_model

    def _get_kokoro_pipeline_for_worker(self, voice_name: str):
        """Thread-local KPipeline so parallel chunk workers do not share one model instance."""
        from kokoro import KPipeline

        lang_code = self._get_kokoro_lang_code(voice_name)
        local = self._kokoro_worker_local
        if (
            getattr(local, "pipeline", None) is None
            or getattr(local, "lang_code", None) != lang_code
        ):
            local.pipeline = KPipeline(lang_code=lang_code)
            local.lang_code = lang_code
        return local.pipeline

    def _append_kokoro_chunk_timing(
        self,
        timing_log: Optional[Path],
        chunk_index: int,
        total_chunks: int,
        char_count: int,
        elapsed: float,
    ) -> None:
        if timing_log is None:
            return
        with self._kokoro_timing_lock:
            timing_log.parent.mkdir(parents=True, exist_ok=True)
            write_header = not timing_log.exists()
            with timing_log.open("a", encoding="utf-8") as f:
                if write_header:
                    f.write("chunk\tchars\tseconds\tengine\n")
                f.write(
                    f"{chunk_index}/{total_chunks}\t{char_count}\t{elapsed:.2f}\tKokoro\n"
                )

    def _get_chatterbox_device(self) -> str:
        """Pick the best available device for Chatterbox."""
        import torch

        if torch.cuda.is_available():
            return "cuda"
        return "cpu"

    def _get_chatterbox_model(self):
        """Load or reuse a Chatterbox model."""
        from chatterbox.tts import ChatterboxTTS

        device = self._get_chatterbox_device()
        if getattr(self, "tts_engine_type", None) != "chatterbox" or self.tts_model is None:
            self.tts_model = ChatterboxTTS.from_pretrained(device=device)
            self.tts_engine_type = "chatterbox"
            self._chatterbox_device = device
        return self.tts_model

    def _get_chatterbox_reference_path(self, voice_name: str) -> Optional[Path]:
        """Resolve reference audio paths for Chatterbox multi-voice generation."""
        reference_dir = Path(CHATTERBOX_REFERENCE_DIR)
        reference_dir.mkdir(parents=True, exist_ok=True)

        for extension in (".wav", ".mp3", ".m4a", ".flac", ".ogg"):
            reference_path = reference_dir / f"{voice_name}{extension}"
            if reference_path.exists():
                return reference_path
        return None

    def _generate_chatterbox_audio_to_file(self, text: str, voice: str, output_file: Path) -> None:
        """Generate Chatterbox audio and save it to WAV or MP3 based on suffix."""
        import torchaudio as ta
        from pydub import AudioSegment

        model = self._get_chatterbox_model()
        reference_path = self._get_chatterbox_reference_path(voice)

        if voice in (CHATTERBOX_MALE_VOICE, CHATTERBOX_FEMALE_VOICE) and reference_path is None:
            raise RuntimeError(
                f"Missing Chatterbox reference clip for '{voice}'. "
                f"Expected one of: {Path(CHATTERBOX_REFERENCE_DIR) / (voice + '.wav')}, "
                f"{Path(CHATTERBOX_REFERENCE_DIR) / (voice + '.mp3')}, "
                f"{Path(CHATTERBOX_REFERENCE_DIR) / (voice + '.m4a')}, "
                f"{Path(CHATTERBOX_REFERENCE_DIR) / (voice + '.flac')}, "
                f"{Path(CHATTERBOX_REFERENCE_DIR) / (voice + '.ogg')}"
            )

        if reference_path is not None:
            wav = model.generate(text, audio_prompt_path=str(reference_path))
        else:
            wav = model.generate(text)

        if wav is None:
            raise RuntimeError(f"Chatterbox returned no audio for voice '{voice}'")

        if hasattr(wav, "dim") and wav.dim() == 1:
            wav = wav.unsqueeze(0)
        if hasattr(wav, "cpu"):
            wav = wav.cpu()

        output_file.parent.mkdir(parents=True, exist_ok=True)

        temp_wav = output_file if output_file.suffix.lower() == ".wav" else output_file.with_suffix(".wav")
        ta.save(str(temp_wav), wav, model.sr)

        if output_file.suffix.lower() == ".mp3":
            AudioSegment.from_wav(str(temp_wav)).export(str(output_file), format="mp3")
            temp_wav.unlink(missing_ok=True)

        final_path = output_file if output_file.suffix.lower() == ".mp3" else temp_wav
        if not final_path.exists() or final_path.stat().st_size == 0:
            raise RuntimeError(f"Chatterbox output file was not created correctly: {final_path}")

    def _generate_multi_voice_audio_chatterbox(self, segments: list, output_file: Path) -> None:
        """Generate multi-voice Chatterbox audio while preserving segment/chunk files."""
        from pydub import AudioSegment

        if not segments:
            raise ValueError("No segments to process")

        segment_dir = self._segment_output_dir(output_file)
        temp_files = []

        logger.info(f"🔊 Starting Chatterbox multi-voice generation for {len(segments)} segments")
        logger.info(f"   Final output file: {output_file.name}")
        logger.info(f"   Segment debug directory: {segment_dir}")

        for i, (voice_type, text) in enumerate(segments):
            if voice_type == "male":
                voice = self.male_voice
            elif voice_type == "female":
                voice = self.female_voice
            else:
                voice = CHATTERBOX_NARRATOR_VOICE

            cleaned_text = self._clean_text_for_tts(text)
            if not cleaned_text:
                logger.warning(f"⚠️ Skipping empty Chatterbox segment {i+1}")
                continue

            temp_file = segment_dir / f"{output_file.stem}_segment_{i+1}_{voice_type}.wav"
            chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=MULTI_VOICE_CHUNK_SIZE)
            segment_temp_files = []

            for j, chunk in enumerate(chunks):
                chunk_temp = segment_dir / f"{output_file.stem}_seg{i+1}_{voice_type}_chunk{j+1}.wav"
                self._generate_chatterbox_audio_to_file(chunk, voice, chunk_temp)
                segment_temp_files.append(chunk_temp)

            if len(segment_temp_files) > 1:
                segment_audio = AudioSegment.empty()
                for chunk_temp in segment_temp_files:
                    segment_audio += AudioSegment.from_wav(str(chunk_temp))
                segment_audio.export(str(temp_file), format="wav")
            else:
                shutil.copy2(segment_temp_files[0], temp_file)

            if not temp_file.exists() or temp_file.stat().st_size == 0:
                raise RuntimeError(f"Chatterbox segment {i+1} generation failed")
            temp_files.append(temp_file)

        if not temp_files:
            raise RuntimeError("No Chatterbox segments were generated successfully")

        combined = AudioSegment.empty()
        for temp_file in temp_files:
            combined += AudioSegment.from_wav(str(temp_file))
        combined.export(str(output_file), format="mp3")

        if not output_file.exists() or output_file.stat().st_size == 0:
            raise RuntimeError(f"Chatterbox final output file was not created: {output_file}")

    def _generate_kokoro_audio_to_file(
        self,
        text: str,
        voice: str,
        output_file: Path,
        pipeline=None,
    ) -> None:
        """Generate Kokoro audio and save it to WAV or MP3 based on suffix."""
        import numpy as np
        import soundfile as sf
        from pydub import AudioSegment
        import queue

        if pipeline is None:
            pipeline = self._get_kokoro_pipeline(voice)

        # Kokoro inference can stall on some inputs (esp. long text without newlines).
        # Run synthesis in a separate thread with a hard timeout so the GUI doesn't freeze forever.
        q: "queue.Queue[tuple]" = queue.Queue()

        def _synth() -> None:
            try:
                parts = []
                piece_count = 0
                started = time.time()
                for _, _, audio in pipeline(
                    text,
                    voice=voice,
                    speed=1.0,
                    split_pattern=KOKORO_SPLIT_PATTERN,
                ):
                    piece_count += 1
                    if audio is not None and len(audio) > 0:
                        parts.append(audio)
                    if piece_count == 1:
                        logger.debug(
                            "Kokoro first audio piece received (voice=%s, text_len=%d, t=%.2fs)",
                            voice,
                            len(text),
                            time.time() - started,
                        )
                q.put(("ok", parts))
            except Exception as e:
                q.put(("err", e, traceback.format_exc()))

        t = threading.Thread(
            target=_synth,
            daemon=True,
            name=f"kokoro_synth_{voice}",
        )
        t.start()
        t.join(timeout=KOKORO_SYNTH_TIMEOUT_SECONDS)
        if t.is_alive():
            raise RuntimeError(
                "Kokoro synthesis timed out after "
                f"{KOKORO_SYNTH_TIMEOUT_SECONDS}s (voice='{voice}', text_len={len(text)}). "
                "This usually happens on long text without good split points. "
                "Try reducing multi-voice chunk size or add punctuation/newlines."
            )

        if q.empty():
            raise RuntimeError(
                f"Kokoro synthesis ended unexpectedly with no result (voice='{voice}', text_len={len(text)})"
            )

        status = q.get()
        if status[0] == "err":
            _, e, tb = status
            raise RuntimeError(f"Kokoro synthesis failed (voice='{voice}', text_len={len(text)}): {e}\n{tb}") from e

        _, audio_parts = status
        if not audio_parts:
            raise RuntimeError(f"Kokoro produced no audio for voice '{voice}'")

        combined_audio = np.concatenate(audio_parts)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        if output_file.suffix.lower() == ".mp3":
            temp_wav = output_file.with_suffix(".wav")
            sf.write(str(temp_wav), combined_audio, 24000)
            AudioSegment.from_wav(str(temp_wav)).export(str(output_file), format="mp3")
            temp_wav.unlink(missing_ok=True)
        else:
            sf.write(str(output_file), combined_audio, 24000)

        if not output_file.exists() or output_file.stat().st_size == 0:
            raise RuntimeError(f"Kokoro output file was not created correctly: {output_file}")

    def _pydub_export_combined(self, combined, output_file: Path) -> None:
        """Write a combined pydub AudioSegment; format follows output_file suffix (.wav / .mp3)."""
        suffix = output_file.suffix.lower()
        if suffix == ".wav":
            combined.export(str(output_file), format="wav")
        elif suffix == ".mp3":
            combined.export(str(output_file), format="mp3")
        else:
            combined.export(str(output_file), format=suffix.lstrip(".") or "wav")

    @contextmanager
    def _single_voice_chunk_timer(
        self,
        chunk_index: int,
        total_chunks: int,
        char_count: int,
        engine_name: str,
        timing_log_path: Optional[Path] = None,
    ):
        """Log and display wall time for each single-voice chunk; optionally append to a timing file."""
        t0 = time.time()
        start_msg = (
            f"{engine_name}: chunk {chunk_index}/{total_chunks} "
            f"({char_count} chars) — generating..."
        )
        logger.info(start_msg)
        self._safe_widget_update(self.status_label, "configure", text=start_msg)
        try:
            yield
        finally:
            elapsed = time.time() - t0
            finish_msg = (
                f"{engine_name}: chunk {chunk_index}/{total_chunks} "
                f"done in {elapsed:.1f}s"
            )
            logger.info(finish_msg)
            self._safe_widget_update(self.status_label, "configure", text=finish_msg)
            if timing_log_path is not None:
                timing_log_path.parent.mkdir(parents=True, exist_ok=True)
                write_header = not timing_log_path.exists()
                with timing_log_path.open("a", encoding="utf-8") as f:
                    if write_header:
                        f.write("chunk\tchars\tseconds\tengine\n")
                    f.write(
                        f"{chunk_index}/{total_chunks}\t{char_count}\t{elapsed:.2f}\t{engine_name}\n"
                    )

    def _generate_kokoro_single_voice_chunks_parallel(
        self,
        chunks: List[str],
        voice: str,
        segment_dir: Path,
        output_stem: str,
        timing_log: Path,
        workers: int,
    ) -> List[Path]:
        """Synthesize Kokoro single-voice chunks in parallel; returns paths in chunk order."""
        from concurrent.futures import ThreadPoolExecutor, as_completed

        total = len(chunks)
        temp_files: List[Optional[Path]] = [None] * total
        completed = 0
        completed_lock = threading.Lock()

        def _run_one(idx: int, chunk: str) -> Tuple[int, Path]:
            temp_file = segment_dir / f"{output_stem}_chunk{idx+1}_of_{total}.wav"
            pipeline = self._get_kokoro_pipeline_for_worker(voice)
            t0 = time.time()
            logger.info(
                "Kokoro chunk %s/%s (%s chars) [parallel worker] started",
                idx + 1,
                total,
                len(chunk),
            )
            self._generate_kokoro_audio_to_file(chunk, voice, temp_file, pipeline=pipeline)
            elapsed = time.time() - t0
            logger.info(
                "Kokoro chunk %s/%s done in %.1fs [parallel worker]",
                idx + 1,
                total,
                elapsed,
            )
            self._append_kokoro_chunk_timing(timing_log, idx + 1, total, len(chunk), elapsed)
            nonlocal completed
            with completed_lock:
                completed += 1
                done = completed
            self._safe_widget_update(
                self.status_label,
                "configure",
                text=f"Kokoro: {done}/{total} chunks done ({workers} parallel)",
            )
            return idx, temp_file

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [
                executor.submit(_run_one, idx, chunk) for idx, chunk in enumerate(chunks)
            ]
            for fut in as_completed(futures):
                idx, temp_file = fut.result()
                temp_files[idx] = temp_file

        if any(p is None for p in temp_files):
            raise RuntimeError("Kokoro parallel chunk generation did not produce all chunk files")
        return list(temp_files)  # type: ignore[arg-type]

    def _generate_kokoro_single_voice(self, cleaned_text: str, output_file: Path) -> None:
        """
        Single-voice Kokoro: short text in one synth when safe; longer text uses fewer large chunks
        (avoids burning the full timeout on a doomed one-shot, then many tiny chunks).
        """
        from pydub import AudioSegment

        if not getattr(self, "tts_voice", None):
            raise ValueError("Kokoro voice not set. Please reload the model.")

        voice = self.tts_voice

        if (
            KOKORO_SINGLE_VOICE_DIRECT_MAX_CHARS > 0
            and len(cleaned_text) <= KOKORO_SINGLE_VOICE_DIRECT_MAX_CHARS
        ):
            try:
                self._generate_kokoro_audio_to_file(cleaned_text, voice, output_file)
                return
            except RuntimeError as e:
                msg = str(e)
                if (
                    "Kokoro synthesis timed out" not in msg
                    and "Kokoro produced no audio for voice" not in msg
                ):
                    raise
                logger.warning(
                    "Kokoro direct single-voice failed (%s). Using chunked mode (chunk=%d).",
                    msg.splitlines()[0],
                    KOKORO_SINGLE_VOICE_CHUNK_SIZE,
                )

        chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=KOKORO_SINGLE_VOICE_CHUNK_SIZE)
        if len(chunks) == 1:
            segment_dir = self._segment_output_dir(output_file)
            timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
            with self._single_voice_chunk_timer(1, 1, len(chunks[0]), "Kokoro", timing_log):
                self._generate_kokoro_audio_to_file(chunks[0], voice, output_file)
            return

        segment_dir = self._segment_output_dir(output_file)
        timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
        total_t0 = time.time()
        workers = min(KOKORO_PARALLEL_WORKERS, len(chunks))
        if workers > 1:
            logger.info(
                "Kokoro single-voice: generating %s chunks with %s parallel workers",
                len(chunks),
                workers,
            )
            self._safe_widget_update(
                self.status_label,
                "configure",
                text=f"Kokoro: {len(chunks)} chunks ({workers} parallel)...",
            )
            temp_files = self._generate_kokoro_single_voice_chunks_parallel(
                chunks, voice, segment_dir, output_file.stem, timing_log, workers
            )
        else:
            temp_files = []
            for idx, chunk in enumerate(chunks):
                temp_file = segment_dir / f"{output_file.stem}_chunk{idx+1}_of_{len(chunks)}.wav"
                with self._single_voice_chunk_timer(
                    idx + 1, len(chunks), len(chunk), "Kokoro", timing_log
                ):
                    self._generate_kokoro_audio_to_file(chunk, voice, temp_file)
                temp_files.append(temp_file)

        logger.info(
            "Kokoro single-voice: all %s chunks finished in %.1fs total",
            len(chunks),
            time.time() - total_t0,
        )

        combined = AudioSegment.empty()
        for tf in temp_files:
            combined += AudioSegment.from_wav(str(tf))
        self._pydub_export_combined(combined, output_file)

        if not output_file.exists() or output_file.stat().st_size == 0:
            raise RuntimeError(f"Kokoro final output file was not created: {output_file}")

    def _generate_multi_voice_audio_kokoro(self, segments: list, output_file: Path) -> None:
        """Generate multi-voice Kokoro audio while preserving segment/chunk files."""
        from pydub import AudioSegment

        if not segments:
            raise ValueError("No segments to process")

        segment_dir = self._segment_output_dir(output_file)
        temp_files = []

        logger.info(f"🔊 Starting Kokoro multi-voice generation for {len(segments)} segments")
        logger.info(f"   Final output file: {output_file.name}")
        logger.info(f"   Segment debug directory: {segment_dir}")

        for i, (voice_type, text) in enumerate(segments):
            if voice_type == "male":
                voice = self.male_voice
            elif voice_type == "female":
                voice = self.female_voice
            else:
                voice = getattr(self, "narrator_voice", KOKORO_DEFAULT_NARRATOR_VOICE)

            cleaned_text = self._clean_text_for_tts(text)
            if not cleaned_text:
                logger.warning(f"⚠️ Skipping empty Kokoro segment {i+1}")
                continue

            temp_file = segment_dir / f"{output_file.stem}_segment_{i+1}_{voice_type}.wav"
            chunks = self._split_text_into_chunks(
                cleaned_text, max_chunk_size=KOKORO_MULTI_VOICE_INNER_CHUNK_SIZE
            )
            segment_temp_files = []

            for j, chunk in enumerate(chunks):
                chunk_temp = segment_dir / f"{output_file.stem}_seg{i+1}_{voice_type}_chunk{j+1}.wav"
                candidates = self._kokoro_chunk_voice_candidates(voice)
                last_err: Optional[RuntimeError] = None
                used_voice: Optional[str] = None
                for candidate in candidates:
                    try:
                        self._generate_kokoro_audio_to_file(chunk, candidate, chunk_temp)
                        used_voice = candidate
                        break
                    except RuntimeError as e:
                        msg = str(e)
                        if (
                            "Kokoro produced no audio for voice" in msg
                            or "Kokoro synthesis timed out" in msg
                            or "RemoteEntryNotFoundError" in msg
                            or "404 Not Found" in msg
                            or "Entry Not Found" in msg
                        ):
                            last_err = e
                            continue
                        raise
                if used_voice is None:
                    raise RuntimeError(
                        f"Kokoro could not synthesize chunk (seg={i + 1} chunk={j + 1}, primary_voice={voice!r}). "
                        f"Tried voices in order: {candidates}. Last error: {last_err}"
                    ) from last_err
                if used_voice != voice:
                    logger.warning(
                        "Kokoro chunk used voice '%s' instead of '%s' (seg=%d chunk=%d).",
                        used_voice,
                        voice,
                        i + 1,
                        j + 1,
                    )
                segment_temp_files.append(chunk_temp)

            if len(segment_temp_files) > 1:
                segment_audio = AudioSegment.empty()
                for chunk_temp in segment_temp_files:
                    segment_audio += AudioSegment.from_wav(str(chunk_temp))
                segment_audio.export(str(temp_file), format="wav")
            else:
                shutil.copy2(segment_temp_files[0], temp_file)

            if not temp_file.exists() or temp_file.stat().st_size == 0:
                raise RuntimeError(f"Kokoro segment {i+1} generation failed")
            temp_files.append(temp_file)

        if not temp_files:
            raise RuntimeError("No Kokoro segments were generated successfully")

        combined = AudioSegment.empty()
        for temp_file in temp_files:
            combined += AudioSegment.from_wav(str(temp_file))
        self._pydub_export_combined(combined, output_file)

        if not output_file.exists() or output_file.stat().st_size == 0:
            raise RuntimeError(f"Kokoro final output file was not created: {output_file}")

    async def _diagnose_edge_tts_no_audio(
        self,
        text: str,
        failed_voice: str,
        fallback_voice: str,
        debug_dir: Path,
        run_id: str,
        segment_index: int,
        chunk_index: int,
    ) -> None:
        """Run focused probes to determine why Edge-TTS returned no audio."""
        import edge_tts

        normalized_text = re.sub(r"^[\s'\"“”‘’.,!?;:()\-]+", "", text).strip()

        # region agent log
        _write_agent_debug_log(
            "tts_gui.py:96",
            "Prepared NoAudioReceived diagnostics",
            {
                "segment_index": segment_index,
                "chunk_index": chunk_index,
                "failed_voice": failed_voice,
                "fallback_voice": fallback_voice,
                "text_length": len(text),
                "normalized_length": len(normalized_text),
                "starts_with": text[:5],
                "first_char_codes": [ord(ch) for ch in text[:8]],
                "has_non_ascii": any(ord(ch) > 127 for ch in text),
            },
            run_id,
            "H6",
        )
        # endregion

        probes = [
            ("same_voice_same_text", failed_voice, text, "H6"),
            ("same_voice_normalized_text", failed_voice, normalized_text or text, "H7"),
            ("fallback_voice_same_text", fallback_voice, text, "H8"),
        ]

        for probe_name, voice, probe_text, hypothesis_id in probes:
            probe_path = debug_dir / f"probe_seg{segment_index}_chunk{chunk_index}_{probe_name}.mp3"
            try:
                communicate = edge_tts.Communicate(probe_text, voice)
                await communicate.save(str(probe_path))
                success = probe_path.exists() and probe_path.stat().st_size > 0
                # region agent log
                _write_agent_debug_log(
                    "tts_gui.py:120",
                    "Completed Edge-TTS diagnostic probe",
                    {
                        "probe_name": probe_name,
                        "voice": voice,
                        "text_length": len(probe_text),
                        "success": success,
                        "output_path": str(probe_path),
                        "size_bytes": probe_path.stat().st_size if probe_path.exists() else 0,
                    },
                    run_id,
                    hypothesis_id,
                )
                # endregion
            except Exception as probe_error:
                # region agent log
                _write_agent_debug_log(
                    "tts_gui.py:134",
                    "Edge-TTS diagnostic probe failed",
                    {
                        "probe_name": probe_name,
                        "voice": voice,
                        "text_length": len(probe_text),
                        "output_path": str(probe_path),
                        "error_type": type(probe_error).__name__,
                        "error_message": str(probe_error),
                    },
                    run_id,
                    hypothesis_id,
                )
                # endregion

    
    def __init__(self):
        super().__init__()
        
        # TTS variables
        self.tts_model = None
        self.is_generating = False
        self.processing_queue = []  # Queue of files to process
        self.current_file_index = 0  # Current file being processed
        self.queue_processing = False  # Whether queue is being processed

        self.chatgpt_api_key = os.getenv("OPENAI_API_KEY")
        self.use_chatgpt_speaker_detection = bool(self.chatgpt_api_key)
        self.male_voice = DEFAULT_MALE_VOICE
        self.female_voice = DEFAULT_FEMALE_VOICE
        self._is_destroyed = False  # Track if window is destroyed
        self._kokoro_timing_lock = threading.Lock()
        self._kokoro_worker_local = threading.local()
        
        # Configure appearance
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        
        # Setup window
        self._setup_window()
        self._create_widgets()
        self._setup_layout()
        
        logger.info("TTS GUI initialized successfully")
    
    def _setup_window(self) -> None:
        """Configure the main window."""
        self.title("Text-to-Speech - Novel Scraper")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(800, 700)
        
        # Center window on screen
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (WINDOW_WIDTH // 2)
        y = (self.winfo_screenheight() // 2) - (WINDOW_HEIGHT // 2)
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{x}+{y}")
        
        # Configure grid weights
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
    
    def _create_widgets(self):
        """Create all GUI widgets."""
        # Navigation Frame
        self.nav_frame = ctk.CTkFrame(self)
        self.nav_frame.grid_columnconfigure(1, weight=1)
        
        self.back_button = ctk.CTkButton(
            self.nav_frame,
            text="← Back to Home",
            font=ctk.CTkFont(size=12),
            width=120,
            height=30,
            command=self._go_back_to_home
        )
        
        self.title_label = ctk.CTkLabel(
            self.nav_frame,
            text="🎤 Text-to-Speech",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        
        # Main Content Frame
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid_columnconfigure(0, weight=1)
        
        # Voice Selection Frame
        self.voice_frame = ctk.CTkFrame(self.main_frame)
        self.voice_frame.grid_columnconfigure(1, weight=1)
        
        self.voice_label = ctk.CTkLabel(
            self.voice_frame,
            text="Voice Model:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        # Voice selection dropdown
        self.voice_var = ctk.StringVar(value="edge-tts_en-US-AriaNeural")
        self.voice_dropdown = ctk.CTkOptionMenu(
            self.voice_frame,
            values=[
                "edge-tts_en-US-AriaNeural",
                "edge-tts_en-US-DavisNeural", 
                "edge-tts_en-US-JennyNeural",
                "edge-tts_en-US-GuyNeural",
                "edge-tts_en-US-AmberNeural",
                "edge-tts_en-US-AnaNeural",
                "edge-tts_en-US-AshleyNeural",
                "edge-tts_en-US-BrandonNeural",
                "edge-tts_en-US-ChristopherNeural",
                "edge-tts_en-US-CoraNeural",
                "edge-tts_en-US-ElizabethNeural",
                "edge-tts_en-US-EmmaNeural",
                "edge-tts_en-US-EricNeural",
                "edge-tts_en-US-JacobNeural",
                "edge-tts_en-US-JaneNeural",
                "edge-tts_en-US-JasonNeural",
                "edge-tts_en-US-MichelleNeural",
                "edge-tts_en-US-MonicaNeural",
                "edge-tts_en-US-NancyNeural",
                "edge-tts_en-US-RogerNeural",
                "edge-tts_en-US-SaraNeural",
                "edge-tts_en-US-TonyNeural",
                "kokoro_af_heart",
                "kokoro_af_bella",
                "kokoro_am_adam",
                "kokoro_am_michael",
                "chatterbox_default",
                "piper_en_US_amy_medium",
                "piper_en_US_arctic_medium",
                "piper_en_US_bryce_medium"
            ],
            variable=self.voice_var,
            font=ctk.CTkFont(size=12)
        )
        
        self.load_model_button = ctk.CTkButton(
            self.voice_frame,
            text="Load Model",
            font=ctk.CTkFont(size=12),
            width=100,
            command=self._load_model
        )
        
        self.install_coqui_button = ctk.CTkButton(
            self.voice_frame,
            text="TTS Help",
            font=ctk.CTkFont(size=10),
            width=120,
            height=25,
            command=self._show_coqui_install_help
        )

        self.multi_voice_checkbox = ctk.CTkCheckBox(
            master = self.main_frame,
            text = "Multi voice generation",
            text_color = "Red",
            command = self._update_multi_voice_color

        )
        
        self.model_status_label = ctk.CTkLabel(
            self.voice_frame,
            text="Model not loaded",
            font=ctk.CTkFont(size=10),
            text_color="orange"
        )
        
        # Text Input Frame
        self.text_frame = ctk.CTkFrame(self.main_frame)
        self.text_frame.grid_columnconfigure(0, weight=1)
        self.text_frame.grid_rowconfigure(1, weight=1)
        
        self.text_label = ctk.CTkLabel(
            self.text_frame,
            text="Text to Convert:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.text_input = ctk.CTkTextbox(
            self.text_frame,
            height=200,
            font=ctk.CTkFont(size=12),
            wrap="word"
        )
        
        # File loading buttons
        self.file_buttons_frame = ctk.CTkFrame(self.text_frame)
        
        self.load_file_button = ctk.CTkButton(
            self.file_buttons_frame,
            text="📁 Load from File",
            font=ctk.CTkFont(size=12),
            width=120,
            command=self._load_text_from_file
        )
        
        self.add_to_queue_button = ctk.CTkButton(
            self.file_buttons_frame,
            text="➕ Add Files to Queue",
            font=ctk.CTkFont(size=12),
            width=150,
            command=self._add_files_to_queue
        )
        
        # Controls Frame
        self.controls_frame = ctk.CTkFrame(self.main_frame)
        self.controls_frame.grid_columnconfigure(0, weight=1)
        self.controls_frame.grid_columnconfigure(1, weight=1)
        
        self.generate_button = ctk.CTkButton(
            self.controls_frame,
            text="🎵 Generate Speech",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=40,
            command=self._generate_speech
        )
        
        self.play_button = ctk.CTkButton(
            self.controls_frame,
            text="▶️ Play Audio",
            font=ctk.CTkFont(size=12),
            height=35,
            command=self._play_audio,
            state="disabled"
        )
        
        self.save_button = ctk.CTkButton(
            self.controls_frame,
            text="💾 Save Audio",
            font=ctk.CTkFont(size=12),
            height=35,
            command=self._save_audio,
            state="disabled"
        )
        
        # Queue Frame
        self.queue_frame = ctk.CTkFrame(self.main_frame)
        self.queue_frame.grid_columnconfigure(0, weight=1)
        self.queue_frame.grid_rowconfigure(1, weight=1)
        
        self.queue_label = ctk.CTkLabel(
            self.queue_frame,
            text="Processing Queue:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.queue_listbox_frame = ctk.CTkScrollableFrame(self.queue_frame)
        self.queue_listbox_frame.grid_columnconfigure(0, weight=1)
        
        self.queue_info_label = ctk.CTkLabel(
            self.queue_frame,
            text="No files in queue",
            font=ctk.CTkFont(size=11),
            text_color="gray"
        )
        
        self.queue_controls_frame = ctk.CTkFrame(self.queue_frame)
        self.queue_controls_frame.grid_columnconfigure(1, weight=1)
        
        self.clear_queue_button = ctk.CTkButton(
            self.queue_controls_frame,
            text="Clear Queue",
            font=ctk.CTkFont(size=11),
            width=100,
            height=25,
            command=self._clear_queue
        )
        
        self.process_queue_button = ctk.CTkButton(
            self.queue_controls_frame,
            text="▶️ Process Queue",
            font=ctk.CTkFont(size=12, weight="bold"),
            width=140,
            height=30,
            command=self._start_queue_processing
        )
        
        # Status Frame
        self.status_frame = ctk.CTkFrame(self.main_frame)
        self.status_frame.grid_columnconfigure(0, weight=1)
        
        self.status_label = ctk.CTkLabel(
            self.status_frame,
            text="Ready",
            font=ctk.CTkFont(size=12)
        )
        
        self.progress_bar = ctk.CTkProgressBar(
            self.status_frame,
            height=20
        )
        self.progress_bar.set(0)
        
        # Audio file path
        self.current_audio_file = None
        self.current_input_file = None  # Store current input file path for naming
        self.queue_file_labels = []  # Store labels for queue display
    
    def _setup_layout(self):
        """Setup the layout of all widgets."""
        # Navigation frame
        self.nav_frame.grid(row=0, column=0, padx=20, pady=20, sticky="ew")
        self.back_button.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.title_label.grid(row=0, column=1, padx=10, pady=10)
        
        # Main frame
        self.main_frame.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        # Configure main_frame grid weights
        self.main_frame.grid_rowconfigure(1, weight=1)  # Text frame
        self.main_frame.grid_rowconfigure(2, weight=1)  # Queue frame
        
        # Voice selection frame
        self.voice_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.voice_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.voice_dropdown.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.load_model_button.grid(row=0, column=2, padx=10, pady=10, sticky="e")
        self.install_coqui_button.grid(row=0, column=3, padx=10, pady=10, sticky="e")
        self.model_status_label.grid(row=1, column=0, columnspan=4, padx=10, pady=(0, 10), sticky="w")
        self.multi_voice_checkbox.grid(row = 0, column = 1, padx = 10, pady = 10, sticky = "w")
        
        # Text input frame
        self.text_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.text_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.file_buttons_frame.grid(row=0, column=1, padx=10, pady=10, sticky="e")
        self.load_file_button.grid(row=0, column=0, padx=5, pady=5, sticky="e")
        self.add_to_queue_button.grid(row=0, column=1, padx=5, pady=5, sticky="e")
        self.text_input.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="nsew")
        
        # Queue frame
        self.queue_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.queue_label.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="w")
        self.queue_listbox_frame.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        self.queue_info_label.grid(row=2, column=0, padx=10, pady=5, sticky="w")
        self.queue_controls_frame.grid(row=3, column=0, padx=10, pady=(5, 10), sticky="ew")
        self.clear_queue_button.grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.process_queue_button.grid(row=0, column=2, padx=5, pady=5, sticky="e")
        
        # Controls frame
        self.controls_frame.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.generate_button.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.play_button.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.save_button.grid(row=1, column=1, padx=10, pady=10, sticky="ew")
        
        # Status frame
        self.status_frame.grid(row=4, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.status_label.grid(row=0, column=0, padx=10, pady=5, sticky="ew")
        self.progress_bar.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")

    def _update_multi_voice_color(self):
        if self.multi_voice_checkbox.get():
            self.multi_voice_checkbox.configure(text_color = "Green")
        else:
            self.multi_voice_checkbox.configure(text_color = "Red")
    
    def _load_model(self):
        """Load the selected TTS model."""
        if self.is_generating:
            messagebox.showwarning("Warning", "Please wait for current operation to complete.")
            return
        
        model_name = self.voice_var.get()
        self.model_status_label.configure(text="Loading model...", text_color="yellow")
        self.load_model_button.configure(state="disabled")
        
        # Run model loading in a separate thread
        thread = threading.Thread(target=self._load_model_thread, args=(model_name,))
        thread.daemon = True
        thread.start()
    
    def _load_model_thread(self, model_name: str):
        """Load TTS model in background thread."""
        try:
            # Check if it's a CoquiTTS model
            if model_name.startswith("coqui_"):
                try:
                    from coqui_compat import TTS, COQUI_AVAILABLE
                    if not COQUI_AVAILABLE:
                        raise Exception("CoquiTTS not available. Please install with: pip install TTS torch torchaudio")
                    
                    coqui_model = model_name.replace("coqui_", "")
                    self.tts_model = TTS(coqui_model)
                    self.tts_engine_type = "coqui"
                    self.model_status_label.configure(text=f"CoquiTTS Model loaded: {coqui_model}", text_color="green")
                    logger.info(f"CoquiTTS model loaded successfully: {coqui_model}")
                except ImportError:
                    raise Exception("CoquiTTS not available. Please install with: pip install TTS torch torchaudio")
                except Exception as e:
                    raise Exception(f"Failed to load CoquiTTS model: {str(e)}")
            
            # Check if it's an Edge-TTS model
            elif model_name.startswith("edge-tts_"):
                try:
                    import edge_tts
                    self.tts_model = edge_tts
                    self.tts_engine_type = "edge"
                    self.tts_voice = model_name.replace("edge-tts_", "")
                    self.male_voice = DEFAULT_MALE_VOICE
                    self.female_voice = DEFAULT_FEMALE_VOICE
                    self.model_status_label.configure(text=f"Edge-TTS Neural Voice loaded: {self.tts_voice}", text_color="green")
                    logger.info(f"Edge-TTS voice loaded successfully: {self.tts_voice}")
                except ImportError:
                    raise Exception("Edge-TTS not available. Please install with: pip install edge-tts")
                except Exception as e:
                    raise Exception(f"Failed to load Edge-TTS voice: {str(e)}")

            elif model_name.startswith("kokoro_"):
                try:
                    from kokoro import KPipeline

                    voice_name = model_name.replace("kokoro_", "")
                    lang_code = self._get_kokoro_lang_code(voice_name)
                    self.tts_model = KPipeline(lang_code=lang_code)
                    self.tts_engine_type = "kokoro"
                    self.tts_voice = voice_name
                    self._kokoro_lang_code = lang_code

                    # Validate requested defaults against installed Kokoro voices.
                    # Some installs do not include all voice IDs (e.g. am_liam), which otherwise yields "no audio".
                    try:
                        kokoro_voice_ids = self._get_kokoro_voice_ids(self.tts_model)
                    except Exception:
                        kokoro_voice_ids = list(KOKORO_FALLBACK_VOICES)

                    self.narrator_voice = self._pick_kokoro_voice(
                        KOKORO_DEFAULT_NARRATOR_VOICE, kokoro_voice_ids, "am_"
                    )
                    self.male_voice = self._pick_kokoro_voice(
                        KOKORO_DEFAULT_MALE_VOICE, kokoro_voice_ids, "am_"
                    )
                    self.female_voice = self._pick_kokoro_voice(
                        KOKORO_DEFAULT_FEMALE_VOICE, kokoro_voice_ids, "af_"
                    )
                    self._kokoro_voice_ids = list(kokoro_voice_ids)

                    if self.narrator_voice != KOKORO_DEFAULT_NARRATOR_VOICE:
                        logger.warning(
                            "Kokoro narrator voice '%s' not available; falling back to '%s'. Available voices: %s",
                            KOKORO_DEFAULT_NARRATOR_VOICE,
                            self.narrator_voice,
                            kokoro_voice_ids,
                        )
                    if self.male_voice != KOKORO_DEFAULT_MALE_VOICE:
                        logger.warning(
                            "Kokoro male voice '%s' not available; falling back to '%s'. Available voices: %s",
                            KOKORO_DEFAULT_MALE_VOICE,
                            self.male_voice,
                            kokoro_voice_ids,
                        )
                    if self.female_voice != KOKORO_DEFAULT_FEMALE_VOICE:
                        logger.warning(
                            "Kokoro female voice '%s' not available; falling back to '%s'. Available voices: %s",
                            KOKORO_DEFAULT_FEMALE_VOICE,
                            self.female_voice,
                            kokoro_voice_ids,
                        )
                    self.model_status_label.configure(text=f"Kokoro voice loaded: {voice_name}", text_color="green")
                    logger.info(f"Kokoro voice loaded successfully: {voice_name}")

                    # Expand dropdown with discovered Kokoro voices (best-effort)
                    try:
                        kokoro_voice_ids = self._get_kokoro_voice_ids(self.tts_model)
                        kokoro_entries = [f"kokoro_{v}" for v in kokoro_voice_ids]
                        current_values = list(getattr(self.voice_dropdown, "cget")("values"))
                        # Replace any existing kokoro_* entries with the expanded list
                        filtered = [v for v in current_values if not str(v).startswith("kokoro_")]
                        new_values = []
                        for v in filtered + kokoro_entries:
                            if v not in new_values:
                                new_values.append(v)
                        self._safe_widget_update(self.voice_dropdown, "configure", values=new_values)
                    except Exception:
                        logger.debug("Kokoro voice discovery failed; leaving dropdown unchanged.", exc_info=True)
                except ImportError:
                    raise Exception("Kokoro TTS not available. Please install with: pip install kokoro")
                except Exception as e:
                    raise Exception(
                        f"Failed to load Kokoro voice: {str(e)}. "
                        "On Windows, you may also need espeak-ng installed for Kokoro."
                    )

            elif model_name.startswith("chatterbox_"):
                try:
                    from chatterbox.tts import ChatterboxTTS

                    self.tts_model = ChatterboxTTS.from_pretrained(device=self._get_chatterbox_device())
                    self.tts_engine_type = "chatterbox"
                    self.tts_voice = CHATTERBOX_NARRATOR_VOICE
                    self.male_voice = CHATTERBOX_MALE_VOICE
                    self.female_voice = CHATTERBOX_FEMALE_VOICE
                    self.model_status_label.configure(text="Chatterbox model loaded", text_color="green")
                    logger.info("Chatterbox model loaded successfully")
                except ImportError:
                    raise Exception("Chatterbox TTS not available. Please install with: pip install chatterbox-tts")
                except Exception as e:
                    raise Exception(
                        f"Failed to load Chatterbox model: {str(e)}. "
                        "Make sure model download requirements and Hugging Face access are available."
                    )
            
            elif model_name.startswith("piper_"):
                try:
                    from piper import PiperVoice

                    model_paths = {
                        "piper_en_US_amy_medium": r"E:\Learning-Python\Piper_Voices\en_US-amy-medium.onnx",
                        "piper_en_US_arctic_medium": r"E:\Learning-Python\Piper_Voices\en_US-arctic-medium.onnx",
                        "piper_en_US_bryce_medium": r"E:\Learning-Python\Piper_Voices\en_US-bryce-medium.onnx"
                    }

                    voice_name = model_name
                    if voice_name not in model_paths:
                        raise Exception(f"Piper voice '{voice_name}' not configured. Please add model path.")
                    
                    model_path = Path(model_paths[voice_name])
                    if not model_path.exists():
                        raise Exception(f"Piper model file not found: {model_path}. Please download from https://github.com/rhasspy/piper-voices")
                    
                    self.tts_model = PiperVoice.load(str(model_path))
                    self.tts_engine_type = "piper"
                    self.model_status_label.configure(text=f"Piper voice loaded: {voice_name}", text_color="green")
                    logger.info(f"Piper voice loaded successfully: {voice_name}")
                except ImportError:
                    raise Exception("Piper TTS not available. Please install with: pip install piper-tts")
                except Exception as e:
                    raise Exception(f"Failed to load Piper voice: {str(e)}")

            
            
            # Use pyttsx3 for system voices
            else:
                import pyttsx3
                self.tts_model = pyttsx3.init()
                self.tts_engine_type = "pyttsx3"
                
                # Set voice if specified
                if model_name != "pyttsx3_default":
                    voice_name = model_name.replace("pyttsx3_", "").replace("_", " ")
                    voices = self.tts_model.getProperty('voices')
                    for voice in voices:
                        if voice_name.lower() in voice.name.lower():
                            self.tts_model.setProperty('voice', voice.id)
                            break
                
                # Set speech rate and volume
                self.tts_model.setProperty('rate', 150)  # Speed of speech
                self.tts_model.setProperty('volume', 0.9)  # Volume level (0.0 to 1.0)
                
                self.model_status_label.configure(text=f"System TTS Engine loaded: {model_name}", text_color="green")
                logger.info(f"pyttsx3 engine loaded successfully: {model_name}")
            
        except Exception as e:
            error_msg = f"Failed to load TTS engine: {str(e)}"
            self.model_status_label.configure(text=error_msg, text_color="red")
            logger.error(f"TTS engine loading failed: {e}")
            
        finally:
            self.load_model_button.configure(state="normal")
    
    def _load_text_from_file(self):
        """Load text from a file."""
        file_path = filedialog.askopenfilename(
            title="Select text file",
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*")
            ]
        )
        
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    text = f.read()
                self.text_input.delete("1.0", "end")
                self.text_input.insert("1.0", text)
                # Store the file path for naming output
                self.current_input_file = file_path
                self.status_label.configure(text=f"Loaded text from {os.path.basename(file_path)}")
                logger.info(f"Text loaded from file: {file_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load file: {str(e)}")
                logger.error(f"Failed to load text file: {e}")
    
    def _clean_text_for_tts(self, text: str) -> str:
        """
        Clean and prepare text for TTS generation.
        
        Args:
            text: Raw text input
            
        Returns:
            Cleaned text ready for TTS, or empty string if invalid
        """
        if not text:
            return ""


        # Remove null bytes
        text = text.replace('\x00', '')
        
        # Remove control characters (except newlines and tabs)
        text = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F]', '', text)

        text, removed_chars = _remove_unsupported_tts_characters(text)
        if removed_chars:
            logger.info(
                "Removed %d unsupported character(s) for TTS (stylized Unicode, symbols, non-Latin scripts, etc.)",
                removed_chars,
            )
        
        # Normalize whitespace
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)

        text = text.strip()
        
        # Validate text
        if not text or len(text) < 1:
            return ""

        if len(text) > MAX_TEXT_LENGTH:
            logger.warning(f"Text is very long ({len(text)} chars). Truncating to {MAX_TEXT_LENGTH} chars. Edge-TTS may have issues.")
            text = text[:MAX_TEXT_LENGTH]

        return text
    
    def _analyze_speaker_with_chatgpt(self, text: str) -> Optional[str]:
        """
        Analyze text with ChatGPT to identify speaker genders.
        
        Args:
            text: Text to analyze
            
        Returns:
            Tagged text with bracket tags, or None if analysis fails
        """
        try:
            import openai
            if not self.chatgpt_api_key:
                return None

            client = openai.OpenAI(api_key=self.chatgpt_api_key)

            max_length = CHATGPT_MAX_LENGTH
            if len(text) > max_length:
                logger.warning(f"Text is very long ({len(text)} chars), analyzing in chunks")
                return self._analyze_speaker_chunked(client, text, max_length)

            prompt = f"""You are an expert multi-voice TTS tagging assistant.

Rules (follow them strictly):
- Use only these three tags: [male], [female], [narrator]
- Every piece of text must be wrapped in exactly one tag.
- Spoken dialogue: tag with the speaker's gender ([male] or [female]).
- Inner thoughts / internal monologue / thinking / "thought to himself/herself" etc.: ALWAYS tag with the CHARACTER'S gender ([male] or [female]), NEVER [narrator]. The character is thinking it, so it should use their voice.
- Pure narration / description / action that is not spoken or thought by anyone: use [narrator].

Output format example:
[narrator]The room was dark.[/narrator]
[male]I can't believe this is happening.[/male]
[female]"What do you mean?"[/female]
[male]*I have to get out of here,* he thought.[/male]

Now process the following story text and return ONLY the fully tagged version. Do not add any extra explanation.

Story text:
{text}
"""
            self._save_debug_text("chatgpt_prompt", "txt", prompt)
            logger.debug(
                "OpenAI request starting | model=%s | chars=%s",
                "gpt-4o-mini",
                len(text),
            )
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert multi-voice TTS tagging assistant. Always respond only with correctly tagged text using [male], [female], and [narrator]."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=12000
            )
            self._save_debug_json("chatgpt_response", response.model_dump())
            tagged_text = response.choices[0].message.content.strip()
            self._save_debug_text("chatgpt_tagged", "txt", tagged_text)
            logger.debug("OpenAI returned %s chars of tagged text", len(tagged_text))
            logger.info(f"ChatGPT speaker analysis complete")
            return tagged_text

        except ImportError:
            logger.debug("OpenAI package not installed, skipping ChatGPT analysis")
            return None
        except Exception as e:
            logger.error(f"ChatGPT analysis failed (continuing with single voice): {e}")
            return None

    def _analyze_speaker_chunked(self, client, text: str, max_length: int) -> Optional[str]:
        """
        Analyze long text by splitting into chunks and sending each to ChatGPT.

        Args:
            client: OpenAI client instance
            text: Full text to analyze
            max_length: Maximum length per chunk

        Returns:
            Combined tagged text, or None if analysis fails
        """
        try:
            # Split text into chunks at paragraph boundaries
            chunks = []
            paragraphs = re.split(r'\n\s*\n', text)
            current_chunk = ""

            for para in paragraphs:
                if len(current_chunk) + len(para) + 2 <= max_length:
                    current_chunk += ("\n\n" + para) if current_chunk else para
                else:
                    if current_chunk:
                        chunks.append(current_chunk)
                    current_chunk = para

            if current_chunk:
                chunks.append(current_chunk)

            if not chunks:
                return None

            logger.info(f"Analyzing {len(chunks)} text chunks with ChatGPT...")
            all_tagged = []

            for i, chunk in enumerate(chunks):
                logger.debug(f"   Analyzing chunk {i+1}/{len(chunks)} ({len(chunk)} chars)")
                prompt = f"""You are an expert multi-voice TTS tagging assistant.

Rules (follow them strictly):
- Use only these three tags: [male], [female], [narrator]
- Every piece of text must be wrapped in exactly one tag.
- Spoken dialogue: tag with the speaker's gender ([male] or [female]).
- Inner thoughts / internal monologue / thinking / "thought to himself/herself" etc.: ALWAYS tag with the CHARACTER'S gender ([male] or [female]), NEVER [narrator]. The character is thinking it, so it should use their voice.
- Pure narration / description / action that is not spoken or thought by anyone: use [narrator].

Output format example:
[narrator]The room was dark.[/narrator]
[male]I can't believe this is happening.[/male]
[female]"What do you mean?"[/female]
[male]*I have to get out of here,* he thought.[/male]

Now process the following story text and return ONLY the fully tagged version. Do not add any extra explanation.

Story text:
{chunk}
"""
                self._save_debug_text(f"chatgpt_chunk_{i+1}_prompt", "txt", prompt)

                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": "You are an expert multi-voice TTS tagging assistant. Always respond only with correctly tagged text using [male], [female], and [narrator]."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    max_tokens=12000
                )


                self._save_debug_json(f"chatgpt_chunk_{i+1}_response", response.model_dump())

                tagged_chunk = response.choices[0].message.content.strip()
                self._save_debug_text(f"chatgpt_chunk_{i+1}_tagged", "txt", tagged_chunk)
                all_tagged.append(tagged_chunk)
                logger.debug(f"   ✓ Chunk {i+1} analyzed")

            combined = "\n".join(all_tagged)
            logger.info(f"ChatGPT chunked speaker analysis complete ({len(chunks)} chunks)")
            return combined

        except Exception as e:
            logger.error(f"ChatGPT chunked analysis failed: {e}")
            return None
    
    def _parse_tagged_text(self, tagged_text: str) -> List[Tuple[str, str]]:
        """
        Parse ChatGPT-tagged text into voice segments.
        
        Args:
            tagged_text: Text with bracket tags ([male], [female], [narrator])
            
        Returns:
            List of tuples: [(voice_type, text), ...]
        """
        segments = []
        if not tagged_text:
            return segments

        pattern = r'\[(male|female|narrator)\](.*?)\[/\1\]'
        matches = re.findall(pattern, tagged_text, re.DOTALL)

        for voice_type, text in matches:
            text = text.strip()
            if text:
                if voice_type == "narrator":
                    voice_type = "neutral"
                segments.append((voice_type, text))
        
        if not segments:
            logger.warning("No tags found in ChatGPT response, using entire text as neutral")
            segments.append(("neutral", tagged_text.strip()))

        # region agent log
        _write_agent_debug_log(
            "tts_gui.py:760",
            "Parsed tagged text into segments",
            {
                "segment_count": len(segments),
                "voice_types": [voice_type for voice_type, _ in segments],
                "segment_lengths": [len(text) for _, text in segments],
            },
            "multi-voice-debug",
            "H1",
        )
        # endregion
        return segments

    async def _generate_multi_voice_audio_edge(self, segments: list, output_file: Path):
        import asyncio
        from pydub import AudioSegment

        if not segments:
            raise ValueError("No segments to process")

        segment_dir = self._segment_output_dir(output_file)
        run_id = f"multi_voice_{int(time.time() * 1000)}"

        logger.info(f"🔊 Starting multi-voice audio generation for {len(segments)} segments")
        logger.info(f"   Output directory: {output_file.parent}")
        logger.info(f"   Final output file: {output_file.name}")
        logger.info(f"   Segment debug directory: {segment_dir}")

        # region agent log
        _write_agent_debug_log(
            "tts_gui.py:780",
            "Entered multi-voice generation",
            {
                "segment_count": len(segments),
                "output_file": str(output_file),
                "segment_dir": str(segment_dir),
            },
            run_id,
            "H5",
        )
        # endregion

        temp_files = []

        try:
            for i, (voice_type, text) in enumerate(segments):
                logger.info(f"📝 Processing segment {i+1}/{len(segments)}: type={voice_type}, text_length={len(text)}")
                
                if voice_type == "male":
                    voice = self.male_voice
                elif voice_type == "female":
                    voice = self.female_voice
                else:
                    voice  = hasattr(self, 'tts_voice') and self.tts_voice or self.male_voice

                logger.debug(f"   Using voice: {voice}")

                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    logger.warning(f"⚠️  Skipping empty segment {i+1}")
                    continue

                # Save segment file in dedicated segments directory
                temp_file = segment_dir / f"{output_file.stem}_segment_{i+1}_{voice_type}.mp3"
                logger.debug(f"   Segment file will be saved to: {temp_file}")

                chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=MULTI_VOICE_CHUNK_SIZE)
                logger.debug(f"   Text split into {len(chunks)} chunk(s)")

                # region agent log
                _write_agent_debug_log(
                    "tts_gui.py:822",
                    "Prepared segment for generation",
                    {
                        "segment_index": i + 1,
                        "voice_type": voice_type,
                        "selected_voice": voice,
                        "raw_length": len(text),
                        "cleaned_length": len(cleaned_text),
                        "chunk_count": len(chunks),
                        "preview": cleaned_text[:160],
                    },
                    run_id,
                    "H2",
                )
                # endregion

                # Always save chunk files, even if there's only one chunk
                logger.info(f"   Generating {len(chunks)} audio chunk(s) for segment {i+1}...")
                segment_temp_files = []
                for j, chunk in enumerate(chunks):
                    # Save chunk file in dedicated segments directory with descriptive name
                    chunk_temp = segment_dir / f"{output_file.stem}_seg{i+1}_{voice_type}_chunk{j+1}.mp3"
                    logger.debug(f"      Generating chunk {j+1}/{len(chunks)}: {len(chunk)} chars → {chunk_temp}")
                    primary_voice = voice
                    fallback_voice = getattr(self, "tts_voice", self.male_voice)
                    
                    try:
                        # region agent log
                        _write_agent_debug_log(
                            "tts_gui.py:848",
                            "Starting Edge-TTS chunk request",
                            {
                                "segment_index": i + 1,
                                "chunk_index": j + 1,
                                "voice_type": voice_type,
                                "selected_voice": voice,
                                "chunk_length": len(chunk),
                                "chunk_preview": chunk[:160],
                                "chunk_path": str(chunk_temp),
                            },
                            run_id,
                            "H3",
                        )
                        # endregion
                        await self._edge_tts_save_with_retry(chunk, voice, chunk_temp)
                        
                        if chunk_temp.exists():
                            file_size = chunk_temp.stat().st_size
                            logger.info(f"      ✓ Chunk {j+1} saved: {chunk_temp.name} ({file_size} bytes)")
                            # region agent log
                            _write_agent_debug_log(
                                "tts_gui.py:867",
                                "Finished Edge-TTS chunk request",
                                {
                                    "segment_index": i + 1,
                                    "chunk_index": j + 1,
                                    "exists": True,
                                    "size_bytes": file_size,
                                    "chunk_path": str(chunk_temp),
                                },
                                run_id,
                                "H3",
                            )
                            # endregion
                        else:
                            raise Exception(f"Chunk {j+1} file was not created")
                            
                    except Exception as e:
                        if "NoAudioReceived" in str(e):
                            await self._diagnose_edge_tts_no_audio(
                                chunk,
                                primary_voice,
                                fallback_voice,
                                segment_dir,
                                run_id,
                                i + 1,
                                j + 1,
                            )
                            if primary_voice != fallback_voice:
                                # region agent log
                                _write_agent_debug_log(
                                    "tts_gui.py:892",
                                    "Retrying multi-voice chunk with fallback voice after NoAudioReceived",
                                    {
                                        "segment_index": i + 1,
                                        "chunk_index": j + 1,
                                        "voice_type": voice_type,
                                        "failed_voice": primary_voice,
                                        "fallback_voice": fallback_voice,
                                        "chunk_path": str(chunk_temp),
                                    },
                                    run_id,
                                    "H8",
                                )
                                # endregion
                                await self._edge_tts_save_with_retry(chunk, fallback_voice, chunk_temp)
                                if chunk_temp.exists() and chunk_temp.stat().st_size > 0:
                                    file_size = chunk_temp.stat().st_size
                                    # region agent log
                                    _write_agent_debug_log(
                                        "tts_gui.py:909",
                                        "Fallback voice recovered multi-voice chunk generation",
                                        {
                                            "segment_index": i + 1,
                                            "chunk_index": j + 1,
                                            "voice_type": voice_type,
                                            "failed_voice": primary_voice,
                                            "fallback_voice": fallback_voice,
                                            "size_bytes": file_size,
                                            "chunk_path": str(chunk_temp),
                                        },
                                        run_id,
                                        "H8",
                                    )
                                    # endregion
                                    logger.warning(
                                        "Recovered segment %s chunk %s with fallback voice %s after %s failed",
                                        i + 1,
                                        j + 1,
                                        fallback_voice,
                                        primary_voice,
                                    )
                                    segment_temp_files.append(chunk_temp)
                                    if j < len(chunks) - 1:
                                        await asyncio.sleep(EDGE_TTS_CHUNK_DELAY_SECONDS)
                                    continue
                        # region agent log
                        _write_agent_debug_log(
                            "tts_gui.py:883",
                            "Chunk generation raised exception",
                            {
                                "segment_index": i + 1,
                                "chunk_index": j + 1,
                                "voice_type": voice_type,
                                "selected_voice": voice,
                                "chunk_path": str(chunk_temp),
                                "error_type": type(e).__name__,
                                "error_message": str(e),
                            },
                            run_id,
                            "H3",
                        )
                        # endregion
                        raise RuntimeError(f"Failed to generate multi-voice chunk {j+1}: {e}") from e
                    
                    segment_temp_files.append(chunk_temp)
                    if j < len(chunks) - 1:
                        await asyncio.sleep(EDGE_TTS_CHUNK_DELAY_SECONDS)

                # Combine chunks into segment file
                if len(segment_temp_files) > 1:
                    logger.debug(f"   Combining {len(segment_temp_files)} chunk files into segment {i+1}...")
                    segment_audio = AudioSegment.empty()
                    for j, chunk_temp in enumerate(segment_temp_files):
                        logger.debug(f"      Loading chunk {j+1}: {chunk_temp.name}")
                        audio = AudioSegment.from_mp3(str(chunk_temp))
                        segment_audio += audio
                        # PRESERVE: Keep chunk files for debugging (not deleted)
                        logger.debug(f"      ✓ Chunk {j+1} combined (preserved: {chunk_temp.name})")
                    
                    logger.debug(f"   Exporting segment {i+1} to: {temp_file.name}")
                    segment_audio.export(str(temp_file), format="mp3")
                else:
                    # Single chunk - copy it to segment file (preserving the original chunk file)
                    logger.debug(f"   Copying single chunk to segment file: {temp_file.name}")
                    shutil.copy2(segment_temp_files[0], temp_file)
                    logger.debug(f"   ✓ Segment file created from chunk (chunk preserved: {segment_temp_files[0].name})")
                
                if temp_file.exists():
                    file_size = temp_file.stat().st_size
                    logger.info(f"   ✓ Segment {i+1} generated: {temp_file.name} ({file_size} bytes)")
                    logger.info(f"   ✓ All {len(segment_temp_files)} chunk file(s) preserved in: {segment_dir}")
                    # region agent log
                    _write_agent_debug_log(
                        "tts_gui.py:923",
                        "Segment file materialized",
                        {
                            "segment_index": i + 1,
                            "voice_type": voice_type,
                            "segment_path": str(temp_file),
                            "segment_size_bytes": file_size,
                            "chunk_paths": [str(path) for path in segment_temp_files],
                            "chunk_sizes": [
                                path.stat().st_size if path.exists() else None
                                for path in segment_temp_files
                            ],
                        },
                        run_id,
                        "H4",
                    )
                    # endregion
                else:
                    raise Exception(f"Segment {i+1} file was not created")

                if temp_file.exists() and temp_file.stat().st_size > 0:
                    temp_files.append(temp_file)
                    logger.debug(f"   ✓ Segment {i+1} added to combine list")
                else:
                    logger.warning(f"⚠️  Segment {i+1} failed to generate audio (file missing or empty)")
                    raise Exception(f"Segment {i+1} generation failed")

            if not temp_files:
                raise Exception("No audio segments were generated successfully")

            logger.info(f"Combining {len(temp_files)} segment files into final audio...")
            logger.debug(f"   Output file: {output_file}")
            logger.debug(f"   Output file parent exists: {output_file.parent.exists()}")
            logger.debug(f"   Segment files to combine: {[str(f) for f in temp_files]}")

            try:
                combined = AudioSegment.empty()
                for idx, temp_file in enumerate(temp_files):
                    logger.debug(f"   Loading segment {idx}/{len(temp_files)}: {temp_file.name}")
                    if not temp_file.exists():
                        raise Exception(f"Segment file {idx} does not exist: {temp_file}")
                    if temp_file.stat().st_size == 0:
                        raise Exception(f"Segment file {idx} is empty (0 bytes): {temp_file}")

                    audio = AudioSegment.from_mp3(str(temp_file))
                    combined += audio
                    logger.debug(f"    Segment {idx} loaded and added ({len(audio)}ms)")
                
                logger.info(f"   Total combined audio length: {len(combined)}ms")
                logger.debug(f"Exporting final combined audio to: {output_file}")

                combined.export(str(output_file), format="mp3")
                logger.debug(f"   Export completed, checking file...")

                if output_file.exists():
                    file_size = output_file.stat().st_size
                    if file_size > 0:
                        logger.info(f"✅ Multi-voice audio generation complete!")
                        logger.info(f"   Final file: {output_file.name} ({file_size} bytes)")
                        logger.info(f"   Segments processed: {len(segments)}")
                        logger.info(f"   Segment files preserved in: {segment_dir}")
                        logger.info(f"   All chunk and segment files saved to: {segment_dir}")
                    else:
                        raise Exception(f"Final output file was created but is empty (0 bytes)")
                else:
                    raise Exception(f"Final output file was not created at: {output_file}")

            except Exception as combine_error:
                raise RuntimeError(
                    f"Failed to combine segments into final audio | output={output_file} | "
                    f"segments={[str(f) for f in temp_files]} | original={type(combine_error).__name__}: {combine_error}"
                ) from combine_error

        except Exception as e:
            logger.info(f"   All temporary files preserved in: {segment_dir} for debugging")
                # PRESERVE: Keep all temp files on error for debugging (not deleted)
            raise RuntimeError(f"Multi-voice audio generation failed: {e}") from e

    def _split_text_into_chunks(self, text: str, max_chunk_size: int = DEFAULT_CHUNK_SIZE) -> List[str]:
    
        # Split by paragraphs (double newline or single newline with whitespace)
        paragraphs = re.split(r'\n\s*\n|\r\n\s*\r\n', text)
        
        # Filter out empty paragraphs
        paragraphs = [para.strip() for para in paragraphs if para.strip()]
        
        if not paragraphs:
            return [text.strip()] if text.strip() else []
        
        chunks = []
        
        for para in paragraphs:
            # If paragraph is within size limit, add it as-is or append to last chunk
            if len(para) <= max_chunk_size:
                if chunks and len(chunks[-1]) + len(para) + 2 <= max_chunk_size:
                    # Append to last chunk if it fits
                    chunks[-1] += '\n\n' + para
                else:
                    # Start new chunk
                    chunks.append(para)
            else:
                # Paragraph is too long - split by sentences
                sentences = re.split(r'[.!?]\s+', para)
                current_chunk = ""
                
                for sentence in sentences:
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    
                    # Test if adding sentence would exceed limit
                    if current_chunk:
                        test_chunk = current_chunk + ". " + sentence
                    else:
                        test_chunk = sentence
                    
                    if len(test_chunk) <= max_chunk_size:
                        current_chunk = test_chunk
                    else:
                        # Save current chunk if it exists
                        if current_chunk:
                            chunks.append(current_chunk)
                        current_chunk = sentence
                
                # Add remaining chunk
                if current_chunk:
                    chunks.append(current_chunk)
        
        # Filter out empty chunks and ensure all have content
        chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
        
        return chunks if chunks else [text.strip()]

    async def _generate_edge_speech_with_retry(self, generate_func, max_retries=3):
        """Wrapper to retry Edge-TTS generation on failure."""
        import asyncio
        for attempt in range(max_retries):
            try:
                await generate_func()
                return  # Success
            except Exception as e:
                if attempt < max_retries - 1:
                    error_msg = str(e)
                    error_msg_lower = error_msg.lower()
                    if (
                        "no audio was received" in error_msg_lower
                        or "network" in error_msg_lower
                        or "timeout" in error_msg_lower
                        or "invalid response status" in error_msg_lower
                        or "403" in error_msg_lower
                        or "429" in error_msg_lower
                    ):
                        delay = EDGE_TTS_RETRY_BASE_SECONDS * (attempt + 1)
                        logger.warning(
                            f"Edge-TTS attempt {attempt + 1} failed, retrying in {delay:.1f}s... ({error_msg[:120]})"
                        )
                        await asyncio.sleep(delay)  # Wait before retry
                    else:
                        # Don't retry for non-network errors
                        raise
                else:
                    # Last attempt failed
                    raise

    async def _edge_tts_save_with_retry(self, text: str, voice: str, output_path: Path, max_retries: int = EDGE_TTS_MAX_RETRIES):
        """Save Edge-TTS output with retry/backoff and raw debug logging."""
        import asyncio
        import random
        import edge_tts

        request_meta = {
            "voice": voice,
            "text_length": len(text),
            "output_path": str(output_path),
            "preview": text[:500],
            "max_retries": max_retries,
        }
        self._save_debug_json("edge_tts_request", request_meta)

        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                logger.debug(
                    "Edge-TTS request start | attempt=%s/%s | voice=%s | chars=%s | output=%s",
                    attempt,
                    max_retries,
                    voice,
                    len(text),
                    output_path,
                )
                communicate = edge_tts.Communicate(text, voice)
                await communicate.save(str(output_path))
                if output_path.exists():
                    logger.debug(
                        "Edge-TTS request success | output=%s | bytes=%s",
                        output_path,
                        output_path.stat().st_size,
                    )
                return
            except Exception as e:
                last_error = e
                error_msg = str(e)
                error_msg_lower = error_msg.lower()
                self._save_debug_text(
                    "edge_tts_exception",
                    "log",
                    self._format_exception_details(e),
                )
                retryable = (
                    "no audio was received" in error_msg_lower
                    or "network" in error_msg_lower
                    or "timeout" in error_msg_lower
                    or "invalid response status" in error_msg_lower
                    or "403" in error_msg_lower
                    or "429" in error_msg_lower
                    or "503" in error_msg_lower
                )
                logger.debug(
                    "Edge-TTS raw exception | attempt=%s/%s | type=%s | repr=%r",
                    attempt,
                    max_retries,
                    type(e).__name__,
                    e,
                    exc_info=True,
                )
                if retryable and attempt < max_retries:
                    delay = EDGE_TTS_RETRY_BASE_SECONDS * (2 ** (attempt - 1))
                    delay += random.uniform(0.25, 0.75)
                    logger.warning(
                        f"Edge-TTS save failed (attempt {attempt}/{max_retries}), retrying in {delay:.1f}s... ({error_msg[:120]})"
                    )
                    await asyncio.sleep(delay)
                    continue
                raise RuntimeError(
                    f"Edge-TTS request failed | voice={voice} | chars={len(text)} | output={output_path} | "
                    f"original={type(e).__name__}: {e}"
                ) from e
        if last_error:
            raise last_error

    def _add_files_to_queue(self):
        """Add multiple files to the processing queue."""
        file_paths = filedialog.askopenfilenames(
            title="Select text files to add to queue",
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*")
            ]
        )
        
        if file_paths:
            for file_path in file_paths:
                if file_path not in self.processing_queue:
                    self.processing_queue.append(file_path)
            
            self._update_queue_display()
            logger.info(f"Added {len(file_paths)} files to queue. Total: {len(self.processing_queue)}")
    
    def _update_queue_display(self):
        """Update the queue display in the UI."""
        if self._is_destroyed:
            return
        
        try:
            # Clear existing labels
            for label in self.queue_file_labels:
                try:
                    if label.winfo_exists():
                        label.destroy()
                except (tk.TclError, AttributeError):
                    pass
            self.queue_file_labels.clear()
            
            if not self.processing_queue:
                if hasattr(self, 'queue_info_label') and self.queue_info_label.winfo_exists():
                    self.queue_info_label.configure(text="No files in queue")
                return
            
            # Update info label
            if hasattr(self, 'queue_info_label') and self.queue_info_label.winfo_exists():
                self.queue_info_label.configure(text=f"{len(self.processing_queue)} file(s) in queue")
            
            # Add labels for each file
            if not hasattr(self, 'queue_listbox_frame') or not self.queue_listbox_frame.winfo_exists():
                return
            
            for i, file_path in enumerate(self.processing_queue):
                if self._is_destroyed:
                    break
                    
                file_name = os.path.basename(file_path)
                status = "🔄 Processing..." if i == self.current_file_index and self.queue_processing else "⏳ Waiting"
                
                try:
                    file_frame = ctk.CTkFrame(self.queue_listbox_frame)
                    file_frame.grid(row=i, column=0, padx=5, pady=2, sticky="ew")
                    file_frame.grid_columnconfigure(0, weight=1)
                    
                    file_label = ctk.CTkLabel(
                        file_frame,
                        text=f"{i+1}. {status} - {file_name}",
                        font=ctk.CTkFont(size=11),
                        anchor="w"
                    )
                    file_label.grid(row=0, column=0, padx=5, pady=3, sticky="ew")
                    
                    # Add remove button
                    remove_btn = ctk.CTkButton(
                        file_frame,
                        text="✖️",
                        width=30,
                        height=20,
                        font=ctk.CTkFont(size=10),
                        command=lambda idx=i: self._remove_from_queue(idx)
                    )
                    remove_btn.grid(row=0, column=1, padx=5, pady=3, sticky="e")
                    
                    self.queue_file_labels.append(file_frame)
                except (tk.TclError, AttributeError):
                    # Widget destroyed, stop updating
                    break
        except (tk.TclError, AttributeError):
            # Window destroyed, ignore
            pass
    
    def _remove_from_queue(self, index: int):
        """Remove a file from the queue."""
        if 0 <= index < len(self.processing_queue):
            self.processing_queue.pop(index)
            if self.current_file_index >= len(self.processing_queue):
                self.current_file_index = 0
            self._update_queue_display()
            logger.info(f"Removed file from queue. Remaining: {len(self.processing_queue)}")
    
    def _clear_queue(self):
        """Clear all files from the queue."""
        if self.queue_processing:
            messagebox.showwarning("Warning", "Cannot clear queue while processing.")
            return
        
        self.processing_queue.clear()
        self.current_file_index = 0
        self._update_queue_display()
        logger.info("Queue cleared")
    
    def _start_queue_processing(self):
        """Start processing files from the queue."""
        if not self.tts_model:
            messagebox.showwarning("Warning", "Please load a TTS model first.")
            return
        
        if not self.processing_queue:
            messagebox.showwarning("Warning", "Queue is empty. Add files first.")
            return
        
        if self.queue_processing:
            messagebox.showwarning("Warning", "Queue is already being processed.")
            return
        
        if self.is_generating:
            messagebox.showwarning("Warning", "Please wait for current operation to complete.")
            return
        
        # Start processing
        self.queue_processing = True
        self.current_file_index = 0
        self.process_queue_button.configure(state="disabled", text="🔄 Processing...")
        self._update_queue_display()
        
        # Start processing thread
        thread = threading.Thread(target=self._process_queue_thread)
        thread.daemon = True
        thread.start()
    
    def _process_queue_thread(self):
        """Process files from the queue sequentially."""
        try:
            total_files = len(self.processing_queue)
            
            for i, file_path in enumerate(self.processing_queue):
                if not self.queue_processing:  # Check if stopped
                    break
                
                self.current_file_index = i
                self._safe_widget_update(self, '_update_queue_display')
                
                file_name = os.path.basename(file_path)
                self._safe_widget_update(
                    self.status_label, 
                    'configure', 
                    text=f"Processing {i+1}/{total_files}: {file_name}"
                )
                
                try:
                    # Read file content with error handling
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            text = f.read().strip()
                    except UnicodeDecodeError:
                        # Try with different encoding
                        logger.warning(f"UTF-8 decode failed for {file_name}, trying latin-1...")
                        with open(file_path, 'r', encoding='latin-1') as f:
                            text = f.read().strip()
                    
                    if not text:
                        logger.warning(f"File {file_name} is empty, skipping...")
                        continue
                    
                    # Clean and validate text before processing
                    cleaned_text = self._clean_text_for_tts(text)
                    if not cleaned_text or len(cleaned_text.strip()) == 0:
                        logger.warning(f"File {file_name} contains no valid text after cleaning, skipping...")
                        continue
                    
                    # Generate speech
                    self._generate_speech_from_file(file_path, cleaned_text, i, total_files)
                    
                    logger.info(f"Successfully processed {i+1}/{total_files}: {file_name}")
                    
                except Exception as e:
                    error_msg = f"Error processing {file_name}: {str(e)}"
                    logger.error(error_msg)
                    self._safe_widget_update(
                        self.status_label,
                        'configure',
                        text=error_msg
                    )
                    # Continue with next file
                    continue
            
            # Processing complete
            if self.queue_processing:  # Only show success if not cancelled
                self._safe_widget_update(
                    self.status_label,
                    'configure',
                    text=f"✅ Queue processing complete! Processed {total_files} file(s)."
                )
                if not self._is_destroyed:
                    try:
                        self.after(0, lambda: messagebox.showinfo("Success", f"Successfully processed {total_files} file(s) from the queue!"))
                    except:
                        pass
            
        except Exception as e:
            error_msg = f"Queue processing error: {str(e)}"
            logger.error(error_msg)
            self._safe_widget_update(
                self.status_label,
                'configure',
                text=error_msg
            )
            if not self._is_destroyed:
                try:
                    self.after(0, lambda: messagebox.showerror("Error", error_msg))
                except:
                    pass
        
        finally:
            self.queue_processing = False
            self.current_file_index = 0
            self._safe_widget_update(
                self.process_queue_button,
                'configure',
                state="normal",
                text="▶️ Process Queue"
            )
            self._safe_widget_update(self, '_update_queue_display')
    
    def _generate_speech_from_file(self, file_path: str, text: str, current_index: int, total_files: int):
        """Generate speech from a file with proper naming."""
        try:
            # Create output directory if it doesn't exist
            output_dir = Path("tts_output")
            output_dir.mkdir(exist_ok=True)
            
            # Get input file name and create output file name
            input_file_path = Path(file_path)
            input_name = input_file_path.stem  # Filename without extension
            
            # Determine output extension based on engine type
            if hasattr(self, 'tts_engine_type') and self.tts_engine_type == "coqui":
                output_ext = ".mp3"
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "edge":
                output_ext = ".mp3"
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "kokoro":
                output_ext = KOKORO_OUTPUT_FILE_EXTENSION
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "chatterbox":
                output_ext = ".mp3"
            else:
                output_ext = ".wav"  # pyttsx3 uses WAV
            
            # Create output file path with same name as input
            output_file = output_dir / f"{input_name}{output_ext}"
            
            # Update progress
            progress = (current_index + 0.3) / total_files
            self._safe_widget_update(self.progress_bar, 'set', progress)
            self._safe_widget_update(
                self.status_label,
                'configure',
                text=f"Converting {current_index+1}/{total_files}: {input_name}..."
            )
            
            # Generate speech based on engine type
            if hasattr(self, 'tts_engine_type') and self.tts_engine_type == "coqui":
                # Use CoquiTTS
                self.tts_model.tts_to_file(text=text, file_path=str(output_file))
                
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "edge":
                # Use Edge-TTS
                import asyncio
                
                # Validate and clean text
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError(f"Text is empty or contains no valid content for file: {input_name}")
                
                # Validate voice name
                if not hasattr(self, 'tts_voice') or not self.tts_voice:
                    raise ValueError("Edge-TTS voice not set. Please reload the model.")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    len(cleaned_text) > MULTI_VOICE_MIN_TEXT_LENGTH and 
                    self.multi_voice_checkbox.get()
                )
                
                async def generate_edge_speech():
                    try:
                        if use_multi_voice:
                            progress = (current_index + 0.5) / total_files
                            self._safe_widget_update(self.progress_bar, 'set', progress)
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text=f"Analyzing {input_name} with ChatGPT..."
                            )

                            tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)

                            if tagged_text:
                                debug_path = output_file.parent / f"{input_name}_tagged.txt"
                                logger.debug(f"Saving tagged text to: {debug_path}")
                                with open(debug_path, "w", encoding="utf-8") as f:
                                    f.write(tagged_text)
                                segments = self._parse_tagged_text(tagged_text)
                                if segments and len(segments) > 1:
                                    progress = (current_index + 0.7) / total_files
                                    self._safe_widget_update(self.progress_bar, 'set', progress)
                                    self._safe_widget_update(
                                        self.status_label,
                                        'configure',
                                        text=f"Generating multi-voice audio for {input_name}..."
                                    )
                                    await self._generate_multi_voice_audio_edge(segments, output_file)
                                else:
                                    logger.warning(f"ChatGPT parsing failed for {input_name}, using single voice")
                                    await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                            else:
                                logger.warning(f"ChatGPT parsing failed for {input_name}, using single voice")
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                        else:
                            # Single-voice generation with chunking
                            if len(cleaned_text) <= SINGLE_VOICE_DIRECT_MAX_CHARS:
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                                chunks = [cleaned_text]
                            else:
                                chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=SINGLE_VOICE_CHUNK_SIZE)

                            if len(chunks) > 1:
                                segment_dir = self._segment_output_dir(output_file)
                                timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                                logger.info(f"🔊 Generating {len(chunks)} audio chunks...")
                                logger.info(f"   Chunks will be saved to: {segment_dir}")
                                logger.info(f"   Chunk timings log: {timing_log}")
                                total_t0 = time.time()
                                temp_files = []
                                for i, chunk in enumerate(chunks):
                                    # Save chunk file with descriptive name
                                    temp_file = segment_dir / f"{output_file.stem}_chunk{i+1}_of_{len(chunks)}.mp3"
                                    logger.debug(f"   Generating chunk {i+1}/{len(chunks)}: {len(chunk)} chars → {temp_file.name}")
                                    
                                    try:
                                        with self._single_voice_chunk_timer(
                                            i + 1, len(chunks), len(chunk), "Edge-TTS", timing_log
                                        ):
                                            await self._edge_tts_save_with_retry(chunk, self.tts_voice, temp_file)
                                        
                                        if temp_file.exists():
                                            file_size = temp_file.stat().st_size
                                            logger.info(
                                                f"   ✓ Chunk {i+1} saved: {temp_file.name} ({file_size} bytes)"
                                            )
                                        else:
                                            raise Exception(f"Chunk {i+1} file was not created")
                                            
                                    except Exception as e:
                                        raise RuntimeError(f"Failed to generate chunk {i+1}: {e}") from e
                                    
                                    temp_files.append(temp_file)
                                    if i < len(chunks) - 1 and SINGLE_VOICE_CHUNK_DELAY_SECONDS > 0:
                                        await asyncio.sleep(SINGLE_VOICE_CHUNK_DELAY_SECONDS)

                                logger.info(
                                    f"Edge-TTS single-voice: all {len(chunks)} chunks finished in "
                                    f"{time.time() - total_t0:.1f}s total"
                                )
                                logger.info(f"🔗 Combining {len(temp_files)} chunks into final audio...")
                                try:
                                    from pydub import AudioSegment
                                    combined = AudioSegment.empty()
                                    for i, temp_file in enumerate(temp_files):
                                        logger.debug(f"   Loading chunk {i+1}: {temp_file.name}")
                                        audio = AudioSegment.from_mp3(str(temp_file))
                                        combined += audio
                                        # PRESERVE: Keep chunk files for debugging (not deleted)
                                        logger.debug(f"   ✓ Chunk {i+1} combined (preserved: {temp_file.name})")
                                    
                                    logger.debug(f"Exporting final audio to: {output_file.name}")
                                    combined.export(str(output_file), format="mp3")
                                    
                                    if output_file.exists():
                                        file_size = output_file.stat().st_size
                                        logger.info(f"✅ Audio generation complete: {output_file.name} ({file_size} bytes)")
                                        logger.info(f"   All {len(temp_files)} chunk files preserved in: {segment_dir}")
                                    else:
                                        raise Exception("Final output file was not created")
                                        
                                except ImportError:
                                    logger.warning("⚠️  pydub not available, using first chunk only")
                                    if temp_files:
                                        temp_files[0].rename(output_file)
                                        logger.warning(f"   Using chunk 1 as final output")
                                        logger.info(f"   Other {len(temp_files)-1} chunk files preserved in: {segment_dir}")
                                        # PRESERVE: Keep other chunks (not deleted)
                                        for temp_file in temp_files[1:]:
                                            logger.debug(f"   Preserved chunk file: {temp_file.name}")
                            else:
                                # Single chunk - generate directly
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)

                        if not output_file.exists() or output_file.stat().st_size == 0:
                            raise Exception("Audio file was not created or is empty")
                    except Exception as e:
                        raise RuntimeError(
                            f"Edge-TTS generation failed | voice={self.tts_voice} | text_length={len(cleaned_text)} | "
                            f"original={type(e).__name__}: {e}"
                        ) from e
                    
                    
                # Run the async function with retry logic
                async def run_with_retry():
                    await self._generate_edge_speech_with_retry(generate_edge_speech, max_retries=EDGE_TTS_MAX_RETRIES)
                asyncio.run(run_with_retry())

            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "kokoro":
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError(f"Text is empty or contains no valid content for file: {input_name}")

                if not hasattr(self, 'tts_voice') or not self.tts_voice:
                    raise ValueError("Kokoro voice not set. Please reload the model.")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    len(cleaned_text) > MULTI_VOICE_MIN_TEXT_LENGTH and
                    self.multi_voice_checkbox.get()
                )

                if use_multi_voice:
                    progress = (current_index + 0.5) / total_files
                    self._safe_widget_update(self.progress_bar, 'set', progress)
                    self._safe_widget_update(
                        self.status_label,
                        'configure',
                        text=f"Analyzing {input_name} with ChatGPT..."
                    )

                    tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)
                    if tagged_text:
                        debug_path = output_file.parent / f"{input_name}_tagged.txt"
                        with open(debug_path, "w", encoding="utf-8") as f:
                            f.write(tagged_text)
                        segments = self._parse_tagged_text(tagged_text)
                        if segments and len(segments) > 1:
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text=f"Generating Kokoro multi-voice audio for {input_name}..."
                            )
                            self._generate_multi_voice_audio_kokoro(segments, output_file)
                        else:
                            self._generate_kokoro_single_voice(cleaned_text, output_file)
                    else:
                        self._generate_kokoro_single_voice(cleaned_text, output_file)
                else:
                    self._generate_kokoro_single_voice(cleaned_text, output_file)

            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "chatterbox":
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError(f"Text is empty or contains no valid content for file: {input_name}")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    len(cleaned_text) > MULTI_VOICE_MIN_TEXT_LENGTH and
                    self.multi_voice_checkbox.get()
                )

                if use_multi_voice:
                    progress = (current_index + 0.5) / total_files
                    self._safe_widget_update(self.progress_bar, 'set', progress)
                    self._safe_widget_update(
                        self.status_label,
                        'configure',
                        text=f"Analyzing {input_name} with ChatGPT..."
                    )

                    tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)
                    if tagged_text:
                        debug_path = output_file.parent / f"{input_name}_tagged.txt"
                        with open(debug_path, "w", encoding="utf-8") as f:
                            f.write(tagged_text)
                        segments = self._parse_tagged_text(tagged_text)
                        if segments and len(segments) > 1:
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text=f"Generating Chatterbox multi-voice audio for {input_name}..."
                            )
                            self._generate_multi_voice_audio_chatterbox(segments, output_file)
                        else:
                            self._generate_chatterbox_audio_to_file(cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file)
                    else:
                        self._generate_chatterbox_audio_to_file(cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file)
                else:
                    chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=SINGLE_VOICE_CHUNK_SIZE)
                    if len(chunks) > 1:
                        from pydub import AudioSegment

                        segment_dir = self._segment_output_dir(output_file)
                        timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                        total_t0 = time.time()
                        temp_files = []
                        for i, chunk in enumerate(chunks):
                            temp_file = segment_dir / f"{output_file.stem}_chunk{i+1}_of_{len(chunks)}.wav"
                            with self._single_voice_chunk_timer(
                                i + 1, len(chunks), len(chunk), "Chatterbox", timing_log
                            ):
                                self._generate_chatterbox_audio_to_file(
                                    chunk, CHATTERBOX_NARRATOR_VOICE, temp_file
                                )
                            temp_files.append(temp_file)

                        logger.info(
                            "Chatterbox single-voice: all %s chunks finished in %.1fs total",
                            len(chunks),
                            time.time() - total_t0,
                        )
                        combined = AudioSegment.empty()
                        for temp_file in temp_files:
                            combined += AudioSegment.from_wav(str(temp_file))
                        combined.export(str(output_file), format="mp3")
                    else:
                        segment_dir = self._segment_output_dir(output_file)
                        timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                        with self._single_voice_chunk_timer(
                            1, 1, len(cleaned_text), "Chatterbox", timing_log
                        ):
                            self._generate_chatterbox_audio_to_file(
                                cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file
                            )
                
            else:
                # Use pyttsx3
                self.tts_model.save_to_file(text, str(output_file))
                self.tts_model.runAndWait()

            progress = (current_index + 1) / total_files
            self._safe_widget_update(self.progress_bar, 'set', progress)

            logger.info(f"Speech generated: {output_file}")

        except Exception as e:
            raise RuntimeError(f"Failed to generate speech from file {file_path}: {e}") from e
    
    def _generate_speech(self):
        """Generate speech from text."""
        if not self.tts_model:
            messagebox.showwarning("Warning", "Please load a TTS model first.")
            return
        
        text = self.text_input.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Warning", "Please enter some text to convert.")
            return
        
        if self.is_generating:
            messagebox.showwarning("Warning", "Speech generation is already in progress.")
            return
        
        # Disable buttons and start generation
        self.is_generating = True
        self.generate_button.configure(state="disabled", text="🔄 Generating...")
        self.play_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.progress_bar.set(0)
        self.status_label.configure(text="Generating speech...")
        
        # Run generation in a separate thread
        thread = threading.Thread(target=self._generate_speech_thread, args=(text,))
        thread.daemon = True
        thread.start()
    
    def _generate_speech_thread(self, text: str):
        """Generate speech in background thread."""
        try:
            # Create output directory if it doesn't exist
            output_dir = Path("tts_output")
            output_dir.mkdir(exist_ok=True)
            
            # Determine output filename
            # If text was loaded from a file, use that filename
            if hasattr(self, 'current_input_file') and self.current_input_file:
                input_file_path = Path(self.current_input_file)
                output_name = input_file_path.stem  # Filename without extension
            else:
                # Otherwise use timestamp
                timestamp = int(time.time())
                output_name = f"speech_{timestamp}"
            
            # Determine output extension based on engine type
            if hasattr(self, 'tts_engine_type') and self.tts_engine_type == "coqui":
                output_ext = ".mp3"
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "edge":
                output_ext = ".mp3"
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "kokoro":
                output_ext = KOKORO_OUTPUT_FILE_EXTENSION
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "chatterbox":
                output_ext = ".mp3"
            else:
                output_ext = ".wav"  # pyttsx3 uses WAV
            
            output_file = output_dir / f"{output_name}{output_ext}"
            
            # Update progress
            self._safe_widget_update(self.progress_bar, 'set', 0.3)
            self._safe_widget_update(
                self.status_label,
                'configure',
                text="Converting text to speech..."
            )
            
            # Generate speech based on engine type
            if hasattr(self, 'tts_engine_type') and self.tts_engine_type == "coqui":
                # Use CoquiTTS
                self.tts_model.tts_to_file(text=text, file_path=str(output_file))
                
            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "edge":
                # Use Edge-TTS
                import asyncio
                
                # Validate and clean text
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError("Text is empty or contains no valid content after cleaning")
                
                # Validate voice name
                if not hasattr(self, 'tts_voice') or not self.tts_voice:
                    raise ValueError("Edge-TTS voice not set. Please reload the model.")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    self.multi_voice_checkbox.get() and
                    len(cleaned_text) > 500
                )
                
                async def generate_edge_speech():
                    try:
                        if use_multi_voice:
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text="Analyzing speakers with ChatGPT..."
                            )
                            tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)

                            if tagged_text:
                                debug_path = output_file.parent / f"{output_name}_tagged.txt"
                                with open(debug_path, "w", encoding = "utf-8") as f:
                                    f.write(tagged_text)

                                
                                segments = self._parse_tagged_text(tagged_text)
                                if segments and len(segments) > 1:
                                    self._safe_widget_update(
                                        self.status_label,
                                        'configure',
                                        text="Generating multi-voice audio..."
                                    )
                                    await self._generate_multi_voice_audio_edge(segments, output_file)
                                else:
                                    logger.warning("ChatGPT parsing failed or single segment, using single voice ")
                                    await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                            else:
                                logger.warning("ChatGPT analysis failed, using single voice")
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                        else:
                            # Single-voice generation with chunking
                            if len(cleaned_text) <= SINGLE_VOICE_DIRECT_MAX_CHARS:
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)
                                chunks = [cleaned_text]
                            else:
                                chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=SINGLE_VOICE_CHUNK_SIZE)

                            if len(chunks) > 1:
                                logger.info(f"🔊 Generating {len(chunks)} audio chunks...")
                                segment_dir = self._segment_output_dir(output_file)
                                timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                                logger.info(f"   Chunk timings log: {timing_log}")
                                total_t0 = time.time()
                                temp_files = []
                                for idx, chunk in enumerate(chunks):
                                    temp_file = segment_dir / f"{output_file.stem}_chunk{idx+1}_of_{len(chunks)}.mp3"
                                    logger.debug(f"   Generating chunk {idx+1}/{len(chunks)}: {len(chunk)} chars")
                                    with self._single_voice_chunk_timer(
                                        idx + 1, len(chunks), len(chunk), "Edge-TTS", timing_log
                                    ):
                                        await self._edge_tts_save_with_retry(chunk, self.tts_voice, temp_file)
                                    if temp_file.exists():
                                        logger.info(
                                            f"   ✓ Chunk {idx+1} saved: {temp_file.name} "
                                            f"({temp_file.stat().st_size} bytes)"
                                        )
                                    else:
                                        raise Exception(f"Chunk {idx+1} file was not created")
                                    temp_files.append(temp_file)
                                    if idx < len(chunks) - 1 and SINGLE_VOICE_CHUNK_DELAY_SECONDS > 0:
                                        await asyncio.sleep(SINGLE_VOICE_CHUNK_DELAY_SECONDS)

                                logger.info(
                                    f"Edge-TTS single-voice: all {len(chunks)} chunks finished in "
                                    f"{time.time() - total_t0:.1f}s total"
                                )
                                logger.info(f"🔗 Combining {len(temp_files)} chunks into final audio...")
                                from pydub import AudioSegment
                                combined = AudioSegment.empty()
                                for idx, tf in enumerate(temp_files):
                                    audio = AudioSegment.from_mp3(str(tf))
                                    combined += audio
                                combined.export(str(output_file), format="mp3")
                                logger.info(f"✅ Audio generation complete: {output_file.name}")
                            else:
                                await self._edge_tts_save_with_retry(cleaned_text, self.tts_voice, output_file)

                        if not output_file.exists() or output_file.stat().st_size == 0:
                            raise Exception("Audio file was not created or is empty")
                    except Exception as e:
                        raise RuntimeError(
                            f"Edge-TTS generation failed | voice={self.tts_voice} | text_length={len(cleaned_text)} | "
                            f"original={type(e).__name__}: {e}"
                        ) from e

                # Run the async function with retry logic
                async def run_with_retry():
                    await self._generate_edge_speech_with_retry(generate_edge_speech, max_retries=EDGE_TTS_MAX_RETRIES)
                asyncio.run(run_with_retry())

            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "kokoro":
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError("Text is empty or contains no valid content after cleaning")

                if not hasattr(self, 'tts_voice') or not self.tts_voice:
                    raise ValueError("Kokoro voice not set. Please reload the model.")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    self.multi_voice_checkbox.get() and
                    len(cleaned_text) > MULTI_VOICE_MIN_TEXT_LENGTH
                )

                if use_multi_voice:
                    self._safe_widget_update(
                        self.status_label,
                        'configure',
                        text="Analyzing speakers with ChatGPT..."
                    )
                    tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)

                    if tagged_text:
                        debug_path = output_file.parent / f"{output_name}_tagged.txt"
                        with open(debug_path, "w", encoding="utf-8") as f:
                            f.write(tagged_text)

                        segments = self._parse_tagged_text(tagged_text)
                        if segments and len(segments) > 1:
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text="Generating Kokoro multi-voice audio..."
                            )
                            self._generate_multi_voice_audio_kokoro(segments, output_file)
                        else:
                            self._generate_kokoro_single_voice(cleaned_text, output_file)
                    else:
                        self._generate_kokoro_single_voice(cleaned_text, output_file)
                else:
                    self._generate_kokoro_single_voice(cleaned_text, output_file)

            elif hasattr(self, 'tts_engine_type') and self.tts_engine_type == "chatterbox":
                cleaned_text = self._clean_text_for_tts(text)
                if not cleaned_text or len(cleaned_text.strip()) == 0:
                    raise ValueError("Text is empty or contains no valid content after cleaning")

                use_multi_voice = (
                    self.use_chatgpt_speaker_detection and
                    self.multi_voice_checkbox.get() and
                    len(cleaned_text) > MULTI_VOICE_MIN_TEXT_LENGTH
                )

                if use_multi_voice:
                    self._safe_widget_update(
                        self.status_label,
                        'configure',
                        text="Analyzing speakers with ChatGPT..."
                    )
                    tagged_text = self._analyze_speaker_with_chatgpt(cleaned_text)

                    if tagged_text:
                        debug_path = output_file.parent / f"{output_name}_tagged.txt"
                        with open(debug_path, "w", encoding="utf-8") as f:
                            f.write(tagged_text)

                        segments = self._parse_tagged_text(tagged_text)
                        if segments and len(segments) > 1:
                            self._safe_widget_update(
                                self.status_label,
                                'configure',
                                text="Generating Chatterbox multi-voice audio..."
                            )
                            self._generate_multi_voice_audio_chatterbox(segments, output_file)
                        else:
                            self._generate_chatterbox_audio_to_file(cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file)
                    else:
                        self._generate_chatterbox_audio_to_file(cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file)
                else:
                    chunks = self._split_text_into_chunks(cleaned_text, max_chunk_size=SINGLE_VOICE_CHUNK_SIZE)
                    if len(chunks) > 1:
                        from pydub import AudioSegment

                        segment_dir = self._segment_output_dir(output_file)
                        timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                        total_t0 = time.time()
                        temp_files = []
                        for idx, chunk in enumerate(chunks):
                            temp_file = segment_dir / f"{output_file.stem}_chunk{idx+1}_of_{len(chunks)}.wav"
                            with self._single_voice_chunk_timer(
                                idx + 1, len(chunks), len(chunk), "Chatterbox", timing_log
                            ):
                                self._generate_chatterbox_audio_to_file(
                                    chunk, CHATTERBOX_NARRATOR_VOICE, temp_file
                                )
                            temp_files.append(temp_file)

                        logger.info(
                            "Chatterbox single-voice: all %s chunks finished in %.1fs total",
                            len(chunks),
                            time.time() - total_t0,
                        )
                        combined = AudioSegment.empty()
                        for tf in temp_files:
                            combined += AudioSegment.from_wav(str(tf))
                        combined.export(str(output_file), format="mp3")
                    else:
                        segment_dir = self._segment_output_dir(output_file)
                        timing_log = segment_dir / f"{output_file.stem}_chunk_timings.log"
                        with self._single_voice_chunk_timer(
                            1, 1, len(cleaned_text), "Chatterbox", timing_log
                        ):
                            self._generate_chatterbox_audio_to_file(
                                cleaned_text, CHATTERBOX_NARRATOR_VOICE, output_file
                            )
                
            else:
                # Use pyttsx3
                self.tts_model.save_to_file(text, str(output_file))
                self.tts_model.runAndWait()
            
            # Update progress
            self._safe_widget_update(self.progress_bar, 'set', 1.0)
            self._safe_widget_update(
                self.status_label,
                'configure',
                text="Speech generated successfully!"
            )
            
            # Store the audio file path
            self.current_audio_file = str(output_file)
            
            # Enable buttons (thread-safe)
            self._safe_widget_update(self.play_button, 'configure', state="normal")
            self._safe_widget_update(self.save_button, 'configure', state="normal")
            
            logger.info(f"Speech generated successfully: {output_file}")
            
        except Exception as e:
            error_msg = f"Failed to generate speech: {str(e)}"
            self._safe_widget_update(
                self.status_label,
                'configure',
                text=error_msg
            )
            logger.exception("TTS generation failed")
            if not self._is_destroyed:
                try:
                    self.after(0, lambda: messagebox.showerror("Error", error_msg))
                except:
                    pass
            
        finally:
            self.is_generating = False
            self._safe_widget_update(
                self.generate_button,
                'configure',
                state="normal",
                text="🎵 Generate Speech"
            )
            self._safe_widget_update(self.progress_bar, 'set', 0)
    
    def _play_audio(self):
        """Play the generated audio."""
        if not self.current_audio_file or not os.path.exists(self.current_audio_file):
            messagebox.showwarning("Warning", "No audio file available to play.")
            return
        
        try:
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(self.current_audio_file)
            pygame.mixer.music.play()
            self.status_label.configure(text="Playing audio...")
            logger.info(f"Playing audio: {self.current_audio_file}")
        except ImportError:
            # Fallback: try to play using system default player
            try:
                import subprocess
                import platform
                system = platform.system()
                if system == "Windows":
                    os.startfile(self.current_audio_file)
                elif system == "Darwin":  # macOS
                    subprocess.run(["open", self.current_audio_file])
                else:  # Linux
                    subprocess.run(["xdg-open", self.current_audio_file])
                self._safe_widget_update(
                    self.status_label,
                    'configure',
                    text="Playing audio with system player..."
                )
                logger.info(f"Playing audio with system player: {self.current_audio_file}")
            except Exception as e:
                messagebox.showinfo("Info", f"Could not play audio automatically. File saved to: {self.current_audio_file}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to play audio: {str(e)}")
            logger.error(f"Audio playback failed: {e}")
    
    def _save_audio(self):
        """Save the generated audio to a user-selected location."""
        if not self.current_audio_file or not os.path.exists(self.current_audio_file):
            messagebox.showwarning("Warning", "No audio file available to save.")
            return
        
        file_path = filedialog.asksaveasfilename(
            title="Save audio file",
            defaultextension=".wav",
            filetypes=[
                ("WAV files", "*.wav"),
                ("All files", "*.*")
            ]
        )
        
        if file_path:
            try:
                import shutil
                shutil.copy2(self.current_audio_file, file_path)
                self._safe_widget_update(
                    self.status_label,
                    'configure',
                    text=f"Audio saved to {os.path.basename(file_path)}"
                )
                logger.info(f"Audio saved to: {file_path}")
                messagebox.showinfo("Success", f"Audio saved successfully to:\n{file_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save audio: {str(e)}")
                logger.error(f"Audio save failed: {e}")
    
    def _show_coqui_install_help(self):
        """Show help for TTS engines."""
        help_text = """
🎤 Text-to-Speech Engines

This application supports multiple TTS engines:

🚀 CoquiTTS (Premium Quality):
   • State-of-the-art neural TTS voices
   • Multiple languages and accents
   • Highest quality speech synthesis
   • Python 3.12 compatibility patches applied!

🌟 Edge-TTS (High Quality):
   • Neural voices from Microsoft
   • 20+ natural-sounding voices
   • Works with Python 3.12
   • Already installed and ready to use!

🔧 System Voices (pyttsx3):
   • Uses your computer's built-in voices
   • Always available and reliable
   • Good quality for basic needs

📋 Installation Instructions for CoquiTTS:

1. Install PyTorch:
   pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

2. Install CoquiTTS:
   pip install TTS --no-deps --force-reinstall

3. Install dependencies:
   pip install numpy scipy librosa soundfile phonemizer inflect unidecode

4. Restart the application

🎯 Current Status:
✅ CoquiTTS: Ready to use (with compatibility patches)
✅ Edge-TTS: Ready to use (high-quality neural voices)
✅ System Voices: Ready to use (built-in voices)

💡 Tip: CoquiTTS provides the highest quality voices for audiobooks!
        """
        
        # Create help window
        help_window = ctk.CTkToplevel(self)
        help_window.title("TTS Engines Help")
        help_window.geometry("600x500")
        help_window.transient(self)
        help_window.grab_set()
        
        # Center the window
        help_window.update_idletasks()
        x = (help_window.winfo_screenwidth() // 2) - (600 // 2)
        y = (help_window.winfo_screenheight() // 2) - (500 // 2)
        help_window.geometry(f"600x500+{x}+{y}")
        
        # Create text widget
        text_widget = ctk.CTkTextbox(help_window, wrap="word")
        text_widget.pack(fill="both", expand=True, padx=20, pady=20)
        text_widget.insert("1.0", help_text)
        text_widget.configure(state="disabled")
        
        # Close button
        close_button = ctk.CTkButton(
            help_window,
            text="Close",
            command=help_window.destroy
        )
        close_button.pack(pady=10)
    
    
    def _go_back_to_home(self):
        """Return to the home page."""
        logger.info("User clicked back to home button from TTS")
        
        # Stop any ongoing operations
        if self.is_generating:
            self.is_generating = False
        
        # Close the current TTS window
        self.destroy()
    
    def _safe_widget_update(self, widget, method: str, *args, **kwargs):
        """
        Safely update a widget from any thread.
        
        Args:
            widget: The widget to update
            method: Method name to call (e.g., 'configure', 'set')
            *args: Positional arguments for the method
            **kwargs: Keyword arguments for the method
        """
        if self._is_destroyed:
            return
        
        try:
            if widget and hasattr(widget, method):
                # Schedule update on main thread
                def update():
                    try:
                        if not self._is_destroyed and widget.winfo_exists():
                            getattr(widget, method)(*args, **kwargs)
                    except (tk.TclError, AttributeError):
                        # Widget was destroyed, ignore
                        pass
                
                self.after(0, update)
        except (tk.TclError, AttributeError):
            # Window or widget destroyed, ignore
            pass
    
    def destroy(self):
        """Override destroy to ensure proper cleanup."""
        try:
            # Mark as destroyed first to prevent new updates
            self._is_destroyed = True
            
            # Stop any ongoing operations
            self.is_generating = False
            self.queue_processing = False
            
            # Call parent destroy
            super().destroy()
        except Exception as e:
            # Ignore errors during destruction (window might already be destroyed)
            logger.debug(f"Error during window destruction (ignored): {e}")
    
    def run(self):
        """Start the TTS GUI application."""
        logger.info("Starting TTS GUI application")
        self.mainloop()
