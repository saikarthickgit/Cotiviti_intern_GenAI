import json
import re

import ollama
from pydantic import BaseModel

# Local models served by `ollama serve` - no API key, no cost.
TEXT_MODEL = "qwen2.5:14b-instruct"
VISION_MODEL = "qwen2.5vl:32b"

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(raw: str) -> str:
    """Vision models are less reliable at pure-JSON output; pull out the
    first {...} block if the response has surrounding prose."""
    match = _JSON_BLOCK.search(raw)
    return match.group(0) if match else raw


def chat_structured(
    *,
    system: str,
    user_text: str,
    schema: type[BaseModel],
    images: list[str] | None = None,
):
    """Send a chat message to a local Ollama model and parse the reply into
    `schema`. Uses the vision model when images are attached, otherwise the
    faster text-only model."""
    model = VISION_MODEL if images else TEXT_MODEL

    messages = [{"role": "system", "content": system}]
    user_message: dict = {"role": "user", "content": user_text}
    if images:
        user_message["images"] = images
    messages.append(user_message)

    response = ollama.chat(
        model=model,
        messages=messages,
        format=schema.model_json_schema(),
        options={"temperature": 0},
    )
    raw = response["message"]["content"]
    return schema.model_validate_json(_extract_json(raw))
