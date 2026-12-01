"""Investigation agent (WS2): explicit state machine over read-only tools. See orchestrator.py."""

from .orchestrator import Agent, AgentDecision, ProposedHypothesis, check_hypotheses, incident_id_for, investigate

__all__ = ["Agent", "AgentDecision", "ProposedHypothesis", "check_hypotheses", "incident_id_for", "investigate"]
