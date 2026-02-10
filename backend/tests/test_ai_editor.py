"""Tests for ai_editor: effect/scent parsing, event serialization, round-trip."""

import pytest

from app.models.haptic import (
    HapticEvent, MotionVector, EnvironmentEffects,
    EffectType, ScentType,
)
from app.services.ai_editor import (
    _safe_effect_type,
    _safe_scent,
    _event_to_dict,
    _events_to_dicts,
    _parse_events,
)


# ---------------------------------------------------------------------------
# _safe_effect_type  (ai_editor version — simpler, no fallback map)
# ---------------------------------------------------------------------------

class TestAiEditorSafeEffectType:
    @pytest.mark.parametrize("raw,expected", [
        ("impact", EffectType.IMPACT),
        ("sway", EffectType.SWAY),
        ("vibration", EffectType.VIBRATION),
        ("freefall", EffectType.FREEFALL),
        ("acceleration", EffectType.ACCELERATION),
    ])
    def test_valid_types(self, raw, expected):
        assert _safe_effect_type(raw) == expected

    def test_case_insensitive(self):
        assert _safe_effect_type("IMPACT") == EffectType.IMPACT

    def test_unknown_defaults_to_impact(self):
        assert _safe_effect_type("unknown") == EffectType.IMPACT
        assert _safe_effect_type("") == EffectType.IMPACT


# ---------------------------------------------------------------------------
# _safe_scent
# ---------------------------------------------------------------------------

class TestSafeScent:
    @pytest.mark.parametrize("raw,expected", [
        ("none", ScentType.NONE),
        ("forest", ScentType.FOREST),
        ("ocean", ScentType.OCEAN),
        ("smoke", ScentType.SMOKE),
        ("flowers", ScentType.FLOWERS),
    ])
    def test_valid_scents(self, raw, expected):
        assert _safe_scent(raw) == expected

    def test_case_insensitive(self):
        assert _safe_scent("OCEAN") == ScentType.OCEAN

    def test_unknown_defaults_to_none(self):
        assert _safe_scent("lavender") == ScentType.NONE
        assert _safe_scent("") == ScentType.NONE


# ---------------------------------------------------------------------------
# _event_to_dict
# ---------------------------------------------------------------------------

class TestEventToDict:
    def test_correct_structure(self):
        event = HapticEvent(
            timestamp_ms=1000, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.8,
            motion=MotionVector(pitch=0.5, yaw=-0.3, heave=0.1),
            environment=EnvironmentEffects(wind=0.4, scent=ScentType.OCEAN),
            reasoning="Test",
        )
        d = _event_to_dict(event)
        assert d["timestamp_ms"] == 1000
        assert d["duration_ms"] == 200
        assert d["effect_type"] == "impact"
        assert d["intensity"] == 0.8
        assert d["motion"]["pitch"] == 0.5
        assert d["motion"]["yaw"] == -0.3
        assert d["environment"]["wind"] == 0.4
        assert d["environment"]["scent"] == "ocean"
        assert d["reasoning"] == "Test"

    def test_values_rounded(self):
        event = HapticEvent(
            timestamp_ms=0, duration_ms=100,
            effect_type=EffectType.SWAY, intensity=0.33333,
            motion=MotionVector(pitch=0.11111),
        )
        d = _event_to_dict(event)
        assert d["intensity"] == round(0.33333, 3)
        assert d["motion"]["pitch"] == round(0.11111, 3)


class TestEventsToDicts:
    def test_batch_conversion(self):
        events = [
            HapticEvent(timestamp_ms=i * 100, duration_ms=100, effect_type=EffectType.IMPACT, intensity=0.5)
            for i in range(3)
        ]
        result = _events_to_dicts(events)
        assert len(result) == 3
        assert result[0]["timestamp_ms"] == 0
        assert result[2]["timestamp_ms"] == 200


# ---------------------------------------------------------------------------
# _parse_events  (round-trip)
# ---------------------------------------------------------------------------

class TestParseEvents:
    def test_roundtrip(self):
        original = HapticEvent(
            timestamp_ms=500, duration_ms=300,
            effect_type=EffectType.VIBRATION, intensity=0.6,
            motion=MotionVector(pitch=0.2, yaw=-0.1, heave=0.0),
            environment=EnvironmentEffects(fog=0.3, scent=ScentType.SMOKE),
            reasoning="Roundtrip test",
        )
        d = _event_to_dict(original)
        parsed = _parse_events([d])
        assert len(parsed) == 1
        p = parsed[0]
        assert p.timestamp_ms == original.timestamp_ms
        assert p.effect_type == original.effect_type
        assert p.motion.pitch == pytest.approx(original.motion.pitch, abs=1e-3)
        assert p.environment.fog == pytest.approx(original.environment.fog, abs=1e-3)
        assert p.environment.scent == original.environment.scent

    def test_sorted_by_timestamp(self):
        raw = [
            {"timestamp_ms": 300, "duration_ms": 100, "effect_type": "impact", "intensity": 0.5},
            {"timestamp_ms": 100, "duration_ms": 100, "effect_type": "sway", "intensity": 0.3},
            {"timestamp_ms": 200, "duration_ms": 100, "effect_type": "vibration", "intensity": 0.4},
        ]
        events = _parse_events(raw)
        timestamps = [e.timestamp_ms for e in events]
        assert timestamps == sorted(timestamps)

    def test_skips_malformed_events(self):
        raw = [
            {"timestamp_ms": 100, "duration_ms": 100, "effect_type": "impact", "intensity": 0.5},
            {"timestamp_ms": "not_a_number", "duration_ms": "bad", "intensity": "bad"},
            {"timestamp_ms": 200, "duration_ms": 100, "effect_type": "sway", "intensity": 0.3},
        ]
        events = _parse_events(raw)
        assert len(events) == 2

    def test_defaults_for_missing_fields(self):
        raw = [{"timestamp_ms": 0}]  # minimal
        events = _parse_events(raw)
        assert len(events) == 1
        assert events[0].duration_ms == 500  # default
        assert events[0].effect_type == EffectType.IMPACT  # default
        assert events[0].intensity == pytest.approx(0.5)  # default

    def test_values_clamped(self):
        raw = [{
            "timestamp_ms": 0,
            "duration_ms": 100,
            "effect_type": "impact",
            "intensity": 5.0,  # over max
            "motion": {"pitch": 3.0},  # over max
            "environment": {"wind": -1.0},  # under min
        }]
        events = _parse_events(raw)
        assert events[0].intensity == pytest.approx(1.0)
        assert events[0].motion.pitch == pytest.approx(1.0)
        assert events[0].environment.wind == pytest.approx(0.0)
