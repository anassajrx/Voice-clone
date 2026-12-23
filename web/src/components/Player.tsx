import { motion } from "framer-motion";
import { Download, Pause, Play } from "lucide-react";
import { useRef } from "react";
import { engine, formatTime } from "../audio";
import { useEngine, useFrame } from "../hooks";
import Sphere from "./Sphere";
import Waveform from "./Waveform";

/** The bar at the bottom of the window. */
export default function Player({ voiceId, voiceName, note }: { voiceId: string; voiceName: string; note: string }) {
  const st = useEngine();
  const clock = useRef<HTMLSpanElement>(null);
  const orb = useRef<HTMLSpanElement>(null);
  const canPlay = st.mode === "ready" || st.mode === "streaming"; // pausing also works mid-stream

  useFrame(() => {
    if (clock.current) clock.current.textContent = formatTime(engine.currentTime());
    orb.current?.style.setProperty("--pulse", engine.level().toFixed(3));
  });

  return (
    <motion.div className="player" role="region" aria-label="Player" initial={{ y: "110%" }} animate={{ y: 0 }} exit={{ y: "110%" }} transition={{ type: "spring", stiffness: 260, damping: 32 }}>
      <span className="player-voice" ref={orb}>
        <Sphere id={voiceId} size={40} active={st.playing || st.mode === "loading"} />
        <span>
          <b dir="auto">{voiceName}</b>
          <small>{note}</small>
        </span>
      </span>
      <button className="play" disabled={!canPlay} onClick={() => engine.toggle()} aria-label={st.playing ? "Pause" : "Play"}>
        {st.mode === "loading" ? <span className="spinner" /> : st.playing ? <Pause size={17} fill="currentColor" /> : <Play size={17} fill="currentColor" />}
      </button>
      <span className="clock now">
        <span ref={clock}>0:00</span>
      </span>
      <Waveform />
      <span className="clock">{formatTime(st.duration)}</span>
      <a className="pill outline" href={st.url ?? undefined} download="darija-studio.wav" aria-disabled={st.mode !== "ready"} aria-label="Download">
        <Download size={14} />
        <span className="wide">Download</span>
      </a>
    </motion.div>
  );
}
