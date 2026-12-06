"""Turning an image into text before the vault agent reads it (V-004, D48).

Vault code, not the agent, sends the image to the `vision` model once and keeps the
transcript as the document's text. The quote check then works on images exactly as on
any other file, and the image is not resent on every agent turn.
"""

import base64
import re
from collections.abc import Sequence

from langchain.messages import HumanMessage
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel

NO_TEXT = "NO TEXT"
UNREADABLE = "[unreadable]"

TRANSCRIBE_PROMPT = f"""\
Transcribe every word printed in this image, line by line, in reading order. Copy the
words exactly as printed: add, infer or correct nothing, and do not describe the image.
Write {UNREADABLE} for any part you cannot read. If the image has no text, reply with
exactly {NO_TEXT}."""

_ONLY_UNREADABLE = re.compile(rf"(?:\s|{re.escape(UNREADABLE)})*")


def transcribe(
    data: bytes,
    media_type: str,
    model: BaseChatModel,
    callbacks: Sequence[BaseCallbackHandler] = (),
) -> str | None:
    """The image's text, line by line as printed, or `None` when it has no readable text.

    Errors from the model (network, a model that refuses images) are raised to the caller.
    """
    message = HumanMessage(
        content_blocks=[
            {"type": "text", "text": TRANSCRIBE_PROMPT},
            {
                "type": "image",
                "base64": base64.b64encode(data).decode("ascii"),
                "mime_type": media_type,
            },
        ]
    )
    reply = model.invoke([message], config={"callbacks": list(callbacks)})
    text = reply.text.strip()
    if text == NO_TEXT or _ONLY_UNREADABLE.fullmatch(text):
        return None
    return text
