# HapticAI — The Copilot for Reality

Transform 2D video into 4DX-ready haptic experiences using **Gemini 3 Pro**.

## Quick Start

### Prerequisites
- Python 3.12+, Node.js 18+, ffmpeg installed
- A `GOOGLE_API_KEY` with access to Gemini 3 Pro

### 1. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Add your API key
echo "GOOGLE_API_KEY=your-key-here" > .env

uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** → upload a video (up to 3 minutes) → watch the 3D chair move in sync.

## Architecture

```
Video → [ffmpeg: Split into 15s overlapping segments]
      → [gemini-3-pro-preview Pass 1: Narrative Context @ 1 FPS]
      → [gemini-3-pro-preview Pass 2: Frame-Precise Haptics @ 24 FPS]
      → [librosa: Audio Micro-Timing]
      → Haptic Timeline + 3D Digital Twin
```

**Two-Pass Pipeline:**
1. **Pass 1 — Narrative Context** (`gemini-3-pro-preview`, 1 FPS via File API) — Scene segmentation + narrative summary with structured JSON output and `thinking_level="low"`
2. **Pass 2 — Frame-Precise Haptics** (`gemini-3-pro-preview`, 24 FPS via inline segments) — Generates motion & environment haptic events via function calling with `thinking_level="high"` and `media_resolution=HIGH`
3. **Post-Processing** (librosa) — Snaps events to audio transients at 44.1kHz, blends intensity with RMS energy

## Tech Stack

- **Backend:** Python, FastAPI, google-genai SDK, librosa, ffmpeg
- **Frontend:** React, TypeScript, React Three Fiber, @react-spring/three, Tailwind CSS, Vite
- **AI:** Gemini 3 Pro (Two-Pass: Thinking + Function Calling + Structured Output + High-FPS Video Understanding)

## Gemini 3 Capabilities Used

| Capability | Pass | Usage |
|---|---|---|
| Long Context | Pass 1 | Process up to 3 minutes of video in a single request |
| Structured Output | Pass 1 | Scene segmentation with guaranteed JSON schema |
| High-FPS Video Understanding | Pass 2 | 24 FPS inline upload — Pro is optimized for >1 FPS |
| Media Resolution Control | Pass 2 | `MEDIA_RESOLUTION_HIGH` (280 tokens/frame) for maximum visual detail |
| Thinking (high) | Pass 2 | Deep physics reasoning for force vector calculation |
| Function Calling | Pass 2 | `add_motion_event()` and `add_environment_effect()` tools |

## Haptic Event Types

| Effect | Motion | Example |
|---|---|---|
| **Impact** | Pitch/yaw/heave jolt | Car crash, punch, explosion |
| **Sway** | Sustained directional lean | Boat rocking, wind push |
| **Vibration** | Rapid oscillation | Engine rumble, earthquake |
| **Freefall** | Negative heave | Falling, diving, drop |
| **Acceleration** | Progressive pitch | Takeoff, chase, speed burst |

Environment effects: **wind**, **water spray**, **fog**, **strobe**, **scent** (forest/ocean/smoke/flowers)
