import logging
import numpy as np
import librosa

from ..models.haptic import (
    HapticEvent, EffectType, ScentType,
    motion_magnitude, environment_max, is_no_op, _MOTION_EPS, _ENV_EPS,
)

logger = logging.getLogger(__name__)


_SNAP_EFFECT_TYPES: set[EffectType] = {EffectType.IMPACT, EffectType.VIBRATION}
_SNAP_WINDOW_SEC = 0.15


def _is_env_only(event: HapticEvent) -> bool:
    return motion_magnitude(event) <= _MOTION_EPS and (
        environment_max(event) > _ENV_EPS or event.environment.scent != ScentType.NONE
    )


def _find_nearest_onset(onset_times: np.ndarray, target_sec: float, window_sec: float = 0.5) -> float | None:
    """Find the nearest audio onset within a time window."""
    if len(onset_times) == 0:
        return None

    diffs = np.abs(onset_times - target_sec)
    min_idx = np.argmin(diffs)

    if diffs[min_idx] <= window_sec:
        return float(onset_times[min_idx])
    return None


def _get_rms_at_time(rms: np.ndarray, times: np.ndarray, target_sec: float) -> float:
    """Get interpolated RMS energy at a specific time."""
    if len(times) == 0 or len(rms) == 0:
        return 0.0

    idx = np.searchsorted(times, target_sec)
    idx = min(idx, len(rms) - 1)
    return float(rms[idx])


async def align_events(wav_path: str, events: list[HapticEvent]) -> list[HapticEvent]:
    """Post-processing: Snap haptic event timestamps to exact audio transients and blend intensity with RMS energy.

    Librosa operates at 44,100 Hz (0.023ms resolution) — far more precise than
    Gemini's ~41ms frame boundaries at 24 FPS. This layer only refines timing and
    intensity; all directional/semantic decisions come from Gemini.
    """
    if not events:
        return events

    logger.info(f"Loading audio from {wav_path}")
    y, sr = librosa.load(wav_path, sr=22050)

    # Detect onsets (precise audio transient peaks)
    logger.info("Detecting audio onsets...")
    onset_frames = librosa.onset.onset_detect(y=y, sr=sr)
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)
    logger.info(f"Found {len(onset_times)} audio onsets")

    # Compute RMS energy
    logger.info("Computing RMS energy...")
    rms = librosa.feature.rms(y=y)[0]
    rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr)

    # Normalize RMS to 0.0-1.0
    rms_scale = float(np.percentile(rms, 95)) if len(rms) else 1.0
    if not np.isfinite(rms_scale) or rms_scale <= 0:
        rms_scale = float(rms.max()) if len(rms) and rms.max() > 0 else 1.0
    rms_normalized = np.clip(rms / rms_scale, 0.0, 1.0)

    aligned_events = []
    snap_count = 0
    drop_count = 0

    for event in events:
        aligned = event.model_copy()
        target_sec = event.timestamp_ms / 1000.0

        # Snap to nearest audio onset (transient-driven effects only)
        if aligned.effect_type in _SNAP_EFFECT_TYPES:
            nearest_onset = _find_nearest_onset(onset_times, target_sec, window_sec=_SNAP_WINDOW_SEC)
            if nearest_onset is not None:
                old_ms = aligned.timestamp_ms
                aligned.timestamp_ms = int(nearest_onset * 1000)
                if abs(aligned.timestamp_ms - old_ms) > 10:
                    snap_count += 1
                    logger.debug(f"Snapped event from {old_ms}ms to {aligned.timestamp_ms}ms")

        # Blend intensity: mostly semantic + a touch of audio loudness
        event_sec = aligned.timestamp_ms / 1000.0
        rms_value = _get_rms_at_time(rms_normalized, rms_times, event_sec)
        original_intensity = aligned.intensity

        semantic_w = 0.7
        audio_w = 0.3
        if _is_env_only(aligned):
            semantic_w = 1.0
            audio_w = 0.0
        elif aligned.effect_type not in _SNAP_EFFECT_TYPES:
            semantic_w = 0.85
            audio_w = 0.15

        aligned.intensity = round(semantic_w * original_intensity + audio_w * rms_value, 3)
        aligned.intensity = max(0.0, min(1.0, aligned.intensity))

        if is_no_op(aligned):
            drop_count += 1
            continue

        aligned_events.append(aligned)

    # Sort by timestamp
    aligned_events.sort(key=lambda e: e.timestamp_ms)

    logger.info(
        f"Audio alignment complete: {snap_count}/{len(events)} events snapped to onsets, dropped {drop_count} no-op events"
    )
    return aligned_events
