"""
Provenance Chain System
─────────────────────────
Records complete computation history from input to output.
Every value is traceable to: source → validator → transformer → result.
No black-box outputs in the Crop Intelligence system.
"""

from dataclasses import dataclass, field
from typing import Any, List, Optional
from datetime import datetime


@dataclass(frozen=True)
class ProvenanceStep:
    """Single step in a computation chain"""
    label: str  # 'input', 'formula', 'model', 'lookup', 'correction', 'result'
    value: str  # Human-readable description
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def __str__(self) -> str:
        return f"[{self.label.upper()}] {self.value}"


@dataclass(frozen=True)
class ProvenanceChain:
    """Complete trace from input to final output"""
    steps: List[ProvenanceStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)

    def render_human(self) -> str:
        """Generate human-readable trace: [INPUT] → [RULE] → [OUTPUT]"""
        if not self.steps:
            return "[NO_PROVENANCE]"
        return " → ".join(str(step) for step in self.steps)

    def render_json(self) -> dict:
        """Structured JSON representation"""
        return {
            "steps": [
                {
                    "label": s.label,
                    "value": s.value,
                    "timestamp": s.timestamp.isoformat()
                }
                for s in self.steps
            ],
            "created_at": self.created_at.isoformat(),
            "step_count": len(self.steps)
        }

    def add_step(self, label: str, value: str) -> "ProvenanceChain":
        """Return new chain with added step"""
        return ProvenanceChain(steps=[*self.steps, ProvenanceStep(label, value)])

    def summary(self) -> str:
        """First + last steps (for UI display)"""
        if len(self.steps) < 2:
            return self.render_human()
        first = str(self.steps[0])
        last = str(self.steps[-1])
        middle = f"... ({len(self.steps)-2} steps)"
        return f"{first} {middle} {last}"


# Pre-built chains for common patterns
class ProvenancePatterns:
    """Common provenance templates to avoid repetition"""

    @staticmethod
    def simple(value: Any) -> ProvenanceChain:
        """Single-step: just the value"""
        return ProvenanceChain(steps=[ProvenanceStep("result", str(value))])

    @staticmethod
    def formula(label: str, formula: str, input_vals: dict, result: Any) -> ProvenanceChain:
        """Formula-based computation"""
        input_str = ", ".join(f"{k}={v}" for k, v in input_vals.items())
        return ProvenanceChain(steps=[
            ProvenanceStep("input", input_str),
            ProvenanceStep("formula", formula),
            ProvenanceStep("result", f"{result}")
        ])

    @staticmethod
    def lookup(key: str, database: str, result: Any) -> ProvenanceChain:
        """Database lookup"""
        return ProvenanceChain(steps=[
            ProvenanceStep("lookup", f"key={key} from {database}"),
            ProvenanceStep("result", str(result))
        ])

    @staticmethod
    def multi_step(*steps: tuple) -> ProvenanceChain:
        """Build chain from multiple (label, value) tuples"""
        return ProvenanceChain(steps=[
            ProvenanceStep(label, value) for label, value in steps
        ])
