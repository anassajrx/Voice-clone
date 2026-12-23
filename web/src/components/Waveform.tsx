import { useEffect, useRef, useState } from "react";
import { engine, formatTime } from "../audio";
import { useEngine, useFrame } from "../hooks";

const BAR = 2;
const GAP = 2;

const INK = "#000000";
const REST = "#cfcac3";

function resample(peaks: Float32Array, n: number): Float32Array {
  const out = new Float32Array(n);
  if (!peaks.length) return out;
  const step = peaks.length / n;
  for (let i = 0; i < n; i++) {
    const s = Math.floor(i * step);
    const e = Math.max(s + 1, Math.floor((i + 1) * step));
    let m = 0;
    for (let j = s; j < e && j < peaks.length; j++) if (peaks[j] > m) m = peaks[j];
    out[i] = m;
  }
  return out;
}

const easeOut = (x: number) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);

export default function Waveform() {
  const st = useEngine();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const cache = useRef<{ v: number; n: number; bars: Float32Array }>({ v: -1, n: 0, bars: new Float32Array(0) });
  const level = useRef(0);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = wrap.current!;
    const ro = new ResizeObserver(() => {
      const c = canvas.current!;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      c.width = Math.round(el.clientWidth * dpr);
      c.height = Math.round(el.clientHeight * dpr);
      cache.current.v = -1;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useFrame((t) => {
    const c = canvas.current;
    if (!c || !c.width) return;
    const g = c.getContext("2d")!;
    const dpr = c.width / (wrap.current?.clientWidth || 1);
    const W = c.width;
    const H = c.height;
    const bw = BAR * dpr;
    const step = (BAR + GAP) * dpr;
    const n = Math.max(8, Math.floor(W / step));
    const x0 = (W - n * step + GAP * dpr) / 2;
    const mid = H / 2;
    const maxH = H * 0.86;
    g.clearRect(0, 0, W, H);

    const mode = st.mode;
    let bars: Float32Array;
    if (mode === "ready" || mode === "streaming") {
      if (cache.current.v !== st.peaksVersion || cache.current.n !== n) {
        cache.current = { v: st.peaksVersion, n, bars: resample(engine.peaks, n) };
      }
      bars = cache.current.bars;
    } else bars = new Float32Array(0);

    const prog = mode === "ready" || mode === "streaming" ? engine.progress() : 0;
    level.current += (engine.level() - level.current) * 0.25;
    const playIdx = prog * n;

    for (let i = 0; i < n; i++) {
      const x = x0 + i * step;
      let amp: number;
      let color: string;
      if (mode === "empty") {
        amp = 0.05 + 0.05 * (1 + Math.sin(i * 0.33 + t * 0.0013) * Math.sin(i * 0.071 - t * 0.0006));
        color = REST;
      } else if (mode === "loading") {
        const phase = ((t / 1400) % 1.25) - 0.12;
        const d = i / n - phase;
        const bump = Math.exp(-(d * d) / 0.0065);
        amp = 0.06 + 0.62 * bump * (0.65 + 0.35 * Math.sin(i * 0.9 + t * 0.012)) + 0.04 * Math.sin(i * 0.5 + t * 0.004);
        g.globalAlpha = 0.35 + 0.65 * bump;
        color = INK;
      } else {
        const reveal = mode === "ready" ? easeOut((t - engine.revealAt - (i / n) * 520) / 320) : 1;
        amp = Math.max(0.035, bars[i]) * reveal;
        const near = Math.abs(i - playIdx);
        if (st.playing && near < 7) amp = Math.min(1, amp * (1 + level.current * 0.55 * (1 - near / 7)));
        color = i < playIdx ? INK : REST;
        g.globalAlpha = 1;
      }
      const h = Math.max(2 * dpr, amp * maxH);
      g.fillStyle = color;
      g.beginPath();
      g.roundRect(x, mid - h / 2, bw, h, bw / 2);
      g.fill();
    }
    g.globalAlpha = 1;

    // playhead
    if ((mode === "ready" && (prog > 0 || st.playing)) || mode === "streaming") {
      const px = x0 + playIdx * step;
      g.fillStyle = INK;
      g.fillRect(px - dpr / 2, 0, dpr, H);
    }

    // hover cursor
    if (hover !== null && mode === "ready") {
      g.fillStyle = REST;
      g.fillRect(hover * dpr - dpr / 2, 0, dpr, H);
    }
  });

  const seekable = st.mode === "ready";
  const fracAt = (clientX: number) => {
    const r = wrap.current!.getBoundingClientRect();
    return Math.max(0, Math.min(1, (clientX - r.left) / r.width));
  };

  return (
    <div
      ref={wrap}
      className={`wave${seekable ? " seekable" : ""}`}
      onPointerMove={(e) => seekable && setHover(e.clientX - wrap.current!.getBoundingClientRect().left)}
      onPointerLeave={() => setHover(null)}
      onClick={(e) => {
        if (!seekable) return;
        engine.seek(fracAt(e.clientX));
        if (!st.playing) void engine.play();
      }}
    >
      <canvas ref={canvas} aria-hidden />
      {hover !== null && seekable && (
        <span className="wave-tip" style={{ left: hover }}>
          {formatTime(fracAt(hover + wrap.current!.getBoundingClientRect().left) * st.duration)}
        </span>
      )}
    </div>
  );
}
