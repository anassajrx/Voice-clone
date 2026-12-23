import { Copy, Eraser, PenLine, Shuffle, Sparkles, Square, Tag } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { addTashkeel, type Language } from "../api";
import { align, bare, direction, forOtherApps, moveCaret, tidy } from "../bidi";
import { DIACRITICS_RE, MARKS, TAGS } from "../data";
import { Tabs } from "./ui";

const LETTER = /[ء-ي]/;
const MARK = /[ً-ْٰ]/;
const SHADDA = "ّ";
const WORDS = /[ء-ْٰ]+/g;

/** The Arabic words touched by the caret or the selection. */
const wordsAt = (text: string, [start, end]: [number, number]) =>
  [...text.matchAll(WORDS)].filter((m) => LETTER.test(m[0]) && m.index <= end && m.index + m[0].length >= start && (start === end || (m.index < end && m.index + m[0].length > start)));

/** `text` with only its words number `which` changed. */
const changeWords = (text: string, which: Set<number>, change: (word: string, i: number) => string) => {
  let i = -1;
  return text.replace(WORDS, (w) => (which.has(++i) ? change(w, i) : w));
};

/** The text again, behind the textarea, with its [tags] marked. */
function highlight(text: string): ReactNode[] {
  return text.split(/(\[[^[\]\n]{1,40}\])/).map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}

export default function Editor({
  text,
  onText,
  language,
  onLanguage,
  maxChars,
  examples,
  canTashkeel,
  busy,
  canStop,
  ready,
  onGenerate,
  onStop,
  onToast,
}: {
  text: string;
  onText: (t: string) => void;
  language: Language;
  onLanguage: (l: Language) => void;
  maxChars: number;
  examples: string[];
  canTashkeel: boolean;
  busy: boolean;
  canStop: boolean;
  ready: boolean;
  onGenerate: () => void;
  onStop: () => void;
  onToast: (kind: "error" | "info" | "ok", text: string) => void;
}) {
  const ta = useRef<HTMLTextAreaElement>(null);
  const [tray, setTray] = useState<"tags" | "marks" | null>("tags");
  const [marking, setMarking] = useState<"all" | "word" | null>(null);
  const [range, setRange] = useState<[number, number]>([0, 0]); // caret or selection

  // the page grows with the text
  useLayoutEffect(() => {
    const el = ta.current!;
    el.style.height = "auto";
    el.style.height = `${Math.max(240, el.scrollHeight)}px`;
  }, [text]);

  useEffect(() => {
    const read = () => {
      const el = ta.current;
      if (el && document.activeElement === el) setRange((r) => (r[0] === el.selectionStart && r[1] === el.selectionEnd ? r : [el.selectionStart, el.selectionEnd]));
    };
    // Browsers differ on whether a text field reports its own caret, so listen to all three.
    const events = ["selectionchange", "keyup", "pointerup"];
    events.forEach((e) => document.addEventListener(e, read, true));
    return () => events.forEach((e) => document.removeEventListener(e, read, true));
  }, []);

  const caretAt = useRef<number | null>(null);
  const [, redraw] = useState(0);
  useLayoutEffect(() => {
    if (caretAt.current === null) return;
    ta.current?.focus({ preventScroll: true });
    ta.current?.setSelectionRange(caretAt.current, caretAt.current);
    caretAt.current = null;
  });

  const setWithCaret = (value: string, caret: number) => {
    const next = align(value);
    caretAt.current = moveCaret(value, caret, next);
    onText(next);
    redraw((n) => n + 1);
  };

  const type = (value: string, caret: number, composing: boolean) => {
    if (composing) return onText(value); // a phone keyboard is mid-word: do not touch it
    // Backspace that only hit an invisible mark: take out the line break before it, as expected.
    if (value.length < text.length && caret > 0 && value[caret - 1] === "\n" && bare(value) === bare(text))
      return setWithCaret(value.slice(0, caret - 1) + value.slice(caret), caret - 1);
    if (align(value) === value) onText(value);
    else setWithCaret(value, caret);
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(forOtherApps(text));
      onToast("ok", "Copied. It will read in the right order in Notion, WhatsApp and other apps.");
    } catch {
      onToast("error", "Your browser did not allow copying");
    }
  };

  const insertTag = (tag: string) => {
    const at = ta.current?.selectionStart ?? text.length;
    const before = text.slice(0, at);
    const piece = `${before && !/\s$/.test(before) ? " " : ""}[${tag}] `;
    setWithCaret(before + piece + text.slice(at).replace(/^ +/, ""), at + piece.length);
  };

  /** Put `mark` on the letter right before the caret (vowels replace each other, shadda toggles). */
  const applyMark = (mark: string) => {
    let pos = ta.current?.selectionEnd ?? 0;
    while (pos < text.length && MARK.test(text[pos])) pos++; // caret inside a cluster -> its end
    let start = pos;
    while (start > 0 && MARK.test(text[start - 1])) start--;
    if (!start || !LETTER.test(text[start - 1])) {
      ta.current?.focus();
      return onToast("info", "Put the cursor right after the letter you want to mark");
    }
    const cluster = text.slice(start, pos);
    let shadda = cluster.includes(SHADDA);
    let vowel = [...cluster].find((c) => c !== SHADDA) ?? "";
    if (mark === SHADDA) shadda = !shadda;
    else vowel = vowel === mark ? "" : mark;
    const next = (shadda ? SHADDA : "") + vowel;
    setWithCaret(text.slice(0, start) + next + text.slice(pos), start + next.length);
  };

  const all = text.match(WORDS) ?? [];
  const picked = wordsAt(text, range);
  const pickedNo = new Set([...text.matchAll(WORDS)].flatMap((m, i) => (picked.some((w) => w.index === m.index) ? [i] : [])));

  /** Mark the whole text, or only the words at the caret. Those are marked again if they already
   *  were, and the whole text is still sent, because the right vowels depend on the sentence. */
  const tashkeel = async (only?: Set<number>) => {
    if (marking || !LETTER.test(text)) return;
    setMarking(only ? "word" : "all");
    try {
      const asked = only ? changeWords(text, only, (w) => w.replace(DIACRITICS_RE, "")) : text;
      const marked = (await addTashkeel(bare(asked))).match(WORDS) ?? [];
      if (marked.length !== all.length) throw new Error("The tashkeel did not match the text. Try again.");
      const target = only ?? new Set(all.keys());
      const next = changeWords(text, target, (_, i) => marked[i]);
      if (next === text) onToast("info", only ? "Nothing to change in that word" : "Every word already has its marks");
      setWithCaret(next, only && picked.length ? picked[0].index + marked[[...only][0]].length : next.length);
    } catch (e) {
      onToast("error", (e as Error).message);
    } finally {
      setMarking(null);
    }
  };

  const clearMarks = (only?: Set<number>) => {
    const next = only ? changeWords(text, only, (w) => w.replace(DIACRITICS_RE, "")) : text.replace(DIACRITICS_RE, "");
    setWithCaret(next, only && picked.length ? picked[0].index : 0);
  };

  const example = () => {
    const others = examples.filter((x) => x !== bare(text));
    if (others.length) onText(align(others[Math.floor(Math.random() * others.length)]));
  };

  const keepFocus = (e: React.MouseEvent) => e.preventDefault();

  return (
    <section className="editor" aria-label="Script">
      <div className="editor-top">
        <Tabs
          label="Language"
          value={language}
          onChange={onLanguage}
          options={[
            { value: "ary", label: "Darija + English" },
            { value: "en", label: "English" },
          ]}
        />
        <span className="editor-tools">
          <button className="text-btn" aria-label="Copy" onClick={() => void copy()} disabled={!bare(text)} title="Copy with Arabic and English in the right order, for any app">
            <Copy size={14} />
            <span>Copy</span>
          </button>
          <button className="text-btn" aria-label="Example" title="Try an example" onClick={example} disabled={!examples.length}>
            <Shuffle size={14} />
            <span>Example</span>
          </button>
        </span>
      </div>

      <div className="page">
        <div className="backdrop" dir={direction(text)} aria-hidden>
          {highlight(text)}
          {"\n"}
        </div>
        <textarea
          ref={ta}
          dir={direction(text)}
          spellCheck={false}
          value={text}
          disabled={!!marking}
          aria-label="Script"
          placeholder={language === "en" ? "Write what you want to hear…" : "كتب هنا شنو بغيتي تسمع، and mix in English…"}
          onChange={(e) => type(e.target.value, e.target.selectionStart, (e.nativeEvent as InputEvent).isComposing)}
          onCompositionEnd={(e) => type(e.currentTarget.value, e.currentTarget.selectionStart, false)}
          onPaste={(e) => {
            const pasted = tidy(e.clipboardData.getData("text/plain"));
            if (!pasted) return;
            e.preventDefault();
            document.execCommand("insertText", false, pasted); // keeps undo working
          }}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
              e.preventDefault();
              onGenerate();
            }
          }}
        />
      </div>

      {tray === "tags" && (
        <div className="tray" role="toolbar" aria-label="Tags">
          {TAGS.map((t, i) => (
            <button key={t.tag} className={`chip${i && TAGS[i - 1].group !== t.group ? " gap" : ""}`} title={t.hint} onMouseDown={keepFocus} onClick={() => insertTag(t.tag)}>
              {t.tag}
            </button>
          ))}
        </div>
      )}
      {tray === "marks" && language === "ary" && (
        <div className="tray" role="toolbar" aria-label="Tashkeel">
          {canTashkeel && (
            <>
              <button className="chip" onMouseDown={keepFocus} onClick={() => void tashkeel()} disabled={!!marking || !all.length}>
                {marking === "all" ? <span className="spinner" /> : <Sparkles size={13} />}
                All the text
              </button>
              <button className="chip" onMouseDown={keepFocus} onClick={() => void tashkeel(pickedNo)} disabled={!!marking || !picked.length} title="Click a word in the text, or select a few">
                {marking === "word" ? <span className="spinner" /> : <Sparkles size={13} />}
                {picked.length > 1 ? `${picked.length} selected words` : picked.length ? <>This word <bdi>{picked[0][0]}</bdi></> : "Click a word"}
              </button>
              <i className="gap" />
            </>
          )}
          {MARKS.map((m) => (
            <button key={m.char} className="chip mark" title={m.name} aria-label={m.name} onMouseDown={keepFocus} onClick={() => applyMark(m.char)}>
              {"◌" + m.char}
            </button>
          ))}
          <button className="chip gap" onMouseDown={keepFocus} onClick={() => clearMarks(pickedNo)} disabled={!picked.some((w) => MARK.test(w[0]))}>
            <Eraser size={13} />
            {picked.length > 1 ? "Clear selected" : "Clear word"}
          </button>
          <button className="chip" onMouseDown={keepFocus} onClick={() => clearMarks()} disabled={!MARK.test(text)}>
            Clear all
          </button>
        </div>
      )}

      <div className="editor-foot">
        <button className="pill ghost" aria-pressed={tray === "tags"} onClick={() => setTray(tray === "tags" ? null : "tags")}>
          <Tag size={14} />
          Tags
        </button>
        {language === "ary" && (
          <button className="pill ghost" aria-pressed={tray === "marks"} onClick={() => setTray(tray === "marks" ? null : "marks")}>
            <PenLine size={14} />
            Tashkeel
          </button>
        )}
        <span className={`count${bare(text).length > maxChars ? " over" : ""}`}>
          {bare(text).length.toLocaleString("en")} / {maxChars.toLocaleString("en")}
        </span>
        {busy && canStop ? (
          <button className="pill solid" onClick={onStop}>
            <Square size={12} fill="currentColor" />
            Stop
          </button>
        ) : (
          <button className="pill solid" onClick={onGenerate} disabled={busy || !ready} title="Ctrl + Enter">
            {busy && <span className="spinner" />}
            {busy ? "Generating" : "Generate speech"}
          </button>
        )}
      </div>
    </section>
  );
}
