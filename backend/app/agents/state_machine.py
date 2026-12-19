"""Explicit finite state machine for the ranking workflow.

States and the allowed-transition table are declared up front; any other
transition raises. The critic may send the run back to RETRIEVE once.
"""
from __future__ import annotations

from enum import Enum


class S(str, Enum):
    PLAN = "PLAN"
    EXTRACT_JD = "EXTRACT_JD"
    RETRIEVE = "RETRIEVE"
    RERANK = "RERANK"
    SCORE = "SCORE"
    CRITIC_CHECK = "CRITIC_CHECK"
    COMPLIANCE_CHECK = "COMPLIANCE_CHECK"
    EXPLAIN = "EXPLAIN"
    AWAIT_HUMAN = "AWAIT_HUMAN"
    DONE = "DONE"
    FAILED = "FAILED"


TRANSITIONS: dict[S, set[S]] = {
    S.PLAN: {S.EXTRACT_JD, S.FAILED},
    S.EXTRACT_JD: {S.RETRIEVE, S.FAILED},
    S.RETRIEVE: {S.RERANK, S.FAILED},
    S.RERANK: {S.SCORE, S.FAILED},
    S.SCORE: {S.CRITIC_CHECK, S.FAILED},
    S.CRITIC_CHECK: {S.COMPLIANCE_CHECK, S.RETRIEVE, S.FAILED},
    S.COMPLIANCE_CHECK: {S.EXPLAIN, S.FAILED},
    S.EXPLAIN: {S.AWAIT_HUMAN, S.FAILED},
    S.AWAIT_HUMAN: {S.DONE, S.FAILED},
    S.DONE: set(),
    S.FAILED: set(),
}

ORDER = [S.PLAN, S.EXTRACT_JD, S.RETRIEVE, S.RERANK, S.SCORE, S.CRITIC_CHECK, S.COMPLIANCE_CHECK, S.EXPLAIN,
         S.AWAIT_HUMAN, S.DONE]
TERMINAL = {S.DONE, S.FAILED}
MAX_CRITIC_LOOPS = 1


class InvalidTransition(Exception):
    pass


class StateMachine:
    def __init__(self, state: S | str = S.PLAN, history: list[str] | None = None, critic_loops: int = 0):
        self.state = S(state)
        self.history: list[str] = list(history or [self.state.value])
        self.critic_loops = critic_loops

    def can(self, to: S) -> bool:
        if to == S.RETRIEVE and self.state == S.CRITIC_CHECK and self.critic_loops >= MAX_CRITIC_LOOPS:
            return False
        return to in TRANSITIONS[self.state]

    def transition(self, to: S | str) -> S:
        to = S(to)
        if not self.can(to):
            raise InvalidTransition(f"{self.state.value} -> {to.value} is not allowed")
        if self.state == S.CRITIC_CHECK and to == S.RETRIEVE:
            self.critic_loops += 1
        self.state = to
        self.history.append(to.value)
        return to

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL

    @staticmethod
    def table() -> dict[str, list[str]]:
        return {k.value: sorted(v.value for v in vs) for k, vs in TRANSITIONS.items()}
