/**
 * Gapless sequential WebAudio playback queue for streaming TTS WAV chunks.
 * Exposes live RMS mouth-openness level (0..1) for real-time 3D VRM lip-sync.
 */
export class VoicePlaybackQueue {
  private ctx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private dataArray: Uint8Array<ArrayBuffer> | null = null;
  private queue: ArrayBuffer[] = [];
  private playing = false;
  private currentSource: AudioBufferSourceNode | null = null;
  private onSpeakingChange?: (speaking: boolean) => void;

  constructor(onSpeakingChange?: (speaking: boolean) => void) {
    this.onSpeakingChange = onSpeakingChange;
  }

  private ensureContext(): AudioContext {
    if (!this.ctx) {
      this.ctx = new AudioContext();
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.55;
      this.analyser.connect(this.ctx.destination);
      this.dataArray = new Uint8Array(this.analyser.frequencyBinCount);
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  enqueueBase64Wav(base64Audio: string): void {
    const binStr = atob(base64Audio);
    const bytes = new Uint8Array(binStr.length);
    for (let i = 0; i < binStr.length; i++) {
      bytes[i] = binStr.charCodeAt(i);
    }
    this.queue.push(bytes.buffer);
    if (!this.playing) {
      void this.playNext();
    }
  }

  stop(): void {
    this.queue = [];
    if (this.currentSource) {
      try {
        this.currentSource.stop();
      } catch {
        // ignore already stopped
      }
      this.currentSource = null;
    }
    this.playing = false;
    this.onSpeakingChange?.(false);
  }

  getMouthLevel(): number {
    if (!this.playing || !this.analyser || !this.dataArray) return 0;
    this.analyser.getByteTimeDomainData(this.dataArray);
    let sumSq = 0;
    for (let i = 0; i < this.dataArray.length; i++) {
      const normalized = (this.dataArray[i] - 128) / 128;
      sumSq += normalized * normalized;
    }
    const rms = Math.sqrt(sumSq / this.dataArray.length);
    return Math.min(1, Math.max(0, rms * 5.2));
  }

  private async playNext(): Promise<void> {
    const nextBuf = this.queue.shift();
    if (!nextBuf) {
      this.playing = false;
      this.onSpeakingChange?.(false);
      return;
    }

    this.playing = true;
    this.onSpeakingChange?.(true);

    try {
      const ctx = this.ensureContext();
      const decoded = await ctx.decodeAudioData(nextBuf.slice(0));
      const src = ctx.createBufferSource();
      src.buffer = decoded;
      src.connect(this.analyser!);
      this.currentSource = src;
      src.onended = () => {
        this.currentSource = null;
        void this.playNext();
      };
      src.start();
    } catch {
      void this.playNext();
    }
  }
}
