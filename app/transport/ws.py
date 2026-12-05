from __future__ import annotations

import asyncio
import contextlib
import json
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.game.domain.chart import ChartError
from app.game.session import GameSession
from app.transport.binary_frame import decode_binary_frame
from app.transport.message_pump import MessagePump

router = APIRouter()


@router.websocket("/ws/game")
async def game_socket(websocket: WebSocket) -> None:
    await websocket.accept()

    mode = websocket.query_params.get("mode", "keyboard")
    from app.game.input.registry import available_modes, create_input_source

    try:
        source = create_input_source(mode)
    except ValueError:
        await websocket.send_json({
            "type": "error",
            "message": f"Unknown mode: {mode}; available: {', '.join(available_modes())}",
        })
        await websocket.close(code=1008)
        return

    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gesture-session")
    loop = asyncio.get_running_loop()
    try:
        prepare = getattr(source, "prepare", None)
        if prepare is not None:
            await loop.run_in_executor(executor, prepare)

        try:
            session = GameSession.from_request(websocket.query_params.get("chart"), source)
        except ChartError as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
            await websocket.close(code=1008)
            return

        try:
            await websocket.send_json(session.init_payload())
        except WebSocketDisconnect:
            return

        pump = MessagePump()

        async def process_messages() -> None:
            try:
                while True:
                    message = await pump.get()
                    if message is None:
                        return

                    payload = await loop.run_in_executor(
                        executor, session.handle_message, message
                    )
                    if payload is not None:
                        await websocket.send_json(payload)
            except WebSocketDisconnect:
                return
            except Exception as exc:
                print(f"[ws] message worker stopped: {exc!r}", flush=True)
                with contextlib.suppress(Exception):
                    await websocket.close(code=1011)

        worker = asyncio.create_task(process_messages())

        try:
            while True:
                incoming = await websocket.receive()
                if incoming["type"] == "websocket.disconnect":
                    return

                if incoming.get("text") is not None:
                    message = json.loads(incoming["text"])
                elif incoming.get("bytes") is not None:
                    message = decode_binary_frame(incoming["bytes"])
                    if message is None:
                        continue
                else:
                    continue

                pump.put(message)
        except WebSocketDisconnect:
            return
        finally:
            pump.close()
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
