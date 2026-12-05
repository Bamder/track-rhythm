from __future__ import annotations

import json
import struct
from typing import Any


def decode_binary_frame(data: bytes) -> dict[str, Any] | None:
    """Decode ``[uint32 header length][JSON header][image bytes]``."""
    if len(data) < 4:
        return None
    header_length = struct.unpack("<I", data[:4])[0]
    end = 4 + header_length
    if header_length <= 0 or end > len(data):
        return None
    try:
        header = json.loads(data[4:end].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return {
        "type": "frame",
        "frame": data[end:],
        "audio_ms": header.get("audioMs", 0.0),
        "time_ms": header.get("timeMs"),
    }
