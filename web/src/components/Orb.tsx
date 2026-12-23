import { useEffect, useRef } from "react";
import { engine } from "../audio";

const COUNT = 3400;
const COLORS = ["#00a79f", "#cbfffc", "#ffffff", "#fad1ff"];

// Points spread evenly over a sphere. `c` is the colour: mostly teal and aqua, a few white, pink at one side.
const POINTS = Array.from({ length: COUNT }, (_, i) => {
  const y = 1 - (2 * (i + 0.5)) / COUNT;
  const r = Math.sqrt(1 - y * y);
  const a = i * 2.399963;
  const pick = (i * 7919) % 100;
  return { x: r * Math.cos(a), y, z: r * Math.sin(a), c: pick < 52 ? 0 : pick < 84 ? 1 : pick < 91 ? 2 : 3 };
});

/** The particle sphere behind the headline. It swells and ripples with the voice that is playing. */
export default function Orb() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current!;
    const g = canvas.getContext("2d")!;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let visible = true;
    let level = 0;

    const draw = (t: number) => {
      const W = canvas.width;
      const H = canvas.height;
      const dpr = W / (canvas.clientWidth || 1);
      const R = Math.min(W, H) * 0.41;
      level += (engine.level() - level) * 0.14;
      const spin = t * 0.00012;
      const cs = Math.cos(spin);
      const sn = Math.sin(spin);
      const amp = 0.035 + level * 0.2;
      g.clearRect(0, 0, W, H);
      for (const p of POINTS) {
        const wave = Math.sin(p.x * 4.2 + t * 0.0011) + Math.sin(p.y * 5.1 - t * 0.0014) + Math.sin(p.z * 4.6 + t * 0.0009);
        const k = 1 + (wave / 3) * amp + level * 0.05;
        const x = (p.x * cs - p.z * sn) * k;
        const z = (p.x * sn + p.z * cs) * k;
        const y = p.y * k * 0.97 + x * 0.12; // a slight tilt
        const near = (z + 1.2) / 2.4;
        const rim = x * x + y * y; // brighter towards the edge, like a lit shell
        const s = (0.8 + near * 1.5 + level) * dpr;
        g.globalAlpha = Math.max(0.12, Math.min(1, 0.1 + near * 0.5 + rim * 0.5));
        g.fillStyle = COLORS[p.c];
        g.fillRect(W / 2 + x * R, H / 2 + y * R, s, s);
      }
      g.globalAlpha = 1;
    };
    const loop = (t: number) => {
      draw(t);
      raf = visible && !still ? requestAnimationFrame(loop) : 0;
    };

    const size = new ResizeObserver(() => {
      const dpr = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(canvas.clientWidth * dpr);
      canvas.height = Math.round(canvas.clientHeight * dpr);
      draw(performance.now());
    });
    size.observe(canvas);
    // no work while scrolled away
    const seen = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      if (visible && !raf && !still) raf = requestAnimationFrame(loop);
    });
    seen.observe(canvas);
    return () => {
      cancelAnimationFrame(raf);
      size.disconnect();
      seen.disconnect();
    };
  }, []);

  return <canvas ref={ref} className="orb" aria-hidden />;
}
