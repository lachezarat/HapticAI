import { useState, useCallback, useEffect } from 'react';
import { VideoUploader } from './components/VideoUploader';
import { PipelineProgress } from './components/PipelineProgress';
import { VideoPlayer } from './components/VideoPlayer';
import { ChairSimulator } from './components/ChairSimulator';
import { HapticTimeline } from './components/HapticTimeline';
import { ExportButton } from './components/ExportButton';
import { RightDock } from './components/RightDock';
import { useVideoSync } from './hooks/useVideoSync';
import { useHapticPlayback } from './hooks/useHapticPlayback';
import { startPipeline, getTimeline, getVideoUrl, aiEditTimeline, updateTimeline } from './lib/api';
import type { HapticTimeline as HapticTimelineType } from './types/haptic';

type AppView = 'upload' | 'processing' | 'playback';

function App() {
  const [view, setView] = useState<AppView>('upload');
  const [jobId, setJobId] = useState<string>('');
  const [timeline, setTimeline] = useState<HapticTimelineType | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dockWidth, setDockWidth] = useState(() => {
    if (typeof window === 'undefined') return 380;
    const raw = window.localStorage.getItem('hapticai:dockWidth');
    const n = raw ? parseInt(raw, 10) : Number.NaN;
    if (!Number.isFinite(n)) return 380;
    return Math.max(320, Math.min(560, n));
  });

  const { videoRef, currentTimeMs, duration, seekTo, stepFrame, togglePlay, onPlay, onPause, onLoadedMetadata } = useVideoSync();
  const [selectedEventIdx, setSelectedEventIdx] = useState<number | null>(null);
  const hapticState = useHapticPlayback(timeline?.events ?? [], currentTimeMs);

  const handleUploaded = useCallback(async (id: string) => {
    setJobId(id);
    setView('processing');
    setError(null);
    try {
      await startPipeline(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start pipeline');
      setView('upload');
    }
  }, []);

  const handlePipelineComplete = useCallback(async () => {
    try {
      const tl = await getTimeline(jobId);
      setTimeline(tl);
      setView('playback');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load timeline');
    }
  }, [jobId]);

  const handlePipelineError = useCallback((err: string) => {
    setError(err);
  }, []);

  const handleReset = useCallback(() => {
    setView('upload');
    setJobId('');
    setTimeline(null);
    setError(null);
    setSelectedEventIdx(null);
  }, []);

  const handleHistorySelect = useCallback(async (id: string) => {
    setJobId(id);
    setError(null);
    try {
      const tl = await getTimeline(id);
      setTimeline(tl);
      setView('playback');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load timeline');
    }
  }, []);

  const handleEventSave = useCallback((index: number, updated: import('./types/haptic').HapticEvent) => {
    if (!timeline) return;
    const newEvents = [...timeline.events];
    newEvents[index] = updated;
    newEvents.sort((a, b) => a.timestamp_ms - b.timestamp_ms);
    const optimisticIdx = newEvents.findIndex((e) => e === updated);
    setTimeline({
      ...timeline,
      events: newEvents,
      metadata: { ...timeline.metadata, total_events: newEvents.length },
    });

    if (optimisticIdx >= 0) {
      setSelectedEventIdx(optimisticIdx);
    }

    void (async () => {
      try {
        const saved = await updateTimeline(jobId, newEvents);
        setTimeline(saved);
        const newIdx = saved.events.findIndex(
          (e) =>
            e.timestamp_ms === updated.timestamp_ms &&
            e.duration_ms === updated.duration_ms &&
            e.effect_type === updated.effect_type,
        );
        setSelectedEventIdx(newIdx >= 0 ? newIdx : null);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to save timeline');
      }
    })();
  }, [jobId, timeline]);

  const handleAiEdit = useCallback(async (prompt: string) => {
    const result = await aiEditTimeline(jobId, prompt);
    if (timeline) {
      setTimeline({
        ...timeline,
        events: result.events,
        metadata: { ...timeline.metadata, total_events: result.total_events },
      });
    }
    setSelectedEventIdx(null);
    return {
      summary: result.summary,
      eventsModified: result.events_modified,
      eventsAdded: result.events_added,
      eventsRemoved: result.events_removed,
      totalEvents: result.total_events,
    };
  }, [jobId, timeline]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    window.localStorage.setItem('hapticai:dockWidth', String(dockWidth));
  }, [dockWidth]);

  const selectPrevNextEvent = useCallback((dir: -1 | 1) => {
    const events = timeline?.events;
    if (!events || events.length === 0) return;

    let idx = -1;
    if (selectedEventIdx != null) {
      idx = Math.max(0, Math.min(events.length - 1, selectedEventIdx + dir));
    } else if (dir === 1) {
      idx = events.findIndex((e) => e.timestamp_ms > currentTimeMs);
    } else {
      for (let i = events.length - 1; i >= 0; i--) {
        if (events[i].timestamp_ms < currentTimeMs) {
          idx = i;
          break;
        }
      }
    }

    if (idx < 0) return;
    setSelectedEventIdx(idx);
    seekTo(events[idx].timestamp_ms);
  }, [currentTimeMs, seekTo, selectedEventIdx, timeline]);

  // Keyboard shortcuts for playback view
  useEffect(() => {
    if (view !== 'playback') return;
    const handler = (e: KeyboardEvent) => {
      // Don't capture if user is typing in an input
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      switch (e.key) {
        case 'ArrowLeft':
          e.preventDefault();
          stepFrame(-1);
          break;
        case 'ArrowRight':
          e.preventDefault();
          stepFrame(1);
          break;
        case '[':
          e.preventDefault();
          selectPrevNextEvent(-1);
          break;
        case ']':
          e.preventDefault();
          selectPrevNextEvent(1);
          break;
        case ' ':
          e.preventDefault();
          togglePlay();
          break;
        case 'Escape':
          setSelectedEventIdx(null);
          break;
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [view, stepFrame, togglePlay, selectPrevNextEvent]);

  return (
    <div className="h-screen w-screen bg-[#09090b] flex flex-col overflow-hidden">
      {/* Header */}
      <header className="flex items-center justify-between px-5 py-2 border-b border-zinc-800/60 shrink-0 bg-zinc-950/80">
        <button onClick={handleReset} className="flex items-center gap-1.5 hover:opacity-80 transition-opacity">
          <span className="text-zinc-200 font-semibold text-sm tracking-tight">HapticAI:</span>
          <span className="text-amber-400 font-semibold text-sm tracking-tight">4DX Video Creator</span>
        </button>
        <div className="flex items-center gap-3">
          {view === 'playback' && <ExportButton jobId={jobId} />}
          <span className="text-[11px] text-zinc-600">Powered by Gemini 3</span>
        </div>
      </header>

      {/* Main content */}
      <main className="flex-1 overflow-hidden">
        {view === 'upload' && (
          <div className="h-full">
            <VideoUploader onUploaded={handleUploaded} onHistorySelect={handleHistorySelect} />
          </div>
        )}

        {view === 'processing' && (
          <PipelineProgress
            jobId={jobId}
            onComplete={handlePipelineComplete}
            onError={handlePipelineError}
          />
        )}

        {view === 'playback' && timeline && (
          <div className="h-full flex">
            {/* LEFT: Video + Chair row + Timeline */}
            <div className="flex-1 flex flex-col min-w-0">
              {/* Video full-width 16:9 */}
              <div className="shrink-0 px-3 pt-3">
                <div className="w-full aspect-video max-h-[50vh] mx-auto">
                  <VideoPlayer
                    videoUrl={getVideoUrl(jobId)}
                    videoRef={videoRef}
                    onPlay={onPlay}
                    onPause={onPause}
                    onLoadedMetadata={onLoadedMetadata}
                  />
                </div>
              </div>

              {/* Motion Indicator + Chair */}
              <div className="flex-1 px-3 pt-2 min-h-0">
                <ChairSimulator hapticState={hapticState} />
              </div>

              {/* Keyboard hints */}
              <div className="shrink-0 flex items-center justify-center gap-4 text-[10px] text-zinc-600 py-1">
                <span>← → Frame step</span>
                <span>Space Play/Pause</span>
                <span>Click event to edit</span>
              </div>

              {/* Timeline */}
              <div className="shrink-0 px-3 pb-2">
                <HapticTimeline
                  events={timeline.events}
                  sceneSegments={timeline.metadata.scene_segments}
                  durationMs={timeline.metadata.video_duration_ms || duration}
                  currentTimeMs={currentTimeMs}
                  onSeek={seekTo}
                />
              </div>

              {/* Stats bar */}
              <div className="shrink-0 flex items-center justify-between px-4 py-2 border-t border-zinc-800/50 text-[10px] text-zinc-600">
                <span>{timeline.metadata.total_events} haptic events</span>
                <span>{timeline.metadata.scene_segments.length} scene segments</span>
                <span>Processed in {timeline.metadata.processing_time_sec}s</span>
                <span>{timeline.metadata.pro_model} @ {timeline.metadata.video_fps} FPS ({timeline.metadata.total_segments} segments)</span>
              </div>
            </div>

            {/* RIGHT: Pro dock — resizable */}
            <RightDock
              width={dockWidth}
              onWidthChange={setDockWidth}
              events={timeline.events}
              metadata={timeline.metadata}
              currentTimeMs={currentTimeMs}
              hapticState={hapticState}
              selectedEventIdx={selectedEventIdx}
              onSelectEvent={setSelectedEventIdx}
              onSaveEvent={handleEventSave}
              onAiEdit={handleAiEdit}
              onSeek={seekTo}
            />
          </div>
        )}

        {error && (
          <div className="fixed bottom-6 left-1/2 -translate-x-1/2 bg-red-500/10 text-red-400 text-sm px-4 py-2 rounded-lg border border-red-500/20">
            {error}
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
