/**
 * LocalVoiceEngine
 * Drop-in replacement for Vapi that uses:
 *   - Browser MediaRecorder API  → mic capture
 *   - /api/voice/stt             → faster-whisper (local)
 *   - /api/voice/chat            → Groq LLM
 *   - /api/voice/tts             → Coqui XTTS v2 (local)
 *   - Web Audio API              → playback
 */

export interface InterviewContext {
  role: string;
  level: string;
  type: string;
  techstack: string[];
  questions: string[];
}

export interface TranscriptEntry {
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
}

export type EngineStatus =
  | "idle"
  | "starting"
  | "speaking"   // AI is speaking (TTS playing)
  | "listening"  // Mic is recording
  | "thinking"   // LLM is generating
  | "ended"
  | "error";

export interface EngineCallbacks {
  onStatusChange?: (status: EngineStatus) => void;
  onTranscript?: (entry: TranscriptEntry) => void;
  onError?: (message: string) => void;
  onComplete?: () => void;
  onQuestionChange?: (index: number) => void;
}

// How long (ms) of silence after speech before we stop recording
const SILENCE_TIMEOUT_MS = 1800;
// Minimum recording length before we accept it
const MIN_RECORDING_MS = 500;
// Max recording length per turn
const MAX_RECORDING_MS = 60_000;

export class LocalVoiceEngine {
  private context: InterviewContext | null = null;
  private callbacks: EngineCallbacks = {};
  private conversationHistory: Array<{ role: "user" | "assistant"; content: string }> = [];
  private currentQuestionIndex = 0;
  private status: EngineStatus = "idle";
  private stopped = false;

  // Audio
  private mediaStream: MediaStream | null = null;
  private mediaRecorder: MediaRecorder | null = null;
  private audioChunks: Blob[] = [];
  private silenceTimer: ReturnType<typeof setTimeout> | null = null;
  private recordingStartTime = 0;
  private maxRecordingTimer: ReturnType<typeof setTimeout> | null = null;
  private audioContext: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private silenceCheckInterval: ReturnType<typeof setInterval> | null = null;

  on(event: string, cb: (...args: unknown[]) => void) {
    // Vapi-compatible event registration (no-op for unused events)
    if (event === "statusChange") this.callbacks.onStatusChange = cb as (s: EngineStatus) => void;
    if (event === "transcript") this.callbacks.onTranscript = cb as (e: TranscriptEntry) => void;
    if (event === "error") this.callbacks.onError = cb as (m: string) => void;
    if (event === "complete") this.callbacks.onComplete = cb;
    if (event === "questionChange") this.callbacks.onQuestionChange = cb as (i: number) => void;
  }

  setCallbacks(cbs: EngineCallbacks) {
    this.callbacks = { ...this.callbacks, ...cbs };
  }

  private setStatus(s: EngineStatus) {
    this.status = s;
    this.callbacks.onStatusChange?.(s);
  }

  getStatus(): EngineStatus {
    return this.status;
  }

  getCurrentQuestionIndex(): number {
    return this.currentQuestionIndex;
  }

  getTranscript(): TranscriptEntry[] {
    return this.conversationHistory.map((m) => ({
      role: m.role,
      content: m.content,
      timestamp: new Date(),
    }));
  }

  async start(context: InterviewContext, cbs?: EngineCallbacks) {
    if (this.status !== "idle" && this.status !== "ended" && this.status !== "error") return;

    this.context = context;
    this.conversationHistory = [];
    this.currentQuestionIndex = 0;
    this.stopped = false;
    if (cbs) this.callbacks = { ...this.callbacks, ...cbs };

    this.setStatus("starting");

    try {
      // Request mic access upfront
      this.mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      this.setStatus("error");
      this.callbacks.onError?.("Microphone access denied. Please allow microphone access and try again.");
      return;
    }

    // Kick off the first AI turn (greeting + first question)
    await this.runAITurn(null);
  }

  async stop() {
    this.stopped = true;
    this.stopRecording();
    this.clearTimers();
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((t) => t.stop());
      this.mediaStream = null;
    }
    if (this.audioContext) {
      await this.audioContext.close().catch(() => {});
      this.audioContext = null;
    }
    this.setStatus("ended");
    this.callbacks.onComplete?.();
  }

  // ─── AI Turn ────────────────────────────────────────────────────────────────

  private async runAITurn(userText: string | null) {
    if (this.stopped) return;
    if (!this.context) return;

    if (userText !== null) {
      this.conversationHistory.push({ role: "user", content: userText });
      this.callbacks.onTranscript?.({
        role: "user",
        content: userText,
        timestamp: new Date(),
      });
    }

    this.setStatus("thinking");

    try {
      const res = await fetch("/api/voice/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          messages: this.conversationHistory,
          interviewContext: {
            ...this.context,
            currentQuestionIndex: this.currentQuestionIndex,
          },
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error((err as { error?: string }).error || "Chat API failed");
      }

      const data = (await res.json()) as {
        reply: string;
        nextQuestionIndex: number;
        isComplete: boolean;
      };

      const { reply, nextQuestionIndex, isComplete } = data;

      this.conversationHistory.push({ role: "assistant", content: reply });
      this.callbacks.onTranscript?.({
        role: "assistant",
        content: reply,
        timestamp: new Date(),
      });

      if (nextQuestionIndex !== this.currentQuestionIndex) {
        this.currentQuestionIndex = nextQuestionIndex;
        this.callbacks.onQuestionChange?.(nextQuestionIndex);
      }

      // Speak the reply
      await this.speak(reply);

      if (isComplete || this.stopped) {
        await this.stop();
        return;
      }

      // After speaking, start listening for the candidate's answer
      await this.startListening();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unknown error";
      console.error("[LocalVoiceEngine] AI turn error:", msg);
      this.setStatus("error");
      this.callbacks.onError?.(msg);
    }
  }

  // ─── TTS ────────────────────────────────────────────────────────────────────

  private async speak(text: string): Promise<void> {
    if (this.stopped) return;
    this.setStatus("speaking");

    try {
      const res = await fetch("/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, language: "en" }),
      });

      if (!res.ok) {
        // TTS failed — fall back to browser speech synthesis
        await this.speakFallback(text);
        return;
      }

      const audioBuffer = await res.arrayBuffer();
      await this.playAudioBuffer(audioBuffer);
    } catch {
      // Network error or local server down — use browser TTS as fallback
      await this.speakFallback(text);
    }
  }

  private speakFallback(text: string): Promise<void> {
    return new Promise((resolve) => {
      if (!("speechSynthesis" in window)) {
        resolve();
        return;
      }
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.rate = 0.95;
      utterance.pitch = 1;
      utterance.onend = () => resolve();
      utterance.onerror = () => resolve();
      window.speechSynthesis.speak(utterance);
    });
  }

  private playAudioBuffer(buffer: ArrayBuffer): Promise<void> {
    return new Promise((resolve, reject) => {
      if (!this.audioContext || this.audioContext.state === "closed") {
        this.audioContext = new AudioContext();
      }
      const ctx = this.audioContext;

      ctx.decodeAudioData(
        buffer,
        (decoded) => {
          const source = ctx.createBufferSource();
          source.buffer = decoded;
          source.connect(ctx.destination);
          source.onended = () => resolve();
          source.start(0);
        },
        (err) => reject(err)
      );
    });
  }

  // ─── STT / Recording ────────────────────────────────────────────────────────

  private async startListening() {
    if (this.stopped || !this.mediaStream) return;
    this.setStatus("listening");
    this.audioChunks = [];
    this.recordingStartTime = Date.now();

    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";

    this.mediaRecorder = new MediaRecorder(this.mediaStream, { mimeType });

    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.audioChunks.push(e.data);
    };

    this.mediaRecorder.onstop = async () => {
      this.clearTimers();
      if (this.stopped) return;

      const duration = Date.now() - this.recordingStartTime;
      if (duration < MIN_RECORDING_MS || this.audioChunks.length === 0) {
        // Too short — listen again
        await this.startListening();
        return;
      }

      const blob = new Blob(this.audioChunks, { type: mimeType });
      await this.transcribeAndRespond(blob);
    };

    this.mediaRecorder.start(250); // collect chunks every 250ms

    // Set up silence detection via Web Audio API
    this.setupSilenceDetection();

    // Hard max recording limit
    this.maxRecordingTimer = setTimeout(() => {
      this.stopRecording();
    }, MAX_RECORDING_MS);
  }

  private setupSilenceDetection() {
    if (!this.mediaStream) return;

    try {
      if (!this.audioContext || this.audioContext.state === "closed") {
        this.audioContext = new AudioContext();
      }
      const ctx = this.audioContext;
      const source = ctx.createMediaStreamSource(this.mediaStream);
      this.analyser = ctx.createAnalyser();
      this.analyser.fftSize = 512;
      source.connect(this.analyser);

      const dataArray = new Uint8Array(this.analyser.frequencyBinCount);
      let lastSpeechTime = Date.now();

      this.silenceCheckInterval = setInterval(() => {
        if (!this.analyser || this.stopped) return;
        this.analyser.getByteFrequencyData(dataArray);
        const avg = dataArray.reduce((a, b) => a + b, 0) / dataArray.length;

        if (avg > 8) {
          // Speech detected
          lastSpeechTime = Date.now();
          if (this.silenceTimer) {
            clearTimeout(this.silenceTimer);
            this.silenceTimer = null;
          }
        } else {
          // Silence — start countdown if not already started
          const elapsed = Date.now() - lastSpeechTime;
          const recordingDuration = Date.now() - this.recordingStartTime;

          // Only trigger silence timeout if we've been recording for at least 1s
          if (elapsed > SILENCE_TIMEOUT_MS && recordingDuration > 1000 && !this.silenceTimer) {
            this.silenceTimer = setTimeout(() => {
              this.stopRecording();
            }, 100);
          }
        }
      }, 100);
    } catch {
      // Silence detection unavailable — use a fixed 10s timeout instead
      this.silenceTimer = setTimeout(() => {
        this.stopRecording();
      }, 10_000);
    }
  }

  private stopRecording() {
    this.clearTimers();
    if (
      this.mediaRecorder &&
      this.mediaRecorder.state !== "inactive"
    ) {
      this.mediaRecorder.stop();
    }
  }

  private clearTimers() {
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
    if (this.maxRecordingTimer) {
      clearTimeout(this.maxRecordingTimer);
      this.maxRecordingTimer = null;
    }
    if (this.silenceCheckInterval) {
      clearInterval(this.silenceCheckInterval);
      this.silenceCheckInterval = null;
    }
  }

  private async transcribeAndRespond(blob: Blob) {
    if (this.stopped) return;
    this.setStatus("thinking");

    try {
      const formData = new FormData();
      formData.append("audio", blob, "recording.webm");

      const res = await fetch("/api/voice/stt", {
        method: "POST",
        body: formData,
      });

      const data = await res.json() as {
        text?: string;
        confidence?: number;
        needs_repeat?: boolean;
        error?: string;
      };

      if (!res.ok) {
        throw new Error(data.error || "STT failed");
      }

      const text = (data.text || "").trim();
      const needsRepeat = data.needs_repeat ?? false;

      // Confidence-weighted repeat request — HireFlow novelty feature
      // If the STT engine flagged low confidence, ask the candidate to repeat
      // rather than silently accepting a garbled transcription.
      if (needsRepeat) {
        const repeatPrompt = "I'm sorry, I didn't catch that clearly. Could you please repeat your answer?";
        this.conversationHistory.push({ role: "assistant", content: repeatPrompt });
        this.callbacks.onTranscript?.({ role: "assistant", content: repeatPrompt, timestamp: new Date() });
        await this.speak(repeatPrompt);
        if (!this.stopped) await this.startListening();
        return;
      }

      if (!text) {
        // Truly empty — listen again silently
        await this.startListening();
        return;
      }

      await this.runAITurn(text);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Transcription error";
      console.error("[LocalVoiceEngine] STT error:", msg);
      this.setStatus("error");
      this.callbacks.onError?.(msg);
    }
  }
}
