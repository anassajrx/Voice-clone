import { motion } from "framer-motion";
import { useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";

const spring = { type: "spring", stiffness: 520, damping: 42 } as const;

/** Pills where one is chosen. */
export function Tabs<T extends string>({
  value,
  options,
  onChange,
  label,
  full,
}: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (v: T) => void;
  label: string;
  full?: boolean;
}) {
  const id = useId();
  return (
    <div className={`tabs${full ? " full" : ""}`} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} role="radio" aria-checked={o.value === value} onClick={() => onChange(o.value)}>
          {o.value === value && <motion.span layoutId={`tab-${id}`} className="tab-thumb" transition={spring} />}
          <span>{o.label}</span>
        </button>
      ))}
    </div>
  );
}

/** Pointer + keyboard slider. */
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
  const pct = `${((value - min) / (max - min)) * 100}%`;
  const put = (v: number) => onChange(+Math.max(min, Math.min(max, v)).toFixed(4));

  const fromX = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    put(Math.round((min + f * (max - min)) / step) * step);
  };
  const down = (e: PointerEvent) => {
    (e.target as Element).setPointerCapture?.(e.pointerId);
    setDrag(true);
    fromX(e.clientX);
  };
  const key = (e: KeyboardEvent) => {
    const k = e.key;
    if (k === "ArrowRight" || k === "ArrowUp") put(value + step);
    else if (k === "ArrowLeft" || k === "ArrowDown") put(value - step);
    else if (k === "Home") put(min);
    else if (k === "End") put(max);
    else return;
    e.preventDefault();
  };

  return (
    <div
      ref={ref}
      className="slider"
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
      <span className="track">
        <span className="fill" style={{ width: pct }} />
      </span>
      <span className="thumb" style={{ left: pct }} />
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  title,
  note,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  title: string;
  note: string;
  disabled?: boolean;
}) {
  return (
    <button className="toggle" role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)}>
      <span>
        <b>{title}</b>
        <small>{note}</small>
      </span>
      <span className="switch" aria-hidden>
        <motion.i animate={{ x: checked ? 16 : 0 }} transition={spring} />
      </span>
    </button>
  );
}
