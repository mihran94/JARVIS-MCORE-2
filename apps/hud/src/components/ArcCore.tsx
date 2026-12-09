import type { CoreState } from '../types';
import { arcPath, polarPoint } from '../design/gauge';

interface ArcCoreProps {
  /** The state the core is in, derived from the backend and never from a timer. */
  state: CoreState;
  /** The machine's CPU load, or null when it has not been read. */
  cpu: number | null;
  /** The machine's memory load, or null when it has not been read. */
  memory: number | null;
  /** The live voice phase, when the microphone is open. */
  voicePhase?: CoreState | null;
  /** The name written in the gap below the core. */
  name?: string;
}

const CENTER = 100;
/** The bearing scale: the graduations round the outside of the core. */
const BEARING_MAJOR = 94;
const BEARING_MINOR = 90;
/** Where the degrees are written. */
const DEGREE_RADIUS = 82;
/** The segmented ring, with the highlight running round it. */
const SEGMENT_RADIUS = 74;
const SEGMENT_COUNT = 60;
/** The thick arcs: the CPU on the left, the memory on the right. */
const ARC_RADIUS = 60;
/** The quadrants the two arcs own, and the gaps they leave. */
const CPU_ARC_START = 135;
const CPU_ARC_END = 225;
const MEMORY_ARC_START = 315;
const MEMORY_ARC_END = 405;
/** Where the two figures stand, inside their arcs. */
const FIGURE_RADIUS = 44;
const BROKEN_RINGS = [34, 27, 20];

const DEGREES = [0, 45, 90, 135, 180, 225, 270, 315];

/**
 * The Arc Core: the centrepiece of the one window.
 *
 * From the outside in: a bearing scale with the degrees written on it, a
 * segmented ring with a highlight running round it, the machine's own CPU and
 * memory as thick arcs with their figures standing inside them, a radar
 * sweep, two tilted orbits, three broken rings, the hexagon, and the voice
 * line under it.
 *
 * Every number here is a reading the backend gave. The core never invents a
 * load, and a load it does not have leaves its arc empty.
 */
export function ArcCore({ state, cpu, memory, voicePhase = null, name = 'M-CORE' }: ArcCoreProps) {
  const cpuArc = arcSpan(cpu, CPU_ARC_START, CPU_ARC_END);
  const memoryArc = arcSpan(memory, MEMORY_ARC_START, MEMORY_ARC_END);
  const voice = voiceTone(voicePhase);
  const figure = (value: number | null) => (value === null ? 'N/A' : `${Math.round(value)}%`);

  return (
    <div
      className="arc-core"
      data-state={state}
      data-voice={voice}
      role="img"
      aria-label={`Core: ${state}. CPU ${figure(cpu)}, memory ${figure(memory)}.`}
    >
      <svg className="arc-core-figure-plane" viewBox="0 0 200 200" aria-hidden="true" focusable="false">
        <defs>
          <radialGradient id="arc-core-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="currentColor" stopOpacity="0.22" />
            <stop offset="62%" stopColor="currentColor" stopOpacity="0.06" />
            <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="arc-core-radar" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="currentColor" stopOpacity="0" />
            <stop offset="100%" stopColor="currentColor" stopOpacity="0.28" />
          </linearGradient>
        </defs>

        <circle className="arc-core-glow" cx={CENTER} cy={CENTER} r={BEARING_MAJOR} fill="url(#arc-core-glow)" />

        {/* The two tilted orbits. They sit behind the rings, the way an orbit
            sits behind the body it circles. */}
        <g className="arc-core-orbits">
          <ellipse className="arc-core-orbit" cx={CENTER} cy={CENTER} rx="78" ry="24" transform="rotate(-26 100 100)" />
          <ellipse className="arc-core-orbit" cx={CENTER} cy={CENTER} rx="78" ry="24" transform="rotate(26 100 100)" />
        </g>

        {/* The bearing scale. */}
        <g className="arc-core-bearing">
          {Array.from({ length: 72 }, (_, index) => {
            const degree = index * 5;
            const major = index % 9 === 0;
            const from = polarPoint(CENTER, CENTER, major ? BEARING_MAJOR - 9 : BEARING_MINOR - 5, degree);
            const to = polarPoint(CENTER, CENTER, BEARING_MAJOR, degree);
            return (
              <line
                key={degree}
                className="arc-core-bearing-tick"
                data-major={major ? 'true' : 'false'}
                x1={from.x.toFixed(3)}
                y1={from.y.toFixed(3)}
                x2={to.x.toFixed(3)}
                y2={to.y.toFixed(3)}
              />
            );
          })}
          {DEGREES.map((degree) => {
            const point = polarPoint(CENTER, CENTER, DEGREE_RADIUS, degree);
            return (
              <text
                key={degree}
                className="arc-core-degree"
                x={point.x.toFixed(3)}
                y={point.y.toFixed(3)}
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {degree}
              </text>
            );
          })}
        </g>

        {/* The segmented ring, and the highlight running round it. */}
        <g className="arc-core-segments">
          {Array.from({ length: SEGMENT_COUNT }, (_, index) => {
            const step = 360 / SEGMENT_COUNT;
            const start = index * step;
            return (
              <path
                key={index}
                className="arc-core-segment"
                d={arcPath(CENTER, CENTER, SEGMENT_RADIUS, start, start + step * 0.72)}
              />
            );
          })}
        </g>
        <g className="arc-core-sweep">
          <path className="arc-core-highlight" d={arcPath(CENTER, CENTER, SEGMENT_RADIUS, -14, 16)} />
        </g>

        {/* The radar sweep. */}
        <g className="arc-core-radar">
          <path
            className="arc-core-radar-wedge"
            d={`M ${CENTER} ${CENTER} L ${(CENTER + SEGMENT_RADIUS).toFixed(3)} ${CENTER} A ${SEGMENT_RADIUS} ${SEGMENT_RADIUS} 0 0 1 ${(CENTER + SEGMENT_RADIUS * Math.cos(-0.28)).toFixed(3)} ${(CENTER - SEGMENT_RADIUS * Math.sin(-0.28)).toFixed(3)} Z`}
            fill="url(#arc-core-radar)"
          />
        </g>

        {/* The three broken rings. */}
        <g className="arc-core-broken">
          {BROKEN_RINGS.map((radius, index) => (
            <circle
              key={radius}
              className="arc-core-broken-ring"
              data-ring={index}
              cx={CENTER}
              cy={CENTER}
              r={radius}
              strokeDasharray={`${radius * 1.6} ${radius * 0.9}`}
            />
          ))}
        </g>

        {/* The machine's own load: the CPU on the left, the memory on the right. */}
        <g className="arc-core-loads">
          <path className="arc-core-arc track" d={arcPath(CENTER, CENTER, ARC_RADIUS, CPU_ARC_START, CPU_ARC_END)} />
          {cpuArc && <path className="arc-core-arc load" data-load="cpu" d={cpuArc} />}
          <path className="arc-core-arc track" d={arcPath(CENTER, CENTER, ARC_RADIUS, MEMORY_ARC_START, MEMORY_ARC_END)} />
          {memoryArc && <path className="arc-core-arc load" data-load="memory" d={memoryArc} />}
          <text className="arc-core-value" x={CENTER - FIGURE_RADIUS} y={CENTER} textAnchor="middle" dominantBaseline="middle">
            {figure(cpu)}
          </text>
          <text className="arc-core-value" x={CENTER + FIGURE_RADIUS} y={CENTER} textAnchor="middle" dominantBaseline="middle">
            {figure(memory)}
          </text>
          <text className="arc-core-caption" x={CENTER - FIGURE_RADIUS} y={CENTER + 16} textAnchor="middle">
            CPU
          </text>
          <text className="arc-core-caption" x={CENTER + FIGURE_RADIUS} y={CENTER + 16} textAnchor="middle">
            MEM
          </text>
        </g>

        {/* The hexagon and the monogram. */}
        <g className="arc-core-hexagon">
          <path
            className="arc-core-prism"
            d="M 100 87 L 111.26 93.5 L 111.26 106.5 L 100 113 L 88.74 106.5 L 88.74 93.5 Z"
          />
          <path className="arc-core-letter" d="M 93 107 V 94 L 100 101 L 107 94 V 107" />
        </g>

        {/* The gap below the core holds the name. The state is not written
            here: the core already announces it, and a second copy of the same
            word on the same screen helps nobody. */}
        <text className="arc-core-name" x={CENTER} y={CENTER + 58} textAnchor="middle">
          {name}
        </text>
      </svg>

      {/* The voice line. It follows the real voice: green while the microphone
          is listening, amber while JARVIS is speaking. */}
      <div className="arc-core-voice" data-phase={voice}>
        <span className="arc-core-voice-line" aria-hidden="true" />
        <span className="arc-core-voice-text">{voiceLabel(voice)}</span>
      </div>
    </div>
  );
}

/** The lit part of an arc, or nothing when there is no reading. */
function arcSpan(value: number | null, start: number, end: number): string | null {
  if (value === null) return null;
  const span = (end - start) * Math.min(100, Math.max(0, value)) / 100;
  if (span <= 0) return null;
  return arcPath(CENTER, CENTER, ARC_RADIUS, start, start + span);
}

/** The voice the line is following. */
export function voiceTone(phase: CoreState | null): 'listening' | 'speaking' | 'idle' {
  if (phase === 'listening') return 'listening';
  if (phase === 'speaking') return 'speaking';
  return 'idle';
}

function voiceLabel(tone: 'listening' | 'speaking' | 'idle'): string {
  if (tone === 'listening') return 'Listening';
  if (tone === 'speaking') return 'Speaking';
  return 'Voice idle';
}
