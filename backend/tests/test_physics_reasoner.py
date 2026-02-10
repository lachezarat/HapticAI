"""Tests for physics_reasoner: effect type mapping, function call parsing, event merging."""

import pytest
from unittest.mock import MagicMock
from collections.abc import Mapping

from app.models.haptic import (
    HapticEvent, MotionVector, EnvironmentEffects,
    EffectType, ScentType, SceneSegment, SceneType,
    clamp,
)
from app.services.physics_reasoner import (
    _safe_effect_type,
    _parse_function_calls,
    _merge_nearby_events,
    _get_relevant_scene_context,
    _EFFECT_TYPE_FALLBACK,
)
from app.services.video_processor import SegmentInfo


# ---------------------------------------------------------------------------
# _safe_effect_type
# ---------------------------------------------------------------------------

class TestSafeEffectType:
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
        assert _safe_effect_type("  Sway  ") == EffectType.SWAY

    @pytest.mark.parametrize("raw,expected_value", [
        ("shake", "vibration"),
        ("rumble", "vibration"),
        ("drop", "freefall"),
        ("fall", "freefall"),
        ("jolt", "impact"),
        ("bump", "impact"),
        ("lean", "sway"),
        ("push", "acceleration"),
        ("thrust", "acceleration"),
        ("boost", "acceleration"),
    ])
    def test_fallback_map(self, raw, expected_value):
        result = _safe_effect_type(raw)
        assert result == EffectType(expected_value)

    def test_unknown_defaults_to_impact(self):
        assert _safe_effect_type("earthquake") == EffectType.IMPACT
        assert _safe_effect_type("") == EffectType.IMPACT

    def test_fallback_map_completeness(self):
        """Every value in the fallback map must be a valid EffectType."""
        for key, value in _EFFECT_TYPE_FALLBACK.items():
            assert EffectType(value), f"Fallback '{key}' → '{value}' is not a valid EffectType"


# ---------------------------------------------------------------------------
# Mock Gemini response helpers
# ---------------------------------------------------------------------------

def _mock_function_call(name: str, args: dict):
    fc = MagicMock()
    fc.name = name
    fc.args = args
    return fc


def _mock_response(function_calls: list):
    """Build a mock Gemini response with the given function calls."""
    parts = []
    for fc in function_calls:
        part = MagicMock()
        part.function_call = fc
        parts.append(part)

    content = MagicMock()
    content.parts = parts

    candidate = MagicMock()
    candidate.content = content

    response = MagicMock()
    response.candidates = [candidate]
    return response


def _empty_response():
    response = MagicMock()
    response.candidates = []
    return response


def _no_parts_response():
    candidate = MagicMock()
    candidate.content = MagicMock()
    candidate.content.parts = []
    response = MagicMock()
    response.candidates = [candidate]
    return response


# ---------------------------------------------------------------------------
# _parse_function_calls
# ---------------------------------------------------------------------------

class TestParseFunctionCalls:
    def test_motion_event(self):
        fc = _mock_function_call("add_motion_event", {
            "timestamp_ms": 1000,
            "duration_ms": 200,
            "effect_type": "impact",
            "pitch": 0.5,
            "yaw": -0.3,
            "heave": 0.1,
            "intensity": 0.8,
            "reasoning": "Car crash",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert len(events) == 1
        e = events[0]
        assert e.timestamp_ms == 1000
        assert e.effect_type == EffectType.IMPACT
        assert e.motion.pitch == pytest.approx(0.5)
        assert e.motion.yaw == pytest.approx(-0.3)
        assert e.intensity == pytest.approx(0.8)
        assert e.reasoning == "Car crash"

    def test_environment_event(self):
        fc = _mock_function_call("add_environment_effect", {
            "timestamp_ms": 2000,
            "duration_ms": 1000,
            "wind": 0.7,
            "water": 0.0,
            "fog": 0.3,
            "strobe": 0.0,
            "scent": "ocean",
            "reasoning": "Beach scene",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert len(events) == 1
        e = events[0]
        assert e.environment.wind == pytest.approx(0.7)
        assert e.environment.fog == pytest.approx(0.3)
        assert e.environment.scent == ScentType.OCEAN
        assert e.intensity == pytest.approx(0.7)  # max of env values

    def test_time_offset_applied(self):
        fc = _mock_function_call("add_motion_event", {
            "timestamp_ms": 500,
            "duration_ms": 100,
            "effect_type": "vibration",
            "pitch": 0.0, "yaw": 0.0, "heave": 0.0,
            "intensity": 0.5,
            "reasoning": "",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=5000)
        assert events[0].timestamp_ms == 5500

    def test_empty_response(self):
        events = _parse_function_calls(_empty_response(), time_offset_ms=0)
        assert events == []

    def test_no_parts_response(self):
        events = _parse_function_calls(_no_parts_response(), time_offset_ms=0)
        assert events == []

    def test_nested_motion_args(self):
        """Gemini sometimes nests motion values under a 'motion' key."""
        fc = _mock_function_call("add_motion_event", {
            "timestamp_ms": 100,
            "duration_ms": 200,
            "effect_type": "sway",
            "motion": {"pitch": 0.4, "yaw": -0.2, "heave": 0.0},
            "intensity": 0.6,
            "reasoning": "Nested args",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert len(events) == 1
        assert events[0].motion.pitch == pytest.approx(0.4)
        assert events[0].motion.yaw == pytest.approx(-0.2)

    def test_nested_environment_args(self):
        """Gemini sometimes nests env values under an 'environment' key."""
        fc = _mock_function_call("add_environment_effect", {
            "timestamp_ms": 100,
            "duration_ms": 500,
            "environment": {"wind": 0.5, "water": 0.3, "fog": 0.0, "strobe": 0.0, "scent": "smoke"},
            "reasoning": "Nested env",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert len(events) == 1
        assert events[0].environment.wind == pytest.approx(0.5)
        assert events[0].environment.scent == ScentType.SMOKE

    def test_duration_clamped(self):
        fc = _mock_function_call("add_motion_event", {
            "timestamp_ms": 0,
            "duration_ms": 10000,  # way too long
            "effect_type": "impact",
            "intensity": 0.5,
            "reasoning": "",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert events[0].duration_ms == 5000

    def test_intensity_clamped(self):
        fc = _mock_function_call("add_motion_event", {
            "timestamp_ms": 0,
            "duration_ms": 200,
            "effect_type": "impact",
            "intensity": 2.5,  # over max
            "reasoning": "",
        })
        events = _parse_function_calls(_mock_response([fc]), time_offset_ms=0)
        assert events[0].intensity == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# _merge_nearby_events
# ---------------------------------------------------------------------------

class TestMergeNearbyEvents:
    def test_empty_list(self):
        assert _merge_nearby_events([]) == []

    def test_single_event(self):
        event = HapticEvent(
            timestamp_ms=100, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.5,
        )
        result = _merge_nearby_events([event])
        assert len(result) == 1

    def test_events_within_threshold_merged(self):
        motion_event = HapticEvent(
            timestamp_ms=1000, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.7,
            motion=MotionVector(pitch=0.5),
        )
        env_event = HapticEvent(
            timestamp_ms=1050, duration_ms=500,
            effect_type=EffectType.SWAY, intensity=0.4,
            environment=EnvironmentEffects(wind=0.6),
        )
        result = _merge_nearby_events([motion_event, env_event], threshold_ms=100)
        assert len(result) == 1
        merged = result[0]
        assert merged.motion.pitch == pytest.approx(0.5)
        assert merged.environment.wind == pytest.approx(0.6)
        assert merged.intensity == pytest.approx(0.7)  # max of both

    def test_events_outside_threshold_not_merged(self):
        e1 = HapticEvent(
            timestamp_ms=1000, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.5,
        )
        e2 = HapticEvent(
            timestamp_ms=2000, duration_ms=200,
            effect_type=EffectType.SWAY, intensity=0.3,
        )
        result = _merge_nearby_events([e1, e2], threshold_ms=100)
        assert len(result) == 2

    def test_reasoning_concatenated(self):
        e1 = HapticEvent(
            timestamp_ms=100, duration_ms=100,
            effect_type=EffectType.IMPACT, intensity=0.5,
            reasoning="First",
        )
        e2 = HapticEvent(
            timestamp_ms=150, duration_ms=100,
            effect_type=EffectType.SWAY, intensity=0.3,
            reasoning="Second",
        )
        result = _merge_nearby_events([e1, e2], threshold_ms=100)
        assert "First" in result[0].reasoning
        assert "Second" in result[0].reasoning


# ---------------------------------------------------------------------------
# _get_relevant_scene_context
# ---------------------------------------------------------------------------

class TestGetRelevantSceneContext:
    def test_overlapping_scene(self):
        segment = SegmentInfo(path="/tmp/seg.mp4", index=0, start_ms=0, end_ms=5000)
        scenes = [
            SceneSegment(start_ms=0, end_ms=3000, scene_type=SceneType.ACTION, intensity=0.8, description="Chase"),
            SceneSegment(start_ms=3000, end_ms=6000, scene_type=SceneType.DIALOGUE, intensity=0.2, description="Talk"),
        ]
        ctx = _get_relevant_scene_context(segment, scenes)
        assert "Chase" in ctx
        assert "Talk" in ctx

    def test_no_overlap(self):
        segment = SegmentInfo(path="/tmp/seg.mp4", index=0, start_ms=10000, end_ms=15000)
        scenes = [
            SceneSegment(start_ms=0, end_ms=5000, scene_type=SceneType.ACTION, intensity=0.8, description="Early"),
        ]
        ctx = _get_relevant_scene_context(segment, scenes)
        assert "No specific scene context" in ctx

    def test_empty_scenes(self):
        segment = SegmentInfo(path="/tmp/seg.mp4", index=0, start_ms=0, end_ms=5000)
        ctx = _get_relevant_scene_context(segment, [])
        assert "No specific scene context" in ctx
