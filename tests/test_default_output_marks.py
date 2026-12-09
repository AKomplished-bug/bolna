"""Web-call audio marks carry their turn, so an interruption can trim history to what was heard.

Without turn_id/response_uid on the mark, an ACK records heard text under no turn, sync_history
finds nothing for the interrupted reply and skips the trim, leaving unheard text in history.
"""

import asyncio
import json

from bolna.helpers.mark_event_meta_data import MarkEventMetaData
from bolna.input_handlers.default import DefaultInputHandler
from bolna.output_handlers.default import DefaultOutputHandler


class _FakeWebSocket:
    def __init__(self):
        self.text = []

    async def send_text(self, payload):
        self.text.append(payload)

    async def send_json(self, payload):
        pass


def _packet(text):
    return {
        "data": b"\x01\x02" * 2400,
        "meta_info": {
            "type": "audio",
            "format": "pcm",
            "sequence_id": 4,
            "message_category": "agent_response",
            "text_synthesized": text,
            "turn_id": 3,
            "response_uid": "r3",
            "response_group_uid": "g3",
        },
    }


def _send(chunks):
    mark = MarkEventMetaData()
    ws = _FakeWebSocket()
    output = DefaultOutputHandler(websocket=ws, mark_event_meta_data=mark, sampling_rate=24000)
    for text in chunks:
        asyncio.run(output.handle(_packet(text)))
    chunk_mark_ids = [json.loads(t)["name"] for t in ws.text][1::2]  # each chunk: pre-mark, then its mark
    return mark, chunk_mark_ids


def test_chunk_marks_carry_the_turn():
    mark, ids = _send(["We are open "])
    stored = mark.fetch_data(ids[0])
    assert (stored["turn_id"], stored["response_uid"], stored["response_group_uid"]) == (3, "r3", "g3")


def test_acked_chunks_are_heard_under_the_interrupted_turn():
    mark, ids = _send(["We are open ", "from nine to five."])
    caller_side = DefaultInputHandler(mark_event_meta_data=mark)

    caller_side.process_mark_message({"name": ids[0]})  # caller cut in before the second chunk played

    assert caller_side.response_heard_by_turn == {3: "We are open "}
    assert caller_side.response_heard_by_response == {"r3": "We are open "}
    assert caller_side.last_heard_turn_id == 3
