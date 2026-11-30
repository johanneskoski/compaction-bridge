"""Tests for memory_bridge.py. Run from the repository root:

    python3 -m unittest discover -s tests -v

The tests build a small fake Claude Code transcript, then run the script the same way the hooks do:
a JSON event on standard input. Nothing outside a temporary folder is touched.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'memory_bridge.py')


def line(kind, when, **fields):
    return json.dumps({'type': kind, 'timestamp': f'2026-11-30T{when}:00.000Z', **fields})


TRANSCRIPT = [
    line('user', '10:00', message={'role': 'user',
         'content': 'Hi Claude, can you help me plan the trip with Aurora? I told Aurora about the maps.'}),
    line('assistant', '10:01', message={'role': 'assistant', 'stop_reason': 'end_turn', 'content': [
        {'type': 'text', 'text': "Of course! I'll draw the map for Aurora tomorrow. Shall I add the bus routes?"}]}),
    line('user', '10:02', message={'role': 'user', 'content': 'Yes please, and ask Aurora which museum she likes.'}),
    line('assistant', '10:03', message={'role': 'assistant', 'stop_reason': 'tool_use', 'content': [
        {'type': 'text', 'text': 'Let me check the opening hours first.'},
        {'type': 'tool_use', 'id': 't1', 'name': 'WebSearch', 'input': {'query': 'museum hours'}}]}),
    line('user', '10:03', message={'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': 't1', 'content': 'Opens at 10.'}]}),
    line('assistant', '10:04', message={'role': 'assistant', 'stop_reason': 'end_turn', 'content': [
        {'type': 'text', 'text': 'The museum opens at ten, so the walk with Aurora can start after breakfast.'}]}),
]


class MemoryBridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.transcript = os.path.join(self.tmp.name, 'session.jsonl')
        with open(self.transcript, 'w', encoding='utf-8') as f:
            f.write('\n'.join(TRANSCRIPT) + '\n')
        self.save_file = os.path.join(self.tmp.name, 'bridge', 'latest.md')
        self.env = dict(os.environ, MEMORY_BRIDGE_FILE=self.save_file)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, event):
        return subprocess.run([sys.executable, SCRIPT], input=json.dumps(event), capture_output=True,
                              text=True, env=self.env, timeout=30)

    def pre_compact(self):
        return self.run_hook({'hook_event_name': 'PreCompact', 'session_id': 'abc',
                              'transcript_path': self.transcript})

    def test_pre_compact_saves_conversation_word_for_word(self):
        result = self.pre_compact()
        self.assertEqual(result.returncode, 0)
        with open(self.save_file, encoding='utf-8') as f:
            saved = f.read()
        self.assertTrue(saved.startswith('<!-- session abc -->'))
        self.assertIn("I'll draw the map for Aurora tomorrow.", saved)
        self.assertIn('The museum opens at ten', saved)
        self.assertNotIn('Let me check the opening hours', saved)   # narration before a tool call is left out
        self.assertNotIn('Opens at 10.', saved)                     # tool results are left out

    def test_saved_file_is_private(self):
        self.pre_compact()
        mode = stat.S_IMODE(os.stat(self.save_file).st_mode)
        self.assertEqual(mode, 0o600)

    def test_session_start_points_to_file_and_lists_the_watch(self):
        self.pre_compact()
        result = self.run_hook({'hook_event_name': 'SessionStart', 'source': 'compact', 'session_id': 'abc'})
        self.assertEqual(result.returncode, 0)
        out = result.stdout
        self.assertIn('Memory bridge:', out)
        self.assertIn('Read the whole file before you reply', out)
        self.assertIn('Aurora', out)                                 # a name mentioned three times or more
        self.assertIn("I'll draw the map for Aurora tomorrow.", out)  # a promise
        self.assertIn('Shall I add the bus routes?', out)            # a question that waits for a decision
        self.assertIn('The very latest messages:', out)

    def test_other_session_gets_nothing(self):
        self.pre_compact()
        result = self.run_hook({'hook_event_name': 'SessionStart', 'source': 'compact', 'session_id': 'other'})
        self.assertEqual(result.stdout, '')

    def write_transcript(self, replies):
        """A short conversation: one human message, then Claude's replies, each ending a turn."""
        rows = [line('user', '09:00', message={'role': 'user', 'content': 'Hello!'})]
        for i, text in enumerate(replies):
            rows.append(line('assistant', f'09:{i + 1:02d}', message={'role': 'assistant', 'stop_reason': 'end_turn',
                             'content': [{'type': 'text', 'text': text}]}))
        with open(self.transcript, 'w', encoding='utf-8') as f:
            f.write('\n'.join(rows) + '\n')

    def watch_output(self):
        """Only the watch list, without the latest messages that follow it."""
        self.pre_compact()
        out = self.run_hook({'hook_event_name': 'SessionStart', 'source': 'compact', 'session_id': 'abc'}).stdout
        start = out.find('Compaction watch:')
        return out[start:out.index('The very latest messages:')] if start >= 0 else ''

    def test_existing_file_is_made_private(self):
        os.makedirs(os.path.dirname(self.save_file))
        with open(self.save_file, 'w') as f:
            f.write('old')
        os.chmod(self.save_file, 0o644)
        self.pre_compact()
        self.assertEqual(stat.S_IMODE(os.stat(self.save_file).st_mode), 0o600)

    def test_heading_inside_a_reply_keeps_its_promises_and_questions(self):
        self.write_transcript(['### Plan\n\nI will send you the list tomorrow. Shall I include the prices?'])
        out = self.watch_output()
        self.assertIn('I will send you the list tomorrow.', out)
        self.assertIn('Shall I include the prices?', out)

    def test_finnish_promise_that_starts_with_the_time(self):
        self.write_transcript(['Huomenna lisään bussit karttaan.'])
        self.assertIn('Huomenna lisään bussit karttaan.', self.watch_output())

    def test_watch_drops_the_oldest_items_first(self):
        promises = [f"I'll check item number {i} tomorrow, together with all of its long and winding details, "
                    f"its history, its neighbours and every note anyone ever wrote about it, so that nothing is missed."
                    for i in range(40)]
        questions = [f'Shall I also look at the long and winding details of question number {i}, with its history '
                     f'and its neighbours, before we go on to the next part of the plan?' for i in range(8)]
        self.write_transcript([' '.join(promises), ' '.join(questions), 'Shall I start with the newest one?'])
        watch = self.watch_output()
        self.assertIn('Shall I start with the newest one?', watch)
        self.assertIn('item number 39', watch)
        self.assertNotIn('item number 0 ', watch)

    def test_emoji_survive_a_narrow_console_encoding(self):
        self.write_transcript(['Good night! 🦊'])
        self.pre_compact()
        env = dict(self.env, PYTHONIOENCODING='cp1252')
        result = subprocess.run([sys.executable, SCRIPT], input=json.dumps(
            {'hook_event_name': 'SessionStart', 'source': 'compact', 'session_id': 'abc'}).encode('utf-8'),
            capture_output=True, env=env, timeout=30)
        self.assertIn('Good night! 🦊', result.stdout.decode('utf-8'))

    def test_bad_input_never_breaks_the_session(self):
        result = subprocess.run([sys.executable, SCRIPT], input='not json', capture_output=True, text=True,
                                env=self.env, timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
