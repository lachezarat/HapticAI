import { useRef } from 'react';
import { useSpring, animated } from '@react-spring/three';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { HapticState } from '../types/haptic';

interface Props {
  hapticState: HapticState;
}

// 4DX Cinema Seat Materials
const SHELL = { color: '#141416', roughness: 0.65, metalness: 0.08 }; // Matte black shell
const LEATHER_BLACK = { color: '#0b0b0d', roughness: 0.85, metalness: 0.02 }; // Black leather
const LEATHER_RED = { color: '#b91c1c', roughness: 0.78, metalness: 0.03 }; // 4DX red upholstery
const METAL_DARK = { color: '#222228', roughness: 0.25, metalness: 0.9 };  // Industrial dark steel
const METAL_CHROME = { color: '#555560', roughness: 0.15, metalness: 0.95 }; // Chrome accents
const PISTON = { color: '#333338', roughness: 0.2, metalness: 0.85 };      // Hydraulic pistons
const ACCENT = { color: '#dc2626', roughness: 0.55, metalness: 0.15 }; // Red accent trim

function Piston({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      {/* Outer cylinder */}
      <mesh>
        <cylinderGeometry args={[0.035, 0.04, 0.35, 12]} />
        <meshStandardMaterial {...PISTON} />
      </mesh>
      {/* Inner rod */}
      <mesh position={[0, 0.12, 0]}>
        <cylinderGeometry args={[0.018, 0.018, 0.2, 8]} />
        <meshStandardMaterial {...METAL_CHROME} />
      </mesh>
      {/* Top mount */}
      <mesh position={[0, 0.22, 0]}>
        <cylinderGeometry args={[0.04, 0.03, 0.04, 12]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>
      {/* Bottom mount */}
      <mesh position={[0, -0.18, 0]}>
        <cylinderGeometry args={[0.03, 0.045, 0.03, 12]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>
    </group>
  );
}

function SeatBolster({ side }: { side: 'left' | 'right' }) {
  const x = side === 'left' ? -0.25 : 0.25;
  return (
    <group position={[x, 0.08, 0.02]}>
      {/* Bolster body — rounded shape */}
      <mesh>
        <capsuleGeometry args={[0.04, 0.32, 4, 8]} />
        <meshStandardMaterial {...LEATHER_RED} />
      </mesh>
    </group>
  );
}

function BackBolster({ side }: { side: 'left' | 'right' }) {
  const x = side === 'left' ? -0.23 : 0.23;
  return (
    <group position={[x, 0.38, -0.2]} rotation={[0.1, 0, 0]}>
      <mesh>
        <capsuleGeometry args={[0.045, 0.4, 4, 8]} />
        <meshStandardMaterial {...LEATHER_RED} />
      </mesh>
    </group>
  );
}

function HeadrestWing({ side }: { side: 'left' | 'right' }) {
  const x = side === 'left' ? -0.14 : 0.14;
  return (
    <mesh position={[x, 0.78, -0.16]} rotation={[0, side === 'left' ? 0.3 : -0.3, 0]}>
      <boxGeometry args={[0.06, 0.12, 0.1]} />
      <meshStandardMaterial {...SHELL} />
    </mesh>
  );
}

export function ChairModel({ hapticState }: Props) {
  const groupRef = useRef<THREE.Group>(null);
  const vibrationRef = useRef<THREE.Group>(null);

  const { rotation, position } = useSpring({
    rotation: [
      hapticState.pitch * 0.25,
      0,
      hapticState.yaw * 0.2,
    ],
    position: [
      0,
      hapticState.heave * 0.15,
      0,
    ],
    config: { mass: 1.2, tension: 170, friction: 22 },
  });

  const vibrationIntensity = hapticState.vibration > 0.3 ? hapticState.vibration * 0.008 : 0;

  useFrame((state) => {
    if (!vibrationRef.current) return;
    if (vibrationIntensity <= 0) {
      vibrationRef.current.position.set(0, 0, 0);
      return;
    }

    const t = state.clock.elapsedTime;
    vibrationRef.current.position.set(
      Math.sin(t * 42) * vibrationIntensity,
      Math.sin(t * 57) * vibrationIntensity,
      Math.sin(t * 73) * vibrationIntensity,
    );
  });

  return (
    <group>
      {/* === STATIC BASE (doesn't move with seat) === */}
      {/* Ground platform — industrial base plate */}
      <mesh position={[0, -0.72, 0]}>
        <cylinderGeometry args={[0.48, 0.52, 0.04, 6]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>
      {/* Platform rim accent */}
      <mesh position={[0, -0.69, 0]}>
        <cylinderGeometry args={[0.49, 0.49, 0.005, 32]} />
        <meshStandardMaterial {...ACCENT} />
      </mesh>

      {/* 3 Hydraulic pistons — triangular arrangement */}
      <Piston position={[0, -0.52, -0.2]} />
      <Piston position={[-0.18, -0.52, 0.12]} />
      <Piston position={[0.18, -0.52, 0.12]} />

      {/* Cross-bracing between pistons */}
      <mesh position={[0, -0.62, -0.02]} rotation={[0, 0, 0]}>
        <boxGeometry args={[0.42, 0.02, 0.02]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>
      <mesh position={[0, -0.62, -0.02]} rotation={[0, Math.PI / 3, 0]}>
        <boxGeometry args={[0.42, 0.02, 0.02]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>
      <mesh position={[0, -0.62, -0.02]} rotation={[0, -Math.PI / 3, 0]}>
        <boxGeometry args={[0.42, 0.02, 0.02]} />
        <meshStandardMaterial {...METAL_DARK} />
      </mesh>

      {/* === MOVING SEAT (spring-animated) === */}
      <animated.group
        ref={groupRef}
        rotation={rotation as unknown as [number, number, number]}
        position={position as unknown as [number, number, number]}
      >
        <group ref={vibrationRef}>
          {/* Motion platform — connects to pistons */}
          <mesh position={[0, -0.28, 0]}>
            <boxGeometry args={[0.56, 0.03, 0.52]} />
            <meshStandardMaterial {...METAL_DARK} />
          </mesh>
          {/* Platform edge accent */}
          <mesh position={[0, -0.265, 0.26]}>
            <boxGeometry args={[0.56, 0.005, 0.005]} />
            <meshStandardMaterial {...ACCENT} />
          </mesh>

          {/* Seat frame / base pan */}
          <mesh position={[0, -0.22, 0.02]}>
            <boxGeometry args={[0.54, 0.04, 0.5]} />
            <meshStandardMaterial {...SHELL} />
          </mesh>

          {/* Seat cushion — main */}
          <mesh position={[0, -0.14, 0.04]}>
            <boxGeometry args={[0.46, 0.12, 0.44]} />
            <meshStandardMaterial {...LEATHER_BLACK} />
          </mesh>
          {/* Seat cushion top pad */}
          <mesh position={[0, -0.07, 0.04]}>
            <boxGeometry args={[0.42, 0.02, 0.40]} />
            <meshStandardMaterial color="#151515" roughness={0.85} metalness={0.02} />
          </mesh>

          {/* Seat side bolsters */}
          <SeatBolster side="left" />
          <SeatBolster side="right" />

          {/* Backrest shell */}
          <mesh position={[0, 0.32, -0.24]}>
            <boxGeometry args={[0.52, 0.72, 0.06]} />
            <meshStandardMaterial {...SHELL} />
          </mesh>
          {/* Backrest cushion */}
          <mesh position={[0, 0.32, -0.2]}>
            <boxGeometry args={[0.42, 0.6, 0.05]} />
            <meshStandardMaterial {...LEATHER_BLACK} />
          </mesh>
          {/* Backrest accent stripe */}
          <mesh position={[0, 0.32, -0.17]}>
            <boxGeometry args={[0.02, 0.5, 0.005]} />
            <meshStandardMaterial {...ACCENT} />
          </mesh>

          {/* Back bolsters */}
          <BackBolster side="left" />
          <BackBolster side="right" />

          {/* Headrest */}
          <mesh position={[0, 0.76, -0.22]}>
            <boxGeometry args={[0.28, 0.14, 0.08]} />
            <meshStandardMaterial {...SHELL} />
          </mesh>
          {/* Headrest cushion */}
          <mesh position={[0, 0.76, -0.17]}>
            <boxGeometry args={[0.24, 0.11, 0.04]} />
            <meshStandardMaterial {...LEATHER_BLACK} />
          </mesh>
          {/* Headrest wings */}
          <HeadrestWing side="left" />
          <HeadrestWing side="right" />

          {/* Left armrest */}
          <group position={[-0.32, 0, 0.04]}>
            {/* Support bracket */}
            <mesh position={[0, -0.05, -0.05]}>
              <boxGeometry args={[0.04, 0.24, 0.04]} />
              <meshStandardMaterial {...METAL_DARK} />
            </mesh>
            {/* Armrest pad */}
            <mesh position={[0, 0.1, 0.06]}>
              <boxGeometry args={[0.08, 0.035, 0.34]} />
              <meshStandardMaterial {...SHELL} />
            </mesh>
            {/* Armrest cushion top */}
            <mesh position={[0, 0.12, 0.06]}>
              <boxGeometry args={[0.07, 0.015, 0.30]} />
              <meshStandardMaterial {...LEATHER_BLACK} />
            </mesh>
          </group>

          {/* Right armrest */}
          <group position={[0.32, 0, 0.04]}>
            <mesh position={[0, -0.05, -0.05]}>
              <boxGeometry args={[0.04, 0.24, 0.04]} />
              <meshStandardMaterial {...METAL_DARK} />
            </mesh>
            <mesh position={[0, 0.1, 0.06]}>
              <boxGeometry args={[0.08, 0.035, 0.34]} />
              <meshStandardMaterial {...SHELL} />
            </mesh>
            <mesh position={[0, 0.12, 0.06]}>
              <boxGeometry args={[0.07, 0.015, 0.30]} />
              <meshStandardMaterial {...LEATHER_BLACK} />
            </mesh>
          </group>

          {/* Under-seat mechanism housing */}
          <mesh position={[0, -0.2, -0.08]}>
            <boxGeometry args={[0.3, 0.06, 0.2]} />
            <meshStandardMaterial {...METAL_DARK} />
          </mesh>
        </group>
      </animated.group>
    </group>
  );
}
