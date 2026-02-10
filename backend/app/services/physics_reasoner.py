import asyncio
import json
import logging
import os

from google import genai
from google.genai import types

from collections.abc import Mapping
from typing import Callable

from ..config import get_settings
from ..models.haptic import (
    HapticEvent, MotionVector, EnvironmentEffects,
    EffectType, ScentType, SceneSegment, SceneType,
    clamp,
)
from .video_processor import SegmentInfo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

NARRATIVE_ANALYSIS_PROMPT = """You are a cinematic analyst for 4DX haptic experience design.

Analyze this video and produce two things:

1. A list of timestamped scene segments, each classified as:
   - "action": Physical impacts, chases, explosions, fights, crashes, fast motion, stunts
   - "dialogue": Conversation, emotional scenes, close-ups with minimal motion
   - "ambient": Establishing shots, scenery, slow movement, atmosphere
   - "transition": Scene changes, fades, cuts between locations, title cards

2. A narrative summary describing the overall arc of the video — what happens, in what order,
   and what the major physical/emotional beats are. This summary will be used to give context
   to a second, frame-precise analysis pass.

IMPORTANT:
- Timestamps must be in milliseconds from the start of the video
- ALL timestamps MUST be within the video duration provided by the user — NEVER exceed it
- The last segment's end_ms must equal the video duration, not exceed it
- Every moment of the video must be covered — no gaps between segments
- Be precise with timestamps — watch for scene boundaries
- Action scenes should have intensity >= 0.6
- Dialogue scenes typically have intensity 0.1-0.3
- Ambient scenes typically have intensity 0.0-0.2
- Transitions typically have intensity 0.1-0.3"""


def _build_narrative_schema(video_duration_ms: int) -> dict:
    """Build the narrative response schema with duration-aware constraints."""
    return {
        "type": "OBJECT",
        "properties": {
            "perceived_video_duration_ms": {
                "type": "INTEGER",
                "description": "The total duration of the video in milliseconds as you perceive it",
                "minimum": 0,
            },
            "narrative_summary": {"type": "STRING"},
            "segments": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "start_ms": {"type": "INTEGER", "minimum": 0},
                        "end_ms": {"type": "INTEGER", "minimum": 0},
                        "scene_type": {"type": "STRING", "enum": ["action", "dialogue", "ambient", "transition"]},
                        "intensity": {"type": "NUMBER", "minimum": 0.0, "maximum": 1.0},
                        "description": {"type": "STRING"},
                    },
                    "required": ["start_ms", "end_ms", "scene_type", "intensity", "description"],
                },
            },
        },
        "required": ["perceived_video_duration_ms", "narrative_summary", "segments"],
    }


PHYSICS_REASONING_PROMPT = """You are a 4DX haptic experience designer with deep expertise in physics and cinema.
Your job is to "feel" this video segment — analyze the physical forces, impacts, motion, and
environmental conditions at every frame, then emit precise haptic events using the provided tools.

You are watching this segment at 24 frames per second. Use this temporal precision to place
events at exact millisecond timestamps.

PHYSICS GUIDELINES:
- Pitch (forward/backward): Forward impacts (car crash from front) → positive pitch. Backward force → negative pitch.
- Yaw (left/right): Left-side impacts → negative yaw (viewer thrown right). Right-side impacts → positive yaw.
- Heave (up/down): Explosions, jumps, upward force → positive heave. Falls, drops, downward force → negative heave.
- Intensity should reflect real-world force magnitude:
  - Gentle breeze = 0.1-0.2
  - Walking/light movement = 0.2-0.3
  - Running/moderate action = 0.3-0.5
  - Car chase/fight = 0.5-0.7
  - Explosion/major crash = 0.7-0.9
  - Catastrophic impact = 0.9-1.0
- Duration: Sharp impacts are short (100-500ms). Sustained forces like wind are longer (1000-3000ms). Vibrations can be 200-1000ms.

DESIGN PRINCIPLES:
- Less is more: Don't overload the viewer. Sparse, well-timed events beat constant stimulation.
- Anticipation: A subtle motion before the big impact heightens the experience.
- Match the camera: If the camera shakes, the seat should shake. If the camera tilts, the seat tilts.
- Directionality matters: If something hits from the left of screen, yaw should reflect that.
- Environment tells the story: Rain → water spray. Outdoor wind → wind effect. Fire/explosion → strobe. Forest → forest scent.
- Use environment effects sparingly — they're accents, not constants.

Call the tools for EVERY significant physical moment. Think carefully about the physics before each tool call.
Timestamps are in milliseconds from the START of this video segment."""


# ---------------------------------------------------------------------------
# Function Calling Tool Declarations
# ---------------------------------------------------------------------------

ADD_MOTION_EVENT = types.FunctionDeclaration(
    name="add_motion_event",
    description="Emit a physical seat motion event. Call this for impacts, tilts, vibrations, acceleration, and freefall moments.",
    parameters=types.Schema(
        type="OBJECT",
        properties={
            "timestamp_ms": types.Schema(type="INTEGER", description="Millisecond offset from segment start"),
            "duration_ms": types.Schema(type="INTEGER", description="How long the motion lasts (100-3000ms)"),
            "effect_type": types.Schema(type="STRING", description="Type of physical effect", enum=["impact", "sway", "vibration", "freefall", "acceleration"]),
            "pitch": types.Schema(type="NUMBER", description="Forward/backward tilt: -1.0 (thrown back) to 1.0 (thrown forward)"),
            "yaw": types.Schema(type="NUMBER", description="Left/right tilt: -1.0 (thrown left) to 1.0 (thrown right)"),
            "heave": types.Schema(type="NUMBER", description="Up/down motion: -1.0 (pushed down) to 1.0 (pushed up)"),
            "intensity": types.Schema(type="NUMBER", description="Overall force intensity: 0.0 to 1.0"),
            "reasoning": types.Schema(type="STRING", description="Explain the physical event causing this motion"),
        },
        required=["timestamp_ms", "duration_ms", "effect_type", "pitch", "yaw", "heave", "intensity", "reasoning"],
    ),
)

ADD_ENVIRONMENT_EFFECT = types.FunctionDeclaration(
    name="add_environment_effect",
    description="Emit an environmental effect. Call this for wind, water spray, fog, strobe lights, or scents triggered by on-screen events.",
    parameters=types.Schema(
        type="OBJECT",
        properties={
            "timestamp_ms": types.Schema(type="INTEGER", description="Millisecond offset from segment start"),
            "duration_ms": types.Schema(type="INTEGER", description="How long the effect lasts (100-5000ms)"),
            "wind": types.Schema(type="NUMBER", description="Wind intensity: 0.0 to 1.0"),
            "water": types.Schema(type="NUMBER", description="Water spray intensity: 0.0 to 1.0"),
            "fog": types.Schema(type="NUMBER", description="Fog density: 0.0 to 1.0"),
            "strobe": types.Schema(type="NUMBER", description="Strobe flash intensity: 0.0 to 1.0"),
            "scent": types.Schema(type="STRING", description="Scent type for the effect", enum=["none", "forest", "ocean", "smoke", "flowers"]),
            "reasoning": types.Schema(type="STRING", description="Explain why this environmental effect fits the scene"),
        },
        required=["timestamp_ms", "duration_ms", "wind", "water", "fog", "strobe", "scent", "reasoning"],
    ),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Map invalid effect_type values that Gemini sometimes returns to valid EffectTypes
_EFFECT_TYPE_FALLBACK = {
    "pitch": "impact",
    "yaw": "sway",
    "heave": "freefall",
    "tilt": "sway",
    "shake": "vibration",
    "rumble": "vibration",
    "drop": "freefall",
    "fall": "freefall",
    "jolt": "impact",
    "bump": "impact",
    "lean": "sway",
    "push": "acceleration",
    "thrust": "acceleration",
    "boost": "acceleration",
}


def _safe_effect_type(raw: str) -> EffectType:
    """Convert a raw effect_type string to a valid EffectType, with fallback."""
    raw_lower = raw.strip().lower()
    # Try direct match first
    try:
        return EffectType(raw_lower)
    except ValueError:
        pass
    # Try fallback map
    mapped = _EFFECT_TYPE_FALLBACK.get(raw_lower)
    if mapped:
        logger.warning(f"Mapped invalid effect_type '{raw}' → '{mapped}'")
        return EffectType(mapped)
    # Default fallback
    logger.warning(f"Unknown effect_type '{raw}', defaulting to 'impact'")
    return EffectType.IMPACT


def _parse_function_calls(response, time_offset_ms: int) -> list[HapticEvent]:
    """Extract haptic events from Gemini function call responses."""
    events = []

    if not response.candidates:
        return events

    for candidate in response.candidates:
        if not candidate.content or not candidate.content.parts:
            continue
        for part in candidate.content.parts:
            if not part.function_call:
                continue

            fc = part.function_call
            args = dict(fc.args) if fc.args else {}

            timestamp = int(args.get("timestamp_ms", 0)) + time_offset_ms
            duration = int(args.get("duration_ms", 500))
            reasoning = str(args.get("reasoning", ""))

            if fc.name == "add_motion_event":
                motion_raw = args.get("motion")
                motion_obj: Mapping = motion_raw if isinstance(motion_raw, Mapping) else {}
                raw_pitch = args.get("pitch")
                raw_yaw = args.get("yaw")
                raw_heave = args.get("heave")
                if raw_pitch is None:
                    raw_pitch = motion_obj.get("pitch")
                if raw_yaw is None:
                    raw_yaw = motion_obj.get("yaw")
                if raw_heave is None:
                    raw_heave = motion_obj.get("heave")

                event = HapticEvent(
                    timestamp_ms=timestamp,
                    duration_ms=max(50, min(5000, duration)),
                    effect_type=_safe_effect_type(args.get("effect_type", "impact")),
                    motion=MotionVector(
                        pitch=clamp(raw_pitch if raw_pitch is not None else 0.0, -1.0, 1.0),
                        yaw=clamp(raw_yaw if raw_yaw is not None else 0.0, -1.0, 1.0),
                        heave=clamp(raw_heave if raw_heave is not None else 0.0, -1.0, 1.0),
                    ),
                    environment=EnvironmentEffects(),
                    intensity=clamp(args.get("intensity", 0.5), 0.0, 1.0),
                    reasoning=reasoning,
                )
                events.append(event)

            elif fc.name == "add_environment_effect":
                env_raw = args.get("environment")
                env_obj: Mapping = env_raw if isinstance(env_raw, Mapping) else {}
                raw_scent = args.get("scent")
                if raw_scent is None:
                    raw_scent = env_obj.get("scent")
                scent_value = str(raw_scent or "none").strip().lower()
                try:
                    scent = ScentType(scent_value)
                except ValueError:
                    scent = ScentType.NONE

                raw_wind = args.get("wind")
                raw_water = args.get("water")
                raw_fog = args.get("fog")
                raw_strobe = args.get("strobe")
                if raw_wind is None:
                    raw_wind = env_obj.get("wind")
                if raw_water is None:
                    raw_water = env_obj.get("water")
                if raw_fog is None:
                    raw_fog = env_obj.get("fog")
                if raw_strobe is None:
                    raw_strobe = env_obj.get("strobe")

                event = HapticEvent(
                    timestamp_ms=timestamp,
                    duration_ms=max(50, min(5000, duration)),
                    effect_type=EffectType.SWAY,
                    motion=MotionVector(),
                    environment=EnvironmentEffects(
                        wind=clamp(raw_wind if raw_wind is not None else 0.0, 0.0, 1.0),
                        water=clamp(raw_water if raw_water is not None else 0.0, 0.0, 1.0),
                        fog=clamp(raw_fog if raw_fog is not None else 0.0, 0.0, 1.0),
                        strobe=clamp(raw_strobe if raw_strobe is not None else 0.0, 0.0, 1.0),
                        scent=scent,
                    ),
                    intensity=max(
                        clamp(raw_wind if raw_wind is not None else 0.0, 0.0, 1.0),
                        clamp(raw_water if raw_water is not None else 0.0, 0.0, 1.0),
                        clamp(raw_fog if raw_fog is not None else 0.0, 0.0, 1.0),
                        clamp(raw_strobe if raw_strobe is not None else 0.0, 0.0, 1.0),
                    ),
                    reasoning=reasoning,
                )
                events.append(event)

    return events


def _merge_nearby_events(events: list[HapticEvent], threshold_ms: int = 100) -> list[HapticEvent]:
    """Merge motion and environment events that are within threshold_ms of each other."""
    if len(events) <= 1:
        return events

    events.sort(key=lambda e: e.timestamp_ms)
    merged = []

    i = 0
    while i < len(events):
        current = events[i].model_copy()
        j = i + 1

        while j < len(events) and abs(events[j].timestamp_ms - current.timestamp_ms) <= threshold_ms:
            other = events[j]
            # Merge environment effects into the motion event
            if current.motion.pitch == 0 and current.motion.yaw == 0 and current.motion.heave == 0:
                current.motion = other.motion
                current.effect_type = other.effect_type
            if (
                other.environment.wind > 0
                or other.environment.water > 0
                or other.environment.fog > 0
                or other.environment.strobe > 0
                or other.environment.scent != ScentType.NONE
            ):
                current.environment = EnvironmentEffects(
                    wind=max(current.environment.wind, other.environment.wind),
                    water=max(current.environment.water, other.environment.water),
                    fog=max(current.environment.fog, other.environment.fog),
                    strobe=max(current.environment.strobe, other.environment.strobe),
                    scent=other.environment.scent if other.environment.scent != ScentType.NONE else current.environment.scent,
                )
            current.intensity = max(current.intensity, other.intensity)
            if other.reasoning and other.reasoning not in current.reasoning:
                current.reasoning = f"{current.reasoning} | {other.reasoning}"
            j += 1

        merged.append(current)
        i = j

    return merged


def _get_relevant_scene_context(
    segment: SegmentInfo,
    scene_segments: list[SceneSegment],
) -> str:
    """Build a context string describing what scene(s) overlap with this video segment."""
    relevant = []
    for ss in scene_segments:
        # Check if scene segment overlaps with this video segment
        if ss.end_ms > segment.start_ms and ss.start_ms < segment.end_ms:
            relevant.append(
                f"  [{ss.start_ms}-{ss.end_ms}ms] {ss.scene_type.value} "
                f"(intensity={ss.intensity:.1f}): {ss.description}"
            )
    if not relevant:
        return "No specific scene context available for this segment."
    return "Scene context for this segment:\n" + "\n".join(relevant)


# ---------------------------------------------------------------------------
# Pass 1 — Narrative Context (1 FPS, full video via File API)
# ---------------------------------------------------------------------------

async def analyze_narrative(
    video_path: str,
    video_duration_ms: int,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[list[SceneSegment], str]:
    """Pass 1: Upload full video via File API at 1 FPS.

    Returns scene segments and a narrative summary that will be passed
    as context to Pass 2's per-segment haptic generation.
    """
    import time as _time

    settings = get_settings()
    client = genai.Client(api_key=settings.google_api_key)

    # --- Upload ---
    upload_start = _time.time()
    logger.info(f"Pass 1: Uploading full video to Gemini Files API: {video_path}")
    if progress_callback:
        progress_callback("Uploading video to Gemini Files API...")
    video_file = client.files.upload(file=video_path)
    upload_elapsed = _time.time() - upload_start
    logger.info(f"Pass 1: Upload completed in {upload_elapsed:.1f}s")

    # --- Wait for file processing ---
    wait_start = _time.time()
    poll_count = 0
    while video_file.state == "PROCESSING":
        poll_count += 1
        elapsed = _time.time() - wait_start
        logger.info(f"Waiting for video processing... ({elapsed:.0f}s elapsed)")
        if progress_callback:
            progress_callback(f"Gemini processing video file... ({elapsed:.0f}s)")
        await asyncio.sleep(3)
        video_file = client.files.get(name=video_file.name)

    if video_file.state != "ACTIVE":
        raise RuntimeError(f"Video file failed to process. State: {video_file.state}")

    wait_elapsed = _time.time() - wait_start
    logger.info(f"Video file active: {video_file.name} (processing took {wait_elapsed:.1f}s)")

    # --- Call Gemini for narrative analysis ---
    api_start = _time.time()
    if progress_callback:
        progress_callback("Gemini 3 Pro analyzing narrative (1 FPS)...")
    logger.info("Pass 1: Calling Gemini 3 Pro for narrative analysis...")

    response = await asyncio.to_thread(
        client.models.generate_content,
        model=settings.pro_model,
        contents=[
            types.Content(
                role="user",
                parts=[
                    types.Part.from_uri(
                        file_uri=video_file.uri,
                        mime_type=video_file.mime_type,
                    ),
                    types.Part.from_text(
                        text=f"Analyze this video for 4DX haptic design. "
                             f"The video is exactly {video_duration_ms}ms "
                             f"({video_duration_ms / 1000:.1f}s) long. "
                             f"All timestamps MUST be within 0–{video_duration_ms}ms. "
                             f"Return scene segments and a narrative summary as JSON."
                    ),
                ],
            ),
        ],
        config=types.GenerateContentConfig(
            system_instruction=NARRATIVE_ANALYSIS_PROMPT,
            response_mime_type="application/json",
            response_schema=_build_narrative_schema(video_duration_ms),
            thinking_config=types.ThinkingConfig(thinking_level="low"),
            temperature=1.0,
        ),
    )

    api_elapsed = _time.time() - api_start
    total_elapsed = _time.time() - upload_start
    logger.info(f"Pass 1: Gemini API call completed in {api_elapsed:.1f}s (total Pass 1: {total_elapsed:.1f}s)")

    # Clean up the uploaded file
    try:
        client.files.delete(name=video_file.name)
    except Exception as e:
        logger.warning(f"Failed to delete uploaded file: {e}")

    # Parse the response
    if progress_callback:
        progress_callback(f"Pass 1 complete in {total_elapsed:.0f}s — parsing results...")

    result = json.loads(response.text)
    narrative_summary = result.get("narrative_summary", "")

    # Detect temporal drift: compare what Gemini perceived vs actual duration
    perceived_ms = result.get("perceived_video_duration_ms", video_duration_ms)
    raw_segments = result.get("segments", [])

    # Also check the actual max timestamp returned (more reliable than self-report)
    max_model_ms = max(
        (int(seg.get("end_ms", 0)) for seg in raw_segments),
        default=video_duration_ms,
    )
    # Use the larger of perceived duration and max timestamp as the model's "true" timeline
    model_timeline_ms = max(perceived_ms, max_model_ms)

    scale = video_duration_ms / model_timeline_ms if model_timeline_ms > video_duration_ms else 1.0
    if scale < 1.0:
        drift_pct = ((model_timeline_ms / video_duration_ms) - 1) * 100
        logger.warning(
            f"Pass 1: Gemini temporal drift detected — "
            f"perceived={perceived_ms}ms, max_timestamp={max_model_ms}ms, "
            f"actual={video_duration_ms}ms (drift=+{drift_pct:.1f}%). "
            f"Rescaling all timestamps by {scale:.4f}."
        )
    else:
        logger.info(
            f"Pass 1: Gemini perceived duration={perceived_ms}ms, "
            f"actual={video_duration_ms}ms — no rescaling needed."
        )

    segments = []
    for seg in raw_segments:
        raw_start = int(seg["start_ms"])
        raw_end = int(seg["end_ms"])
        start = max(0, min(int(raw_start * scale), video_duration_ms))
        end = max(0, min(int(raw_end * scale), video_duration_ms))
        if start >= end:
            logger.warning(
                f"Pass 1: Skipping degenerate segment "
                f"{raw_start}-{raw_end}ms (rescaled: {start}-{end}ms)"
            )
            continue
        segments.append(SceneSegment(
            start_ms=start,
            end_ms=end,
            scene_type=SceneType(seg["scene_type"]),
            intensity=max(0.0, min(1.0, float(seg["intensity"]))),
            description=seg["description"],
        ))

    logger.info(f"Pass 1 complete: {len(segments)} scene segments detected in {total_elapsed:.1f}s")
    logger.info(f"Narrative summary: {narrative_summary[:200]}...")
    for seg in segments:
        logger.info(
            f"  [{seg.start_ms}-{seg.end_ms}ms] {seg.scene_type.value} "
            f"(intensity={seg.intensity:.2f}): {seg.description}"
        )

    return segments, narrative_summary


# ---------------------------------------------------------------------------
# Pass 2 — Frame-Precise Haptics (24 FPS, inline segments)
# ---------------------------------------------------------------------------

async def generate_haptics(
    segment_files: list[SegmentInfo],
    narrative_summary: str,
    scene_segments: list[SceneSegment],
    progress_callback: Callable | None = None,
) -> list[HapticEvent]:
    """Pass 2: Process each video segment at 24 FPS via inline upload.

    Each segment is sent with the narrative context from Pass 1 so the model
    understands what happens before and after this segment.
    """
    settings = get_settings()
    client = genai.Client(api_key=settings.google_api_key)
    tools = types.Tool(function_declarations=[ADD_MOTION_EVENT, ADD_ENVIRONMENT_EFFECT])

    all_events: list[HapticEvent] = []

    import time as _time

    for seg_info in segment_files:
        seg_start_time = _time.time()
        logger.info(
            f"Pass 2: Processing segment {seg_info.index + 1}/{len(segment_files)} "
            f"({seg_info.start_ms}-{seg_info.end_ms}ms) at {settings.video_fps} FPS"
        )

        if progress_callback:
            progress_callback(
                seg_info.index, len(segment_files), len(all_events),
                f"Pass 2: Analyzing segment {seg_info.index + 1}/{len(segment_files)} "
                f"({seg_info.start_ms/1000:.0f}s–{seg_info.end_ms/1000:.0f}s)..."
            )

        # Read segment bytes for inline upload
        try:
            with open(seg_info.path, "rb") as f:
                video_bytes = f.read()
        except Exception as e:
            logger.error(f"Failed to read segment file {seg_info.path}: {e}")
            continue

        file_size_mb = len(video_bytes) / (1024 * 1024)
        logger.info(f"  Segment size: {file_size_mb:.1f}MB")

        # Build context from Pass 1
        scene_context = _get_relevant_scene_context(seg_info, scene_segments)

        user_prompt = (
            f"Analyze this video segment and generate haptic events for every significant "
            f"physical moment.\n\n"
            f"NARRATIVE CONTEXT (from full video analysis):\n{narrative_summary}\n\n"
            f"{scene_context}\n\n"
            f"This segment covers {seg_info.start_ms}ms to {seg_info.end_ms}ms of the full video.\n"
            f"Timestamps in your tool calls should be milliseconds from the START of this segment "
            f"(0ms = the beginning of this segment)."
        )

        try:
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=settings.pro_model,
                contents=[
                    types.Content(
                        role="user",
                        parts=[
                            types.Part(
                                inline_data=types.Blob(
                                    data=video_bytes,
                                    mime_type="video/mp4",
                                ),
                                video_metadata=types.VideoMetadata(
                                    fps=settings.video_fps,
                                ),
                            ),
                            types.Part.from_text(text=user_prompt),
                        ],
                    ),
                ],
                config=types.GenerateContentConfig(
                    system_instruction=PHYSICS_REASONING_PROMPT,
                    media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH,
                    tools=[tools],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    thinking_config=types.ThinkingConfig(thinking_level="high"),
                    temperature=1.0,
                ),
            )

            usage = getattr(response, "usage_metadata", None)
            if usage is not None:
                prompt_t = getattr(usage, "prompt_token_count", None)
                cand_t = getattr(usage, "candidates_token_count", None)
                total_t = getattr(usage, "total_token_count", None)
                if any(v is not None for v in (prompt_t, cand_t, total_t)):
                    logger.info(f"  Tokens (segment {seg_info.index}): prompt={prompt_t} cand={cand_t} total={total_t}")

            # Parse function calls with time offset to absolute video time
            segment_events = _parse_function_calls(response, seg_info.start_ms)

            nonzero_motion = sum(
                1
                for e in segment_events
                if abs(e.motion.pitch) > 1e-6 or abs(e.motion.yaw) > 1e-6 or abs(e.motion.heave) > 1e-6
            )
            nonzero_env = sum(
                1
                for e in segment_events
                if (
                    e.environment.wind > 1e-6
                    or e.environment.water > 1e-6
                    or e.environment.fog > 1e-6
                    or e.environment.strobe > 1e-6
                    or e.environment.scent != ScentType.NONE
                )
            )

            seg_elapsed = _time.time() - seg_start_time
            logger.info(
                f"  → Generated {len(segment_events)} haptic events for segment {seg_info.index} "
                f"in {seg_elapsed:.1f}s"
            )
            logger.info(
                f"    Non-zero motion: {nonzero_motion}/{len(segment_events)} | "
                f"Non-zero env/scent: {nonzero_env}/{len(segment_events)}"
            )
            all_events.extend(segment_events)

            if progress_callback:
                progress_callback(
                    seg_info.index + 1, len(segment_files), len(all_events),
                    f"Pass 2: Segment {seg_info.index + 1}/{len(segment_files)} done "
                    f"({len(segment_events)} events, {seg_elapsed:.0f}s) — "
                    f"{len(all_events)} total events so far"
                )

        except Exception as e:
            seg_elapsed = _time.time() - seg_start_time
            logger.error(f"Gemini Pro failed for segment {seg_info.index} after {seg_elapsed:.1f}s: {e}")
            if progress_callback:
                progress_callback(
                    seg_info.index + 1, len(segment_files), len(all_events),
                    f"Pass 2: Segment {seg_info.index + 1} failed ({e}), continuing..."
                )

        # Clean up segment file
        try:
            os.remove(seg_info.path)
        except Exception:
            pass

    # Merge nearby events (handles overlap deduplication)
    merged = _merge_nearby_events(all_events)
    total_motion_nz = sum(
        1
        for e in merged
        if abs(e.motion.pitch) > 1e-6 or abs(e.motion.yaw) > 1e-6 or abs(e.motion.heave) > 1e-6
    )
    total_env_nz = sum(
        1
        for e in merged
        if (
            e.environment.wind > 1e-6
            or e.environment.water > 1e-6
            or e.environment.fog > 1e-6
            or e.environment.strobe > 1e-6
            or e.environment.scent != ScentType.NONE
        )
    )
    logger.info(
        f"Total haptic events after merge: {len(merged)} | "
        f"Non-zero motion: {total_motion_nz}/{len(merged)} | "
        f"Non-zero env/scent: {total_env_nz}/{len(merged)}"
    )
    if merged and total_motion_nz == 0 and total_env_nz == 0:
        logger.warning(
            "All merged events have zero motion and zero environment effects. "
            "This usually indicates the model returned nested args that weren't parsed, "
            "or omitted motion/env parameters entirely."
        )

    return merged
