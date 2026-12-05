import re
import json
from typing import Optional

def _extract_json_from_text(text: str) -> Optional[dict | list]:
    """Extract a JSON object or array from LLM text response."""
    for pattern in [r"```json\s*([\s\S]*?)\s*```", r"```\s*([\s\S]*?)\s*```"]:
        match = re.search(pattern, text)
        if match:
            try:
                return json.loads(match.group(1))
            except (json.JSONDecodeError, ValueError):
                continue
    for pattern in [r"(\{[\s\S]*\})", r"(\[[\s\S]*\])"]:
        match = re.search(pattern, text)
        if match:
            try:
                return json.loads(match.group(1))
            except (json.JSONDecodeError, ValueError):
                continue
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
