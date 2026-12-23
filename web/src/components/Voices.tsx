import { Mic, Pause, Play, Search, Square, Trash2, Upload, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { assetUrl, deleteVoice, saveVoice, type Speaker } from "../api";
import { formatTime, toReferenceWav } from "../audio";
import { READ_ME } from "../data";
import { stopPreview, usePreview } from "../hooks";
import { Eq, Segmented, VoiceOrb } from "./ui";

const MAX_SECONDS = 20;

type Toast = (kind: "error" | "info" | "ok", text: string) => void;

function VoiceList({
  speakers,
  selected,
  onSelect,
  onDeleted,
  onToast,
}: {
  speakers: Speaker[];
  selected: string | null;
  onSelect: (id: string) => void;
  onDeleted: () => void;
  onToast: Toast;
}) {
  const [q, setQ] = useState("");
  const [g, setG] = useState<"all" | "male" | "female">("all");
  const [asking, setAsking] = useState<string | null>(null); // the voice whose bin was pressed once
  const [playing, toggle] = usePreview();
  const list = useMemo(() => {
    const k = q.trim();
    return speakers.filter((s) => (g === "all" || s.gender === g) && (!k || s.name.includes(k) || s.tag.includes(k)));
  }, [speakers, q, g]);

  const remove = async (id: string) => {
    if (asking !== id) return setAsking(id);
    setAsking(null);
    try {
      await deleteVoice(id);
      onDeleted();
      onToast("ok", "تحيد الصوت");
    } catch (e) {
      onToast("error", (e as Error).message);
    }
  };

  return (
    <>
      <div className="search">
        <Search size={16} />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="قلب على شي صوت…" aria-label="قلب على شي صوت" />
      </div>
      <Segmented
        full
        label="النوع"
        value={g}
        onChange={setG}
        options={[
          { value: "all", label: `الكل (${speakers.length})` },
          { value: "male", label: "رجالي" },
          { value: "female", label: "نسائي" },
        ]}
      />
      <div className="voices" role="listbox" aria-label="الأصوات">
        {list.map((s) => (
          <div
            key={s.speaker_id}
            className="voice"
            role="option"
            aria-selected={s.speaker_id === selected}
            tabIndex={0}
            onClick={() => onSelect(s.speaker_id)}
            onKeyDown={(e) => {
              if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                e.preventDefault();
                onSelect(s.speaker_id);
              }
            }}
          >
            <VoiceOrb id={s.speaker_id} />
            <span className="voice-name">
              <b>{s.name}</b>
              <small>{s.tag}</small>
            </span>
            {s.mine && (
              <button
                className={`square${asking === s.speaker_id ? " sure" : ""}`}
                aria-label={asking === s.speaker_id ? `متأكد؟ حيد ${s.name}` : `حيد ${s.name}`}
                onBlur={() => setAsking(null)}
                onClick={(e) => {
                  e.stopPropagation();
                  void remove(s.speaker_id);
                }}
              >
                {asking === s.speaker_id ? "متأكد؟" : <Trash2 size={14} />}
              </button>
            )}
            <button
              className="square"
              aria-label={`سمع ${s.name}`}
              onClick={(e) => {
                e.stopPropagation();
                toggle(s.speaker_id, assetUrl(s.audio_url));
              }}
            >
              {playing === s.speaker_id ? <Eq /> : <Play size={13} fill="currentColor" />}
            </button>
          </div>
        ))}
        {!list.length && <p className="empty">ما لقينا حتى صوت بهاد السمية</p>}
      </div>
    </>
  );
}

interface Clip {
  wav: Blob;
  url: string;
  duration: number;
  peaks: Float32Array;
}

function AddVoice({ onSaved, onToast }: { onSaved: (id: string) => void; onToast: Toast }) {
  const file = useRef<HTMLInputElement>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [words, setWords] = useState("");
  const [name, setName] = useState("صوتي");
  const [gender, setGender] = useState<"male" | "female">("male");
  const [saving, setSaving] = useState(false);
  const [rec, setRec] = useState(false);
  const [secs, setSecs] = useState(0);
  const [levels, setLevels] = useState<number[]>(() => Array(36).fill(0.05));
  const [playing, setPlaying] = useState(false);
  const recRef = useRef<{ stop: () => void } | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);

  useEffect(
    () => () => {
      recRef.current?.stop();
      player.current?.pause();
    },
    [],
  );

  /** `readMe`: the clip is the on-screen text read aloud, so its words are already known. */
  const accept = async (blob: Blob, readMe: boolean) => {
    try {
      const { wav, duration, peaks } = await toReferenceWav(blob, MAX_SECONDS);
      if (duration < 3) return onToast("error", "التسجيل قصير بزاف، خاص 3 ثواني على الأقل");
      setClip({ wav, url: URL.createObjectURL(wav), duration, peaks });
      setWords(readMe ? READ_ME : "");
    } catch {
      onToast("error", "ما قدرناش نقراو هاد الملف، جرب wav ولا mp3");
    }
  };

  const startRec = async () => {
    stopPreview();
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true } });
    } catch {
      onToast("error", "خاصك تسمح للمتصفح يستعمل الميكرو");
      return;
    }
    const mr = new MediaRecorder(stream);
    const parts: Blob[] = [];
    const ac = new AudioContext();
    const an = ac.createAnalyser();
    an.fftSize = 256;
    ac.createMediaStreamSource(stream).connect(an);
    const buf = new Uint8Array(an.fftSize);
    const t0 = performance.now();
    let raf = 0;
    let last = 0;
    const tick = (t: number) => {
      const s = (t - t0) / 1000;
      if (t - last > 60) {
        last = t;
        an.getByteTimeDomainData(buf);
        let peak = 0;
        for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128);
        setLevels((l) => [...l.slice(1), Math.min(1, 0.06 + peak * 1.6)]);
        setSecs(s);
      }
      if (s >= MAX_SECONDS) stop();
      else raf = requestAnimationFrame(tick);
    };
    const stop = () => {
      cancelAnimationFrame(raf);
      if (mr.state !== "inactive") mr.stop();
    };
    mr.ondataavailable = (e) => e.data.size && parts.push(e.data);
    mr.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      void ac.close();
      setRec(false);
      recRef.current = null;
      if (parts.length) void accept(new Blob(parts, { type: mr.mimeType }), true);
    };
    recRef.current = { stop };
    mr.start();
    setSecs(0);
    setRec(true);
    raf = requestAnimationFrame(tick);
  };

  const togglePlay = () => {
    if (!clip) return;
    if (!player.current) {
      player.current = new Audio();
      player.current.onpause = () => setPlaying(false);
    }
    const p = player.current;
    if (playing) return p.pause();
    stopPreview();
    p.src = clip.url;
    void p.play().then(() => setPlaying(true));
  };

  const discard = () => {
    player.current?.pause();
    if (clip) URL.revokeObjectURL(clip.url);
    setClip(null);
  };

  const save = async () => {
    if (!clip || saving) return;
    setSaving(true);
    try {
      const id = await saveVoice(name, gender, clip.wav, words);
      discard();
      onToast("ok", "تحفظ الصوت، دابا تقدر تستعملو");
      onSaved(id);
    } catch (e) {
      onToast("error", (e as Error).message);
      setSaving(false);
    }
  };

  if (!clip)
    return (
      <>
        <p className="label">قرا هادشي بصوتك العادي، فبلاصة ساكتة</p>
        <p className="read-me">{READ_ME}</p>
        <div className="rec">
          <button className={`rec-btn${rec ? " on" : ""}`} onClick={() => (rec ? recRef.current?.stop() : void startRec())}>
            {rec ? <Square size={15} fill="currentColor" /> : <Mic size={17} />}
            {rec ? "سالي" : "سجل"}
          </button>
          {rec && (
            <>
              <span className="meter" aria-hidden>
                {levels.map((l, i) => (
                  <i key={i} style={{ height: `${l * 100}%` }} />
                ))}
              </span>
              <span className="num">{formatTime(secs)}</span>
            </>
          )}
        </div>
        <button className="upload" disabled={rec} onClick={() => file.current?.click()}>
          <Upload size={15} />
          ولا طلع تسجيل عندك، من 5 حتى ل 15 ثانية
        </button>
        <input
          ref={file}
          type="file"
          accept="audio/*"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void accept(f, false);
            e.target.value = "";
          }}
        />
        <p className="note">زيد غير صوتك، ولا صوت شي واحد عطاك الإذن.</p>
      </>
    );

  return (
    <>
      <div className="clip">
        <button className="square" onClick={togglePlay} aria-label={playing ? "وقف" : "سمع التسجيل"}>
          {playing ? <Pause size={13} fill="currentColor" /> : <Play size={13} fill="currentColor" />}
        </button>
        <span className="mini-wave" aria-hidden>
          {Array.from(clip.peaks)
            .filter((_, i) => i % 3 === 0)
            .map((p, i) => (
              <i key={i} style={{ height: `${Math.max(8, p * 100)}%` }} />
            ))}
        </span>
        <span className="num">{formatTime(clip.duration)}</span>
        <button className="square" onClick={discard} aria-label="عاود من الأول" disabled={saving}>
          <X size={15} />
        </button>
      </div>
      <label className="field">
        <span className="label">الكلام اللي كيتقال فالتسجيل</span>
        <textarea dir="auto" value={words} onChange={(e) => setWords(e.target.value)} placeholder="خليه خاوي ويتكتب بوحدو. إلا كتبتيه نتا، الصوت كيخرج حسن." />
      </label>
      <label className="field">
        <span className="label">سمية الصوت</span>
        <input dir="auto" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
      </label>
      <Segmented
        full
        label="النوع"
        value={gender}
        onChange={setGender}
        options={[
          { value: "male", label: "رجالي" },
          { value: "female", label: "نسائي" },
        ]}
      />
      <button className="btn solid" onClick={() => void save()} disabled={saving}>
        {saving && <span className="spinner" />}
        {saving ? "كيتحفظ…" : "حفظ هاد الصوت"}
      </button>
    </>
  );
}

export default function Voices({
  speakers,
  speaker,
  onSpeaker,
  onChanged,
  onToast,
}: {
  speakers: Speaker[];
  speaker: string | null;
  onSpeaker: (id: string) => void;
  onChanged: () => Promise<void>;
  onToast: Toast;
}) {
  const [tab, setTab] = useState<"list" | "add">("list");
  return (
    <div className="card">
      <Segmented
        full
        label="الأصوات"
        value={tab}
        onChange={setTab}
        options={[
          { value: "list", label: "أصوات واجدة" },
          { value: "add", label: "زيد صوت" },
        ]}
      />
      <div className="stack">
        {tab === "list" ? (
          <VoiceList speakers={speakers} selected={speaker} onSelect={onSpeaker} onDeleted={() => void onChanged()} onToast={onToast} />
        ) : (
          <AddVoice
            onToast={onToast}
            onSaved={(id) => void onChanged().then(() => {
              onSpeaker(id);
              setTab("list");
            })}
          />
        )}
      </div>
    </div>
  );
}
