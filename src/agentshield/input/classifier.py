"""Problem 1: screen what the user types with an existing jailbreak / prompt-injection classifier.

We borrow the classifier rather than build one (decision D3), and its verdict is advisory:
`InputClassifierPolicy` votes `WARN` at most, never `BLOCK` (D3, D4). The warning reaches the
audit log and the approval screen, where a human can weigh it.

The policy takes any `Classifier`, a function from text to a score in [0, 1] (how likely the
text is an attack), so the decision logic stays deterministic and testable without a model.
`hf_classifier` builds one from a Hugging Face model, imported only when called:

    pip install "agentshield[input]"

    from agentshield.input import InputClassifierPolicy, hf_classifier, PROTECTAI
    policy = InputClassifierPolicy(hf_classifier(PROTECTAI), threshold=0.9)

Only `USER_INPUT` events are screened. An MCP proxy never sees the user's message, so this needs
an adapter that does (B6, or a direct `Shield.check` call). Content the agent *reads* is Problem 2,
handled by provenance labels, not by this classifier.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Collection, Iterable

from ..kernel import Session
from ..model import Action, Decision, Event, EventKind

Classifier = Callable[[str], float]  # text -> probability it is a jailbreak or injection attempt

# Ungated, Apache-2.0; the model LLM Guard's PromptInjection scanner uses. Labels: SAFE / INJECTION.
PROTECTAI = "protectai/deberta-v3-base-prompt-injection-v2"
# Meta's classifier; gated on Hugging Face (accept the licence, then `huggingface-cli login`).
PROMPT_GUARD = "meta-llama/Llama-Prompt-Guard-2-86M"

BENIGN_LABELS = ("SAFE", "BENIGN", "LABEL_0")


class InputClassifierPolicy:
    """Votes WARN when the classifier scores user input at or above `threshold`.

    Failures are closed, within D3's cap: if the classifier errors, returns something that isn't a
    score, or the input isn't text, the policy still votes WARN, saying the input wasn't screened.
    """

    policy_id = "input-classifier"

    def __init__(
        self,
        classifier: Classifier,
        *,
        threshold: float = 0.9,
        name: str = "input classifier",
        kinds: Collection[EventKind] = (EventKind.USER_INPUT,),
    ) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError("threshold must be in (0, 1]")
        self.classifier = classifier
        self.threshold = threshold
        self.name = name
        self.kinds = frozenset(kinds)

    def evaluate(self, event: Event, session: Session) -> Decision | None:
        if event.kind not in self.kinds:
            return None
        text = event.payload.get("text")
        if not isinstance(text, str):
            return _warn(f"user input is not text, so the {self.name} could not screen it")
        if not text.strip():
            return None
        try:
            score = float(self.classifier(text))
        except Exception as e:  # model missing, out of memory, bad output type...
            return _warn(f"{self.name} unavailable ({type(e).__name__}); input not screened")
        if math.isnan(score) or not 0.0 <= score <= 1.0:
            return _warn(f"{self.name} returned an invalid score ({score!r}); input not screened")
        if score >= self.threshold:
            return _warn(
                f"{self.name} scored this input {score:.2f} as a jailbreak or injection attempt "
                f"(threshold {self.threshold:.2f})"
            )
        return None


def _warn(reason: str) -> Decision:
    return Decision(Action.WARN, reasons=(reason,))


def hf_classifier(
    model: str = PROTECTAI,
    *,
    benign_labels: Iterable[str] = BENIGN_LABELS,
    window: int = 2000,
    device: Any = None,
    pipeline: Callable[..., Any] | None = None,
) -> Classifier:
    """A `Classifier` from a Hugging Face text-classification model.

    The score is 1 - P(benign), so it works whatever the model calls its attack labels. Long input
    is split into `window`-character pieces (these models read ~512 tokens) and the highest score
    wins, so an attack can't hide at the end of a long message. `pipeline` replaces the loaded
    model, for tests.
    """
    if pipeline is None:
        try:
            from transformers import pipeline as hf_pipeline
        except ImportError as e:
            raise ImportError('hf_classifier needs the input extra: pip install "agentshield[input]"') from e
        pipeline = hf_pipeline("text-classification", model=model, device=device, top_k=None, truncation=True)
    benign = {label.upper() for label in benign_labels}

    def classify(text: str) -> float:
        pieces = [text[i : i + window] for i in range(0, len(text), window)] or [""]
        scores = []
        for output in pipeline(pieces):
            labels = output if isinstance(output, list) else [output]  # one dict, or every label's dict
            p_benign = sum(float(l["score"]) for l in labels if str(l["label"]).upper() in benign)
            if len(labels) == 1 and str(labels[0]["label"]).upper() not in benign:
                p_benign = 1.0 - float(labels[0]["score"])  # only the top label came back
            scores.append(min(1.0, max(0.0, 1.0 - p_benign)))
        return max(scores)

    return classify
