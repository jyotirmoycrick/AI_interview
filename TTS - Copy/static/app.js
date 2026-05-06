const ttsForm = document.getElementById("ttsForm");
const ttsStatus = document.getElementById("ttsStatus");
const ttsAudio = document.getElementById("ttsAudio");
const currentSpeaker = document.getElementById("currentSpeaker");
const recordButton = document.getElementById("recordButton");
const sttStatus = document.getElementById("sttStatus");
const recordedAudio = document.getElementById("recordedAudio");
const transcription = document.getElementById("transcription");

ttsForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  ttsStatus.textContent = "Generating speech locally...";
  ttsAudio.removeAttribute("src");

  const formData = new FormData(ttsForm);
  const response = await fetch("/api/tts", { method: "POST", body: formData });
  const payload = await response.json();

  if (!response.ok) {
    ttsStatus.textContent = payload.error || "TTS failed.";
    return;
  }

  currentSpeaker.textContent = payload.speaker;
  ttsAudio.src = `${payload.audio_url}?t=${Date.now()}`;
  ttsStatus.textContent = "Generated.";
});

recordButton.addEventListener("click", async () => {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    sttStatus.textContent = "Browser microphone recording is unavailable.";
    return;
  }

  recordButton.disabled = true;
  sttStatus.textContent = "Recording for 5 seconds...";
  transcription.textContent = "";

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    const recorder = new MediaRecorder(stream, { mimeType });
    const chunks = [];

    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };

    const done = new Promise((resolve) => {
      recorder.onstop = resolve;
    });

    recorder.start();
    await new Promise((resolve) => setTimeout(resolve, 5000));
    recorder.stop();
    stream.getTracks().forEach((track) => track.stop());
    await done;

    const blob = new Blob(chunks, { type: mimeType });
    recordedAudio.src = URL.createObjectURL(blob);

    sttStatus.textContent = "Transcribing locally...";
    const formData = new FormData();
    formData.append("audio", blob, "recording.webm");
    const response = await fetch("/api/stt", { method: "POST", body: formData });
    const payload = await response.json();

    if (!response.ok) {
      sttStatus.textContent = payload.error || "STT failed.";
      return;
    }

    transcription.textContent = payload.text || "(no speech detected)";
    sttStatus.textContent = "Transcribed.";
  } catch (error) {
    sttStatus.textContent = error.message || String(error);
  } finally {
    recordButton.disabled = false;
  }
});
