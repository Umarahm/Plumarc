"""Scrub the application's log messages, in case something sensitive reaches one."""

import logging

from app.security.pii import Redaction, pattern_spans


def scrub(text: str) -> str:
    # Patterns only: logging must stay cheap and must never fail on a model.
    return Redaction(pattern_spans).redact(text)


def install() -> None:
    """Applies to every `plumarc` logger. Tracebacks are not rewritten."""
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_scrubs", False):
        return

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        if record.name.startswith("plumarc"):
            record.msg, record.args = scrub(record.getMessage()), ()
        return record

    factory._scrubs = True
    logging.setLogRecordFactory(factory)
