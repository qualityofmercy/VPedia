/**
 * Browser Web Audio API pipeline for Gemini Live API:
 * - Captures 16 kHz PCM16 mono mic audio via an inline AudioWorklet
 * - Optional shop-floor 80dB ambient noise bed + speech-band filter
 * - Plays 24 kHz PCM16 mono audio chunks from Gemini with <50ms barge-in flush
 */

const CAPTURE_WORKLET_CODE = `
class Pcm16CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = [];
    this.targetChunkSize = 1600; // 100ms at 16kHz
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0]) return true;
    const channel = input[0];
    let sumSq = 0;

    for (let i = 0; i < channel.length; i++) {
      const sample = Math.max(-1, Math.min(1, channel[i]));
      sumSq += sample * sample;
      const int16 = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      this.buffer.push(int16);
    }

    const rms = Math.sqrt(sumSq / channel.length);

    if (this.buffer.length >= this.targetChunkSize) {
      const out = new Int16Array(this.buffer.splice(0, this.targetChunkSize));
      this.port.postMessage({ pcm: out.buffer, rms }, [out.buffer]);
    } else {
      this.port.postMessage({ rms });
    }
    return true;
  }
}
registerProcessor("pcm16-capture-processor", Pcm16CaptureProcessor);
`;

export class PcmPlayerQueue {
  private ctx: AudioContext | null = null;
  private nextStartTime = 0;
  private activeSources = new Set<AudioBufferSourceNode>();
  private onSpeakingChange?: (speaking: boolean) => void;

  constructor(onSpeakingChange?: (speaking: boolean) => void) {
    this.onSpeakingChange = onSpeakingChange;
  }

  private ensureContext(): AudioContext {
    if (!this.ctx || this.ctx.state === "closed") {
      this.ctx = new AudioContext({ sampleRate: 24000 });
      this.nextStartTime = this.ctx.currentTime;
    }
    if (this.ctx.state === "suspended") {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  unlock(): void {
    this.ensureContext();
  }

  /** Play subtle hands-free audio cues so a worker doesn't need to watch the screen. */
  playEarcon(kind: "listening" | "interrupted" | "confirm" | "verified"): void {
    try {
      const ctx = this.ensureContext();
      const now = ctx.currentTime;
      const notes: Record<typeof kind, { freq: number; dur: number; delay: number }[]> = {
        listening: [
          { freq: 523.25, dur: 0.075, delay: 0 },
          { freq: 659.25, dur: 0.09, delay: 0.07 },
        ],
        interrupted: [
          { freq: 440, dur: 0.05, delay: 0 },
          { freq: 330, dur: 0.06, delay: 0.045 },
        ],
        confirm: [
          { freq: 587.33, dur: 0.08, delay: 0 },
          { freq: 783.99, dur: 0.11, delay: 0.09 },
        ],
        verified: [
          { freq: 523.25, dur: 0.065, delay: 0 },
          { freq: 659.25, dur: 0.065, delay: 0.06 },
          { freq: 783.99, dur: 0.11, delay: 0.12 },
        ],
      };

      for (const n of notes[kind]) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(n.freq, now + n.delay);
        gain.gain.setValueAtTime(0.0001, now + n.delay);
        gain.gain.exponentialRampToValueAtTime(0.07, now + n.delay + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + n.delay + n.dur);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + n.delay);
        osc.stop(now + n.delay + n.dur + 0.02);
      }
    } catch {
      // Ignore audio cue failures if browser blocks audio
    }
  }

  enqueuePcm24k(buffer: ArrayBuffer): void {
    const ctx = this.ensureContext();
    const int16 = new Int16Array(buffer);
    if (int16.length === 0) return;

    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / 32768;
    }

    const audioBuffer = ctx.createBuffer(1, float32.length, 24000);
    audioBuffer.copyToChannel(float32, 0);

    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);

    const now = ctx.currentTime;
    const startAt = Math.max(now + 0.015, this.nextStartTime);
    this.nextStartTime = startAt + audioBuffer.duration;

    this.activeSources.add(source);
    this.onSpeakingChange?.(true);

    source.onended = () => {
      this.activeSources.delete(source);
      if (this.activeSources.size === 0) {
        this.onSpeakingChange?.(false);
      }
    };

    source.start(startAt);
  }

  flush(): number {
    const t0 = performance.now();
    for (const src of this.activeSources) {
      try {
        src.stop();
        src.disconnect();
      } catch {
        // Ignore already stopped sources
      }
    }
    this.activeSources.clear();
    if (this.ctx) {
      this.nextStartTime = this.ctx.currentTime;
    }
    this.onSpeakingChange?.(false);
    return Number((performance.now() - t0).toFixed(2));
  }

  close(): void {
    this.flush();
    if (this.ctx && this.ctx.state !== "closed") {
      void this.ctx.close();
    }
    this.ctx = null;
  }
}

export class PlantNoiseSimulator {
  private ctx: AudioContext | null = null;
  private gainNode: GainNode | null = null;
  private running = false;

  start(): void {
    if (this.running) return;
    this.ctx = new AudioContext();
    const bufferSize = this.ctx.sampleRate * 2;
    const noiseBuffer = this.ctx.createBuffer(1, bufferSize, this.ctx.sampleRate);
    const data = noiseBuffer.getChannelData(0);

    // Synthesize industrial machine hum (110Hz + 220Hz motor harmonics + broadband air hiss)
    for (let i = 0; i < bufferSize; i++) {
      const t = i / this.ctx.sampleRate;
      const hum = 0.25 * Math.sin(2 * Math.PI * 108 * t) + 0.14 * Math.sin(2 * Math.PI * 216 * t);
      const hiss = (Math.random() * 2 - 1) * 0.22;
      data[i] = hum + hiss;
    }

    const src = this.ctx.createBufferSource();
    src.buffer = noiseBuffer;
    src.loop = true;

    const filter = this.ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = 1400;

    this.gainNode = this.ctx.createGain();
    this.gainNode.gain.value = 0.14;

    src.connect(filter);
    filter.connect(this.gainNode);
    this.gainNode.connect(this.ctx.destination);
    src.start();
    this.running = true;
  }

  stop(): void {
    if (!this.running) return;
    if (this.ctx && this.ctx.state !== "closed") {
      void this.ctx.close();
    }
    this.ctx = null;
    this.gainNode = null;
    this.running = false;
  }
}

export type FactoryNoiseProfile = "cnc_82db" | "press_85db";

export class MicCaptureManager {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private workletUrl: string | null = null;
  private noiseSource: AudioBufferSourceNode | null = null;
  private noiseGain: GainNode | null = null;
  private noiseMixEnabled = false;
  private noiseProfile: FactoryNoiseProfile = "cnc_82db";
  private baselineNoiseRms = 0.008;

  private buildNoiseBuffer(ctx: AudioContext, profile: FactoryNoiseProfile): AudioBuffer {
    const bufferSize = ctx.sampleRate * 2;
    const buf = ctx.createBuffer(1, bufferSize, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < bufferSize; i++) {
      const t = i / ctx.sampleRate;
      // 60Hz + 108Hz CNC motor rumble + broadband pneumatic hiss
      let v =
        0.24 * Math.sin(2 * Math.PI * 60 * t) +
        0.18 * Math.sin(2 * Math.PI * 108 * t) +
        (Math.random() * 2 - 1) * 0.16;
      if (profile === "press_85db") {
        // Hydraulic stamping thump every 0.5s
        const thump = 0.25 * Math.exp(-((t % 0.5) * 26)) * Math.sin(2 * Math.PI * 82 * t);
        v += thump;
      }
      data[i] = Math.max(-0.95, Math.min(0.95, v));
    }
    return buf;
  }

  async start(options: {
    noiseFilterEnabled: boolean;
    micNoiseMixEnabled?: boolean;
    noiseProfile?: FactoryNoiseProfile;
    onPcmChunk: (chunk: ArrayBuffer) => void;
    onRms: (rms: number, estSnrDb: number) => void;
  }): Promise<void> {
    this.noiseMixEnabled = Boolean(options.micNoiseMixEnabled);
    this.noiseProfile = options.noiseProfile ?? "cnc_82db";

    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        sampleRate: 16000,
        echoCancellation: true,
        noiseSuppression: options.noiseFilterEnabled,
        autoGainControl: true,
      },
    });

    this.ctx = new AudioContext({ sampleRate: 16000 });
    const blob = new Blob([CAPTURE_WORKLET_CODE], { type: "application/javascript" });
    this.workletUrl = URL.createObjectURL(blob);
    await this.ctx.audioWorklet.addModule(this.workletUrl);

    const source = this.ctx.createMediaStreamSource(this.stream);
    this.workletNode = new AudioWorkletNode(this.ctx, "pcm16-capture-processor");

    // Pre-DSP mixer node so optional 82-85 dB factory noise enters BEFORE the PPE DSP chain
    const mixBus = this.ctx.createGain();
    mixBus.gain.value = 1.0;
    source.connect(mixBus);

    // Optional mic-stream factory noise injector (proves real SNR resilience)
    this.noiseGain = this.ctx.createGain();
    this.noiseGain.gain.value = this.noiseMixEnabled ? (this.noiseProfile === "press_85db" ? 0.22 : 0.16) : 0.0;
    this.noiseSource = this.ctx.createBufferSource();
    this.noiseSource.buffer = this.buildNoiseBuffer(this.ctx, this.noiseProfile);
    this.noiseSource.loop = true;
    this.noiseSource.connect(this.noiseGain);
    this.noiseGain.connect(mixBus);
    this.noiseSource.start();

    this.workletNode.port.onmessage = (event: MessageEvent<{ pcm?: ArrayBuffer; rms: number }>) => {
      const rms = event.data.rms;
      if (rms < 0.04) {
        this.baselineNoiseRms = this.baselineNoiseRms * 0.96 + Math.max(0.002, rms) * 0.04;
      }
      const snrDb = Math.max(0, Math.min(35, Math.round(20 * Math.log10(Math.max(rms, 0.002) / Math.max(this.baselineNoiseRms, 0.002)))));
      options.onRms(rms, snrDb);
      if (event.data.pcm) {
        options.onPcmChunk(event.data.pcm);
      }
    };

    if (options.noiseFilterEnabled) {
      // PPE Headset DSP chain: 120Hz motor-rumble high-pass + 2.2kHz speech-band clarity boost + compressor
      const highpass = this.ctx.createBiquadFilter();
      highpass.type = "highpass";
      highpass.frequency.value = 120;

      const speechBoost = this.ctx.createBiquadFilter();
      speechBoost.type = "peaking";
      speechBoost.frequency.value = 2200;
      speechBoost.Q.value = 1.1;
      speechBoost.gain.value = 4.0;

      const compressor = this.ctx.createDynamicsCompressor();
      compressor.threshold.value = -24;
      compressor.ratio.value = 4;

      mixBus.connect(highpass);
      highpass.connect(speechBoost);
      speechBoost.connect(compressor);
      compressor.connect(this.workletNode);
    } else {
      mixBus.connect(this.workletNode);
    }
  }

  setMicNoiseMix(enabled: boolean, profile: FactoryNoiseProfile = "cnc_82db"): void {
    this.noiseMixEnabled = enabled;
    this.noiseProfile = profile;
    if (this.noiseGain && this.ctx) {
      this.noiseGain.gain.setTargetAtTime(
        enabled ? (profile === "press_85db" ? 0.22 : 0.16) : 0.0,
        this.ctx.currentTime,
        0.05
      );
    }
  }

  stop(): void {
    if (this.noiseSource) {
      try {
        this.noiseSource.stop();
        this.noiseSource.disconnect();
      } catch {
        // Ignore already stopped noise source
      }
      this.noiseSource = null;
    }
    this.noiseGain = null;
    if (this.workletNode) {
      this.workletNode.disconnect();
      this.workletNode = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.ctx && this.ctx.state !== "closed") {
      void this.ctx.close();
    }
    this.ctx = null;
    if (this.workletUrl) {
      URL.revokeObjectURL(this.workletUrl);
      this.workletUrl = null;
    }
  }
}
