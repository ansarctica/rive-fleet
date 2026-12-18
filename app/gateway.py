"""A local merchant webhook test double. No production credentials or outbound payments."""

import hashlib
import hmac
import json
import secrets
import time
from urllib.request import ProxyHandler, Request, build_opener

from .common import phone, require

SECRET = None


def signature(body, ts):
    # Never snapshot a signing secret while a hosted Worker is starting.
    global SECRET
    if SECRET is None:
        SECRET = secrets.token_bytes(32)
    return hmac.new(SECRET, str(ts).encode() + body, hashlib.sha256).hexdigest()


def verify(body, header):
    parts = [s.strip() for s in header.split(",")]
    ts = next((s[2:] for s in parts if s.startswith("t=")), "")
    if not ts.isdecimal() or abs(time.time() - int(ts)) > 300:
        return False
    return any(
        hmac.compare_digest(s, "v1=" + signature(body, ts))
        for s in parts
        if s.startswith("v1=")
    )


def event(driver, amount, reference, cutoff, refund=None):
    require(0 < amount <= 10000000, "Amount / Montant")
    # Test convention: merchant amount is the wallet change. Fee restores gross.
    fee = amount // 100 if not refund else 0
    data = {
        "id": "SIM_" + secrets.token_hex(6),
        "amount": str(amount - fee if not refund else -amount),
        "fee": str(fee),
        "currency": "XOF",
        "sender_mobile": "+225" + phone(driver["phone"]),
        "merchant_name": "LBP · TEST",
        "custom_fields": {"account_number": reference},
        "when_created": cutoff + ":00Z",
    }
    if refund:
        data["original"] = refund
    return {
        "id": "AE_" + secrets.token_hex(6),
        "type": "test.refund" if refund else "merchant.payment_received",
        "data": data,
    }


def deliver(obj, port):
    body = json.dumps(obj).encode()
    ts = int(time.time())
    req = Request(
        f"http://127.0.0.1:{port}/demo/webhook",
        data=body,
        headers={
            "Wave-Signature": f"t={ts},v1={signature(body, ts)}",
            "Content-Type": "application/json",
        },
    )
    with build_opener(ProxyHandler({})).open(req, timeout=5) as response:
        return json.load(response)


def normalize(obj):
    data = obj["data"]
    require(
        data["currency"] == "XOF"
        and obj["type"] in ("merchant.payment_received", "test.refund"),
        "Event",
    )
    return {
        "transaction_id": data["id"],
        "timestamp": data["when_created"],
        "type": "refund" if obj["type"] == "test.refund" else "merchant_payment",
        "amount": int(data["amount"]) + int(data["fee"]),
        "fee": int(data["fee"]),
        "currency": "XOF",
        "counterparty_name": "Sim · " + data["sender_mobile"],
        "counterparty_mobile": data["sender_mobile"],
        "payment_reason": data["custom_fields"]["account_number"],
        "status": "succeeded",
        "source": "Simulator",
        "original": data.get("original", ""),
    }
