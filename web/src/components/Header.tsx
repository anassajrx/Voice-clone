import { motion } from "framer-motion";
import type { Info } from "../api";
import Orb from "./Orb";

export function Header({ info, offline }: { info: Info | null; offline: boolean }) {
  const state = offline ? "off" : info && !info.mock ? "on" : "wait";
  const label = offline ? "ما متصلش" : !info ? "كيتحل…" : info.mock ? "معاينة بلا موديل" : info.device;
  return (
    <header className="topbar">
      <a className="brand" href="./">
        <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden>
          <path d="M4 11v4M10 7v12M16 3v20M22 9v8" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
        Darija Studio
      </a>
      <span className="device" title="فين خدام الموديل">
        <i className="dot" data-s={state} />
        <span dir="auto">{label}</span>
      </span>
    </header>
  );
}

export function Hero() {
  return (
    <section className="hero">
      <Orb />
      <motion.h1 initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, ease: "easeOut" }}>
        كتب بالدارجة،
        <br />
        وسمعها بصوتك
      </motion.h1>
      <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 0.25 }}>
        بالدارجة، بالفصحى ولا بالإنجليزية. سجل صوتك مرة وحدة، وخليه يقرا أي حاجة كتبتيها.
      </motion.p>
    </section>
  );
}
