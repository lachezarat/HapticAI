import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ListChecks, SlidersHorizontal, Layers, ChevronLeft, ChevronRight, ChevronDown } from 'lucide-react';
import type { EffectType, HapticEvent, HapticState, SceneSegment, TimelineMetadata } from '../types/haptic';
import { EventEditor } from './EventEditor';
import { formatTime } from '../lib/utils';

type DockTab = 'inspector' | 'events' | 'scenes';

const TAB_DEFS: {
  key: DockTab;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { key: 'inspector', label: 'Inspector', icon: SlidersHorizontal },
  { key: 'events', label: 'Events', icon: ListChecks },
  { key: 'scenes', label: 'Scenes', icon: Layers },
];

const EFFECT_TYPES: EffectType[] = ['impact', 'sway', 'vibration', 'freefall', 'acceleration'];

const SCENE_COLORS: Record<SceneSegment['scene_type'], string> = {
  action: '#f97316',
  dialogue: '#a855f7',
  ambient: '#3b82f6',
  transition: '#64748b',
};

function clamp(n: number, min: number, max: number) {
  return Math.max(min, Math.min(max, n));
}

function ValueBar({ label, value, max = 1, color = '#f59e0b' }: {
  label: string; value: number; max?: number; color?: string;
}) {
  const pct = Math.min(100, Math.abs(value) / max * 100);
  const isNeg = value < 0;
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-zinc-500 w-10 text-right shrink-0">{label}</span>
      <div className="flex-1 h-1.5 bg-zinc-800 rounded-full overflow-hidden relative">
        {max > 1 && <div className="absolute left-1/2 top-0 w-px h-full bg-zinc-700" />}
        {value !== 0 && (
          isNeg ? (
            <div
              className="absolute top-0 h-full rounded-full transition-all duration-150"
              style={{ right: '50%', width: `${pct / 2}%`, backgroundColor: color }}
            />
          ) : (
            <div
              className="absolute top-0 h-full rounded-full transition-all duration-150"
              style={{ left: max === 1 ? '0%' : '50%', width: max === 1 ? `${pct}%` : `${pct / 2}%`, backgroundColor: color }}
            />
          )
        )}
      </div>
      <span className="text-[10px] text-zinc-500 font-mono w-10 shrink-0 text-right">{value.toFixed(2)}</span>
    </div>
  );
}

export interface AiEditResult {
  summary: string;
  eventsModified: number;
  eventsAdded: number;
  eventsRemoved: number;
  totalEvents: number;
}

interface Props {
  width: number;
  onWidthChange: (w: number) => void;
  events: HapticEvent[];
  metadata: TimelineMetadata;
  currentTimeMs: number;
  hapticState: HapticState;
  selectedEventIdx: number | null;
  onSelectEvent: (idx: number | null) => void;
  onSaveEvent: (index: number, updated: HapticEvent) => void;
  onAiEdit: (prompt: string) => Promise<AiEditResult>;
  onSeek: (ms: number) => void;
}

export function RightDock({
  width,
  onWidthChange,
  events,
  metadata,
  currentTimeMs,
  hapticState,
  selectedEventIdx,
  onSelectEvent,
  onSaveEvent,
  onAiEdit,
  onSeek,
}: Props) {
  const [tab, setTab] = useState<DockTab>('inspector');
  const [resizing, setResizing] = useState(false);
  const resizeStartX = useRef(0);
  const resizeStartW = useRef(width);

  const [query, setQuery] = useState('');
  const [effectFilter, setEffectFilter] = useState<EffectType | 'all'>('all');

  const [prompt, setPrompt] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiResult, setAiResult] = useState<AiEditResult | { error: string } | null>(null);
  const [expandedScenes, setExpandedScenes] = useState<Set<number>>(new Set());
  const sceneCardRefs = useRef<Map<number, HTMLDivElement>>(new Map());

  const activeEvents = useMemo(() =>
    events
      .map((e, idx) => ({ event: e, idx }))
      .filter(({ event }) => currentTimeMs >= event.timestamp_ms && currentTimeMs <= event.timestamp_ms + event.duration_ms),
    [events, currentTimeMs],
  );

  const currentScene = useMemo(() =>
    metadata.scene_segments.findIndex((s) => currentTimeMs >= s.start_ms && currentTimeMs < s.end_ms),
    [metadata.scene_segments, currentTimeMs],
  );

  const eventsPerScene = useMemo(() => {
    return metadata.scene_segments.map((seg) =>
      events
        .map((e, idx) => ({ event: e, idx }))
        .filter(({ event }) => event.timestamp_ms >= seg.start_ms && event.timestamp_ms < seg.end_ms)
    );
  }, [events, metadata.scene_segments]);

  useEffect(() => {
    if (currentScene < 0 || tab !== 'scenes') return;
    const el = sceneCardRefs.current.get(currentScene);
    if (el) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [currentScene, tab]);

  const selectedEvent = selectedEventIdx != null ? events[selectedEventIdx] : null;
  const frameMs = useMemo(() => 1000 / (metadata.video_fps || 24), [metadata.video_fps]);
  const snapToFrame = useCallback((ms: number) => Math.ceil(ms / frameMs) * frameMs, [frameMs]);

  const filteredEvents = useMemo(() => {
    const q = query.trim().toLowerCase();
    return events
      .map((event, idx) => ({ event, idx }))
      .filter(({ event }) => (effectFilter === 'all' ? true : event.effect_type === effectFilter))
      .filter(({ event }) => {
        if (!q) return true;
        return (
          event.effect_type.toLowerCase().includes(q) ||
          event.reasoning?.toLowerCase().includes(q)
        );
      });
  }, [events, query, effectFilter]);

  const selectAndSeek = useCallback((idx: number) => {
    const ev = events[idx];
    if (!ev) return;
    onSelectEvent(idx);
    onSeek(snapToFrame(ev.timestamp_ms));
    setTab('inspector');
  }, [events, onSelectEvent, onSeek, snapToFrame]);

  const selectPrevNext = useCallback((dir: -1 | 1) => {
    if (!events.length) return;
    if (selectedEventIdx != null) {
      const next = clamp(selectedEventIdx + dir, 0, events.length - 1);
      selectAndSeek(next);
      return;
    }

    const idx = dir === 1
      ? events.findIndex((e) => e.timestamp_ms > currentTimeMs)
      : (() => {
        for (let i = events.length - 1; i >= 0; i--) {
          if (events[i].timestamp_ms < currentTimeMs) return i;
        }
        return -1;
      })();

    if (idx >= 0) selectAndSeek(idx);
  }, [currentTimeMs, events, selectAndSeek, selectedEventIdx]);

  const startResize = useCallback((e: React.MouseEvent) => {
    setResizing(true);
    resizeStartX.current = e.clientX;
    resizeStartW.current = width;
    e.preventDefault();
  }, [width]);

  useEffect(() => {
    if (!resizing) return;

    const onMove = (e: MouseEvent) => {
      const delta = resizeStartX.current - e.clientX;
      onWidthChange(clamp(resizeStartW.current + delta, 320, 560));
    };

    const onUp = () => setResizing(false);

    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, [onWidthChange, resizing]);

  const handleAiEdit = useCallback(async () => {
    if (!prompt.trim() || aiLoading) return;
    setAiLoading(true);
    setAiResult(null);
    try {
      const result = await onAiEdit(prompt.trim());
      setAiResult(result);
      setPrompt('');
    } catch (err) {
      setAiResult({ error: err instanceof Error ? err.message : 'AI edit failed' });
    } finally {
      setAiLoading(false);
    }
  }, [aiLoading, onAiEdit, prompt]);

  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleAiEdit();
    }
  }, [handleAiEdit]);

  return (
    <div className="relative shrink-0 h-full p-3 pl-0" style={{ width }}>
      <div
        className="absolute left-0 top-0 h-full w-1.5 cursor-col-resize hover:bg-zinc-700/40"
        onMouseDown={startResize}
      />

      <div className="h-full pl-3">
        <div className="h-full flex flex-col bg-zinc-900/80 border border-zinc-800/60 rounded-xl overflow-hidden">
          <div className="shrink-0 bg-zinc-950/60 border-b border-zinc-800/60 px-3 py-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-white font-mono font-semibold">{formatTime(currentTimeMs)}</span>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => selectPrevNext(-1)}
                  className="p-1.5 rounded-md bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
                  title="Previous event"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  onClick={() => selectPrevNext(1)}
                  className="p-1.5 rounded-md bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
                  title="Next event"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="flex gap-1 mt-2">
              {TAB_DEFS.map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`flex-1 flex items-center justify-center gap-2 px-2 py-1.5 rounded-md text-[11px] font-medium transition-colors ${
                    tab === key
                      ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/25'
                      : 'bg-zinc-900/60 text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800/60'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="truncate">{label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {tab === 'inspector' && (
              <div className="h-full flex flex-col">
                <div className="flex-1 min-h-0 overflow-y-auto scrollbar-thin p-3">
                  <div className="flex flex-col gap-3">
                    <div className="bg-zinc-950/40 border border-zinc-800/60 rounded-lg p-3">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-[11px] text-zinc-400 font-semibold">Blended Output</span>
                        <span className="text-[11px] text-amber-300 font-mono font-semibold">{Math.round(hapticState.intensity * 100)}%</span>
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <ValueBar label="Pitch" value={hapticState.pitch} max={2} />
                        <ValueBar label="Yaw" value={hapticState.yaw} max={2} />
                        <ValueBar label="Heave" value={hapticState.heave} max={2} />
                        <ValueBar label="Wind" value={hapticState.wind} color="#06b6d4" />
                        <ValueBar label="Water" value={hapticState.water} color="#3b82f6" />
                        <ValueBar label="Fog" value={hapticState.fog} color="#a1a1aa" />
                        <ValueBar label="Strobe" value={hapticState.strobe} color="#facc15" />
                      </div>
                    </div>

                    <div className="bg-zinc-950/40 border border-zinc-800/60 rounded-lg p-3">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] text-zinc-400 font-semibold">Active Events</span>
                        <span className="text-[11px] text-zinc-600 font-mono">{activeEvents.length}</span>
                      </div>
                      {activeEvents.length === 0 ? (
                        <div className="text-[11px] text-zinc-600 mt-2">No effects at playhead</div>
                      ) : (
                        <div className="mt-2 flex flex-col gap-1">
                          {activeEvents.map(({ event, idx }) => (
                            <button
                              key={idx}
                              onClick={() => onSelectEvent(selectedEventIdx === idx ? null : idx)}
                              className={`flex items-center justify-between px-2 py-1.5 rounded-md transition-colors ${
                                selectedEventIdx === idx
                                  ? 'bg-amber-500/10 ring-1 ring-amber-500/25'
                                  : 'bg-zinc-900/60 hover:bg-zinc-800/70'
                              }`}
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <span className="text-[11px] text-white font-medium capitalize truncate">{event.effect_type}</span>
                                <span className="text-[10px] text-zinc-600 font-mono shrink-0">{formatTime(event.timestamp_ms)}</span>
                              </div>
                              <span className="text-[11px] text-amber-300 font-mono font-semibold shrink-0">{Math.round(event.intensity * 100)}%</span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    {selectedEvent && (
                      <div className="bg-zinc-950/40 border border-amber-500/20 rounded-lg p-3">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-[11px] text-amber-300 font-semibold">Edit Event #{selectedEventIdx! + 1}</span>
                          <button
                            onClick={() => onSelectEvent(null)}
                            className="text-[10px] text-zinc-500 hover:text-zinc-300 transition-colors"
                          >
                            Close
                          </button>
                        </div>
                        <EventEditor
                          event={selectedEvent}
                          index={selectedEventIdx!}
                          onSave={onSaveEvent}
                          onClose={() => onSelectEvent(null)}
                        />
                      </div>
                    )}

                    {currentScene >= 0 && metadata.scene_segments[currentScene] && (
                      <div className="bg-zinc-950/40 border border-zinc-800/60 rounded-lg p-3">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] text-zinc-400 font-semibold">Scene</span>
                          <span
                            className="text-[11px] font-semibold capitalize"
                            style={{ color: SCENE_COLORS[metadata.scene_segments[currentScene].scene_type] }}
                          >
                            {metadata.scene_segments[currentScene].scene_type}
                          </span>
                        </div>
                        <div className="text-[10px] text-zinc-600 mt-1 font-mono">
                          {formatTime(metadata.scene_segments[currentScene].start_ms)} → {formatTime(metadata.scene_segments[currentScene].end_ms)}
                        </div>
                        <div className="text-[11px] text-zinc-500 mt-2 leading-relaxed">
                          {metadata.scene_segments[currentScene].description}
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                <div className="shrink-0 border-t border-zinc-800/60 bg-zinc-950/40 p-3">
                  <div className="bg-zinc-950/40 border border-zinc-800/60 rounded-lg p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] text-amber-300 font-semibold">AI edit</span>
                      <span className="text-[11px] text-zinc-600 font-mono">Gemini 3 Flash</span>
                    </div>

                    <div className="relative mt-2">
                      <textarea
                        value={prompt}
                        onChange={(e) => setPrompt(e.target.value)}
                        onKeyDown={handleKeyDown}
                        placeholder="Describe changes to haptic events…"
                        disabled={aiLoading}
                        rows={3}
                        className="w-full bg-zinc-900/70 border border-zinc-800/60 rounded-lg px-3 py-2 pr-12 text-white text-[12px] leading-relaxed placeholder:text-zinc-600 focus:border-amber-500/50 focus:outline-none focus:ring-1 focus:ring-amber-500/20 disabled:opacity-40 resize-none"
                      />
                      <button
                        onClick={handleAiEdit}
                        disabled={!prompt.trim() || aiLoading}
                        className="absolute right-2 bottom-2 px-3 py-1.5 bg-amber-600 hover:bg-amber-500 disabled:bg-zinc-700 disabled:text-zinc-600 text-white text-[11px] font-semibold rounded-md transition-colors"
                      >
                        {aiLoading ? '…' : 'Run'}
                      </button>
                    </div>

                    {aiResult && (
                      'error' in aiResult ? (
                        <div className="mt-2 text-[11px] px-3 py-2 rounded-lg bg-red-500/10 text-red-400 border border-red-500/20">
                          {aiResult.error}
                        </div>
                      ) : (
                        <div className="mt-2 text-[11px] px-3 py-2 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                          <div className="font-semibold">{aiResult.summary}</div>
                          <div className="text-[10px] text-emerald-300/80 font-mono mt-1">
                            Modified {aiResult.eventsModified} · Added {aiResult.eventsAdded} · Removed {aiResult.eventsRemoved} · Total {aiResult.totalEvents}
                          </div>
                        </div>
                      )
                    )}

                  </div>
                </div>
              </div>
            )}

            {tab === 'events' && (
              <div className="h-full flex flex-col">
                <div className="shrink-0 p-3 border-b border-zinc-800/60 bg-zinc-950/40 space-y-2">
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search by type or reasoning…"
                    className="w-full bg-zinc-900/70 border border-zinc-800/60 rounded-lg px-3 py-2 text-[12px] text-white placeholder:text-zinc-600 focus:outline-none focus:ring-1 focus:ring-amber-500/30 focus:border-amber-500/40"
                  />
                  <div className="flex gap-1 mt-2 flex-wrap">
                    <button
                      onClick={() => setEffectFilter('all')}
                      className={`px-2 py-1 rounded-md text-[11px] font-medium transition-colors ${
                        effectFilter === 'all'
                          ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/25'
                          : 'bg-zinc-900/60 text-zinc-500 hover:text-zinc-300'
                      }`}
                    >
                      All
                    </button>
                    {EFFECT_TYPES.map((t) => (
                      <button
                        key={t}
                        onClick={() => setEffectFilter(t)}
                        className={`px-2 py-1 rounded-md text-[11px] font-medium capitalize transition-colors ${
                          effectFilter === t
                            ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/25'
                            : 'bg-zinc-900/60 text-zinc-500 hover:text-zinc-300'
                        }`}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex-1 min-h-0 overflow-y-auto scrollbar-thin p-2 space-y-1">
                  {filteredEvents.length === 0 ? (
                    <div className="text-[12px] text-zinc-600 p-3">No events match.</div>
                  ) : (
                    filteredEvents.map(({ event, idx }) => {
                      const isActive = currentTimeMs >= event.timestamp_ms && currentTimeMs <= event.timestamp_ms + event.duration_ms;
                      const hasEnv = event.environment.wind > 0 || event.environment.water > 0 || event.environment.fog > 0 || event.environment.strobe > 0;
                      return (
                        <button
                          key={idx}
                          onClick={() => selectAndSeek(idx)}
                          className={`w-full text-left rounded-lg px-3 py-2 border transition-colors ${
                            isActive
                              ? 'bg-amber-500/10 border-amber-500/30'
                              : 'bg-zinc-900/60 border-zinc-800/60 hover:bg-zinc-800/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-2 min-w-0">
                                <span className="text-[12px] text-white font-semibold capitalize truncate">{event.effect_type}</span>
                                {hasEnv && <span className="text-[10px] text-cyan-400 bg-cyan-500/10 px-1.5 py-0.5 rounded">ENV</span>}
                                <span className="text-[11px] text-zinc-600 font-mono shrink-0">#{idx + 1}</span>
                              </div>
                              <div className="text-[11px] text-zinc-600 font-mono">
                                {formatTime(event.timestamp_ms)} · {event.duration_ms}ms
                              </div>
                            </div>
                            <div className="text-right shrink-0">
                              <div className="text-[12px] text-amber-300 font-mono font-semibold">{Math.round(event.intensity * 100)}%</div>
                              <div className="text-[10px] text-zinc-600 font-mono">P {event.motion.pitch.toFixed(2)} · Y {event.motion.yaw.toFixed(2)} · H {event.motion.heave.toFixed(2)}</div>
                            </div>
                          </div>
                          {event.reasoning && (
                            <div className="text-[11px] text-zinc-500 mt-1 line-clamp-2">{event.reasoning}</div>
                          )}
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            )}

            {tab === 'scenes' && (
              <div className="h-full overflow-y-auto scrollbar-thin p-3 space-y-2">
                {metadata.scene_segments.length === 0 ? (
                  <div className="text-[12px] text-zinc-600">No scene segments.</div>
                ) : (
                  metadata.scene_segments.map((seg, idx) => {
                    const sceneEvents = eventsPerScene[idx] || [];
                    const isExpanded = expandedScenes.has(idx);
                    const toggleExpand = (e: React.MouseEvent) => {
                      e.stopPropagation();
                      setExpandedScenes((prev) => {
                        const next = new Set(prev);
                        if (next.has(idx)) next.delete(idx); else next.add(idx);
                        return next;
                      });
                    };
                    return (
                      <div
                        key={idx}
                        ref={(el) => { if (el) sceneCardRefs.current.set(idx, el); else sceneCardRefs.current.delete(idx); }}
                        className={`rounded-lg border transition-colors ${
                          idx === currentScene
                            ? 'bg-amber-500/10 border-amber-500/30'
                            : 'bg-zinc-900/60 border-zinc-800/60'
                        }`}
                      >
                        <button
                          onClick={() => onSeek(seg.start_ms)}
                          className="w-full text-left px-3 py-2 hover:bg-zinc-800/40 rounded-t-lg transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="text-[11px] text-zinc-600 font-mono">Scene {idx + 1}</span>
                                <span className="text-[12px] font-semibold capitalize" style={{ color: SCENE_COLORS[seg.scene_type] }}>{seg.scene_type}</span>
                                <span className="text-[11px] text-zinc-600 font-mono">{Math.round(seg.intensity * 100)}%</span>
                              </div>
                              <div className="text-[11px] text-zinc-600 font-mono">
                                {formatTime(seg.start_ms)} → {formatTime(seg.end_ms)}
                              </div>
                            </div>
                          </div>
                          <div className="text-[11px] text-zinc-500 mt-1 line-clamp-2">{seg.description}</div>
                        </button>

                        {sceneEvents.length > 0 && (
                          <div className="border-t border-zinc-800/40">
                            <button
                              onClick={toggleExpand}
                              className="w-full flex items-center justify-between px-3 py-1.5 text-[10px] text-zinc-500 hover:text-zinc-300 transition-colors"
                            >
                              <span className="font-medium">{sceneEvents.length} event{sceneEvents.length !== 1 ? 's' : ''}</span>
                              <ChevronDown className={`w-3 h-3 transition-transform ${isExpanded ? 'rotate-180' : ''}`} />
                            </button>
                            {isExpanded && (
                              <div className="px-2 pb-2 space-y-0.5">
                                {sceneEvents.map(({ event, idx: evIdx }) => {
                                  const hasEnv = event.environment.wind > 0 || event.environment.water > 0 || event.environment.fog > 0 || event.environment.strobe > 0;
                                  const isActive = currentTimeMs >= event.timestamp_ms && currentTimeMs <= event.timestamp_ms + event.duration_ms;
                                  return (
                                    <button
                                      key={evIdx}
                                      onClick={() => onSeek(snapToFrame(event.timestamp_ms))}
                                      className={`w-full flex items-center justify-between px-2 py-1 rounded-md text-left transition-colors ${
                                        isActive
                                          ? 'bg-amber-500/10 ring-1 ring-amber-500/25'
                                          : 'bg-zinc-900/60 hover:bg-zinc-800/70'
                                      }`}
                                    >
                                      <div className="flex items-center gap-1.5 min-w-0">
                                        <span className="text-[10px] text-white font-medium capitalize truncate">{event.effect_type}</span>
                                        {hasEnv && <span className="text-[8px] text-cyan-400 bg-cyan-500/10 px-1 rounded">ENV</span>}
                                        <span className="text-[9px] text-zinc-600 font-mono shrink-0">{formatTime(event.timestamp_ms)}</span>
                                      </div>
                                      <span className="text-[10px] text-amber-300 font-mono font-semibold shrink-0">{Math.round(event.intensity * 100)}%</span>
                                    </button>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}

          </div>
        </div>
      </div>
    </div>
  );
}
