"""Documented (disabled-by-default) hook for a future free/local LLM fallback.

Phase 1 ships 100% rule-based classification (see classify.py) -- no
training, no LLM call, no external API dependency. This module exists
purely so that IF the rules engine's `needs_review` rate turns out to be
too high on real documents, a free local LLM (e.g. Ollama running
llama3/mistral on the same box or a small EC2/Fargate task) can be
slotted in as a *fallback* -- WITHOUT restructuring the pipeline.

Design contract for whoever wires this in later:
  - Input: raw extracted text (str) + the rule engine's ClassificationResult
    (so the LLM can be told "the rules were unsure between X and Y").
  - Output: same shape as classify.ClassificationResult, OR None to mean
    "still unsure" (keep it needs_review).
  - Must be OPT-IN via an explicit flag/env var (e.g. ENABLE_LLM_FALLBACK)
    so the default pipeline behavior never silently depends on an LLM
    being available.
  - No training/fine-tuning implied -- this is a prompted fallback only.

Nothing below is called anywhere in the pipeline by default.
"""

from __future__ import annotations

from typing import Optional

from .classify import ClassificationResult


def classify_with_llm_fallback(
    text: str, rule_result: ClassificationResult
) -> Optional[ClassificationResult]:
    """Not implemented in Phase 1.

    Future implementation sketch:
        1. Only call this if rule_result.category == NEEDS_REVIEW.
        2. Prompt a local model (Ollama) with the doc text + the allowed
           category list, ask for a category + short justification.
        3. Parse the response; if the model itself is unsure, return None
           so the document stays in needs_review rather than being
           silently misfiled.
    """
    raise NotImplementedError(
        "LLM fallback is a documented future upgrade, not implemented in "
        "Phase 1 (rule-based only, per project constraints)."
    )
