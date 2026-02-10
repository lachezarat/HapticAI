import { Canvas } from '@react-three/fiber';
import { Scene } from '../three/Scene';
import type { HapticState } from '../types/haptic';

interface Props {
  hapticState: HapticState;
}

const ENV_EFFECTS = [
  { key: 'wind' as const, label: 'W', color: '#06b6d4' },
  { key: 'water' as const, label: 'R', color: '#3b82f6' },
  { key: 'fog' as const, label: 'F', color: '#a1a1aa' },
  { key: 'strobe' as const, label: 'S', color: '#facc15' },
];

export function ChairSimulator({ hapticState }: Props) {
  const { pitch, yaw, heave, intensity } = hapticState;

  // Map -1..1 to pixel offset within the SVG viewBox
  const dotX = yaw * 38;
  const dotY = -pitch * 38; // inverted: positive pitch = forward = up on screen
  const dotScale = 1 + heave * 0.3;
  const ringSize = 42 + intensity * 16;

  return (
    <div className="relative w-full h-full rounded-xl overflow-hidden bg-[#0a0a0d]">
      <Canvas
        camera={{ position: [1.5, 1.2, 1.5], fov: 45 }}
        dpr={[1, 2]}
        gl={{ antialias: true, alpha: false }}
        onCreated={({ gl }) => {
          gl.setClearColor('#08080f');
        }}
      >
        <Scene hapticState={hapticState} />
      </Canvas>

      {/* Composite motion overlay (2D) */}
      <div className="absolute top-3 left-3 bg-zinc-950/55 border border-zinc-800/60 rounded-lg px-3 py-2 backdrop-blur-sm">
        <div className="flex items-center justify-between gap-3">
          <span className="text-[10px] font-medium text-zinc-500 uppercase tracking-wider">Composite</span>
          <span className="text-[10px] text-amber-300 font-mono font-semibold">{Math.round(intensity * 100)}%</span>
        </div>

        <div className="mt-2 flex items-center justify-center">
          <svg viewBox="-60 -60 120 120" className="w-[150px] h-[150px]">
            <circle cx="0" cy="0" r="55" fill="none" stroke="#27272a" strokeWidth="1" />
            <circle cx="0" cy="0" r="40" fill="none" stroke="#1c1c1f" strokeWidth="0.5" />

            <line x1="-55" y1="0" x2="55" y2="0" stroke="#1c1c1f" strokeWidth="0.5" />
            <line x1="0" y1="-55" x2="0" y2="55" stroke="#1c1c1f" strokeWidth="0.5" />

            <circle
              cx="0"
              cy="0"
              r={ringSize}
              fill="none"
              stroke="#d97706"
              strokeWidth={0.5 + intensity * 1.5}
              opacity={0.15 + intensity * 0.4}
            />

            <line
              x1="-45"
              y1={heave * -30}
              x2="45"
              y2={heave * -30}
              stroke="#d97706"
              strokeWidth="0.8"
              opacity="0.25"
            />

            <circle
              cx={dotX}
              cy={dotY}
              r={4 * dotScale}
              fill="#f59e0b"
              opacity={0.6 + intensity * 0.4}
            />
            <circle
              cx={dotX}
              cy={dotY}
              r={1.5 * dotScale}
              fill="#fbbf24"
            />

            <text x="0" y="-52" textAnchor="middle" fill="#52525b" fontSize="5" fontFamily="monospace">FWD</text>
            <text x="0" y="56" textAnchor="middle" fill="#52525b" fontSize="5" fontFamily="monospace">BACK</text>
            <text x="-52" y="2" textAnchor="middle" fill="#52525b" fontSize="5" fontFamily="monospace">L</text>
            <text x="52" y="2" textAnchor="middle" fill="#52525b" fontSize="5" fontFamily="monospace">R</text>
          </svg>
        </div>

        <div className="flex items-center justify-between gap-2 text-[10px] font-mono text-zinc-600 mt-1">
          <span>P:<span className="text-zinc-400">{pitch.toFixed(2)}</span></span>
          <span>Y:<span className="text-zinc-400">{yaw.toFixed(2)}</span></span>
          <span>H:<span className="text-zinc-400">{heave.toFixed(2)}</span></span>
        </div>

        <div className="flex items-center justify-end gap-1.5 mt-1.5">
          {ENV_EFFECTS.map(({ key, label, color }) => {
            const val = hapticState[key];
            return (
              <div
                key={key}
                className="flex items-center gap-0.5"
                style={{ opacity: val > 0.05 ? 0.5 + val * 0.5 : 0.2 }}
              >
                <div className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: color }} />
                <span className="text-[9px] text-zinc-500">{label}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Intensity indicator */}
      {hapticState.intensity > 0.05 && (
        <div className="absolute bottom-3 left-3 flex items-center gap-2">
          <div
            className="h-2 rounded-full transition-all duration-200"
            style={{
              width: `${Math.max(8, hapticState.intensity * 80)}px`,
              backgroundColor: hapticState.intensity > 0.7
                ? '#ef4444'
                : hapticState.intensity > 0.4
                  ? '#f59e0b'
                  : '#22c55e',
            }}
          />
          <span className="text-[10px] text-zinc-500">
            {Math.round(hapticState.intensity * 100)}%
          </span>
        </div>
      )}

      {/* Active effects badges */}
      <div className="absolute top-3 right-3 flex flex-col gap-1">
        {hapticState.wind > 0.1 && (
          <span className="text-[10px] bg-cyan-500/20 text-cyan-400 px-2 py-0.5 rounded-full">
            Wind {Math.round(hapticState.wind * 100)}%
          </span>
        )}
        {hapticState.water > 0.1 && (
          <span className="text-[10px] bg-blue-500/20 text-blue-400 px-2 py-0.5 rounded-full">
            Water {Math.round(hapticState.water * 100)}%
          </span>
        )}
        {hapticState.fog > 0.1 && (
          <span className="text-[10px] bg-gray-500/20 text-gray-400 px-2 py-0.5 rounded-full">
            Fog {Math.round(hapticState.fog * 100)}%
          </span>
        )}
        {hapticState.strobe > 0.1 && (
          <span className="text-[10px] bg-yellow-500/20 text-yellow-400 px-2 py-0.5 rounded-full">
            Strobe
          </span>
        )}
      </div>
    </div>
  );
}
