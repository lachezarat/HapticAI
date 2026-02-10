import { useEffect, useState, useRef, useCallback } from 'react';
import { Scissors, Brain, Zap, Music, CheckCircle2, Loader2, AlertCircle, Clock, Activity } from 'lucide-react';
import type { PipelineStatus, PipelineStage, LogEntry } from '../types/haptic';
import { subscribePipeline } from '../lib/api';

interface Props {
  jobId: string;
  onComplete: () => void;
  onError: (error: string) => void;
}

const STAGES: {
  key: PipelineStage;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { key: 'splitting_video', label: 'Split Video', shortLabel: 'Split', icon: Scissors },
  { key: 'analyzing_narrative', label: 'Pass 1 — Narrative', shortLabel: 'Pass 1', icon: Brain },
  { key: 'generating_haptics', label: 'Pass 2 — Haptics', shortLabel: 'Pass 2', icon: Zap },
  { key: 'aligning_audio', label: 'Audio Sync', shortLabel: 'Audio', icon: Music },
  { key: 'complete', label: 'Complete', shortLabel: 'Done', icon: CheckCircle2 },
];

function getStageIndex(stage: PipelineStage): number {
  if (stage === 'uploading' || stage === 'extracting_audio') return -1;
  return STAGES.findIndex((s) => s.key === stage);
}

function formatElapsed(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return m > 0 ? `${m}m ${s}s` : `${s}s`;
}

function formatLogTime(timestamp: number, startTime: number): string {
  const delta = Math.max(0, timestamp - startTime);
  const s = Math.floor(delta);
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
}

const LOG_LEVEL_STYLES: Record<string, { dot: string; text: string }> = {
  info: { dot: 'bg-zinc-500', text: 'text-zinc-400' },
  success: { dot: 'bg-emerald-500', text: 'text-emerald-400' },
  warning: { dot: 'bg-amber-500', text: 'text-amber-400' },
  error: { dot: 'bg-red-500', text: 'text-red-400' },
};

export function PipelineProgress({ jobId, onComplete, onError }: Props) {
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [startTime] = useState(() => Date.now() / 1000);
  const unsubRef = useRef<(() => void) | null>(null);
  const logEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    unsubRef.current = subscribePipeline(
      jobId,
      (s) => {
        setStatus(s);
        if (s.stage === 'complete') onComplete();
        if (s.stage === 'error') onError(s.error || 'Unknown error');
      },
      (err) => onError(err.message),
    );
    return () => unsubRef.current?.();
  }, [jobId, onComplete, onError]);

  // Elapsed timer
  useEffect(() => {
    const interval = setInterval(() => {
      setElapsed(Date.now() / 1000 - startTime);
    }, 1000);
    return () => clearInterval(interval);
  }, [startTime]);

  // Auto-scroll log
  const scrollToBottom = useCallback(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [status?.log_entries?.length, scrollToBottom]);

  const currentIdx = status ? getStageIndex(status.stage) : -1;
  const progress = status?.progress ?? 0;
  const logs = status?.log_entries ?? [];

  return (
    <div className="flex flex-col h-full p-4 gap-4 max-w-4xl mx-auto w-full">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-white tracking-tight">Generating Haptic Timeline</h2>
          <p className="text-xs text-zinc-500 mt-0.5">
            {status?.message || 'Initializing pipeline...'}
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-zinc-500 font-mono bg-zinc-900 px-3 py-1.5 rounded-lg border border-zinc-800">
          <Clock className="w-3.5 h-3.5 text-amber-500" />
          {formatElapsed(elapsed)}
        </div>
      </div>

      {/* Progress bar */}
      <div>
        <div className="h-1.5 bg-zinc-800 rounded-full overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-700 ease-out"
            style={{
              width: `${Math.round(progress * 100)}%`,
              background: 'linear-gradient(90deg, #d97706, #f59e0b)',
            }}
          />
        </div>
        <p className="text-right text-[10px] text-zinc-600 mt-1 font-mono">
          {Math.round(progress * 100)}%
        </p>
      </div>

      {/* Horizontal stage stepper */}
      <div className="flex items-center gap-1 bg-zinc-900/80 rounded-lg p-2 border border-zinc-800/50">
        {STAGES.map((stage, idx) => {
          const isActive = idx === currentIdx;
          const isDone = idx < currentIdx || status?.stage === 'complete';
          const isPending = idx > currentIdx;
          const Icon = stage.icon;

          return (
            <div key={stage.key} className="flex items-center flex-1 min-w-0">
              <div
                className={`
                  flex items-center gap-2 px-3 py-2 rounded-md w-full transition-all duration-300
                  ${isActive ? 'bg-amber-500/10 border border-amber-500/30' : ''}
                  ${isDone ? 'bg-zinc-800/50' : ''}
                  ${isPending ? 'opacity-30' : ''}
                `}
              >
                <div className="shrink-0">
                  {isDone ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : isActive ? (
                    <Loader2 className="w-4 h-4 text-amber-400 animate-spin" />
                  ) : (
                    <Icon className="w-4 h-4 text-zinc-600" />
                  )}
                </div>
                <span className={`text-[11px] font-medium truncate ${
                  isDone ? 'text-emerald-400' : isActive ? 'text-amber-400' : 'text-zinc-600'
                }`}>
                  {stage.shortLabel}
                </span>
              </div>
              {idx < STAGES.length - 1 && (
                <div className={`w-4 h-px shrink-0 mx-0.5 ${
                  isDone ? 'bg-emerald-500/40' : 'bg-zinc-800'
                }`} />
              )}
            </div>
          );
        })}
      </div>

      {/* Activity log */}
      <div className="flex-1 min-h-0 flex flex-col bg-zinc-900/60 rounded-lg border border-zinc-800/50 overflow-hidden">
        <div className="flex items-center justify-between px-3 py-2 border-b border-zinc-800/50">
          <div className="flex items-center gap-2">
            <Activity className="w-3.5 h-3.5 text-zinc-500" />
            <span className="text-[11px] font-medium text-zinc-400 uppercase tracking-wider">Activity Log</span>
          </div>
          <span className="text-[10px] text-zinc-600 font-mono">{logs.length} entries</span>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-0.5 scrollbar-thin">
          {logs.length === 0 && (
            <div className="flex items-center justify-center h-full text-zinc-600 text-xs">
              Waiting for pipeline events...
            </div>
          )}
          {logs.map((log: LogEntry, idx: number) => {
            const styles = LOG_LEVEL_STYLES[log.level] || LOG_LEVEL_STYLES.info;
            return (
              <div
                key={idx}
                className="flex items-start gap-2 px-2 py-1 rounded hover:bg-zinc-800/30 transition-colors"
              >
                <span className="text-[10px] text-zinc-600 font-mono shrink-0 w-10 mt-0.5">
                  {formatLogTime(log.timestamp, startTime)}
                </span>
                <div className={`w-1.5 h-1.5 rounded-full mt-1.5 shrink-0 ${styles.dot}`} />
                <span className={`text-xs leading-relaxed ${styles.text}`}>
                  {log.message}
                </span>
              </div>
            );
          })}
          <div ref={logEndRef} />
        </div>
      </div>

      {/* Error banner */}
      {status?.stage === 'error' && (
        <div className="flex items-center gap-2 text-red-400 bg-red-500/10 px-4 py-3 rounded-lg border border-red-500/20">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <p className="text-sm">{status.error}</p>
        </div>
      )}
    </div>
  );
}
