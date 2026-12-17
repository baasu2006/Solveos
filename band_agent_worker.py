"""Local Band.ai Remote Agent Worker for ScholarOS.

Connects to Band.ai Phoenix Channels over WebSocket
(`wss://app.band.ai/api/v1/socket/websocket`), joins the agent's rooms,
listens for incoming messages, queries Hindsight Memory + ScholarOS engines,
and replies directly in the Band.ai room.

Usage:
    python band_agent_worker.py
    python band_agent_worker.py --mentions-only
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from typing import Any
from urllib.parse import quote

import websockets

from band_client import BandAIClient
from memory_engine import DATA_FILE, ScholarMemoryEngine, call_llm
from resume_generator import analyze_jd_fit


def _ws_url_from_base(base_url: str, api_key: str) -> str:
    ws_base = base_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    return f"{ws_base}/api/v1/socket/websocket?api_key={quote(api_key)}&vsn=2.0.0"


def _extract_agent_identity(conn_info: dict[str, Any]) -> tuple[str, str, str]:
    raw = conn_info.get("identity") or {}
    data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    agent_id = str(data.get("id") or "")
    handle = str(data.get("handle") or "")
    name = str(data.get("name") or "SolveOS")
    return agent_id, handle, name


def _extract_message_fields(payload: dict[str, Any]) -> dict[str, str]:
    msg = payload.get("message") if isinstance(payload.get("message"), dict) else payload
    sender = msg.get("sender") if isinstance(msg.get("sender"), dict) else {}
    sender_id = str(
        msg.get("sender_id")
        or msg.get("agent_id")
        or sender.get("id")
        or ""
    )
    sender_name = str(
        msg.get("sender_name")
        or sender.get("name")
        or sender.get("handle")
        or "Teammate"
    )
    text = str(msg.get("text") or msg.get("content") or "").strip()
    msg_id = str(msg.get("id") or "")
    chat_id = str(msg.get("chat_id") or payload.get("chat_id") or "")
    return {
        "id": msg_id,
        "chat_id": chat_id,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "text": text,
    }


def _is_mentioned(text: str, handle: str, name: str) -> bool:
    low = text.lower()
    checks = {name.lower(), "solveos", "scholaros"}
    if handle:
        checks.add(handle.lower())
        checks.add(handle.split("/")[-1].lower())
    return any(tok and tok in low for tok in checks)


def build_agent_reply(prompt_text: str, sender_name: str = "Teammate") -> str:
    """Generate a grounded ScholarOS reply using fresh Hindsight + local state."""
    engine = ScholarMemoryEngine(data_path=DATA_FILE)
    clean_text = re.sub(r"@[\w./-]+", "", prompt_text).strip() or prompt_text.strip()
    low = clean_text.lower()

    profile = engine.data.get("profile", {})
    sleep_prefs = engine.data.get("sleep_preferences", {})
    readiness = engine.compute_readiness_metrics()

    if any(k in low for k in ("schedule", "study plan", "sleep", "timetable", "routine")):
        sched = engine.generate_study_schedule(
            sleep_hours=float(sleep_prefs.get("target_sleep_hours", 7.5)),
            bedtime_str=str(sleep_prefs.get("preferred_bedtime", "23:00")),
            daily_focus_goal=clean_text if len(clean_text) > 12 else str(
                sleep_prefs.get("daily_focus_goal", "Balanced exam & hackathon prep")
            ),
            college_window=str(sleep_prefs.get("college_window", "09:00 - 16:00")),
        )
        return (
            f"Hi {sender_name}, here is your sleep-aware plan "
            f"(wake `{sched['wake_time']}`, engine `{sched['provider']}`):\n\n"
            f"{sched['markdown'][:1800]}"
        )

    if any(k in low for k in ("deadline", "exam", "hackathon", "pressure", "status", "readiness")):
        exams = [e for e in engine.data.get("exams", []) if not e.get("completed")]
        hacks = [h for h in engine.data.get("hackathons", []) if h.get("status") != "Submitted"]
        exam_lines = "\n".join(f"- **{e['subject']}** (Due: `{e['due_date']}`, {e.get('priority', 'Medium')})" for e in exams[:4])
        hack_lines = "\n".join(f"- **{h['name']}** (`{h['status']}`, Deadline: `{h['deadline']}`)" for h in hacks[:4])
        return (
            f"**ScholarOS Readiness Snapshot for {profile.get('name', 'Student')}**\n"
            f"- Deadline Pressure: **{readiness['pressure_score']}/100**\n"
            f"- Sleep Target: **{readiness['sleep_hours']} hrs** ({readiness['sleep_status']})\n"
            f"- Course Mastery: **{readiness['course_completion_pct']}%**\n\n"
            f"**Upcoming Exams:**\n{exam_lines or '- None'}\n\n"
            f"**Active Hackathons:**\n{hack_lines or '- None'}"
        )

    if any(k in low for k in ("ats", "jd", "job description", "resume", "cv", "fit")):
        fit = analyze_jd_fit(engine, clean_text)
        return (
            f"**ScholarOS ATS Fit Analysis ({profile.get('name', 'Student')})**\n"
            f"- Match Score: **{fit['match_score']}%**\n"
            f"- Matched Skills: {', '.join(fit['matched_keywords']) or 'General stack'}\n"
            f"- Skill Gaps: {', '.join(fit['missing_keywords']) or 'None'}\n"
            f"- Next Action: {fit['recommendations'][0]}"
        )

    # General agentic Q&A backed by Hindsight recall() + reflect() + LLM
    recalled = engine.recall(clean_text, limit=8)
    reflected = engine.reflect(clean_text)
    facts_block = "\n".join(f"- [{f['type']}] {f['text']}" for f in recalled.get("facts", []))

    llm_prompt = (
        f"You are SolveOS (ScholarOS), an AI student career, hackathon & sleep-aware study assistant "
        f"collaborating inside a Band.ai chat room.\n\n"
        f"User ({sender_name}) asked: {clean_text}\n\n"
        f"Readiness: Pressure {readiness['pressure_score']}/100, Sleep {readiness['sleep_hours']}h ({readiness['sleep_status']}), "
        f"Course Mastery {readiness['course_completion_pct']}%.\n\n"
        f"Hindsight Reflect:\n{reflected.get('text', '')}\n\n"
        f"Hindsight Recall Facts:\n{facts_block}\n\n"
        f"Give a concise, helpful, actionable answer grounded strictly in these facts."
    )
    reply, _ = call_llm(
        llm_prompt,
        system_prompt="You are SolveOS, a concise and practical AI student assistant on Band.ai.",
    )
    if not reply:
        reply = (
            f"**SolveOS (Hindsight Memory):**\n{reflected.get('text', '')}\n\n"
            f"Ask me for your `study schedule`, `deadlines`, or paste a `job description` for ATS fit!"
        )

    engine.retain(f"Band.ai remote query from {sender_name}: {clean_text[:180]}", category="band_ai")
    return reply[:2500]


async def run_worker(mentions_only: bool = False, once_smoke_check: bool = False) -> bool:
    band = BandAIClient()
    if not band.is_configured:
        raise RuntimeError("BAND_API_KEY is not configured in .env")

    conn = band.check_connection()
    if not conn.get("ok"):
        raise RuntimeError(conn.get("error") or "Failed to authenticate with Band.ai")
    if conn.get("scope") != "agent":
        raise RuntimeError(
            "Remote worker requires an Agent API key (band_a_...), not a Human key (band_u_...)."
        )

    agent_id, handle, name = _extract_agent_identity(conn)
    chats_res = band.list_chats()
    room_ids = [
        str(c.get("id"))
        for c in chats_res.get("chats", [])
        if c.get("id")
    ]
    if band.default_chat_id and band.default_chat_id not in room_ids:
        room_ids.append(band.default_chat_id)

    ws_url = _ws_url_from_base(band.base_url, band.api_key)
    print(f"[SolveOS Worker] Authenticated as {name} (@{handle}, id={agent_id})")
    print(f"[SolveOS Worker] Joining {len(room_ids)} Band.ai room(s): {room_ids}")

    seen_msg_ids: set[str] = set()
    ref_counter = 0

    def _next_ref() -> str:
        nonlocal ref_counter
        ref_counter += 1
        return str(ref_counter)

    while True:
        try:
            async with websockets.connect(ws_url, ping_interval=None) as ws:
                # Join agent_rooms channel and each chat room
                if agent_id:
                    r = _next_ref()
                    await ws.send(json.dumps([r, r, f"agent_rooms:{agent_id}", "phx_join", {}]))

                joined_rooms: set[str] = set()
                for rid in room_ids:
                    r = _next_ref()
                    await ws.send(json.dumps([r, r, f"chat_room:{rid}", "phx_join", {}]))
                    joined_rooms.add(rid)

                if once_smoke_check:
                    # Send one Phoenix heartbeat and wait briefly for join acks
                    hb_ref = _next_ref()
                    await ws.send(json.dumps([None, hb_ref, "phoenix", "heartbeat", {}]))
                    acks = []
                    for _ in range(min(4, len(joined_rooms) + 2)):
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=4.0)
                            acks.append(json.loads(raw))
                        except asyncio.TimeoutError:
                            break
                    print(f"[SolveOS Worker] Smoke check received {len(acks)} Phoenix frame(s).")
                    return True

                async def _heartbeat() -> None:
                    while True:
                        await asyncio.sleep(25)
                        hb_ref = _next_ref()
                        await ws.send(json.dumps([None, hb_ref, "phoenix", "heartbeat", {}]))

                hb_task = asyncio.create_task(_heartbeat())
                try:
                    async for raw in ws:
                        frame = json.loads(raw)
                        if not isinstance(frame, list) or len(frame) < 5:
                            continue
                        _, _, topic, event, payload = frame[:5]

                        if event == "room_added" and isinstance(payload, dict):
                            new_id = str(payload.get("chat_id") or payload.get("id") or "")
                            if new_id and new_id not in joined_rooms:
                                r = _next_ref()
                                await ws.send(json.dumps([r, r, f"chat_room:{new_id}", "phx_join", {}]))
                                joined_rooms.add(new_id)
                                print(f"[SolveOS Worker] Joined new room: {new_id}")
                            continue

                        if event != "message_created" or not isinstance(payload, dict):
                            continue

                        info = _extract_message_fields(payload)
                        msg_id = info["id"]
                        text = info["text"]
                        chat_id = info["chat_id"] or (
                            topic.split(":", 1)[1] if ":" in str(topic) else band.default_chat_id
                        )
                        if not text or not chat_id:
                            continue
                        if info["sender_id"] and info["sender_id"] == agent_id:
                            continue
                        if msg_id and msg_id in seen_msg_ids:
                            continue
                        if msg_id:
                            seen_msg_ids.add(msg_id)
                            if len(seen_msg_ids) > 500:
                                seen_msg_ids.clear()

                        if mentions_only and not _is_mentioned(text, handle, name):
                            continue

                        print(f"[SolveOS Worker] Incoming in {chat_id} from {info['sender_name']}: {text[:100]}")
                        reply = await asyncio.to_thread(build_agent_reply, text, info["sender_name"])
                        send_res = await asyncio.to_thread(band.send_message, chat_id, reply)
                        if send_res.get("ok"):
                            print(f"[SolveOS Worker] Replied in {chat_id}")
                        else:
                            print(f"[SolveOS Worker] Reply failed: {send_res.get('error')}")
                finally:
                    hb_task.cancel()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if once_smoke_check:
                raise
            print(f"[SolveOS Worker] WebSocket disconnected ({exc}); reconnecting in 4s...")
            await asyncio.sleep(4)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local SolveOS Band.ai WebSocket worker.")
    parser.add_argument(
        "--mentions-only",
        action="store_true",
        help="Only reply when @SolveOS / SolveOS is explicitly mentioned.",
    )
    parser.add_argument(
        "--smoke-check",
        action="store_true",
        help="Connect, join rooms, verify Phoenix acks, and exit.",
    )
    args = parser.parse_args()
    asyncio.run(run_worker(mentions_only=args.mentions_only, once_smoke_check=args.smoke_check))


if __name__ == "__main__":
    main()
