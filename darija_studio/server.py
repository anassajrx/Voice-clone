"""
Darija Studio web server: a React UI on top of a small Gradio API.

    /            the web UI (built into ``darija_studio/webui``, sources in ``web/``)
    /voices/<id> the clip of a voice
    everything else: the Gradio app

Gradio endpoints: info, tashkeel, clean, save_voice, delete_voice, synthesize, stream.

    DARIJA_MOCK=1 python -m darija_studio.server     # no model or GPU: fake audio, for UI work

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
import uuid
from typing import Optional, Sequence

import numpy as np

from . import __version__
from .engine import LANGUAGES, MODELS, GenerationParams, load_model, plan_chunks, transcribe, with_pause
from . import cleaning
from .speakers import CLIPS, LANGUAGE_CLIPS, Clip, SpeakerRegistry
from .tags import STYLES, parse
from .tashkeel import Ask, Tashkeel

log = logging.getLogger("darija_studio.server")

WEBUI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui")
MAX_CHARS = 3000
MAX_LOADED = 2

EXAMPLES = {
    "ary": [
        "[energetic] واش عارف شحال ديال الوقت كتضيع كل نهار قدام التيليفون؟ [pause]\nأنا حسبتها، وجاتني ساعتين كاملين.",
        "هاد ال AI tool غادي تبدل ليك الخدمة ديالك كاملة، وفابور.",
        "[dramatic] كلشي كان غادي مزيان، حتى لواحد الليلة. [long pause]\nوفديك الليلة، تبدل كلشي.",
        "دير follow باش يوصلك الجديد، وكتب ليا فال comments شنو بان ليك.",
        "ال app كتوقف ليا كل ما حليت ال settings، خاصنا نديرو update.",
        "ماشي خاصك تكون developer باش تصاوب ال website ديالك.",
        "عندنا meeting غدا مع 3:30، وجد ال presentation ديالك.",
        "الثمن ديالها غير 250 درهم، والتوصيل فابور.",
        "[calm] ما تقلقش، كلشي غادي يدوز مزيان إن شاء الله.",
        "[laughs] والله ما تيقت راسي ملي شفت ال result.",
    ],
    "en": [
        "[energetic] This one tool changed the way I work, and it's completely free. [pause]\nLet me show you.",
        "The meeting has been moved to Thursday at 3:30, so please update your calendars.",
        "[dramatic] If you only remember one thing from this video, make it this.",
        "[calm] Follow for more, and tell me in the comments what you want to see next.",
    ],
}

# one dir for every generated wav (also whitelisted for Gradio file serving)
# Direction marks that come with text copied from chats and web pages, and from our own editor.
_INVISIBLE = re.compile("[\u200b\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069\ufeff]")

_OUT_DIR = os.path.join(tempfile.gettempdir(), "darija_studio_out")
os.makedirs(_OUT_DIR, exist_ok=True)

# tts: model id -> loaded model. repos: model id -> what to load.
_STATE: dict = {"tts": {}, "labels": {}, "repos": {}, "voices": None, "device": "", "tashkeel": Tashkeel()}


# --------------------------------------------------------------------------- mock engine
class MockTTS:
    """Model-free stand-in (``DARIJA_MOCK=1``) so the web UI can be built and previewed
    without torch, OmniVoice or a GPU. Produces speech-like synthetic audio whose length
    follows the text, so waveforms, streaming and metrics all behave realistically."""

    sampling_rate = 24000

    def _babble(self, text: str, f0: float, speed: float) -> np.ndarray:
        sr = self.sampling_rate
        dur = float(np.clip(0.062 * len(text) / max(speed, 0.3), 0.8, 40.0))
        n = int(sr * dur)
        t = np.arange(n) / sr
        rng = np.random.default_rng(len(text) * 7919 + int(f0))
        # syllable envelope (~4.5 Hz) with word gaps
        syl = 0.5 * (1 + np.sin(2 * np.pi * 4.6 * t + rng.uniform(0, 6) + 1.7 * np.sin(2 * np.pi * 0.9 * t)))
        words = (np.sin(2 * np.pi * 1.3 * t + rng.uniform(0, 6)) > -0.75).astype(np.float32)
        env = (syl ** 1.6) * words
        env = np.convolve(env, np.ones(240) / 240, mode="same")
        # intonation: slow drift + vibrato
        pitch = f0 * (1 + 0.12 * np.sin(2 * np.pi * 0.35 * t) + 0.015 * np.sin(2 * np.pi * 5.5 * t))
        phase = 2 * np.pi * np.cumsum(pitch) / sr
        voiced = sum((0.6 / k) * np.sin(k * phase) for k in range(1, 7))
        breath = 0.04 * rng.standard_normal(n)
        wav = (voiced + breath) * env
        fade = int(0.03 * sr)
        wav[:fade] *= np.linspace(0, 1, fade)
        wav[-fade:] *= np.linspace(1, 0, fade)
        return (0.45 * wav / (np.abs(wav).max() + 1e-6)).astype(np.float32)

    def stream(self, text, *, voice, params, **_):
        f0 = 110.0 + sum(map(ord, voice.speaker_id)) % 100
        for section in parse(text):
            speed = params.speed * (STYLES[section.style].speed if section.style else 1)
            for piece, pause in plan_chunks(section.text, last_pause=section.pause):
                time.sleep(0.25 + 0.003 * len(piece))
                yield with_pause(self._babble(piece, f0, speed), self.sampling_rate, pause)

    def synthesize(self, text, **kw):
        return np.concatenate(list(self.stream(text, **kw)))


# --------------------------------------------------------------------------- helpers
def _gr():
    import gradio as gr
    return gr


def _write_wav(wav: np.ndarray, sr: int) -> str:
    import soundfile as sf
    path = os.path.join(_OUT_DIR, f"darija-{uuid.uuid4().hex[:12]}.wav")
    sf.write(path, wav, sr, subtype="PCM_16")
    return path


def _error(message: str) -> Exception:
    return _gr().Error(message)


def _check_text(text: Optional[str]) -> str:
    text = _INVISIBLE.sub("", text or "").strip()
    if not text:
        raise _error("Write something first")
    if len(text) > MAX_CHARS:
        raise _error(f"That is too long. The limit is {MAX_CHARS} characters.")
    return text


def _request(text, language, speaker, model, num_step, speed, normalize, tashkeel):
    """Check a generation request. Returns the model to use, the text and its options."""
    text = _check_text(text)
    if language not in LANGUAGES:
        raise _error(f"unknown language: {language}")
    if model not in _STATE["labels"]:
        raise _error("That model does not exist")
    try:
        voice = _STATE["voices"].get(speaker or "")
    except KeyError:
        raise _error("That voice no longer exists. Choose another one.")
    params = GenerationParams(num_step=int(np.clip(num_step or 32, 4, 64)), speed=float(np.clip(speed or 1.0, 0.5, 2.0)))
    if tashkeel and language != "en" and _STATE["tashkeel"].available:
        try:
            text = _STATE["tashkeel"](text)
        except RuntimeError:                  # better without the marks than no audio
            log.warning("Reading without tashkeel")
    return _model(model), text, dict(voice=voice, language=language, normalize=bool(normalize), params=params)


def _model(model_id: str):
    """The model, loaded the first time it is chosen. A free GPU has room for two, so a third
    takes the place of the one used longest ago."""
    loaded = _STATE["tts"]
    if model_id in loaded:
        loaded[model_id] = loaded.pop(model_id)          # now the most recently used
        return loaded[model_id]
    if len(loaded) >= MAX_LOADED:
        import gc
        import torch
        del loaded[next(iter(loaded))]
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    try:
        loaded[model_id] = load_model(*_STATE["repos"][model_id])
    except Exception:
        log.exception("Could not load %s", model_id)
        raise _error(f"{_STATE['labels'][model_id]} could not be loaded. Choose another model.")
    return loaded[model_id]


# --------------------------------------------------------------------------- endpoints
def api_info() -> dict:
    return {
        "version": __version__,
        "models": [{"id": k, "label": _STATE["labels"][k]} for k in _STATE["labels"]],
        "device": _STATE["device"],
        "mock": _STATE["device"] == "mock",
        "max_chars": MAX_CHARS,
        "tashkeel": _STATE["tashkeel"].available,
        "cleaning": cleaning.available(),
        "speakers": [{**s.to_public(), "audio_url": f"voices/{s.speaker_id}"} for s in _STATE["voices"].all()],
        "examples": EXAMPLES,
    }


def api_tashkeel(text: str) -> str:
    try:
        return _STATE["tashkeel"](_check_text(text))
    except RuntimeError:
        raise _error("The free AI for tashkeel did not answer. It may have reached its limit. Try again later, or add the marks by hand.")


def api_clean(recording) -> str:
    """A recording without its noise, for the user to hear and then clone."""
    target = os.path.join(_OUT_DIR, f"clean_{uuid.uuid4().hex}.wav")
    try:
        cleaning.clean_file(str(recording), target)
    except Exception:
        log.exception("Cleaning failed")
        raise _error("This recording could not be cleaned, so it is used as it is")
    return target


def api_save_voice(name, gender, files, meta) -> str:
    """Keep a voice for next time. Returns its id.

    files: one clip per entry of `meta`, a JSON list of {"key": one of CLIPS, "text": what is said,
    "parts": [[second where a sentence ends, its words], ...]}.
    """
    meta = json.loads(meta or "[]")
    files = files or []
    if len(files) != len(meta) or any(m.get("key") not in CLIPS for m in meta):
        raise _error("The recordings did not arrive complete. Try again.")
    clips = {m["key"]: Clip(str(f), (m.get("text") or "").strip(),
                            tuple((float(end), str(words)) for end, words in m.get("parts") or ())) for f, m in zip(files, meta)}
    if not any(k in clips for k in LANGUAGE_CLIPS):
        raise _error("Record your voice first")
    # The model needs the exact words of a clip, so write them down if the user did not.
    for key, clip in clips.items():
        clip.text = clip.text or ("sample text" if _STATE["device"] == "mock" else transcribe(clip.path))
        if not clip.text:
            raise _error(f"No words were heard in the {key} recording")
    gender = "female" if gender == "female" else "male"
    return _STATE["voices"].save((name or "").strip()[:40] or "My voice", gender, clips).speaker_id


def api_delete_voice(speaker_id) -> str:
    try:
        _STATE["voices"].delete(speaker_id or "")
    except KeyError:
        raise _error("That voice can't be removed")
    return speaker_id


def api_stream(*request):
    tts, text, options = _request(*request)
    sr = tts.sampling_rate
    t0 = time.perf_counter()
    ttfa, audio, files = None, 0.0, []
    for chunk in tts.stream(text, **options):
        now = time.perf_counter() - t0
        ttfa = now if ttfa is None else ttfa
        audio += len(chunk) / sr
        path = _write_wav(np.asarray(chunk, dtype=np.float32), sr)
        files.append(path)
        # `files` lists every chunk so far: Gradio streams generator outputs as diffs that the
        # JS client applies to one shared object, so a slow consumer can see a later message's
        # file in place of an earlier one. The cumulative list lets the UI never miss a chunk.
        yield path, {"total": round(now, 3), "audio": round(audio, 3), "rtf": round(now / audio, 3),
                     "ttfa": round(ttfa, 3), "files": list(files)}


def api_synthesize(*request):
    tts, text, options = _request(*request)
    t0 = time.perf_counter()
    wav = np.asarray(tts.synthesize(text, **options), dtype=np.float32)
    if not len(wav):
        raise _error("There is nothing to read in that text")
    total, audio = time.perf_counter() - t0, len(wav) / tts.sampling_rate
    return _write_wav(wav, tts.sampling_rate), {"total": round(total, 3), "audio": round(audio, 3),
                                                "rtf": round(total / audio, 3), "ttfa": round(total, 3)}


def build_api():
    """Gradio Blocks exposing the endpoints (no visible UI; the React app is the UI)."""
    gr = _gr()
    with gr.Blocks(title="Darija Studio API", analytics_enabled=False) as demo:
        gr.Markdown("### Darija Studio API\nThe web UI is served at the site root.")
        with gr.Row(visible=False):
            name = gr.Textbox()
            gender = gr.Textbox()
            text = gr.Textbox()
            language = gr.Textbox()
            model = gr.Textbox()
            speaker = gr.Textbox()
            recording = gr.File(type="filepath")
            files = gr.File(type="filepath", file_count="multiple")
            meta = gr.Textbox()
            num_step = gr.Number()
            speed = gr.Number()
            normalize = gr.Checkbox()
            tashkeel = gr.Checkbox()
            out_file = gr.File()
            out_json = gr.JSON()
            out_text = gr.Textbox()
            btn = gr.Button()
        inputs = [text, language, speaker, model, num_step, speed, normalize, tashkeel]
        btn.click(api_info, None, out_json, api_name="info", concurrency_limit=None)
        btn.click(api_tashkeel, [text], out_text, api_name="tashkeel", concurrency_limit=4)
        btn.click(api_clean, [recording], out_file, api_name="clean", concurrency_limit=1)
        btn.click(api_delete_voice, [speaker], out_text, api_name="delete_voice")
        # One GPU: jobs wait for each other.
        gpu = dict(concurrency_id="gpu", concurrency_limit=1)
        btn.click(api_save_voice, [name, gender, files, meta], out_text, api_name="save_voice", **gpu)
        btn.click(api_synthesize, inputs, [out_file, out_json], api_name="synthesize", **gpu)
        btn.click(api_stream, inputs, [out_file, out_json], api_name="stream", **gpu)
    return demo


# --------------------------------------------------------------------------- app
def load(models=tuple(MODELS), trained: Sequence[tuple] = (),
         voices_dir: str = "my_voices", tashkeel: Sequence[Optional[Ask]] = (), mock: bool = False) -> None:
    """Load the models and the voices into the server state.

    models:       ids from ``engine.MODELS``.
    trained:      LoRA add-ons trained on the user's voice, offered first: (name, the model it was
                  trained on, its folder, strength). An add-on only fits the model it was trained on.
    tashkeel:     where to ask for tashkeel, in order (see ``tashkeel.py``). Empty: no tashkeel.
    """
    _STATE["voices"] = SpeakerRegistry(voices_dir)
    if cleaning.available():
        threading.Thread(target=cleaning.warm_up, daemon=True).start()
    _STATE["tashkeel"] = Tashkeel(*tashkeel)
    _STATE["labels"] = {k: MODELS[k][0] for k in models}
    if mock:
        _STATE.update(tts={k: MockTTS() for k in models}, device="mock")
        return
    _STATE["tts"] = {}
    _STATE["repos"] = {k: (MODELS[k][1],) for k in models}
    mine = {f"mine{n}": t for n, t in enumerate(trained)}
    _STATE["labels"] = {**{k: t[0] for k, t in mine.items()}, **_STATE["labels"]}      # the first is the default
    _STATE["repos"].update({k: tuple(t[1:]) for k, t in mine.items()})
    _STATE["device"] = _model(next(iter(_STATE["labels"]))).device          # the others are loaded when they are chosen


def install_ui_routes(app) -> None:
    """Put the web UI routes in front of Gradio's own routes on its server app."""
    from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
    from starlette.routing import Mount, Route
    from starlette.staticfiles import StaticFiles

    index_html = os.path.join(WEBUI_DIR, "index.html")

    def index(request):
        if not os.path.isfile(index_html):
            return HTMLResponse("<h3>Darija Studio</h3><p>Web UI not built. Run <code>cd web && "
                                "npm install && npm run build</code>.</p>")
        return FileResponse(index_html, headers={"Cache-Control": "no-cache"})

    def voice_clip(request):
        try:
            path = _STATE["voices"].get(request.path_params["speaker_id"]).main.path
        except KeyError:
            return Response("unknown voice", status_code=404)
        return FileResponse(path)

    def healthz(request):
        return JSONResponse({"ok": True, "device": _STATE["device"]})

    routes = [Route("/", index), Route("/voices/{speaker_id}", voice_clip), Route("/healthz", healthz)]
    ui_assets = os.path.join(WEBUI_DIR, "ui")
    if os.path.isdir(ui_assets):
        routes.append(Mount("/ui", StaticFiles(directory=ui_assets), name="studio-ui"))
    app.router.routes[0:0] = routes            # first match wins -> these override Gradio's "/"


def launch(port: int = 7860, share: bool = False, block: bool = False, **load_options) -> Optional[str]:
    """Serve the studio and return its public link, if `share` asks for one.

    `load_options` go to `load`. Without `share`, only this machine (or Colab's own private
    proxy) can reach it. With it, anyone who has the link can.
    """
    _gr().close_all()                # running the notebook cell again must free the port
    load(**load_options)
    demo = build_api()
    app, _, public_url = demo.launch(server_name="127.0.0.1", server_port=port, share=share,
                                     prevent_thread_lock=True, allowed_paths=[_OUT_DIR], ssr_mode=False,
                                     inbrowser=False, inline=False, quiet=True, show_error=True)
    install_ui_routes(app)
    if block:
        demo.block_thread()
    return public_url


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    mock = os.environ.get("DARIJA_MOCK") == "1"
    launch(mock=mock, voices_dir=os.environ.get("DARIJA_VOICES", "my_voices"), block=True,
           tashkeel=[lambda prompt: re.sub("([ء-ي])(?=[ \\n]|$)", "\\1ْ", prompt.split("Text:\n")[-1])] if mock else [])
