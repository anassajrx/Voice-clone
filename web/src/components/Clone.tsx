import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Check, Mic, Pause, Play, RotateCcw, Square, Upload, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { saveVoice, type NewClip } from "../api";
import { formatTime, joinClips, toReferenceWav } from "../audio";
import { TAKES, type ClipKey } from "../data";
import { stopPreview } from "../hooks";
import { useRecorder } from "../recorder";
import Sphere from "./Sphere";
import { Tabs } from "./ui";

const MAX_PHRASE = 15;
const MAX_FILE = 20;

interface Piece {
  wav: Blob;
  duration: number;
}
/** What was recorded for one take: its phrases, or one uploaded file. */
interface Recorded {
  phrases: (Piece | undefined)[];
  file?: Piece & { name: string; text: string };
}

const complete = (r: Recorded | undefined, count: number) => !!r && (!!r.file || Array.from({ length: count }, (_, i) => r.phrases[i]).every(Boolean));

export default function Clone({
  onClose,
  onSaved,
  onToast,
}: {
  onClose: () => void;
  onSaved: (id: string) => void;
  onToast: (kind: "error" | "info" | "ok", text: string) => void;
}) {
  const [step, setStep] = useState(0); // a take, or TAKES.length for the last page
  const [phrase, setPhrase] = useState(0);
  const [takes, setTakes] = useState<Partial<Record<ClipKey, Recorded>>>({});
  const [name, setName] = useState("My voice");
  const [gender, setGender] = useState<"male" | "female">("male");
  const [saving, setSaving] = useState(false);
  const [playing, setPlaying] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const dialog = useRef<HTMLDivElement>(null);

  const last = step === TAKES.length;
  const take = TAKES[Math.min(step, TAKES.length - 1)];
  const rec = takes[take.key];
  const piece = rec?.phrases[phrase];
  const dirty = Object.keys(takes).length > 0;

  const put = (key: ClipKey, change: (r: Recorded) => Recorded) => setTakes((t) => ({ ...t, [key]: change(t[key] ?? { phrases: [] }) }));

  const hush = () => {
    player.current?.pause();
    setPlaying(false);
  };

  const accept = async (blob: Blob) => {
    try {
      const { wav, duration } = await toReferenceWav(blob, MAX_PHRASE);
      if (duration < 1.5) return onToast("error", "That was too short. Read the whole sentence.");
      put(take.key, (r) => {
        const phrases = [...r.phrases];
        phrases[phrase] = { wav, duration };
        return { phrases };
      });
    } catch {
      onToast("error", "That recording could not be read. Try again.");
    }
  };
  const denied = useCallback(() => onToast("error", "Allow the microphone in your browser, then try again"), [onToast]);
  const mic = useRecorder((b) => void accept(b), denied, MAX_PHRASE);

  const upload = async (f: File) => {
    try {
      const { wav, duration } = await toReferenceWav(f, MAX_FILE);
      if (duration < 3) return onToast("error", "That file is too short. It needs at least 3 seconds of speech.");
      put(take.key, () => ({ phrases: [], file: { wav, duration, name: f.name, text: "" } }));
    } catch {
      onToast("error", "That file could not be read. Try a wav or mp3.");
    }
  };

  const leave = useCallback(() => {
    if (saving) return;
    if (!dirty || window.confirm("Close without saving this voice?")) onClose();
  }, [dirty, saving, onClose]);

  useEffect(() => {
    stopPreview();
    dialog.current?.focus();
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = before;
      player.current?.pause();
    };
  }, []);

  const listen = (p: Piece) => {
    if (playing) return hush();
    player.current ??= new Audio();
    const el = player.current;
    const url = URL.createObjectURL(p.wav);
    el.onpause = () => {
      setPlaying(false);
      URL.revokeObjectURL(url);
    };
    el.src = url;
    void el.play().then(() => setPlaying(true));
  };

  const go = (s: number) => {
    hush();
    setStep(s);
    setPhrase(0);
  };
  const next = () => {
    hush();
    if (!rec?.file && phrase < take.phrases.length - 1) setPhrase(phrase + 1);
    else go(step + 1);
  };
  const back = () => {
    hush();
    if (phrase > 0) setPhrase(phrase - 1);
    else if (step > 0) go(step - 1);
  };

  const save = async () => {
    setSaving(true);
    try {
      const clips: NewClip[] = [];
      for (const t of TAKES) {
        const r = takes[t.key];
        if (!r || !complete(r, t.phrases.length)) continue;
        if (r.file) clips.push({ key: t.key, wav: r.file.wav, text: r.file.text.trim() });
        else clips.push({ key: t.key, wav: await joinClips(r.phrases.map((p) => p!.wav)), text: t.phrases.join(" ") });
      }
      onSaved(await saveVoice(name.trim() || "My voice", gender, clips));
    } catch (e) {
      onToast("error", (e as Error).message);
      setSaving(false);
    }
  };

  const ready = !!piece || !!rec?.file;
  const missing = TAKES.filter((t) => !t.optional && !complete(takes[t.key], t.phrases.length));

  return (
    <motion.div className="clone-veil" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
      <div className="clone" role="dialog" aria-modal="true" aria-label="Clone your voice" tabIndex={-1} ref={dialog} onKeyDown={(e) => e.key === "Escape" && leave()}>
        <header className="clone-top">
          <nav className="steps" aria-label="Recordings">
            {TAKES.map((t, i) => (
              <button key={t.key} aria-current={i === step ? "step" : undefined} disabled={mic.on || saving} onClick={() => go(i)}>
                {complete(takes[t.key], t.phrases.length) && <Check size={13} />}
                {t.title}
                {t.optional && <small>optional</small>}
              </button>
            ))}
            <button aria-current={last ? "step" : undefined} disabled={mic.on || saving} onClick={() => go(TAKES.length)}>
              Save
            </button>
          </nav>
          <button className="round" onClick={leave} aria-label="Close">
            <X size={17} />
          </button>
        </header>

        {!last ? (
          <div className="clone-body">
            <Sphere id="clone" size="clamp(120px, 24vh, 208px)" active={mic.on || playing} level={mic.level}>
              <button className="sphere-btn" onClick={() => (mic.on ? mic.stop() : (hush(), void mic.start()))} aria-label={mic.on ? "Stop recording" : "Record"} disabled={!!rec?.file}>
                {mic.on ? <Square size={18} fill="currentColor" /> : piece ? <RotateCcw size={20} /> : <Mic size={20} />}
              </button>
            </Sphere>
            <p className="clone-hint" aria-live="polite">
              {mic.on ? (
                <span className="mono">{formatTime(mic.seconds)} · press to stop</span>
              ) : rec?.file ? (
                "Using your file"
              ) : piece ? (
                "Good. Listen, record again, or go on"
              ) : (
                "Press, then read this aloud"
              )}
            </p>

            {rec?.file ? (
              <div className="clone-file">
                <b dir="auto">{rec.file.name}</b>
                <label>
                  What is said in it
                  <textarea
                    dir="auto"
                    rows={3}
                    value={rec.file.text}
                    placeholder="Leave empty to have it written for you. Typing it yourself is more exact."
                    onChange={(e) => {
                      const text = e.target.value;
                      put(take.key, (r) => ({ ...r, file: { ...r.file!, text } }));
                    }}
                  />
                </label>
              </div>
            ) : (
              <AnimatePresence mode="wait" initial={false}>
                <motion.p
                  key={`${step}-${phrase}`}
                  className="clone-phrase"
                  dir="auto"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.16 }}
                >
                  {take.phrases[phrase]}
                </motion.p>
              </AnimatePresence>
            )}

            <p className="clone-how">{take.how}</p>
            <div className="clone-tools">
              {ready && (
                <button className="pill outline" onClick={() => listen(rec?.file ?? piece!)} disabled={mic.on}>
                  {playing ? <Pause size={13} fill="currentColor" /> : <Play size={13} fill="currentColor" />}
                  {playing ? "Pause" : "Listen"}
                </button>
              )}
              {rec?.file ? (
                <button className="text-btn" onClick={() => (hush(), setTakes(({ [take.key]: _, ...rest }) => rest))}>
                  Record instead
                </button>
              ) : (
                <button className="text-btn" onClick={() => file.current?.click()} disabled={mic.on}>
                  <Upload size={14} />
                  Upload audio instead
                </button>
              )}
              <input
                ref={file}
                type="file"
                accept="audio/*,video/mp4"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void upload(f);
                  e.target.value = "";
                }}
              />
            </div>
          </div>
        ) : (
          <div className="clone-body">
            <Sphere id="clone" size="clamp(110px, 20vh, 168px)" active={saving} />
            <h2>{missing.length ? "One more thing" : "Name your voice"}</h2>
            {missing.length ? (
              <>
                <p className="clone-how">Your voice still needs its {missing.map((t) => t.title).join(" and ")} recording.</p>
                <button className="pill solid" onClick={() => go(TAKES.indexOf(missing[0]))}>
                  Record {missing[0].title}
                </button>
              </>
            ) : (
              <div className="clone-form">
                <input dir="auto" value={name} maxLength={40} aria-label="Name" onChange={(e) => setName(e.target.value)} />
                <Tabs
                  full
                  label="Voice"
                  value={gender}
                  onChange={setGender}
                  options={[
                    { value: "male", label: "Male" },
                    { value: "female", label: "Female" },
                  ]}
                />
                <p className="clone-how">Add only your own voice, or one you have permission to use.</p>
              </div>
            )}
          </div>
        )}

        <footer className="clone-foot">
          <button className="pill outline" onClick={back} disabled={mic.on || saving || (step === 0 && phrase === 0)}>
            <ArrowLeft size={14} />
            Back
          </button>
          {!last && !rec?.file && (
            <span className="dots" aria-label={`Sentence ${phrase + 1} of ${take.phrases.length}`}>
              {take.phrases.map((_, i) => (
                <i key={i} data-on={i === phrase || undefined} data-done={!!rec?.phrases[i] || undefined} />
              ))}
            </span>
          )}
          {last ? (
            <button className="pill solid" onClick={() => void save()} disabled={saving || missing.length > 0}>
              {saving && <span className="spinner" />}
              {saving ? "Saving" : "Save voice"}
            </button>
          ) : (
            <button className={`pill ${ready ? "solid" : "outline"}`} onClick={ready ? next : () => go(step + 1)} disabled={mic.on || (!ready && !take.optional)}>
              {ready ? "Next" : take.optional ? "Skip" : "Next"}
            </button>
          )}
        </footer>
      </div>
    </motion.div>
  );
}
