"""
Darija Studio web server: a React UI on top of a small Gradio API.

    /            the web UI (built into ``darija_studio/webui``, sources in ``web/``)
    /voices/<id> the clip of a voice
    everything else: the Gradio app

Gradio endpoints: info, normalize, save_voice, delete_voice, synthesize, stream.

    DARIJA_MOCK=1 python -m darija_studio.server     # no model or GPU: fake audio, for UI work

Adapted from VoiceTut-TTS (Apache-2.0, Mohammed Aly).
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
import uuid
from typing import Optional

import numpy as np

from . import __version__
from .engine import LANGUAGES, MODELS, GenerationParams, plan_chunks, with_pause
from .normalization import ArabicNormalizer
from .speakers import SpeakerRegistry

log = logging.getLogger("darija_studio.server")

WEBUI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui")
MAX_CHARS = 3000

EXAMPLES = {
    "ary": [
        "بصراحة، هاد الفكرة عجباتني بزاف، وغادي نبداو نخدمو عليها من غدا.",
        "اليوم الجو زوين بزاف، يلاه نخرجو نتمشاو شوية ونشربو شي قهوة.",
        "البارح نعست معطل، وفقت الصباح عيان بزاف.",
        "ماما وجدات الكسكس، ما تعطلش علينا راه غادي يبرد.",
        "شحال هادي ما تلاقينا، خاصنا نديرو شي نهار ونجمعو الدراري.",
        "ما تقلقش، كلشي غادي يدوز مزيان إن شاء الله.",
        "واش عارف شحال ديال الوقت كتضيع كل نهار قدام التيليفون؟",
        "الطريق كانت عامرة، بقيت ساعة كاملة وأنا واقف فالزحام.",
        "جرب بيديك وشوف، أنا ما غادي نقول ليك والو.",
        # Darija + English
        "هاد ال AI tool غادي تبدل ليك الخدمة ديالك كاملة، وفابور.",
        "عندنا meeting غدا فالصباح، وجد ال presentation ديالك.",
        "دير follow باش يوصلك الجديد، وكتب ليا فال comments شنو بان ليك.",
        "ال app كتوقف ليا كل ما حليت ال settings، خاصنا نديرو update.",
        "ماشي خاصك تكون developer باش تصاوب ال website ديالك.",
        "وصلت لهاد ال result غير بثلاثة ديال ال prompts.",
        # numbers, dates, prices, phones
        "عندنا موعد نهار 15/11/2026 مع 3:30، ما تنساش.",
        "كاين تخفيض ديال 30% على كلشي، غير هاد السيمانة وصافي.",
        "الثمن ديالها غير 250 درهم، والتوصيل فابور.",
        "إلا بغيتي شي حاجة، عيط ليا ف 0612345678.",
        "القطار كيخرج مع 7:45 د الصباح، خاصنا نكونو تما بكري.",
    ],
    "arb": [
        "صباح الخير، أتمنى لكم يوما مليئا بالنجاح والنشاط.",
        "التعلم المستمر هو المفتاح الحقيقي للتقدم في الحياة.",
        "يعقد الاجتماع يوم الخميس على الساعة 3:30 في القاعة الكبرى.",
        "الذكاء الاصطناعي يغير طريقة عملنا وتفكيرنا كل يوم.",
        "لا تؤجل عمل اليوم إلى الغد، فالوقت أثمن ما نملك.",
        "المدينة القديمة هادئة في الصباح، ومزدحمة في المساء.",
    ],
    "en": [
        "Good morning! I hope you're ready for a productive week.",
        "The meeting has been moved to Thursday at 3:30, so please update your calendars.",
        "This one tool changed the way I work, and it's completely free.",
        "Your order of 3 items will arrive on 15/11/2026, and the total is $125.",
        "If you only remember one thing from this video, make it this.",
        "Follow for more, and tell me in the comments what you want to see next.",
    ],
}

# one dir for every generated wav (also whitelisted for Gradio file serving)
_OUT_DIR = os.path.join(tempfile.gettempdir(), "darija_studio_out")
os.makedirs(_OUT_DIR, exist_ok=True)

# tts: model id -> loaded model
_STATE: dict = {"tts": {}, "labels": {}, "voices": None, "device": ""}


# --------------------------------------------------------------------------- mock engine
class MockTTS:
    """Model-free stand-in (``DARIJA_MOCK=1``) so the web UI can be built and previewed
    without torch, OmniVoice or a GPU. Produces speech-like synthetic audio whose length
    follows the text, so waveforms, streaming and metrics all behave realistically."""

    sampling_rate = 24000

    def __init__(self):
        self.normalizer = ArabicNormalizer()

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

    def stream(self, text, *, ref_audio, params, **_):
        f0 = 110.0 + sum(map(ord, os.path.basename(ref_audio))) % 100
        for piece, pause in plan_chunks(text):
            time.sleep(0.25 + 0.003 * len(piece))
            yield with_pause(self._babble(piece, f0, params.speed), self.sampling_rate, pause)

    def transcribe(self, path):
        return "نص تجريبي"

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
    text = (text or "").strip()
    if not text:
        raise _error("كتب شي نص هو الأول")
    if len(text) > MAX_CHARS:
        raise _error(f"النص طويل بزاف، الحد هو {MAX_CHARS} حرف")
    return text


def _request(text, language, speaker, model, num_step, speed, normalize):
    """Check a generation request. Returns the model to use, the text and its options."""
    text = _check_text(text)
    if language not in LANGUAGES:
        raise _error(f"unknown language: {language}")
    if model not in _STATE["tts"]:
        raise _error("هاد الموديل ما كاينش")
    try:
        voice = _STATE["voices"].get(speaker or "")
    except KeyError:
        raise _error("هاد الصوت ما بقاش كاين، ختار واحد آخر")
    params = GenerationParams(num_step=int(np.clip(num_step or 32, 4, 64)), speed=float(np.clip(speed or 1.0, 0.5, 2.0)))
    return _STATE["tts"][model], text, dict(ref_audio=voice.audio_path, ref_text=voice.reference_text,
                                            language=language, normalize=bool(normalize), params=params)


# --------------------------------------------------------------------------- endpoints
_normalizer = ArabicNormalizer()


def api_info() -> dict:
    return {
        "version": __version__,
        "models": [{"id": k, "label": _STATE["labels"][k]} for k in _STATE["tts"]],
        "device": _STATE["device"],
        "mock": _STATE["device"] == "mock",
        "max_chars": MAX_CHARS,
        "speakers": [{**s.to_public(), "audio_url": f"voices/{s.speaker_id}"} for s in _STATE["voices"].all()],
        "examples": EXAMPLES,
    }


def api_normalize(text: str, language: str = "ary") -> str:
    return _normalizer.normalize(text or "", language=language)


def api_save_voice(name, gender, ref_audio, ref_text) -> str:
    """Keep a voice for next time. Returns its id."""
    name, ref_text = (name or "").strip()[:40], (ref_text or "").strip()
    if not ref_audio:
        raise _error("سجل ولا طلع صوتك هو الأول")
    # The model needs the exact words of the clip, so write them down if the user did not.
    ref_text = ref_text or next(iter(_STATE["tts"].values())).transcribe(ref_audio)
    if not ref_text:
        raise _error("ما سمعنا حتى كلمة فهاد التسجيل")
    gender = "female" if gender == "female" else "male"
    return _STATE["voices"].save(name or "صوتي", gender, ref_audio, ref_text).speaker_id


def api_delete_voice(speaker_id) -> str:
    try:
        _STATE["voices"].delete(speaker_id or "")
    except KeyError:
        raise _error("هاد الصوت ما يمكنش يتحيد")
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
        raise _error("ما كاين حتى كلمة تتقرا فهاد النص")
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
            ref_audio = gr.File(type="filepath")
            ref_text = gr.Textbox()
            num_step = gr.Number()
            speed = gr.Number()
            normalize = gr.Checkbox()
            out_file = gr.File()
            out_json = gr.JSON()
            out_text = gr.Textbox()
            btn = gr.Button()
        inputs = [text, language, speaker, model, num_step, speed, normalize]
        btn.click(api_info, None, out_json, api_name="info", concurrency_limit=None)
        btn.click(api_normalize, [text, language], out_text, api_name="normalize", concurrency_limit=None)
        btn.click(api_delete_voice, [speaker], out_text, api_name="delete_voice")
        # One GPU: jobs wait for each other.
        gpu = dict(concurrency_id="gpu", concurrency_limit=1)
        btn.click(api_save_voice, [name, gender, ref_audio, ref_text], out_text, api_name="save_voice", **gpu)
        btn.click(api_synthesize, inputs, [out_file, out_json], api_name="synthesize", **gpu)
        btn.click(api_stream, inputs, [out_file, out_json], api_name="stream", **gpu)
    return demo


# --------------------------------------------------------------------------- app
def load(models=tuple(MODELS), adapter: Optional[str] = None, adapter_base: Optional[str] = None,
         voices_dir: str = "my_voices", extra_voices: Optional[str] = None, mock: bool = False) -> None:
    """Load the models and the voices into the server state.

    models:       ids from ``engine.MODELS``.
    adapter:      folder of a LoRA add-on trained on the user's voice, offered as one more model.
    adapter_base: the model it was trained on. An add-on only fits that one.
    extra_voices: a VoiceTut ``references.json``, whose Egyptian voices are added to the list.
    """
    _STATE["voices"] = SpeakerRegistry(voices_dir, extra_voices)
    _STATE["labels"] = {k: MODELS[k][0] for k in models}
    if mock:
        _STATE.update(tts={k: MockTTS() for k in models}, device="mock")
        return
    from .engine import DarijaTTS
    _STATE["tts"] = {}
    if adapter:
        _STATE["labels"]["mine"] = "الموديل ديالي"
        _STATE["tts"]["mine"] = DarijaTTS.from_pretrained(adapter_base, adapter)
    for k in models:
        _STATE["tts"][k] = DarijaTTS.from_pretrained(MODELS[k][1])
    _STATE["device"] = str(next(iter(_STATE["tts"].values())).model.device)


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
            path = _STATE["voices"].get(request.path_params["speaker_id"]).audio_path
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
    launch(mock=os.environ.get("DARIJA_MOCK") == "1", voices_dir=os.environ.get("DARIJA_VOICES", "my_voices"), block=True)
