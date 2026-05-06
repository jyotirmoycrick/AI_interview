"""
MAIIS — Evaluation Pipeline + Ablation Study
=============================================
Runs controlled experiments to measure MAIIS classifier accuracy and
quantify the contribution of each feature via ablation.

Experiments
───────────
  1. Rule-based system accuracy  (20 synthetic scenarios)
  2. Trained model accuracy      (same 20 scenarios, if model exists)
  3. Ablation study              (disable features one by one)

Metrics reported
─────────────────
  • Per-scenario: predicted vs expected state, pass/fail
  • Overall: accuracy, per-class accuracy
  • Confusion matrix
  • Feature importance (DecisionTree)
  • Ablation: accuracy drop when each feature is zeroed out

Output
───────
  Structured report to stdout + CSV via ResearchLogger.

CLI usage
──────────
  python -m local_voice_ai.evaluate
  python -m local_voice_ai.evaluate --log-dir data/logs --model-dir models/
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from local_voice_ai.semantic_engine import SemanticEngine, SemanticResult
from local_voice_ai.user_state_model import UserStateModel, UserStateResult, UserState
from local_voice_ai.reliability_engine import ReliabilityEngine, ReliabilityScore
from local_voice_ai.research_logger import ResearchLogger


# ── Test scenario ─────────────────────────────────────────────────────────────

@dataclass
class TestScenario:
    name: str
    question: str
    answer: str
    confidence: float
    speech_rate: float
    hesitation: float
    energy_var: float
    pitch_var: float
    expected_relevance: str
    expected_state: str
    expected_needs_repeat: bool


# ── 20 canonical scenarios ────────────────────────────────────────────────────

SCENARIOS: List[TestScenario] = [
    # ── CONFIDENT (5) ─────────────────────────────────────────────────────────
    TestScenario(
        name="CONF_01_python",
        question="Can you describe your experience with Python?",
        answer="I have five years of Python experience building data pipelines, REST APIs, and ML models using numpy, pandas, and scikit-learn.",
        confidence=0.88, speech_rate=2.2, hesitation=0.08, energy_var=0.0042, pitch_var=28.5,
        expected_relevance="MEDIUM", expected_state=UserState.CONFIDENT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="CONF_02_leadership",
        question="Tell me about your leadership experience.",
        answer="I led a team of six engineers for two years, managing sprint planning, code reviews, and stakeholder communication.",
        confidence=0.91, speech_rate=2.4, hesitation=0.06, energy_var=0.0051, pitch_var=32.0,
        expected_relevance="MEDIUM", expected_state=UserState.CONFIDENT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="CONF_03_strength",
        question="What is your greatest professional strength?",
        answer="My greatest strength is problem solving. I break complex problems into smaller components and address each systematically.",
        confidence=0.85, speech_rate=2.1, hesitation=0.10, energy_var=0.0038, pitch_var=25.0,
        expected_relevance="MEDIUM", expected_state=UserState.CONFIDENT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="CONF_04_project",
        question="Describe a challenging project you worked on.",
        answer="I built a real-time fraud detection system processing ten thousand transactions per second using Kafka and a custom anomaly detection algorithm.",
        confidence=0.87, speech_rate=2.3, hesitation=0.07, energy_var=0.0045, pitch_var=30.0,
        expected_relevance="MEDIUM", expected_state=UserState.CONFIDENT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="CONF_05_teamwork",
        question="How do you handle disagreements with colleagues?",
        answer="I listen carefully to understand their perspective, then present data to support my position. We usually reach consensus through open discussion.",
        confidence=0.89, speech_rate=2.0, hesitation=0.09, energy_var=0.0040, pitch_var=27.0,
        expected_relevance="MEDIUM", expected_state=UserState.CONFIDENT, expected_needs_repeat=False,
    ),
    # ── NERVOUS (5) ───────────────────────────────────────────────────────────
    TestScenario(
        name="NERV_01_hesitant",
        question="Describe a challenging project you worked on.",
        answer="Um... I worked on... a project. It was... quite difficult. We had to... solve some problems.",
        confidence=0.62, speech_rate=0.9, hesitation=0.52, energy_var=0.0008, pitch_var=9.0,
        expected_relevance="MEDIUM", expected_state=UserState.NERVOUS, expected_needs_repeat=False,
    ),
    TestScenario(
        name="NERV_02_flat",
        question="What motivates you at work?",
        answer="I like working. It is good. I enjoy my job.",
        confidence=0.70, speech_rate=1.1, hesitation=0.40, energy_var=0.0004, pitch_var=7.0,
        expected_relevance="MEDIUM", expected_state=UserState.NERVOUS, expected_needs_repeat=False,
    ),
    TestScenario(
        name="NERV_03_slow",
        question="How do you prioritise tasks?",
        answer="I... I usually... make a list. And then... I do the most important ones first.",
        confidence=0.65, speech_rate=0.8, hesitation=0.48, energy_var=0.0006, pitch_var=8.5,
        expected_relevance="MEDIUM", expected_state=UserState.NERVOUS, expected_needs_repeat=False,
    ),
    TestScenario(
        name="NERV_04_monotone",
        question="Tell me about a time you failed.",
        answer="I failed once. It was bad. I learned from it.",
        confidence=0.72, speech_rate=1.0, hesitation=0.38, energy_var=0.0003, pitch_var=6.0,
        expected_relevance="MEDIUM", expected_state=UserState.NERVOUS, expected_needs_repeat=False,
    ),
    TestScenario(
        name="NERV_05_pauses",
        question="Where do you see yourself in five years?",
        answer="In five years... I hope to... be in a senior role. Maybe... management.",
        confidence=0.68, speech_rate=0.7, hesitation=0.55, energy_var=0.0005, pitch_var=10.0,
        expected_relevance="MEDIUM", expected_state=UserState.NERVOUS, expected_needs_repeat=False,
    ),
    # ── UNCLEAR (5) ───────────────────────────────────────────────────────────
    TestScenario(
        name="UNCL_01_noisy",
        question="Tell me about your leadership experience.",
        answer="",
        confidence=0.21, speech_rate=0.0, hesitation=0.0, energy_var=0.0001, pitch_var=2.0,
        expected_relevance="LOW", expected_state=UserState.UNCLEAR, expected_needs_repeat=True,
    ),
    TestScenario(
        name="UNCL_02_garbled",
        question="What is your greatest strength?",
        answer="Mmm hm",
        confidence=0.18, speech_rate=0.5, hesitation=0.1, energy_var=0.0002, pitch_var=3.0,
        expected_relevance="LOW", expected_state=UserState.UNCLEAR, expected_needs_repeat=True,
    ),
    TestScenario(
        name="UNCL_03_background",
        question="Describe your technical skills.",
        answer="",
        confidence=0.30, speech_rate=0.0, hesitation=0.0, energy_var=0.0001, pitch_var=1.5,
        expected_relevance="LOW", expected_state=UserState.UNCLEAR, expected_needs_repeat=True,
    ),
    TestScenario(
        name="UNCL_04_verylow",
        question="How do you handle stress?",
        answer="Uh",
        confidence=0.22, speech_rate=0.3, hesitation=0.05, energy_var=0.0001, pitch_var=2.5,
        expected_relevance="LOW", expected_state=UserState.UNCLEAR, expected_needs_repeat=True,
    ),
    TestScenario(
        name="UNCL_05_silence",
        question="What are your career goals?",
        answer="",
        confidence=0.15, speech_rate=0.0, hesitation=0.0, energy_var=0.00005, pitch_var=1.0,
        expected_relevance="LOW", expected_state=UserState.UNCLEAR, expected_needs_repeat=True,
    ),
    # ── IRRELEVANT (5) ────────────────────────────────────────────────────────
    TestScenario(
        name="IRRL_01_cooking",
        question="What is your greatest professional strength?",
        answer="I really enjoy cooking Italian food on weekends. My favourite dish is pasta carbonara.",
        confidence=0.82, speech_rate=2.0, hesitation=0.10, energy_var=0.0038, pitch_var=24.0,
        expected_relevance="LOW", expected_state=UserState.IRRELEVANT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="IRRL_02_weather",
        question="How do you handle tight deadlines?",
        answer="The weather has been really nice lately. I went hiking last weekend and it was beautiful.",
        confidence=0.84, speech_rate=2.1, hesitation=0.08, energy_var=0.0041, pitch_var=26.0,
        expected_relevance="LOW", expected_state=UserState.IRRELEVANT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="IRRL_03_sports",
        question="Describe your experience with databases.",
        answer="I love watching football. My favourite team won the championship last year.",
        confidence=0.80, speech_rate=1.9, hesitation=0.12, energy_var=0.0035, pitch_var=22.0,
        expected_relevance="LOW", expected_state=UserState.IRRELEVANT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="IRRL_04_travel",
        question="What programming languages do you know?",
        answer="I visited Japan last summer. Tokyo is an amazing city with incredible food.",
        confidence=0.83, speech_rate=2.0, hesitation=0.09, energy_var=0.0039, pitch_var=23.0,
        expected_relevance="LOW", expected_state=UserState.IRRELEVANT, expected_needs_repeat=False,
    ),
    TestScenario(
        name="IRRL_05_movies",
        question="How do you stay updated with technology trends?",
        answer="I watched a great movie last night. It was a science fiction film about space exploration.",
        confidence=0.81, speech_rate=2.0, hesitation=0.11, energy_var=0.0037, pitch_var=21.0,
        expected_relevance="LOW", expected_state=UserState.IRRELEVANT, expected_needs_repeat=False,
    ),
]


# ── Scenario result ───────────────────────────────────────────────────────────

@dataclass
class ScenarioResult:
    scenario: TestScenario
    predicted_relevance: str
    predicted_state: str
    predicted_needs_repeat: bool
    reliability_score: float
    reliability_grade: str
    relevance_correct: bool
    state_correct: bool
    repeat_correct: bool
    all_correct: bool


# ── Evaluator ─────────────────────────────────────────────────────────────────

class MAIISEvaluator:
    """
    Runs all evaluation experiments for MAIIS.

    Experiments:
      1. Rule-based accuracy on 20 scenarios
      2. Trained model accuracy (if model exists)
      3. Ablation study (disable features one by one)
    """

    def __init__(
        self,
        log_dir: Optional[Path] = None,
        model_dir: Optional[Path] = None,
    ):
        self._log_dir   = log_dir   or Path("data/logs")
        self._model_dir = model_dir or Path("models")
        self._reliability = ReliabilityEngine()

    def _make_semantic(self, scenarios: List[TestScenario]) -> SemanticEngine:
        """Fit TF-IDF on the full scenario corpus."""
        engine = SemanticEngine()
        corpus = [s.question for s in scenarios] + [s.answer for s in scenarios if s.answer]
        engine.fit_on_questions(corpus)
        return engine

    def _run_scenarios(
        self,
        scenarios: List[TestScenario],
        state_model: UserStateModel,
        semantic: SemanticEngine,
        logger: ResearchLogger,
        tag: str = "",
    ) -> List[ScenarioResult]:
        results: List[ScenarioResult] = []

        for sc in scenarios:
            sem: SemanticResult = semantic.score(sc.question, sc.answer)
            state: UserStateResult = state_model.classify(
                acoustic_confidence=sc.confidence,
                speech_rate=sc.speech_rate,
                hesitation=sc.hesitation,
                energy_var=sc.energy_var,
                pitch_var=sc.pitch_var,
                semantic_similarity=sem.similarity,
            )
            rel: ReliabilityScore = self._reliability.compute(
                confidence=sc.confidence,
                hesitation=sc.hesitation,
                semantic_similarity=sem.similarity,
                energy_var=sc.energy_var,
                pitch_var=sc.pitch_var,
            )
            needs_repeat = sc.confidence < 0.45 or len(sc.answer.strip()) < 5

            rel_ok    = sem.relevance == sc.expected_relevance
            state_ok  = state.state   == sc.expected_state
            repeat_ok = needs_repeat  == sc.expected_needs_repeat
            all_ok    = rel_ok and state_ok and repeat_ok

            results.append(ScenarioResult(
                scenario=sc,
                predicted_relevance=sem.relevance,
                predicted_state=state.state,
                predicted_needs_repeat=needs_repeat,
                reliability_score=rel.score,
                reliability_grade=rel.grade,
                relevance_correct=rel_ok,
                state_correct=state_ok,
                repeat_correct=repeat_ok,
                all_correct=all_ok,
            ))

            status = "✅" if all_ok else "❌"
            print(
                f"  {status} {sc.name:<22}  "
                f"state: pred={state.state:<12} exp={sc.expected_state:<12} {'✓' if state_ok else '✗'}  "
                f"rel: pred={sem.relevance:<8} exp={sc.expected_relevance:<8} {'✓' if rel_ok else '✗'}  "
                f"repeat: {'✓' if repeat_ok else '✗'}"
            )

            logger.log(
                question=sc.question, answer=sc.answer,
                confidence=sc.confidence, speech_rate=sc.speech_rate,
                hesitation=sc.hesitation, energy_var=sc.energy_var,
                pitch_var=sc.pitch_var, semantic_similarity=sem.similarity,
                relevance_label=sem.relevance, user_state=state.state,
                composite_score=state.confidence_score,
                reliability_score=rel.score, reliability_grade=rel.grade,
                system_action=f"eval_{tag}_{sc.name.lower()}",
                tts_speed=1.0, needs_repeat=needs_repeat,
            )

        return results

    def _print_summary(self, results: List[ScenarioResult], title: str) -> Dict:
        n = len(results)
        if n == 0:
            return {}

        rel_acc    = sum(r.relevance_correct for r in results) / n
        state_acc  = sum(r.state_correct     for r in results) / n
        repeat_acc = sum(r.repeat_correct    for r in results) / n
        overall    = sum(r.all_correct       for r in results) / n
        avg_rel    = sum(r.reliability_score for r in results) / n

        print(f"\n{'─'*70}")
        print(f"  {title}")
        print(f"{'─'*70}")
        print(f"  Scenarios          : {n}")
        print(f"  Relevance acc      : {rel_acc:.1%}")
        print(f"  State acc          : {state_acc:.1%}")
        print(f"  Repeat acc         : {repeat_acc:.1%}")
        print(f"  Overall acc        : {overall:.1%}")
        print(f"  Avg reliability    : {avg_rel:.4f}")

        # Per-class accuracy
        states = [UserState.CONFIDENT, UserState.NERVOUS, UserState.UNCLEAR, UserState.IRRELEVANT]
        print("\n  Per-class state accuracy:")
        for s in states:
            relevant = [r for r in results if r.scenario.expected_state == s]
            if relevant:
                acc = sum(r.state_correct for r in relevant) / len(relevant)
                print(f"    {s:<12}: {acc:.1%}  ({len(relevant)} scenarios)")

        # Confusion matrix
        labels = sorted(set(r.scenario.expected_state for r in results))
        print(f"\n  Confusion matrix (rows=true, cols=pred)  labels={labels}")
        for true_lbl in labels:
            row = [
                sum(1 for r in results
                    if r.scenario.expected_state == true_lbl
                    and r.predicted_state == pred_lbl)
                for pred_lbl in labels
            ]
            print(f"    {true_lbl:<12}: {row}")

        return {
            "n": n, "relevance_accuracy": round(rel_acc, 4),
            "state_accuracy": round(state_acc, 4),
            "repeat_accuracy": round(repeat_acc, 4),
            "overall_accuracy": round(overall, 4),
            "avg_reliability": round(avg_rel, 4),
        }

    def run_rules(self, scenarios: Optional[List[TestScenario]] = None) -> Dict:
        """Experiment 1: Rule-based classifier accuracy."""
        scenarios = scenarios or SCENARIOS
        semantic = self._make_semantic(scenarios)
        state_model = UserStateModel(use_trained=False)
        logger = ResearchLogger(output_dir=self._log_dir, session_id="eval_rules")

        print("\n" + "="*70)
        print("EXPERIMENT 1 — RULE-BASED CLASSIFIER")
        print("="*70)
        results = self._run_scenarios(scenarios, state_model, semantic, logger, tag="rules")
        logger.save()
        return self._print_summary(results, "Rule-Based Results")

    def run_trained(self, scenarios: Optional[List[TestScenario]] = None) -> Optional[Dict]:
        """Experiment 2: Trained model accuracy (skipped if no model exists)."""
        model_path = self._model_dir / "user_state_model.pkl"
        if not model_path.exists():
            print(f"\n[Evaluator] Trained model not found at {model_path}. Skipping Experiment 2.")
            print("  Run: python -m local_voice_ai.dataset_builder --generate-synthetic")
            print("  Then: python -m local_voice_ai.train_model")
            return None

        scenarios = scenarios or SCENARIOS
        semantic = self._make_semantic(scenarios)
        state_model = UserStateModel(model_path=model_path, use_trained=True)
        logger = ResearchLogger(output_dir=self._log_dir, session_id="eval_trained")

        print("\n" + "="*70)
        print("EXPERIMENT 2 — TRAINED MODEL CLASSIFIER")
        print("="*70)
        results = self._run_scenarios(scenarios, state_model, semantic, logger, tag="trained")
        logger.save()
        return self._print_summary(results, "Trained Model Results")

    def run_ablation(self, scenarios: Optional[List[TestScenario]] = None) -> Dict:
        """
        Experiment 3: Ablation study.

        Disable each feature one at a time by zeroing it out, measure
        accuracy drop vs the full rule-based system.
        """
        scenarios = scenarios or SCENARIOS
        semantic = self._make_semantic(scenarios)

        # Features to ablate and their zero-out values
        ablation_features = {
            "similarity":  ("semantic_similarity", 0.0),
            "hesitation":  ("hesitation",          0.0),
            "pitch_var":   ("pitch_var",            0.0),
            "energy_var":  ("energy_var",           0.0),
            "confidence":  ("confidence",           0.5),  # neutral, not zero
        }

        # Baseline (all features)
        baseline_model = UserStateModel(use_trained=False)
        baseline_logger = ResearchLogger(output_dir=self._log_dir, session_id="ablation_baseline")
        baseline_results = self._run_scenarios(scenarios, baseline_model, semantic, baseline_logger, tag="baseline")
        baseline_logger.save()
        baseline_acc = sum(r.state_correct for r in baseline_results) / len(baseline_results)

        print("\n" + "="*70)
        print("EXPERIMENT 3 — ABLATION STUDY")
        print("="*70)
        print(f"  Baseline state accuracy: {baseline_acc:.1%}")
        print(f"\n  {'Feature disabled':<20}  {'State acc':>10}  {'Drop':>8}")
        print(f"  {'─'*42}")

        ablation_results: Dict[str, float] = {"baseline": round(baseline_acc, 4)}

        for feat_name, (field_name, zero_val) in ablation_features.items():
            # Create modified scenarios with this feature zeroed out
            modified: List[TestScenario] = []
            for sc in scenarios:
                from copy import copy
                sc_mod = copy(sc)
                setattr(sc_mod, field_name, zero_val)
                modified.append(sc_mod)

            # Re-fit semantic on modified corpus (answers unchanged)
            sem_mod = self._make_semantic(modified)
            model_mod = UserStateModel(use_trained=False)
            logger_mod = ResearchLogger(
                output_dir=self._log_dir,
                session_id=f"ablation_{feat_name}",
            )
            res = self._run_scenarios(modified, model_mod, sem_mod, logger_mod, tag=f"abl_{feat_name}")
            logger_mod.save()

            acc = sum(r.state_correct for r in res) / len(res)
            drop = baseline_acc - acc
            ablation_results[feat_name] = round(acc, 4)

            print(f"  {feat_name:<20}  {acc:>10.1%}  {drop:>+8.1%}")

        print(f"  {'─'*42}")
        print(f"\n  Interpretation: larger drop = feature is more important.\n")
        return ablation_results

    def run_all(self) -> Dict:
        """Run all three experiments and return combined metrics."""
        rules_metrics   = self.run_rules()
        trained_metrics = self.run_trained()
        ablation_metrics = self.run_ablation()

        print("\n" + "="*70)
        print("MAIIS EVALUATION COMPLETE")
        print("="*70)
        print(f"  Rule-based state accuracy  : {rules_metrics.get('state_accuracy', 0):.1%}")
        if trained_metrics:
            print(f"  Trained model state acc    : {trained_metrics.get('state_accuracy', 0):.1%}")
        print(f"  Ablation baseline          : {ablation_metrics.get('baseline', 0):.1%}")
        print("="*70 + "\n")

        return {
            "rules":    rules_metrics,
            "trained":  trained_metrics,
            "ablation": ablation_metrics,
        }

    @staticmethod
    def compute_metrics(results: List[ScenarioResult]) -> Dict:
        n = len(results)
        if n == 0:
            return {}
        return {
            "n_scenarios":        n,
            "relevance_accuracy": round(sum(r.relevance_correct for r in results) / n, 4),
            "state_accuracy":     round(sum(r.state_correct     for r in results) / n, 4),
            "repeat_accuracy":    round(sum(r.repeat_correct    for r in results) / n, 4),
            "overall_accuracy":   round(sum(r.all_correct       for r in results) / n, 4),
            "avg_reliability":    round(sum(r.reliability_score for r in results) / n, 4),
        }


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="MAIIS Evaluation Pipeline")
    parser.add_argument("--log-dir",   type=Path, default=Path("data/logs"),  dest="log_dir")
    parser.add_argument("--model-dir", type=Path, default=Path("models"),     dest="model_dir")
    parser.add_argument("--rules-only",   action="store_true", dest="rules_only")
    parser.add_argument("--trained-only", action="store_true", dest="trained_only")
    parser.add_argument("--ablation-only",action="store_true", dest="ablation_only")
    args = parser.parse_args()

    evaluator = MAIISEvaluator(log_dir=args.log_dir, model_dir=args.model_dir)

    if args.rules_only:
        evaluator.run_rules()
    elif args.trained_only:
        evaluator.run_trained()
    elif args.ablation_only:
        evaluator.run_ablation()
    else:
        evaluator.run_all()


# Keep backward-compatible alias
SAMIISEvaluator = MAIISEvaluator

if __name__ == "__main__":
    main()
