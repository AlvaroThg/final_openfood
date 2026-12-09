"use client";

// Escena 3D liviana de la portada: una "fruta" low-poly en el centro y cinco gemas (A → E) que
// giran a su alrededor. Solo geometrías simples de three.js (sin modelos descargados), menos de
// 2.000 triángulos. Sigue al puntero con suavidad y se queda quieta si se pide reducir movimiento.
import { Canvas, useFrame } from "@react-three/fiber";
import { Component, useMemo, useRef } from "react";
import type { ReactNode } from "react";
import type { Group, Mesh } from "three";

const COLORES = ["#1a7f45", "#6db33f", "#d4a200", "#e8731c", "#c8321f"];

function Fruta({ quieta }: { quieta: boolean }) {
  const malla = useRef<Mesh>(null);
  useFrame((_, delta) => {
    if (!quieta && malla.current) {
      malla.current.rotation.y += delta * 0.25;
      malla.current.rotation.x += delta * 0.08;
    }
  });
  return (
    <group>
      <mesh ref={malla} castShadow>
        <icosahedronGeometry args={[1.15, 1]} />
        <meshStandardMaterial color="#2f9e62" flatShading roughness={0.55} metalness={0.05} />
      </mesh>
      {/* tallo y hoja */}
      <mesh position={[0, 1.25, 0]} rotation={[0, 0, 0.2]}>
        <cylinderGeometry args={[0.05, 0.07, 0.45, 6]} />
        <meshStandardMaterial color="#5a3a1a" flatShading />
      </mesh>
      <mesh position={[0.32, 1.35, 0]} rotation={[0.3, 0, -0.9]} scale={[0.45, 0.12, 0.25]}>
        <sphereGeometry args={[1, 8, 6]} />
        <meshStandardMaterial color="#6db33f" flatShading />
      </mesh>
    </group>
  );
}

function Gemas({ quieta }: { quieta: boolean }) {
  const anillo = useRef<Group>(null);
  const posiciones = useMemo(
    () =>
      COLORES.map((_, i) => {
        const angulo = (i / COLORES.length) * Math.PI * 2;
        const punto: [number, number, number] = [Math.cos(angulo) * 2.3, Math.sin(angulo * 2) * 0.25, Math.sin(angulo) * 2.3];
        return punto;
      }),
    [],
  );
  useFrame((estado, delta) => {
    if (!anillo.current) return;
    if (!quieta) anillo.current.rotation.y += delta * 0.35;
    anillo.current.children.forEach((hijo, i) => {
      hijo.rotation.x += quieta ? 0 : delta * (0.6 + i * 0.1);
      hijo.position.y = posiciones[i][1] + (quieta ? 0 : Math.sin(estado.clock.elapsedTime * 1.4 + i) * 0.15);
    });
  });
  return (
    <group ref={anillo} rotation={[0.35, 0, -0.18]}>
      {COLORES.map((color, i) => (
        <mesh key={color} position={posiciones[i]}>
          <octahedronGeometry args={[0.32, 0]} />
          <meshStandardMaterial color={color} flatShading roughness={0.35} metalness={0.15} />
        </mesh>
      ))}
    </group>
  );
}

function Camara({ quieta }: { quieta: boolean }) {
  useFrame((estado) => {
    if (quieta) return;
    const { camera, pointer } = estado;
    camera.position.x += (pointer.x * 0.9 - camera.position.x) * 0.04;
    camera.position.y += (0.6 + pointer.y * 0.5 - camera.position.y) * 0.04;
    camera.lookAt(0, 0.1, 0);
  });
  return null;
}

/** Si el navegador no puede crear un contexto WebGL, Canvas lanza un error al pintar. Sin este
 * límite ese error tiraría toda la portada; con él solo falta la escena (queda el fondo). */
class SinWebGL extends Component<{ children: ReactNode }, { fallo: boolean }> {
  state = { fallo: false };

  static getDerivedStateFromError() {
    return { fallo: true };
  }

  render() {
    return this.state.fallo ? null : this.props.children;
  }
}

export default function Escena3D({ quieta = false }: { quieta?: boolean }) {
  return (
    <SinWebGL>
      <Escena quieta={quieta} />
    </SinWebGL>
  );
}

function Escena({ quieta }: { quieta: boolean }) {
  return (
    <Canvas
      dpr={[1, 1.75]}
      camera={{ position: [0, 0.6, 7.4], fov: 42 }}
      gl={{ antialias: true, alpha: true, powerPreference: "low-power" }}
      frameloop={quieta ? "demand" : "always"}
      aria-label="Fruta 3D rodeada por las cinco letras del Nutri-Score"
    >
      <ambientLight intensity={0.55} />
      <hemisphereLight args={["#fff8e7", "#134e32", 0.7]} />
      <directionalLight position={[4, 6, 5]} intensity={1.6} />
      <directionalLight position={[-5, -2, -3]} intensity={0.35} color="#f08a24" />
      <Fruta quieta={quieta} />
      <Gemas quieta={quieta} />
      <Camara quieta={quieta} />
    </Canvas>
  );
}
