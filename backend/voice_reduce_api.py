import os
import asyncio
import json
import websockets
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from elevenlabs import VoiceSettings
from elevenlabs.client import ElevenLabs
import anyio

from service.agent import stream_agent


router = APIRouter()


@lru_cache(maxsize=1)
def get_elevenlabs() -> ElevenLabs:
    return ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])

def text_to_speech(text: str) -> bytes:
    response = get_elevenlabs().text_to_speech.convert(
        voice_id="Na15FlRRkMEDtEW4nVVP",
        text=text,
        model_id="eleven_flash_v2_5",
        output_format="mp3_22050_32",
        voice_settings=VoiceSettings(
            stability=0.3, 
            similarity_boost=1.0, 
            style=0.0, 
            use_speaker_boost=True, 
            speed=1.2
        )
    )

    audio_bytes = b"".join(chunk for chunk in response if chunk)
    return audio_bytes

STT_WS_URL = "ws://127.0.0.1:8000/ws/audio"

@router.websocket("/ws/voice")
async def voice_ws(ws: WebSocket, thread_id: Optional[str]="1"): 
    await ws.accept()
    try:
        async with websockets.connect(STT_WS_URL) as stt_ws:

            async def process_final(text: str):
                if not text.strip(): return

                await ws.send_json({"type": "transcription", "text": text})

                # Agent response
                agent_reply = ""
                async for chunk in stream_agent(text, thread_id):
                    agent_reply += chunk

                if not agent_reply: agent_reply = "No response from the AI."

                # TTS
                audio_bytes = await anyio.to_thread.run_sync(
                    text_to_speech,
                    agent_reply
                )

                await ws.send_json({
                    "type": "agent_response",
                    "text": agent_reply,
                    "has_audio": len(audio_bytes) > 0
                })

                if audio_bytes:
                    await ws.send_bytes(audio_bytes)

            async def receive_stt():
                while True:
                    response = await stt_ws.recv()

                    if isinstance(response, bytes):
                        response = response.decode("utf-8")

                    result = json.loads(response)
                    msg_type = result.get("type")
                    text = result.get("text", "")
                    if msg_type == "final":
                        await process_final(text)
                    elif msg_type == "done":
                        await ws.send_json({
                            "type": "stt_done"
                        })
            receiver_task = asyncio.create_task(receive_stt())
            try:
                while True:
                    message = await ws.receive()
                    if message["type"] == "websocket.disconnect": break

                    if message.get("bytes") is not None:
                        await stt_ws.send(message["bytes"])
                        continue

                    if not message.get("text"): continue

                    try:
                        command = json.loads(message["text"])
                    except json.JSONDecodeError: continue

                    action = command.get("action")
                    if action == "START_RECORDING":
                        await stt_ws.send("START")

                    elif action == "STOP_RECORDING":
                        await stt_ws.send("STOP")
            finally:
                receiver_task.cancel()
                await asyncio.gather(
                    receiver_task,
                    return_exceptions=True
                )
    except WebSocketDisconnect:
        print("Front-end disconnected")

    except Exception as e:
        print(f"Voice websocket error: {e}")

        try:
            await ws.send_json({
                "type": "error",
                "message": str(e)
            })
        except Exception:
            pass