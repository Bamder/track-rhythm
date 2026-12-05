import json
import struct

from app.transport.binary_frame import decode_binary_frame


def test_binary_frame_header_and_jpeg():
    header = json.dumps({"audioMs": 1234, "timeMs": 5678}).encode("utf-8")
    payload = struct.pack("<I", len(header)) + header + b"jpeg-bytes"
    message = decode_binary_frame(payload)
    assert message is not None
    assert message["type"] == "frame"
    assert message["frame"] == b"jpeg-bytes"
    assert message["audio_ms"] == 1234
    assert message["time_ms"] == 5678


def test_binary_frame_rejects_bad_header():
    assert decode_binary_frame(b"\x00") is None
    assert decode_binary_frame(struct.pack("<I", 10) + b"short") is None
