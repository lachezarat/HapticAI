import { useRef, useMemo } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { HapticState } from '../types/haptic';

interface Props {
  hapticState: HapticState;
}

function prand(seed: number): number {
  const x = Math.sin(seed) * 10000;
  return x - Math.floor(x);
}

// Wind particles
function WindEffect({ intensity }: { intensity: number }) {
  const count = 60;
  const meshRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const velocities = useMemo(
    () => Array.from({ length: count }, (_, i) => 0.5 + prand(i * 17.1) * 1.5),
    [],
  );

  const positionsRef = useRef(
    Array.from({ length: count }, (_, i) => ({
      x: (prand(i * 12.3) - 0.5) * 3,
      y: (prand(i * 45.6) - 0.5) * 2 + 0.3,
      z: (prand(i * 78.9) - 0.5) * 2,
    })),
  );

  useFrame((_, delta) => {
    if (!meshRef.current || intensity <= 0.01) return;
    const positions = positionsRef.current;
    for (let i = 0; i < count; i++) {
      positions[i].x += velocities[i] * intensity * delta * 3;
      if (positions[i].x > 1.8) positions[i].x = -1.8;

      dummy.position.set(positions[i].x, positions[i].y, positions[i].z);
      dummy.scale.set(0.15 * intensity, 0.002, 0.002);
      dummy.updateMatrix();
      meshRef.current.setMatrixAt(i, dummy.matrix);
    }
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  if (intensity <= 0.01) return null;

  return (
    <instancedMesh ref={meshRef} args={[undefined, undefined, count]}>
      <boxGeometry args={[1, 1, 1]} />
      <meshBasicMaterial color="#88ccff" transparent opacity={intensity * 0.4} />
    </instancedMesh>
  );
}

// Water droplet particles
function WaterEffect({ intensity }: { intensity: number }) {
  const count = 40;
  const meshRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const dropsRef = useRef(
    Array.from({ length: count }, (_, i) => ({
      x: (prand(i * 11.7) - 0.5) * 1.5,
      y: 1.5 + prand(i * 23.4) * 1,
      z: (prand(i * 35.1) - 0.5) * 1.5,
      speed: 1 + prand(i * 46.8) * 2,
      resetY: 1.5 + prand(i * 58.5) * 0.5,
    })),
  );

  useFrame((_, delta) => {
    if (!meshRef.current || intensity <= 0.01) return;
    const drops = dropsRef.current;
    for (let i = 0; i < count; i++) {
      drops[i].y -= drops[i].speed * intensity * delta * 3;
      if (drops[i].y < -0.8) {
        drops[i].y = drops[i].resetY;
      }

      dummy.position.set(drops[i].x, drops[i].y, drops[i].z);
      dummy.scale.set(0.008, 0.04, 0.008);
      dummy.updateMatrix();
      meshRef.current.setMatrixAt(i, dummy.matrix);
    }
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  if (intensity <= 0.01) return null;

  return (
    <instancedMesh ref={meshRef} args={[undefined, undefined, count]}>
      <sphereGeometry args={[1, 6, 6]} />
      <meshBasicMaterial color="#4488ff" transparent opacity={intensity * 0.6} />
    </instancedMesh>
  );
}

// Fog effect
function FogEffect({ intensity }: { intensity: number }) {
  const meshRef = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    if (!meshRef.current || intensity <= 0.01) return;
    meshRef.current.position.y = 0.2 + Math.sin(state.clock.elapsedTime * 0.3) * 0.1;
    (meshRef.current.material as THREE.MeshBasicMaterial).opacity = intensity * 0.3;
  });

  if (intensity <= 0.01) return null;

  return (
    <mesh ref={meshRef} position={[0, 0.2, 0.5]}>
      <sphereGeometry args={[1.5, 16, 16]} />
      <meshBasicMaterial color="#889999" transparent opacity={intensity * 0.3} side={THREE.DoubleSide} />
    </mesh>
  );
}

// Strobe / flash effect
function StrobeEffect({ intensity }: { intensity: number }) {
  const lightRef = useRef<THREE.PointLight>(null);

  useFrame((state) => {
    if (!lightRef.current || intensity <= 0.01) return;
    const t = state.clock.elapsedTime;
    const pulse = Math.sin(t * 28) > 0.65 ? 1 : 0.25;
    lightRef.current.intensity = intensity * 8 * pulse;
  });

  if (intensity <= 0.01) return null;

  return <pointLight ref={lightRef} position={[0, 2, 1]} color="#ffffff" intensity={0} distance={5} />;
}

export function EnvironmentEffects({ hapticState }: Props) {
  return (
    <group>
      <WindEffect intensity={hapticState.wind} />
      <WaterEffect intensity={hapticState.water} />
      <FogEffect intensity={hapticState.fog} />
      <StrobeEffect intensity={hapticState.strobe} />
    </group>
  );
}
