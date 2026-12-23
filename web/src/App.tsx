import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Download, Info as InfoIcon, Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { getInfo, streamSynth, synthesize, type Info, type Language, type Metrics, type SynthRequest } from "./api";
import { audioContext, concat, decode, encodeWav, engine, formatTime, mono } from "./audio";
import Clone from "./components/Clone";
import Editor from "./components/Editor";
import Player from "./components/Player";
import Settings, { DEFAULT_PARAMS, type Params } from "./components/Settings";
import Sphere from "./components/Sphere";
import VoiceRow from "./components/VoiceRow";
import { align, bare, direction } from "./bidi";
import { stopPreview, useEngine, useToasts } from "./hooks";

interface Item {
  id: number;
  text: string;
  voiceId: string;
  voice: string;
  duration: number;
  audio: ArrayBuffer;
  took: number;
}

const FIRST_TEXT = "[energetic] واش عارف بلي تقدر تصاوب voice over بصوتك نتا؟ [pause]\nهاد ال AI tool كتقرا الدارجة وال English بجوج، وفابور.";

function loadParams(): Params {
  try {
    const p = JSON.parse(localStorage.getItem("studio-params") || "null");
    if (p && typeof p.numStep === "number") return { ...DEFAULT_PARAMS, ...p, speed: Math.max(0.7, Math.min(1.4, p.speed || 1)) };
  } catch {
    /* ignore */
  }
  return DEFAULT_PARAMS;
}

export default function App() {
  const { toasts, push } = useToasts();

  const [info, setInfo] = useState<Info | null>(null);
  const [offline, setOffline] = useState(false);

  const [text, setText] = useState(() => align(FIRST_TEXT));
  const [language, setLanguage] = useState<Language>("ary");
  const [speaker, setSpeaker] = useState<string | null>(null);
  const [model, setModel] = useState("");
  const [params, setParams] = useState<Params>(loadParams);
  const [live, setLive] = useState(false);
  const [cloning, setCloning] = useState(false);

  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<Item[]>([]);
  const [current, setCurrent] = useState<{ id: number | null; voiceId: string; voice: string; note: string } | null>(null);
  const mode = useEngine().mode;

  const abort = useRef<AbortController | null>(null);
  const studio = useRef<HTMLDivElement>(null);

  // ---- server info (retries until the server answers)
  useEffect(() => {
    let dead = false;
    let timer = 0;
    const load = () =>
      getInfo()
        .then((i) => {
          if (dead) return;
          setInfo(i);
          setOffline(false);
          setSpeaker((s) => s ?? i.speakers[0]?.speaker_id ?? null); // the user's own voice comes first
          setModel((m) => m || i.models[0].id);
        })
        .catch(() => {
          if (dead) return;
          setOffline(true);
          timer = window.setTimeout(load, 4000);
        });
    load();
    return () => {
      dead = true;
      clearTimeout(timer);
    };
  }, []);

  /** After a voice was added or removed. */
  const refreshVoices = useCallback(async () => {
    const i = await getInfo();
    setInfo(i);
    setSpeaker((s) => (i.speakers.some((x) => x.speaker_id === s) ? s : (i.speakers[0]?.speaker_id ?? null)));
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem("studio-params", JSON.stringify(params));
    } catch {
      /* ignore */
    }
  }, [params]);

  // space bar = play / pause (outside text fields)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.code !== "Space" || t.closest("textarea, input, button, [role=slider], [role=dialog], a")) return;
      const mode = engine.getState().mode;
      if (mode !== "ready" && mode !== "streaming") return;
      e.preventDefault();
      engine.toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const maxChars = info?.max_chars ?? 3000;

  const keep = (audio: ArrayBuffer, m: Metrics, duration: number, voiceId: string, voice: string, t: string) => {
    const id = Date.now();
    setHistory((h) => [{ id, text: t, voiceId, voice, duration, audio, took: m.total }, ...h].slice(0, 12));
    setCurrent({ id, voiceId, voice, note: `Made in ${m.total.toFixed(1)} s` });
  };

  const generate = async () => {
    if (busy) return;
    const t = bare(text).trim();
    if (!t) return push("info", "Write something first");
    if (t.length > maxChars) return push("error", `That is too long. The limit is ${maxChars} characters.`);
    if (!info) return push("error", "The model is still loading");
    const voice = info.speakers.find((s) => s.speaker_id === speaker);
    if (!voice) return push("info", "Choose a voice");

    stopPreview();
    audioContext(); // unlock audio inside the click gesture
    const req: SynthRequest = { text: t, language, speaker: voice.speaker_id, model, ...params, tashkeel: params.tashkeel && info.tashkeel };
    setBusy(true);
    setCurrent({ id: null, voiceId: voice.speaker_id, voice: voice.name, note: "Generating" });
    engine.setLoading();

    if (!live) {
      try {
        const { audio, metrics } = await synthesize(req);
        await engine.load(audio);
        keep(audio, metrics, metrics.audio, voice.speaker_id, voice.name, t);
      } catch (e) {
        engine.reset();
        push("error", (e as Error).message);
      } finally {
        setBusy(false);
      }
      return;
    }

    const ac = new AbortController();
    abort.current = ac;
    const parts: ArrayBuffer[] = [];
    let last: Metrics | null = null;
    try {
      for await (const { audio, metrics } of streamSynth(req, ac.signal)) {
        if (!parts.length) engine.beginStream();
        parts.push(audio);
        last = metrics;
        await engine.pushChunk(audio);
      }
      engine.endStream({ cancelled: ac.signal.aborted });
      if (!parts.length) {
        if (!ac.signal.aborted) throw new Error("The server sent no audio");
        engine.reset();
        return;
      }
      // keep a stitched copy in the history
      const decoded = await Promise.all(parts.map(decode));
      const sr = decoded[0].sampleRate;
      const all = concat(decoded.map(mono));
      keep(await encodeWav(all, sr).arrayBuffer(), last!, all.length / sr, voice.speaker_id, voice.name, t);
    } catch (e) {
      engine.endStream({ cancelled: true });
      if (!parts.length) engine.reset();
      push("error", (e as Error).message);
    } finally {
      abort.current = null;
      setBusy(false);
    }
  };

  const stop = () => {
    abort.current?.abort();
    engine.endStream({ cancelled: true });
  };

  const replay = async (h: Item) => {
    if (busy) return;
    stopPreview();
    setCurrent({ id: h.id, voiceId: h.voiceId, voice: h.voice, note: `Made in ${h.took.toFixed(1)} s` });
    await engine.load(h.audio);
  };

  const download = (h: Item) => {
    const url = URL.createObjectURL(new Blob([h.audio], { type: "audio/wav" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `darija-studio-${h.id}.wav`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const status = offline ? "Offline, retrying" : !info ? "Connecting" : info.mock ? "Preview, no model" : info.device.startsWith("cuda") ? "GPU ready" : "Running on CPU, slow";

  return (
    <>
      <div className="shell">
        <header className="nav">
          <a className="wordmark" href="./">
            Darija Studio
          </a>
          <span className="mono status">
            <i data-on={(!!info && !offline) || undefined} />
            {status}
          </span>
          <button className="pill solid" onClick={() => setCloning(true)} disabled={!info}>
            Clone your voice
          </button>
        </header>

        <section className="hero">
          <h1>
            Your voice,
            <br />
            in Darija and English
          </h1>
          <div>
            <p>Record yourself once. Then write a script, mix in all the English you want, and hear yourself read it.</p>
            <button className="pill solid" onClick={() => studio.current?.scrollIntoView({ behavior: "smooth" })}>
              Write a script
            </button>
            <button className="pill outline" onClick={() => setCloning(true)} disabled={!info}>
              Clone your voice
            </button>
          </div>
        </section>

        <section className="panel" aria-label="Voices">
          <VoiceRow
            speakers={info?.speakers ?? []}
            selected={speaker}
            onSelect={setSpeaker}
            onClone={() => info && setCloning(true)}
            onDeleted={() => void refreshVoices()}
            onToast={push}
          />
        </section>

        <div className="studio" ref={studio}>
          <Editor
            text={text}
            onText={setText}
            language={language}
            onLanguage={setLanguage}
            maxChars={maxChars}
            examples={info?.examples[language] ?? []}
            canTashkeel={!!info?.tashkeel}
            busy={busy}
            canStop={live}
            ready={!!info}
            onGenerate={() => void generate()}
            onStop={stop}
            onToast={push}
          />
          <Settings info={info} model={model} onModel={setModel} value={params} onChange={setParams} live={live} onLive={setLive} />
        </div>

        {history.length > 0 && (
          <section className="history">
            <h2>History</h2>
            <ol>
              {history.map((h) => (
                <li key={h.id} aria-current={h.id === current?.id || undefined}>
                  <button className="history-play" onClick={() => void replay(h)} disabled={busy} aria-label={`Play: ${h.text.slice(0, 60)}`}>
                    <Sphere id={h.voiceId} size={36}>
                      <Play size={12} fill="currentColor" />
                    </Sphere>
                    <span dir={direction(h.text)}>{h.text}</span>
                    <small dir="auto">{h.voice}</small>
                    <small className="mono">{formatTime(h.duration)}</small>
                  </button>
                  <button className="round" onClick={() => download(h)} aria-label="Download">
                    <Download size={15} />
                  </button>
                </li>
              ))}
            </ol>
          </section>
        )}

        <footer className="footer">
          <span>
            Built on <a href="https://github.com/k2-fsa/OmniVoice">OmniVoice</a> and <a href="https://github.com/MohammedAly22/VoiceTuT-TTS">VoiceTuT-TTS</a>
          </span>
          <span>VoxCPM2 is free for any use. OmniVoice and Lahgtna are for non-commercial use</span>
        </footer>
      </div>

      <AnimatePresence>
        {mode !== "empty" && current && <Player key="player" voiceId={current.voiceId} voiceName={current.voice} note={current.note} />}
      </AnimatePresence>

      <AnimatePresence>
        {cloning && (
          <Clone
            canClean={!!info?.cleaning}
            onClose={() => setCloning(false)}
            onToast={push}
            onSaved={(id) => {
              setCloning(false);
              push("ok", "Your voice is ready");
              void refreshVoices().then(() => setSpeaker(id));
            }}
          />
        )}
      </AnimatePresence>

      <div className="toasts" aria-live="polite">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div key={t.id} layout className="toast" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }}>
              {t.kind === "error" ? <AlertCircle size={16} /> : t.kind === "ok" ? <CheckCircle2 size={16} /> : <InfoIcon size={16} />}
              <span dir="auto">{t.text}</span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </>
  );
}
