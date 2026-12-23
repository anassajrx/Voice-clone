import type { Info } from "../api";
import { Slider, Tabs, Toggle } from "./ui";

export interface Params {
  numStep: number;
  speed: number;
  normalize: boolean;
  tashkeel: boolean;
}

export const DEFAULT_PARAMS: Params = { numStep: 32, speed: 1.0, normalize: true, tashkeel: true };

export default function Settings({
  info,
  model,
  onModel,
  value,
  onChange,
  live,
  onLive,
}: {
  info: Info | null;
  model: string;
  onModel: (id: string) => void;
  value: Params;
  onChange: (p: Params) => void;
  live: boolean;
  onLive: (v: boolean) => void;
}) {
  const set = (p: Partial<Params>) => onChange({ ...value, ...p });
  const changed = JSON.stringify(value) !== JSON.stringify(DEFAULT_PARAMS);

  return (
    <aside className="settings">
      <div className="settings-head">
        <h2>Settings</h2>
        {changed && (
          <button className="text-btn" onClick={() => onChange(DEFAULT_PARAMS)}>
            Reset
          </button>
        )}
      </div>

      <div className="setting">
        <span className="setting-name">Model</span>
        <Tabs full label="Model" value={model} onChange={onModel} options={(info?.models ?? []).map((m) => ({ value: m.id, label: m.label }))} />
      </div>

      <div className="setting">
        <span className="setting-name">Quality</span>
        <Tabs
          full
          label="Quality"
          value={String(value.numStep)}
          onChange={(n) => set({ numStep: Number(n) })}
          options={[
            { value: "16", label: "Fast" },
            { value: "32", label: "Balanced" },
            { value: "64", label: "Best" },
          ]}
        />
      </div>

      <div className="setting">
        <span className="setting-name">
          Speed <output>{value.speed.toFixed(2)}×</output>
        </span>
        <Slider label="Speed" min={0.7} max={1.4} step={0.05} value={value.speed} onChange={(v) => set({ speed: v })} />
        <span className="ends" aria-hidden>
          <i>Slower</i>
          <i>Faster</i>
        </span>
      </div>

      <div className="toggles">
        <Toggle
          title="Automatic tashkeel"
          note={info && !info.tashkeel ? "Not available in this session" : "Adds the short vowels before reading"}
          checked={value.tashkeel && !!info?.tashkeel}
          disabled={!info?.tashkeel}
          onChange={(v) => set({ tashkeel: v })}
        />
        <Toggle title="Read numbers as words" note="Prices, dates, times and phones" checked={value.normalize} onChange={(v) => set({ normalize: v })} />
        <Toggle title="Play while generating" note="Starts at the first sentence" checked={live} onChange={onLive} />
      </div>
    </aside>
  );
}
