import { useEffect, useMemo, useRef, useState } from 'react';

interface ReactorCoreProps {
  /** The state the core is in. It changes how fast the sphere turns. */
  state: string;
  /** The live voice phase, when the microphone is open. */
  voicePhase?: string | null;
  /** The figure shown for the machine's load, when one is known. */
  figure?: string;
}

const PITCH = (17 * Math.PI) / 180;
const CAMERA_DISTANCE = 4.2;
const FLOOR_Y = -1.02;
const SPHERE = 0.46;
const GLOBE_LATITUDES = [-58, -30, 0, 30, 58];
const LONGITUDES = 6;
const MOTES = 22;

interface Point {
  x: number;
  y: number;
  z: number;
}

/** A point on the unit circle, in the XZ plane. */
function ring(count: number): Point[] {
  return Array.from({ length: count }, (_, index) => {
    const angle = (index / count) * Math.PI * 2;
    return { x: Math.cos(angle), y: 0, z: Math.sin(angle) };
  });
}

/** A circle of latitude, as a band around the sphere. */
function latitude(count: number, degrees: number): Point[] {
  const angle = (degrees * Math.PI) / 180;
  return Array.from({ length: count }, (_, index) => {
    const around = (index / count) * Math.PI * 2;
    return {
      x: Math.cos(around) * Math.cos(angle),
      y: Math.sin(angle),
      z: Math.sin(around) * Math.cos(angle),
    };
  });
}

/** A circle of longitude, running pole to pole. */
function longitude(count: number, index: number): Point[] {
  const offset = (index * Math.PI) / LONGITUDES;
  return Array.from({ length: count }, (_, step) => {
    const around = (step / count) * Math.PI * 2;
    return {
      x: Math.cos(around) * Math.cos(offset),
      y: Math.sin(around),
      z: Math.cos(around) * Math.sin(offset),
    };
  });
}

/** Rotate a point by the spin and the camera's downward pitch. */
function project(point: Point, spin: number, radius: number): { x: number; y: number; depth: number } {
  const cosSpin = Math.cos(spin);
  const sinSpin = Math.sin(spin);
  const spunX = point.x * cosSpin - point.z * sinSpin;
  const spunZ = point.x * sinSpin + point.z * cosSpin;
  const cosPitch = Math.cos(PITCH);
  const sinPitch = Math.sin(PITCH);
  const tiltedY = point.y * cosPitch - spunZ * sinPitch;
  const tiltedZ = point.y * sinPitch + spunZ * cosPitch;
  const scale = CAMERA_DISTANCE / (CAMERA_DISTANCE - tiltedZ * SPHERE);
  return {
    x: 100 + spunX * SPHERE * radius * scale,
    y: 100 + tiltedY * SPHERE * radius * scale,
    depth: tiltedZ,
  };
}

/** A path of projected points, split where it passes behind the sphere. */
function projectedPath(
  points: Point[],
  spin: number,
  radius: number,
): { front: string; back: string } {
  let front = '';
  let back = '';
  let current = '';
  for (const point of points) {
    const projected = project(point, spin, radius);
    const segment = `${projected.x.toFixed(1)} ${projected.y.toFixed(1)}`;
    if (projected.depth >= 0) {
      current = current ? `${current} L ${segment}` : `M ${segment}`;
      if (back) {
        front = `${front} ${current}`;
        current = '';
        back = '';
      }
    } else {
      current = current ? `${current} L ${segment}` : `M ${segment}`;
      if (!back) back = current;
    }
  }
  if (current && back) front = `${front} ${current}`;
  else if (current) front = current;
  return { front: front.trim(), back: back.trim() };
}

/**
 * The reactor: a software-rendered sphere in a ring on a lit platform.
 *
 * The reference draws this in Qt; this is the same idea rebuilt in SVG. A
 * sphere of latitude and longitude lines turns inside four rings, a lit disc
 * sits under it, and motes drift around it. It turns faster when the assistant
 * is thinking or speaking, and stops when it is muted.
 *
 * Nothing here is drawn from a stored picture: every frame is projected from
 * the geometry, so the sphere is really turning.
 */
export function ReactorCore({ state, voicePhase = null, figure }: ReactorCoreProps) {
  const [spin, setSpin] = useState(0);
  const frame = useRef<number | null>(null);
  const last = useRef<number | null>(null);

  const live = voicePhase === 'listening' || voicePhase === 'speaking';
  const rate = state === 'thinking' ? 1.5 : live ? 0.8 : 0.38;

  useEffect(() => {
    const step = (timestamp: number) => {
      const previous = last.current;
      last.current = timestamp;
      if (previous !== null) {
        const delta = Math.min(0.1, Math.max(0, (timestamp - previous) / 1000));
        setSpin((current) => current + delta * rate);
      }
      frame.current = requestAnimationFrame(step);
    };
    frame.current = requestAnimationFrame(step);
    return () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current);
      last.current = null;
    };
  }, [rate]);

  const geometry = useMemo(() => {
    const circle = ring(72);
    const latitudes = GLOBE_LATITUDES.map((degrees) => latitude(44, degrees));
    const longs = Array.from({ length: LONGITUDES }, (_, index) => longitude(44, index));
    const motes = Array.from({ length: MOTES }, (_, index) => {
      // A fixed spread, so the motes are the same every run and the picture
      // is a function of the geometry rather than of chance.
      const radius = 1.18 + ((index * 37) % 37) / 100;
      const angle = ((index * 61) % 360) * (Math.PI / 180);
      const height = (((index * 17) % 111) / 100 - 0.55) * 0.9;
      return { radius, angle, height, size: 0.25 + ((index * 13) % 7) / 10 };
    });
    return { circle, latitudes, longs, motes };
  }, []);

  const radius = 74;
  const platform = useMemo(
    () => geometry.circle.map((point) => ({ ...point, y: FLOOR_Y })),
    [geometry.circle],
  );

  return (
    <div className="reactor-core" data-state={state} role="img" aria-label={`Reactor core: ${state}`}>
      <svg viewBox="0 0 200 200" aria-hidden="true" focusable="false">
        <defs>
          <radialGradient id="reactor-platform" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="currentColor" stopOpacity="0.26" />
            <stop offset="45%" stopColor="currentColor" stopOpacity="0.09" />
            <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
          </radialGradient>
        </defs>

        <ellipse
          className="reactor-disc"
          cx="100"
          cy={project({ x: 0, y: FLOOR_Y, z: 0 }, spin, radius).y}
          rx={radius * 1.3}
          ry={radius * 1.3 * Math.sin(PITCH) * 1.25}
          fill="url(#reactor-platform)"
        />

        {[1.2, 1.02, 0.74, 0.46].map((scale) => (
          <path
            key={scale}
            className="reactor-ring"
            d={projectedPath(
              platform.map((point) => ({ ...point, x: point.x * scale, z: point.z * scale })),
              spin,
              radius,
            ).front}
          />
        ))}

        {geometry.latitudes.map((line, index) => {
          const { front, back } = projectedPath(line, spin, radius);
          return (
            <g key={`lat-${index}`}>
              <path className="reactor-line back" d={back} />
              <path className="reactor-line" d={front} />
            </g>
          );
        })}

        {geometry.longs.map((line, index) => {
          const { front, back } = projectedPath(line, spin, radius);
          return (
            <g key={`lon-${index}`}>
              <path className="reactor-line back" d={back} />
              <path className="reactor-line" d={front} />
            </g>
          );
        })}

        {geometry.motes.map((mote, index) => {
          const angle = mote.angle + spin * 0.6;
          const point = project(
            {
              x: Math.cos(angle) * mote.radius,
              y: mote.height,
              z: Math.sin(angle) * mote.radius,
            },
            spin * 0.2,
            radius,
          );
          return (
            <circle
              key={`mote-${index}`}
              className="reactor-mote"
              cx={point.x}
              cy={point.y}
              r={mote.size}
            />
          );
        })}
      </svg>
      {figure ? <span className="reactor-figure">{figure}</span> : null}
    </div>
  );
}
