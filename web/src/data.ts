// ---------------------------------------------------------------- tashkeel
export const MARKS = [
  { char: "َ", name: "fatha (a)" },
  { char: "ُ", name: "damma (u)" },
  { char: "ِ", name: "kasra (i)" },
  { char: "ْ", name: "sukun (no vowel)" },
  { char: "ّ", name: "shadda (double)" },
];
export const DIACRITICS_RE = /[ً-ْٰ]/g;

// ---------------------------------------------------------------- tones
/** Same list as TONES in darija_studio/tags.py. Each has a line per language, recorded apart,
 *  so a tone sounds native in both. "[laughter]" is a cue: the voice laughs there. */
export const TONES = [
  { id: "energetic", how: "Big energy, like the hook of a video", ary: "يلاه، هادي هي الحاجة اللي غادي تبدل ليك نهارك كامل! شوف معايا مزيان!", en: "You won't believe what I found today! This is huge, and it's completely free!" },
  { id: "happy", how: "Smiling while you talk", ary: "الحمد لله، أخيرا وصلنا! والله العظيم فرحان بزاف بهادشي اللي درنا!", en: "We finally made it! I'm so happy with how this turned out, thank you all!" },
  { id: "dramatic", how: "Slow, like you are telling a story", ary: "كلشي كان غادي مزيان، حتى لواحد الليلة. وفديك الليلة، تبدل كلشي.", en: "Nobody saw it coming. And after that night, nothing was ever the same." },
  { id: "serious", how: "Firm and direct, no smile", ary: "سمعني مزيان. هادشي ماشي لعب، وإلا ما بديتيش اليوم غادي تندم.", en: "Listen carefully. This is not a game, and most people get it wrong." },
  { id: "calm", how: "Relaxed and warm, like late at night", ary: "خود وقتك، وتنفس مزيان. كل حاجة غادي تجي فوقتها، غير صبر.", en: "Take your time. There is no rush, just go one small step at a time." },
  { id: "sad", how: "Low and a little heavy", ary: "بصراحة، تقلقت بزاف. عطيت كلشي اللي عندي، وفاللخر ما صدق والو.", en: "I really thought it would work this time. I gave it everything, and it didn't." },
  { id: "crying", how: "Your voice is about to break", ary: "ما قديتش نصبر. توحشتو بزاف، وما بقاش كيجاوبني.", en: "I can't do this anymore. I miss him so much, and he's not coming back." },
  { id: "angry", how: "You have had enough", ary: "صافي، عييت من هادشي! شحال من مرة قلت ليك ما تديرش هاكا!", en: "That's enough! How many times do I have to tell you not to do that!" },
  { id: "shouting", how: "Loud, step back from the microphone", ary: "آجيو كلكم! شوفو هادشي! دغيا، قبل ما يسالي!", en: "Everybody, come here! Look at this! Hurry up, before it's gone!" },
  { id: "sarcastic", how: "Say it, but mean the opposite", ary: "إييه، طبعا، نتا كتعرف كلشي. تبارك الله عليك، والله حتى خطير.", en: "Oh sure, because that worked so well last time. Great idea, really." },
  { id: "curious", how: "You really want to know", ary: "واش عمرك سولتي راسك علاش هادشي كيوقع؟ وشنو كاين من وراه؟", en: "Have you ever wondered why this happens? What is really behind it?" },
  { id: "nervous", how: "Unsure, a bit too fast", ary: "ما عرفتش، يمكن درت شي غلط. ودابا شنو غادي نديرو؟", en: "I don't know, maybe I did something wrong. What are we going to do now?" },
  { id: "tired", how: "End of a very long day", ary: "عييت بزاف اليوم. ما بقات فيا حتى صحة، بغيت غير ننعس.", en: "It's been such a long day. I have nothing left, I just want to sleep." },
  { id: "laughing", how: "Really laugh first, then keep laughing while you talk", ary: "[laughter] والله ما تيقت راسي، هادشي كيضحك بزاف!", en: "[laughter] Oh my God, I can't believe I actually did that!" },
  { id: "surprised", how: "Like you just saw it", ary: "واش بصح؟ ما يمكنش! كيفاش درتي ليها؟ والله ما تيقت!", en: "Wait, what? Are you serious? How is that even possible? No way!" },
] as const;
export type Tone = (typeof TONES)[number]["id"];

// ---------------------------------------------------------------- tags
const line = "Until the end of the line";
export const TAGS: { tag: string; hint: string; group: "style" | "pace" | "pause" | "sound" }[] = [
  ...TONES.map((t) => ({ tag: t.id, hint: `${t.how}. ${line}`, group: "style" as const })),
  { tag: "slow", hint: line, group: "pace" },
  { tag: "fast", hint: line, group: "pace" },
  { tag: "short pause", hint: "0.35 s of silence", group: "pause" },
  { tag: "pause", hint: "0.7 s of silence. [pause 2s] also works", group: "pause" },
  { tag: "long pause", hint: "1.4 s of silence", group: "pause" },
  { tag: "laughs", hint: "A laugh", group: "sound" },
  { tag: "sighs", hint: "A sigh", group: "sound" },
  { tag: "gasps", hint: "A gasp", group: "sound" },
];

// ---------------------------------------------------------------- what to read when cloning a voice
export type ClipKey = "ary" | "en" | Tone | `${Tone}_en`;

export interface Take {
  id: "ary" | "en" | Tone;
  title: string;
  how: string;
  phrases: { key: ClipKey; text: string }[]; // phrases with the same key become one clip
}

export const VOICE_TAKES: Take[] = [
  {
    id: "ary",
    title: "Darija",
    how: "Read it the way you talk in your videos. This is the voice everything is built on.",
    phrases: [
      { key: "ary", text: "السلام عليكم، لاباس عليكم؟ اليوم غادي نهضر معاكم على واحد الحاجة زوينة بزاف." },
      { key: "ary", text: "غادي نشرحها ليكم بشوية بشوية، باش كلشي يفهم وما يبقى عندكم حتى سؤال." },
      { key: "ary", text: "بصراحة، حتى أنا ما كنتش كنتيق، حتى جربتها بيدي وشفت الفرق." },
    ],
  },
  {
    id: "en",
    title: "English",
    how: "This is how your English will sound.",
    phrases: [
      { key: "en", text: "Hey everyone, welcome back. Today I want to show you something really simple." },
      { key: "en", text: "It saves me a few hours every week, and you can start using it today for free." },
      { key: "en", text: "Honestly, I didn't believe it either, until I tried it and saw the difference." },
    ],
  },
];

export const TONE_TAKES: Take[] = TONES.map((t) => ({
  id: t.id,
  title: t.id[0].toUpperCase() + t.id.slice(1),
  how: `${t.how}.`,
  phrases: [
    { key: t.id, text: t.ary },
    { key: `${t.id}_en`, text: t.en },
  ],
}));
