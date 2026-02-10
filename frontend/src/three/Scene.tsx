import { OrbitControls, Grid } from '@react-three/drei';
import type { HapticState } from '../types/haptic';
import { ChairModel } from './ChairModel';
import { EnvironmentEffects } from './EnvironmentEffects';

interface Props {
  hapticState: HapticState;
}

export function Scene({ hapticState }: Props) {
  return (
    <>
      {/* 3-point studio lighting */}
      <ambientLight intensity={0.3} color="#a0a0a0" />
      {/* Key light — warm, from front-right */}
      <directionalLight position={[3, 5, 2]} intensity={1.0} color="#fff5e6" castShadow />
      {/* Fill light — cool, from left */}
      <directionalLight position={[-2, 3, -1]} intensity={0.35} color="#b0c0d0" />
      {/* Rim/back light — subtle amber edge */}
      <pointLight position={[0, 2.5, -2]} intensity={0.5} color="#d97706" distance={5} />

      {/* Chair */}
      <ChairModel hapticState={hapticState} />

      {/* Environment effects */}
      <EnvironmentEffects hapticState={hapticState} />

      {/* Ground */}
      <Grid
        position={[0, -0.65, 0]}
        args={[10, 10]}
        cellSize={0.3}
        cellThickness={0.5}
        cellColor="#18181b"
        sectionSize={1.5}
        sectionThickness={1}
        sectionColor="#27272a"
        fadeDistance={6}
        fadeStrength={1.5}
        infiniteGrid
      />

      {/* Camera controls */}
      <OrbitControls
        enablePan={false}
        minDistance={1.2}
        maxDistance={4}
        minPolarAngle={0.3}
        maxPolarAngle={Math.PI / 2 - 0.1}
        target={[0, 0.2, 0]}
        autoRotate={false}
      />
    </>
  );
}
