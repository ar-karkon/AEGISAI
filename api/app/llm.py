"""Single client for Arvan AI gateway (OpenAI-compatible). Owner: WS2.

Contract for every caller (extraction, agent, incident-to-test):
    complete_json(task: str, messages: list[dict], schema: type[BaseModel]) -> BaseModel
- temperature 0, timeout settings.llm_timeout_s, settings.llm_retries retries with backoff
- if the gateway rejects response_format=json_schema: prompt + Pydantic validation + one repair call
- every call writes an AuditEvent(action="llm.call") with tokens and cost in rials
- the model name comes from settings, never from the caller's code
Implementation: docs/PLAN.md «فراخوانی مدل».
"""
