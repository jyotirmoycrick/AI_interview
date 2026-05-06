/**
 * vapi.sdk.ts — stub that replaces the old @vapi-ai/web SDK.
 * All voice functionality is now handled by LocalVoiceEngine
 * (lib/local-voice-engine.ts) which talks to the local FastAPI
 * server running in "TTS - Copy/app.py" on port 7860.
 *
 * This file is kept so that any legacy import of `vapi` from this
 * module does not break the build.  Nothing here calls Vapi's cloud.
 */

export const vapi = {
  /** No-op: voice is handled by LocalVoiceEngine */
  start: async () => {},
  stop: async () => {},
  on: (_event: string, _cb: (...args: unknown[]) => void) => {},
};
