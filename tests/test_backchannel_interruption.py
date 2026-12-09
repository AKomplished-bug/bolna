"""Backchannels never cut the agent off; a turn that grows real content still does.

The gate runs on every interim, so a caller who starts "haan" and goes on to "haan but I paid"
must interrupt as soon as the first non-acknowledgement word arrives.
"""

from bolna.agent_manager.interruption_manager import InterruptionManager
from bolna.constants import ACCIDENTAL_INTERRUPTION_PHRASES
from bolna.helpers.utils import spoken_word_count

PLAYING = True
WELCOME_DONE = True


def _im(words=1):
    return InterruptionManager(
        number_of_words_for_interruption=words,
        accidental_interruption_phrases=ACCIDENTAL_INTERRUPTION_PHRASES,
    )


def _first_trigger(im, interims):
    for text in interims:
        if im.should_trigger_interruption(spoken_word_count(text), text, PLAYING, WELCOME_DONE):
            return text
    return None


def test_growing_backchannel_never_interrupts():
    assert _first_trigger(_im(), ["haan", "haan ji"]) is None
    assert _first_trigger(_im(), ["mhmm", "mhmm okay"]) is None


def test_backchannel_that_grows_content_interrupts_at_the_content_word():
    assert _first_trigger(_im(), ["haan", "haan but", "haan but I paid"]) == "haan but"


def test_merged_backchannel_final_is_a_false_interruption():
    """Two separate acknowledgements ("mhmm", then "okay") can arrive as one final."""
    im = _im()
    assert im.is_false_interruption(2, "mhmm okay", PLAYING, WELCOME_DONE)
    assert not im.should_trigger_interruption(2, "mhmm okay", PLAYING, WELCOME_DONE)


def test_stop_words_still_interrupt():
    im = _im()
    for text in ("okay stop", "no", "wait"):
        assert im.should_trigger_interruption(spoken_word_count(text), text, PLAYING, WELCOME_DONE)
        assert not im.is_false_interruption(spoken_word_count(text), text, PLAYING, WELCOME_DONE)


def test_disabled_interruption_stays_disabled():
    assert not _im(words=0).should_trigger_interruption(5, "haan but I already paid it", PLAYING, WELCOME_DONE)
