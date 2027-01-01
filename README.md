# Darija Studio

Write Moroccan Darija mixed with English, and hear it in your own voice. Runs in the browser on a free GPU.

| Notebook | What it does | Colab | Kaggle |
|---|---|---|---|
| `darija_studio.ipynb` | **Start here.** Opens the studio: clone your voice in about 2 minutes, then generate. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) |
| `darija_train_my_voice.ipynb` | Optional. Trains the model on the voice you saved in the studio, plus one long recording you can upload. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) |
| `darija_compare.ipynb` | Optional. Hear one text in your saved voice with other free models: Berrah, Higgs v3, HADRA, Habibi Moroccan. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_compare.ipynb) | |
| `darija_speech_to_text.ipynb` | Optional. Writes down the Darija said in an audio or a video, with Ziryab. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_speech_to_text.ipynb) | |

## Writing a script

- **Languages:** Darija in Arabic letters, English in Latin letters, in the same sentence. Or a script in English alone.
- **Tones:** `[energetic]`, `[happy]`, `[dramatic]`, `[serious]`, `[calm]`, `[sad]`, `[crying]`, `[angry]`, `[shouting]`, `[sarcastic]`, `[curious]`, `[nervous]`, `[tired]`, `[laughing]`, `[surprised]`, and the ElevenLabs names for them (`[excited]`, `[mischievous]`, `[scared]`...). Each lasts until the next one, `[normal]`, or the end of the line. The model copies the way a clip is spoken, so record yourself in each tone while cloning, in Darija and in English. A tone you did not record borrows the closest one, or changes only the tempo, volume and pauses.
- **Tempo:** `[slow]`, `[fast]`.
- **Pauses:** `[short pause]`, `[pause]`, `[long pause]`, `[pause 2s]`.
- **Sounds:** `[laughs]`, `[sighs]`, `[gasps]`. If you recorded yourself laughing, a sentence with a laugh is said that way.
- **Tashkeel:** added automatically by a free Gemini model, through Colab (no key) or a free `GEMINI_API_KEY`. Only the marks are used, never a changed letter, and marks you write by hand are kept.
- **Arabic and English together:** every line gets its right direction, also in text pasted from a chat or a PDF. **Copy** gives a version that reads correctly in other apps.

## Cloning

Recordings are cleaned of noise with [DPDFNet](https://github.com/ceva-ip/DPDFNet) (Apache-2.0) before they are cloned, on the studio's own machine. Switch **Clean sound** off to compare.

## Code

- `darija_studio/`: the server, the speech engine, tags, tashkeel, noise cleaning, Moroccan number reading, and the voices.
- `web/`: the interface (React). After a change, run `npm install && npm run build` there. The result goes in `darija_studio/webui`.
- `DARIJA_MOCK=1 python -m darija_studio.server` opens the interface without a model or GPU, with fake audio.

## Built on

- [VoiceTuT-TTS](https://github.com/MohammedAly22/VoiceTuT-TTS) by Mohammed Aly (Apache-2.0, see `LICENSE-VoiceTuT`): the studio is adapted from its web app. Changed here: Darija with English, Moroccan numbers, tags, tashkeel, voices with several clips, a choice of models, and a new design.
- [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) (Apache-2.0, commercial use allowed): one of the models to choose from. It clones a voice from its sound alone and can be told which tone to use.
- [Berrah](https://huggingface.co/kuln4/berrah) (Apache-2.0, commercial use allowed): VoxCPM2 trained further on Moroccan conversations by kuln4.
- [OmniVoice](https://github.com/k2-fsa/OmniVoice) (weights **CC-BY-NC, non-commercial**): the main model, and [Lahgtna](https://huggingface.co/oddadmix/lahgtna-omnivoice-v2), trained from it on Arabic dialects.
- [DODa Darija speech](https://huggingface.co/datasets/Jip7e/doda-darija-cosyvoice2) (CC-BY 4.0), from [AtlasIA's DODa](https://huggingface.co/datasets/atlasia/DODa-audio-dataset): the 7 Moroccan voices (one clip each, volume adjusted), the training audio, and many of the lines to read.
- The English voices are synthetic, made with OmniVoice.

Add only your own voice, or a voice you have permission to use.
