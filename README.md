# Darija Studio

Write Moroccan Darija, Fusha or English, and hear it in your own voice. Runs in the browser on a free GPU.

| Notebook | What it does | Colab | Kaggle |
|---|---|---|---|
| `darija_studio.ipynb` | **Start here.** Opens the studio: add your voice in about 10 seconds, then generate. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_studio.ipynb) |
| `darija_train_my_voice.ipynb` | Optional. Trains the model on 10 to 30 minutes of your voice. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) |

## Code

- `darija_studio/`: the server, the speech engine, Moroccan number reading, and the voices.
- `web/`: the interface (React). After a change, run `npm install && npm run build` there. The result goes in `darija_studio/webui`.
- `DARIJA_MOCK=1 python -m darija_studio.server` opens the interface without a model or GPU, with fake audio.

## Built on

- [VoiceTuT-TTS](https://github.com/MohammedAly22/VoiceTuT-TTS) by Mohammed Aly (Apache-2.0, see `LICENSE-VoiceTuT`): the studio is adapted from its web app. Changed here: Darija, Fusha, Moroccan numbers, saved voices, a choice of models, and a new design. Its Egyptian voices are downloaded when the studio starts.
- [OmniVoice](https://github.com/k2-fsa/OmniVoice): the engine. Code is Apache-2.0, weights are **CC-BY-NC (non-commercial)**.
- [Lahgtna](https://huggingface.co/oddadmix/lahgtna-omnivoice-v2) and [Darija Kore](https://huggingface.co/ai-ssam/darija-omnivoice-kore-v1) (CC-BY-NC): the two models, both trained from OmniVoice.
- [DODa Darija speech](https://huggingface.co/datasets/Jip7e/doda-darija-cosyvoice2) (CC-BY 4.0), from [AtlasIA's DODa](https://huggingface.co/datasets/atlasia/DODa-audio-dataset): the 7 Moroccan voices (one clip each, volume adjusted), the training audio, and many of the lines to read.
- The Fusha and English voices are synthetic, made with OmniVoice.

Add only your own voice, or a voice you have permission to use.
