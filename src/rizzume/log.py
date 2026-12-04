"""Logging setup with PII masking (CLAUDE.md rule 7, FD-5).

Named `log.py` so it is not mistaken for the standard library's `logging`.
"""

import logging
import re
import sys

from langsmith import Client, run_trees
from langsmith.anonymizer import create_anonymizer
from langsmith.utils import tracing_is_enabled

_HANDLER_NAME = "rizzume"

# CNICs are masked before phone numbers so a CNIC is never half-masked as a phone number.
_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?<!\d)\d{5}-?\d{7}-?\d(?!\d)"), "<cnic>"),
    (re.compile(r"(?<!\d)(?:\+92|92|0)[\s-]?3\d{2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)"), "<phone>"),
)


def mask_pii(text: str) -> str:
    """Replace emails, Pakistani phone numbers and CNICs in `text` with placeholders."""
    for pattern, placeholder in _PATTERNS:
        text = pattern.sub(placeholder, text)
    return text


class PIIMaskingFilter(logging.Filter):
    """Mask PII in a record's final message, its arguments, traceback and stack info."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_pii(record.getMessage())
        record.args = ()
        if record.exc_info:
            # The formatter reuses `exc_text` when it is set, so the masked text is printed.
            record.exc_text = mask_pii(logging.Formatter().formatException(record.exc_info))
        if record.stack_info:
            record.stack_info = mask_pii(record.stack_info)
        return True


def setup_logging(level: str = "INFO") -> None:
    """Send log records from every logger to stderr, with PII masked.

    The filter sits on the handler, not on a logger, so records propagating up from child
    loggers (`rizzume.*`, `langchain`, ...) are masked too. Safe to call more than once.
    """
    root = logging.getLogger()
    for handler in [h for h in root.handlers if h.get_name() == _HANDLER_NAME]:
        root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.set_name(_HANDLER_NAME)
    handler.addFilter(PIIMaskingFilter())
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(level)


# Masks every string inside a JSON-like payload (dicts, lists) with `mask_pii`.
mask_payload = create_anonymizer(mask_pii)


def masking_client() -> Client:
    """A LangSmith client that masks PII in everything it sends; sets it as the global one.

    LangChain's tracer and `evaluate()` both use the global client, so emails, phone numbers
    and CNICs are replaced before anything leaves the machine.
    """
    client = Client(anonymizer=mask_payload)
    run_trees.configure(client=client)
    return client


def configure_tracing() -> None:
    """When LangSmith tracing is on, send every trace through `masking_client()`.

    With tracing off it does nothing (no client, no network).
    """
    if tracing_is_enabled():
        masking_client()
