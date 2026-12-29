"""Three AIs behind one function: give it the question, get back the answer and the model that gave it."""

import json
import time
import urllib.error
import urllib.request

WAITS = (15, 45, 90)  # seconds before trying a busy service again


class Stop(Exception):
    """This AI can't go on tonight: a bad key, no credit, or the day's free requests are used up."""


class Busy(Exception):
    """No usable answer this time. The next question may still go through."""


class _WebError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"error {status}")
        self.status = status
        self.body = body


def _post(url: str, headers: dict, body: dict) -> dict:
    # Keys travel in headers, so they never show up in an address, a log or an error message.
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise _WebError(error.code, error.read().decode("utf-8", "replace")) from None


def _claude(key: str, question: str, post) -> tuple[str, str]:
    reply = post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": key, "anthropic-version": "2023-06-01"},
        {"model": "claude-sonnet-5-6", "max_tokens": 16000, "messages": [{"role": "user", "content": question}]},
    )
    return "".join(part.get("text", "") for part in reply["content"]), reply["model"]


def _chatgpt(key: str, question: str, post) -> tuple[str, str]:
    # chat-latest is the model ChatGPT itself uses. OpenAI updates it, so each answer records which one it was.
    reply = post(
        "https://api.openai.com/v1/chat/completions",
        {"Authorization": f"Bearer {key}"},
        {"model": "chat-latest", "messages": [{"role": "user", "content": question}]},
    )
    return reply["choices"][0]["message"]["content"], reply["model"]


def _gemini(key: str, question: str, post) -> tuple[str, str]:
    model = "gemini-3.8-flash"
    reply = post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"X-Goog-Api-Key": key},
        {"contents": [{"role": "user", "parts": [{"text": question}]}]},
    )
    parts = reply["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought")), reply.get("modelVersion", model)


# name: (function, where its key is kept, seconds between requests)
AIS = {
    "claude": (_claude, "ANTHROPIC_API_KEY", 2),
    "chatgpt": (_chatgpt, "OPENAI_API_KEY", 2),
    "gemini": (_gemini, "GEMINI_API_KEY", 13),  # the free plan allows about five a minute
}


def ask(ai: str, key: str, question: str, post=_post, sleep=time.sleep) -> tuple[str, str]:
    function = AIS[ai][0]
    for wait in (*WAITS, None):
        try:
            return function(key, question, post)
        except _WebError as error:
            _stop_if_hopeless(error)
            problem = str(error)
        except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError, IndexError, TypeError) as error:
            problem = type(error).__name__
        if wait is None:
            raise Busy(problem)
        sleep(wait)


def _stop_if_hopeless(error: _WebError) -> None:
    body = error.body.lower()
    if error.status == 402 or "insufficient_quota" in body or "credit balance" in body:
        raise Stop("the account has no credit left")
    if error.status in (401, 403) or "api_key_invalid" in body:
        raise Stop("the key was not accepted")
    if error.status == 429 and "perday" in body:
        raise Stop("today's free requests are used up")
    if error.status not in (408, 409, 429, 500, 502, 503, 504, 529):
        raise Stop(f"the request was refused ({error})")
