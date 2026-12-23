import { RotateCcw } from "lucide-react";
import type { Info } from "../api";
import { Segmented, Slider, Switch } from "./ui";

export interface Params {
  numStep: number;
  speed: number;
  normalize: boolean;
}

export const DEFAULT_PARAMS: Params = { numStep: 32, speed: 1.0, normalize: true };

export default function Settings({
  models,
  model,
  onModel,
  value,
  onChange,
}: {
  models: Info["models"];
  model: string;
  onModel: (id: string) => void;
  value: Params;
  onChange: (p: Params) => void;
}) {
  const set = (p: Partial<Params>) => onChange({ ...value, ...p });
  const isDefault = JSON.stringify(value) === JSON.stringify(DEFAULT_PARAMS);

  return (
    <div className="card">
      <div className="card-head">
        <h2>الإعدادات</h2>
        <button className="link" onClick={() => onChange(DEFAULT_PARAMS)} disabled={isDefault}>
          <RotateCcw size={13} />
          رجع كيف كان
        </button>
      </div>

      <div className="setting">
        <span className="label">الموديل</span>
        <Segmented full label="الموديل" value={model} onChange={onModel} options={models.map((m) => ({ value: m.id, label: m.label }))} />
      </div>

      <div className="setting">
        <span className="label">الجودة</span>
        <Segmented
          full
          label="الجودة"
          value={String(value.numStep)}
          onChange={(n) => set({ numStep: Number(n) })}
          options={[
            { value: "16", label: "سريع" },
            { value: "32", label: "متوازن" },
            { value: "64", label: "أحسن جودة" },
          ]}
        />
      </div>

      <div className="setting">
        <span className="label">
          السرعة
          <output>{value.speed.toFixed(2)}×</output>
        </span>
        <Slider label="السرعة" min={0.6} max={1.6} step={0.05} value={value.speed} onChange={(v) => set({ speed: v })} />
      </div>

      <div className="switch-row" onClick={(e) => !(e.target as Element).closest(".switch") && set({ normalize: !value.normalize })}>
        <span>
          <b>قرا الأرقام بالدارجة</b>
          <small>الأرقام، التواريخ، الوقت والأثمنة</small>
        </span>
        <Switch label="قرا الأرقام بالدارجة" checked={value.normalize} onChange={(v) => set({ normalize: v })} />
      </div>
    </div>
  );
}
