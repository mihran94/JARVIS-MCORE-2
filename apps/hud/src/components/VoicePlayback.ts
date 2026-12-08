const GEMINI_SAMPLE_RATE = 24_000;

/** Schedule Gemini PCM on the local speaker without waiting for the finished WAV. */
export class VoicePlayback {
  started = false;
  stopped = false;
  private nextTime = 0;
  private pending = new Set<AudioBufferSourceNode>();
  private resolveDrain?: () => void;

  constructor(private readonly context: AudioContext) {}

  enqueue(pcm: string): number | undefined {
    if (!pcm || this.stopped || this.context.state !== 'running') return;
    const raw = atob(pcm);
    if (raw.length % 2 !== 0) throw new Error('Gemini returned incomplete audio.');
    const buffer = this.context.createBuffer(1, raw.length / 2, GEMINI_SAMPLE_RATE);
    const output = buffer.getChannelData(0);
    for (let index = 0; index < output.length; index++) {
      const sample = raw.charCodeAt(index * 2) | (raw.charCodeAt(index * 2 + 1) << 8);
      output[index] = (sample & 0x8000 ? sample - 0x10000 : sample) / 0x8000;
    }

    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.context.destination);
    source.onended = () => {
      source.disconnect();
      this.pending.delete(source);
      if (this.pending.size === 0) this.resolveDrain?.();
    };
    const now = this.context.currentTime;
    const start = this.nextTime > now ? this.nextTime : now + 0.06;
    source.start(start);
    this.pending.add(source);
    this.nextTime = start + buffer.duration;
    this.started = true;
    return (start - now + (this.context.baseLatency || 0) + (this.context.outputLatency || 0)) * 1000;
  }

  async drained(): Promise<void> {
    if (this.pending.size) await new Promise<void>(resolve => { this.resolveDrain = resolve; });
    if (this.stopped) return;
    // AudioBufferSource ends at the render graph. Windows still has speaker data queued.
    const deviceLatency = (this.context.baseLatency || 0) + (this.context.outputLatency || 0);
    const echoTail = Math.min(900, 400 + deviceLatency * 1000);
    await new Promise(resolve => window.setTimeout(resolve, echoTail));
  }

  stop(): void {
    this.stopped = true;
    for (const source of this.pending) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
    this.pending.clear();
    this.resolveDrain?.();
  }
}
