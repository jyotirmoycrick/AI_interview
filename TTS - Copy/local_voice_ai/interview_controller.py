"""
MAIIS — Adaptive Interview Strategy Engine
============================================
Full MAIIS pipeline orchestrator. Handles 5 states including UNCERTAIN.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from local_voice_ai.config import AppConfig
from local_voice_ai.stt_engine import STTEngine, TranscriptionResult
from local_voice_ai.tts_engine import TTSEngine
from local_voice_ai.semantic_engine import SemanticEngine, SemanticResult
from local_voice_ai.user_state_model import UserStateModel, UserStateResult, UserState
from local_voice_ai.reliability_engine import ReliabilityEngine, ReliabilityScore
from local_voice_ai.memory_engine import MemoryEngine
from local_voice_ai.research_logger import ResearchLogger
from local_voice_ai.prosody_controller import generate_prosody


_TTS_SPEED = {
    UserState.CONFIDENT:  1.08,
    UserState.NERVOUS:    0.88,
    UserState.UNCLEAR:    1.00,
    UserState.IRRELEVANT: 0.95,
    "UNCERTAIN":          0.95,
}


class Action:
    DEEPER_QUESTION   = "deeper_question"
    SUPPORTIVE_NEXT   = "supportive_next"
    REPEAT_REQUEST    = "repeat_request"
    REPHRASE_QUESTION = "rephrase_question"
    CLARIFICATION     = "clarification"
    REDIRECT          = "redirect"
    STANDARD_NEXT     = "standard_next"
    UNCERTAIN_FOLLOWUP = "uncertain_followup"


@dataclass
class InterviewDecision:
    system_action: str
    next_question_text: str
    tts_output_path: Optional[Path]
    transcription: TranscriptionResult
    semantic: SemanticResult
    user_state_result: UserStateResult
    reliability: ReliabilityScore
    tts_speed: float
    timestamp: float = field(default_factory=time.time)

    @property
    def decision_type(self) -> str:
        return self.system_action


class InterviewController:
    """
    MAIIS Adaptive Interview Strategy Engine.

    States handled: CONFIDENT, NERVOUS, UNCLEAR, IRRELEVANT, UNCERTAIN.
    """

    def __init__(
        self,
        config: AppConfig,
        question_bank: Optional[List[str]] = None,
        topics: Optional[List[str]] = None,
        log_dir: Optional[Path] = None,
        use_trained_model: bool = True,
    ):
        self.config = config
        self._stt         = STTEngine(config)
        self._tts         = TTSEngine(config)
        self._semantic    = SemanticEngine(question_bank or [])
        self._state       = UserStateModel(use_trained=use_trained_model)
        self._reliability = ReliabilityEngine()
        self._memory      = MemoryEngine(question_bank or [], topics)
        self._logger      = ResearchLogger(output_dir=log_dir or (config.data_dir / "logs"))
        self._repeat_count: int = 0
        print(f"✅ MAIIS InterviewController ready  (classifier mode={self._state.mode})")

    def _select_action_and_question(
        self,
        state: str,
        is_uncertain: bool,
        questions: List[str],
        current_index: int,
        current_question: str,
    ) -> tuple[str, str, int]:
        n = len(questions)

        # UNCERTAIN — ask follow-up clarification before advancing
        if is_uncertain:
            return (
                Action.UNCERTAIN_FOLLOWUP,
                "Could you elaborate a bit more on that? "
                "I want to make sure I understand your answer correctly.",
                current_index,
            )

        if state == UserState.UNCLEAR:
            if self._repeat_count >= 1:
                self._repeat_count = 0
                return (
                    Action.REPHRASE_QUESTION,
                    f"Let me rephrase that. {current_question} Please take your time.",
                    current_index,
                )
            self._repeat_count += 1
            return (
                Action.REPEAT_REQUEST,
                "I'm sorry, I didn't quite catch that. Could you please repeat your answer?",
                current_index,
            )

        self._repeat_count = 0

        if state == UserState.NERVOUS:
            next_idx = self._memory.get_next_question_index(current_index)
            base_q = questions[next_idx] if n > 0 else "Please continue."
            return Action.SUPPORTIVE_NEXT, f"Take your time. {base_q}", next_idx

        if state == UserState.IRRELEVANT:
            if self._memory.should_redirect():
                return (
                    Action.REDIRECT,
                    f"I'd like to bring us back to the topic. {current_question}",
                    current_index,
                )
            return (
                Action.CLARIFICATION,
                "Interesting. Could you clarify how that relates to the question I asked?",
                current_index,
            )

        # CONFIDENT
        if self._memory.should_increase_difficulty():
            return (
                Action.DEEPER_QUESTION,
                "That's a strong answer. Could you walk me through the implementation "
                "details or a specific challenge you faced?",
                current_index,
            )

        next_idx = self._memory.get_next_question_index(current_index)
        next_q = questions[next_idx] if n > 0 else "Thank you for your answer."
        return Action.STANDARD_NEXT, next_q, next_idx

    def process_response(
        self,
        audio_path: Path,
        questions: List[str],
        current_question_index: int,
        speaker_wav: Path,
        language: str = "en",
    ) -> InterviewDecision:
        """Full MAIIS adaptive cycle for one candidate response."""
        current_question = (
            questions[current_question_index]
            if 0 <= current_question_index < len(questions) else ""
        )

        # 1. Multimodal STT
        stt_result: TranscriptionResult = self._stt.transcribe_with_confidence(audio_path)

        # 2. Semantic relevance
        sem_result: SemanticResult = self._semantic.score(current_question, stt_result.text)

        # 3. User state (trained or rule-based)
        state_result: UserStateResult = self._state.classify(
            acoustic_confidence=stt_result.confidence,
            speech_rate=stt_result.speech_rate,
            hesitation=stt_result.hesitation,
            energy_var=stt_result.energy_var,
            pitch_var=stt_result.pitch_var,
            semantic_similarity=sem_result.similarity,
        )

        # 4. Reliability + UNCERTAIN detection
        rel_result: ReliabilityScore = self._reliability.compute(
            confidence=stt_result.confidence,
            hesitation=stt_result.hesitation,
            semantic_similarity=sem_result.similarity,
            energy_var=stt_result.energy_var,
            pitch_var=stt_result.pitch_var,
        )

        # 5. Adaptive strategy
        action, next_text, next_idx = self._select_action_and_question(
            state=state_result.state,
            is_uncertain=rel_result.uncertain,
            questions=questions,
            current_index=current_question_index,
            current_question=current_question,
        )
        effective_state = "UNCERTAIN" if rel_result.uncertain else state_result.state
        tts_speed = _TTS_SPEED.get(effective_state, 1.0)

        # 6. State-aware prosody
        generate_prosody(text=next_text, user_state=state_result.state)

        # 7. TTS synthesis
        tts_path: Optional[Path] = None
        try:
            tts_path = self._tts.synthesize(
                text=next_text,
                speaker_wav=speaker_wav,
                language=language,
                speed_override=tts_speed,
                user_state=state_result.state,
            )
        except Exception as exc:
            print(f"⚠️  TTS synthesis failed: {exc}")

        # 8. Memory update
        self._memory.add_entry(
            question=current_question,
            answer=stt_result.text,
            user_state=state_result.state,
            reliability_score=rel_result.score,
            semantic_sim=sem_result.similarity,
            question_index=current_question_index,
        )

        # 9. Research log
        self._logger.log(
            question=current_question,
            answer=stt_result.text,
            confidence=stt_result.confidence,
            speech_rate=stt_result.speech_rate,
            hesitation=stt_result.hesitation,
            energy_var=stt_result.energy_var,
            pitch_var=stt_result.pitch_var,
            semantic_similarity=sem_result.similarity,
            relevance_label=sem_result.relevance,
            user_state=effective_state,
            composite_score=state_result.confidence_score,
            reliability_score=rel_result.score,
            reliability_grade=rel_result.grade,
            system_action=action,
            tts_speed=tts_speed,
            needs_repeat=stt_result.needs_repeat,
        )

        print(
            f"[MAIIS][DECISION] action={action!r}  state={effective_state!r}  "
            f"uncertain={rel_result.uncertain}  "
            f"reliability={rel_result.score:.4f}({rel_result.grade})  "
            f"tts_speed={tts_speed:.2f}  classifier={self._state.mode}"
        )

        return InterviewDecision(
            system_action=action,
            next_question_text=next_text,
            tts_output_path=tts_path,
            transcription=stt_result,
            semantic=sem_result,
            user_state_result=state_result,
            reliability=rel_result,
            tts_speed=tts_speed,
        )

    def save_log(self) -> Path:
        return self._logger.save()

    def print_session_summary(self) -> None:
        self._logger.save()
        summary = self._memory.get_summary()
        print("\n" + "="*70)
        print("MAIIS SESSION SUMMARY")
        print("="*70)
        print(f"  Total turns        : {summary['total_turns']}")
        print(f"  Avg reliability    : {summary['avg_reliability']:.4f}")
        print(f"  State distribution : {summary['state_distribution']}")
        print(f"  Topic coverage     : {summary['topic_coverage']}")
        print(f"  Classifier mode    : {self._state.mode}")
        print(f"  Log file           : {self._logger.csv_path}")
        print("="*70 + "\n")
