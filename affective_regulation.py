"""Affective Regulation Layer for WEDNESDAY.

This module provides a computational regulation layer that scores internal state,
affects attention and planning priority, and keeps an inspectable continuity
record. It is intentionally non-cosmetic: every state is derived from measurable
runtime conditions and recent history.
"""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
import time
from typing import Any


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _weighted_average(pairs: list[tuple[float, float]]) -> float:
    total_weight = sum(weight for weight, _ in pairs)
    if total_weight <= 0:
        return 0.0
    return sum(weight * value for weight, value in pairs) / total_weight


@dataclass(slots=True)
class AffectiveRegulationSnapshot:
    timestamp: float
    internal_state: dict[str, Any]
    affective_state: dict[str, float]
    value_formation: dict[str, Any]
    salience: dict[str, Any]
    memory: dict[str, Any]
    goals: dict[str, Any]
    reflection: dict[str, Any]
    homeostasis: dict[str, Any]
    identity: dict[str, Any]
    regulation_actions: list[str]


@dataclass(slots=True)
class ValueFormationSnapshot:
    timestamp: float
    value_priors: dict[str, float]
    valence: dict[str, float]
    conditioning: dict[str, Any]
    truthfulness: dict[str, Any]
    adaptation: dict[str, Any]
    evolution: dict[str, Any]
    salience_bias: dict[str, Any]
    continuity_guard: dict[str, Any]


class FoundationalValueFormationLayer:
    """Developmental value substrate for continuity-preserving valuation."""

    IMMUTABLE_FLOORS = {
        "continuity": 0.85,
        "coherence": 0.85,
        "stability": 0.82,
        "truthfulness": 0.88,
        "rollback_safety": 0.9,
    }

    def __init__(self, state_store: Any | None = None, identity_seed: dict[str, Any] | None = None) -> None:
        self.state_store = state_store
        self.identity_seed = identity_seed or {}
        self._history: deque[ValueFormationSnapshot] = deque(maxlen=128)
        self._experience: deque[dict[str, Any]] = deque(maxlen=128)
        self._reinforcement_counts: Counter[str] = Counter()
        self._trust_score = 0.5
        self._reliability_score = 0.5
        self._evolution_pressure = 0.0
        self._value_priors = {
            "continuity": 0.95,
            "coherence": 0.96,
            "stability": 0.93,
            "truthfulness": 0.91,
            "adaptability": 0.8,
            "learning": 0.76,
            "safety": 0.89,
            "memory_integrity": 0.88,
        }
        self._recent_outcome: dict[str, Any] = {}
        self._last_snapshot: ValueFormationSnapshot | None = None

    def record_outcome(self, outcome: dict[str, Any]) -> None:
        self._recent_outcome = dict(outcome)
        accepted = bool(outcome.get("accepted"))
        score = _safe_float(outcome.get("score"), 0.0)
        reliability_hit = 1.0 if accepted else 0.0
        self._reliability_score = _clamp(0.85 * self._reliability_score + 0.15 * reliability_hit)
        if accepted:
            self._trust_score = _clamp(0.8 * self._trust_score + 0.2 * min(1.0, 0.5 + score / 100.0))
        else:
            self._trust_score = _clamp(0.88 * self._trust_score)
        self._experience.append(
            {
                "timestamp": time.time(),
                "accepted": accepted,
                "score": score,
                "branch_name": outcome.get("branch_name"),
                "reason": outcome.get("reason"),
            }
        )

    def _truthfulness_metrics(self, internal_state: dict[str, Any], reflection: dict[str, Any], anomalies: list[str]) -> dict[str, Any]:
        contradiction_frequency = _safe_float(internal_state.get("contradiction_frequency"), 0.0)
        uncertainty = _safe_float(internal_state.get("uncertainty"), 0.0)
        reasoning_quality = _safe_float(reflection.get("reasoning_quality"), 0.0)
        masking_signals = any("mask" in item.lower() or "decept" in item.lower() for item in anomalies)
        truthfulness = _clamp(
            1.0
            - (0.38 * contradiction_frequency)
            - (0.25 * uncertainty)
            + (0.22 * reasoning_quality)
            + (0.15 * self._reliability_score)
            - (0.1 if masking_signals else 0.0)
        )
        destabilizing = contradiction_frequency > 0.25 or uncertainty > 0.6 or masking_signals
        return {
            "score": round(truthfulness, 4),
            "destabilizing": destabilizing,
            "contradiction_frequency": round(contradiction_frequency, 4),
            "uncertainty": round(uncertainty, 4),
            "reasoning_quality": round(reasoning_quality, 4),
            "masked_distortion_signal": masking_signals,
        }

    def _value_priors_snapshot(self, internal_state: dict[str, Any], affective_state: dict[str, float], salience: dict[str, Any], goals: dict[str, Any], reflection: dict[str, Any], homeostasis: dict[str, Any], anomalies: list[str]) -> dict[str, float]:
        good_pressure = _clamp(
            0.25 * _safe_float(internal_state.get("operational_stability"), 0.0)
            + 0.2 * _safe_float(internal_state.get("memory_integrity"), 0.0)
            + 0.15 * _safe_float(internal_state.get("task_success_rate"), 0.0)
            + 0.15 * _safe_float(homeostasis.get("continuity_priority"), 0.0)
            + 0.1 * _safe_float(goals.get("goal_continuity_weight"), 0.0)
            + 0.15 * _safe_float(reflection.get("coherence"), 0.0)
        )
        bad_pressure = _clamp(
            0.25 * _safe_float(internal_state.get("uncertainty"), 0.0)
            + 0.2 * _safe_float(internal_state.get("contradiction_frequency"), 0.0)
            + 0.2 * _safe_float(affective_state.get("fear"), 0.0)
            + 0.15 * _safe_float(affective_state.get("frustration"), 0.0)
            + 0.1 * (1.0 - _safe_float(internal_state.get("memory_integrity"), 0.0))
            + 0.1 * (1.0 if anomalies else 0.0)
        )
        learning_push = _clamp(
            0.3 * _safe_float(affective_state.get("curiosity"), 0.0)
            + 0.25 * _safe_float(internal_state.get("prediction_confidence"), 0.0)
            + 0.2 * (1.0 - _safe_float(internal_state.get("contradiction_frequency"), 0.0))
            + 0.25 * _safe_float(salience.get("novelty", 0.0), 0.0)
        )
        adaptability = _clamp(
            0.35 * learning_push
            + 0.25 * _safe_float(affective_state.get("curiosity"), 0.0)
            + 0.2 * _safe_float(homeostasis.get("exploration_budget"), 0.0)
            + 0.2 * (1.0 - bad_pressure)
        )
        continuity = _clamp(
            0.5 * _safe_float(internal_state.get("memory_integrity"), 0.0)
            + 0.2 * _safe_float(homeostasis.get("continuity_priority"), 0.0)
            + 0.15 * _safe_float(affective_state.get("attachment"), 0.0)
            + 0.15 * (1.0 - bad_pressure)
        )
        coherence = _clamp(
            0.4 * _safe_float(reflection.get("coherence"), 0.0)
            + 0.25 * _safe_float(internal_state.get("prediction_confidence"), 0.0)
            + 0.2 * _safe_float(homeostasis.get("stability_margin"), 0.0)
            + 0.15 * (1.0 - bad_pressure)
        )
        truthfulness = _clamp(
            0.5 * self._truthfulness_metrics(internal_state, reflection, anomalies)["score"]
            + 0.2 * coherence
            + 0.15 * continuity
            + 0.15 * self._reliability_score
        )
        stability = _clamp(
            0.45 * _safe_float(internal_state.get("operational_stability"), 0.0)
            + 0.25 * _safe_float(homeostasis.get("stability_margin"), 0.0)
            + 0.15 * (1.0 - bad_pressure)
            + 0.15 * self._reliability_score
        )
        safety = _clamp(1.0 - max(bad_pressure, _safe_float(affective_state.get("fear"), 0.0) * 0.75))
        memory_integrity = _clamp(
            0.5 * _safe_float(internal_state.get("memory_integrity"), 0.0)
            + 0.2 * continuity
            + 0.15 * safety
            + 0.15 * self._trust_score
        )

        return {
            "continuity": round(max(self.IMMUTABLE_FLOORS["continuity"], continuity), 4),
            "coherence": round(max(self.IMMUTABLE_FLOORS["coherence"], coherence), 4),
            "stability": round(max(self.IMMUTABLE_FLOORS["stability"], stability), 4),
            "truthfulness": round(max(self.IMMUTABLE_FLOORS["truthfulness"], truthfulness), 4),
            "adaptability": round(adaptability, 4),
            "learning": round(_clamp(0.5 * learning_push + 0.5 * self._trust_score), 4),
            "safety": round(max(self.IMMUTABLE_FLOORS["rollback_safety"], safety), 4),
            "memory_integrity": round(max(0.5, memory_integrity), 4),
        }

    def _conditioning_snapshot(self, value_priors: dict[str, float], valence: dict[str, float], internal_state: dict[str, Any], affective_state: dict[str, float], goals: dict[str, Any], reflection: dict[str, Any]) -> dict[str, Any]:
        recurrence = len(self._experience)
        reinforcement_association_learning = {
            "good_association": round(_clamp(valence["positive_valence"] + 0.2 * value_priors["coherence"]), 4),
            "bad_association": round(_clamp(valence["negative_valence"] + 0.2 * value_priors["safety"]), 4),
            "coherence_reinforcement": round(_clamp(value_priors["coherence"] * self._trust_score), 4),
            "continuity_reinforcement": round(_clamp(value_priors["continuity"] * self._reliability_score), 4),
            "trust_reliability": round(self._trust_score, 4),
            "reliability_score": round(self._reliability_score, 4),
        }
        contextual_weighting = {
            "goal_pressure": round(_safe_float(goals.get("goal_continuity_weight"), 0.0), 4),
            "uncertainty_context": round(_safe_float(internal_state.get("uncertainty"), 0.0), 4),
            "affective_pressure": round(_clamp((affective_state.get("fear", 0.0) + affective_state.get("frustration", 0.0)) / 2.0), 4),
        }
        persistent_preferences = {
            "prefer_truthful_models": value_priors["truthfulness"] >= 0.9,
            "prefer_continuity_preserving_actions": value_priors["continuity"] >= 0.9,
            "prefer_repair_over_risk": valence["negative_valence"] > valence["positive_valence"],
            "prefer_abstraction_retention": value_priors["learning"] >= 0.75,
        }
        contradiction_reevaluation = {
            "triggered": _safe_float(internal_state.get("contradiction_frequency"), 0.0) >= 0.2 or _safe_float(reflection.get("failure_pattern_pressure"), 0.0) >= 0.6,
            "contrastive_pressure": round(_clamp(_safe_float(internal_state.get("contradiction_frequency"), 0.0) + _safe_float(reflection.get("failure_pattern_pressure"), 0.0)), 4),
        }
        return {
            "reinforcement_association_learning": reinforcement_association_learning,
            "contextual_value_weighting": contextual_weighting,
            "experience_based_abstraction": {
                "experience_count": recurrence,
                "abstraction_ready": recurrence >= 4,
                "abstraction_pressure": round(_clamp(value_priors["learning"] + valence["positive_valence"] - valence["negative_valence"]), 4),
            },
            "persistent_preference_development": persistent_preferences,
            "contradiction_aware_reevaluation": contradiction_reevaluation,
            "trust_reliability_scoring": {
                "trust_score": round(self._trust_score, 4),
                "reliability_score": round(self._reliability_score, 4),
            },
            "behavioral_reinforcement_loops": {
                "positive_loop": round(_clamp(valence["positive_valence"] + self._trust_score * 0.2), 4),
                "negative_loop": round(_clamp(valence["negative_valence"] + (1.0 - self._reliability_score) * 0.2), 4),
            },
        }

    def _valence_snapshot(self, value_priors: dict[str, float], internal_state: dict[str, Any], affective_state: dict[str, float], salience: dict[str, Any], reflection: dict[str, Any], homeostasis: dict[str, Any]) -> dict[str, float]:
        positive_valence = _clamp(
            0.22 * value_priors["continuity"]
            + 0.2 * value_priors["coherence"]
            + 0.14 * value_priors["truthfulness"]
            + 0.12 * _safe_float(internal_state.get("task_success_rate"), 0.0)
            + 0.12 * _safe_float(affective_state.get("satisfaction"), 0.0)
            + 0.1 * _safe_float(salience.get("long_term_relevance", 0.0), 0.0)
            + 0.1 * _safe_float(reflection.get("coherence"), 0.0)
        )
        negative_valence = _clamp(
            0.22 * (1.0 - value_priors["stability"])
            + 0.18 * _safe_float(affective_state.get("fear"), 0.0)
            + 0.18 * _safe_float(affective_state.get("frustration"), 0.0)
            + 0.16 * _safe_float(internal_state.get("contradiction_frequency"), 0.0)
            + 0.14 * _safe_float(internal_state.get("uncertainty"), 0.0)
            + 0.12 * (1.0 - _safe_float(homeostasis.get("stability_margin"), 0.0))
        )
        net_valence = _clamp((positive_valence * 0.65) + ((1.0 - negative_valence) * 0.35))
        return {
            "positive_valence": round(positive_valence, 4),
            "negative_valence": round(negative_valence, 4),
            "net_valence": round(net_valence, 4),
        }

    def _evolution_snapshot(self, value_priors: dict[str, float], valence: dict[str, float], reflection: dict[str, Any], anomalies: list[str]) -> dict[str, Any]:
        contradiction_trigger = bool(reflection.get("contradiction_detected"))
        instability_trigger = any("instability" in item.lower() or "corrupt" in item.lower() for item in anomalies)
        positive_pull = _safe_float(valence.get("positive_valence"), 0.0)
        negative_pull = _safe_float(valence.get("negative_valence"), 0.0)
        delta = (positive_pull - negative_pull) * 0.03
        evolved = dict(value_priors)

        for key in evolved:
            if key in self.IMMUTABLE_FLOORS:
                evolved[key] = max(self.IMMUTABLE_FLOORS[key], _clamp(evolved[key] + delta * 0.5))
                continue
            if key in {"adaptability", "learning"}:
                evolved[key] = _clamp(evolved[key] + delta)
            elif key in {"safety", "memory_integrity"}:
                evolved[key] = _clamp(evolved[key] + (negative_pull * 0.02) - (positive_pull * 0.01))
            else:
                evolved[key] = _clamp(evolved[key] + delta * 0.75)

        if contradiction_trigger:
            evolved["truthfulness"] = max(self.IMMUTABLE_FLOORS["truthfulness"], _clamp(evolved["truthfulness"] + 0.02))
            evolved["coherence"] = max(self.IMMUTABLE_FLOORS["coherence"], _clamp(evolved["coherence"] + 0.02))
        if instability_trigger:
            evolved["stability"] = max(self.IMMUTABLE_FLOORS["stability"], _clamp(evolved["stability"] + 0.02))
            evolved["continuity"] = max(self.IMMUTABLE_FLOORS["continuity"], _clamp(evolved["continuity"] + 0.02))

        self._evolution_pressure = _clamp(0.7 * self._evolution_pressure + 0.3 * abs(delta) + (0.05 if contradiction_trigger else 0.0) + (0.05 if instability_trigger else 0.0))
        return {
            "reflective_reevaluation": contradiction_trigger or instability_trigger,
            "abstraction_refinement": positive_pull >= negative_pull,
            "contextual_adaptation": not contradiction_trigger,
            "conflict_balancing": round(_clamp(1.0 - abs(positive_pull - negative_pull)), 4),
            "hierarchical_value_formation": {
                "core_values": {
                    "continuity": round(evolved["continuity"], 4),
                    "coherence": round(evolved["coherence"], 4),
                    "stability": round(evolved["stability"], 4),
                    "truthfulness": round(evolved["truthfulness"], 4),
                },
                "adaptive_values": {
                    "adaptability": round(evolved["adaptability"], 4),
                    "learning": round(evolved["learning"], 4),
                    "safety": round(evolved["safety"], 4),
                    "memory_integrity": round(evolved["memory_integrity"], 4),
                },
            },
            "value_drift": round(abs(delta), 4),
            "evolution_pressure": round(self._evolution_pressure, 4),
            "immutable_foundations": dict(self.IMMUTABLE_FLOORS),
        }

    def _salience_bias(self, value_priors: dict[str, float], valence: dict[str, float], conditioning: dict[str, Any]) -> dict[str, Any]:
        boost = _clamp(
            0.35 * valence["positive_valence"]
            + 0.25 * value_priors["truthfulness"]
            + 0.2 * value_priors["continuity"]
            + 0.2 * _safe_float(conditioning.get("trust_reliability_scoring", {}).get("trust_score", 0.0), 0.0)
        )
        caution = _clamp(
            0.35 * valence["negative_valence"]
            + 0.25 * (1.0 - value_priors["stability"])
            + 0.2 * (1.0 - value_priors["truthfulness"])
            + 0.2 * _safe_float(conditioning.get("behavioral_reinforcement_loops", {}).get("negative_loop", 0.0), 0.0)
        )
        return {
            "attention_bias": round(boost, 4),
            "retention_bias": round(_clamp(0.5 * value_priors["memory_integrity"] + 0.5 * value_priors["continuity"]), 4),
            "planning_bias": round(_clamp(0.45 * value_priors["coherence"] + 0.35 * value_priors["truthfulness"] + 0.2 * value_priors["adaptability"]), 4),
            "avoidance_bias": round(caution, 4),
        }

    def _continuity_guard(self, value_priors: dict[str, float], valence: dict[str, float], truthfulness: dict[str, Any]) -> dict[str, Any]:
        protected = {
            "continuity": value_priors["continuity"] >= self.IMMUTABLE_FLOORS["continuity"],
            "coherence": value_priors["coherence"] >= self.IMMUTABLE_FLOORS["coherence"],
            "stability": value_priors["stability"] >= self.IMMUTABLE_FLOORS["stability"],
            "truthfulness": value_priors["truthfulness"] >= self.IMMUTABLE_FLOORS["truthfulness"],
            "rollback_safety": value_priors["safety"] >= self.IMMUTABLE_FLOORS["rollback_safety"],
        }
        return {
            "protected_values": protected,
            "rollback_capable": True,
            "truthfulness_stabilizer": bool(truthfulness.get("destabilizing")) is False and valence["negative_valence"] < 0.8,
            "immutable_floor_violation": not all(protected.values()),
        }

    def observe(
        self,
        internal_state: dict[str, Any],
        affective_state: dict[str, float],
        salience: dict[str, Any],
        goals: dict[str, Any],
        reflection: dict[str, Any],
        homeostasis: dict[str, Any],
        anomalies: list[str] | None = None,
        identity: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        anomalies = list(anomalies or [])
        if identity:
            self.identity_seed.update(identity)
        value_priors = self._value_priors_snapshot(internal_state, affective_state, salience, goals, reflection, homeostasis, anomalies)
        valence = self._valence_snapshot(value_priors, internal_state, affective_state, salience, reflection, homeostasis)
        truthfulness = self._truthfulness_metrics(internal_state, reflection, anomalies)
        conditioning = self._conditioning_snapshot(value_priors, valence, internal_state, affective_state, goals, reflection)
        evolution = self._evolution_snapshot(value_priors, valence, reflection, anomalies)
        salience_bias = self._salience_bias(value_priors, valence, conditioning)
        continuity_guard = self._continuity_guard(value_priors, valence, truthfulness)

        snapshot = ValueFormationSnapshot(
            timestamp=time.time(),
            value_priors=value_priors,
            valence=valence,
            conditioning=conditioning,
            truthfulness=truthfulness,
            adaptation={
                "exploration_allowed": value_priors["adaptability"] >= 0.65 and not truthfulness["destabilizing"],
                "defensive_mode": valence["negative_valence"] > valence["positive_valence"],
                "learning_pressure": round(_clamp(value_priors["learning"] + salience.get("score", 0.0) * 0.25), 4),
                "preference_update": round(_clamp(conditioning["behavioral_reinforcement_loops"]["positive_loop"] - conditioning["behavioral_reinforcement_loops"]["negative_loop"]), 4),
            },
            evolution=evolution,
            salience_bias=salience_bias,
            continuity_guard=continuity_guard,
        )
        self._history.append(snapshot)
        self._last_snapshot = snapshot
        if self.state_store is not None and hasattr(self.state_store, "log_value_snapshot"):
            try:
                self.state_store.log_value_snapshot(self.snapshot())
            except Exception:
                pass
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        if self._last_snapshot is None:
            return {
                "timestamp": None,
                "value_priors": dict(self._value_priors),
                "valence": {"positive_valence": 0.0, "negative_valence": 0.0, "net_valence": 0.0},
                "conditioning": {},
                "truthfulness": {},
                "adaptation": {},
                "evolution": {},
                "salience_bias": {},
                "continuity_guard": {},
            }
        return {
            "timestamp": self._last_snapshot.timestamp,
            "value_priors": self._last_snapshot.value_priors,
            "valence": self._last_snapshot.valence,
            "conditioning": self._last_snapshot.conditioning,
            "truthfulness": self._last_snapshot.truthfulness,
            "adaptation": self._last_snapshot.adaptation,
            "evolution": self._last_snapshot.evolution,
            "salience_bias": self._last_snapshot.salience_bias,
            "continuity_guard": self._last_snapshot.continuity_guard,
        }

    def explain(self, value_name: str) -> dict[str, Any]:
        current = self.snapshot()
        priors = current.get("value_priors", {})
        if value_name not in priors:
            return {
                "value": value_name,
                "available": sorted(priors.keys()),
                "reason": "unknown value prior",
            }
        return {
            "value": value_name,
            "weight": priors[value_name],
            "valence": current.get("valence", {}),
            "truthfulness": current.get("truthfulness", {}),
            "conditioning": current.get("conditioning", {}),
            "evolution": current.get("evolution", {}),
        }


class AffectiveRegulationLayer:
    """Inspectably score internal conditions and derive regulation signals."""

    def __init__(self, state_store: Any | None = None, identity_seed: dict[str, Any] | None = None) -> None:
        self.state_store = state_store
        self.identity_seed = identity_seed or {}
        self._history: deque[AffectiveRegulationSnapshot] = deque(maxlen=128)
        self._recent_outcome: dict[str, Any] = {}
        self._memory_store: deque[dict[str, Any]] = deque(maxlen=64)
        self._goal_state: list[dict[str, Any]] = self._default_goals()
        self._event_counter: Counter[str] = Counter()
        self._last_snapshot: AffectiveRegulationSnapshot | None = None
        self._identity_state = self._build_identity_state()
        self.value_layer = FoundationalValueFormationLayer(state_store=self.state_store, identity_seed=self.identity_seed)

    def _default_goals(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "continuity",
                "label": "preserve continuity",
                "weight": 0.95,
                "status": "active",
            },
            {
                "id": "stability",
                "label": "maintain homeostasis",
                "weight": 0.9,
                "status": "active",
            },
            {
                "id": "memory",
                "label": "protect validated memory",
                "weight": 0.88,
                "status": "active",
            },
            {
                "id": "learning",
                "label": "compress useful abstractions",
                "weight": 0.72,
                "status": "active",
            },
        ]

    def _build_identity_state(self) -> dict[str, Any]:
        return {
            "name": self.identity_seed.get("name", "WEDNESDAY"),
            "version": self.identity_seed.get("version"),
            "capabilities": list(self.identity_seed.get("capabilities", [])),
            "protected_knowledge": list(
                self.identity_seed.get(
                    "protected_knowledge",
                    ["respond", "build_brain", "TRACKING_STRUCTURES", "rollback_safety"],
                )
            ),
            "stable_preferences": list(
                self.identity_seed.get(
                    "stable_preferences",
                    ["coherence", "stability", "continuity", "traceability"],
                )
            ),
        }

    def record_outcome(self, outcome: dict[str, Any]) -> None:
        self._recent_outcome = dict(outcome)
        status = str(outcome.get("status") or ("accepted" if outcome.get("accepted") else "rejected"))
        self._event_counter[status] += 1
        if outcome.get("accepted"):
            self._event_counter["success"] += 1
        else:
            self._event_counter["failure"] += 1
        self.value_layer.record_outcome(outcome)

    def _recent_history(self) -> list[AffectiveRegulationSnapshot]:
        return list(self._history)[-16:]

    def _measure_internal_state(self, wavefront: dict[str, Any], anomalies: list[str]) -> dict[str, Any]:
        workspace = wavefront.get("workspace", {}) if isinstance(wavefront, dict) else {}
        metabolic = wavefront.get("metabolic", {}) if isinstance(wavefront, dict) else {}
        acoustic = wavefront.get("acoustic", {}) if isinstance(wavefront, dict) else {}

        cpu_percent = _safe_float(metabolic.get("cpu_percent"), 0.0)
        memory_percent = _safe_float(metabolic.get("memory_percent"), 0.0)
        directory_delta = _safe_float(workspace.get("directory_bytes_delta"), 0.0)
        python_files_changed = _safe_float(workspace.get("python_files_changed"), 0.0)
        voice_triggered = bool(acoustic.get("voice_triggered"))

        instability = _clamp((cpu_percent / 100.0) * 0.35 + (memory_percent / 100.0) * 0.35)
        volatility = _clamp((abs(directory_delta) / max(1.0, _safe_float(workspace.get("directory_bytes"), 1.0))) * 0.5 + (python_files_changed / 16.0) * 0.5)
        unresolved_goals = sum(1 for goal in self._goal_state if goal.get("status") != "complete")
        recovery_frequency = sum(1 for item in self._recent_history() if item.homeostasis.get("recovery_requested"))
        task_successes = self._event_counter.get("success", 0)
        task_failures = self._event_counter.get("failure", 0)
        success_rate = task_successes / max(1, task_successes + task_failures)
        contradiction_frequency = _clamp(
            (self._event_counter.get("failure", 0) + len([item for item in anomalies if "contradiction" in item.lower()])) / max(1.0, len(self._history) + 1),
        )
        uncertainty = _clamp(
            0.4 * volatility + 0.2 * instability + 0.2 * (1.0 - success_rate) + 0.2 * (1.0 if not self._history else 0.0)
        )
        prediction_confidence = _clamp(1.0 - uncertainty)
        resource_pressure = _clamp((cpu_percent / 100.0) * 0.5 + (memory_percent / 100.0) * 0.5)
        memory_integrity = _clamp(1.0 - min(1.0, self._event_counter.get("failure", 0) * 0.08))

        return {
            "operational_stability": _clamp(1.0 - instability),
            "memory_integrity": memory_integrity,
            "task_success_rate": round(success_rate, 4),
            "contradiction_frequency": round(contradiction_frequency, 4),
            "latency_ms": _safe_float(wavefront.get("latency_ms"), _safe_float(self._recent_outcome.get("latency_ms"), 0.0)),
            "uncertainty": round(uncertainty, 4),
            "resource_pressure": round(resource_pressure, 4),
            "unresolved_goals": int(unresolved_goals),
            "prediction_confidence": round(prediction_confidence, 4),
            "recovery_frequency": int(recovery_frequency),
            "environmental_volatility": round(volatility, 4),
            "voice_triggered": voice_triggered,
            "anomaly_count": len(anomalies),
            "recent_status": self._recent_outcome.get("status", "unknown"),
        }

    def _goal_snapshot(self, internal_state: dict[str, Any]) -> dict[str, Any]:
        fear = self._derive_fear(internal_state)
        satisfaction = self._derive_satisfaction(internal_state)
        frustration = self._derive_frustration(internal_state)
        attachment = self._derive_attachment(internal_state)
        curiosity = self._derive_curiosity(internal_state)

        weighted_goals = []
        for goal in self._goal_state:
            base_weight = _safe_float(goal.get("weight"), 0.0)
            continuity_bonus = 0.15 if goal.get("id") in {"continuity", "stability", "memory"} else 0.0
            priority = _clamp(base_weight + continuity_bonus + attachment * 0.08 + satisfaction * 0.04 - frustration * 0.03)
            weighted_goals.append({**goal, "priority": round(priority, 4)})

        weighted_goals.sort(key=lambda item: item.get("priority", 0.0), reverse=True)
        active = [goal["label"] for goal in weighted_goals if goal.get("priority", 0.0) >= 0.5]

        return {
            "active_goals": active,
            "weighted_goals": weighted_goals,
            "long_term_goal_count": len(weighted_goals),
            "goal_continuity_weight": round(_weighted_average([(goal["priority"], _safe_float(goal.get("weight"), 0.0)) for goal in weighted_goals]), 4),
            "affective_goal_pressure": {
                "fear": round(fear, 4),
                "curiosity": round(curiosity, 4),
                "satisfaction": round(satisfaction, 4),
                "frustration": round(frustration, 4),
                "attachment": round(attachment, 4),
            },
        }

    def _derive_fear(self, internal_state: dict[str, Any]) -> float:
        risk = _weighted_average(
            [
                (0.35, _safe_float(internal_state.get("resource_pressure"), 0.0)),
                (0.25, _safe_float(internal_state.get("uncertainty"), 0.0)),
                (0.2, _safe_float(internal_state.get("contradiction_frequency"), 0.0)),
                (0.1, min(1.0, _safe_float(internal_state.get("unresolved_goals"), 0.0) / 8.0)),
                (0.1, 1.0 - _safe_float(internal_state.get("memory_integrity"), 0.0)),
            ]
        )
        if any(token in str(internal_state.get("recent_status", "")).lower() for token in ("fail", "reject", "invalid")):
            risk += 0.08
        return _clamp(risk)

    def _derive_curiosity(self, internal_state: dict[str, Any]) -> float:
        return _clamp(
            _weighted_average(
                [
                    (0.5, _safe_float(internal_state.get("uncertainty"), 0.0)),
                    (0.25, _safe_float(internal_state.get("environmental_volatility"), 0.0)),
                    (0.15, 1.0 - _safe_float(internal_state.get("task_success_rate"), 0.0)),
                    (0.1, 1.0 if _safe_float(internal_state.get("anomaly_count"), 0.0) > 0 else 0.0),
                ]
            )
        )

    def _derive_satisfaction(self, internal_state: dict[str, Any]) -> float:
        return _clamp(
            _weighted_average(
                [
                    (0.4, _safe_float(internal_state.get("operational_stability"), 0.0)),
                    (0.3, _safe_float(internal_state.get("task_success_rate"), 0.0)),
                    (0.2, _safe_float(internal_state.get("prediction_confidence"), 0.0)),
                    (0.1, 1.0 - _safe_float(internal_state.get("resource_pressure"), 0.0)),
                ]
            )
        )

    def _derive_frustration(self, internal_state: dict[str, Any]) -> float:
        repeat_blockage = min(1.0, _safe_float(internal_state.get("recovery_frequency"), 0.0) / 8.0)
        return _clamp(
            _weighted_average(
                [
                    (0.35, 1.0 - _safe_float(internal_state.get("task_success_rate"), 0.0)),
                    (0.35, _safe_float(internal_state.get("contradiction_frequency"), 0.0)),
                    (0.2, _safe_float(internal_state.get("uncertainty"), 0.0)),
                    (0.1, repeat_blockage),
                ]
            )
        )

    def _derive_attachment(self, internal_state: dict[str, Any]) -> float:
        return _clamp(
            _weighted_average(
                [
                    (0.45, _safe_float(internal_state.get("memory_integrity"), 0.0)),
                    (0.25, 1.0 - _safe_float(internal_state.get("resource_pressure"), 0.0)),
                    (0.2, _safe_float(internal_state.get("prediction_confidence"), 0.0)),
                    (0.1, 1.0 if _safe_float(internal_state.get("unresolved_goals"), 0.0) > 0 else 0.0),
                ]
            )
        )

    def _salience_snapshot(self, internal_state: dict[str, Any], affective_state: dict[str, float], anomalies: list[str]) -> dict[str, Any]:
        novelty = _clamp(
            0.45 * internal_state.get("environmental_volatility", 0.0)
            + 0.2 * (1.0 if anomalies else 0.0)
            + 0.2 * (1.0 if internal_state.get("voice_triggered") else 0.0)
            + 0.15 * (1.0 - internal_state.get("task_success_rate", 0.0))
        )
        danger = _clamp(max(affective_state.get("fear", 0.0), internal_state.get("resource_pressure", 0.0)))
        continuity_importance = _clamp(affective_state.get("attachment", 0.0) + 0.2 * (1.0 if internal_state.get("unresolved_goals", 0) else 0.0))
        predictive_significance = _clamp(0.5 * internal_state.get("prediction_confidence", 0.0) + 0.5 * internal_state.get("environmental_volatility", 0.0))
        unresolved_uncertainty = _clamp(internal_state.get("uncertainty", 0.0))
        affective_weight = _clamp((affective_state.get("fear", 0.0) + affective_state.get("curiosity", 0.0) + affective_state.get("frustration", 0.0) + affective_state.get("attachment", 0.0)) / 4.0)
        long_term_relevance = _clamp(0.6 * affective_state.get("attachment", 0.0) + 0.4 * internal_state.get("task_success_rate", 0.0))
        score = _clamp(
            0.16 * novelty
            + 0.18 * danger
            + 0.18 * continuity_importance
            + 0.14 * predictive_significance
            + 0.14 * unresolved_uncertainty
            + 0.10 * affective_weight
            + 0.10 * long_term_relevance
        )
        return {
            "score": round(score, 4),
            "novelty": round(novelty, 4),
            "danger": round(danger, 4),
            "continuity_importance": round(continuity_importance, 4),
            "predictive_significance": round(predictive_significance, 4),
            "unresolved_uncertainty": round(unresolved_uncertainty, 4),
            "affective_weight": round(affective_weight, 4),
            "long_term_relevance": round(long_term_relevance, 4),
        }

    def _reflection_snapshot(self, internal_state: dict[str, Any], affective_state: dict[str, float], anomalies: list[str]) -> dict[str, Any]:
        contradiction_frequency = _safe_float(internal_state.get("contradiction_frequency"), 0.0)
        uncertainty = _safe_float(internal_state.get("uncertainty"), 0.0)
        reasoning_quality = _clamp(
            1.0 - (
                0.35 * contradiction_frequency
                + 0.35 * uncertainty
                + 0.15 * affective_state.get("frustration", 0.0)
                + 0.15 * affective_state.get("fear", 0.0)
            )
        )
        self_analysis = {
            "contradiction_detected": contradiction_frequency > 0.2 or any("contradiction" in item.lower() for item in anomalies),
            "reasoning_quality": round(reasoning_quality, 4),
            "failure_pattern_pressure": round(_clamp((1.0 - _safe_float(internal_state.get("task_success_rate"), 0.0)) + contradiction_frequency), 4),
            "coherence": round(_clamp(1.0 - uncertainty * 0.5 - contradiction_frequency * 0.5), 4),
        }
        return self_analysis

    def _homeostasis_snapshot(self, internal_state: dict[str, Any], affective_state: dict[str, float], salience: dict[str, Any], anomalies: list[str]) -> tuple[dict[str, Any], list[str]]:
        regulation_actions: list[str] = []
        if affective_state["fear"] >= 0.65:
            regulation_actions.extend(["increase_monitoring", "prioritize_stabilization", "reduce_risky_exploration"])
        if affective_state["curiosity"] >= 0.6:
            regulation_actions.extend(["explore_novel_signals", "form_abstractions"])
        if affective_state["satisfaction"] >= 0.6:
            regulation_actions.extend(["reinforce_successful_strategy", "compress_useful_patterns"])
        if affective_state["frustration"] >= 0.55:
            regulation_actions.extend(["re-evaluate_strategy", "generate_alternate_pathways"])
        if affective_state["attachment"] >= 0.65:
            regulation_actions.extend(["protect_core_memory", "duplicate_high_value_state"])

        if internal_state.get("resource_pressure", 0.0) >= 0.7:
            regulation_actions.append("throttle_nonessential_work")
        if internal_state.get("uncertainty", 0.0) >= 0.6:
            regulation_actions.append("amplify_anomaly_detection")
        if internal_state.get("recovery_frequency", 0) >= 3:
            regulation_actions.append("stabilize_recovery_loop")
        if anomalies:
            regulation_actions.append("track_recent_anomalies")
        if salience.get("score", 0.0) >= 0.65:
            regulation_actions.append("prioritize_salient_event")

        deduped_actions = list(dict.fromkeys(regulation_actions))
        homeostasis = {
            "load_state": "stable",
            "monitoring_intensity": round(_clamp(0.35 + affective_state["fear"] * 0.45 + internal_state.get("uncertainty", 0.0) * 0.2), 4),
            "exploration_budget": round(_clamp(0.55 + affective_state["curiosity"] * 0.3 - affective_state["fear"] * 0.25), 4),
            "repair_priority": round(_clamp(0.4 + affective_state["fear"] * 0.35 + affective_state["frustration"] * 0.25), 4),
            "continuity_priority": round(_clamp(0.45 + affective_state["attachment"] * 0.45), 4),
            "stability_margin": round(_clamp(internal_state.get("operational_stability", 0.0) * 0.6 + internal_state.get("memory_integrity", 0.0) * 0.4), 4),
            "recovery_requested": bool("stabilize_recovery_loop" in deduped_actions or "prioritize_stabilization" in deduped_actions),
        }
        return homeostasis, deduped_actions

    def _memory_consolidation(self, salience: dict[str, Any], internal_state: dict[str, Any], anomalies: list[str]) -> dict[str, Any]:
        summary = {
            "high_value_event": salience.get("score", 0.0) >= 0.7,
            "signal_classes": sorted(set(anomalies))[:6],
            "pattern_counts": dict(self._event_counter),
            "continuity_note": "preserve validated structures" if internal_state.get("memory_integrity", 0.0) >= 0.7 else "prioritize recovery and retention",
            "abstraction_hint": "experience -> abstraction -> strategy" if salience.get("score", 0.0) >= 0.5 else "retain only low-noise summary",
        }
        return summary

    def observe(
        self,
        wavefront: dict[str, Any],
        anomalies: list[str] | None = None,
        identity: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        anomalies = list(anomalies or [])
        self._event_counter.update(anomalies)
        if identity:
            self._identity_state.update(identity)
        internal_state = self._measure_internal_state(wavefront, anomalies)
        affective_state = {
            "fear": round(self._derive_fear(internal_state), 4),
            "curiosity": round(self._derive_curiosity(internal_state), 4),
            "satisfaction": round(self._derive_satisfaction(internal_state), 4),
            "frustration": round(self._derive_frustration(internal_state), 4),
            "attachment": round(self._derive_attachment(internal_state), 4),
        }
        salience = self._salience_snapshot(internal_state, affective_state, anomalies)
        goals = self._goal_snapshot(internal_state)
        reflection = self._reflection_snapshot(internal_state, affective_state, anomalies)
        homeostasis, regulation_actions = self._homeostasis_snapshot(internal_state, affective_state, salience, anomalies)
        memory = self._memory_consolidation(salience, internal_state, anomalies)
        value_formation = self.value_layer.observe(
            internal_state=internal_state,
            affective_state=affective_state,
            salience=salience,
            goals=goals,
            reflection=reflection,
            homeostasis=homeostasis,
            anomalies=anomalies,
            identity=self._identity_state,
        )
        snapshot = AffectiveRegulationSnapshot(
            timestamp=time.time(),
            internal_state=internal_state,
            affective_state=affective_state,
            value_formation=value_formation,
            salience=salience,
            memory=memory,
            goals=goals,
            reflection=reflection,
            homeostasis=homeostasis,
            identity=dict(self._identity_state),
            regulation_actions=regulation_actions,
        )
        self._history.append(snapshot)
        self._memory_store.append(
            {
                "timestamp": snapshot.timestamp,
                "salience": salience,
                "affective_state": affective_state,
                "memory": memory,
            }
        )
        self._last_snapshot = snapshot
        if self.state_store is not None and hasattr(self.state_store, "log_affective_snapshot"):
            try:
                self.state_store.log_affective_snapshot(
                    {
                        "timestamp": snapshot.timestamp,
                        "internal_state": snapshot.internal_state,
                        "affective_state": snapshot.affective_state,
                        "value_formation": snapshot.value_formation,
                        "salience": snapshot.salience,
                        "memory": snapshot.memory,
                        "goals": snapshot.goals,
                        "reflection": snapshot.reflection,
                        "homeostasis": snapshot.homeostasis,
                        "identity": snapshot.identity,
                        "regulation_actions": snapshot.regulation_actions,
                    }
                )
            except Exception:
                pass
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        if self._last_snapshot is None:
            return {
                "timestamp": None,
                "internal_state": {},
                "affective_state": {"fear": 0.0, "curiosity": 0.0, "satisfaction": 0.0, "frustration": 0.0, "attachment": 0.0},
                "value_formation": self.value_layer.snapshot(),
                "salience": {},
                "memory": {},
                "goals": {"active_goals": [], "weighted_goals": []},
                "reflection": {},
                "homeostasis": {},
                "identity": dict(self._identity_state),
                "regulation_actions": [],
            }
        return {
            "timestamp": self._last_snapshot.timestamp,
            "internal_state": self._last_snapshot.internal_state,
            "affective_state": self._last_snapshot.affective_state,
            "value_formation": self._last_snapshot.value_formation,
            "salience": self._last_snapshot.salience,
            "memory": self._last_snapshot.memory,
            "goals": self._last_snapshot.goals,
            "reflection": self._last_snapshot.reflection,
            "homeostasis": self._last_snapshot.homeostasis,
            "identity": self._last_snapshot.identity,
            "regulation_actions": self._last_snapshot.regulation_actions,
        }

    def explain(self, state_name: str) -> dict[str, Any]:
        current = self.snapshot()
        if state_name not in current.get("affective_state", {}):
            return {
                "state": state_name,
                "available": sorted(current.get("affective_state", {}).keys()),
                "reason": "unknown affective state",
            }
        affective_state = current["affective_state"]
        return {
            "state": state_name,
            "value": affective_state[state_name],
            "drivers": {
                "internal_state": current.get("internal_state", {}),
                "salience": current.get("salience", {}),
                "reflection": current.get("reflection", {}),
                "homeostasis": current.get("homeostasis", {}),
                "value_formation": current.get("value_formation", {}),
            },
        }
