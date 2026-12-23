import { Pause, Play, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { assetUrl, deleteVoice, type Speaker } from "../api";
import { usePreview } from "../hooks";
import Sphere from "./Sphere";

function about(s: Speaker): string {
  const has = (k: Speaker["clips"][number]) => s.clips.includes(k);
  if (!s.mine) return has("en") ? "English" : "Darija";
  const langs = [has("ary") && "Darija", has("en") && "English"].filter(Boolean).join(" + ");
  const tones = new Set(s.clips.filter((k) => k !== "ary" && k !== "en").map((k) => k.replace("_en", ""))).size;
  return tones ? `${langs} · ${tones} tone${tones > 1 ? "s" : ""}` : langs;
}

/** The voices, as a row of spheres. Yours come first. */
export default function VoiceRow({
  speakers,
  selected,
  onSelect,
  onClone,
  onDeleted,
  onToast,
}: {
  speakers: Speaker[];
  selected: string | null;
  onSelect: (id: string) => void;
  onClone: () => void;
  onDeleted: () => void;
  onToast: (kind: "error" | "info" | "ok", text: string) => void;
}) {
  const [playing, toggle] = usePreview();
  const [asking, setAsking] = useState<string | null>(null); // the voice whose bin was pressed once

  const remove = async (s: Speaker) => {
    if (asking !== s.speaker_id) return setAsking(s.speaker_id);
    setAsking(null);
    try {
      await deleteVoice(s.speaker_id);
      onDeleted();
      onToast("ok", `${s.name} was removed`);
    } catch (e) {
      onToast("error", (e as Error).message);
    }
  };

  return (
    <div className="voice-row" role="group" aria-label="Voices">
      <button className="voice-card add" onClick={onClone}>
        <span className="add-circle">
          <Plus size={26} strokeWidth={1.5} />
        </span>
        <b>Clone your voice</b>
        <small>About 2 minutes</small>
      </button>
      {speakers.map((s) => {
        const on = playing === s.speaker_id;
        return (
          <div key={s.speaker_id} className="voice-card" data-selected={s.speaker_id === selected || undefined}>
            <button className="voice-pick" aria-pressed={s.speaker_id === selected} aria-label={`Use ${s.name}`} onClick={() => onSelect(s.speaker_id)}>
              <Sphere id={s.speaker_id} size={120} active={on} />
              <b dir="auto">{s.name}</b>
              <small>{about(s)}</small>
            </button>
            <button className="voice-play" aria-label={on ? `Pause ${s.name}` : `Listen to ${s.name}`} onClick={() => toggle(s.speaker_id, assetUrl(s.audio_url))}>
              {on ? <Pause size={15} fill="currentColor" /> : <Play size={15} fill="currentColor" />}
            </button>
            {s.mine && (
              <button className={`voice-bin${asking === s.speaker_id ? " sure" : ""}`} aria-label={`Remove ${s.name}`} onBlur={() => setAsking(null)} onClick={() => void remove(s)}>
                {asking === s.speaker_id ? "Remove?" : <Trash2 size={14} />}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
