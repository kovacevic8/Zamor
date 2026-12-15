"""AI load estimator: the second model call (ADR 0003). The parser call is untouched.

`prompt` builds the request from the rulebook and the loaded knowledge base, `client` is the
provider boundary (real, fake and stub), `service` draws the samples and hands them to the pure
checks and merge in `app.load_engine.ai_profile`. Nothing here writes to the database.
"""
