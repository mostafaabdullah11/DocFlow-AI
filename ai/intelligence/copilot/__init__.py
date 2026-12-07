"""Copilot language understanding (``nlu``) and answer templates (``answers``) - AI-02-J / AI-02-R.

No database access, no LLM, no generated queries: ``nlu.parse`` maps a
question to one of a fixed catalogue of intents plus typed slots; the
backend (M3) runs the whitelisted, parameterised query for that intent and
passes its result to ``answers.render``.
"""
