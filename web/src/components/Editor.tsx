import { Eraser, PenLine, Shuffle, Sparkles, Square, Tag } from "lucide-react";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { addTashkeel, type Language } from "../api";
import { DIACRITICS_RE, direction, MARKS, TAGS } from "../data";
import { Tabs } from "./ui";

const LETTER = /[ء-ي]/;
const MARK = /[ً-ْٰ]/;
const SHADDA = "ّ";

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
  const [marking, setMarking] = useState(false);

  // the page grows with the text
  useLayoutEffect(() => {
    const el = ta.current!;
    el.style.height = "auto";
    el.style.height = `${Math.max(240, el.scrollHeight)}px`;
  }, [text]);

  const setWithCaret = (value: string, caret: number) => {
    onText(value);
    requestAnimationFrame(() => {
      ta.current?.focus({ preventScroll: true });
      ta.current?.setSelectionRange(caret, caret);
    });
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

  const tashkeel = async () => {
    if (marking || !LETTER.test(text)) return;
    setMarking(true);
    try {
      onText(await addTashkeel(text));
      setTray("marks");
    } catch (e) {
      onToast("error", (e as Error).message);
    } finally {
      setMarking(false);
    }
  };

  const example = () => {
    const others = examples.filter((x) => x !== text);
    if (others.length) onText(others[Math.floor(Math.random() * others.length)]);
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
        <button className="text-btn" onClick={example} disabled={!examples.length}>
          <Shuffle size={14} />
          Example
        </button>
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
          disabled={marking}
          aria-label="Script"
          placeholder={language === "en" ? "Write what you want to hear…" : "كتب هنا شنو بغيتي تسمع، and mix in English…"}
          onChange={(e) => onText(e.target.value)}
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
        <div className="tray" role="toolbar" aria-label="Tashkeel marks">
          {MARKS.map((m) => (
            <button key={m.char} className="chip mark" title={m.name} aria-label={m.name} onMouseDown={keepFocus} onClick={() => applyMark(m.char)}>
              {"◌" + m.char}
            </button>
          ))}
          <button className="chip gap" onMouseDown={keepFocus} onClick={() => onText(text.replace(DIACRITICS_RE, ""))} disabled={!MARK.test(text)}>
            <Eraser size={13} />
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
          <>
            <button className="pill ghost" aria-pressed={tray === "marks"} onClick={() => setTray(tray === "marks" ? null : "marks")}>
              <PenLine size={14} />
              Marks
            </button>
            {canTashkeel && (
              <button className="pill ghost" onClick={() => void tashkeel()} disabled={marking}>
                {marking ? <span className="spinner" /> : <Sparkles size={14} />}
                Add tashkeel
              </button>
            )}
          </>
        )}
        <span className={`count${text.length > maxChars ? " over" : ""}`}>
          {text.length.toLocaleString("en")} / {maxChars.toLocaleString("en")}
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
