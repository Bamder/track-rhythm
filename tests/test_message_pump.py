import asyncio

from app.transport.message_pump import MessagePump


def test_message_pump_keeps_only_latest_frame():
    async def scenario():
        pump = MessagePump()
        for index in range(100):
            pump.put({"type": "frame", "index": index})
        pump.put({"type": "sync", "audioMs": 1})
        pump.put({"type": "frame", "index": 100})

        first = await pump.get()
        second = await pump.get()
        pump.close()
        third = await pump.get()
        return first, second, third

    first, second, third = asyncio.run(scenario())

    assert first == {"type": "sync", "audioMs": 1}
    assert second == {"type": "frame", "index": 100}
    assert third is None
