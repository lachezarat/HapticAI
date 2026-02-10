import type { UploadResponse, HapticTimeline, PipelineStatus, AiEditResponse, HapticEvent, JobSummary } from '../types/haptic';

const BASE = '/api';

export async function uploadVideo(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${BASE}/upload`, { method: 'POST', body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}

export async function startPipeline(jobId: string): Promise<void> {
  const res = await fetch(`${BASE}/pipeline/${jobId}/start`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Failed to start pipeline');
  }
}

export async function getPipelineStatus(jobId: string): Promise<PipelineStatus> {
  const res = await fetch(`${BASE}/pipeline/${jobId}/status`);
  if (!res.ok) throw new Error('Failed to get status');
  return res.json();
}

export function subscribePipeline(
  jobId: string,
  onStatus: (status: PipelineStatus) => void,
  onError?: (err: Error) => void,
): () => void {
  let cancelled = false;
  let es: EventSource | null = null;
  let retries = 0;
  const MAX_RETRIES = 8;

  function connect() {
    if (cancelled) return;
    es = new EventSource(`${BASE}/pipeline/${jobId}/stream`);

    es.addEventListener('status', (e) => {
      retries = 0; // reset on successful message
      try {
        const data = JSON.parse(e.data);
        onStatus(data);
      } catch (err) {
        onError?.(err as Error);
      }
    });

    es.onerror = () => {
      es?.close();
      es = null;
      if (cancelled) return;
      retries++;
      if (retries > MAX_RETRIES) {
        onError?.(new Error('SSE connection lost after retries'));
        return;
      }
      // Reconnect with exponential backoff: 500ms, 1s, 2s, 4s...
      const delay = Math.min(500 * Math.pow(2, retries - 1), 8000);
      setTimeout(connect, delay);
    };
  }

  connect();

  return () => {
    cancelled = true;
    es?.close();
    es = null;
  };
}

export async function getTimeline(jobId: string): Promise<HapticTimeline> {
  const res = await fetch(`${BASE}/haptic/${jobId}/timeline`);
  if (!res.ok) throw new Error('Failed to get timeline');
  return res.json();
}

export async function updateTimeline(jobId: string, events: HapticEvent[]): Promise<HapticTimeline> {
  const res = await fetch(`${BASE}/haptic/${jobId}/timeline`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ events }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Failed to update timeline');
  }
  return res.json();
}

export function getVideoUrl(jobId: string): string {
  return `${BASE}/video/${jobId}`;
}

export function getExportUrl(jobId: string): string {
  return `${BASE}/haptic/${jobId}/export`;
}

export async function getJobHistory(): Promise<JobSummary[]> {
  const res = await fetch(`${BASE}/jobs`);
  if (!res.ok) return [];
  return res.json();
}

export async function aiEditTimeline(
  jobId: string,
  prompt: string,
): Promise<AiEditResponse> {
  const res = await fetch(`${BASE}/pipeline/${jobId}/ai-edit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'AI edit failed');
  }
  return res.json();
}
