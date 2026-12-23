export interface Mark {
  char: string;
  name: string;
}

// Combining marks shown on a dotted circle (◌) in the toolbar.
export const MARKS: Mark[] = [
  { char: "َ", name: "فتحة" },
  { char: "ُ", name: "ضمة" },
  { char: "ِ", name: "كسرة" },
  { char: "ْ", name: "سكون" },
  { char: "ّ", name: "شدة" },
  { char: "ً", name: "تنوين فتح" },
  { char: "ٌ", name: "تنوين ضم" },
  { char: "ٍ", name: "تنوين كسر" },
];

export const DIACRITICS_RE = /[ً-ْٰ]/g;

// Read aloud to add a voice: about 10 seconds, everyday Darija, statements and a question.
export const READ_ME =
  "السلام عليكم، لاباس عليكم؟ اليوم غادي نهضر معاكم على واحد الحاجة زوينة بزاف، وغادي نشرحها ليكم بشوية بشوية باش كلشي يفهم.";
