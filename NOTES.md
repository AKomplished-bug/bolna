# Notes

Branch: [`feat/voice-naturalness`](https://github.com/AKomplished-bug/bolna/tree/feat/voice-naturalness) on my fork. Audio is in `audio/`, the interrupted turn is in `INTERRUPTED_TURN.md`.

## Getting it to run first

Before any of the actual work I had to get a call going locally. The quickstart server was creating the AssistantManager without `is_web_based_call=True` and without any `context_data`, so the web call never really started.

Then the latency on the open source setup was honestly very high, a lot of replies took 3 to 5 seconds. Some small things that helped:
- Deepgram's India host (`DEEPGRAM_HOST=api.in.deepgram.com`) since I'm calling from India.
- Prewarm the LLM connection while the welcome message is playing, so the first reply doesn't pay the handshake.

Also, there was no aec echo cancellation so that also contributed  to it

## Moment 1: giving the caller time when they read out a number

This is something I've seen myself while using Bolna. When the agent asks for something like a transaction ID, it's quite aggressive and doesn't give the caller enough time. People say "one sec, let me check", or read the number in two or three parts with gaps, and the agent jumps in after the first part.

What I tried:
1. Increasing the endpointing delay. It works for this moment but makes every turn in the call slower, so no.
2. Dynamic endpointing through a tool call, where the LLM calls a tool to say "wait for the caller". It added latency and a second LLM call for the follow up. Luna also almost never spoke alongside the tool call (0 out of 8 in my runs), so the caller just got silence.
3. What I kept: an inline marker. When the agent asks for the value, the reply starts with `[collect]`. That gets stripped from the text before it goes to TTS and history, and it switches capture on. If the model forgets the marker, a regex on the agent's last line catches it. The field name is config (`input_capture`), so it isn't tied to transaction IDs.

Once capture is on, finals that end in the middle of a number are held back and cached instead of going to the LLM. The pieces get merged and sent as one turn once the caller has finished. So the caller isn't asked to repeat the whole ID because they paused halfway, which is the really bad part today. When the caller asks for time, a `wait_for_caller` tool opens a hold window. The agent acknowledges first ("sure, take your time") so the tool doesn't feel like a delay, and the silence check and barge-in are paused while they look for it.

## Moment 2: backchannels and interruptions

I feel backchannels are one of the biggest pain points in interruption handling. On master, "mhmm okay" or "haan ji" while the agent is talking is more than one word, so it counts as a barge-in. The agent stops, and the LLM context fills up with these little turns. You can hear it in `audio/backchannel-before.wav`.

My first thought, and what I shipped, is a simple pattern based classifier (`bolna/helpers/backchannel.py`), English plus Hinglish and Devanagari, up to 4 tokens. If the caller only acknowledges, the agent keeps talking and the transcript is dropped. I don't think this is the right final answer, because it depends a lot on context. "Yes" while the agent is explaining is a backchannel, but "yes" right after "shall I book it?" is a real answer. Given the time I went with this. I think a small fine tuned decision model that looks at the agent's last line plus the caller's words would be a good experiment here.

While testing I found that on web calls the history was never getting trimmed after an interruption. The default output handler wasn't adding the turn id to the marks, so `sync_history` was skipping the trim. Because of this the LLM was assuming the caller had heard the full response. Fixed this by adding the same ids that we already send from the telephony handler.

Also, on actual interruptions I'm passing a one-time note to the LLM about what the caller heard and what they missed. This isn't stored in history or the transcript. Initially I was telling the model what to do with this info, but it started apologising and repeating the whole topic. So changed it to just mention what was heard and what wasn't, and let the agent prompt decide what to do.

## What's still unsolved

- I didn't get to tone and pace in the voice itself (slower and softer on bad news, slowing down for amounts). This doesn't really seem like huge problem statement to me because we have all prosodies and stuff on almost all the good tts model
- The backchannel check is word based, see above.
- In live calls the interruption note sounded about the same as master. It only matters when the cut is early and the missed part comes up later.
- The `[collect]` marker is checked per chunk. If the stream splits it across two chunks it won't be stripped, and input capture has no unit tests yet. These are the next two things I'd fix.
- Noise on the caller side delaying `speech_final`.

## How I used AI tools

Most of the code was written with Claude Code, and I reviewed every diff. I mostly used it as a testing partner:
- It built the mic client and a `record_demo.sh` that swaps the mounted bolna code between master and the branch, so before and after run the same agent.
- After each call it pulled the trace from the docker logs and walked through it turn by turn.
- It ran the offline comparisons against luna (tool call vs marker, old vs new note wording, 8 runs each).
- It ran the full test suite in docker after every change.

It was wrong a couple of times. It told me Bolna doesn't handle backchannels at all, but one word ones are already ignored. It also said Bolna always waits a full second at the end of speech, which wasn't the case, the noise was the reason. I checked both against the code and the logs before going further. It also missed that the transaction ID branch had never been through the full suite, and 64 tests failed when I combined the branches. Those are fixed now.

Stockholm is a tool I built and use for developing features with Claude Code. It splits a feature into small stories in a JSON file, each with acceptance criteria and a check command, then runs a fresh `claude -p` per story in its own worktree and only commits a story when its check passes. For this task I planned the backchannel and interruption work as Stockholm stories; the changes ended up small enough that I made them directly.

## Tests

```
pip install pytest pytest-asyncio && python -m pytest tests --ignore=tests/manual -q
```

The new ones are `tests/test_backchannel.py`, `tests/test_backchannel_interruption.py`, `tests/test_default_output_marks.py` and `tests/test_interruption_unheard_hint.py`. Full suite: 3744 passed, 1 skipped.
