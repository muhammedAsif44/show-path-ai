# services/agent rules
- LiveKit Agents (Python). Check the current LiveKit Agents docs before using any API; versions change.
- One agent per meeting. Tools are thin; logic lives in plain modules (guide_engine.py, eyes.py, knowledge_client.py) with unit tests.
- GuideEngine is deterministic and has no LLM calls.
- Providers (stt, tts, llm, avatar, vision) are created via `providers/` factory from config only.
- Frames: only latest changed frame, downscale, blur via OCR mask before any vision call. Never persist frames.
- Speak a short filler if a tool will take > 1 s. Keep spoken replies to 1–2 sentences.
- Quote UI labels exactly as shown on screen, in any language.
- Log per-turn timings: speech_end → llm_first_token → tts_first_audio.
