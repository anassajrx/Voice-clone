import { useCallback, useEffect, useRef, useState } from "react";

/** Records the microphone. `level` follows the voice, 0 to 1. */
export function useRecorder(onDone: (audio: Blob) => void, onDenied: () => void, maxSeconds: number) {
  const [on, setOn] = useState(false);
  const [level, setLevel] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const stopRef = useRef<((keep: boolean) => void) | null>(null);
  const alive = useRef(true);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      stopRef.current?.(false);
    };
  }, []);

  const start = useCallback(async () => {
    if (stopRef.current) return;
    stopRef.current = () => {}; // taken, while the browser asks for the microphone
    let stream: MediaStream;
    try {
      // Voice-call processing thins a voice out, so it is off: the clone should hear the real one.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true, channelCount: 1 },
      });
    } catch {
      stopRef.current = null;
      if (alive.current) onDenied();
      return;
    }
    if (!alive.current) return stream.getTracks().forEach((t) => t.stop());

    const mr = new MediaRecorder(stream, { audioBitsPerSecond: 256000 });
    const parts: Blob[] = [];
    const ac = new AudioContext();
    const an = ac.createAnalyser();
    an.fftSize = 512;
    ac.createMediaStreamSource(stream).connect(an);
    const buf = new Uint8Array(an.fftSize);
    const t0 = performance.now();
    let keep = true;
    let smooth = 0;
    let raf = 0;
    const tick = (t: number) => {
      an.getByteTimeDomainData(buf);
      let peak = 0;
      for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128);
      smooth += (Math.min(1, peak * 1.8) - smooth) * 0.25;
      setLevel(smooth);
      const s = Math.max(0, (t - t0) / 1000);
      setSeconds(s);
      if (s >= maxSeconds) stopRef.current?.(true);
      else raf = requestAnimationFrame(tick);
    };
    mr.ondataavailable = (e) => e.data.size && parts.push(e.data);
    mr.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      void ac.close();
      stopRef.current = null;
      if (!alive.current) return;
      setOn(false);
      setLevel(0);
      if (keep && parts.length) done.current(new Blob(parts, { type: mr.mimeType }));
    };
    stopRef.current = (k) => {
      keep = k;
      cancelAnimationFrame(raf);
      if (mr.state !== "inactive") mr.stop();
    };
    mr.start();
    setSeconds(0);
    setOn(true);
    raf = requestAnimationFrame(tick);
  }, [maxSeconds, onDenied]);

  return { on, level, seconds, start, stop: useCallback(() => stopRef.current?.(true), []) };
}
