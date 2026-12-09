import pytest

from bolna.helpers.backchannel import is_backchannel


@pytest.mark.parametrize(
    "text",
    [
        "mhmm",
        "Mm-hmm.",
        "mm hmm",
        "uh-huh",
        "uh huh",
        "mhmm okay",
        "okay okay",
        "yeah yeah right",
        "got it",
        "haan ji",
        "achha theek hai",
        "हाँ जी",
        "ठीक है",
    ],
)
def test_acknowledgements_are_backchannels(text):
    assert is_backchannel(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "no",
        "wait",
        "okay stop",
        "haan but I already paid",
        "yeah what is the premium",
        "action mhmm",
        "kya",
        "okay okay okay okay okay",
        "nahi",
    ],
)
def test_real_turns_are_not_backchannels(text):
    assert not is_backchannel(text)
