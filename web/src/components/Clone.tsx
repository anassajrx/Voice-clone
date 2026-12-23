import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Check, Mic, Pause, Play, RotateCcw, Square, Upload, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { cleanRecording, saveVoice, type NewClip } from "../api";
import { formatTime, joinClips, toReferenceWav } from "../audio";
import { direction } from "../bidi";
import { TONE_TAKES, VOICE_TAKES, type ClipKey, type Take } from "../data";
import { stopPreview } from "../hooks";
import { useRecorder } from "../recorder";
import Sphere from "./Sphere";
import { Tabs } from "./ui";

const MAX_PHRASE = 15;
const MAX_FILE = 12; // two of these together are what the model can use

interface Piece {
  raw: Blob;
  duration: number;
  cleaning: Promise<Blob | null>; // null: could not be cleaned
  cleaned?: Blob | null; // undefined: not ready yet
}
type FilePiece = Piece & { name: string; text: string };

const ALL_TAKES = [...VOICE_TAKES, ...TONE_TAKES];
type View = Take["id"] | "tones" | "save";
const PAGES: { id: View; title: string }[] = [...VOICE_TAKES.map((t) => ({ id: t.id, title: t.title })), { id: "tones", title: "Tones" }, { id: "save", title: "Save" }];

export default function Clone({
  canClean,
  onClose,
  onSaved,
  onToast,
}: {
  canClean: boolean;
  onClose: () => void;
  onSaved: (id: string) => void;
  onToast: (kind: "error" | "info" | "ok", text: string) => void;
}) {
  const [view, setView] = useState<View>("ary");
  const [phrase, setPhrase] = useState(0);
  const [pieces, setPieces] = useState<Record<string, Piece>>({}); // "<take>-<phrase>"
  const [files, setFiles] = useState<Partial<Record<ClipKey, FilePiece>>>({}); // uploads, in place of the phrases
  const [clean, setClean] = useState(true);
  const [name, setName] = useState("My voice");
  const [gender, setGender] = useState<"male" | "female">("male");
  const [saving, setSaving] = useState(false);
  const [playing, setPlaying] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const dialog = useRef<HTMLDivElement>(null);

  const take = ALL_TAKES.find((t) => t.id === view) ?? VOICE_TAKES[0];
  const inTone = TONE_TAKES.includes(take) && view === take.id;
  const page = inTone ? "tones" : view;
  const slot = `${take.id}-${phrase}`;
  const key = take.phrases[Math.min(phrase, take.phrases.length - 1)].key;
  const upload = files[key];
  const piece = upload ?? pieces[slot];
  const dirty = Object.keys(pieces).length + Object.keys(files).length > 0;
  const useClean = canClean && clean;

  /** The recordings of one clip, or null while some are missing. */
  const clipOf = (t: Take, k: ClipKey): Piece[] | null => {
    if (files[k]) return [files[k]!];
    const all = t.phrases.flatMap((p, i) => (p.key === k ? [pieces[`${t.id}-${i}`]] : []));
    return all.every(Boolean) ? all : null;
  };
  const keysOf = (t: Take) => [...new Set(t.phrases.map((p) => p.key))];
  const doneIn = (t: Take) => keysOf(t).filter((k) => clipOf(t, k)).length;

  const hush = () => {
    player.current?.pause();
    setPlaying(false);
  };

  const startCleaning = (raw: Blob, put: (cleaned: Blob | null) => void): Promise<Blob | null> => {
    if (!canClean) return Promise.resolve(null);
    const job = cleanRecording(raw).catch((e) => {
      onToast("error", (e as Error).message);
      return null;
    });
    void job.then(put);
    return job;
  };

  const accept = async (blob: Blob) => {
    try {
      const { wav, duration } = await toReferenceWav(blob, MAX_PHRASE);
      if (duration < 1.5) return onToast("error", "That was too short. Read the whole sentence.");
      const cleaning = startCleaning(wav, (cleaned) => setPieces((all) => (all[slot]?.raw === wav ? { ...all, [slot]: { ...all[slot], cleaned } } : all)));
      setPieces((all) => ({ ...all, [slot]: { raw: wav, duration, cleaning } }));
    } catch {
      onToast("error", "That recording could not be read. Try again.");
    }
  };
  const denied = useCallback(() => onToast("error", "Allow the microphone in your browser, then try again"), [onToast]);
  const mic = useRecorder((b) => void accept(b), denied, MAX_PHRASE);

  const addFile = async (f: File) => {
    try {
      const { wav, duration } = await toReferenceWav(f, MAX_FILE);
      if (duration < 3) return onToast("error", "That file is too short. It needs at least 3 seconds of speech.");
      const cleaning = startCleaning(wav, (cleaned) => setFiles((all) => (all[key]?.raw === wav ? { ...all, [key]: { ...all[key]!, cleaned } } : all)));
      setFiles((all) => ({ ...all, [key]: { raw: wav, duration, cleaning, name: f.name, text: "" } }));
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

  // The list of recordings is wider than the window: keep the current one in sight.
  useEffect(() => {
    dialog.current?.querySelector('.steps [aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [page]);

  const waiting = useClean && !!piece && piece.cleaned === undefined;
  const listen = (p: Piece) => {
    if (playing) return hush();
    player.current ??= new Audio();
    const el = player.current;
    const url = URL.createObjectURL((useClean && p.cleaned) || p.raw);
    el.onpause = () => {
      setPlaying(false);
      URL.revokeObjectURL(url);
    };
    el.src = url;
    void el.play().then(() => setPlaying(true));
  };

  const go = (v: View) => {
    hush();
    setView(v);
    setPhrase(0);
  };
  const at = PAGES.findIndex((p) => p.id === page);
  const lastPhrase = phrase === take.phrases.length - 1 || (!inTone && !!upload);
  const next = () => {
    hush();
    if (view !== "tones" && !lastPhrase) setPhrase(phrase + 1);
    else go(inTone ? "tones" : PAGES[at + 1].id);
  };
  const back = () => {
    hush();
    if (view !== "tones" && view !== "save" && phrase > 0) setPhrase(phrase - 1);
    else go(inTone ? "tones" : PAGES[at - 1].id);
  };

  const save = async () => {
    setSaving(true);
    try {
      const clips: NewClip[] = [];
      for (const t of ALL_TAKES)
        for (const k of keysOf(t)) {
          const parts = clipOf(t, k);
          if (!parts) continue;
          const wavs = await Promise.all(parts.map(async (p) => (useClean && (await p.cleaning)) || p.raw));
          if (files[k]) {
            clips.push({ key: k, wav: wavs[0], text: files[k]!.text.trim() });
            continue;
          }
          const said = t.phrases.filter((p) => p.key === k).map((p) => p.text);
          const { wav, ends } = await joinClips(wavs);
          clips.push({ key: k, wav, text: said.join(" "), parts: ends.map((end, i) => [end, said[i]]) });
        }
      onSaved(await saveVoice(name.trim() || "My voice", gender, clips));
    } catch (e) {
      onToast("error", (e as Error).message);
      setSaving(false);
    }
  };

  const missing = VOICE_TAKES.filter((t) => !doneIn(t));
  const recording = view !== "tones" && view !== "save";
  const text = take.phrases[Math.min(phrase, take.phrases.length - 1)].text;

  return (
    <motion.div className="clone-veil" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
      <div className="clone" role="dialog" aria-modal="true" aria-label="Clone your voice" tabIndex={-1} ref={dialog} onKeyDown={(e) => e.key === "Escape" && leave()}>
        <header className="clone-top">
          <nav className="steps" aria-label="Recordings">
            {PAGES.map((p) => {
              const done = p.id === "tones" ? TONE_TAKES.some(doneIn) : VOICE_TAKES.some((t) => t.id === p.id && doneIn(t));
              return (
                <button key={p.id} aria-current={p.id === page ? "step" : undefined} disabled={mic.on || saving} onClick={() => go(p.id)}>
                  {done && <Check size={13} />}
                  {p.title}
                </button>
              );
            })}
          </nav>
          <button className="round" onClick={leave} aria-label="Close">
            <X size={17} />
          </button>
        </header>

        {view === "tones" ? (
          <div className="clone-body">
            <h2>Record your tones</h2>
            <p className="clone-how">
              Each one takes two sentences, one in Darija and one in English. Pick the ones you use, or skip them all. For the smoothest result, keep the same place and the same distance from the microphone.
            </p>
            <div className="tone-grid">
              {TONE_TAKES.map((t) => {
                const done = doneIn(t);
                return (
                  <button key={t.id} onClick={() => go(t.id)} title={t.how}>
                    <Sphere id={t.id} size={26} />
                    {t.title}
                    {done === 2 ? <Check size={15} aria-label="recorded" /> : done === 1 ? <small>1 of 2</small> : null}
                  </button>
                );
              })}
            </div>
          </div>
        ) : recording ? (
          <div className="clone-body">
            <Sphere id="clone" size="clamp(120px, 24vh, 208px)" active={mic.on || playing} level={mic.level}>
              <button className="sphere-btn" onClick={() => (mic.on ? mic.stop() : (hush(), void mic.start()))} aria-label={mic.on ? "Stop recording" : "Record"} disabled={!!upload}>
                {mic.on ? <Square size={18} fill="currentColor" /> : piece ? <RotateCcw size={20} /> : <Mic size={20} />}
              </button>
            </Sphere>
            <p className="clone-hint" aria-live="polite">
              {mic.on ? (
                <span className="mono">{formatTime(mic.seconds)} · press to stop</span>
              ) : waiting ? (
                <>
                  <span className="spinner" /> Cleaning the sound…
                </>
              ) : upload ? (
                "Using your file"
              ) : piece ? (
                "Good. Listen, record again, or go on"
              ) : (
                "Press, then read this aloud"
              )}
            </p>

            {upload ? (
              <div className="clone-file">
                <b dir="auto">{upload.name}</b>
                <label>
                  What is said in it
                  <textarea
                    dir="auto"
                    rows={3}
                    value={upload.text}
                    placeholder="Leave empty to have it written for you. Only the first 12 seconds are used."
                    onChange={(e) => {
                      const text = e.target.value;
                      setFiles((all) => ({ ...all, [key]: { ...all[key]!, text } }));
                    }}
                  />
                </label>
              </div>
            ) : (
              <AnimatePresence mode="wait" initial={false}>
                <motion.p
                  key={slot}
                  className="clone-phrase"
                  dir={direction(text)}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.16 }}
                >
                  {text.split(/(\[[^\]]+\])/).map((part, i) =>
                    part.startsWith("[") ? <mark key={i}>{part.includes("laughter") ? "laugh" : part.slice(1, -1)}</mark> : part,
                  )}
                </motion.p>
              </AnimatePresence>
            )}

            <p className="clone-how">
              {inTone && <b>{take.title}. </b>}
              {take.how}
            </p>
            <div className="clone-tools">
              {piece && (
                <button className="pill outline" onClick={() => listen(piece)} disabled={mic.on || waiting}>
                  {playing ? <Pause size={13} fill="currentColor" /> : <Play size={13} fill="currentColor" />}
                  {playing ? "Pause" : "Listen"}
                </button>
              )}
              {canClean && piece && (
                <button className="switch-row" role="switch" aria-checked={clean} onClick={() => (hush(), setClean(!clean))}>
                  <span className="switch" aria-hidden>
                    <motion.i animate={{ x: clean ? 16 : 0 }} transition={{ duration: 0.15 }} />
                  </span>
                  Clean sound
                </button>
              )}
              {upload ? (
                <button className="text-btn" onClick={() => (hush(), setFiles(({ [key]: _, ...rest }) => rest))}>
                  Record instead
                </button>
              ) : (
                <button className="text-btn" onClick={() => picker.current?.click()} disabled={mic.on}>
                  <Upload size={14} />
                  Upload audio instead
                </button>
              )}
              <input
                ref={picker}
                type="file"
                accept="audio/*,video/mp4"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void addFile(f);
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
                <button className="pill solid" onClick={() => go(missing[0].id)}>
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
          <button className="pill outline" onClick={back} disabled={mic.on || saving || (view === "ary" && phrase === 0)}>
            <ArrowLeft size={14} />
            Back
          </button>
          {recording && (inTone || !upload) && (
            <span className="dots" aria-label={`Sentence ${phrase + 1} of ${take.phrases.length}`}>
              {take.phrases.map((_, i) => (
                <i key={i} data-on={i === phrase || undefined} data-done={!!(pieces[`${take.id}-${i}`] ?? (inTone && files[take.phrases[i].key])) || undefined} />
              ))}
            </span>
          )}
          {view === "save" ? (
            <button className="pill solid" onClick={() => void save()} disabled={saving || missing.length > 0}>
              {saving && <span className="spinner" />}
              {saving ? "Saving" : "Save voice"}
            </button>
          ) : (
            <button className={`pill ${piece || view === "tones" ? "solid" : "outline"}`} onClick={next} disabled={mic.on || (recording && !piece && !inTone)}>
              {recording && !piece && inTone ? "Skip" : "Next"}
            </button>
          )}
        </footer>
      </div>
    </motion.div>
  );
}
