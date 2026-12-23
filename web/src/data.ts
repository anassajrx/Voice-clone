// ---------------------------------------------------------------- tashkeel
export const MARKS = [
  { char: "َ", name: "fatha (a)" },
  { char: "ُ", name: "damma (u)" },
  { char: "ِ", name: "kasra (i)" },
  { char: "ْ", name: "sukun (no vowel)" },
  { char: "ّ", name: "shadda (double)" },
];
/** Right to left as soon as there is Arabic, even when a line starts with a [tag] or an English word. */
export const direction = (text: string) => (/[ء-ي]/.test(text) ? "rtl" : "ltr");

export const DIACRITICS_RE = /[ً-ْٰ]/g;

// ---------------------------------------------------------------- tags
export const TAGS: { tag: string; hint: string; group: "style" | "pause" | "sound" }[] = [
  { tag: "energetic", hint: "Until the end of the line", group: "style" },
  { tag: "dramatic", hint: "Until the end of the line", group: "style" },
  { tag: "calm", hint: "Until the end of the line", group: "style" },
  { tag: "slow", hint: "Until the end of the line", group: "style" },
  { tag: "fast", hint: "Until the end of the line", group: "style" },
  { tag: "short pause", hint: "0.35 s of silence", group: "pause" },
  { tag: "pause", hint: "0.7 s of silence. [pause 2s] also works", group: "pause" },
  { tag: "long pause", hint: "1.4 s of silence", group: "pause" },
  { tag: "laughs", hint: "A laugh", group: "sound" },
  { tag: "sighs", hint: "A sigh", group: "sound" },
  { tag: "surprised", hint: "A surprised sound", group: "sound" },
];

// ---------------------------------------------------------------- what to read when cloning a voice
export type ClipKey = "ary" | "en" | "energetic" | "dramatic" | "calm";

export interface Take {
  key: ClipKey;
  title: string;
  how: string;
  optional: boolean;
  phrases: string[];
}

export const TAKES: Take[] = [
  {
    key: "ary",
    title: "Darija",
    how: "Read it the way you talk in your videos. This is the voice everything is built on.",
    optional: false,
    phrases: [
      "السلام عليكم، لاباس عليكم؟ اليوم غادي نهضر معاكم على واحد الحاجة زوينة بزاف.",
      "غادي نشرحها ليكم بشوية بشوية، باش كلشي يفهم وما يبقى عندكم حتى سؤال.",
      "بصراحة، حتى أنا ما كنتش كنتيق، حتى جربتها بيدي وشفت الفرق.",
    ],
  },
  {
    key: "en",
    title: "English",
    how: "This is how your English words will sound, also inside a Darija sentence.",
    optional: false,
    phrases: [
      "Hey everyone, welcome back. Today I want to show you something really simple.",
      "It saves me a few hours every week, and you can start using it today for free.",
      "Honestly, I didn't believe it either, until I tried it and saw the difference.",
    ],
  },
  {
    key: "energetic",
    title: "Energetic",
    how: "Big energy, like the hook of a video. Used by the [energetic] tag.",
    optional: true,
    phrases: ["يلاه، هادي هي الحاجة اللي غادي تبدل ليك نهارك كامل! شوف معايا مزيان!", "ما غاديش تيق شنو لقيت اليوم! هادشي خطير، وفابور!"],
  },
  {
    key: "dramatic",
    title: "Dramatic",
    how: "Slow and serious, like you are telling a story. Used by the [dramatic] tag.",
    optional: true,
    phrases: ["كلشي كان غادي مزيان، حتى لواحد الليلة. وفديك الليلة، تبدل كلشي.", "حتى واحد ما كان كيتوقع هادشي. وأنا كنت أول واحد تصدم."],
  },
  {
    key: "calm",
    title: "Calm",
    how: "Relaxed and warm, like you are talking to a friend at night. Used by the [calm] tag.",
    optional: true,
    phrases: ["خود وقتك، وتنفس مزيان. ما كاين علاش تزرب.", "كل حاجة غادي تجي فوقتها، غير صبر شوية وكمل طريقك."],
  },
];
