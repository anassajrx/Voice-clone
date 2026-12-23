import { motion } from "framer-motion";
import { useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";

const spring = { type: "spring", stiffness: 500, damping: 38 } as const;

export interface SegOption<T extends string> {
  value: T;
  label: ReactNode;
  icon?: ReactNode;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  size,
  full,
  label,
}: {
  value: T;
  options: SegOption<T>[];
  onChange: (v: T) => void;
  size?: "sm";
  full?: boolean;
  label: string;
}) {
  const id = useId();
  return (
    <div className={`seg${size ? " " + size : ""}${full ? " full" : ""}`} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={o.value === value} onClick={() => onChange(o.value)}>
          {o.value === value && <motion.span layoutId={`seg-${id}`} className="seg-thumb" transition={spring} />}
          {o.icon}
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Pointer + keyboard slider. Always left-to-right (numbers read LTR even in RTL pages). */
export function Slider({
  value,
  min,
  max,
  step,
  onChange,
  label,
}: {
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState(false);
  const frac = (value - min) / (max - min);

  const fromX = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    const raw = min + f * (max - min);
    const snapped = Math.round(raw / step) * step;
    onChange(+Math.max(min, Math.min(max, snapped)).toFixed(4));
  };

  const down = (e: PointerEvent) => {
    (e.target as Element).setPointerCapture?.(e.pointerId);
    setDrag(true);
    fromX(e.clientX);
  };

  const key = (e: KeyboardEvent) => {
    const k = e.key;
    let v = value;
    if (k === "ArrowRight" || k === "ArrowUp") v += step;
    else if (k === "ArrowLeft" || k === "ArrowDown") v -= step;
    else if (k === "Home") v = min;
    else if (k === "End") v = max;
    else return;
    e.preventDefault();
    onChange(+Math.max(min, Math.min(max, v)).toFixed(4));
  };

  return (
    <div
      ref={ref}
      className={`slider${drag ? " drag" : ""}`}
      role="slider"
      tabIndex={0}
      aria-label={label}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      onPointerDown={down}
      onPointerMove={(e) => drag && fromX(e.clientX)}
      onPointerUp={() => setDrag(false)}
      onPointerCancel={() => setDrag(false)}
      onKeyDown={key}
    >
      <div className="track">
        <motion.div className="fill" style={{ left: 0 }} animate={{ width: `${frac * 100}%` }} transition={drag ? { duration: 0 } : spring} />
      </div>
      <motion.div className="thumb" animate={{ left: `${frac * 100}%` }} transition={drag ? { duration: 0 } : spring} />
    </div>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button className="switch" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}>
      {/* RTL: off = knob at the start (right), on = knob at the end (left) */}
      <motion.span className="knob" animate={{ left: checked ? 2 : 20 }} transition={spring} />
    </button>
  );
}

/** A small dot pattern drawn from the voice's id, so every voice has its own mark. */
export function VoiceOrb({ id, size = 38 }: { id: string; size?: number }) {
  let seed = 7;
  for (const c of id) seed = (seed * 31 + c.charCodeAt(0)) % 9973;
  const petals = 2 + (seed % 5);
  const phase = (seed % 628) / 100;
  const n = 60;
  return (
    <svg width={size} height={size} viewBox="-20 -20 40 40" aria-hidden>
      {Array.from({ length: n }, (_, i) => {
        const a = i * 2.39996;
        const wave = 0.5 + 0.5 * Math.sin(petals * a + phase);
        const r = 17 * Math.sqrt((i + 0.5) / n) * (0.78 + 0.22 * wave);
        const fill = wave > 0.82 ? "#fde9ff" : wave > 0.4 ? "#cbfffc" : "#00827c";
        return <circle key={i} cx={r * Math.cos(a)} cy={r * Math.sin(a)} r={0.6 + 0.9 * wave} fill={fill} />;
      })}
    </svg>
  );
}

export function Eq() {
  return (
    <span className="eq" aria-hidden>
      <i />
      <i />
      <i />
    </span>
  );
}
