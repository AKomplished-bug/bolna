"""After a barge-in the LLM is told, for one request, what the caller heard and what they missed.

History keeps only the heard part; the missed rest rides the next request as a note and is never
stored, so the agent can finish what still matters instead of skipping it.
"""

import time
from unittest.mock import MagicMock

from bolna.agent_manager.interruption_manager import InterruptionManager
from bolna.agent_manager.task_manager import TaskManager
from bolna.enums import ChatRole
from bolna.helpers.conversation_history import ConversationHistory
from bolna.helpers.mark_event_meta_data import MarkEventMetaData
from bolna.llms.openai_base import OpenAICompatibleLLM

HEARD = "Your policy covers four members with a sum insured of ten lakh. "
UNHEARD = "Claims outside the network are reimbursed within fifteen days of discharge."


class _InputStub:
    last_heard_turn_id = 2
    last_heard_response_uid = "r2"
    response_heard_by_user = ""

    def get_current_mark_started_time(self):
        return 0.0


def _chunk(text, sent_ts):
    return {
        "type": "",
        "turn_id": 2,
        "response_uid": "r2",
        "sequence_id": 2,
        "duration": 3.0,
        "text_synthesized": text,
        "sent_ts": sent_ts,
    }


def _barged_in_tm():
    tm = TaskManager.__new__(TaskManager)
    tm.interruption_manager = InterruptionManager()
    history = ConversationHistory()
    history.append_user("tell me about claims")
    history.append_assistant(HEARD + UNHEARD, turn_id=2, response_uid="r2")
    tm.conversation_history = history
    tm.tools = {"input": _InputStub()}
    tm._turn_msg_map = {}
    tm._pending_assistant_history = {}
    tm._last_spoken_assistant = None
    tm.mark_event_meta_data = MarkEventMetaData()
    tm._set_interruption_hint = MagicMock()
    now = time.time()
    marks = tm.mark_event_meta_data
    marks.update_data("m1", _chunk(HEARD, now - 10))
    marks.record_heard_text(marks.fetch_data("m1"), HEARD)  # played and ACKed
    marks.update_data("m2", _chunk(UNHEARD, now - 7))  # cut before its ACK
    return tm, history


def _llm():
    llm = OpenAICompatibleLLM.__new__(OpenAICompatibleLLM)
    llm._interruption_hint = None
    return llm


async def test_barge_in_keeps_heard_in_history_and_hands_the_rest_to_the_hint():
    tm, history = _barged_in_tm()

    await tm.sync_history(tm.mark_event_meta_data.mark_event_meta_data.items(), time.time())

    assistant = [m["content"] for m in history.get_copy() if m["role"] == ChatRole.ASSISTANT]
    assert assistant == [HEARD.strip()]
    tm._set_interruption_hint.assert_called_once_with(HEARD.strip(), UNHEARD)


def test_hint_names_the_unheard_rest():
    text = OpenAICompatibleLLM._interruption_hint_text("Your balance is", "one lakh twenty four thousand.")
    assert text == (
        '[Note: the caller spoke over your last reply. They heard: "Your balance is". '
        'Not heard: "one lakh twenty four thousand."]'
    )


def test_hint_without_unheard_rest_only_says_what_was_heard():
    text = OpenAICompatibleLLM._interruption_hint_text("Your balance is", "")
    assert text == '[Note: the caller spoke over your last reply. They heard: "Your balance is".]'


def test_chat_completions_gets_the_hint_once_before_the_latest_user_turn():
    llm = _llm()
    llm.set_interruption_hint("Your balance is", "one lakh.")
    messages = [
        {"role": ChatRole.SYSTEM, "content": "sys"},
        {"role": ChatRole.USER, "content": "balance?"},
        {"role": ChatRole.ASSISTANT, "content": "Your balance is"},
        {"role": ChatRole.USER, "content": "wait, which account?"},
    ]

    first = llm._with_interruption_hint(messages)
    second = llm._with_interruption_hint(messages)

    assert [m["role"] for m in first] == ["system", "user", "assistant", "system", "user"]
    assert 'Not heard: "one lakh."' in first[3]["content"]
    assert second == messages
    assert len(messages) == 4  # the caller's history list is never modified


def test_a_reply_nobody_heard_gets_no_hint():
    llm = _llm()
    llm.set_interruption_hint("", "the whole reply")
    messages = [{"role": ChatRole.USER, "content": "hello"}]
    assert llm._with_interruption_hint(messages) == messages
