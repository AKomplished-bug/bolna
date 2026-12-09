"""Collect a reference number the caller reads out over several turns, without an LLM round trip per fragment.

Two decisions are the model's, and neither costs an extra LLM call:
- [collect]: a marker the model puts on the reply that asks for the value; it is stripped before
  speech and digit capture starts.
- wait_for_caller: a tool called when the caller asks for time; its filler is the acknowledgement, and a
  hold window starts in which fragments are collected but not answered and silence checks wait.
A regex on the agent's line and on the caller's words is the fallback when the model skips either.

Everything per fragment is code: spoken numbers are turned into characters and appended to one
per-call slot, which the model reads from the end of the system prompt.
"""

import re
import time

from bolna.helpers.logger_config import configure_logger

logger = configure_logger(__name__)

COLLECT_MARKER = "[collect]"
COLLECT_MARKER_RE = re.compile(r"\s*\[collect\]\s*", re.IGNORECASE)
WAIT_FOR_CALLER_TOOL = "wait_for_caller"

DEFAULT_TRIGGER_PATTERN = r"transaction id|transaction number|\butr\b|reference number|reference id|ref no"
DEFAULT_HOLD_PATTERN = (
    r"\b(?:one|a|just a|ek)\s*(?:min|mins|minute|sec|second)\b|\bhold on\b|\bwait\b|"
    r"\blet me (?:check|see|get|find|open|look)\b|\bruk(?:o|iye|ie)\b|\bgive me a (?:moment|second|minute)\b"
)
DEFAULT_HOLD_ACKNOWLEDGEMENT = "Sure, take your time."

UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
TEENS = {
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"thousand": 1000, "lakh": 100000, "lakhs": 100000, "crore": 10000000, "crores": 10000000}
REPEATS = {"double": 2, "triple": 3}

BLOCK_HEADING = "\n\n## Collected input\n"


def extract_reference(text: str) -> str:
    """Characters of a spoken reference number.

    Digit-by-digit ("four five two") concatenates; compound numbers are valued ("five hundred and
    twelve" -> 512, "forty two" -> 42, "two thousand" -> 2000); "double nine" -> 99; "oh" is 0 only
    inside a number; tokens that carry a digit ("N1234", "500") are kept as said.
    """
    out = []
    total, current, last = 0, None, None  # last: kind of the previous number word in this run
    repeat = 1

    def flush():
        nonlocal total, current, last
        if current is not None or total:
            out.append(str(total + (current or 0)))
        total, current, last = 0, None, None

    for token in re.findall(r"[a-z0-9]+", text.lower()):
        if token == "oh" and last is not None:
            token = "zero"
        if token in REPEATS:
            flush()
            repeat = REPEATS[token]
            continue
        if repeat > 1:
            value = UNITS.get(token)
            out.append((str(value) if value is not None else token.upper()) * repeat)
            repeat = 1
            continue

        if token in UNITS:
            value = UNITS[token]
            # "forty five", "five hundred two" add up; "four five" is two digits.
            if last in ("tens", "hundred", "scale") and (current or 0) % 10 == 0:
                current = (current or 0) + value
            else:
                flush()
                current = value
            last = "unit"
        elif token in TEENS or token in TENS:
            value = TEENS.get(token, TENS.get(token))
            if last in ("hundred", "scale") and (current or 0) % 100 == 0:
                current = (current or 0) + value
            else:
                flush()
                current = value
            last = "tens" if token in TENS else "teen"
        elif token == "hundred" and last is not None:
            current = (current or 1) * 100
            last = "hundred"
        elif token in SCALES and last is not None:
            total += (current or 1) * SCALES[token]
            current, last = None, "scale"
        elif token == "and" and last in ("hundred", "scale"):
            continue
        else:
            flush()
            if any(c.isdigit() for c in token):
                out.append(token.upper())
    flush()
    return "".join(out)


def record_trigger(action: str, source: str):
    logger.info(f"input_capture trigger action={action} source={source}")


class InputCapture:
    def __init__(self, config: dict):
        self.field = config.get("field", "transaction_id")
        self.trigger = re.compile(config.get("trigger_pattern", DEFAULT_TRIGGER_PATTERN), re.IGNORECASE)
        self.hold_pattern = re.compile(config.get("hold_pattern", DEFAULT_HOLD_PATTERN), re.IGNORECASE)
        self.hold_seconds = float(config.get("hold_seconds", 10))
        self.settle_seconds = float(config.get("settle_ms", 2500)) / 1000
        self.expected_length = int(config.get("expected_length", 12))
        self.hold_acknowledgement = config.get("hold_acknowledgement", DEFAULT_HOLD_ACKNOWLEDGEMENT)
        self.collecting = False
        self.value = ""
        self.hold_until = 0.0
        self.hold_candidate_at = None  # when the caller's words matched the hold regex, awaiting the model's call
        self.pending_text = []
        self.pending_meta = None
        self._block = ""

    def tool_definitions(self) -> list:
        no_args = {"type": "object", "properties": {}, "required": []}
        return [
            {
                "type": "function",
                "function": {
                    "name": WAIT_FOR_CALLER_TOOL,
                    "description": (
                        "Call this when the caller asks for a moment to find or check something, in any language "
                        "(for example 'one minute', 'let me check my app', 'ek second', 'ruko'). The system "
                        "acknowledges them and waits quietly; do not say anything yourself in that turn."
                    ),
                    "parameters": no_args,
                },
            },
        ]

    def tools_params(self) -> dict:
        # wait_for_caller's filler is spoken as soon as the call starts, so it needs no follow-up turn.
        return {WAIT_FOR_CALLER_TOOL: {"pre_call_message": self.hold_acknowledgement}}

    def is_holding(self) -> bool:
        return time.time() < self.hold_until

    def is_complete(self) -> bool:
        return len(self.value) >= self.expected_length

    def is_collecting(self) -> bool:
        if self.pending_text or self.is_holding():
            return True
        return not self.is_complete() and (self.collecting or bool(self.value))

    def start_collecting(self, source: str):
        if not self.collecting:
            self.collecting = True
            record_trigger("collect", source)

    def take_marker(self, text: str) -> str:
        """The reply chunk without the marker; the marker itself starts capture."""
        if COLLECT_MARKER_RE.search(text):
            self.start_collecting("marker")
            return COLLECT_MARKER_RE.sub(" ", text).lstrip()
        return text

    def collect_if_asked(self, last_agent_line: str | None):
        """Regex fallback: the agent asked for the value without the marker."""
        if not self.collecting and not self.is_complete() and last_agent_line and self.trigger.search(last_agent_line):
            self.start_collecting("regex")

    def asks_for_time(self, text: str) -> bool:
        return bool(self.hold_pattern.search(text))

    def start_hold(self, source: str, seconds: float | None = None):
        self.hold_until = time.time() + (self.hold_seconds if seconds is None else seconds)
        self.hold_candidate_at = None
        record_trigger("hold", source)

    def end_hold(self):
        self.hold_until = 0.0

    def absorb(self, text: str) -> bool:
        """Append the reference characters in this fragment; hold phrases are removed first ("one minute")."""
        found = extract_reference(self.hold_pattern.sub(" ", text))
        self.value += found
        return bool(found)

    def buffer(self, text: str, meta_info: dict):
        """Hold a fragment back from the LLM; returns the meta of the fragment it replaces, to be retired."""
        self.pending_text.append(text)
        replaced, self.pending_meta = self.pending_meta, meta_info
        return replaced

    def take_pending(self):
        text = " ".join(t.strip() for t in self.pending_text if t and t.strip())
        meta_info = self.pending_meta
        self.pending_text, self.pending_meta = [], None
        return text, meta_info

    def with_block(self, prompt: str) -> str:
        """The prompt with the previous block removed and the current slot appended last."""
        if self._block:
            start = prompt.rfind(self._block)
            if start != -1:
                prompt = prompt[:start] + prompt[start + len(self._block) :]
        if not self.value and not self.is_holding() and not self.collecting:
            self._block = (
                f"{BLOCK_HEADING}When you ask the caller for their {self.field}, start that reply with "
                f"{COLLECT_MARKER}. It is removed before speaking and turns on capture of what they read out."
            )
            return prompt + self._block
        status = "complete" if self.is_complete() else f"{len(self.value)} of {self.expected_length} characters"
        self._block = (
            f"{BLOCK_HEADING}The caller is reading out their {self.field}. Captured so far: "
            f'"{self.value}" ({status}). Trust this value over the transcript, ask only for the missing part, '
            "and read the full value back once it is complete. "
            f"Capture is already on, so do not add {COLLECT_MARKER} again."
        )
        return prompt + self._block
