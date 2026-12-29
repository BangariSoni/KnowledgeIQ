# Ask Gemini for a field name and check the answer and token count against the manual.
"""One opt-in Gemini generation request using only fictional text."""

import json  # Encode requests and decode responses.
import sys  # Check for an interactive terminal.
from getpass import getpass  # Hide API key entry.
from http.client import HTTPException, HTTPSConnection  # Use HTTPS and handle HTTP errors.

MODEL = "gemini-3.1-flash-lite"  # Pin the model for repeatable comparisons.
EXPECTED = "NW_REVIEW_REASON"  # Use the manual’s field name as the grading reference.
PROMPT = (  # Join these adjacent strings into one fixed prompt.
    "Use only the Cedarline manual excerpt below.\n"  # Restrict the model to the excerpt.
    "An unresolved identity mismatch requires manual review.\n"  # Give the first review condition.
    "A pending cancellation request requires manual review.\n"  # Give the second review condition.
    "Record the reason under NW_REVIEW_REASON.\n\n"  # Include the field to extract.

    "Which field stores the reason for manual review?\n"  # Ask for the field name.
    "Return only the exact field name as plain text, without formatting."  # Make the answer directly comparable.
)  # End the prompt without adding a trailing newline.


# Score the first completed response and report its token usage.
def evaluate(data):  # Receive the decoded response.
    usage = data.get("usageMetadata") or {}  # Default missing usage metadata to an empty mapping.
    total = usage.get("totalTokenCount")  # Read the combined token count.
    tokens = total if type(total) is int and total > 0 else "unavailable"  # Accept only a positive integer count.
    summary = f"model={MODEL} total_tokens={tokens}"  # Build a non-sensitive status summary.
    candidates = data.get("candidates") or []  # Handle an absent candidate list.
    if not candidates or candidates[0].get("finishReason") != "STOP":  # Require a normally finished first candidate.
        return f"CHECK: missing or incomplete answer. {summary}"  # Avoid grading truncated or missing answers.
    parts = candidates[0].get("content", {}).get("parts", [])  # Get the response parts safely.
    answer = "".join(p.get("text", "") for p in parts if not p.get("thought"))  # Join visible text and ignore thought parts.
    if answer.strip() != EXPECTED:  # Allow surrounding whitespace only.
        return f"CHECK: the response did not match the exact field name. {summary}"  # Report mismatch without logging model text.
    if tokens == "unavailable":  # Check whether usage was supplied.
        return f"CHECK: correct field but missing usage. {summary}"  # Distinguish missing metrics from a wrong answer.
    return f"PASS: {EXPECTED} | {summary}"  # Report the verified identifier and token total.


# Submit one fictional question and return a checked result.
def generate(key):  # Use the caller’s key in memory.
    payload = {  # Build the JSON request structure.
        "contents": [{"role": "user", "parts": [{"text": PROMPT}]}],  # Send the fixed excerpt as a user message.
        "generationConfig": {"maxOutputTokens": 256},  # Cap generated output at 256 tokens.
    }  # Finish the request payload.
    return send(key, payload, evaluate)  # Check the generated field name.


# Send a single request and let each experiment grade its own response.
def send(key, payload, validator):  # Share the transport between text and audio probes.
    connection = HTTPSConnection("generativelanguage.googleapis.com", timeout=30)  # Set a 30-second HTTPS timeout.
    try:  # Protect the connection with guaranteed cleanup.
        connection.request(  # Send the generation request.
            "POST", f"/v1beta/models/{MODEL}:generateContent",  # Select the model’s generation endpoint.
            body=json.dumps(payload),  # Serialize the payload to JSON.
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},  # Keep the key in the header and specify JSON.
        )  # Finish sending this single request.
        response = connection.getresponse()  # Read the provider response.
        if response.status == 400:  # Preserve safe classification without logging provider messages.
            try:  # Limit bytes and never echo the response body.
                error = json.loads(response.read(16384))["error"]  # Inspect structured error fields only.
                status = error.get("status")  # Read the provider's category.
                if status in ("INVALID_ARGUMENT", "FAILED_PRECONDITION", "OUT_OF_RANGE"):  # Allow only known labels.
                    return f"CHECK: HTTP 400 {status}"  # Never include the provider message or API key.
            except (ValueError, TypeError, KeyError, AttributeError, OSError, HTTPException, RecursionError):  # Preserve HTTP status for malformed errors.
                pass  # Use the numeric code below.
            return "CHECK: HTTP 400"  # No recognized category.
        if response.status == 429:  # Detect rate limiting.
            return "CHECK: HTTP 429. Check free quota and wait. No automatic retry."  # Stop without automatic retries.
        if response.status != 200:  # Handle other unsuccessful HTTP statuses.
            return f"CHECK: HTTP {response.status}. Check free model access and key restrictions."  # Expose only the numeric status.
        return validator(json.load(response))  # Decode and validate a successful answer.
    finally:  # Always release resources.
        connection.close()  # Close the HTTPS connection.


# Preview the synthetic prompt and require permission before sending it.
def main():  # Coordinate the interactive check.
    if not sys.stdin.isatty():  # Confirm input comes from a terminal.
        sys.exit("Use a private interactive terminal.")  # Reject noninteractive secret entry.
    print(f"One request to {MODEL}. Only this fictional prompt will be sent:\n{PROMPT}\n")  # Show precisely what will be submitted.
    if input("Free tier, billing disabled and quota available? Type yes to send: ").strip().lower() != "yes":  # Require a free project and explicit opt-in.
        return "SKIP: no request sent."  # Exit without using quota.
    key = getpass("Gemini API key (hidden): ").strip()  # Read the key without echo.
    if not key:  # Check for an empty key.
        return "SKIP: no key supplied."  # Cancel rather than call without credentials.
    try:  # Contain connection and parsing errors.
        return generate(key)  # Run the single generation attempt.
    except (OSError, HTTPException, ValueError, AttributeError, TypeError):  # Handle network and malformed-response failures.
        return "CHECK: network or response error. Check usage before retrying."  # Avoid revealing raw errors or retrying.


if __name__ == "__main__":  # Keep imports free of API calls.
    print("Gemini generation", main())  # Run the probe and show its status.
