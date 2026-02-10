import { useState, useCallback, useRef, useEffect } from 'react';
import { Upload, Film, Loader2, Clock, Play } from 'lucide-react';
import { getJobHistory } from '../lib/api';
import type { JobSummary } from '../types/haptic';

interface Props {
  onUploaded: (jobId: string) => void;
  onHistorySelect: (jobId: string) => void;
}

function formatDuration(ms: number): string {
  const sec = Math.round(ms / 1000);
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function VideoUploader({ onUploaded, onHistorySelect }: Props) {
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [history, setHistory] = useState<JobSummary[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getJobHistory().then(setHistory).catch(() => {});
  }, []);

  const handleFile = useCallback(
    async (file: File) => {
      setError(null);
      const ext = file.name.split('.').pop()?.toLowerCase();
      if (!['mp4', 'webm', 'mov', 'avi', 'mkv'].includes(ext || '')) {
        setError('Unsupported format. Use MP4, WebM, or MOV.');
        return;
      }
      if (file.size > 100 * 1024 * 1024) {
        setError('File too large. Max 100MB.');
        return;
      }

      setUploading(true);
      setProgress(0);

      try {
        const form = new FormData();
        form.append('file', file);

        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/upload');

        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) {
            setProgress(Math.round((e.loaded / e.total) * 100));
          }
        };

        const result = await new Promise<{ job_id: string }>((resolve, reject) => {
          xhr.onload = () => {
            if (xhr.status >= 200 && xhr.status < 300) {
              resolve(JSON.parse(xhr.responseText));
            } else {
              try {
                const err = JSON.parse(xhr.responseText);
                reject(new Error(err.detail || 'Upload failed'));
              } catch {
                reject(new Error('Upload failed'));
              }
            }
          };
          xhr.onerror = () => reject(new Error('Network error'));
          xhr.send(form);
        });

        onUploaded(result.job_id);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Upload failed');
      } finally {
        setUploading(false);
      }
    },
    [onUploaded],
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile],
  );

  return (
    <div className="flex flex-col items-center justify-center h-full gap-8 px-4">
      <div className="text-center space-y-3">
        <h1 className="text-4xl font-bold text-white tracking-tight">
          Haptic<span className="text-amber-400">AI</span>
        </h1>
        <p className="text-sm text-zinc-500 max-w-sm">
          Transform video into 4DX haptic experiences with Gemini 3
        </p>
      </div>

      <div
        className={`
          relative w-full max-w-lg aspect-video rounded-xl border-2 border-dashed
          transition-all duration-300 cursor-pointer
          flex flex-col items-center justify-center gap-4
          ${dragging
            ? 'border-amber-500/60 bg-amber-500/5 scale-[1.01]'
            : 'border-zinc-700 bg-zinc-900/60 hover:border-zinc-600 hover:bg-zinc-900/80'
          }
          ${uploading ? 'pointer-events-none opacity-70' : ''}
        `}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
          }}
        />

        {uploading ? (
          <>
            <Loader2 className="w-10 h-10 text-amber-400 animate-spin" />
            <div className="text-center">
              <p className="text-sm text-zinc-300">Uploading video...</p>
              <div className="w-48 h-1.5 bg-zinc-800 rounded-full mt-3 overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-300"
                  style={{ width: `${progress}%`, background: 'linear-gradient(90deg, #d97706, #f59e0b)' }}
                />
              </div>
              <p className="text-xs text-zinc-500 mt-1 font-mono">{progress}%</p>
            </div>
          </>
        ) : (
          <>
            <div className="w-14 h-14 rounded-lg bg-zinc-800/80 border border-zinc-700/50 flex items-center justify-center">
              {dragging ? (
                <Film className="w-7 h-7 text-amber-400" />
              ) : (
                <Upload className="w-7 h-7 text-zinc-500" />
              )}
            </div>
            <div className="text-center">
              <p className="text-sm text-zinc-300">
                Drop a video clip here or <span className="text-amber-400 hover:text-amber-300 underline underline-offset-2">browse</span>
              </p>
              <p className="text-xs text-zinc-600 mt-1">
                MP4, WebM, MOV — max 100MB, up to 3 minutes
              </p>
            </div>
          </>
        )}
      </div>

      {error && (
        <p className="text-red-400 text-sm bg-red-500/10 border border-red-500/20 px-4 py-2 rounded-lg">{error}</p>
      )}

      <div className="flex gap-5 text-[11px] text-zinc-600">
        <span className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-amber-500" /> Pass 1: Narrative @ 1 FPS
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-amber-400" /> Pass 2: Haptics @ 24 FPS
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-zinc-500" /> librosa Audio Sync
        </span>
      </div>

      {history.length > 0 && (
        <div className="w-full max-w-lg space-y-3">
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <Clock className="w-3.5 h-3.5" />
            <span>Previously Processed</span>
          </div>
          <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
            {history.map((job) => (
              <button
                key={job.job_id}
                onClick={() => onHistorySelect(job.job_id)}
                className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-zinc-900/60 border border-zinc-800 hover:border-zinc-600 hover:bg-zinc-800/60 transition-all group text-left"
              >
                <div className="w-8 h-8 rounded bg-zinc-800 border border-zinc-700/50 flex items-center justify-center shrink-0 group-hover:border-amber-500/40">
                  <Play className="w-3.5 h-3.5 text-zinc-500 group-hover:text-amber-400" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-zinc-300 truncate">{job.video_filename}</p>
                  <p className="text-[11px] text-zinc-600">
                    {formatDuration(job.video_duration_ms)} &middot; {job.event_count} events &middot; {formatDate(job.created_at)}
                  </p>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
