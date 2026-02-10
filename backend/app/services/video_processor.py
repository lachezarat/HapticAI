import os
import subprocess
import json
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def get_video_duration_ms(video_path: str) -> int:
    """Get video duration in milliseconds using ffprobe.

    Uses the video stream duration (not the container format duration) to avoid
    mismatches when the audio track is longer than the video track.  Falls back
    to the container duration if the stream duration is unavailable.
    """
    # Try video-stream duration first
    cmd_stream = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_entries", "stream=duration",
        "-select_streams", "v:0",
        video_path,
    ]
    result = subprocess.run(cmd_stream, capture_output=True, text=True)
    if result.returncode == 0:
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        if streams and "duration" in streams[0]:
            duration_sec = float(streams[0]["duration"])
            logger.info(f"Video stream duration: {duration_sec:.3f}s")
            return int(duration_sec * 1000)

    # Fallback to container format duration
    cmd_format = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        video_path,
    ]
    result = subprocess.run(cmd_format, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")

    data = json.loads(result.stdout)
    duration_sec = float(data["format"]["duration"])
    logger.info(f"Container format duration (fallback): {duration_sec:.3f}s")
    return int(duration_sec * 1000)


def extract_audio(video_path: str, output_dir: str) -> str:
    """Extract audio from video as 22050Hz mono WAV."""
    wav_path = os.path.join(output_dir, "audio.wav")
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "22050",
        "-ac", "1",
        wav_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Audio extraction failed: {result.stderr}")

    logger.info(f"Audio extracted to {wav_path}")
    return wav_path


def trim_segment(video_path: str, start_ms: int, end_ms: int, output_dir: str, index: int) -> str:
    """Trim a segment from the video for detailed analysis."""
    segment_path = os.path.join(output_dir, f"segment_{index}.mp4")
    start_sec = start_ms / 1000.0
    duration_sec = (end_ms - start_ms) / 1000.0

    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_sec),
        "-i", video_path,
        "-t", str(duration_sec),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-c:a", "aac",
        segment_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Segment trim failed: {result.stderr}")

    logger.info(f"Segment {index} trimmed: {start_ms}ms-{end_ms}ms → {segment_path}")
    return segment_path


@dataclass
class SegmentInfo:
    """Metadata for a video segment split for inline upload."""
    path: str
    index: int
    start_ms: int
    end_ms: int


def split_into_segments(
    video_path: str,
    output_dir: str,
    segment_duration_sec: int = 15,
    overlap_sec: int = 5,
) -> list[SegmentInfo]:
    """Split video into overlapping segments for inline upload at custom FPS.

    Each segment is re-encoded to H.264 with CRF quality control to stay under
    20MB (the Gemini inline data limit), while preserving visual quality.

    Args:
        video_path: Path to the source video file.
        output_dir: Directory to write segment files into.
        segment_duration_sec: Duration of each segment in seconds.
        overlap_sec: Overlap between consecutive segments in seconds.

    Returns:
        List of SegmentInfo with paths and time offsets.
    """
    duration_ms = get_video_duration_ms(video_path)
    duration_sec = duration_ms / 1000.0
    step_sec = segment_duration_sec - overlap_sec
    segments: list[SegmentInfo] = []

    start = 0.0
    index = 0
    while start < duration_sec:
        end = min(start + segment_duration_sec, duration_sec)
        actual_duration = end - start

        # Skip very short trailing segments (< 1 second)
        if actual_duration < 1.0:
            break

        segment_path = os.path.join(output_dir, f"segment_{index:03d}.mp4")

        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{start:.3f}",
            "-i", video_path,
            "-t", f"{actual_duration:.3f}",
            "-c:v", "libx264",
            "-crf", "23",
            "-preset", "fast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            segment_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Segment split failed for segment {index}: {result.stderr}")

        # Verify file size is under 20MB (Gemini inline limit)
        file_size_mb = os.path.getsize(segment_path) / (1024 * 1024)
        if file_size_mb > 20:
            logger.warning(
                f"Segment {index} is {file_size_mb:.1f}MB (>20MB). "
                f"Re-encoding with lower quality..."
            )
            os.remove(segment_path)
            cmd[cmd.index("-crf") + 1] = "30"
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"Segment re-encode failed for segment {index}: {result.stderr}")

        start_ms = int(start * 1000)
        end_ms = int(end * 1000)
        segments.append(SegmentInfo(
            path=segment_path,
            index=index,
            start_ms=start_ms,
            end_ms=end_ms,
        ))

        logger.info(
            f"Segment {index}: {start_ms}ms-{end_ms}ms "
            f"({os.path.getsize(segment_path) / (1024*1024):.1f}MB)"
        )

        start += step_sec
        index += 1

    logger.info(f"Split video into {len(segments)} overlapping segments")
    return segments
