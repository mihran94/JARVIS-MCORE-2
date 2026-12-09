import {
  GAUGE_SEGMENT_COUNT,
  GAUGE_SEGMENT_GAP_DEGREES,
  GAUGE_START_DEGREES,
  GAUGE_SWEEP_DEGREES,
  arcPath,
  gaugeFigure,
  gaugeSegments,
  gaugeTone,
  polarPoint,
} from '../design/gauge';

interface RingGaugeProps {
  /** The name that sits in the gauge's open mouth. */
  label: string;
  /** The reading, or null when there is none. */
  value: number | null;
  /** A figure other than the percentage, e.g. "12.4 GB". */
  text?: string;
  /** A small note under the label, e.g. the bytes behind the percentage. */
  detail?: string;
}

const CENTER = 50;
const RADIUS = 40;
/** The four places where the dial's ends are, and where its quarters fall. */
const QUARTERS = [225, 135, 45, -45];

/**
 * A 270° dial of 27 segments.
 *
 * The segments are lit up to the value with a glow behind them, an inner
 * hairline ring closes the dial, the figure stands in the middle and the
 * label sits in the open mouth at the bottom. From 85 % the dial turns amber,
 * because that is where a reading wants a look.
 *
 * A gauge with no reading lights nothing and says so: it never draws a value
 * it was not given.
 */
export function RingGauge({ label, value, text, detail }: RingGaugeProps) {
  const segments = gaugeSegments(value);
  const figure = text ?? gaugeFigure(value);
  const tone = gaugeTone(value);
  const lit = segments.filter((segment) => segment.lit);
  const step = GAUGE_SWEEP_DEGREES / GAUGE_SEGMENT_COUNT;
  const glow = lit.length
    ? arcPath(CENTER, CENTER, RADIUS, GAUGE_START_DEGREES, GAUGE_START_DEGREES - lit.length * step)
    : null;

  return (
    <div className="ring-gauge" data-tone={tone} data-value={value === null ? 'none' : 'known'} role="img" aria-label={`${label}: ${figure}`}>
      <svg viewBox="0 0 100 100" aria-hidden="true" focusable="false">
        {segments.map((segment) => (
          <path
            key={segment.index}
            className="ring-gauge-segment"
            data-lit={segment.lit ? 'true' : 'false'}
            d={arcPath(
              CENTER,
              CENTER,
              RADIUS,
              segment.startDegrees + GAUGE_SEGMENT_GAP_DEGREES / 2,
              segment.endDegrees - GAUGE_SEGMENT_GAP_DEGREES / 2,
            )}
          />
        ))}
        {glow && <path className="ring-gauge-glow" d={glow} />}
        <circle className="ring-gauge-hairline" cx={CENTER} cy={CENTER} r={RADIUS * 0.58} />
        {QUARTERS.map((degree) => {
          const from = polarPoint(CENTER, CENTER, RADIUS * 0.965, degree);
          const to = polarPoint(CENTER, CENTER, RADIUS * 1.035, degree);
          return (
            <line
              key={degree}
              className="ring-gauge-tick"
              x1={from.x.toFixed(3)}
              y1={from.y.toFixed(3)}
              x2={to.x.toFixed(3)}
              y2={to.y.toFixed(3)}
            />
          );
        })}
      </svg>
      <span className="ring-gauge-figure">{figure}</span>
      <span className="ring-gauge-label">{label}</span>
      {detail ? <span className="ring-gauge-detail">{detail}</span> : null}
    </div>
  );
}
