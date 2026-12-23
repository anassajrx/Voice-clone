# Darija voice clone

Clone your voice and make it speak Moroccan Darija, in the browser, on a free GPU.

| Notebook | What it does | Colab | Kaggle |
|---|---|---|---|
| `darija_voice_clone.ipynb` | Clone a voice from about 8 seconds of audio and compare 4 models. No training. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_voice_clone.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_voice_clone.ipynb) |
| `darija_train_my_voice.ipynb` | Record Darija lines, train the model on your voice, compare before and after. | [Open](https://colab.research.google.com/github/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) | [Open](https://www.kaggle.com/kernels/welcome?src=https://github.com/anassajrx/Voice-clone/blob/claude/vibrant-wright-br2qgy/darija_train_my_voice.ipynb) |

## Built on

- [OmniVoice](https://github.com/k2-fsa/OmniVoice): the engine. Code is Apache-2.0, weights are **CC-BY-NC (non-commercial)**.
- [VoiceTuT-TTS](https://github.com/MohammedAly22/VoiceTuT-TTS): an Egyptian fine-tune of OmniVoice, and the starting idea.
- [Darija Kore](https://huggingface.co/ai-ssam/darija-omnivoice-kore-v1) (CC-BY-NC) and [Lahgtna](https://huggingface.co/oddadmix/lahgtna-omnivoice-v2): fine-tunes used in the comparison.
- [DODa Darija speech](https://huggingface.co/datasets/Jip7e/doda-darija-cosyvoice2) (CC-BY 4.0), from [AtlasIA's DODa](https://huggingface.co/datasets/atlasia/DODa-audio-dataset): training audio and many of the lines to read.

Clone only your own voice, or a voice you have permission to use.
