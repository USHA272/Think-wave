"""WhatsApp Cloud API dispatcher & webhook signature verifier."""

import hashlib
import hmac
import uuid

import httpx

from app.config import get_settings

settings = get_settings()


async def send_offline_unlock_token(recipient_phone: str, centre_code: str, token_b64: str) -> str:
    """Send <= 200-byte offline authorization token via Meta WhatsApp Cloud API (or mock)."""
    if len(token_b64.encode("ascii")) > settings.MAX_OFFLINE_PAYLOAD_BYTES:
        raise ValueError("Refusing to dispatch token larger than 200 bytes")

    if settings.WHATSAPP_MOCK_MODE or not settings.WHATSAPP_ACCESS_TOKEN:
        return f"wamid.mock.{centre_code}.{uuid.uuid4().hex[:12]}"

    url = f"{settings.WHATSAPP_API_URL}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone,
        "type": "text",
        "text": {"preview_url": False, "body": token_b64},
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        messages = data.get("messages") or []
        return messages[0]["id"] if messages else f"wamid.{uuid.uuid4().hex}"


def verify_whatsapp_webhook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify Meta X-Hub-Signature-256 header when WHATSAPP_APP_SECRET is configured."""
    if settings.WHATSAPP_MOCK_MODE or not settings.WHATSAPP_APP_SECRET:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        settings.WHATSAPP_APP_SECRET.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    provided = signature_header.split("=", 1)[1]
    return hmac.compare_digest(expected, provided)
