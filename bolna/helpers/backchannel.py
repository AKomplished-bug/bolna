"""Tell a caller's backchannel ("mhmm", "haan ji") apart from a turn they are taking.

A backchannel says "I'm listening" while the agent talks. It is short and made only of
acknowledgement words; one word outside that set ("okay stop", "haan but...") makes it a real turn.
"""

import re

# Spelling variants folded to one token before the vocabulary check.
_PHRASES = {
    r"\bm+-?h+m+\b": "mhmm",
    r"\bm+ h+m+\b": "mhmm",
    r"\bu+h+[- ]h+u+h+\b": "uhhuh",
    r"\bgot it\b": "got_it",
    r"\bi see\b": "i_see",
    r"\bhaan ji\b": "haanji",
    r"\btheek hai\b": "theek",
    r"\bthik hai\b": "theek",
    r"\bhmm ji\b": "haanji",
    "ठीक है": "ठीक",
    "हाँ जी": "हाँ",
    "हां जी": "हाँ",
}
_PHRASE_PATTERNS = [(re.compile(pattern), token) for pattern, token in _PHRASES.items()]
_PUNCTUATION = re.compile(r"[.,!?;:\"“”‘’()\[\]।…]")

BACKCHANNEL_TOKENS = {
    # English
    "hmm", "hm", "mm", "mhmm", "uhhuh", "okay", "ok", "yeah", "yes", "yep", "right", "sure",
    "got_it", "i_see", "alright",
    # Romanised Hindi
    "haan", "ha", "han", "haanji", "ji", "achha", "acha", "accha", "theek", "thik", "sahi",
    # Devanagari
    "हाँ", "हां", "जी", "अच्छा", "ठीक", "सही",
}
MAX_BACKCHANNEL_TOKENS = 4


def is_backchannel(text: str) -> bool:
    """True when the whole utterance is a short acknowledgement, not a turn."""
    normalized = _PUNCTUATION.sub(" ", (text or "").lower())
    for pattern, token in _PHRASE_PATTERNS:
        normalized = pattern.sub(token, normalized)
    tokens = normalized.split()
    return 0 < len(tokens) <= MAX_BACKCHANNEL_TOKENS and all(token in BACKCHANNEL_TOKENS for token in tokens)
