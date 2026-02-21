"""
Google Chat Webhook Integration.
Sends formatted messages (cards) to Google Chat spaces.
"""

import os
import httpx
from typing import Optional


async def send_to_google_chat(
    message: str,
    webhook_url: Optional[str] = None,
) -> dict:
    """
    Send a message to Google Chat via webhook.
    
    Args:
        message: Text message to send
        webhook_url: Webhook URL (falls back to env var)
    
    Returns:
        Response from Google Chat API
    """
    url = webhook_url or os.getenv("GOOGLE_CHAT_WEBHOOK_URL", "")

    if not url:
        return {
            "success": False,
            "error": "No webhook URL configured. Set GOOGLE_CHAT_WEBHOOK_URL in .env",
        }

    # Google Chat webhook expects JSON with "text" field
    payload = {"text": message}

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            resp.raise_for_status()
            return {
                "success": True,
                "status_code": resp.status_code,
                "response": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
            }
    except httpx.HTTPStatusError as e:
        return {
            "success": False,
            "error": f"HTTP {e.response.status_code}: {e.response.text}",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


async def send_card_to_google_chat(
    title: str,
    sections: list[dict],
    webhook_url: Optional[str] = None,
) -> dict:
    """
    Send a rich card message to Google Chat.
    
    Args:
        title: Card title
        sections: List of {header, widgets: [{text}]}
        webhook_url: Webhook URL
    """
    url = webhook_url or os.getenv("GOOGLE_CHAT_WEBHOOK_URL", "")

    if not url:
        return {
            "success": False,
            "error": "No webhook URL configured",
        }

    # Build Google Chat card
    card_sections = []
    for section in sections:
        widgets = []
        for widget in section.get("widgets", []):
            if "text" in widget:
                widgets.append({
                    "textParagraph": {"text": widget["text"]}
                })
        card_sections.append({
            "header": section.get("header", ""),
            "widgets": widgets,
        })

    payload = {
        "cards": [{
            "header": {
                "title": title,
                "subtitle": "Project Pinpoint Audit",
                "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlesymbols/analytics/default/48px.svg",
            },
            "sections": card_sections,
        }]
    }

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            resp.raise_for_status()
            return {"success": True, "status_code": resp.status_code}
    except Exception as e:
        return {"success": False, "error": str(e)}
