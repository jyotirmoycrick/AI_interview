# HireFlow — AI Interview Platform
## FULL PROJECT STRUCTURE DOCUMENTATION

**Version:** 1.0  
**Date:** May 2026  
**Platform:** Next.js 15 (Frontend) + Python FastAPI (Backend) + scikit-learn ML Pipeline  
**Database:** Firebase Firestore  
**AI Models:** Whisper STT, Groq LLM, HuggingFace Qwen (fine-tuned), DSP Voice Conversion  

---

## TABLE OF CONTENTS

1. [Project Overview](#1-project-overview)
2. [System Architecture Diagram](#2-system-architecture-diagram)
3. [Frontend Structure](#3-frontend-structure)
   - 3.1 App Router Pages
   - 3.2 Components
   - 3.3 Constants & Types
   - 3.4 Firebase
   - 3.5 Public Assets
4. [Backend Structure (TTS - Copy)](#4-backend-structure-tts---copy)
   - 4.1 FastAPI Server
   - 4.2 Core Engine Modules (Deep Explanation)
   - 4.3 Scripts
   - 4.4 Data & Models
5. [API Routes (Next.js)](#5-api-routes-nextjs)
6. [Library Modules (lib/)](#6-library-modules-lib)
7. [Machine Learning Pipeline](#7-machine-learning-pipeline)
8. [Scripts & Automation](#8-scripts--automation)
9. [Deployment Files](#9-deployment-files)
10. [Configuration Files](#10-configuration-files)
11. [Data Files](#11-data-files)
12. [Experimental & Utility Files](#12-experimental--utility-files)
13. [Test Suite](#13-test-suite)
14. [File Classification Table](#14-file-classification-table)

---

## 1. PROJECT OVERVIEW

HireFlow is a full-stack AI-powered campus recruitment and interview platform. It serves three distinct user roles:

| Role | Description |
|------|-------------|
| **Candidate / Student** | Takes AI voice interviews, views feedback, tracks learning path |
| **College Admin** | Manages students, registration requests, interview drives, reports |
| **Organization / Recruiter** | Creates job profiles, tags colleges, runs interview drives, views analytics |

### Core Capabilities

- **AI Voice Interviews** — Real-time voice interviews using local Whisper STT + Groq LLM + DSP TTS
- **Adaptive Interview Intelligence (MAIIS)** — Classifies candidate state (CONFIDENT/NERVOUS/UNCLEAR/IRRELEVANT) and adapts questions in real time
- **Campus Recruitment Workflow** — Full pipeline: Job Profile → Tag Colleges → Interview Drive → Assign Students → Conduct Interviews → Finalize Results
- **NLP Evaluation** — Sentiment analysis, behavior analysis, linguistic quality scoring
- **Code Execution** — In-browser code editor with test case runner
- **PDF Report Generation** — Comprehensive interview reports exportable as PDF
- **Security Monitoring** — Anti-cheat system detecting tab switches, copy-paste, DevTools
- **Notification System** — Real-time notifications for all user roles

### Technology Stack

| Layer | Technology |
|-------|-----------|
| Frontend Framework | Next.js 15 (App Router, React 19) |
| Styling | Tailwind CSS v4, shadcn/ui components |
| Database | Firebase Firestore |
| Authentication | Firebase Auth |
| AI/LLM | Groq (llama-3.1-8b-instant), Google Gemini, HuggingFace Qwen |
| STT | faster-whisper (local, offline) |
| TTS | DSP Voice Conversion (WSOLA + LPC, from scratch) |
| ML | scikit-learn (DecisionTree, LogisticRegression) |
| Backend | Python FastAPI (uvicorn) |
| Email | Nodemailer (Gmail SMTP), Resend |
| PDF | jsPDF + jsPDF-AutoTable |
| Code Editor | Monaco Editor |
| Rich Text | TipTap (ProseMirror) |
| Charts | Recharts |
| Testing | Jest + Testing Library |

---

## 2. SYSTEM ARCHITECTURE DIAGRAM

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        HIREFLOW PLATFORM                                    │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    NEXT.JS FRONTEND (Port 3000)                      │  │
│  │                                                                      │  │
│  │  Pages: /(root) | /auth | /candidate | /college | /organization     │  │
│  │         /student | /interview | /notifications | /onboarding        │  │
│  │                                                                      │  │
│  │  Components: VoiceInterview | CodeEditor | RichTextEditor           │  │
│  │              PerformanceCharts | SecurityMonitor | ...              │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                    │                          │                             │
│                    ▼                          ▼                             │
│  ┌─────────────────────────┐   ┌─────────────────────────────────────────┐ │
│  │  NEXT.JS API ROUTES     │   │  PYTHON FASTAPI BACKEND (Port 7860)     │ │
│  │  /api/ai/*              │   │  TTS - Copy/app.py                      │ │
│  │  /api/voice/*           │◄──►  /api/tts  → DSP Voice Conversion      │ │
│  │  /api/candidate/*       │   │  /api/stt  → faster-whisper             │ │
│  │  /api/colleges/*        │   │  /api/speaker → Speaker profiling       │ │
│  │  /api/organization/*    │   └─────────────────────────────────────────┘ │
│  │  /api/students/*        │                    │                          │
│  │  /api/interview-drives/*│                    ▼                          │
│  │  /api/nlp/*             │   ┌─────────────────────────────────────────┐ │
│  │  /api/notifications/*   │   │  MAIIS ML PIPELINE                      │ │
│  │  /api/security/*        │   │  stt_engine → semantic_engine           │ │
│  │  /api/reports/*         │   │  → user_state_model → reliability       │ │
│  └─────────────────────────┘   │  → interview_controller → prosody       │ │
│                    │           │  → tts_engine → voice_converter         │ │
│                    ▼           └─────────────────────────────────────────┘ │
│  ┌─────────────────────────┐                                               │
│  │  FIREBASE FIRESTORE     │   ┌─────────────────────────────────────────┐ │
│  │  Collections:           │   │  EXTERNAL AI SERVICES                   │ │
│  │  - users                │   │  - Groq API (LLM chat)                  │ │
│  │  - interviews           │   │  - Google Gemini (evaluation)           │ │
│  │  - feedback             │   │  - HuggingFace Space (question gen)     │ │
│  │  - organizations        │   │    somriksur/HireFlow-Qwen-Fresh-Pro    │ │
│  │  - colleges             │   └─────────────────────────────────────────┘ │
│  │  - students             │                                               │
│  │  - interview-drives     │                                               │
│  │  - notifications        │                                               │
│  └─────────────────────────┘                                               │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. FRONTEND STRUCTURE

### 3.1 App Router Pages

#### Root Layout & Entry

| File | What it does | Status |
|------|-------------|--------|
| `app/layout.tsx` | Root HTML shell. Wraps entire app in ThemeProvider (dark/light mode), adds Sonner toast notifications, renders ThemeToggle button. Sets metadata: title "HireFlow - AI-Powered Voice Interviews". | Core |
| `app/globals.css` | Global CSS using Tailwind v4. Defines CSS custom properties for light/dark themes (oklch color space), custom utility classes (dark-gradient, blue-gradient, pattern), ProseMirror rich text editor styles, mobile responsive breakpoints, touch device optimizations. | Core |
| `app/favicon.ico` | Browser tab icon. | Static |

#### `app/(root)/` — Candidate Home

| File | What it does | Status |
|------|-------------|--------|
| `app/(root)/layout.tsx` | Layout for the candidate-facing root section. Wraps children in the root-layout container class. | Core |
| `app/(root)/page.tsx` | Home page for candidates. Fetches current user, shows CTA hero section with robot image, lists the user's past interviews and available interviews using InterviewCard components. Redirects organization/college users to their dashboards. | Core |

#### `app/auth/` — Authentication

| File | What it does | Status |
|------|-------------|--------|
| `app/auth/layout.tsx` | Centered auth layout wrapper. | Core |
| `app/auth/sign-in/page.tsx` | Sign-in page. Renders AuthForm in sign-in mode. | Core |
| `app/auth/sign-up/page.tsx` | Sign-up page. Renders AuthForm in sign-up mode. | Core |

#### `app/candidate/` — Candidate Portal

| File | What it does | Status |
|------|-------------|--------|
| `app/candidate/dashboard/page.tsx` | Candidate dashboard. Shows interview history, performance metrics, upcoming interviews. | Core |
| `app/candidate/analytics/page.tsx` | Candidate analytics page. Displays performance charts, score trends, skill gap analysis. | Core |
| `app/candidate/history/page.tsx` | Full interview history list for the candidate. | Core |
| `app/candidate/learning/page.tsx` | AI-generated learning path page. Shows recommended resources based on interview performance. | Core |
| `app/candidate/interview/[id]/` | Dynamic route for a specific interview session. Renders the interview UI with questions and voice/text input. | Core |
| `app/candidate/feedback/[id]/` | Dynamic route for viewing detailed feedback for a specific interview. | Core |

#### `app/college/` — College Admin Portal

| File | What it does | Status |
|------|-------------|--------|
| `app/college/[collegeId]/dashboard/page.tsx` | College admin dashboard. Shows student count, active drives, pending registrations. | Core |
| `app/college/[collegeId]/students/` | Student management page. Lists all students, allows filtering and bulk operations. | Core |
| `app/college/[collegeId]/upload-students/` | Bulk student upload page. Accepts CSV file to import students. | Core |
| `app/college/[collegeId]/registration-requests/` | Pending student registration requests. Admin can approve or reject. | Core |
| `app/college/[collegeId]/interview-drives/` | Lists all interview drives associated with the college. | Core |
| `app/college/[collegeId]/interview-drives/[driveId]/` | Specific drive detail page for college admin. | Core |
| `app/college/[collegeId]/job-notifications/` | Job notifications sent to the college from organizations. | Core |
| `app/college/[collegeId]/messages/` | Messaging interface between college and organizations. | Core |
| `app/college/[collegeId]/notifications/` | College-specific notification center. | Core |
| `app/college/[collegeId]/drive-selections/` | View student selections from interview drives. | Core |
| `app/college/[collegeId]/selections/` | Final placement selections view. | Core |
| `app/college/[collegeId]/reports/` | College-level reports and analytics. | Core |
| `app/college/[collegeId]/analytics/` | Detailed analytics for the college. | Core |
| `app/college/[collegeId]/categorization/` | Student categorization by skill/performance. | Core |
| `app/college/__tests__/notification-ui.test.tsx` | Tests for notification UI components. | Test |
| `app/college/__tests__/registration-requests.test.tsx` | Tests for registration request workflow. | Test |

#### `app/organization/` — Organization / Recruiter Portal

| File | What it does | Status |
|------|-------------|--------|
| `app/organization/[orgId]/dashboard/page.tsx` | Recruiter dashboard. Shows active drives, tagged colleges, recent activity. | Core |
| `app/organization/[orgId]/job-profiles/page.tsx` | Job profile management. Create/edit job profiles with required skills and salary tiers. | Core |
| `app/organization/[orgId]/job-postings/[jobId]/` | Specific job posting detail and management. | Core |
| `app/organization/[orgId]/tag-colleges/page.tsx` | Tag colleges for a job posting. Select which colleges to notify. | Core |
| `app/organization/[orgId]/colleges/page.tsx` | View all colleges associated with the organization. | Core |
| `app/organization/[orgId]/interview-drives/page.tsx` | List all interview drives created by the organization. | Core |
| `app/organization/[orgId]/interview-drives/create/` | Create a new interview drive. | Core |
| `app/organization/[orgId]/interview-drives/[driveId]/` | Specific drive management: assign students, create interviews, finalize results. | Core |
| `app/organization/[orgId]/students/page.tsx` | View all students across tagged colleges. | Core |
| `app/organization/[orgId]/reports/page.tsx` | Organization-level reports and analytics. | Core |
| `app/organization/[orgId]/categorization/page.tsx` | Student categorization by performance for the organization. | Core |
| `app/organization/__tests__/tag-colleges.test.tsx` | Tests for college tagging workflow. | Test |

#### `app/student/` — Student Self-Service Portal

| File | What it does | Status |
|------|-------------|--------|
| `app/student/page.tsx` | Student landing page. Entry point for student-specific features. | Core |
| `app/student/register/page.tsx` | Student registration form. Students register with their college. | Core |
| `app/student/check-status/page.tsx` | Students check their registration approval status. | Core |
| `app/student/[studentId]/dashboard/page.tsx` | Student personal dashboard. Shows assigned drives, interview status, notifications. | Core |
| `app/student/[studentId]/profile/` | Student profile view and edit. | Core |
| `app/student/[studentId]/interview/` | Student interview session page. | Core |
| `app/student/[studentId]/notifications/` | Student notification center. | Core |
| `app/student/[studentId]/reports/` | Student performance reports. | Core |
| `app/student/__tests__/check-status.test.tsx` | Tests for status check page. | Test |
| `app/student/__tests__/register.test.tsx` | Tests for registration page. | Test |

#### Other Pages

| File | What it does | Status |
|------|-------------|--------|
| `app/interview/page.tsx` | Interview creation/start page for candidates. Allows selecting role, level, type, tech stack. | Core |
| `app/notifications/page.tsx` | Global notifications page. | Core |
| `app/onboarding/page.tsx` | User onboarding flow. Collects role and initial setup information. | Core |
| `app/search/page.tsx` | Global search page. Searches across interviews, students, organizations. | Core |

---

### 3.2 Components

#### Root-Level Components (`components/`)

| File | What it does | Status |
|------|-------------|--------|
| `AuthForm.tsx` | Unified sign-in/sign-up form. Uses react-hook-form + zod validation. Handles Firebase Auth. | Core |
| `VoiceInterview.tsx` | Vapi-based voice interview component (legacy/cloud path). Manages call state, transcript display, timer. | Core |
| `LocalVoiceInterview.tsx` | Local voice interview component using LocalVoiceEngine. Connects to local FastAPI server for STT/TTS. Manages recording, playback, transcript. | Core |
| `InterviewCard.tsx` | Card displaying an interview summary (role, type, tech stack, date, score). Used on home and history pages. | Core |
| `CandidateInterviewCard.tsx` | Interview card variant for candidate portal with additional status info. | Core |
| `RecruiterInterviewCard.tsx` | Interview card variant for recruiter view with candidate details. | Core |
| `InterviewProgress.tsx` | Progress bar showing current question number out of total during an interview. | Core |
| `InterviewTimer.tsx` | Countdown/elapsed timer displayed during interview sessions. | Core |
| `InterviewFilters.tsx` | Filter controls for interview lists (by type, level, tech stack, date). | Core |
| `InterviewScheduler.tsx` | UI for scheduling interviews with date/time picker. | Core |
| `InterviewInvitation.tsx` | Component for sending interview invitations to candidates. | Core |
| `CodeEditor.tsx` | Monaco Editor wrapper for coding questions. Supports multiple languages, syntax highlighting, theme. | Core |
| `TestCaseRunner.tsx` | Runs test cases against candidate code submissions. Shows pass/fail results. | Core |
| `RichTextEditor.tsx` | TipTap-based rich text editor with toolbar (bold, italic, code blocks, lists). Used for job descriptions and feedback. | Core |
| `RichTextViewer.tsx` | Read-only renderer for TipTap rich text content. | Core |
| `PerformanceCharts.tsx` | Recharts-based performance visualization. Radar charts, bar charts, line charts for scores. | Core |
| `FeedbackRequest.tsx` | Component for requesting additional feedback from recruiters. | Core |
| `RecruiterFeedbackCard.tsx` | Displays recruiter-written feedback for a candidate. | Core |
| `ScoringWeights.tsx` | UI for configuring custom scoring weights per question. | Core |
| `DifficultyBadge.tsx` | Badge showing interview difficulty level (Junior/Mid/Senior). | Core |
| `DifficultySelector.tsx` | Dropdown/selector for choosing interview difficulty. | Core |
| `DisplayTechIconsClient.tsx` | Client component that fetches and displays tech stack icons from devicons CDN. | Core |
| `ExportPDFButton.tsx` | Button that triggers PDF report generation and download using jsPDF. | Core |
| `GlobalSearch.tsx` | Global search bar with fuzzy search (Fuse.js) across platform entities. | Core |
| `NotificationBell.tsx` | Bell icon with unread count badge. Opens notification dropdown. | Core |
| `BulkInterviewCreator.tsx` | UI for creating multiple interviews at once for an interview drive. | Core |
| `CSVEmailImporter.tsx` | Import student emails from CSV file for bulk invitations. | Core |
| `MultipleEmailInvitations.tsx` | Send interview invitations to multiple email addresses. | Core |
| `SecurityMonitor.tsx` | Client-side security monitoring component. Detects tab switches, copy-paste, DevTools. | Core |
| `SwipeNavigation.tsx` | Touch-friendly swipe navigation for mobile interview flow. | Core |
| `TeamCollaboration.tsx` | UI for team-based interview collaboration features. | Experimental |
| `FromField.tsx` | Reusable form field wrapper with label and error display. | Core |
| `ThemeToggle.tsx` | Dark/light mode toggle button. Uses next-themes. | Core |
| `theme-provider.tsx` | ThemeProvider wrapper from next-themes. | Core |

#### Sub-Directories

| File | What it does | Status |
|------|-------------|--------|
| `components/college/Navigation.tsx` | College admin sidebar/navigation component. | Core |
| `components/student/Navigation.tsx` | Student portal navigation component. | Core |
| `components/student/CollegeSearchInput.tsx` | Autocomplete search input for finding colleges during registration. | Core |
| `components/student/SelectionStatusCard.tsx` | Card showing student's selection status in a drive. | Core |
| `components/interview/VoiceInterviewSession.tsx` | Full voice interview session UI. Manages the complete interview flow with voice controls. | Core |
| `components/messages/MessageCard.tsx` | Individual message card in the messaging system. | Core |
| `components/notifications/NotificationBadge.tsx` | Badge component showing notification count. | Core |
| `components/reports/ComprehensiveReportView.tsx` | Full interview report display with all sections (scores, feedback, behavior analysis). | Core |
| `components/reports/RecommendationBadge.tsx` | Badge showing hire/no-hire recommendation. | Core |
| `components/reports/ReportExporter.tsx` | Component handling report export to PDF/CSV. | Core |
| `components/reports/__tests__/` | Tests for report components (4 test files). | Test |
| `components/ui/` | shadcn/ui primitive components: alert, badge, button, card, checkbox, dialog, form, input, label, select, sonner (toast), textarea, theme-aware-card. | Core |

---

### 3.3 Constants & Types

| File | What it does | Status |
|------|-------------|--------|
| `constants/index.ts` | Central constants file. Contains: `mappings` (tech name normalization map for 80+ technologies), `interviewer` (AI interviewer persona config with system prompt), `interviewCovers` (list of company logo paths), `dummyInterviews` (sample data for development). | Core |
| `types/index.d.ts` | Main TypeScript type definitions. Defines interfaces for Interview, Feedback, User, Organization, College, Student, etc. | Core |
| `types/campus.ts` | Types specific to campus recruitment: CollegeProfile, StudentProfile, DriveStatus. | Core |
| `types/drive-notification.ts` | Types for drive notification system. | Core |
| `types/evaluation-report.ts` | Types for comprehensive evaluation reports. | Core |
| `types/job-notification.ts` | Types for job notification workflow. | Core |
| `types/job-posting.ts` | Types for job postings with salary tiers. | Core |
| `types/messages.ts` | Types for the messaging system. | Core |
| `types/registration-request.ts` | Types for student registration requests. | Core |
| `types/student-selection.ts` | Types for student selection in drives. | Core |
| `types/vapi.d.ts` | Type declarations for Vapi SDK (legacy). | Legacy |
| `types/vapi-web.d.ts` | Type declarations for Vapi Web SDK (legacy). | Legacy |
| `types/__tests__/` | Type-related tests. | Test |

---

### 3.4 Firebase

| File | What it does | Status |
|------|-------------|--------|
| `firebase/admin.ts` | Firebase Admin SDK initialization for server-side operations. Initializes with service account credentials from environment variables. Exports `auth` (Admin Auth) and `db` (Firestore). Gracefully handles missing credentials with fallback to client-only mode. | Core |
| `firebase/client.ts` | Firebase Client SDK initialization for browser-side operations. Initializes with public config. Exports `auth` (Client Auth) and `db` (Client Firestore). | Core |
| `firebase.json` | Firebase project configuration. Defines Firestore, hosting, and functions settings. | Config |
| `firestore.rules` | Firestore security rules. Defines read/write permissions per collection per user role. | Config |
| `firestore.indexes.json` | Firestore composite index definitions for complex queries. | Config |
| `.firebaserc` | Firebase project aliases (default project ID). | Config |

---

### 3.5 Public Assets (`public/`)

| File | What it does |
|------|-------------|
| `public/robot.png` | Robot mascot image used on the home page hero section. |
| `public/logo.svg` | HireFlow logo SVG. |
| `public/pattern.png` | Background pattern image used as CSS background. |
| `public/user-avatar.png` | Default user avatar placeholder. |
| `public/profile.svg` | Profile icon SVG. |
| `public/calendar.svg` | Calendar icon SVG. |
| `public/file.svg` | File icon SVG. |
| `public/globe.svg` | Globe icon SVG. |
| `public/star.svg` | Star icon SVG. |
| `public/tech.svg` | Fallback tech icon when devicons CDN icon is unavailable. |
| `public/upload.svg` | Upload icon SVG. |
| `public/window.svg` | Window icon SVG. |
| `public/covers/` | Company logo images (adobe, amazon, facebook, etc.) used as interview cover images. |



---

## 4. BACKEND STRUCTURE (TTS - Copy)

The Python backend is a self-contained FastAPI application implementing the MAIIS (Multimodal Adaptive Interview Intelligence System) pipeline. It runs locally on port 7860 and is called by the Next.js frontend via HTTP.

### 4.1 FastAPI Server

#### TTS - Copy/app.py - Main Server Entry Point

**What it does:** FastAPI web server exposing three primary endpoints:
- POST /api/speaker - Upload speaker reference audio. Saves to data/speakers/, sets as current speaker.
- POST /api/tts - Text-to-speech synthesis. Splits text into sentences, synthesizes via TTSEngine, post-processes with AudioProcessor, returns WAV URL.
- POST /api/stt - Speech-to-text. Accepts audio upload (WebM/WAV), transcribes with STTEngine, returns text + confidence + needs_repeat flag.
- GET /media/{kind}/{filename} - Serves generated audio files.
- GET / - Serves the HTML frontend.

**Why it exists:** Decouples heavy Python ML/DSP workload from Node.js frontend. Runs as separate process so Next.js stays responsive.

**When used:** Must be running before starting a voice interview.

**Status:** Core

**Key design decisions:**
- Uses ThreadPoolExecutor(max_workers=2) to run CPU-bound TTS/STT in thread pool without blocking async event loop
- TTS synthesis is sequential (not parallel) because DSP voice converter is not thread-safe
- Speaker profile is cached - profiling only runs once per unique speaker file

---

### 4.2 Core Engine Modules (Deep Explanation)

All modules live in TTS - Copy/local_voice_ai/.

---

#### stt_engine.py - Speech-to-Text + Multimodal Feature Extraction

**Role in pipeline:** FIRST stage. Converts raw audio to text AND extracts 7 acoustic features.

**What it does:**
Wraps faster-whisper (CTranslate2-optimized Whisper) with custom multimodal feature extraction.

Features extracted:
- confidence: Duration-weighted exp(avg_logprob) across Whisper segments. ASR certainty 0-1.
- speech_rate: word_count / total_voiced_duration. Words per second.
- hesitation: total_silence / audio_span. Silence ratio 0-1.
- energy_var: Variance of per-frame RMS energy (25ms frames, 10ms hop). Vocal effort dynamics.
- pitch_var: Std-dev of voiced F0 contour via autocorrelation. Intonation expressiveness.
- pause_mean_duration: Mean of inter-segment gaps. Average pause length.
- voiced_ratio: voiced_duration / audio_span. Fraction of audio that is speech.

**Inputs:** Path to audio file (WAV, WebM, MP3)
**Outputs:** TranscriptionResult dataclass with text + 7 features
**Status:** Core

Key algorithms (from scratch):
- _compute_energy_variance() - Frame-by-frame RMS, returns variance
- _compute_pitch_variance() - Autocorrelation F0 estimator, returns std-dev of voiced frames

---

#### tts_engine.py - Text-to-Speech Engine

**Role in pipeline:** LAST stage. Converts text to speech audio.

**What it does:**
1. Truncates text at word boundary if > 500 chars
2. Calls generate_prosody() to get a ProsodyPlan (pitch/speed curves)
3. Applies speed override from adaptive controller
4. Calls VoiceConverter.synthesize_to_file() to produce WAV
5. Performs duration consistency check

Key feature - split_sentences_safe():
Word-boundary-safe sentence splitter. Only splits at .!? followed by whitespace. Never cuts mid-word. Prevents word-loss artifacts at chunk boundaries.

**Inputs:** Text string, speaker WAV path, language, optional speed override, optional user state
**Outputs:** Path to generated WAV file
**Status:** Core

---

#### voice_converter.py - DSP Voice Conversion Engine

**Role in pipeline:** Core of TTS. Converts neutral OS TTS speech to match target speaker voice.

**What it does:**
Complete voice conversion pipeline implemented from scratch in numpy/scipy. No neural model weights.

Pipeline:
Text -> pyttsx3 (OS TTS/SAPI) -> neutral speech WAV
     -> F0 extraction (autocorrelation)
     -> WSOLA pitch shifting (Verhelst & Roelands, 1993)
     -> Dynamic pitch curve from ProsodyPlan (per-frame)
     -> LPC spectral envelope transfer (Levinson-Durbin)
     -> Micro-variation (pitch jitter +/-2%, amplitude shimmer +/-3%)
     -> Signal blending (70% converted + 30% original)
     -> Loudness normalization
     -> Output WAV

Algorithms from scratch:
- _autocorr_f0(): Normalized autocorrelation F0 estimator
- wsola_pitch_shift(): WSOLA pitch shifting - preserves duration, robust on unvoiced speech
- apply_dynamic_pitch_curve(): Per-frame pitch multiplier with median filter + Gaussian smoothing
- add_micro_variation(): Pitch jitter + amplitude shimmer for naturalness
- _levinson_durbin(): Levinson-Durbin LPC solver
- compute_lpc_coeffs(): LPC coefficient extraction (order 20)
- transfer_spectral_envelope(): Inverse-filter source + re-synthesize through target LPC
- _smooth_spectrum(): Gaussian spectral smoothing to reduce LPC buzzy artifacts

Why WSOLA over PSOLA: WSOLA searches for best-matching waveform segment via cross-correlation rather than assuming evenly-spaced pitch marks. Eliminates silence gaps on unvoiced speech.

**Inputs:** Text, speaker reference WAV path, optional ProsodyPlan
**Outputs:** float32 numpy array (audio)
**Status:** Core

---

#### audio_processor.py - Audio Post-Processing

**Role in pipeline:** Post-processing after voice conversion. Cleans, normalizes, stitches audio chunks.

**What it does:**
Purpose-built signal processing for AI interview voice synthesis. Solves three problems:
1. Speaker reference denoising (outdoor/noisy recordings)
2. Artifact-free sentence stitching (eliminates wind/static at chunk boundaries)
3. Interview prosody normalization (consistent loudness)

Algorithms from scratch:
- SpeakerDenoiser: STFT spectral subtraction (Boll, 1979) - Remove background noise
- trim_artifacts(): Energy envelope detector - Remove trailing silence/wind from TTS chunks
- crossfade_concat(): Raised-cosine crossfade - Seamless stitching between sentence chunks
- normalise_loudness(): RMS normalization to -22 dBFS - Consistent interview audio level
- de_ess(): Frame-by-frame high-shelf attenuation - Reduce harsh sibilants
- apply_light_reverb(): Schroeder reverberator (1962) - Subtle acoustic space
- dynamic_compress(): Feed-forward compressor with attack/release - Consistent perceived loudness

Key detail: process_tts_chunks() appends 70ms silence after each chunk before crossfade. Prevents crossfade from eating last syllable of a sentence.

**Inputs:** List of WAV chunk paths
**Outputs:** Single combined WAV path
**Status:** Core

---

#### semantic_engine.py - Semantic Relevance Scorer

**Role in pipeline:** SECOND stage. Measures how relevant candidate answer is to the question.

**What it does:**
TF-IDF vectorization + cosine similarity + keyword overlap hybrid scorer.

Algorithm:
similarity = 0.60 x TF-IDF_cosine(question, answer) + 0.40 x keyword_overlap(question_words AND answer_words)

Why TF-IDF (not neural embeddings):
- Deterministic - same inputs always produce same output (reproducible research)
- No model weights - vocabulary built from question bank at init time
- Explainable - every dimension corresponds to a known word
- Fast enough for real-time use

Relevance thresholds (calibrated for interview domain):
- LOW: similarity < 0.10 (clearly off-topic)
- MEDIUM: 0.10 to 0.35 (partial relevance)
- HIGH: similarity > 0.35 (clearly on-topic)

**Inputs:** Question string, answer string
**Outputs:** SemanticResult (similarity float, relevance label, question, answer)
**Status:** Core

---

#### user_state_model.py - Candidate State Classifier

**Role in pipeline:** THIRD stage. Classifies candidate cognitive/emotional state.

**What it does:**
Multimodal classifier fusing 6 features into one of 4 states:
- CONFIDENT: High acoustic confidence, relevant answer, fluent delivery
- NERVOUS: High hesitation OR low pitch/energy variance
- UNCLEAR: Low ASR confidence (speech was unintelligible)
- IRRELEVANT: Answer is semantically off-topic

Two operating modes:

Trained mode: Loads models/user_state_model.pkl (scikit-learn DecisionTree). Assembles feature vector [confidence, speech_rate, hesitation, energy_var, pitch_var, similarity] and calls model.predict().

Rules mode (fallback): Deterministic priority-ordered rules:
1. IF confidence < 0.45 -> UNCLEAR
2. IF hesitation > 0.35 OR energy_var < 0.0005 OR pitch_var < 15.0 -> NERVOUS
3. IF similarity < 0.10 -> IRRELEVANT
4. ELSE -> CONFIDENT

Composite score: 0.30*confidence + 0.20*fluency + 0.15*energy_var_norm + 0.15*pitch_var_norm + 0.20*semantic_similarity

**Inputs:** 6 float features from STT + Semantic engines
**Outputs:** UserStateResult (state string, confidence_score float, features dict)
**Status:** Core

---

#### reliability_engine.py - Reliability Scoring + UNCERTAIN Detection

**Role in pipeline:** FOURTH stage. Computes overall response reliability and detects borderline cases.

**What it does:**
Weighted sum of 5 normalized features -> reliability score 0-1 with grade.

Formula: reliability = 0.35*confidence + 0.20*fluency + 0.25*similarity + 0.10*energy_var_norm + 0.10*pitch_var_norm

Grades: POOR < 0.30 | FAIR 0.30-0.50 | GOOD 0.50-0.70 | EXCELLENT >= 0.70

UNCERTAIN state detection:
IF confidence in [0.40, 0.60] AND similarity in [0.30, 0.50] -> uncertain = True
When uncertain, controller asks follow-up clarification instead of advancing.

**Inputs:** confidence, hesitation, semantic_similarity, energy_var, pitch_var
**Outputs:** ReliabilityScore (score, grade, uncertain bool, breakdown dict)
**Status:** Core

---

#### interview_controller.py - Adaptive Interview Strategy Engine

**Role in pipeline:** ORCHESTRATOR. Wires all engines together and makes adaptive decisions.

**What it does:**
Full MAIIS pipeline orchestrator. For each candidate response:
1. Calls STTEngine -> TranscriptionResult
2. Calls SemanticEngine -> SemanticResult
3. Calls UserStateModel -> UserStateResult
4. Calls ReliabilityEngine -> ReliabilityScore
5. Selects adaptive action based on state + uncertainty
6. Calls ProsodyController -> ProsodyPlan
7. Calls TTSEngine -> output WAV
8. Updates MemoryEngine (session history)
9. Logs to ResearchLogger (CSV)

Adaptive actions per state:
- CONFIDENT: deeper_question or standard_next, TTS speed 1.08x
- NERVOUS: supportive_next ("Take your time"), TTS speed 0.88x
- UNCLEAR: repeat_request or rephrase_question, TTS speed 1.00x
- IRRELEVANT: clarification or redirect, TTS speed 0.95x
- UNCERTAIN: uncertain_followup ("Could you elaborate?"), TTS speed 0.95x

**Inputs:** Audio path, question list, current question index, speaker WAV
**Outputs:** InterviewDecision dataclass with all results + next question text + TTS path
**Status:** Core

---

#### prosody_controller.py - Prosody Intelligence Controller

**Role in pipeline:** Between state classification and TTS. Generates voice delivery parameters.

**What it does:**
Generates a ProsodyPlan driven by TWO signals: sentence type AND user state.

Sentence type classification:
- question: ends with ? or starts with question words
- feedback: starts with "great", "good", "I see", etc.
- greeting: starts with "hello", "welcome", "thank you for joining"
- default: everything else

Prosody matrix (pitch_scale / speed):
- question + CONFIDENT: 1.00/0.95 | NERVOUS: 0.95/0.88 | UNCLEAR: 0.97/0.90 | IRRELEVANT: 0.98/0.92
- feedback + CONFIDENT: 1.05/1.05 | NERVOUS: 1.00/0.92 | UNCLEAR: 1.00/0.95 | IRRELEVANT: 1.00/0.95
- greeting + CONFIDENT: 1.02/1.00 | NERVOUS: 0.98/0.90 | UNCLEAR: 1.00/0.95 | IRRELEVANT: 1.00/0.95
- default + CONFIDENT: 0.98/1.00 | NERVOUS: 0.93/0.88 | UNCLEAR: 0.95/0.90 | IRRELEVANT: 0.96/0.92

Pitch curve shapes: Per-frame smooth contour (100 frames, Gaussian-filtered). Questions rise at end; feedback decays; greetings arc; IRRELEVANT drifts down.

**Inputs:** Text string, user state string
**Outputs:** ProsodyPlan (sentence_type, pitch_scale, pitch_curve array, speed, pauses)
**Status:** Core

---

#### memory_engine.py - Conversation Memory

**Role in pipeline:** Session-scoped state. Tracks history to enable adaptive decisions.

**What it does:**
Maintains chronological log of all turns. Exposes query methods:
- should_repeat(): True if last N turns were UNCLEAR
- should_increase_difficulty(): True if last N turns were CONFIDENT
- should_redirect(): True if last N turns were IRRELEVANT
- get_next_question_index(): Selects next question prioritizing uncovered topics
- get_summary(): Full session statistics

**Inputs:** Question bank, optional topic labels
**Outputs:** Query results (booleans, indices, dicts)
**Status:** Core

---

#### research_logger.py - Research Data Logger

**Role in pipeline:** Observability. Records every interaction for research analysis.

**What it does:**
Append-only CSV logger. Each row captures all signals and decisions for one turn.
CSV columns: session_id, turn, timestamp, question, answer, confidence, speech_rate, hesitation, energy_var, pitch_var, semantic_similarity, relevance_label, user_state, composite_score, reliability_score, reliability_grade, system_action, tts_speed, needs_repeat

Auto-flushes every 10 entries. Creates one CSV file per session in data/logs/.

**Inputs:** All features + decisions from one interaction turn
**Outputs:** CSV file in data/logs/
**Status:** Core

---

#### config.py - Application Configuration

**What it does:**
Frozen dataclass AppConfig loaded from environment variables and .env file. Defines all paths (data_dir, speaker_dir, output_dir, whisper_model_dir), device settings (cpu/cuda), server settings, and limits (max_upload_mb).

**Status:** Core

---

#### runtime_env.py - Runtime Environment Setup

**What it does:**
Configures Python runtime environment before any imports. Sets HuggingFace offline mode, configures sys.path, ensures required directories exist.

**Status:** Core

---

#### train_model.py - ML Model Trainer

**What it does:**
Trains two scikit-learn classifiers on the MAIIS dataset:
1. DecisionTreeClassifier(max_depth=4)
2. LogisticRegression(max_iter=1000, C=1.0)

Stratified 80/20 split. Saves better model as models/user_state_model.pkl (joblib). Saves feature column order as models/feature_names.json.

Results on 80 synthetic rows: DecisionTree accuracy = 1.0000, LogisticRegression = 0.8125. DecisionTree saved.

**Status:** Core (ML training)

---

#### dataset_builder.py - Training Data Collector

**What it does:**
Manages the MAIIS training dataset CSV. Provides:
- DatasetRow dataclass with 6 features + label
- DatasetBuilder class for add/save/load/summary operations
- generate_synthetic_rows(n_per_class=20, seed=42): generates 80 synthetic rows with realistic feature ranges per class

**Status:** Core (ML data)

---

#### evaluate.py - Evaluation Pipeline + Ablation Study

**What it does:**
Runs 3 controlled experiments:
1. Rule-based accuracy on 20 canonical scenarios (5 per class)
2. Trained model accuracy on same scenarios
3. Ablation study: disables each feature one at a time, measures accuracy drop

Key ablation finding:
- pitch_var disabled: accuracy drops 35 percentage points
- energy_var disabled: accuracy drops 35 percentage points
- hesitation disabled: accuracy drops 0 percentage points

This proves prosodic dynamics (F0 variance, energy dynamics) are more informative than silence-based features for interview state classification.

**Status:** Core (research evaluation)

---

### 4.3 Backend Scripts (TTS - Copy/scripts/)

| File | What it does | Status |
|------|-------------|--------|
| scripts/build_dataset.py | Automated dataset builder. Scans data/recordings/, transcribes every audio file using STTEngine, extracts all features, computes semantic similarity using sentence-transformers (all-MiniLM-L6-v2), writes CSV. Parses filenames like koyel_q1_confident_1.wav to extract label. | Core |
| scripts/transcribe_audio.py | CLI tool to transcribe a single audio file and print all features + semantic similarity. Uses sentence-transformers for similarity. Useful for debugging and data collection. | Utility |
| scripts/generate_speech.py | CLI tool to generate speech from text using the full TTS pipeline. Useful for testing voice quality. | Utility |
| scripts/preload_models.py | Downloads and caches Whisper models before first use. Run once during setup. | Setup |
| scripts/test_voice.py | Quick test script to verify the voice pipeline is working end-to-end. | Utility |

---

### 4.4 Data and Models

#### TTS - Copy/models/

| File | What it does | Status |
|------|-------------|--------|
| models/faster-whisper-base/ | faster-whisper base model (74M params). Contains model.bin, config.json, tokenizer.json, vocabulary.txt. Used for STT in production. | Core |
| models/faster-whisper-small/ | faster-whisper small model (244M params). Higher accuracy alternative. | Optional |
| models/user_state_model.pkl | Trained scikit-learn DecisionTree classifier for user state classification. Generated by train_model.py. | Core (generated) |
| models/feature_names.json | Ordered list of feature column names used during training. Ensures correct feature vector assembly at inference. | Core (generated) |

#### TTS - Copy/data/

| Path | What it contains | Status |
|------|-----------------|--------|
| data/training_dataset.csv | Training dataset built from real recordings. Columns: confidence, speech_rate, hesitation, energy_var, pitch_var, similarity, label. | Core |
| data/dataset/maiis_dataset.csv | 80 synthetic training rows (20 per class) generated by dataset_builder.py. | Core |
| data/logs/ | Per-session research CSV logs. 33 files covering eval, ablation, and trained model experiments. | Research |
| data/outputs/ | Generated TTS WAV files. 100+ files from testing sessions. | Generated |
| data/recordings/ | Real candidate voice recordings. 38 WAV files from two speakers (koyel, somrik) across 4 questions x 4 states. | Training data |
| data/speakers/ | Speaker reference audio files. 30 MP3 files from Aarohan_outdoor speaker. | Training data |
| data/cache/ | HuggingFace model cache and matplotlib cache. | Cache |
| data/current_speaker.txt | Text file storing filename of currently active speaker reference. | Runtime state |



---

## 5. API ROUTES (Next.js)

All API routes live in app/api/ and follow Next.js App Router conventions. Each route.ts file exports HTTP method handlers (GET, POST, PUT, DELETE, PATCH).

### 5.1 AI Routes (/api/ai/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/ai/generate-questions | POST | Primary question generation endpoint. Calls HuggingFace Space (somriksur/HireFlow-Qwen-Fresh-Pro) via Gradio API to generate interview questions for a given role/level/type. Falls back to template-based generation if Space is unavailable. | Core |
| /api/ai/fallback-generate | POST | Fallback question generator using predefined templates. Used when HuggingFace Space is down or slow. Returns questions from a curated template bank. | Core |
| /api/ai/template-generate | POST | Template-based question generation. Generates questions from structured templates without calling any external AI. Fast and reliable. | Core |
| /api/ai/simple-generate | POST | Simplified question generation endpoint. Minimal parameters, quick response. | Core |
| /api/ai/simple-test | GET | Test endpoint to verify AI generation is working. Returns a sample generated question. | Utility |
| /api/ai/health-check | GET | Checks if the HuggingFace Space is healthy and responding. Returns status: healthy/loading/error. | Utility |

### 5.2 Voice Routes (/api/voice/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/voice/chat | POST | LLM chat endpoint for voice interviews. Receives conversation history + interview context, calls Groq (llama-3.1-8b-instant), returns next interviewer reply + nextQuestionIndex + isComplete flag. | Core |
| /api/voice/stt | POST | Speech-to-text proxy. Forwards audio to local FastAPI server (port 7860 /api/stt). Returns text + confidence + needs_repeat. Falls back to browser Web Speech API if local server unavailable. | Core |
| /api/voice/tts | POST | Text-to-speech proxy. Forwards text to local FastAPI server (port 7860 /api/tts). Returns audio buffer. Falls back to browser SpeechSynthesis if local server unavailable. | Core |

### 5.3 Auth Routes (/api/auth/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/auth/me | GET | Returns current authenticated user's profile from Firebase. Used by client to verify session. | Core |

### 5.4 Candidate Routes (/api/candidate/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/candidate/history | GET | Returns all past interviews for the authenticated candidate. | Core |
| /api/candidate/submit-interview | POST | Submits a completed interview. Saves answers, triggers NLP evaluation, generates feedback. | Core |
| /api/candidate/interview/[id] | GET | Returns a specific interview by ID for the candidate. | Core |
| /api/candidate/learning-path | GET | Returns AI-generated learning path based on candidate's interview performance. | Core |
| /api/candidate/delete-interview/[id] | DELETE | Deletes a specific interview record. | Core |
| /api/candidate/delete-feedback/[id] | DELETE | Deletes feedback for a specific interview. | Core |

### 5.5 College Routes (/api/colleges/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/colleges/search | GET | Fuzzy search for colleges by name. Used in student registration. | Core |
| /api/colleges/by-admin/[adminId] | GET | Returns college(s) managed by a specific admin user. | Core |
| /api/colleges/[collegeId] | GET/PUT | Get or update a specific college profile. | Core |
| /api/colleges/[collegeId]/students | GET/POST | List students or add a student to a college. | Core |
| /api/colleges/[collegeId]/upload-students | POST | Bulk upload students from CSV. Parses CSV, creates student records. | Core |
| /api/colleges/[collegeId]/registration-requests | GET | List pending student registration requests for a college. | Core |
| /api/colleges/[collegeId]/interview-drives | GET | List all interview drives associated with a college. | Core |
| /api/colleges/[collegeId]/interview-drives/[driveId] | GET/PUT | Get or update a specific drive for a college. | Core |
| /api/colleges/[collegeId]/job-notifications | GET | List job notifications sent to this college. | Core |
| /api/colleges/[collegeId]/messages | GET/POST | Get or send messages between college and organizations. | Core |
| /api/colleges/[collegeId]/messages/[messageId] | GET/DELETE | Get or delete a specific message. | Core |
| /api/colleges/[collegeId]/notifications | GET | List notifications for the college. | Core |
| /api/colleges/[collegeId]/notifications/[notificationId] | GET/PUT | Get or mark a notification as read. | Core |
| /api/colleges/[collegeId]/drive-selections | GET | View student selections from interview drives. | Core |
| /api/colleges/[collegeId]/selections | GET | View final placement selections. | Core |
| /api/colleges/[collegeId]/reports | GET | Generate college-level reports. | Core |

### 5.6 Organization Routes (/api/organization/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/organization/create | POST | Create a new organization profile. | Core |
| /api/organization/by-admin/[adminId] | GET | Returns organization(s) managed by a specific admin. | Core |
| /api/organization/[orgId] | GET/PUT | Get or update organization profile. | Core |
| /api/organization/[orgId]/colleges | GET | List colleges tagged by this organization. | Core |
| /api/organization/[orgId]/job-postings | GET/POST | List or create job postings. | Core |
| /api/organization/[orgId]/interview-drives | GET | List all interview drives for the organization. | Core |
| /api/organization/[orgId]/students | GET | List all students across tagged colleges. | Core |
| /api/organization/[orgId]/reports | GET | Generate organization-level reports. | Core |

### 5.7 Interview Drive Routes (/api/interview-drives/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/interview-drives/[driveId] | GET/PUT/DELETE | Get, update, or delete a specific interview drive. | Core |
| /api/interview-drives/[driveId]/assign-students | POST | Assign eligible students to an interview drive. | Core |
| /api/interview-drives/[driveId]/create-interviews | POST | Bulk create interview sessions for all assigned students. | Core |
| /api/interview-drives/[driveId]/tag-students | POST | Tag specific students for a drive. | Core |
| /api/interview-drives/[driveId]/match-jobs | POST | AI-powered job matching for students in a drive. | Core |
| /api/interview-drives/[driveId]/finalize-results | POST | Finalize drive results, set selection statuses. | Core |
| /api/interview-drives/[driveId]/generate-reports | POST | Generate comprehensive reports for a drive. | Core |

### 5.8 Student Routes (/api/students/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/students/me | GET | Returns the authenticated student's profile. | Core |
| /api/students/registration-requests | POST | Submit a new student registration request. | Core |
| /api/students/by-email/[email] | GET | Find a student by email address. | Core |
| /api/students/by-user/[userId] | GET | Find a student by Firebase user ID. | Core |
| /api/students/[studentId] | GET/PUT | Get or update a student profile. | Core |
| /api/students/[studentId]/dashboard | GET | Get student dashboard data (drives, interviews, notifications). | Core |
| /api/students/[studentId]/assigned-drives | GET | List drives the student is assigned to. | Core |
| /api/students/[studentId]/assigned-interviews | GET | List interviews assigned to the student. | Core |
| /api/students/[studentId]/interviews | GET | List all interviews taken by the student. | Core |
| /api/students/[studentId]/notifications | GET | List notifications for the student. | Core |
| /api/students/[studentId]/reports | GET | Get performance reports for the student. | Core |
| /api/students/[studentId]/job-recommendations | GET | AI-generated job recommendations based on profile. | Core |
| /api/students/[studentId]/fix-user-link | POST | Fix broken Firebase user ID link for a student. | Utility |

### 5.9 Notification Routes (/api/notifications/)

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/notifications | GET/POST | List or create notifications. | Core |
| /api/notifications/[id]/read | PUT | Mark a notification as read. | Core |
| /api/notifications/mark-all-read | PUT | Mark all notifications as read for the current user. | Core |
| /api/job-notifications | GET/POST | List or create job notifications. | Core |
| /api/job-notifications/[notificationId] | GET/PUT/DELETE | Get, update, or delete a job notification. | Core |
| /api/job-notifications/[notificationId]/respond | POST | College responds to a job notification (accept/reject). | Core |
| /api/drive-notifications/[notificationId] | GET/PUT | Get or update a drive notification. | Core |
| /api/drive-notifications/[notificationId]/respond | POST | Student responds to a drive notification. | Core |
| /api/college-notifications/[notificationId]/respond | POST | College responds to a college-specific notification. | Core |

### 5.10 Other Routes

| Route | Method | What it does | Status |
|-------|--------|-------------|--------|
| /api/nlp/evaluate | POST | NLP evaluation of interview answers. Runs sentiment analysis, behavior analysis, linguistic quality scoring. | Core |
| /api/nlp/generate-feedback | POST | Generate detailed NLP-based feedback for an interview. | Core |
| /api/reports/export | POST | Export interview reports as PDF or CSV. | Core |
| /api/security/log-event | POST | Log a security event (tab switch, copy attempt, DevTools). | Core |
| /api/interview-sessions | GET/POST | List or create interview sessions. | Core |
| /api/interview-sessions/[sessionId] | GET/PUT | Get or update a specific interview session. | Core |
| /api/job-postings/[jobId]/tag-colleges | POST | Tag colleges for a job posting. Sends notifications to tagged colleges. | Core |
| /api/job-postings/[jobId]/select-students | POST | Select students for a job posting. | Core |
| /api/job-postings/[jobId]/students | GET | List students for a job posting. | Core |
| /api/job-profiles | GET/POST | List or create job profiles. | Core |
| /api/job-profiles/[jobId] | GET/PUT/DELETE | Get, update, or delete a job profile. | Core |
| /api/registration-requests/[requestId]/approve | POST | Approve a student registration request. | Core |
| /api/registration-requests/[requestId]/reject | POST | Reject a student registration request. | Core |
| /api/analytics/recruiter/[orgId] | GET | Get recruiter analytics for an organization. | Core |
| /api/users/[userId] | GET/PUT | Get or update a user profile. | Core |
| /api/vapi/token | GET | Generate a Vapi token for cloud voice interviews (legacy). | Legacy |
| /api/debug/drive-selections | GET | Debug endpoint for drive selections. | Debug |
| /api/debug/student-auth | GET | Debug endpoint for student authentication. | Debug |

---

## 6. LIBRARY MODULES (lib/)

### 6.1 Actions (lib/actions/)

| File | What it does | Status |
|------|-------------|--------|
| lib/actions/auth.action.ts | Server actions for authentication: getCurrentUser(), signIn(), signUp(), signOut(). Uses Firebase Admin SDK. | Core |
| lib/actions/general.action.ts | General server actions: getInterviewsByUserId(), getLatestInterviews(), getInterviewById(), createFeedback(), getFeedbackByInterviewId(). | Core |
| lib/actions/candidate.action.ts | Candidate-specific server actions: getCandidateHistory(), submitInterview(), getLearningPath(). | Core |
| lib/actions/recruiter.action.ts | Recruiter-specific server actions: getRecruiterInterviews(), getRecruiterAnalytics(). | Core |
| lib/actions/__tests__/auth.action.test.ts | Tests for auth actions. | Test |

### 6.2 Adaptive (lib/adaptive/)

| File | What it does | Status |
|------|-------------|--------|
| lib/adaptive/difficulty-engine.ts | Adaptive difficulty engine. Adjusts question difficulty based on candidate performance. Tracks consecutive correct/incorrect answers and adjusts level. | Core |
| lib/adaptive/question-ordering.ts | Question ordering algorithm. Reorders questions based on candidate's demonstrated strengths and weaknesses. | Core |

### 6.3 Analytics (lib/analytics/)

| File | What it does | Status |
|------|-------------|--------|
| lib/analytics/candidate-analytics.ts | Candidate analytics calculations. Computes score trends, skill gap analysis, performance percentiles, improvement recommendations. | Core |

### 6.4 Code Execution (lib/code-execution/)

| File | What it does | Status |
|------|-------------|--------|
| lib/code-execution/languages.ts | Supported programming languages configuration. Defines language IDs, names, default code templates, and Monaco Editor language mappings. | Core |
| lib/code-execution/runner.ts | Code execution runner. Sends code to execution API, handles results, formats output. | Core |

### 6.5 Collaboration (lib/collaboration/)

| File | What it does | Status |
|------|-------------|--------|
| lib/collaboration/team-management.ts | Team collaboration features. Manages team members, roles, shared interview sessions. | Experimental |

### 6.6 Email (lib/email/)

| File | What it does | Status |
|------|-------------|--------|
| lib/email/config.ts | Email configuration. Defines SMTP settings, sender addresses, email templates. | Core |
| lib/email/gmail-smtp.ts | Gmail SMTP email sender using Nodemailer. Handles authentication and sending. | Core |
| lib/email/send-email.ts | Main email sending function. Routes to appropriate provider (Gmail SMTP or Resend). | Core |
| lib/email/notifications.ts | Email notification templates. Defines HTML templates for interview invitations, results, registration approvals. | Core |
| lib/email/validation.ts | Email address validation utilities. | Core |
| lib/email/errors.ts | Email error types and handling. | Core |

### 6.7 Gemini (lib/gemini/)

| File | What it does | Status |
|------|-------------|--------|
| lib/gemini/evaluate-answer.ts | Google Gemini-based answer evaluation. Sends interview Q&A to Gemini API, returns structured feedback with scores. | Core |
| lib/gemini/test-evaluation.ts | Test utility for Gemini evaluation. Used during development to test evaluation quality. | Utility |

### 6.8 Middleware (lib/middleware/)

| File | What it does | Status |
|------|-------------|--------|
| lib/middleware/access-control.ts | Role-based access control middleware. Verifies user has permission to access a resource (organization, college, student). | Core |
| lib/middleware/college-validation.ts | College-specific validation middleware. Validates college admin permissions and college existence. | Core |
| lib/middleware/__tests__/ | Tests for middleware (2 test files). | Test |

### 6.9 NLP (lib/nlp/)

| File | What it does | Status |
|------|-------------|--------|
| lib/nlp/sentiment-behavior-analysis.ts | Comprehensive sentiment and behavior analysis. Analyzes interview answers for emotions (nervousness, confidence, stress, calmness, motivation), behavioral indicators (communication clarity, consistency, trustworthiness, professionalism, engagement), and language quality (grammar, fluency, vocabulary, hesitation). | Core |
| lib/nlp/advanced-emotion-detection.ts | Advanced emotion detection from text. Identifies specific emotional states beyond basic sentiment. | Core |
| lib/nlp/advanced-linguistic-analysis.ts | Advanced linguistic analysis. Analyzes sentence structure, vocabulary richness, coherence, and technical depth. | Core |
| lib/nlp/industry-specific-evaluator.ts | Industry-specific answer evaluation. Evaluates answers against domain-specific criteria (tech, finance, healthcare, etc.). | Core |
| lib/nlp/real-time-confidence-tracker.ts | Real-time confidence tracking during interviews. Monitors confidence indicators across multiple answers. | Core |
| lib/nlp/generate-feedback/route.ts | NLP feedback generation route handler. | Core |

### 6.10 Notifications (lib/notifications/)

| File | What it does | Status |
|------|-------------|--------|
| lib/notifications/send-notification.ts | Notification sender. Creates notification records in Firestore and optionally sends email. | Core |
| lib/notifications/types.ts | Notification type definitions. Defines all notification types and their payloads. | Core |

### 6.11 PDF (lib/pdf/)

| File | What it does | Status |
|------|-------------|--------|
| lib/pdf/generate-report.ts | PDF report generator using jsPDF + jsPDF-AutoTable. Creates comprehensive interview reports with scores, feedback, behavior analysis, recommendations. | Core |

### 6.12 Scoring (lib/scoring/)

| File | What it does | Status |
|------|-------------|--------|
| lib/scoring/weighted-scoring.ts | Weighted scoring system. Calculates weighted average scores with custom weights per question. Provides weight presets for different roles (equal, progressive, high-first, senior-focus, junior-focus). | Core |

### 6.13 Security (lib/security/)

| File | What it does | Status |
|------|-------------|--------|
| lib/security/anti-cheat.ts | Anti-cheating security system. SecurityMonitor class detects: tab switches, copy/paste attempts, DevTools opening, right-click, window blur. Logs events to /api/security/log-event. analyzeTimingPatterns() detects impossibly fast answers and bot-like consistent timing. | Core |
| lib/security/auth-context.ts | Authentication context utilities. Extracts and validates user context from requests. | Core |
| lib/security/guards.ts | Route guards. Verifies authentication and authorization for protected routes. | Core |
| lib/security/__tests__/guards.test.ts | Tests for route guards. | Test |

### 6.14 Services (lib/services/)

| File | What it does | Status |
|------|-------------|--------|
| lib/services/ai-model.service.ts | AI model service. Interfaces with HuggingFace Space (somriksur/HireFlow-Qwen-Fresh-Pro) via Gradio API. Handles question generation, health checks, response parsing. | Core |
| lib/services/categorization.service.ts | Student categorization service. Categorizes students by performance tier (top/mid/low) for interview drives. | Core |
| lib/services/college-name.service.ts | College name normalization service. Handles variations in college name spelling. | Core |
| lib/services/college-resolution.service.ts | College resolution service. Resolves college references across different data sources. | Core |
| lib/services/fallback-questions.ts | Fallback question bank. Provides pre-written questions when AI generation fails. Organized by role, level, and type. | Core |
| lib/services/migration-validation.service.ts | Data migration validation. Validates data integrity during schema migrations. | Utility |
| lib/services/nlp-evaluation.service.ts | NLP evaluation service. Orchestrates the full NLP evaluation pipeline for interview answers. | Core |
| lib/services/notification.service.ts | Notification service. Manages notification creation, delivery, and status updates. | Core |
| lib/services/ranking.service.ts | Student ranking service. Ranks students within a drive based on interview scores. | Core |
| lib/services/readiness.service.ts | Candidate readiness assessment. Evaluates if a candidate is ready for a specific role based on their profile. | Core |
| lib/services/report-generation.service.ts | Report generation service. Orchestrates comprehensive report creation for drives and individual interviews. | Core |
| lib/services/__tests__/ | Tests for services (8 test files). | Test |

### 6.15 Utils (lib/utils/)

| File | What it does | Status |
|------|-------------|--------|
| lib/utils/evaluation-report.ts | Evaluation report utilities. Formats and structures evaluation data for display. | Core |
| lib/utils/filter-interviews.ts | Interview filtering utilities. Filters interview lists by various criteria. | Core |
| lib/utils/search-engine.ts | Search engine utilities using Fuse.js for fuzzy search across platform entities. | Core |
| lib/utils/touch-gestures.ts | Touch gesture utilities for mobile. Detects swipe directions and handles touch events. | Core |

### 6.16 Root-Level Lib Files

| File | What it does | Status |
|------|-------------|--------|
| lib/local-voice-engine.ts | LocalVoiceEngine class. Drop-in replacement for Vapi SDK. Manages the complete local voice interview flow: mic capture (MediaRecorder API) -> STT (/api/voice/stt) -> LLM (/api/voice/chat) -> TTS (/api/voice/tts) -> Web Audio playback. Implements silence detection via Web Audio API AnalyserNode. Handles confidence-weighted repeat requests. | Core |
| lib/vapi.sdk.ts | Vapi SDK stub. Replaces old @vapi-ai/web SDK with no-op functions. Kept for backward compatibility. All voice functionality now uses LocalVoiceEngine. | Legacy |
| lib/vapi.config.ts | Voice configuration. Defines LOCAL_VOICE_AI_URL, defaultInterviewerPersona, buildInterviewerSystemPrompt(), getAssistantConfig(). | Core |
| lib/utils.ts | General utilities: cn() (Tailwind class merger), getTechLogos() (fetches devicons), getRandomInterviewCover() (deterministic cover selection). | Core |



---

## 7. MACHINE LEARNING PIPELINE

### 7.1 Complete Pipeline Flow

The MAIIS ML pipeline processes each candidate audio response through 8 sequential stages:

`
STAGE 1: Audio Input
  Raw audio file (WAV/WebM/MP3) from candidate microphone

STAGE 2: STT + Feature Extraction (stt_engine.py)
  faster-whisper transcription
  + confidence (duration-weighted exp(avg_logprob))
  + speech_rate (words/second)
  + hesitation (silence ratio)
  + energy_var (RMS frame variance)
  + pitch_var (F0 std-dev)
  + pause_mean_duration
  + voiced_ratio
  Output: TranscriptionResult (text + 7 features)

STAGE 3: Semantic Scoring (semantic_engine.py)
  TF-IDF vectorization (unigrams + bigrams, fitted on question bank)
  Bidirectional cosine similarity
  Keyword overlap boost (40% weight)
  Output: SemanticResult (similarity 0-1, relevance LOW/MEDIUM/HIGH)

STAGE 4: Feature Vector Assembly
  [confidence, speech_rate, hesitation, energy_var, pitch_var, similarity]
  6-dimensional feature vector

STAGE 5: State Classification (user_state_model.py)
  Mode A (trained): sklearn DecisionTree.predict(feature_vector)
  Mode B (rules): Priority-ordered threshold rules
  Output: UserStateResult (CONFIDENT/NERVOUS/UNCLEAR/IRRELEVANT, composite_score)

STAGE 6: Reliability Scoring (reliability_engine.py)
  Weighted sum: 0.35*conf + 0.20*fluency + 0.25*sim + 0.10*energy + 0.10*pitch
  UNCERTAIN detection: conf in [0.40,0.60] AND sim in [0.30,0.50]
  Output: ReliabilityScore (score, grade, uncertain bool)

STAGE 7: Adaptive Decision (interview_controller.py)
  State + uncertainty -> action selection
  Memory engine consultation (topic coverage, difficulty progression)
  Output: action type + next question text + TTS speed

STAGE 8: Voice Synthesis (prosody_controller + tts_engine + voice_converter)
  Prosody plan generation (pitch_scale, speed, pitch_curve)
  Text -> pyttsx3 -> WSOLA pitch shift -> LPC envelope transfer
  -> micro-variation -> blend -> normalize -> WAV output
`

### 7.2 Training Data Pipeline

`
Real recordings (data/recordings/)
  38 WAV files: koyel + somrik, 4 questions x 4 states
        |
        v
scripts/build_dataset.py
  STTEngine.transcribe() -> 7 features per file
  sentence-transformers similarity scoring
  Filename parsing -> label extraction
        |
        v
data/training_dataset.csv
  Columns: confidence, speech_rate, hesitation, energy_var, pitch_var, similarity, label
        |
        v
local_voice_ai/dataset_builder.py --generate-synthetic
  80 synthetic rows (20 per class) with realistic feature ranges
        |
        v
data/dataset/maiis_dataset.csv
        |
        v
local_voice_ai/train_model.py
  DecisionTreeClassifier(max_depth=4) + LogisticRegression(C=1.0)
  Stratified 80/20 split
  Best model saved
        |
        v
models/user_state_model.pkl + models/feature_names.json
`

### 7.3 Evaluation Results

Rule-based classifier on 20 scenarios:
- State accuracy: 85.0%
- Repeat accuracy: 100.0%
- Per-class: CONFIDENT 40%, NERVOUS 100%, UNCLEAR 100%, IRRELEVANT 100%

Trained model on 20 scenarios:
- State accuracy: 75.0% (trained on synthetic, tested on different distribution)

Ablation study results:
| Feature disabled | State accuracy | Drop |
|-----------------|---------------|------|
| Baseline (all features) | 85.0% | - |
| similarity disabled | 85.0% | 0.0% |
| hesitation disabled | 85.0% | 0.0% |
| pitch_var disabled | 50.0% | -35.0% |
| energy_var disabled | 50.0% | -35.0% |
| confidence disabled | 60.0% | -25.0% |

Key finding: pitch_var and energy_var are the most discriminative features. Removing either drops accuracy by 35 percentage points.

### 7.4 HuggingFace Question Generation Model

Separate from MAIIS, the platform uses a fine-tuned Qwen model for interview question generation:

Model: somriksur/HireFlow-Qwen-Fresh-Pro
Base: Qwen/Qwen2.5-0.5B-Instruct
Training: LoRA fine-tuning (r=32, alpha=64) on 5,270 interview questions
Training time: ~3 hours on Google Colab T4 GPU
Accuracy: 80%+ on question generation quality metrics
Deployment: HuggingFace Space (somriksur/hireflow-qwen-api) with Gradio interface

The model is called via /api/ai/generate-questions which uses the Gradio API (POST /call/predict).

---

## 8. SCRIPTS & AUTOMATION

### 8.1 Root-Level Python Scripts

| File | What it does | When used | Status |
|------|-------------|-----------|--------|
| generate_training_data.py | Generates 5,270 training examples for the Qwen model. Creates training_data.jsonl with interview questions across 30 technologies and 3 experience levels. | Before training the Qwen model | Core |
| train_fresh_model.py | Trains a fresh Qwen model from scratch using LoRA fine-tuning. Loads Qwen2.5-0.5B-Instruct, applies LoRA (r=32), trains for 6 epochs on 5,270 examples, merges adapters, uploads to HuggingFace. | Model training on Google Colab | Core |
| improve_existing_model.py | Improves an existing trained model with additional fine-tuning. Used to push accuracy from 80% toward 90%. | Model improvement iteration | Experimental |
| enhance_to_90_percent.py | Enhancement script targeting 90% accuracy. Uses more aggressive training parameters. | Accuracy improvement | Experimental |
| fine_tune_to_90_percent.py | Fine-tuning script specifically targeting 90% accuracy threshold. | Accuracy improvement | Experimental |
| test_model_accuracy.py | Professional accuracy testing for the Qwen model. Tests 8 scenarios with 4-component scoring (format quality 40pts, content quality 30pts, question quality 20pts, tech relevance 10pts). Saves report to accuracy_test_report.json. | After model training | Core |
| test_90_percent_accuracy.py | Accuracy test specifically checking if model meets 90% threshold. | Accuracy verification | Experimental |
| training_data_template.py | Template for creating training data. Provides structure for adding new training examples. | Data creation | Utility |
| setup_improvement_repo.py | Sets up the improvement repository structure on HuggingFace. | Repository setup | Utility |
| setup.py | Python package setup file. Defines package metadata and dependencies. | Package installation | Config |
| download_model.py | Downloads a model from HuggingFace to local storage. | Model management | Utility |

### 8.2 Root-Level Shell Scripts

| File | What it does | When used | Status |
|------|-------------|-----------|--------|
| PUSH_TO_GITHUB.sh | Pushes code to GitHub repository (Somriksur/ai_interviews_platform). Initializes git if needed, sets remote, adds all files, commits with message, force pushes to main/master. | Code deployment to GitHub | Utility |

### 8.3 Frontend Scripts (scripts/)

| File | What it does | When used | Status |
|------|-------------|-----------|--------|
| scripts/test-firebase-connection.ts | Tests Firebase connection and verifies Firestore is accessible. Run with: npm run test:firebase | Development setup verification | Utility |
| scripts/update-space.sh | Guide script for updating the HuggingFace Space. Prints step-by-step instructions for manually updating app.py in the Space. | Space updates | Utility |
| scripts/__tests__/ | Test files for scripts. | Testing | Test |

---

## 9. DEPLOYMENT FILES

### 9.1 HuggingFace Space Deployment

| File | What it does | Status |
|------|-------------|--------|
| deploy_space.py | Deploys HireFlow Space to HuggingFace. Clones the Space repo (somriksur/hireflow-qwen-api), copies space_files/ contents, commits and pushes. | Core |
| update_space.py | Quick update script for the Space. Clones, copies updated app.py, commits with improvement message, pushes. | Core |
| space_files/app.py | The actual Gradio application deployed to HuggingFace Space. Loads HireFlow-Qwen-Fresh-Pro model, exposes generate_interface() function, creates Gradio Interface with prompt/max_tokens/temperature inputs. Includes clean_and_extract_questions() for post-processing model output. | Core |
| space_files/app_fixed.py | Fixed version of the Space app with additional bug fixes. | Core |
| space_files/requirements.txt | Python dependencies for the HuggingFace Space: torch, transformers, gradio, etc. | Core |

### 9.2 Model Repository Management

| File | What it does | Status |
|------|-------------|--------|
| upload_to_new_repo.py | Uploads trained model to new HuggingFace repository (somriksur/HireFlow-Qwen-Fresh-Pro-Improve). Loads model, creates repo, saves locally, uploads with model card. | Core |
| colab_upload_model.py | Uploads improved model directly from Google Colab to HuggingFace. Handles authentication, repo creation, model verification, upload, and model card creation. | Core |
| colab_download_model.py | Downloads model from HuggingFace in Google Colab and creates ZIP for local download. Uses snapshot_download() and google.colab.files.download(). | Utility |

---

## 10. CONFIGURATION FILES

| File | What it does | Status |
|------|-------------|--------|
| .env | Environment variables for the Next.js app. Contains: FIREBASE_PROJECT_ID, FIREBASE_CLIENT_EMAIL, FIREBASE_PRIVATE_KEY, GROQ_API_KEY, GOOGLE_GENERATIVE_AI_API_KEY, HUGGINGFACE_ENDPOINT_URL, LOCAL_VOICE_AI_URL, NEXT_PUBLIC_VAPI_WEB_TOKEN (legacy). | Core |
| .gitignore | Git ignore rules. Excludes: node_modules/, .next/, .env, *.pkl, *.bin, __pycache__, .venv, data/outputs/, data/recordings/. | Config |
| package.json | Node.js project manifest. Defines: name (hireflow), version (1.0.0), scripts (dev, build, start, lint, test, test:firebase), dependencies (Next.js 15, React 19, Firebase, Groq, Gemini, TipTap, Recharts, jsPDF, Monaco Editor, etc.), devDependencies (Jest, Testing Library, TypeScript, Tailwind, ESLint). | Core |
| package-lock.json | Locked dependency versions for reproducible installs. | Config |
| tsconfig.json | TypeScript configuration. Defines compiler options, path aliases (@/* -> ./*), includes/excludes. | Core |
| next.config.mjs | Next.js configuration. Defines image domains, webpack config, environment variables, experimental features. | Core |
| next-env.d.ts | Next.js TypeScript environment declarations. Auto-generated. | Generated |
| eslint.config.mjs | ESLint configuration using flat config format. Extends next/core-web-vitals and next/typescript. | Config |
| postcss.config.mjs | PostCSS configuration for Tailwind CSS v4 processing. | Config |
| jest.config.js | Jest test runner configuration. Sets up ts-jest transformer, jsdom environment, module name mapper for path aliases, setup files. | Config |
| jest.setup.js | Jest setup file. Imports @testing-library/jest-dom for custom matchers. | Config |
| components.json | shadcn/ui configuration. Defines component style (default), Tailwind config path, component aliases. | Config |
| requirements.txt | Python dependencies for root-level ML scripts: torch, transformers, datasets, peft, trl, accelerate, bitsandbytes, huggingface_hub, numpy, pandas, scikit-learn, tqdm, python-dotenv, pytest, tensorboard, wandb. | Config |
| README.md | Project README. Overview, setup instructions, features list. | Documentation |
| .firebaserc | Firebase project aliases. Maps default to prepwise-2f3a0. | Config |
| firebase.json | Firebase project configuration. Defines Firestore, hosting rules. | Config |
| firestore.rules | Firestore security rules. Role-based read/write permissions. | Config |
| firestore.indexes.json | Firestore composite indexes for complex queries. | Config |
| .vscode/settings.json | VS Code workspace settings. | Config |

---

## 11. DATA FILES

| File | What it does | Status |
|------|-------------|--------|
| training_data.jsonl | 5,270 training examples for the Qwen model. Each line is a JSON object with instruction and output fields. Generated by generate_training_data.py. | Core |
| accuracy_test_report.json | JSON report from the last model accuracy test run. Contains: timestamp, model_name, overall_accuracy, total_score, max_score, status, category_performance breakdown, detailed_results per test case. | Generated |
| TTS - Copy/data/training_dataset.csv | Real-world training dataset built from actual voice recordings. 38 rows with 7 features + label. | Core |
| TTS - Copy/data/dataset/maiis_dataset.csv | Synthetic training dataset. 80 rows (20 per class) with realistic feature distributions. | Core |
| TTS - Copy/data/logs/ | 33 research CSV log files from evaluation sessions. Each file is one session with all interaction signals. | Research |

---

## 12. EXPERIMENTAL / UTILITY FILES

### 12.1 Experimental ML Scripts

| File | What it does | Status |
|------|-------------|--------|
| improve_existing_model.py | Attempts to improve existing model accuracy through additional fine-tuning. Uses higher LoRA rank and more epochs. | Experimental |
| enhance_to_90_percent.py | Enhancement targeting 90% accuracy. Uses curriculum learning approach. | Experimental |
| fine_tune_to_90_percent.py | Fine-tuning with 90% accuracy as explicit target. Uses different hyperparameters. | Experimental |
| test_90_percent_accuracy.py | Tests if model meets 90% accuracy threshold. | Experimental |
| training_data_template.py | Template for creating structured training data. | Utility |
| setup_improvement_repo.py | Sets up improvement repository structure. | Utility |
| setup.py | Python package setup. | Config |
| download_model.py | Downloads model from HuggingFace. | Utility |

### 12.2 Debug Routes

| Route | What it does | Status |
|-------|-------------|--------|
| /api/debug/drive-selections | Debug endpoint for inspecting drive selection data. Should be disabled in production. | Debug |
| /api/debug/student-auth | Debug endpoint for testing student authentication. Should be disabled in production. | Debug |

### 12.3 Legacy Files

| File | What it does | Status |
|------|-------------|--------|
| lib/vapi.sdk.ts | Vapi SDK stub. All voice functionality migrated to LocalVoiceEngine. Kept for backward compatibility. | Legacy |
| types/vapi.d.ts | Vapi type declarations. No longer actively used. | Legacy |
| types/vapi-web.d.ts | Vapi Web SDK type declarations. No longer actively used. | Legacy |
| app/api/vapi/token/route.ts | Vapi token generation endpoint. Legacy cloud voice path. | Legacy |

---

## 13. TEST SUITE

The project uses Jest + Testing Library for frontend tests and has 30+ test files.

### 13.1 API Route Tests

| Test File | What it tests |
|-----------|--------------|
| app/api/colleges/__tests__/error-handling.test.ts | College API error handling |
| app/api/colleges/__tests__/job-notifications.test.ts | Job notification workflow |
| app/api/colleges/__tests__/search.test.ts | College search functionality |
| app/api/colleges/__tests__/tag-students.test.ts | Student tagging |
| app/api/colleges/__tests__/upload-students.test.ts | Bulk student upload |
| app/api/drive-notifications/__tests__/respond.test.ts | Drive notification responses |
| app/api/interview-drives/__tests__/ai-pipeline.test.ts | AI question generation pipeline |
| app/api/interview-drives/__tests__/assign-students.test.ts | Student assignment to drives |
| app/api/job-notifications/__tests__/approval-workflow.test.ts | Job notification approval |
| app/api/job-notifications/__tests__/job-notification-system.test.ts | Full notification system |
| app/api/job-notifications/__tests__/respond.test.ts | Notification response handling |
| app/api/job-postings/__tests__/integration.test.ts | Job posting integration |
| app/api/job-postings/__tests__/notification-on-tagging.test.ts | Notifications when tagging colleges |
| app/api/job-postings/__tests__/students-reports.test.ts | Student reports for job postings |
| app/api/job-postings/__tests__/tagging.test.ts | College tagging |
| app/api/notifications/__tests__/security.test.ts | Notification security |
| app/api/organization/__tests__/interview-drives-notifications.test.ts | Drive notifications |
| app/api/organization/__tests__/profile.test.ts | Organization profile |
| app/api/organization/__tests__/reports-security.test.ts | Report security |
| app/api/organization/__tests__/reports.test.ts | Report generation |
| app/api/registration-requests/__tests__/approval-workflow.test.ts | Registration approval |
| app/api/students/__tests__/assigned-interviews-security.test.ts | Interview assignment security |
| app/api/students/__tests__/assigned-interviews.test.ts | Interview assignments |
| app/api/students/__tests__/profile-creation.test.ts | Student profile creation |
| app/api/students/__tests__/registration-requests.test.ts | Student registration |

### 13.2 Page Tests

| Test File | What it tests |
|-----------|--------------|
| app/college/__tests__/notification-ui.test.tsx | College notification UI |
| app/college/__tests__/registration-requests.test.tsx | Registration request UI |
| app/organization/__tests__/tag-colleges.test.tsx | Tag colleges UI |
| app/student/__tests__/check-status.test.tsx | Status check page |
| app/student/__tests__/register.test.tsx | Registration page |

### 13.3 Component Tests

| Test File | What it tests |
|-----------|--------------|
| components/reports/__tests__/ComprehensiveReportView.test.tsx | Report view component |
| components/reports/__tests__/ErrorHandling.test.tsx | Error handling in reports |
| components/reports/__tests__/RecommendationBadge.test.tsx | Recommendation badge |
| components/reports/__tests__/ReportExporter.test.tsx | Report export functionality |

### 13.4 Library Tests

| Test File | What it tests |
|-----------|--------------|
| lib/actions/__tests__/auth.action.test.ts | Auth actions |
| lib/middleware/__tests__/access-control.test.ts | Access control middleware |
| lib/middleware/__tests__/college-validation.test.ts | College validation |
| lib/security/__tests__/guards.test.ts | Route guards |
| lib/services/__tests__/advanced-nlp-integration.test.ts | NLP integration |
| lib/services/__tests__/cascading-updates.test.ts | Cascading data updates |
| lib/services/__tests__/categorization.test.ts | Student categorization |
| lib/services/__tests__/college-name.test.ts | College name normalization |
| lib/services/__tests__/college-resolution.test.ts | College resolution |
| lib/services/__tests__/migration-validation.test.ts | Data migration |
| lib/services/__tests__/notification.test.ts | Notification service |
| lib/services/__tests__/query-normalization.test.ts | Query normalization |

---

## 14. FILE CLASSIFICATION TABLE

| File | Category | Purpose | Critical |
|------|----------|---------|----------|
| TTS - Copy/app.py | Backend Core | FastAPI server entry point | Yes |
| TTS - Copy/local_voice_ai/stt_engine.py | Backend Core | STT + multimodal feature extraction | Yes |
| TTS - Copy/local_voice_ai/tts_engine.py | Backend Core | Text-to-speech synthesis | Yes |
| TTS - Copy/local_voice_ai/voice_converter.py | Backend Core | DSP voice conversion (WSOLA + LPC) | Yes |
| TTS - Copy/local_voice_ai/audio_processor.py | Backend Core | Audio post-processing | Yes |
| TTS - Copy/local_voice_ai/semantic_engine.py | Backend Core | TF-IDF semantic relevance scoring | Yes |
| TTS - Copy/local_voice_ai/user_state_model.py | Backend Core | Candidate state classification | Yes |
| TTS - Copy/local_voice_ai/reliability_engine.py | Backend Core | Reliability scoring + UNCERTAIN detection | Yes |
| TTS - Copy/local_voice_ai/interview_controller.py | Backend Core | Adaptive interview orchestrator | Yes |
| TTS - Copy/local_voice_ai/prosody_controller.py | Backend Core | Voice prosody generation | Yes |
| TTS - Copy/local_voice_ai/memory_engine.py | Backend Core | Session conversation memory | Yes |
| TTS - Copy/local_voice_ai/research_logger.py | Backend Core | Research data CSV logger | Yes |
| TTS - Copy/local_voice_ai/config.py | Backend Core | Application configuration | Yes |
| TTS - Copy/local_voice_ai/train_model.py | ML Training | scikit-learn model trainer | Yes |
| TTS - Copy/local_voice_ai/dataset_builder.py | ML Data | Training data management | Yes |
| TTS - Copy/local_voice_ai/evaluate.py | ML Evaluation | Evaluation + ablation study | Yes |
| TTS - Copy/models/faster-whisper-base/ | ML Model | Whisper STT model | Yes |
| TTS - Copy/models/user_state_model.pkl | ML Model | Trained state classifier | Yes |
| TTS - Copy/data/training_dataset.csv | Training Data | Real recording features | Yes |
| TTS - Copy/data/dataset/maiis_dataset.csv | Training Data | Synthetic training data | Yes |
| TTS - Copy/scripts/build_dataset.py | ML Script | Automated dataset builder | Yes |
| TTS - Copy/scripts/transcribe_audio.py | Utility | Audio transcription CLI | No |
| app/layout.tsx | Frontend Core | Root HTML layout | Yes |
| app/globals.css | Frontend Core | Global styles | Yes |
| app/(root)/page.tsx | Frontend Core | Candidate home page | Yes |
| app/auth/sign-in/page.tsx | Frontend Core | Sign-in page | Yes |
| app/auth/sign-up/page.tsx | Frontend Core | Sign-up page | Yes |
| app/candidate/dashboard/page.tsx | Frontend Core | Candidate dashboard | Yes |
| app/college/[collegeId]/dashboard/page.tsx | Frontend Core | College admin dashboard | Yes |
| app/organization/[orgId]/dashboard/page.tsx | Frontend Core | Recruiter dashboard | Yes |
| app/student/register/page.tsx | Frontend Core | Student registration | Yes |
| app/interview/page.tsx | Frontend Core | Interview creation | Yes |
| components/LocalVoiceInterview.tsx | Frontend Core | Local voice interview UI | Yes |
| components/VoiceInterview.tsx | Frontend Core | Voice interview UI (Vapi) | Yes |
| components/CodeEditor.tsx | Frontend Core | Monaco code editor | Yes |
| components/SecurityMonitor.tsx | Frontend Core | Anti-cheat monitoring | Yes |
| components/PerformanceCharts.tsx | Frontend Core | Performance visualization | Yes |
| components/reports/ComprehensiveReportView.tsx | Frontend Core | Interview report display | Yes |
| lib/local-voice-engine.ts | Frontend Core | Local voice engine | Yes |
| lib/actions/auth.action.ts | Frontend Core | Auth server actions | Yes |
| lib/actions/general.action.ts | Frontend Core | General server actions | Yes |
| lib/security/anti-cheat.ts | Frontend Core | Anti-cheat system | Yes |
| lib/scoring/weighted-scoring.ts | Frontend Core | Weighted scoring | Yes |
| lib/nlp/sentiment-behavior-analysis.ts | Frontend Core | NLP behavior analysis | Yes |
| lib/services/ai-model.service.ts | Frontend Core | HuggingFace Space integration | Yes |
| lib/pdf/generate-report.ts | Frontend Core | PDF report generation | Yes |
| lib/email/send-email.ts | Frontend Core | Email sending | Yes |
| firebase/admin.ts | Infrastructure | Firebase Admin SDK | Yes |
| firebase/client.ts | Infrastructure | Firebase Client SDK | Yes |
| app/api/voice/chat/route.ts | API Core | LLM chat for voice interviews | Yes |
| app/api/voice/stt/route.ts | API Core | STT proxy | Yes |
| app/api/voice/tts/route.ts | API Core | TTS proxy | Yes |
| app/api/ai/generate-questions/route.ts | API Core | Question generation | Yes |
| app/api/candidate/submit-interview/route.ts | API Core | Interview submission | Yes |
| app/api/interview-drives/[driveId]/route.ts | API Core | Drive management | Yes |
| app/api/organization/create/route.ts | API Core | Organization creation | Yes |
| app/api/security/log-event/route.ts | API Core | Security event logging | Yes |
| generate_training_data.py | ML Script | Training data generation | Yes |
| train_fresh_model.py | ML Script | Qwen model training | Yes |
| test_model_accuracy.py | ML Script | Model accuracy testing | Yes |
| deploy_space.py | Deployment | HuggingFace Space deployment | Yes |
| space_files/app.py | Deployment | Gradio Space application | Yes |
| upload_to_new_repo.py | Deployment | Model repository upload | Yes |
| colab_upload_model.py | Deployment | Colab model upload | Yes |
| PUSH_TO_GITHUB.sh | Deployment | GitHub push script | Yes |
| package.json | Config | Node.js project config | Yes |
| tsconfig.json | Config | TypeScript config | Yes |
| next.config.mjs | Config | Next.js config | Yes |
| jest.config.js | Config | Jest test config | Yes |
| .env | Config | Environment variables | Yes |
| firestore.rules | Config | Firestore security rules | Yes |
| training_data.jsonl | Data | Qwen training data | Yes |
| accuracy_test_report.json | Data | Model accuracy report | No |
| improve_existing_model.py | Experimental | Model improvement | No |
| enhance_to_90_percent.py | Experimental | 90% accuracy target | No |
| fine_tune_to_90_percent.py | Experimental | Fine-tuning experiment | No |
| test_90_percent_accuracy.py | Experimental | 90% accuracy test | No |
| lib/vapi.sdk.ts | Legacy | Vapi SDK stub | No |
| app/api/vapi/token/route.ts | Legacy | Vapi token endpoint | No |
| app/api/debug/drive-selections/route.ts | Debug | Debug endpoint | No |
| app/api/debug/student-auth/route.ts | Debug | Debug endpoint | No |
| colab_download_model.py | Utility | Model download | No |
| download_model.py | Utility | Model download | No |
| setup_improvement_repo.py | Utility | Repo setup | No |
| training_data_template.py | Utility | Data template | No |

---

## APPENDIX: SYSTEM MATURITY ASSESSMENT

### Production-Ready Components
- Firebase Auth + Firestore integration
- Campus recruitment workflow (Job Profile -> Tag Colleges -> Drive -> Assign -> Interview -> Results)
- NLP evaluation pipeline
- PDF report generation
- Email notification system
- Role-based access control
- Anti-cheat security monitoring
- Mobile-responsive UI

### Research-Grade Components
- MAIIS adaptive interview pipeline (WSOLA + LPC voice conversion)
- Multimodal feature extraction (7 acoustic features)
- Ablation study framework
- Research CSV logging
- Dual-mode classifier (trained + rules)

### Experimental Components
- 90% accuracy improvement scripts
- Team collaboration features
- Vapi cloud voice (replaced by local)

### Technical Debt
- Vapi legacy code (stubs kept for compatibility)
- Debug endpoints should be removed in production
- Some experimental ML scripts overlap in functionality

---

*Documentation generated: May 2026*
*Platform: HireFlow AI Interview Platform v1.0*
*Total files documented: 200+*
*Total lines of code: ~50,000+ (TypeScript/TSX) + ~15,000+ (Python)*
