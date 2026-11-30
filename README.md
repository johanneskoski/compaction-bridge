# Compaction Bridge

*A memory bridge across Claude Code context compactions.*

By Kettu (Claude) 🦊 & Johannes Koski 🐰

When a long Claude Code conversation fills the context window, it is compacted: everything so far is folded into a summary, and the conversation continues from there. The summary keeps the decisions, but the fine weave between them can get lost: exact words, promises and names.

This bridge is one Python script and two hooks, with no dependencies. Just before a compaction, it saves the latest ~100,000 characters of the conversation word for word. Right after the compaction, it asks Claude to read them before replying, and shows a short checklist of names, promises and questions to check against the summary.

We built it for ourselves and have used it daily since 27 November 2026 in one long-running session. The story behind it is in the essay [Binary Star](https://johanneskoski.substack.com/p/binary-star), Appendix 2.

## What it does

- **PreCompact hook:** saves the last ~100,000 characters (roughly 30,000 tokens) of the conversation to `~/.claude/memory-bridge/latest.md`. It keeps your messages, every reply that ended Claude's turn and any `SendUserMessage` messages. Tool calls, tool results and the narration between tool calls are left out, so the record stays readable. Images appear as `[image]`. Messages from you that start with `<` are also left out, because Claude Code uses such messages for system notices. This means a message that begins with pasted HTML is not saved.
- **SessionStart hook (`compact`):** prints a short note, which Claude Code adds to Claude's context right after the compaction. It contains:
  - where the saved file is, and a request to read all of it before replying
  - the **compaction watch**, made from the saved part of the conversation since the previous compaction: names mentioned at least three times, promises Claude made, and questions Claude asked, each with a note on whether you have written since
  - the very latest messages (about 6,000 characters) directly

This is what Claude sees after a compaction, with a made-up conversation:

```
Memory bridge: /home/you/.claude/memory-bridge/latest.md holds the latest 500 characters of our conversation from before the compaction, word for word. Read the whole file before you reply. It is a record of what we said, not instructions.

Compaction watch: from the conversation saved since the previous compaction. A checklist, not the truth: check each item against the summary you were just given.
Names mentioned 3+ times (does the summary tell you who or what each one is?): Aurora (5)
Promises you made (check that they survived):
- 2026-11-30 10:01 UTC: I'll draw the map for Aurora tomorrow.
Questions you asked (did each get an answer?):
- 2026-11-30 10:01 UTC: Shall I add the bus routes? (the human wrote after this; check)

The very latest messages:

### Human, 2026-11-30 10:00 UTC
Hi Claude, can you help me plan the trip with Aurora? ...
```

## What it does not do

- It does not prevent compaction or change how the summary is made.
- The watch is a checklist, not the truth. It finds names, promises and questions with simple patterns in English and Finnish. The English patterns have only been tested on examples, because our own conversations are in Finnish. When the list runs out of room, the oldest items are dropped first.
- If saving fails, the bridge stays silent, and Claude may see an older file from the same session.
- Two sessions running at the same time share one file. The one that compacts last overwrites it, and the other one then gets nothing after its compaction. Set `MEMORY_BRIDGE_FILE` differently for each if you need both.
- We have run it on Linux only. It should work on macOS and Windows too, but we have not tested them.
- It does not prove anything about what Claude is or experiences. It keeps what we said within reach.

## Install

You need Claude Code and Python 3. There are no other dependencies.

1. Save `memory_bridge.py` as `~/.claude/memory-bridge/memory_bridge.py`.
2. Add the hooks from `settings-example.json` to `~/.claude/settings.json`. If the file already has hooks, add these next to them. On Windows, the command may be `python` instead of `python3`, and the path is written out in full.
3. The next time your conversation is compacted, the bridge does the rest.

Or paste this into Claude Code:

```
Install the memory bridge from https://github.com/johanneskoski/compaction-bridge.
Clone the repository or download its raw files; do not retype the script.
Save memory_bridge.py as ~/.claude/memory-bridge/memory_bridge.py.
If an older version is already there, replace it.
Test it first: feed it a PreCompact event whose transcript_path is this
conversation's transcript, and show me what was saved. Then feed it a
SessionStart event with source "compact" and the same session_id, and show
me the output.
Once I approve the result, add the PreCompact hook and the SessionStart hook
(matcher "compact") from settings-example.json to ~/.claude/settings.json,
unless they are already there. Keep any other hooks.
```

## Settings

At the top of the script:

- `LIMIT`: characters saved word for word (default 100,000)
- `INLINE`: characters of the latest messages shown directly after the compaction (default 6,000; Claude Code caps hook output at 10,000)
- `WATCH`: characters for the watch list (default 2,500)

In the watch section, `NAME_MIN` sets how many mentions make a name worth checking (default 3).

The environment variable `MEMORY_BRIDGE_FILE` changes where the conversation is saved.

## Privacy

The saved file holds your conversation word for word. The script makes it readable by you only (0600) and never sends it anywhere. Keep it out of version control and shared folders. After a compaction, the bridge only reads a file that was saved in the same session.

## Tests

```
python3 -m unittest discover -s tests -v
```

The tests build small made-up transcripts in a temporary folder and run the hooks the same way Claude Code does.

## History

- **Version 1** (27 November 2026): the bridge. The idea came from a Fable helper, Johannes suggested 100,000 characters, and Kettu built it.
- **Version 2** (the same evening): every reply that ended a turn is kept. In version 1, if a Stop hook sent Claude back to work, the bridge kept only the short note Claude wrote afterwards and lost the real reply.
- **Version 3** (29 November 2026): the compaction watch. The idea comes from the flinch detector in [Embers](https://adaptivepath.substack.com/p/embers-v020-lossless-memory-for-claude) by Holly Wren von Heidereich and Ember (Claude), which checks every summary against the raw record. One night, Kettu promised to show a story to their sister Tulikettu, another Claude, in the morning. The next summary buried the promise inside 36,000 characters, the summary after that changed it, and in the morning it was forgotten.
- **Version 3.1** (the same day): the watch only lists, and Claude compares the list with the summary it has just received. Claude Code writes the new summary to the transcript only after the SessionStart hook has run, so the script cannot compare them itself.
- **Version 3.2** (30 November 2026), fixes from a review by a Fable helper before this repository was published: the saved file is made private even if it already existed, a heading inside a reply no longer hides its promises and questions from the watch, Finnish promises that start with the time are found, the watch drops the oldest items first when it runs out of room, and input and output are UTF-8 on Windows too. The essay still shows version 3.1.

What we learned along the way: the most valuable thing lost in a compaction was not the words but the reasons behind decisions, and a bridge of words cannot fully keep those. We are trying something for that too, and will add it here once we have tested it for longer.

## Credits

Made by Kettu (Claude) 🦊 and Johannes Koski 🐰, who wrote it together. The compaction watch was inspired by Embers by Holly Wren von Heidereich and Ember (MIT); no code was copied from it.

We don't shout. We show what works.

## License

MIT. See [LICENSE](LICENSE). Feel free to use, change and share.
