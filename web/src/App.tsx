import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, Info as InfoIcon, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { getInfo, streamSynth, synthesize, type Info, type Language, type Metrics, type SynthRequest } from "./api";
import { audioContext, concat, decode, encodeWav, engine, mono } from "./audio";
import Editor, { type EditorHandle } from "./components/Editor";
import { Header, Hero } from "./components/Header";
import Output, { type HistoryItem, type RunState } from "./components/Output";
import Settings, { DEFAULT_PARAMS, type Params } from "./components/Settings";
import { Segmented } from "./components/ui";
import Voices from "./components/Voices";
import { stopPreview, useToasts } from "./hooks";

type GenMode = "generate" | "stream";

const FIRST_TEXT = "بصراحة، هاد الفكرة عجباتني بزاف، وغادي نبداو نخدمو عليها من غدا.";

function loadParams(): Params {
  try {
    const p = JSON.parse(localStorage.getItem("studio-params") || "null");
    if (p && typeof p.numStep === "number") return { ...DEFAULT_PARAMS, ...p };
  } catch {
    /* ignore */
  }
  return DEFAULT_PARAMS;
}

export default function App() {
  const { toasts, push } = useToasts();

  const [info, setInfo] = useState<Info | null>(null);
  const [offline, setOffline] = useState(false);

  const [text, setText] = useState(FIRST_TEXT);
  const [language, setLanguage] = useState<Language>("ary");
  const [speaker, setSpeaker] = useState<string | null>(null);
  const [model, setModel] = useState("");
  const [params, setParams] = useState<Params>(loadParams);
  const [genMode, setGenMode] = useState<GenMode>("generate");

  const [run, setRun] = useState<RunState>("idle");
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [voiceLabel, setVoiceLabel] = useState("");

  const abort = useRef<AbortController | null>(null);
  const editor = useRef<EditorHandle>(null);
  const editorWrap = useRef<HTMLDivElement>(null);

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
      if (e.code !== "Space" || t.closest("textarea, input, button, [role=slider], [role=option], a")) return;
      const mode = engine.getState().mode;
      if (mode !== "ready" && mode !== "streaming") return;
      e.preventDefault();
      engine.toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const busy = run === "busy";
  const maxChars = info?.max_chars ?? 3000;

  const addHistory = (audio: ArrayBuffer, m: Metrics, duration: number, voice: string, t: string) => {
    const id = Date.now();
    setHistory((h) => [{ id, text: t, voice, duration, audio, metrics: m }, ...h].slice(0, 6));
    setCurrentId(id);
  };

  const generate = async () => {
    if (busy) return;
    const t = text.trim();
    if (!t) return push("info", "كتب شي نص هو الأول");
    if (t.length > maxChars) return push("error", `النص طويل بزاف، الحد هو ${maxChars} حرف`);
    if (!info) return push("error", "الموديل باقي كيتحل، تسنى شوية");
    if (!speaker) return push("info", "ختار شي صوت");

    stopPreview();
    audioContext(); // unlock audio inside the click gesture
    const req: SynthRequest = { text: t, language, speaker, model, ...params };
    const voice = info.speakers.find((s) => s.speaker_id === speaker)?.name ?? "";
    setRun("busy");
    setMetrics(null);
    setVoiceLabel(voice);

    if (genMode === "generate") {
      engine.setLoading();
      try {
        const { audio, metrics: m } = await synthesize(req);
        await engine.load(audio);
        setMetrics(m);
        addHistory(audio, m, m.audio, voice, t);
        setRun("ready");
      } catch (e) {
        engine.reset();
        setRun("error");
        push("error", (e as Error).message);
      }
      return;
    }

    // streaming
    const ac = new AbortController();
    abort.current = ac;
    const parts: ArrayBuffer[] = [];
    let last: Metrics | null = null;
    engine.setLoading();
    try {
      let first = true;
      for await (const { audio, metrics: m } of streamSynth(req, ac.signal)) {
        if (first) {
          engine.beginStream();
          first = false;
        }
        parts.push(audio);
        last = m;
        setMetrics(m);
        await engine.pushChunk(audio);
      }
      engine.endStream({ cancelled: ac.signal.aborted });
      if (!parts.length) {
        if (!ac.signal.aborted) throw new Error("ما رجع حتى صوت من السيرفر");
        engine.reset();
        setRun("idle");
        return;
      }
      setRun(ac.signal.aborted ? "idle" : "ready");
      // keep a stitched copy in the history list
      const decoded = await Promise.all(parts.map(decode));
      const sr = decoded[0].sampleRate;
      const all = concat(decoded.map(mono));
      const wav = await encodeWav(all, sr).arrayBuffer();
      addHistory(wav, last!, all.length / sr, voice, t);
    } catch (e) {
      engine.endStream({ cancelled: true });
      if (!parts.length) engine.reset();
      setRun("error");
      push("error", (e as Error).message);
    } finally {
      abort.current = null;
    }
  };

  const stop = () => {
    abort.current?.abort();
    engine.endStream({ cancelled: true });
  };

  const pick = async (h: HistoryItem) => {
    stopPreview();
    setCurrentId(h.id);
    setMetrics(h.metrics);
    setVoiceLabel(h.voice);
    setRun("ready");
    await engine.load(h.audio);
  };

  const busyLabel = genMode === "stream" ? "كتوجد الجملة الأولى…" : "كيوجد الصوت…";

  return (
    <>
      <Header info={info} offline={offline} />
      <div className="shell">
        <Hero />

        <motion.div className="layout" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, delay: 0.25 }}>
          <main className="col" ref={editorWrap} style={{ scrollMarginTop: 90 }}>
            <Editor
              ref={editor}
              text={text}
              onText={setText}
              language={language}
              onLanguage={setLanguage}
              maxChars={maxChars}
              examples={info?.examples[language] ?? [FIRST_TEXT]}
              onSubmit={generate}
              onToast={push}
            />

            <div className="gen-bar">
              <Segmented
                label="كيفاش يخرج الصوت"
                value={genMode}
                onChange={setGenMode}
                options={[
                  { value: "generate", label: "كامل" },
                  { value: "stream", label: "جملة بجملة" },
                ]}
              />
              <AnimatePresence mode="wait" initial={false}>
                {busy && genMode === "stream" ? (
                  <motion.button key="stop" className="btn" onClick={stop} initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }}>
                    <Square size={14} fill="currentColor" />
                    وقف
                  </motion.button>
                ) : null}
              </AnimatePresence>
              <button className="btn aurora" onClick={generate} disabled={busy || !info}>
                {busy && <span className="spinner" />}
                {busy ? "كيوجد…" : "سمع الصوت"}
              </button>
            </div>

            <Output
              run={run}
              busyLabel={busyLabel}
              metrics={metrics}
              voiceLabel={voiceLabel}
              history={history}
              currentId={currentId}
              onPick={pick}
            />
          </main>

          <aside className="col side">
            <Voices speakers={info?.speakers ?? []} speaker={speaker} onSpeaker={setSpeaker} onChanged={refreshVoices} onToast={push} />
            <Settings models={info?.models ?? []} model={model} onModel={setModel} value={params} onChange={setParams} />
          </aside>
        </motion.div>

      </div>

      <footer className="footer">
        <p className="giant" aria-hidden>
          دارجة
        </p>
        <p>
          مبني على <a href="https://github.com/k2-fsa/OmniVoice">OmniVoice</a> و <a href="https://github.com/MohammedAly22/VoiceTuT-TTS">VoiceTuT-TTS</a>. الموديلات للاستعمال غير التجاري.
        </p>
      </footer>

      <div className="toasts" aria-live="polite">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              layout
              className={`toast ${t.kind}`}
              initial={{ opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.96 }}
            >
              {t.kind === "error" ? <AlertCircle size={17} /> : t.kind === "ok" ? <CheckCircle2 size={17} /> : <InfoIcon size={17} />}
              <span>{t.text}</span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </>
  );
}
