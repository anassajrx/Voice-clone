# Darija Studio

Write Moroccan Darija mixed with English, and hear it in your own voice. Runs in the browser on a free GPU.

| Notebook | What it does | Colab | Kaggle |
|---|---|---|---|
| `darija_studio.ipynb` | **Start here.** Opens the studio: clone your voice in about 2 minutes, then generate. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) |
| `darija_train_my_voice.ipynb` | Optional. Trains the model on 10 to 30 minutes of your voice. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) |

## Writing a script

- **Languages:** Darija in Arabic letters, English in Latin letters, in the same sentence. Or a script in English alone.
- **Styles:** `[energetic]`, `[dramatic]`, `[calm]`, `[slow]`, `[fast]`. Each lasts until the next one, `[normal]`, or the end of the line. The model copies the way a clip is spoken, so `energetic`, `dramatic` and `calm` are strongest when you record yourself in that style while cloning. Without that recording they change only the tempo, volume and pauses.
- **Pauses:** `[short pause]`, `[pause]`, `[long pause]`, `[pause 2s]`.
- **Sounds:** `[laughs]`, `[sighs]`, `[surprised]`.
- **Tashkeel:** added automatically by a free Gemini model, through Colab (no key) or a free `GEMINI_API_KEY`. Only the marks are used, never a changed letter, and marks you write by hand are kept.

## Code

- `darija_studio/`: the server, the speech engine, tags, tashkeel, Moroccan number reading, and the voices.
- `web/`: the interface (React). After a change, run `npm install && npm run build` there. The result goes in `darija_studio/webui`.
- `DARIJA_MOCK=1 python -m darija_studio.server` opens the interface without a model or GPU, with fake audio.

## Built on

- [VoiceTuT-TTS](https://github.com/MohammedAly22/VoiceTuT-TTS) by Mohammed Aly (Apache-2.0, see `LICENSE-VoiceTuT`): the studio is adapted from its web app. Changed here: Darija with English, Moroccan numbers, tags, tashkeel, voices with several clips, a choice of models, and a new design.
- [OmniVoice](https://github.com/k2-fsa/OmniVoice): the engine. Code is Apache-2.0, weights are **CC-BY-NC (non-commercial)**.
- [Lahgtna](https://huggingface.co/oddadmix/lahgtna-omnivoice-v2) and [Darija Kore](https://huggingface.co/ai-ssam/darija-omnivoice-kore-v1) (CC-BY-NC): the two models, both trained from OmniVoice.
- [DODa Darija speech](https://huggingface.co/datasets/Jip7e/doda-darija-cosyvoice2) (CC-BY 4.0), from [AtlasIA's DODa](https://huggingface.co/datasets/atlasia/DODa-audio-dataset): the 7 Moroccan voices (one clip each, volume adjusted), the training audio, and many of the lines to read.
- The English voices are synthetic, made with OmniVoice.

Add only your own voice, or a voice you have permission to use.
