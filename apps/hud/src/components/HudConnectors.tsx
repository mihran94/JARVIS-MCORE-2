import { useEffect, useRef, useState } from 'react';

interface Connector {
  /** The path from the panel's node to the core's ring. */
  d: string;
}

interface HudConnectorsProps {
  /** The element the lines run to - the core. */
  coreSelector: string;
  /** The elements the lines run from - the panels. */
  panelSelector: string;
  /** Whether the pulses may move. */
  animated: boolean;
}

interface Measured {
  connectors: Connector[];
  width: number;
  height: number;
}

/**
 * The lines from every panel to the centre.
 *
 * The reference paints one line per panel: it leaves the panel's header line,
 * runs at forty-five degrees, and ends in the core's outer ring, with a pulse
 * travelling along it. This draws the same line in the browser, measured from
 * the panels that are actually on screen, so a panel that is switched off
 * simply has no line.
 *
 * The lines are decoration. They are drawn behind the panels and they never
 * take a click.
 */
export function HudConnectors({ coreSelector, panelSelector, animated }: HudConnectorsProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [measured, setMeasured] = useState<Measured>({ connectors: [], width: 0, height: 0 });

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const measure = () => {
      const core = host.ownerDocument.querySelector(coreSelector);
      if (!core) {
        setMeasured((current) => (current.connectors.length ? { ...current, connectors: [] } : current));
        return;
      }
      const hostBox = host.getBoundingClientRect();
      const coreBox = core.getBoundingClientRect();
      const coreX = coreBox.left - hostBox.left + coreBox.width / 2;
      const coreY = coreBox.top - hostBox.top + coreBox.height / 2;
      const coreR = Math.min(coreBox.width, coreBox.height) / 2;

      const connectors: Connector[] = [];
      for (const panel of Array.from(host.ownerDocument.querySelectorAll(panelSelector))) {
        const panelBox = panel.getBoundingClientRect();
        if (panelBox.width === 0 || panelBox.height === 0) continue;
        // The node is the panel's inner top corner, the point the header line
        // leaves from.
        const left = panelBox.left - hostBox.left;
        const right = panelBox.right - hostBox.left;
        const onLeft = Math.abs(coreX - left) < Math.abs(coreX - right);
        const nodeX = onLeft ? right : left;
        const nodeY = panelBox.top - hostBox.top + 12;

        // The line ends on the core's ring, at the height the node leaves from.
        const dy = Math.max(-coreR * 0.82, Math.min(coreR * 0.82, nodeY - coreY));
        const reach = Math.sqrt(Math.max(0, coreR * coreR - dy * dy));
        const endX = coreX + (onLeft ? -reach : reach);
        const endY = coreY + dy;

        // A forty-five degree run, then a short straight into the ring.
        const run = Math.abs(nodeY - endY);
        const cornerX = endX + (onLeft ? -run : run);
        const cornerY = endY;
        const clippedX = onLeft
          ? Math.min(nodeX - 6, cornerX)
          : Math.max(nodeX + 6, cornerX);

        connectors.push({
          d: `M ${nodeX.toFixed(1)} ${nodeY.toFixed(1)} L ${clippedX.toFixed(1)} ${nodeY.toFixed(1)} L ${cornerX.toFixed(1)} ${cornerY.toFixed(1)} L ${endX.toFixed(1)} ${endY.toFixed(1)}`,
        });
      }

      setMeasured((current) => {
        const same =
          current.width === hostBox.width &&
          current.height === hostBox.height &&
          current.connectors.length === connectors.length &&
          current.connectors.every((line, index) => line.d === connectors[index].d);
        return same ? current : { connectors, width: hostBox.width, height: hostBox.height };
      });
    };

    measure();
    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    observer?.observe(host);
    window.addEventListener('resize', measure);
    const timer = window.setInterval(measure, 1000);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', measure);
      window.clearInterval(timer);
    };
  }, [coreSelector, panelSelector]);

  // The host is always rendered, even when there is nothing to draw yet. The
  // measurement needs this element to exist before it can measure anything,
  // so returning early when there are no connectors would leave the host
  // unmounted, the measurement never running, and the lines never drawn.
  return (
    <div className="hud-connectors" ref={hostRef} aria-hidden="true">
      {measured.connectors.length ? (
        <svg width={measured.width} height={measured.height} focusable="false">
          {measured.connectors.map((connector, index) => (
            <g key={index}>
              <path className="hud-connector" d={connector.d} />
              {animated ? <path className="hud-connector-pulse" d={connector.d} /> : null}
            </g>
          ))}
        </svg>
      ) : null}
    </div>
  );
}
