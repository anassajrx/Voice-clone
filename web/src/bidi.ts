// Arabic and English on one line. A browser, or an app like Notion, gives a line the direction
// of its first letter, so a Darija line that starts with "[energetic]" or an English word gets
// laid out left to right: words in the wrong order, punctuation on the wrong side. The fix is
// the Unicode one: an invisible right-to-left mark at the start of such a line.

const RLM = "\u200f";
const RLE = "\u202b";
const PDF = "\u202c";
const INVISIBLE = /[\u200b\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069\ufeff]/g;
const ARABIC = /[\u0620-\u064a\u066e-\u06d3\ufb50-\ufdff\ufe70-\ufefc]/;
const LATIN = /[A-Za-z]/;

/** Right to left as soon as there is Arabic in it. */
export const direction = (text: string) => (ARABIC.test(text) ? "rtl" : "ltr");

/** Without any direction mark: what is sent to the voice. */
export const bare = (text: string) => text.replace(INVISIBLE, "");

const startsLatin = (line: string) => line.search(LATIN) >= 0 && line.search(LATIN) < line.search(ARABIC);

/** Every line in its right direction, with marks only where the browser would get it wrong. */
export const align = (text: string) =>
  bare(text)
    .split("\n")
    .map((line) => (startsLatin(line) ? RLM + line : line))
    .join("\n");

/** For pasting elsewhere: also right in apps that lay every line out left to right. */
export const forOtherApps = (text: string) =>
  bare(text)
    .split("\n")
    .map((line) => (ARABIC.test(line) ? RLM + RLE + line + PDF : line))
    .join("\n");

/** Where the caret goes when `from` becomes `to`, two versions of the same text. */
export function moveCaret(from: string, caret: number, to: string): number {
  let left = bare(from.slice(0, caret)).length;
  let i = 0;
  while (i < to.length && (left > 0 || to[i] === RLM)) if (to[i++] !== RLM) left--;
  return i;
}

/** Text from a chat, a PDF or a web page, ready to be read aloud. */
export const tidy = (text: string) =>
  bare(text)
    .replace(/\r\n?/g, "\n")
    .replace(/\u00a0/g, " ")
    .replace(/[\ufb50-\ufdff\ufe70-\ufefc]+/g, (s) => s.normalize("NFKC")) // letters frozen in one shape, from PDFs
    .replace(/\u0640+/g, "") // stretched letters: كـــبير
    .replace(/\*\*|__|`/g, "") // markdown
    .replace(/^[ \t]*(?:#{1,6}|>|[-*•])[ \t]+/gm, "");
