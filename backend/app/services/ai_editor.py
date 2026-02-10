import asyncio
import json
import logging
from typing import Optional

from google import genai
from google.genai import types

from ..config import get_settings
from ..models.haptic import (
    HapticEvent, HapticTimeline, MotionVector, EnvironmentEffects,
    EffectType, ScentType, clamp,
)

logger = logging.getLogger(__name__)

# Gemini 3 Flash: 1M input, 65K output tokens.
# Chunk size of 50 events × ~200 tokens each ≈ 10K output tokens — safe headroom.
# Chunking is still valuable for parallelism (faster) and resilience (one chunk fails, rest survive).
CHUNK_SIZE = 50
CONTEXT_OVERLAP = 3  # read-only neighbor events for continuity

AI_EDIT_PROMPT = """You are a 4DX haptic event editor. You receive a CHUNK of haptic events
from a larger timeline, plus a natural language editing instruction.
Modify the events in the EDIT section according to the instruction.

Each haptic event has these fields:
- timestamp_ms (int): when the event starts
- duration_ms (int, 50-5000): how long the event lasts
- effect_type: one of "impact", "sway", "vibration", "freefall", "acceleration"
- intensity (float, 0.0-1.0): overall effect strength
- motion: { pitch (-1 to 1), yaw (-1 to 1), heave (-1 to 1) }
- environment: { wind (0-1), water (0-1), fog (0-1), strobe (0-1), scent: none/forest/ocean/smoke/flowers }
- reasoning (string): why this event exists

You may:
- Modify values on existing events
- Add new events (within this chunk's time range)
- Remove events (omit them from output)
- Batch-modify events matching criteria (e.g., "all impacts", "events after 30s")

RULES:
- Return ONLY the edited events for this chunk (not the context events)
- Preserve ordering by timestamp_ms
- Keep all values within valid ranges
- Update the "reasoning" field on any event you modify or create
- If the instruction is unclear, make your best interpretation

Respond with JSON:
{
  "summary": "Brief description of changes to this chunk",
  "events_modified": <count>,
  "events_added": <count>,
  "events_removed": <count>,
  "events": [ ...edited events for this chunk only... ]
}"""


def _safe_effect_type(raw: str) -> EffectType:
    raw_lower = raw.strip().lower()
    try:
        return EffectType(raw_lower)
    except ValueError:
        return EffectType.IMPACT


def _safe_scent(raw: str) -> ScentType:
    try:
        return ScentType(raw.strip().lower())
    except ValueError:
        return ScentType.NONE


def _event_to_dict(e: HapticEvent) -> dict:
    return {
        "timestamp_ms": e.timestamp_ms,
        "duration_ms": e.duration_ms,
        "effect_type": e.effect_type.value,
        "intensity": round(e.intensity, 3),
        "motion": {
            "pitch": round(e.motion.pitch, 3),
            "yaw": round(e.motion.yaw, 3),
            "heave": round(e.motion.heave, 3),
        },
        "environment": {
            "wind": round(e.environment.wind, 3),
            "water": round(e.environment.water, 3),
            "fog": round(e.environment.fog, 3),
            "strobe": round(e.environment.strobe, 3),
            "scent": e.environment.scent.value,
        },
        "reasoning": e.reasoning,
    }


def _events_to_dicts(events: list[HapticEvent]) -> list[dict]:
    return [_event_to_dict(e) for e in events]


def _parse_events(raw_events: list[dict]) -> list[HapticEvent]:
    events = []
    for e in raw_events:
        try:
            motion_raw = e.get("motion", {})
            env_raw = e.get("environment", {})
            event = HapticEvent(
                timestamp_ms=int(e.get("timestamp_ms", 0)),
                duration_ms=max(50, min(5000, int(e.get("duration_ms", 500)))),
                effect_type=_safe_effect_type(str(e.get("effect_type", "impact"))),
                intensity=clamp(float(e.get("intensity", 0.5)), 0.0, 1.0),
                motion=MotionVector(
                    pitch=clamp(float(motion_raw.get("pitch", 0)), -1.0, 1.0),
                    yaw=clamp(float(motion_raw.get("yaw", 0)), -1.0, 1.0),
                    heave=clamp(float(motion_raw.get("heave", 0)), -1.0, 1.0),
                ),
                environment=EnvironmentEffects(
                    wind=clamp(float(env_raw.get("wind", 0)), 0.0, 1.0),
                    water=clamp(float(env_raw.get("water", 0)), 0.0, 1.0),
                    fog=clamp(float(env_raw.get("fog", 0)), 0.0, 1.0),
                    strobe=clamp(float(env_raw.get("strobe", 0)), 0.0, 1.0),
                    scent=_safe_scent(str(env_raw.get("scent", "none"))),
                ),
                reasoning=str(e.get("reasoning", "")),
            )
            events.append(event)
        except Exception as ex:
            logger.warning(f"Skipping malformed event: {ex}")
            continue
    events.sort(key=lambda ev: ev.timestamp_ms)
    return events


async def _edit_chunk(
    client: genai.Client,
    model: str,
    prompt: str,
    scope_desc: str,
    chunk_events: list[HapticEvent],
    context_before: list[HapticEvent],
    context_after: list[HapticEvent],
    chunk_idx: int,
    total_chunks: int,
    total_events: int,
) -> dict:
    """Edit a single chunk of events via Gemini Flash."""

    chunk_json = _events_to_dicts(chunk_events)
    before_json = _events_to_dicts(context_before) if context_before else []
    after_json = _events_to_dicts(context_after) if context_after else []

    context_section = ""
    if before_json:
        context_section += f"\nCONTEXT BEFORE (read-only, do NOT include in output):\n{json.dumps(before_json, separators=(',', ':'))}\n"
    if after_json:
        context_section += f"\nCONTEXT AFTER (read-only, do NOT include in output):\n{json.dumps(after_json, separators=(',', ':'))}\n"

    user_message = f"""INSTRUCTION: {prompt}

SCOPE: {scope_desc}
CHUNK: {chunk_idx + 1}/{total_chunks} ({len(chunk_events)} of {total_events} total events)
{context_section}
EVENTS TO EDIT ({len(chunk_json)} events):
{json.dumps(chunk_json, separators=(',', ':'))}"""

    response = await client.aio.models.generate_content(
        model=model,
        contents=[user_message],
        config=types.GenerateContentConfig(
            system_instruction=AI_EDIT_PROMPT,
            temperature=0.3,
            response_mime_type="application/json",
        ),
    )

    if not response.text:
        logger.warning(f"Empty response for chunk {chunk_idx + 1}, keeping original events")
        return {
            "events": chunk_events,
            "events_modified": 0,
            "events_added": 0,
            "events_removed": 0,
            "summary": "No changes (empty response)",
        }

    try:
        result = json.loads(response.text)
    except json.JSONDecodeError:
        logger.warning(f"Malformed JSON for chunk {chunk_idx + 1}, keeping original events")
        return {
            "events": chunk_events,
            "events_modified": 0,
            "events_added": 0,
            "events_removed": 0,
            "summary": "No changes (parse error)",
        }

    edited = _parse_events(result.get("events", []))
    return {
        "events": edited,
        "events_modified": result.get("events_modified", 0),
        "events_added": result.get("events_added", 0),
        "events_removed": result.get("events_removed", 0),
        "summary": result.get("summary", ""),
    }


async def ai_edit_timeline(
    prompt: str,
    timeline: HapticTimeline,
    scene_scope: Optional[int] = None,
) -> dict:
    """Edit haptic events using chunked parallel Gemini Flash calls.

    Events are split into chunks of ~25, each processed independently
    with neighboring context for continuity — same pattern as Pass 2
    segment processing. This avoids Flash's 8K output token limit.
    """
    settings = get_settings()
    client = genai.Client(api_key=settings.google_api_key)

    all_events = timeline.events

    # Scope filtering
    scoped_indices: list[int] = []
    if scene_scope is not None and 0 <= scene_scope < len(timeline.metadata.scene_segments):
        seg = timeline.metadata.scene_segments[scene_scope]
        for i, ev in enumerate(all_events):
            if ev.timestamp_ms >= seg.start_ms and ev.timestamp_ms < seg.end_ms:
                scoped_indices.append(i)
        scope_desc = (
            f"Only modify the {len(scoped_indices)} events within "
            f"{seg.start_ms}ms–{seg.end_ms}ms ({seg.description})"
        )
        events_to_edit = [all_events[i] for i in scoped_indices]
    else:
        scope_desc = "All events"
        scoped_indices = list(range(len(all_events)))
        events_to_edit = list(all_events)

    total = len(events_to_edit)
    logger.info(f"AI Edit: prompt='{prompt}', scope={scope_desc}, events={total}")

    # Split into chunks with context overlap
    chunks: list[tuple[list[HapticEvent], list[HapticEvent], list[HapticEvent]]] = []
    for start in range(0, total, CHUNK_SIZE):
        end = min(start + CHUNK_SIZE, total)
        chunk = events_to_edit[start:end]
        ctx_before = events_to_edit[max(0, start - CONTEXT_OVERLAP):start]
        ctx_after = events_to_edit[end:end + CONTEXT_OVERLAP]
        chunks.append((chunk, ctx_before, ctx_after))

    num_chunks = len(chunks)
    logger.info(f"AI Edit: splitting {total} events into {num_chunks} chunks of ~{CHUNK_SIZE}")

    # Process all chunks in parallel
    tasks = [
        _edit_chunk(
            client=client,
            model=settings.flash_model,
            prompt=prompt,
            scope_desc=scope_desc,
            chunk_events=chunk,
            context_before=ctx_before,
            context_after=ctx_after,
            chunk_idx=i,
            total_chunks=num_chunks,
            total_events=total,
        )
        for i, (chunk, ctx_before, ctx_after) in enumerate(chunks)
    ]
    results = await asyncio.gather(*tasks)

    # Combine chunk results
    all_edited: list[HapticEvent] = []
    total_modified = 0
    total_added = 0
    total_removed = 0
    summaries: list[str] = []

    for r in results:
        all_edited.extend(r["events"])
        total_modified += r["events_modified"]
        total_added += r["events_added"]
        total_removed += r["events_removed"]
        if r["summary"]:
            summaries.append(r["summary"])

    all_edited.sort(key=lambda e: e.timestamp_ms)

    # Merge back if scoped
    if scene_scope is not None and scoped_indices:
        final_events = list(all_events)
        for i in sorted(scoped_indices, reverse=True):
            final_events.pop(i)
        final_events.extend(all_edited)
        final_events.sort(key=lambda e: e.timestamp_ms)
    else:
        final_events = all_edited

    # Use the first non-empty summary, or combine
    summary = summaries[0] if len(summaries) == 1 else "; ".join(s for s in summaries if s) or "Events modified"

    logger.info(
        f"AI Edit complete: {total_modified} modified, {total_added} added, "
        f"{total_removed} removed, {len(final_events)} total"
    )

    return {
        "summary": summary,
        "events_modified": total_modified,
        "events_added": total_added,
        "events_removed": total_removed,
        "events": final_events,
    }
