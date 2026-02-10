"""Tests for audio_aligner: onset detection, RMS lookup, env-only classification."""

import pytest
import numpy as np

from app.models.haptic import (
    HapticEvent, MotionVector, EnvironmentEffects,
    EffectType, ScentType,
)
from app.services.audio_aligner import (
    _find_nearest_onset,
    _get_rms_at_time,
    _is_env_only,
)


# ---------------------------------------------------------------------------
# _find_nearest_onset
# ---------------------------------------------------------------------------

class TestFindNearestOnset:
    def test_finds_closest(self):
        onsets = np.array([1.0, 2.0, 3.0, 4.0])
        result = _find_nearest_onset(onsets, target_sec=2.1, window_sec=0.5)
        assert result == pytest.approx(2.0)

    def test_exact_match(self):
        onsets = np.array([1.0, 2.0, 3.0])
        result = _find_nearest_onset(onsets, target_sec=2.0, window_sec=0.5)
        assert result == pytest.approx(2.0)

    def test_outside_window_returns_none(self):
        onsets = np.array([1.0, 5.0])
        result = _find_nearest_onset(onsets, target_sec=3.0, window_sec=0.5)
        assert result is None

    def test_empty_array(self):
        result = _find_nearest_onset(np.array([]), target_sec=1.0, window_sec=0.5)
        assert result is None

    def test_boundary_of_window(self):
        onsets = np.array([1.0])
        # Exactly at window edge — should match (diffs[min_idx] <= window_sec)
        result = _find_nearest_onset(onsets, target_sec=1.5, window_sec=0.5)
        assert result == pytest.approx(1.0)

    def test_just_outside_window(self):
        onsets = np.array([1.0])
        result = _find_nearest_onset(onsets, target_sec=1.51, window_sec=0.5)
        assert result is None

    def test_multiple_within_window_picks_closest(self):
        onsets = np.array([1.0, 1.3, 1.6])
        result = _find_nearest_onset(onsets, target_sec=1.25, window_sec=0.5)
        assert result == pytest.approx(1.3)


# ---------------------------------------------------------------------------
# _get_rms_at_time
# ---------------------------------------------------------------------------

class TestGetRmsAtTime:
    def test_returns_value_at_position(self):
        rms = np.array([0.1, 0.5, 0.9])
        times = np.array([0.0, 1.0, 2.0])
        result = _get_rms_at_time(rms, times, target_sec=1.0)
        assert result == pytest.approx(0.5)

    def test_empty_arrays(self):
        result = _get_rms_at_time(np.array([]), np.array([]), target_sec=1.0)
        assert result == 0.0

    def test_time_beyond_range(self):
        rms = np.array([0.1, 0.5, 0.9])
        times = np.array([0.0, 1.0, 2.0])
        result = _get_rms_at_time(rms, times, target_sec=10.0)
        assert result == pytest.approx(0.9)  # clamped to last

    def test_time_before_range(self):
        rms = np.array([0.3, 0.5, 0.9])
        times = np.array([1.0, 2.0, 3.0])
        result = _get_rms_at_time(rms, times, target_sec=0.0)
        assert result == pytest.approx(0.3)  # first element


# ---------------------------------------------------------------------------
# _is_env_only
# ---------------------------------------------------------------------------

def _make_event(**kwargs) -> HapticEvent:
    defaults = dict(timestamp_ms=0, duration_ms=100, effect_type=EffectType.SWAY, intensity=0.5)
    defaults.update(kwargs)
    return HapticEvent(**defaults)


class TestIsEnvOnly:
    def test_motion_zero_wind_present(self):
        event = _make_event(
            motion=MotionVector(),
            environment=EnvironmentEffects(wind=0.5),
        )
        assert _is_env_only(event) is True

    def test_motion_present(self):
        event = _make_event(
            motion=MotionVector(pitch=0.5),
            environment=EnvironmentEffects(wind=0.5),
        )
        assert _is_env_only(event) is False

    def test_scent_only_is_env_only(self):
        event = _make_event(
            motion=MotionVector(),
            environment=EnvironmentEffects(scent=ScentType.FOREST),
        )
        assert _is_env_only(event) is True

    def test_nothing_present(self):
        event = _make_event(motion=MotionVector(), environment=EnvironmentEffects())
        assert _is_env_only(event) is False
