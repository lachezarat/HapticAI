import { useState } from 'react';
import type { HapticEvent, EffectType, SceneSegment } from '../types/haptic';
import { formatTime } from '../lib/utils';

interface Props {
  events: HapticEvent[];
  sceneSegments?: SceneSegment[];
  durationMs: number;
  currentTimeMs: number;
  onSeek: (ms: number) => void;
  selectedIndex?: number | null;
  onSelectEvent?: (index: number | null) => void;
}

const EFFECT_COLORS: Record<EffectType, string> = {
  impact: '#ef4444',
  acceleration: '#f97316',
  vibration: '#eab308',
  sway: '#a855f7',
  freefall: '#3b82f6',
};

const SCENE_COLORS: Record<SceneSegment['scene_type'], string> = {
  action: '#f97316',
  dialogue: '#a855f7',
  ambient: '#3b82f6',
  transition: '#64748b',
};

export function HapticTimeline({
  events,
  sceneSegments = [],
  durationMs,
  currentTimeMs,
  onSeek,
}: Props) {
  const [hoveredEvent, setHoveredEvent] = useState<HapticEvent | null>(null);
  const [tooltipPos, setTooltipPos] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState<1 | 2 | 4>(1);

  if (durationMs <= 0) return null;

  const handleBarClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const fraction = (e.clientX - rect.left) / rect.width;
    onSeek(Math.round(fraction * durationMs));
  };

  const playheadPct = (currentTimeMs / durationMs) * 100;

  return (
    <div className="w-full px-1">
      <div className="flex items-center justify-between text-[10px] text-zinc-500 mb-1 px-0.5">
        <span>{formatTime(currentTimeMs)}</span>
        <div className="flex items-center gap-2">
          <span className="text-zinc-600">{events.length} events</span>
          <div className="flex items-center gap-1">
            {([1, 2, 4] as const).map((z) => (
              <button
                key={z}
                onClick={() => setZoom(z)}
                className={`px-1.5 py-0.5 rounded text-[9px] font-mono transition-colors ${
                  zoom === z
                    ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/25'
                    : 'bg-zinc-900/50 text-zinc-600 hover:text-zinc-300'
                }`}
              >
                {z}x
              </button>
            ))}
          </div>
        </div>
        <span>{formatTime(durationMs)}</span>
      </div>

      <div className="overflow-x-auto">
        <div
          className="relative h-10 bg-zinc-800/80 rounded-lg cursor-pointer group my-1.5"
          onClick={handleBarClick}
          style={{ width: `${zoom * 100}%`, minWidth: '100%' }}
        >
          {/* Clip container for event markers only */}
          <div className="absolute inset-0 overflow-hidden rounded-lg">
          {sceneSegments.map((seg, idx) => {
            const left = (seg.start_ms / durationMs) * 100;
            const width = Math.max(0, ((seg.end_ms - seg.start_ms) / durationMs) * 100);
            const color = SCENE_COLORS[seg.scene_type];
            return (
              <div
                key={idx}
                className="absolute top-0 h-full border-r border-zinc-700/30"
                style={{ left: `${left}%`, width: `${width}%`, backgroundColor: color, opacity: 0.07 }}
              />
            );
          })}

          {events.map((event, idx) => {
            const left = (event.timestamp_ms / durationMs) * 100;
            const width = Math.max(0.3, (event.duration_ms / durationMs) * 100);
            const hasEnv = event.environment.wind > 0 || event.environment.water > 0 ||
                           event.environment.fog > 0 || event.environment.strobe > 0;
            const motionColor = EFFECT_COLORS[event.effect_type];
            const baseOpacity = 0.5 + event.intensity * 0.5;

            return (
              <div
                key={idx}
                className="absolute top-0 h-full"
                style={{
                  left: `${left}%`,
                  width: `${width}%`,
                  minWidth: '3px',
                  opacity: baseOpacity,
                }}
                onMouseEnter={(e) => {
                  setHoveredEvent(event);
                  setTooltipPos({ x: e.clientX, y: e.clientY });
                }}
                onMouseLeave={() => setHoveredEvent(null)}
                onMouseMove={(e) => setTooltipPos({ x: e.clientX, y: e.clientY })}
              >
                <div
                  className="absolute bottom-0 w-full"
                  style={{
                    height: hasEnv ? '65%' : '100%',
                    backgroundColor: motionColor,
                  }}
                />
                {hasEnv && (
                  <div
                    className="absolute top-0 w-full"
                    style={{
                      height: '35%',
                      backgroundColor: '#06b6d4',
                    }}
                  />
                )}
              </div>
            );
          })}

            <div className="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none">
              <div className="absolute top-0 h-full w-px bg-white/20" />
            </div>
          </div>
          {/* End clip container */}

          {/* Playhead with arrows — outside clip container so arrows are visible */}
          <div
            className="absolute z-30 pointer-events-none"
            style={{ left: `${playheadPct}%`, top: '-6px', bottom: '-6px' }}
          >
            {/* Top arrow */}
            <svg className="absolute top-0 -translate-x-1/2" width="10" height="6" viewBox="0 0 10 6">
              <path d="M0 0 L5 6 L10 0 Z" fill="#fff" />
            </svg>
            {/* Line */}
            <div className="absolute top-[6px] bottom-[6px] -translate-x-1/2 w-[2px] bg-white shadow-[0_0_8px_rgba(255,255,255,0.7)]" />
            {/* Bottom arrow */}
            <svg className="absolute bottom-0 -translate-x-1/2" width="10" height="6" viewBox="0 0 10 6">
              <path d="M0 6 L5 0 L10 6 Z" fill="#fff" />
            </svg>
          </div>
        </div>
      </div>

      {/* Effect type legend */}
      <div className="flex gap-3 mt-2 px-0.5 flex-wrap">
        {Object.entries(EFFECT_COLORS).map(([type, color]) => (
          <span key={type} className="flex items-center gap-1 text-[10px] text-zinc-500">
            <span className="w-2 h-2 rounded-sm" style={{ backgroundColor: color }} />
            {type}
          </span>
        ))}
        <span className="flex items-center gap-1 text-[10px] text-zinc-500">
          <span className="w-2 h-2 rounded-sm bg-cyan-500" />
          environment
        </span>
      </div>

      {/* Tooltip */}
      {hoveredEvent && (
        <div
          className="fixed z-50 bg-zinc-900 border border-zinc-700 rounded-lg px-3 py-2 shadow-xl pointer-events-none max-w-xs"
          style={{
            left: `${tooltipPos.x + 12}px`,
            top: `${tooltipPos.y - 80}px`,
          }}
        >
          <p className="text-xs font-medium text-white capitalize">
            {hoveredEvent.effect_type} @ {formatTime(hoveredEvent.timestamp_ms)}
          </p>
          <p className="text-[10px] text-zinc-400 mt-1">
            Duration: {hoveredEvent.duration_ms}ms | Intensity: {Math.round(hoveredEvent.intensity * 100)}%
          </p>
          <div className="text-[10px] text-zinc-500 mt-1">
            P:{hoveredEvent.motion.pitch.toFixed(2)} Y:{hoveredEvent.motion.yaw.toFixed(2)} H:{hoveredEvent.motion.heave.toFixed(2)}
          </div>
          {(hoveredEvent.environment.wind > 0 || hoveredEvent.environment.water > 0 ||
            hoveredEvent.environment.fog > 0 || hoveredEvent.environment.strobe > 0) && (
            <div className="flex gap-2 text-[10px] mt-1">
              {hoveredEvent.environment.wind > 0 && <span className="text-cyan-400">Wind {Math.round(hoveredEvent.environment.wind * 100)}%</span>}
              {hoveredEvent.environment.water > 0 && <span className="text-blue-400">Water {Math.round(hoveredEvent.environment.water * 100)}%</span>}
              {hoveredEvent.environment.fog > 0 && <span className="text-zinc-400">Fog {Math.round(hoveredEvent.environment.fog * 100)}%</span>}
              {hoveredEvent.environment.strobe > 0 && <span className="text-yellow-400">Strobe {Math.round(hoveredEvent.environment.strobe * 100)}%</span>}
            </div>
          )}
          {hoveredEvent.reasoning && (
            <p className="text-[10px] text-amber-400 mt-1 italic truncate max-w-[200px]">
              "{hoveredEvent.reasoning}"
            </p>
          )}
        </div>
      )}
    </div>
  );
}
