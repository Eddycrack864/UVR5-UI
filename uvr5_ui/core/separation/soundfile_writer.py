"""Replacement for audio-separator's soundfile writer ("Write outputs with soundfile").

audio-separator 0.47.0 writes the whole stem with one ``sf.write`` call and the
input file's subtype. That fails for OGG/MP3/Opus/M4A/AC3 outputs, for WAV/FLAC/AIFF
outputs of MP3/OGG/Opus inputs (e.g. ``MPEG_LAYER_III`` in a WAV), and one big Vorbis
write crashes the process (see ``WRITE_BLOCK_FRAMES``). This writes through
``write_audio`` instead, which picks a valid subtype, writes in blocks and sends
the formats libsndfile can't write to pydub.

It depends on audio-separator internals: ``REVIEWED_SOURCES`` holds hashes of the
methods it was checked against, and a test fails when an update changes them.
Remove this module once audio-separator fixes its writer.
"""

import hashlib
import inspect
import os
from pathlib import Path

from uvr5_ui.core.audio import can_write_subtype, write_audio

# SHA-256 of the source of the audio-separator methods this replacement mirrors.
# If tests/test_separation.py says they changed, compare the new code with
# _write_audio_soundfile and update the hashes.
REVIEWED_SOURCES = {
    "write_audio": "32f65345f7d05ea81b05ed64fafbe7316e5054c7dce82763aeef88e3880a882b",
    "write_audio_soundfile": "016a9e1decb88a638c5f92c10d5c0abdd3ff9a53266ed4f4eae5fb20039a31ed",
}

_ORIGINAL_ATTR = "_uvr5_ui_original_write_audio_soundfile"


def source_hash(func) -> str:
    return hashlib.sha256(inspect.getsource(func).encode()).hexdigest()


def original_methods() -> dict:
    """audio-separator's own ``write_audio`` and ``write_audio_soundfile``, even after ``install()``."""
    from audio_separator.separator.common_separator import CommonSeparator

    return {
        "write_audio": CommonSeparator.write_audio,
        "write_audio_soundfile": getattr(CommonSeparator, _ORIGINAL_ATTR, CommonSeparator.write_audio_soundfile),
    }


def install() -> None:
    """Make every audio-separator model write with ``_write_audio_soundfile``. Idempotent."""
    from audio_separator.separator.common_separator import CommonSeparator

    if not hasattr(CommonSeparator, _ORIGINAL_ATTR):
        setattr(CommonSeparator, _ORIGINAL_ATTR, CommonSeparator.write_audio_soundfile)
    CommonSeparator.write_audio_soundfile = _write_audio_soundfile


def output_subtype(path: str, input_subtype: str | None, input_bit_depth: int | None) -> str | None:
    """The input's subtype, else its bit depth as PCM, if ``path``'s format supports it."""
    fmt = Path(path).suffix.lower().lstrip(".")
    candidates = [input_subtype, f"PCM_{input_bit_depth}" if input_bit_depth else None]
    return next((c for c in candidates if can_write_subtype(fmt, c)), None)


def _write_audio_soundfile(self, stem_path: str, stem_source):
    """Same steps as audio-separator's ``write_audio_soundfile``, written with ``write_audio``."""
    from audio_separator.separator.audio_io import validate_audio_source
    from audio_separator.separator.uvr_lib_v5 import spec_utils

    stem_source = validate_audio_source(stem_source)
    stem_source = spec_utils.normalize(
        wave=stem_source, max_peak=self.normalization_threshold, min_peak=self.amplification_threshold
    )
    if self.output_dir:
        stem_path = os.path.join(self.output_dir, stem_path)
    wave = stem_source.reshape(len(stem_source), -1).T  # (samples[, channels]) -> (channels, samples)
    subtype = output_subtype(stem_path, self.input_subtype, self.input_bit_depth)
    write_audio(Path(stem_path), wave, self.sample_rate, subtype=subtype)
    self.logger.debug(f"Exported audio file successfully to {stem_path} with subtype {subtype}")
