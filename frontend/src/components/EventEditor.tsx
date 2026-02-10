import { useState, useEffect } from 'react';
import type { HapticEvent, EffectType, ScentType } from '../types/haptic';

interface Props {
  event: HapticEvent;
  index: number;
  onSave: (index: number, updated: HapticEvent) => void;
  onClose: () => void;
}

const EFFECT_TYPES: EffectType[] = ['impact', 'sway', 'vibration', 'freefall', 'acceleration'];
const SCENT_TYPES: ScentType[] = ['none', 'forest', 'ocean', 'smoke', 'flowers'];

function Slider({ label, value, min, max, step, onChange, unit }: {
  label: string; value: number; min: number; max: number; step: number;
  onChange: (v: number) => void; unit?: string;
}) {
  return (
    <label className="flex flex-col gap-1">
      <div className="flex justify-between text-[11px]">
        <span className="text-zinc-400">{label}</span>
        <span className="text-white font-mono">{value.toFixed(step < 1 ? 2 : 0)}{unit || ''}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="w-full h-1.5 rounded-full appearance-none bg-zinc-700 accent-amber-500 cursor-pointer"
      />
    </label>
  );
}

export function EventEditor({ event, index, onSave, onClose }: Props) {
  const [draft, setDraft] = useState<HapticEvent>(() => structuredClone(event));

  useEffect(() => {
    setDraft(structuredClone(event));
  }, [event]);

  const update = (patch: Partial<HapticEvent>) => setDraft((d) => ({ ...d, ...patch }));
  const updateMotion = (patch: Partial<HapticEvent['motion']>) =>
    setDraft((d) => ({ ...d, motion: { ...d.motion, ...patch } }));
  const updateEnv = (patch: Partial<HapticEvent['environment']>) =>
    setDraft((d) => ({ ...d, environment: { ...d.environment, ...patch } }));

  return (
    <div className="bg-zinc-900/95 border border-zinc-700 rounded-xl p-4 flex flex-col gap-3 text-sm max-h-full overflow-y-auto scrollbar-thin">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-white font-semibold text-sm">Edit Event #{index + 1}</h3>
        <button
          onClick={onClose}
          className="text-zinc-500 hover:text-white text-lg leading-none"
        >
          ✕
        </button>
      </div>

      {/* Reasoning (read-only) */}
      {draft.reasoning && (
        <p className="text-[10px] text-amber-400 italic bg-amber-500/5 rounded px-2 py-1">
          "{draft.reasoning}"
        </p>
      )}

      {/* Effect type */}
      <div className="flex flex-col gap-1">
        <span className="text-[11px] text-zinc-400">Effect Type</span>
        <div className="flex gap-1.5 flex-wrap">
          {EFFECT_TYPES.map((t) => (
            <button
              key={t}
              onClick={() => update({ effect_type: t })}
              className={`px-2.5 py-1 rounded text-[11px] font-medium transition-colors ${
                draft.effect_type === t
                  ? 'bg-amber-600 text-white'
                  : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {/* Timing */}
      <div className="grid grid-cols-2 gap-3">
        <label className="flex flex-col gap-1">
          <span className="text-[11px] text-zinc-400">Timestamp (ms)</span>
          <input
            type="number"
            value={draft.timestamp_ms}
            min={0}
            onChange={(e) => update({ timestamp_ms: Math.max(0, parseInt(e.target.value) || 0) })}
            className="bg-zinc-800 border border-zinc-700 rounded px-2 py-1 text-white text-xs font-mono w-full"
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-[11px] text-zinc-400">Duration (ms)</span>
          <input
            type="number"
            value={draft.duration_ms}
            min={50}
            max={5000}
            onChange={(e) => update({ duration_ms: Math.max(50, Math.min(5000, parseInt(e.target.value) || 50)) })}
            className="bg-zinc-800 border border-zinc-700 rounded px-2 py-1 text-white text-xs font-mono w-full"
          />
        </label>
      </div>

      {/* Intensity */}
      <Slider label="Intensity" value={draft.intensity} min={0} max={1} step={0.01} onChange={(v) => update({ intensity: v })} />

      {/* Motion vectors */}
      <div className="border-t border-zinc-800 pt-2">
        <span className="text-[11px] text-zinc-500 uppercase tracking-wider font-medium">Motion</span>
        <div className="mt-2 flex flex-col gap-2">
          <Slider label="Pitch (fwd/back)" value={draft.motion.pitch} min={-1} max={1} step={0.01} onChange={(v) => updateMotion({ pitch: v })} />
          <Slider label="Yaw (left/right)" value={draft.motion.yaw} min={-1} max={1} step={0.01} onChange={(v) => updateMotion({ yaw: v })} />
          <Slider label="Heave (up/down)" value={draft.motion.heave} min={-1} max={1} step={0.01} onChange={(v) => updateMotion({ heave: v })} />
        </div>
      </div>

      {/* Environment effects */}
      <div className="border-t border-zinc-800 pt-2">
        <span className="text-[11px] text-zinc-500 uppercase tracking-wider font-medium">Environment</span>
        <div className="mt-2 flex flex-col gap-2">
          <Slider label="Wind" value={draft.environment.wind} min={0} max={1} step={0.01} onChange={(v) => updateEnv({ wind: v })} />
          <Slider label="Water" value={draft.environment.water} min={0} max={1} step={0.01} onChange={(v) => updateEnv({ water: v })} />
          <Slider label="Fog" value={draft.environment.fog} min={0} max={1} step={0.01} onChange={(v) => updateEnv({ fog: v })} />
          <Slider label="Strobe" value={draft.environment.strobe} min={0} max={1} step={0.01} onChange={(v) => updateEnv({ strobe: v })} />
          <div className="flex flex-col gap-1">
            <span className="text-[11px] text-zinc-400">Scent</span>
            <div className="flex gap-1.5 flex-wrap">
              {SCENT_TYPES.map((s) => (
                <button
                  key={s}
                  onClick={() => updateEnv({ scent: s })}
                  className={`px-2 py-0.5 rounded text-[10px] font-medium transition-colors ${
                    draft.environment.scent === s
                      ? 'bg-amber-600 text-white'
                      : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Save / Cancel */}
      <div className="flex gap-2 pt-1">
        <button
          onClick={() => onSave(index, draft)}
          className="flex-1 bg-amber-600 hover:bg-amber-500 text-white text-xs font-medium py-2 rounded-lg transition-colors"
        >
          Save Changes
        </button>
        <button
          onClick={onClose}
          className="px-4 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs py-2 rounded-lg transition-colors"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
