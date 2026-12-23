import { Client, handle_file } from "@gradio/client";

export interface Speaker {
  speaker_id: string;
  name: string;
  gender: "male" | "female";
  tag: string;
  reference_text: string;
  audio_url: string;
  mine: boolean;
}

export type Language = "ary" | "arb" | "en";

export interface Info {
  version: string;
  models: { id: string; label: string }[];
  device: string;
  mock: boolean;
  max_chars: number;
  speakers: Speaker[];
  examples: Record<Language, string[]>;
}

export interface Metrics {
  total: number;
  audio: number;
  rtf: number | null;
  ttfa: number | null;
  files?: string[]; // stream only: server paths of every chunk generated so far
}

export interface SynthRequest {
  text: string;
  language: Language;
  speaker: string;
  model: string;
  numStep: number;
  speed: number;
  normalize: boolean;
}

interface FileOut {
  url?: string;
  path: string;
}

// Everything is resolved relative to the page, so the app works at "/" and under sub-paths.
const pageBase = new URL(".", window.location.href);
// the Gradio app is served on the same origin/path as the page
const API_ROOT = pageBase.href.replace(/\/$/, "");
export const assetUrl = (p: string) => new URL(p, pageBase).href;

/** URL of a file the server wrote (its output dir is in Gradio's allowed paths). */
const fileUrl = (path: string) => `${API_ROOT}/gradio_api/file=${encodeURI(path)}`;

let clientPromise: Promise<Client> | null = null;

function client(): Promise<Client> {
  if (!clientPromise) {
    clientPromise = Client.connect(API_ROOT, { events: ["data", "status"] }).catch((e) => {
      clientPromise = null;
      throw e;
    });
  }
  return clientPromise;
}

function errorText(e: unknown): string {
  const m = typeof e === "string" ? e : (e as { message?: unknown } | null)?.message;
  return typeof m === "string" && m ? m : "وقع شي مشكل، عاود جرب";
}

export class ApiError extends Error {}

const payload = (r: SynthRequest): unknown[] => [r.text, r.language, r.speaker, r.model, r.numStep, r.speed, r.normalize];

async function fetchFile(f: FileOut): Promise<ArrayBuffer> {
  const res = await fetch(f.url ?? fileUrl(f.path));
  if (!res.ok) throw new ApiError(`ما قدرناش نجيبو الصوت (${res.status})`);
  return res.arrayBuffer();
}

async function call<T>(endpoint: string, args: unknown[]): Promise<T> {
  try {
    const c = await client();
    return ((await c.predict(endpoint, args)).data as unknown[])[0] as T;
  } catch (e) {
    throw new ApiError(errorText(e));
  }
}

export const getInfo = () => call<Info>("/info", []);

export const normalizeText = (text: string, language: Language) => call<string>("/normalize", [text, language]);

/** Keep a voice on the server. Returns its id. Without `text`, the server writes down the words itself. */
export const saveVoice = (name: string, gender: string, wav: Blob, text: string) =>
  // a File (not a bare Blob): @gradio/client checks `instanceof Buffer` before Blob, which throws in browsers
  call<string>("/save_voice", [name, gender, handle_file(new File([wav], "voice.wav", { type: "audio/wav" })), text]);

export const deleteVoice = (id: string) => call<string>("/delete_voice", [id]);

export async function synthesize(req: SynthRequest): Promise<{ audio: ArrayBuffer; metrics: Metrics }> {
  let out: unknown[];
  try {
    const c = await client();
    out = (await c.predict("/synthesize", payload(req))).data as unknown[];
  } catch (e) {
    throw new ApiError(errorText(e));
  }
  const audio = await fetchFile(out[0] as FileOut);
  return { audio, metrics: out[1] as Metrics };
}

/** Yields every audio chunk, in order, as the server finishes it.
 *
 * @gradio/client applies streamed diffs to ONE shared object, so by the time a queued
 * message is read it may already show a later chunk. Each message therefore carries the
 * cumulative `metrics.files` list, and we play whatever we haven't played yet, in order. */
export async function* streamSynth(
  req: SynthRequest,
  signal: AbortSignal,
): AsyncGenerator<{ audio: ArrayBuffer; metrics: Metrics }> {
  const c = await client().catch((e) => {
    throw new ApiError(errorText(e));
  });
  const job = c.submit("/stream", payload(req));
  const it = job[Symbol.asyncIterator]();
  let onAbort = () => {};
  const aborted = new Promise<IteratorReturnResult<undefined>>((resolve) => {
    onAbort = () => {
      void job.cancel();
      resolve({ done: true, value: undefined });
    };
  });
  signal.addEventListener("abort", onAbort, { once: true });
  let played = 0;
  try {
    while (!signal.aborted) {
      const step = await Promise.race([it.next(), aborted]);
      if (step.done) return;
      const msg = step.value;
      if (msg.type === "data") {
        const [file, metrics] = msg.data as [FileOut | null, Metrics];
        const paths = metrics?.files ?? (file ? [file.path] : []);
        while (played < paths.length && !signal.aborted) {
          const path = paths[played++];
          yield { audio: await fetchFile({ path }), metrics: { ...metrics, files: undefined } };
        }
      } else if (msg.type === "status") {
        if (msg.stage === "error") throw new ApiError(errorText(msg));
        if (msg.stage === "complete") return;
      }
    }
  } finally {
    signal.removeEventListener("abort", onAbort);
  }
}
