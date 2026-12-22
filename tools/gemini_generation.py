"""One opt-in Gemini generation request using only fictional text."""

import json
import sys
from getpass import getpass
from http.client import HTTPException, HTTPSConnection

MODEL = "gemini-3.1-flash-lite"
EXPECTED = "NW_REVIEW_REASON"
PROMPT = """Use only the Northstar manual excerpt below.
An unresolved identity mismatch requires manual review.
A pending cancellation request requires manual review.
Record the reason under NW_REVIEW_REASON.

Which field stores the reason for manual review?
Return only the exact field name as plain text, without formatting."""


def evaluate(data):
    usage = data.get("usageMetadata") or {}
    total = usage.get("totalTokenCount")
    tokens = total if type(total) is int and total > 0 else "unavailable"
    summary = f"model={MODEL} total_tokens={tokens}"
    candidates = data.get("candidates") or []
    if not candidates or candidates[0].get("finishReason") != "STOP":
        return f"CHECK: missing or incomplete answer. {summary}"
    parts = candidates[0].get("content", {}).get("parts", [])
    answer = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if answer.strip() != EXPECTED:
        return f"CHECK: the response did not match the exact field name. {summary}"
    if tokens == "unavailable":
        return f"CHECK: correct field but missing usage. {summary}"
    return f"PASS: {EXPECTED} | {summary}"


def generate(key):
    payload = {
        "contents": [{"role": "user", "parts": [{"text": PROMPT}]}],
        "generationConfig": {"maxOutputTokens": 256},
    }
    connection = HTTPSConnection("generativelanguage.googleapis.com", timeout=30)
    try:
        connection.request(
            "POST", f"/v1beta/models/{MODEL}:generateContent",
            body=json.dumps(payload),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status == 429:
            return "CHECK: HTTP 429. Check free quota and wait. No automatic retry."
        if response.status != 200:
            return f"CHECK: HTTP {response.status}. Check free model access and key restrictions."
        return evaluate(json.load(response))
    finally:
        connection.close()


def main():
    if not sys.stdin.isatty():
        sys.exit("Use a private interactive terminal.")
    print(f"One request to {MODEL}. Only this fictional prompt will be sent:\n{PROMPT}\n")
    if input("Free tier, billing disabled and quota available? Type yes to send: ").strip().lower() != "yes":
        return "SKIP: no request sent."
    key = getpass("Gemini API key (hidden): ").strip()
    if not key:
        return "SKIP: no key supplied."
    try:
        return generate(key)
    except (OSError, HTTPException, ValueError, AttributeError, TypeError):
        return "CHECK: network or response error. Check usage before retrying."


if __name__ == "__main__":
    print("Gemini generation", main())
