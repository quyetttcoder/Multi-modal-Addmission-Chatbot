import uvicorn
import numpy as np
import sherpa_onnx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from vnasr.itn import spoken_to_digits

M = "models/streaming/fp32"
rec = sherpa_onnx.OnlineRecognizer.from_transducer(
    encoder=f"{M}/encoder.onnx",
    decoder=f"{M}/decoder.onnx",
    joiner=f"{M}/joiner.onnx",
    tokens="models/tokens.txt",
    num_threads=2,
    decoding_method="modified_beam_search",
    max_active_paths=4,
    enable_endpoint_detection=True,
    rule1_min_trailing_silence=2.4,
    rule2_min_trailing_silence=0.8,
    rule3_min_utterance_length=20,
)

app = FastAPI()
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:3000"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

def drain(s):
    while rec.is_ready(s):
        rec.decode_stream(s)

@app.websocket("/ws/audio")
async def audio_ws(ws: WebSocket):
    await ws.accept()
    s = None
    last = ""
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break

            if msg.get("bytes") is not None:
                if s is None:
                    continue
                pcm = np.frombuffer(msg["bytes"], dtype=np.int16).astype(np.float32) / 32768.0
                s.accept_waveform(16000, pcm)
                drain(s)
                text = rec.get_result(s)
                if rec.is_endpoint(s):
                    if text.strip():
                        await ws.send_json({"type": "final",
                                            "text": spoken_to_digits(text.lower())})
                    rec.reset(s)
                    last = ""
                elif text != last:
                    last = text
                    await ws.send_json({"type": "partial", "text": text})

            elif msg.get("text") == "START":
                s = rec.create_stream()
                last = ""

            elif msg.get("text") == "STOP":
                if s is not None:
                    s.accept_waveform(16000, np.zeros(8000, dtype=np.float32))
                    s.input_finished()
                    drain(s)
                    text = rec.get_result(s)
                    if text.strip():
                        await ws.send_json({"type": "final",
                                            "text": spoken_to_digits(text.lower())})
                    s = None
                await ws.send_json({"type": "done"})
    except WebSocketDisconnect:
        pass

# uvicorn stt_server:app --host 127.0.0.1 --port 8000
# if __name__ == "__main__":
#     uvicorn.run(
#         app,
#         host="127.0.0.1",
#         port=8000,
#         reload=True
#     )