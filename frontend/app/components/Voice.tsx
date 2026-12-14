'use client';

import { useEffect, useRef, useState } from 'react';
import { FaMicrophoneLines, FaStop } from "react-icons/fa6";

const VOICE_WS_URL =
  process.env.NEXT_PUBLIC_VOICE_WS_URL ?? 'ws://localhost:3001/ws/voice';

interface VoiceChatProps {
  onNewVoiceMessage: (role: "user" | "assistant", text: string) => void;
  threadId?: string;
}

export default function VoiceChat({ onNewVoiceMessage, threadId = "1" }: VoiceChatProps) {
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const wsRef = useRef<WebSocket | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const nodeRef = useRef<AudioWorkletNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const onMessageRef = useRef(onNewVoiceMessage);
  useEffect(() => {
    onMessageRef.current = onNewVoiceMessage;
  }, [onNewVoiceMessage]);

    const connectWebSocket = (): Promise<WebSocket> => {
        return new Promise((resolve, reject) => {
            const ws = new WebSocket(
            `${VOICE_WS_URL}?thread_id=${encodeURIComponent(threadId)}`
            );
            ws.binaryType = "blob";

            const timeout = setTimeout(() => {
            ws.close();
            reject(new Error("Voice websocket connection timed out"));
            }, 10000);

            ws.onopen = () => {
            clearTimeout(timeout);
            resolve(ws);
            };

            ws.onerror = () => {
            clearTimeout(timeout);
            reject(new Error("Voice websocket connection failed!"));
            };

            ws.onclose = () => {
            clearTimeout(timeout);
            };
        });
    };

    const releaseAudio = () => {
        if (nodeRef.current) {
        nodeRef.current.port.onmessage = null;   
        nodeRef.current.disconnect();
        nodeRef.current = null;
        }
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        ctxRef.current?.close();
        ctxRef.current = null;
    };

    const startRecording = async () => {
        const existing = wsRef.current;
        if (
            existing &&
            (existing.readyState === WebSocket.CONNECTING ||
            existing.readyState === WebSocket.OPEN)
        ) {
            return;
        }

        let ws: WebSocket;
        try {
            ws = await connectWebSocket();
        } catch (error) {
            console.error(error);
            return;
        }
        wsRef.current = ws;

        ws.onmessage = (event) => {
            if (typeof event.data === "string") {
            try {
                const response = JSON.parse(event.data);

                if (response.type === "transcription") {
                onMessageRef.current("user", response.text);
                } else if (response.type === "agent_response") {
                onMessageRef.current("assistant", response.text);
                } else if (response.type === "error") {
                console.error("Voice error:", response.message);
                }
            } catch (error) {
                console.error("WebSocket JSON parsing error:", error);
            }
            } else if (event.data instanceof Blob) {
            const audioUrl = URL.createObjectURL(event.data);
            const audio = new Audio(audioUrl);

            const cleanup = () => URL.revokeObjectURL(audioUrl);
            audio.onended = cleanup;
            audio.onerror = cleanup;

            audio.play().catch((error) => {
                console.error("Unable to play TTS audio:", error);
                cleanup();
            });
            }
        };

        ws.onclose = () => {
            releaseAudio();
            setIsRecording(false);
        };

        ws.onerror = () => {
            console.error("Voice websocket error");
        };

        try {
            const stream = await navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
            });
            streamRef.current = stream;

            const ctx = new AudioContext({ sampleRate: 16000 });
            await ctx.audioWorklet.addModule("/pcm_processor.js");
            const src = ctx.createMediaStreamSource(stream);
            const node = new AudioWorkletNode(ctx, "pcm-processor");

            node.port.onmessage = (e) => {
            if (ws.readyState === WebSocket.OPEN) ws.send(e.data);
            };
            src.connect(node);

            ctxRef.current = ctx;
            nodeRef.current = node;

            ws.send(JSON.stringify({ action: "START_RECORDING" }));
            setIsRecording(true);
        } catch (error) {
            console.error("Failed to start recording:", error);
            releaseAudio();
            if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ action: "STOP_RECORDING" }));
            }
            ws.close();
            wsRef.current = null;
        }
    };

    const stopRecording = () => {
        releaseAudio();
        wsRef.current?.send(JSON.stringify({ action: "STOP_RECORDING" }));                
        setIsRecording(false);
    };

  return (
    <button
      onClick={isRecording ? stopRecording : startRecording}
      className="flex h-10 w-10 items-center justify-center rounded-full hover:bg-gray-200 dark:hover:bg-[#404040] transition hover:cursor-pointer"
    >
      {isRecording ? (
        <div className="flex items-center justify-center w-8 h-8 rounded-full border border-black dark:border-white">
          <FaStop className="text-black dark:text-white text-xs" />
        </div>
      ) : (
        <FaMicrophoneLines className="text-black dark:text-white" />
      )}
    </button>
  );
}