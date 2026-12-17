"""Band.ai (https://app.band.ai) REST integration for ScholarOS.

Supports both Agent API keys (/api/v1/agent/...) and Human/User API keys
(/api/v1/me/...) using the X-API-Key header so ScholarOS can collaborate with
other AI agents and teammates inside Band chat rooms.
"""

from __future__ import annotations

from typing import Any

import httpx

from memory_engine import _get_config, _is_configured

DEFAULT_BAND_URL = "https://app.band.ai"


class BandAIClient:
    """Lightweight REST client for Band.ai rooms, messages, and identity."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_chat_id: str | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else _get_config("BAND_API_KEY")).strip()
        self.base_url = (
            (base_url if base_url is not None else _get_config("BAND_BASE_URL", DEFAULT_BAND_URL))
            .strip()
            .rstrip("/")
            or DEFAULT_BAND_URL
        )
        self.default_chat_id = (
            default_chat_id if default_chat_id is not None else _get_config("BAND_CHAT_ID")
        ).strip()
        self.scope: str | None = None  # "agent" or "me"
        self.identity: dict[str, Any] | None = None

    @property
    def is_configured(self) -> bool:
        return _is_configured(self.api_key) and self.api_key != "your_band_api_key_here"

    def _headers(self) -> dict[str, str]:
        return {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _extract_list(self, payload: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return [x for x in payload if isinstance(x, dict)]
        if isinstance(payload, dict):
            for k in keys:
                val = payload.get(k)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
            data = payload.get("data")
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
            if isinstance(data, dict):
                for k in keys:
                    val = data.get(k)
                    if isinstance(val, list):
                        return [x for x in val if isinstance(x, dict)]
        return []

    def check_connection(self) -> dict[str, Any]:
        """Verify BAND_API_KEY and detect whether it is an Agent or Human key."""
        if not self.is_configured:
            return {
                "ok": False,
                "scope": None,
                "error": "BAND_API_KEY not configured in .env or session.",
            }

        try:
            with httpx.Client(base_url=self.base_url, headers=self._headers(), timeout=8.0) as client:
                # 1. Try Agent API identity
                agent_resp = client.get("/api/v1/agent/me")
                if agent_resp.status_code == 200:
                    data = agent_resp.json()
                    self.scope = "agent"
                    self.identity = data if isinstance(data, dict) else {"raw": data}
                    return {"ok": True, "scope": "agent", "identity": self.identity}

                # 2. Fallback to Human API (/api/v1/me/chats)
                me_resp = client.get("/api/v1/me/chats")
                if me_resp.status_code == 200:
                    self.scope = "me"
                    self.identity = {"type": "Human User API Key"}
                    return {"ok": True, "scope": "me", "identity": self.identity}

                return {
                    "ok": False,
                    "scope": None,
                    "error": f"Band.ai auth failed (agent HTTP {agent_resp.status_code}, me HTTP {me_resp.status_code}).",
                }
        except Exception as exc:
            return {"ok": False, "scope": None, "error": f"Connection error: {exc}"}

    def list_chats(self) -> dict[str, Any]:
        """List accessible Band.ai chat rooms for the configured key."""
        if not self.is_configured:
            return {"ok": False, "chats": [], "error": "BAND_API_KEY not configured."}

        if not self.scope:
            conn = self.check_connection()
            if not conn.get("ok"):
                return {"ok": False, "chats": [], "error": conn.get("error")}

        endpoint = "/api/v1/agent/chats" if self.scope == "agent" else "/api/v1/me/chats"
        try:
            with httpx.Client(base_url=self.base_url, headers=self._headers(), timeout=8.0) as client:
                resp = client.get(endpoint)
                if resp.status_code >= 400:
                    return {
                        "ok": False,
                        "chats": [],
                        "error": f"Failed to list rooms (HTTP {resp.status_code}): {resp.text[:200]}",
                    }
                chats = self._extract_list(resp.json(), ("chats", "items", "rooms", "results"))
                return {"ok": True, "chats": chats, "scope": self.scope}
        except Exception as exc:
            return {"ok": False, "chats": [], "error": f"Error listing chats: {exc}"}

    def get_messages(self, chat_id: str, limit: int = 20) -> dict[str, Any]:
        """Fetch recent messages from a Band.ai chat room."""
        cid = (chat_id or self.default_chat_id).strip()
        if not self.is_configured:
            return {"ok": False, "messages": [], "error": "BAND_API_KEY not configured."}
        if not cid:
            return {"ok": False, "messages": [], "error": "Chat Room ID is required."}

        if not self.scope:
            conn = self.check_connection()
            if not conn.get("ok"):
                return {"ok": False, "messages": [], "error": conn.get("error")}

        # Try matching scope first, then fallback if endpoint differs
        endpoints = (
            [f"/api/v1/agent/chats/{cid}/messages", f"/api/v1/me/chats/{cid}/messages"]
            if self.scope == "agent"
            else [f"/api/v1/me/chats/{cid}/messages", f"/api/v1/agent/chats/{cid}/messages"]
        )
        last_err = ""
        try:
            with httpx.Client(base_url=self.base_url, headers=self._headers(), timeout=8.0) as client:
                for ep in endpoints:
                    resp = client.get(ep, params={"limit": limit})
                    if resp.status_code == 200:
                        msgs = self._extract_list(resp.json(), ("messages", "items", "results"))
                        return {"ok": True, "messages": msgs}
                    last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            return {"ok": False, "messages": [], "error": last_err}
        except Exception as exc:
            return {"ok": False, "messages": [], "error": f"Error fetching messages: {exc}"}

    def send_message(self, chat_id: str, text: str) -> dict[str, Any]:
        """Post a message into a Band.ai chat room."""
        cid = (chat_id or self.default_chat_id).strip()
        content = (text or "").strip()
        if not self.is_configured:
            return {"ok": False, "error": "BAND_API_KEY not configured."}
        if not cid:
            return {"ok": False, "error": "Chat Room ID is required."}
        if not content:
            return {"ok": False, "error": "Message text cannot be empty."}

        if not self.scope:
            conn = self.check_connection()
            if not conn.get("ok"):
                return {"ok": False, "error": conn.get("error")}

        ep = (
            f"/api/v1/agent/chats/{cid}/messages"
            if self.scope == "agent"
            else f"/api/v1/me/chats/{cid}/messages"
        )
        try:
            with httpx.Client(base_url=self.base_url, headers=self._headers(), timeout=8.0) as client:
                resp = client.post(ep, json={"text": content})
                if resp.status_code in (200, 201, 202):
                    return {"ok": True, "data": resp.json() if resp.content else {}}
                return {
                    "ok": False,
                    "error": f"Send failed (HTTP {resp.status_code}): {resp.text[:200]}",
                }
        except Exception as exc:
            return {"ok": False, "error": f"Error sending message: {exc}"}
