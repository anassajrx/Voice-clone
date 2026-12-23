import type { CSSProperties, ReactNode } from "react";

/** The soft gradient sphere. Every voice gets its own mix, drawn from its id. */
export default function Sphere({
  id,
  size,
  active = false,
  level,
  children,
}: {
  id: string;
  size: number | string;
  active?: boolean;
  level?: number; // 0..1: swells with a voice
  children?: ReactNode;
}) {
  let seed = 11;
  for (const c of id) seed = (seed * 31 + c.charCodeAt(0)) % 9973;
  const style = {
    "--size": typeof size === "number" ? `${size}px` : size,
    "--turn": `${seed % 360}deg`,
    "--pace": `${14 + (seed % 9)}s`,
    "--level": level ?? 0,
  } as CSSProperties;
  return (
    <span className={`sphere v${seed % 4}`} data-active={active || undefined} style={style}>
      <span className="sphere-art" aria-hidden>
        <i />
        <i />
        <i />
      </span>
      {children}
    </span>
  );
}
