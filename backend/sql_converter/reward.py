"""
Configurable Reward & Error Taxonomy for Bounded Text-to-SQL Feedback.

Implements the reward function from Thakur et al. (April 2025), Section C (p. 13200):
    R = alpha * ExecutionAccuracy - beta * Cost

Units & scaling (documented reproduction specification):
  - execution_accuracy in {0.0, 1.0} for labelled evaluation; None in live mode
    where ground-truth answers are unavailable (semantic_correctness="unknown").
  - cost in [0.0, 1.0] combines normalized model-call consumption and prompt tokens:
        cost = 0.6 * (model_calls / max_model_calls)
             + 0.4 * min(1.0, prompt_tokens / max_prompt_tokens)
  - Default parameters: alpha=1.0, beta=0.25, reward_threshold=0.70,
    max_model_calls=4 (1 preliminary sketch + 1 generation + up to 2 repairs),
    max_prompt_tokens=6000.
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional


DEFAULT_ALPHA = 1.0
DEFAULT_BETA = 0.25
DEFAULT_REWARD_THRESHOLD = 0.70
DEFAULT_MAX_MODEL_CALLS = 4
DEFAULT_MAX_PROMPT_TOKENS = 6000


def classify_sql_error(error_message: Optional[str]) -> str:
    """
    Map parser / EXPLAIN / execution errors into explicit diagnostic categories:
      - none
      - parse_error
      - unresolved_identifier
      - execution_error
    """
    if not error_message:
        return "none"
    msg = error_message.lower()

    if any(
        tok in msg
        for tok in (
            "no such table",
            "no such column",
            "ambiguous column",
            "unknown column",
            "doesn't exist",
            "does not exist",
            "unresolved",
        )
    ):
        return "unresolved_identifier"

    if any(
        tok in msg
        for tok in (
            "syntax error",
            "parseerror",
            "incomplete input",
            "forbidden sql",
            "multiple stacked sql",
            "cannot be empty",
        )
    ):
        return "parse_error"

    return "execution_error"


@dataclass
class RewardBreakdown:
    alpha: float
    beta: float
    threshold: float
    execution_accuracy: Optional[float]
    model_calls: int
    max_model_calls: int
    prompt_tokens: int
    max_prompt_tokens: int
    normalized_cost: float
    reward: Optional[float]
    meets_threshold: Optional[bool]
    semantic_correctness: str  # "correct" | "wrong_answer" | "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alpha": self.alpha,
            "beta": self.beta,
            "threshold": self.threshold,
            "execution_accuracy": self.execution_accuracy,
            "model_calls": self.model_calls,
            "max_model_calls": self.max_model_calls,
            "prompt_tokens": self.prompt_tokens,
            "max_prompt_tokens": self.max_prompt_tokens,
            "normalized_cost": round(self.normalized_cost, 4),
            "reward": round(self.reward, 4) if self.reward is not None else None,
            "meets_threshold": self.meets_threshold,
            "semantic_correctness": self.semantic_correctness,
        }


def compute_reward(
    execution_accuracy: Optional[float],
    model_calls: int,
    prompt_tokens: int,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    threshold: float = DEFAULT_REWARD_THRESHOLD,
    max_model_calls: int = DEFAULT_MAX_MODEL_CALLS,
    max_prompt_tokens: int = DEFAULT_MAX_PROMPT_TOKENS,
) -> RewardBreakdown:
    """Compute normalized cost and reward R = alpha * EX - beta * cost."""
    call_ratio = min(1.0, float(model_calls) / float(max(1, max_model_calls)))
    token_ratio = min(1.0, float(prompt_tokens) / float(max(1, max_prompt_tokens)))
    cost = 0.6 * call_ratio + 0.4 * token_ratio

    if execution_accuracy is None:
        return RewardBreakdown(
            alpha=alpha,
            beta=beta,
            threshold=threshold,
            execution_accuracy=None,
            model_calls=model_calls,
            max_model_calls=max_model_calls,
            prompt_tokens=prompt_tokens,
            max_prompt_tokens=max_prompt_tokens,
            normalized_cost=cost,
            reward=None,
            meets_threshold=None,
            semantic_correctness="unknown",
        )

    reward_val = alpha * float(execution_accuracy) - beta * cost
    return RewardBreakdown(
        alpha=alpha,
        beta=beta,
        threshold=threshold,
        execution_accuracy=float(execution_accuracy),
        model_calls=model_calls,
        max_model_calls=max_model_calls,
        prompt_tokens=prompt_tokens,
        max_prompt_tokens=max_prompt_tokens,
        normalized_cost=cost,
        reward=reward_val,
        meets_threshold=reward_val >= threshold,
        semantic_correctness="correct" if execution_accuracy >= 1.0 else "wrong_answer",
    )
