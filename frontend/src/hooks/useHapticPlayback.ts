import { useMemo } from 'react';
import type { HapticEvent, HapticState } from '../types/haptic';
import { HAPTIC_REST } from '../types/haptic';

export function useHapticPlayback(
  events: HapticEvent[],
  currentTimeMs: number,
): HapticState {
  return useMemo(() => {
    if (!events.length) return HAPTIC_REST;

    // Find all active events at the current time
    const active = events.filter(
      (e) =>
        currentTimeMs >= e.timestamp_ms &&
        currentTimeMs <= e.timestamp_ms + e.duration_ms,
    );

    if (active.length === 0) return HAPTIC_REST;

    // Compute blended state from all active events
    let pitch = 0;
    let yaw = 0;
    let heave = 0;
    let vibration = 0;
    let wind = 0;
    let water = 0;
    let fog = 0;
    let strobe = 0;
    let intensity = 0;
    let scent: HapticState['scent'] = 'none';

    for (const event of active) {
      // Calculate progress within the event (0 to 1)
      const elapsed = currentTimeMs - event.timestamp_ms;
      const progress = Math.min(1, elapsed / event.duration_ms);

      // Apply envelope: attack (0-10%), sustain (10-70%), release (70-100%)
      let envelope = 1;
      if (progress < 0.1) {
        envelope = progress / 0.1; // Attack
      } else if (progress > 0.7) {
        envelope = 1 - (progress - 0.7) / 0.3; // Release
      }

      const weight = event.intensity * envelope;

      pitch += event.motion.pitch * weight;
      yaw += event.motion.yaw * weight;
      heave += event.motion.heave * weight;

      if (event.effect_type === 'vibration' || event.effect_type === 'impact') {
        vibration = Math.max(vibration, weight);
      }
      wind = Math.max(wind, event.environment.wind * envelope);
      water = Math.max(water, event.environment.water * envelope);
      fog = Math.max(fog, event.environment.fog * envelope);
      strobe = Math.max(strobe, event.environment.strobe * envelope);
      intensity = Math.max(intensity, event.intensity * envelope);

      if (event.environment.scent !== 'none') {
        scent = event.environment.scent;
      }
    }

    return {
      pitch: Math.max(-1, Math.min(1, pitch)),
      yaw: Math.max(-1, Math.min(1, yaw)),
      heave: Math.max(-1, Math.min(1, heave)),
      vibration: Math.min(1, vibration),
      wind: Math.min(1, wind),
      water: Math.min(1, water),
      fog: Math.min(1, fog),
      strobe: Math.min(1, strobe),
      scent,
      intensity: Math.min(1, intensity),
    };
  }, [events, currentTimeMs]);
}
