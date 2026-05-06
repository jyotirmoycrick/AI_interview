"""
SAMIIS — Semantic Engine
=========================
Measures the semantic relevance of a candidate's answer relative to the
interview question using TF-IDF vectorisation and cosine similarity.

No neural language model is used.  The entire module runs on scikit-learn's
sparse TF-IDF implementation, which is deterministic, explainable, and
fast enough for real-time interview use.

Why TF-IDF + cosine similarity?
─────────────────────────────────
• Interpretable: every dimension of the vector corresponds to a known word.
• Deterministic: same inputs always produce the same output — essential for
  reproducible research evaluation.
• No model weights: the vocabulary is built from the question bank at
  initialisation time, so the system is fully self-contained.
• Proven baseline: TF-IDF cosine similarity is the standard IR baseline
  against which neural retrieval models are benchmarked.

Relevance thresholds (calibrated on interview domain):
  LOW    < 0.30  — answer is off-topic or empty
  MEDIUM 0.30–0.60 — partial relevance, some key terms shared
  HIGH   > 0.60  — answer directly addresses the question

Returned SemanticResult
────────────────────────
{
    "similarity":  float,                    # cosine similarity 0–1
    "relevance":   "LOW"|"MEDIUM"|"HIGH",    # categorical label
    "question":    str,                      # question that was asked
    "answer":      str,                      # candidate's answer
}
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ── Relevance thresholds (calibrated for hybrid TF-IDF + keyword overlap) ────
# TF-IDF cosine similarity between Q&A pairs is structurally lower than
# within-domain similarity because questions and answers use different
# vocabulary.  These thresholds are calibrated to the hybrid scorer's
# actual output distribution.

RELEVANCE_LOW_THRESHOLD  = 0.10   # below → clearly off-topic
RELEVANCE_HIGH_THRESHOLD = 0.35   # above → clearly on-topic


def _label(similarity: float) -> str:
    if similarity < RELEVANCE_LOW_THRESHOLD:
        return "LOW"
    if similarity <= RELEVANCE_HIGH_THRESHOLD:
        return "MEDIUM"
    return "HIGH"


# ── Result dataclass ──────────────────────────────────────────────────────────

@dataclass
class SemanticResult:
    similarity: float          # cosine similarity 0.0 – 1.0
    relevance: str             # "LOW" | "MEDIUM" | "HIGH"
    question: str
    answer: str

    def __repr__(self) -> str:
        return (
            f"SemanticResult(similarity={self.similarity:.3f}, "
            f"relevance={self.relevance!r})"
        )


# ── Engine ────────────────────────────────────────────────────────────────────

class SemanticEngine:
    """
    TF-IDF based semantic relevance scorer.

    The vectoriser is fitted once on the full question bank so that the
    vocabulary reflects the interview domain.  At inference time, both the
    question and the candidate's answer are transformed into TF-IDF vectors
    and their cosine similarity is computed.

    Usage
    ──────
        engine = SemanticEngine(question_bank)
        result = engine.score(question, answer)
        print(result.relevance)   # "HIGH"
    """

    def __init__(self, question_bank: List[str] | None = None):
        """
        Parameters
        ----------
        question_bank : List of all interview questions.  Used to fit the
                        TF-IDF vocabulary.  If None, the vectoriser is fitted
                        lazily on the first call to score().
        """
        self._vectorizer = TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),      # unigrams + bigrams for better coverage
            min_df=1,
            max_df=0.95,
            sublinear_tf=True,       # log(1 + tf) — reduces impact of very
                                     # frequent terms
            strip_accents="unicode",
            lowercase=True,
            token_pattern=r"(?u)\b\w+\b",
        )
        self._fitted = False

        if question_bank:
            self._fit(question_bank)

    def _fit(self, corpus: List[str]) -> None:
        """Fit the TF-IDF vocabulary on a corpus of texts."""
        # Include both questions and a set of generic interview answer phrases
        # so the vocabulary covers both sides of the conversation
        generic_answers = [
            "I have experience working with",
            "In my previous role I was responsible for",
            "I believe my strength is",
            "I worked on a project that involved",
            "The challenge I faced was",
            "I solved the problem by",
            "My approach to this is",
        ]
        self._vectorizer.fit(corpus + generic_answers)
        self._fitted = True
        print(
            f"[SAMIIS][Semantic] TF-IDF fitted: "
            f"vocab_size={len(self._vectorizer.vocabulary_)}"
        )

    def _ensure_fitted(self, question: str, answer: str) -> None:
        """Lazy fit on first call if no question bank was provided."""
        if not self._fitted:
            self._fit([question, answer])

    def score(self, question: str, answer: str) -> SemanticResult:
        """
        Compute cosine similarity between question and answer TF-IDF vectors.

        TF-IDF cosine similarity between a short question and a long answer
        is inherently low because they share few exact tokens.  To produce
        a meaningful relevance signal we use a symmetric scoring approach:

          1. Compute similarity(question, answer)
          2. Compute similarity(answer, question)  [asymmetric due to IDF]
          3. Take the max — this captures cases where the answer contains
             the question's key terms even if the question doesn't contain
             the answer's terms.

        Additionally, we boost the score when the answer contains key
        content words from the question (keyword overlap ratio), which
        handles paraphrase and synonym cases that TF-IDF misses.

        Parameters
        ----------
        question : The interview question that was asked.
        answer   : The candidate's transcribed answer.

        Returns
        -------
        SemanticResult with similarity score and relevance label.
        """
        q = question.strip()
        a = answer.strip()

        # Handle empty answer
        if not a:
            result = SemanticResult(
                similarity=0.0,
                relevance="LOW",
                question=q,
                answer=a,
            )
            print(f"[SAMIIS][Semantic] Empty answer → similarity=0.000  relevance=LOW")
            return result

        self._ensure_fitted(q, a)

        try:
            vecs = self._vectorizer.transform([q, a])
            # Bidirectional similarity
            sim_qa = float(cosine_similarity(vecs[0], vecs[1])[0, 0])
            sim_aq = float(cosine_similarity(vecs[1], vecs[0])[0, 0])
            tfidf_sim = max(sim_qa, sim_aq)

            # Keyword overlap boost: fraction of question content words
            # that appear in the answer (case-insensitive)
            q_words = set(w.lower() for w in q.split() if len(w) > 3)
            a_words = set(w.lower() for w in a.split())
            if q_words:
                overlap = len(q_words & a_words) / len(q_words)
            else:
                overlap = 0.0

            # Blend: 60% TF-IDF + 40% keyword overlap
            sim = 0.60 * tfidf_sim + 0.40 * overlap

        except Exception as exc:
            print(f"⚠️  SemanticEngine.score failed: {exc}")
            sim = 0.0

        sim = round(float(np.clip(sim, 0.0, 1.0)), 4)
        label = _label(sim)

        print(
            f"[SAMIIS][Semantic] similarity={sim:.4f}  relevance={label!r}  "
            f"q='{q[:50]}...'  a='{a[:50]}...'"
        )

        return SemanticResult(
            similarity=sim,
            relevance=label,
            question=q,
            answer=a,
        )

    def fit_on_questions(self, questions: List[str]) -> None:
        """Re-fit the vocabulary on a new question bank."""
        self._fit(questions)
