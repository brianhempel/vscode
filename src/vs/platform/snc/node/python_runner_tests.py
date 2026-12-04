"""
Tests for python_runner.py.

Run:
    python3 -m pytest src/vs/platform/snc/node/python_runner_tests.py -v
"""

import __future__
import contextlib
import dataclasses
import importlib.util
import io
import itertools
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock as _mock
import urllib.request
from dataclasses import dataclass
from typing import Optional

import std_streams
import url_cache
import python_runner
from python_runner import (
    SEED,
    GenericVisualizer,
    VisualizerOfStaticVisualizer,
    _build_new_code_edits,
    _commands_to_dicts,
    compile_program,
    drain_stdin_lines,
    execute_code,
    imports_match,
    install_url_cache,
    log_value,
    read_stdin_line,
    reseed,
    split_leading_imports,
    transform_code_to_ast,
    user_facing_traceback,
)
# python_runner puts the built-in visualizers on the path.
from visualizer_utils import (py_exp_attrs, AddImports, UncaughtError, NO_VALUE,
                              save_slots_at_path,
                              format_config_comment, config_sig)


def exp_attr(*exprs):
    """The `snc-py-exps` attribute a handle offering these expressions carries,
    as it reads inside the tag it was written into."""
    return py_exp_attrs(list(exprs), draggable=False).strip()


class _StreamMessages:
    """The NDJSON messages the runner wrote to the editor."""

    def __init__(self, buf):
        self._buf = buf

    def all(self):
        return [json.loads(line) for line in self._buf.getvalue().splitlines() if line.strip()]

    def output(self, stream=None):
        """(stream, text, stdin_offset) for each output chunk, in order."""
        return [(m['stream'], m['text'], m['stdin_offset'])
                for m in self.all()
                if m.get('type') == 'output' and (stream is None or m['stream'] == stream)]

    def text_of(self, stream):
        return ''.join(text for _, text, _ in self.output(stream))


@contextlib.contextmanager
def capture_stream_messages():
    """Redirect the runner's message channel into a buffer for the block."""
    buf = io.StringIO()
    old = python_runner._stream_out
    python_runner._stream_out = buf
    try:
        yield _StreamMessages(buf)
    finally:
        python_runner._stream_out = old


def as_javascript_would(value):
    """`value` as it comes back after a trip through a JavaScript object:
    integer-like keys first, in numeric order, ahead of every other key."""
    if isinstance(value, list):
        return [as_javascript_would(v) for v in value]
    if isinstance(value, dict):
        hoisted = sorted((k for k in value if python_runner._is_array_index(k)), key=int)
        rest = [k for k in value if not python_runner._is_array_index(k)]
        return {k: as_javascript_would(value[k]) for k in hoisted + rest}
    return value


class TestModelKeyOrderSurvivesTheEditor(unittest.TestCase):
    """The editor holds a model as a JavaScript object between events, and a
    JavaScript object puts integer-like keys first no matter how they were
    written. A table column named `1` would come back first. The wire form
    spells such a dict out as an ordered list of pairs, and the read side puts
    it back."""

    COLUMNS = {'$': {}, "$*10": {'width': 40}, '1': {}, '-1': {}, '01': {}, '1.5': {}}

    def test_a_dict_with_an_integer_like_key_is_spelled_out_in_order(self):
        wire = python_runner._js_safe({'columns': self.COLUMNS})
        self.assertEqual(wire, {'columns': {
            '__snc_ordered__': [['$', {}], ["$*10", {'width': 40}], ['1', {}],
                                ['-1', {}], ['01', {}], ['1.5', {}]]}})

    def test_a_dict_without_one_is_left_as_it_is(self):
        model = {'columns': {'$': {}, '-1': {}, '01': {}}, 'n': [1, {'0.5': 2}]}
        self.assertEqual(python_runner._js_safe(model), model)

    def test_an_integer_key_counts_too(self):
        # json.dumps writes an int key as its digits, which JavaScript hoists.
        self.assertEqual(python_runner._js_safe({1: 'a', 'b': 'c'}),
                         {'__snc_ordered__': [['1', 'a'], ['b', 'c']]})

    def test_the_order_comes_back_after_the_editor_reorders_the_keys(self):
        model = {'columns': self.COLUMNS,
                 'children': {'0\x00$': {'columns': {'2': {}, '$': {}}}}}
        wire = json.loads(json.dumps(python_runner._js_safe(model)))
        back = python_runner._js_restore(as_javascript_would(wire))
        self.assertEqual(back, model)
        self.assertEqual(list(back['columns']), list(model['columns']))
        self.assertEqual(list(back['children']['0\x00$']['columns']), ['2', '$'])

    def test_the_editor_reordering_would_otherwise_lose_it(self):
        # The test above is only a test if this is what it guards against.
        self.assertEqual(list(as_javascript_would(self.COLUMNS)),
                         ['1', '$', "$*10", '-1', '01', '1.5'])

    def test_parsing_the_editors_snapshot_restores_the_order(self):
        wire = as_javascript_would(json.loads(json.dumps(python_runner._js_safe(
            [{'line': 2, 'visIndex': 0, 'model': {'columns': self.COLUMNS},
              'events': []}]))))
        parsed = python_runner._parse_models_and_events(json.dumps(wire))
        self.assertEqual(list(parsed[0]['model']['columns']), list(self.COLUMNS))

    def test_the_item_on_the_wire_carries_the_safe_form(self):
        class Vis:
            def can_visualize(value): return isinstance(value, int)
            def init_model(value, get_visualizer): return {'columns': {'$': {}, '1': {}}}
            def visualize(value, model, get_visualizer, eval_in_scope): return '<b>x</b>'
        import_code, body_code = split_leading_imports('y = 1\n')
        saved = python_runner._visualizers
        python_runner._visualizers = lambda: [Vis]
        try:
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body_code, '', 'run-1', import_code=import_code)
        finally:
            python_runner._visualizers = saved
        models = [m['item']['model'] for m in msgs.all() if m.get('type') == 'item']
        self.assertEqual(models[0]['columns'],
                         {'__snc_ordered__': [['$', {}], ['1', {}]]})


class TestSplitLeadingImports(unittest.TestCase):
    def test_bare_string_after_imports_stays_in_body(self):
        source_code = 'import re\n\n"hello world"\n'
        import_code, body_code = split_leading_imports(source_code)

        logged = []
        globals_dict = {
            "__name__": "__main__",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
        }

        exec(import_code, globals_dict)
        exec(body_code, globals_dict)

        self.assertEqual(logged, [(3, "hello world")])

    def test_only_initial_string_literal_counts_as_docstring(self):
        source_code = '"""module docstring"""\nimport re\n\n"hello world"\n'
        import_code, body_code = split_leading_imports(source_code)

        logged = []
        globals_dict = {
            "__name__": "__main__",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
        }

        exec(import_code, globals_dict)
        exec(body_code, globals_dict)

        self.assertEqual(logged, [(4, "hello world")])


class TestReseed(unittest.TestCase):
    """Every rerun is a fresh process, so unseeded randomness makes visualized
    values jump on each keystroke and under the user's cursor mid-interaction."""

    def _globals(self, logged):
        return {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
            "_log_and_return": lambda line, value, *a, **k: (logged.append((line, value)), value)[1],
        }

    def _run_checkpoint1(self, source_code):
        """Imports and body execute in one go, seeded in between."""
        logged = []
        import_code, body_code = split_leading_imports(source_code)
        execute_code(body_code, self._globals(logged), import_code=import_code)
        return logged

    def _run_checkpoint2(self, source_code):
        """Imports already ran during pre-warm; only the body executes now."""
        logged = []
        import_code, body_code = split_leading_imports(source_code)
        globals_dict = self._globals(logged)
        exec(import_code, globals_dict)
        execute_code(body_code, globals_dict)
        return logged

    def test_reseed_makes_stdlib_random_reproducible(self):
        reseed()
        first = [random.random() for _ in range(5)]
        reseed()
        self.assertEqual([random.random() for _ in range(5)], first)

    def test_reruns_of_the_same_code_agree(self):
        source_code = "import random\nx = random.random()\n"
        self.assertEqual(self._run_checkpoint2(source_code), self._run_checkpoint2(source_code))

    def test_checkpoint1_and_checkpoint2_agree(self):
        source_code = "import random\nx = random.random()\ny = random.randint(0, 1000)\n"
        self.assertEqual(self._run_checkpoint1(source_code), self._run_checkpoint2(source_code))

    def test_user_seed_still_wins(self):
        """Our seed lands before the body, so an explicit seed overrides it."""
        source_code = "import random\nrandom.seed(99)\nx = random.random()\n"
        random.seed(99)
        expected = random.random()
        self.assertEqual(self._run_checkpoint1(source_code)[-1][1], expected)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy not installed")
    def test_numpy_is_seeded_after_its_import(self):
        """numpy isn't in sys.modules when checkpoint 1 starts, so this only
        holds because the seed lands after the import rather than before it."""
        source_code = "import numpy as np\nx = np.random.rand()\n"
        self.assertEqual(self._run_checkpoint1(source_code), self._run_checkpoint2(source_code))

    def test_reseed_survives_a_broken_numpy(self):
        """A shadowing `numpy.py` on the user's path must not fail their run.

        Patched rather than assigned: a plain `del` afterward would evict the
        real numpy another test already imported, and the re-import that
        provokes warns -- which the aggregations read as no answer at all.
        """
        with _mock.patch.dict(sys.modules, {"numpy": object()}):
            reseed()

    def test_import_errors_still_surface_inline(self):
        """Folding imports into execute_code must keep them inside the same
        error handling, so a bad import stays an inline item on its own line
        rather than taking down the run."""
        errors = []
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *args, **kwargs: errors.append((line, value))
        try:
            import_code, body_code = split_leading_imports("import nonexistent_module_xyz\nx = 1\n")
            with capture_stream_messages() as msgs:
                result = execute_code(body_code, self._globals([]), import_code=import_code)
        finally:
            python_runner.log_value = real_log_value

        self.assertEqual(result["exitCode"], 1)
        self.assertEqual(errors[0][0], 1)
        self.assertIsInstance(errors[0][1], UncaughtError)
        self.assertIsInstance(errors[0][1].exception, ModuleNotFoundError)
        self.assertIn("nonexistent_module_xyz", msgs.text_of('stderr'))


class TestUncaughtErrorItems(unittest.TestCase):
    """The exception that ends a run is logged wrapped, so error_visualizer
    claims it and it reads as an error rather than as a string the program
    produced. An exception the program caught is left an ordinary value."""

    def _logged(self, source_code):
        logged = []
        _, body_code = split_leading_imports(source_code)
        globals_dict = {
            "__name__": "__main__",
            "_log_value": lambda line, value, *args, **kwargs: logged.append((line, value)),
            "_log_and_return": lambda line, value, *args, **kwargs: value,
        }
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *args, **kwargs: logged.append((line, value))
        try:
            result = execute_code(body_code, globals_dict)
        finally:
            python_runner.log_value = real_log_value
        return logged, result

    def _visualize(self, value):
        def get_visualizer(v):
            return next(x for x in python_runner._visualizers() if x.can_visualize(v))

        vis = get_visualizer(value)
        model = vis.init_model(value, get_visualizer)
        return vis.visualize(value, model, get_visualizer, None)

    def test_the_wrapped_exception_is_logged_not_its_message(self):
        logged, result = self._logged("x = 1\ny = 1 / 0\n")

        self.assertEqual(result["exitCode"], 1)
        line, value = logged[-1]
        self.assertEqual(line, 2)
        self.assertIsInstance(value, UncaughtError)
        self.assertIsInstance(value.exception, ZeroDivisionError)

    def test_the_error_visualizer_claims_it_over_the_string_one(self):
        logged, _ = self._logged("y = 1 / 0\n")
        _, value = logged[-1]

        html = self._visualize(value)

        self.assertIn("snc-error-visualizer", html)
        self.assertIn("ZeroDivisionError: division by zero", html)

    def test_a_caught_exception_stays_an_ordinary_value(self):
        """The run survives, so nothing wraps the exception and the object
        visualizer gets it -- no red."""
        source_code = ("try:\n"
                       "    1 / 0\n"
                       "except ZeroDivisionError as err:\n"
                       "    e = err\n")
        logged, result = self._logged(source_code)

        self.assertEqual(result["exitCode"], 0)
        _, value = logged[-1]
        self.assertIsInstance(value, ZeroDivisionError)
        self.assertNotIsInstance(value, UncaughtError)
        self.assertNotIn("snc-error-visualizer", self._visualize(value))


class TestSyntaxErrorRecovery(unittest.TestCase):
    """A program that doesn't parse still runs: the line Python points at is
    replaced by one that raises the same message, so everything above it
    produces values and the error is a red item on its own line, instead of
    nothing running at all."""

    def _run(self, source_code):
        logged = []
        _, body_code, compiled_source = compile_program(source_code)
        globals_dict = {
            "__name__": "__main__",
            "_log_value": lambda line, value, *args, **kwargs: logged.append((line, value)),
            "_log_and_return": lambda line, value, *args, **kwargs: value,
        }
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *args, **kwargs: logged.append((line, value))
        try:
            result = execute_code(body_code, globals_dict)
        finally:
            python_runner.log_value = real_log_value
        return logged, result, compiled_source

    def _error(self, logged):
        line, value = logged[-1]
        self.assertIsInstance(value, UncaughtError)
        self.assertIsInstance(value.exception, SyntaxError)
        return line, str(value.exception)

    def test_the_lines_above_the_error_still_run(self):
        logged, result, _ = self._run("x = 1\ny = (\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(result["exitCode"], 1)

    def test_the_error_is_a_red_item_on_the_broken_line_with_pythons_message(self):
        logged, _, _ = self._run("x = 1\ny = (\n")
        self.assertEqual(self._error(logged), (2, "'(' was never closed"))

    def test_the_lines_below_the_error_do_not_run(self):
        logged, _, _ = self._run("x = 1 +\ny = 2\n")
        self.assertEqual(self._error(logged), (1, "invalid syntax"))
        self.assertNotIn((2, 2), logged)

    def test_a_broken_block_header_takes_its_body_with_it(self):
        logged, _, compiled_source = self._run("x = 1\nif x\n    y = 2\nelse:\n    y = 3\nz = 4\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (2, "expected ':'"))
        # Lines are replaced, never removed, so nothing below shifts.
        self.assertEqual(compiled_source.count('\n'), 6)

    def test_a_statement_spanning_lines_is_replaced_whole(self):
        logged, _, _ = self._run("x = 1\nprint(\n    x,\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (2, "'(' was never closed"))

    def test_an_error_inside_a_bracket_raises_from_the_line_that_opened_it(self):
        # Python blames line 3, but with line 3 gone the `(` is never closed.
        # The whole statement goes, `)` and all, and the item says where the
        # error really was.
        logged, _, _ = self._run("x = 1\ny = foo(\n    x\n    x\n)\nz = 2\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (2, "invalid syntax. Perhaps you forgot a comma? (line 3)"))
        self.assertNotIn((6, 2), logged)

    def test_a_header_with_no_body_yet_raises_on_the_blank_line_under_it(self):
        # `def f():` then Enter: the code below is fine and keeps running, and
        # the function has a body until the user writes one.
        logged, result, compiled_source = self._run("def f():\n\nx = 1\n")
        self.assertIn((3, 1), logged)
        self.assertEqual(result["exitCode"], 0)
        self.assertTrue(compiled_source.split('\n')[1].startswith('    raise SyntaxError('))

    def test_an_unexpected_indent_raises_at_the_indent_around_it(self):
        logged, _, _ = self._run("x = 1\n  y = 2\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (2, "unexpected indent"))

    def test_a_missing_block_body_raises_inside_the_block(self):
        logged, _, compiled_source = self._run("x = 1\nif x:\nprint(x)\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged)[0], 3)
        self.assertTrue(compiled_source.split('\n')[2].startswith('    raise SyntaxError('))

    def test_a_broken_except_clause_stays_a_handler(self):
        # A bare raise where the `except` was leaves the `try` with no handler.
        # The error shows when the handler would have run; the rest still runs.
        source_code = ("x = 1\n"
                       "try:\n"
                       "    y = 1 / 0\n"
                       "except ZeroDivisionError\n"
                       "    y = 3\n"
                       "z = 4\n")
        logged, _, _ = self._run(source_code)
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (4, "expected ':'"))

    def test_a_broken_finally_clause_still_runs_after_the_try(self):
        logged, _, _ = self._run("x = 1\ntry:\n    y = 2\nfinally\n    y = 3\n")
        self.assertIn((3, 2), logged)
        self.assertEqual(self._error(logged), (4, "expected ':'"))

    def test_a_missing_block_body_raises_under_the_header_python_names(self):
        # The broken line's own indent says nothing about where the body goes.
        logged, _, compiled_source = self._run("x = 1\nif x:\n    if x:\ny = 2\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged)[0], 4)
        self.assertTrue(compiled_source.split('\n')[3].startswith('        raise SyntaxError('))

    def test_an_error_only_compile_catches_is_recovered_too(self):
        logged, _, _ = self._run("x = 1\nreturn x\n")
        self.assertIn((1, 1), logged)
        self.assertEqual(self._error(logged), (2, "'return' outside function"))

    def test_an_error_inside_a_function_raises_when_the_function_is_called(self):
        source_code = ("def f():\n"
                       "    y = (\n"
                       "    return y\n"
                       "x = 1\n"
                       "f()\n")
        logged, result, _ = self._run(source_code)
        self.assertIn((4, 1), logged)
        self.assertEqual(result["exitCode"], 1)
        self.assertTrue(any(isinstance(v, UncaughtError) for _, v in logged))

    def test_a_second_independent_error_is_reported_as_a_syntax_error(self):
        # One line is speculation enough. Two broken statements go back to the
        # plain report, with Python's message for the first one.
        with self.assertRaises(SyntaxError) as caught:
            compile_program("x = 1 +\ny = 2\nz = 3 +\n")
        self.assertEqual(caught.exception.lineno, 1)

    def test_code_that_parses_is_compiled_as_written(self):
        source_code = "x = 1\n"
        _, _, compiled_source = compile_program(source_code)
        self.assertEqual(compiled_source, source_code)

    def test_the_recovered_run_reports_no_syntax_error(self):
        # It ran and left a red item; the editor treats it as any failed run.
        result = python_runner.run_with_visualization("x = 1\ny = (\n")
        self.assertEqual(result["exitCode"], 1)
        self.assertFalse(result["syntaxError"])


class TestUserFacingTraceback(unittest.TestCase):
    """The traceback printed to stderr is the user's program's, not ours. The
    frames that got us into their code, and the `<string>` the exec'd body is
    named after, are scaffolding they never wrote and can't act on."""

    _RUNNER_FRAME = (
        f'  File "{os.path.join(os.path.dirname(python_runner.__file__), "python_runner.py")}", '
        'line 2292, in execute_code\n'
        '    exec(code_object, globals_dict)\n'
        '    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n')

    def test_the_runner_frame_goes_with_its_source_and_caret_lines(self):
        cleaned = user_facing_traceback(
            'Traceback (most recent call last):\n'
            + self._RUNNER_FRAME +
            '  File "<string>", line 9, in <module>\n'
            'NameError: name \'r\' is not defined\n')

        self.assertEqual(cleaned,
                         'Traceback (most recent call last):\n'
                         '  line 9, in <module>\n'
                         'NameError: name \'r\' is not defined\n')

    def test_every_frame_of_the_user_program_survives(self):
        cleaned = user_facing_traceback(
            'Traceback (most recent call last):\n'
            + self._RUNNER_FRAME +
            '  File "<string>", line 9, in <module>\n'
            '  File "<string>", line 6, in f\n'
            'NameError: name \'r\' is not defined. Did you mean: \'re\'?\n')

        self.assertEqual(cleaned,
                         'Traceback (most recent call last):\n'
                         '  line 9, in <module>\n'
                         '  line 6, in f\n'
                         'NameError: name \'r\' is not defined. Did you mean: \'re\'?\n')

    def test_a_frame_in_a_real_file_keeps_its_path_and_source(self):
        """Only `<string>` is a name the user can't act on. A module they
        imported is a place they can go look."""
        cleaned = user_facing_traceback(
            'Traceback (most recent call last):\n'
            '  File "<string>", line 3, in <module>\n'
            '  File "/Users/brian/proj/helpers.py", line 12, in go\n'
            '    return 1 / 0\n'
            'ZeroDivisionError: division by zero\n')

        self.assertEqual(cleaned,
                         'Traceback (most recent call last):\n'
                         '  line 3, in <module>\n'
                         '  File "/Users/brian/proj/helpers.py", line 12, in go\n'
                         '    return 1 / 0\n'
                         'ZeroDivisionError: division by zero\n')

    def test_a_frame_in_our_own_directory_goes_too(self):
        """std_streams is as much ours as the runner is; the user's `input()`
        call is the only part of that stack they wrote."""
        cleaned = user_facing_traceback(
            'Traceback (most recent call last):\n'
            '  File "<string>", line 1, in <module>\n'
            f'  File "{os.path.join(os.path.dirname(python_runner.__file__), "std_streams.py")}", '
            'line 40, in readline\n'
            'RuntimeError: boom\n')

        self.assertEqual(cleaned,
                         'Traceback (most recent call last):\n'
                         '  line 1, in <module>\n'
                         'RuntimeError: boom\n')

    def test_a_chained_traceback_is_cleaned_on_both_sides(self):
        cleaned = user_facing_traceback(
            'Traceback (most recent call last):\n'
            + self._RUNNER_FRAME +
            '  File "<string>", line 2, in <module>\n'
            'ValueError: first\n'
            '\n'
            'During handling of the above exception, another exception occurred:\n'
            '\n'
            'Traceback (most recent call last):\n'
            + self._RUNNER_FRAME +
            '  File "<string>", line 4, in <module>\n'
            'RuntimeError: second\n')

        self.assertEqual(cleaned,
                         'Traceback (most recent call last):\n'
                         '  line 2, in <module>\n'
                         'ValueError: first\n'
                         '\n'
                         'During handling of the above exception, another exception occurred:\n'
                         '\n'
                         'Traceback (most recent call last):\n'
                         '  line 4, in <module>\n'
                         'RuntimeError: second\n')

    def test_a_stack_that_is_all_ours_is_left_alone(self):
        """Nothing of the user's to show, so a bug in our own code stays
        reported in full rather than as a traceback with no frames."""
        original = ('Traceback (most recent call last):\n'
                    + self._RUNNER_FRAME +
                    'RuntimeError: boom\n')

        self.assertEqual(user_facing_traceback(original), original)

    def test_text_with_no_traceback_in_it_is_unchanged(self):
        self.assertEqual(user_facing_traceback('just a message\n'), 'just a message\n')


class TestTracebackReachesTheEditorCleaned(unittest.TestCase):
    """End to end: what a failing program actually writes to stderr."""

    def _stderr(self, source_code):
        logged = []
        import_code, body_code = split_leading_imports(source_code)
        globals_dict = {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
            "_log_and_return": lambda line, value, *a, **k: value,
        }
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *a, **k: logged.append((line, value))
        try:
            with capture_stream_messages() as msgs:
                execute_code(body_code, globals_dict, import_code=import_code)
        finally:
            python_runner.log_value = real_log_value
        return msgs.text_of('stderr')

    _SOURCE = ("import re\n"
               "\n"
               "def f():\n"
               "    s = \"abc\"\n"
               "    s_strings = re.findall(re.escape(r), s)\n"
               "\n"
               "f()\n")

    def test_the_runner_is_nowhere_in_it(self):
        stderr = self._stderr(self._SOURCE)
        self.assertNotIn('python_runner.py', stderr)
        self.assertNotIn('exec(code_object', stderr)

    def test_the_users_own_frames_are_still_there(self):
        stderr = self._stderr(self._SOURCE)
        self.assertIn('Traceback (most recent call last):', stderr)
        self.assertIn('line 7, in <module>', stderr)
        self.assertIn('line 5, in f', stderr)
        self.assertIn("NameError: name 'r' is not defined", stderr)

    def test_the_exec_scaffolding_name_is_gone(self):
        self.assertNotIn('<string>', self._stderr(self._SOURCE))


class TestFutureFlags(unittest.TestCase):
    """`from __future__ import ...` lands in the import half of the split, but
    future statements apply per compilation unit — so the body has to be
    compiled with the flags the imports declared or the feature silently
    doesn't apply to the user's code."""

    def _globals(self):
        return {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda *args, **kwargs: None,
            "_log_and_return": lambda line, value, *args, **kwargs: value,
        }

    def test_body_is_compiled_with_the_declared_future_flags(self):
        import_code, body_code = split_leading_imports("from __future__ import annotations\nx = 1\n")
        flag = __future__.annotations.compiler_flag
        self.assertTrue(import_code.co_flags & flag)
        self.assertTrue(body_code.co_flags & flag)

    def test_body_without_future_imports_gets_no_flags(self):
        _, body_code = split_leading_imports("import re\nx = 1\n")
        self.assertFalse(body_code.co_flags & __future__.annotations.compiler_flag)

    def test_postponed_annotations_actually_take_effect(self):
        """With the flag the annotation is left as a string; without it,
        resolving it raises NameError."""
        source_code = "from __future__ import annotations\ndef f(a: Undefined) -> Undefined:\n    return a\n"
        import_code, body_code = split_leading_imports(source_code)
        globals_dict = self._globals()
        exec(import_code, globals_dict)
        exec(body_code, globals_dict)

        self.assertEqual(globals_dict["f"].__annotations__, {"a": "Undefined", "return": "Undefined"})


class TestBuildNewCodeEdits(unittest.TestCase):
    """The insertion edit's text must carry the correct indentation for the
    location after `line`. When `line` is a block-header (its body is the
    deeper-indented next line), inserted code should match the body indent;
    otherwise it should match `line`'s own indent."""

    def _insert_text(self, source_code, line, expr='s.upper()', name='result'):
        edits = _build_new_code_edits(source_code, line, name, expr)
        # First edit is always the insertion at `line`; any later edits are imports.
        return edits[0]['text']

    def test_top_level_for_header_uses_body_indent(self):
        source = "strings = ['a', 'b']\nfor s in strings:\n    pass\n"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_nested_for_header_uses_body_indent(self):
        source = "def foo():\n    strings = ['a', 'b']\n    for s in strings:\n        pass\n"
        self.assertEqual(self._insert_text(source, line=3), "        result = s.upper()")

    def test_while_header_uses_body_indent(self):
        source = "i = 0\nwhile i < 3:\n    i += 1\n"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_if_header_uses_body_indent(self):
        source = "x = 1\nif x:\n    pass\n"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_def_header_uses_body_indent(self):
        source = "def foo():\n    return 1\n"
        self.assertEqual(self._insert_text(source, line=1), "    result = s.upper()")

    def test_regular_statement_keeps_own_indent(self):
        source = "def foo():\n    x = 1\n    y = 2\n"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_top_level_statement_keeps_zero_indent(self):
        source = "x = 1\ny = 2\n"
        self.assertEqual(self._insert_text(source, line=1), "result = s.upper()")

    def test_last_line_of_body_before_eof_keeps_body_indent(self):
        # Trigger on the last line of a for body with no line below.
        # Lookahead finds no next line; fallback to trigger line's own indent (4).
        source = "for s in strings:\n    x = s.upper()"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_last_line_of_body_before_dedent_keeps_body_indent(self):
        # Trigger on last for-body line; next line is dedented top-level code.
        # Next-line indent (0) is not > trigger indent (4), so stay in the loop.
        source = "for s in strings:\n    x = s.upper()\nprint('done')\n"
        self.assertEqual(self._insert_text(source, line=2), "    result = s.upper()")

    def test_for_with_single_body_statement_no_pass(self):
        # The "for loop with no pass" case: a single real body statement.
        # Iteration-variable visualizer (line=1, the for header) gets body indent.
        source = "for s in strings:\n    x = s.upper()\n"
        self.assertEqual(self._insert_text(source, line=1), "    result = s.upper()")

    def test_deeply_nested_for_header(self):
        # for at indent 8 (inside class method) — body should be 12.
        source = (
            "class C:\n"
            "    def m(self):\n"
            "        for s in strings:\n"
            "            pass\n"
        )
        self.assertEqual(self._insert_text(source, line=3), "            result = s.upper()")

    def test_tab_indentation(self):
        source = "for s in strings:\n\tpass\n"
        self.assertEqual(self._insert_text(source, line=1), "\tresult = s.upper()")

    def test_block_header_followed_by_blank_then_body(self):
        # Blank lines between header and body should be skipped during lookahead.
        source = "for s in strings:\n\n    pass\n"
        self.assertEqual(self._insert_text(source, line=1), "    result = s.upper()")

    def test_no_var_name_uses_bare_expr(self):
        # When no variable name is suggested, the bare expression is inserted
        # with the same indent rules.
        edits = _build_new_code_edits(
            "for s in strings:\n    pass\n", line=1, suggest_var_name=None, expr="s.upper()"
        )
        self.assertEqual(edits[0]['text'], "    s.upper()")


class TestBuildNewCodeEditsAddsBody(unittest.TestCase):
    """Visualizers generate bare headers; insertion supplies the `pass` body
    that makes the statement runnable, at the right depth for its position."""

    def _insert_text(self, source_code, line, expr):
        return _build_new_code_edits(source_code, line, None, expr)[0]['text']

    def test_top_level_header_gets_pass(self):
        source = "xs = [1, 2]\ny = 2\n"
        self.assertEqual(self._insert_text(source, 1, "for item in xs:"),
                         "for item in xs:\n    pass")

    def test_pass_indented_with_surrounding_block(self):
        source = "def f():\n    xs = [1, 2]\n    y = 2\n"
        self.assertEqual(self._insert_text(source, 2, "for item in xs:"),
                         "    for item in xs:\n        pass")

    def test_nested_header_gets_deeper_pass(self):
        source = "xs = [1, 2]\ny = 2\n"
        self.assertEqual(
            self._insert_text(source, 1, "for i, item in enumerate(xs):\n    if item > 1:"),
            "for i, item in enumerate(xs):\n    if item > 1:\n        pass")

    def test_expression_gets_no_body(self):
        source = "xs = [1, 2]\ny = 2\n"
        self.assertEqual(self._insert_text(source, 1, "[x for x in xs]"),
                         "[x for x in xs]")


class TestBuildNewCodeEditsReportsHeaderLines(unittest.TestCase):
    """The editor links the header and leaves the body to the user, so the
    insertion edit says how many of its lines are header."""

    def _edit(self, expr, name=None):
        return _build_new_code_edits("xs = [1, 2]\ny = 2\n", 1, name, expr)[0]

    def test_expression_is_one_line(self):
        self.assertEqual(self._edit("[x for x in xs]", "picked")['headerLines'], 1)

    def test_single_line_header(self):
        self.assertEqual(self._edit("for item in xs:")['headerLines'], 1)

    def test_nested_header_counts_both_lines(self):
        edit = self._edit("for i, item in enumerate(xs):\n    if item > 1:")
        self.assertEqual(edit['headerLines'], 2)
        self.assertEqual(len(edit['text'].split('\n')), 3)

    def test_the_generated_line_is_the_only_edit(self):
        # Whatever else the code needs -- an import it can't run without -- is
        # the editor's to place, since only the editor knows the file as it
        # stands now.
        edits = _build_new_code_edits("xs = [1, 2]\n", 1, "found",
                                      "re.findall(r'a', s)")
        self.assertEqual(len(edits), 1)


class TestNewCodeConfig(unittest.TestCase):
    """A visualizer can send the columns a new line opens with: they land as
    a trailing `#%click` comment on the statement."""

    def test_the_comment_trails_the_statement(self):
        edits = _build_new_code_edits("xs = [1, 2]\n", 1, "grouped", "group(xs)",
                                      config=['$k', 'len($v)'])
        self.assertEqual(edits, [{
            'type': 'insert', 'afterLine': 1,
            'text': 'grouped = group(xs)  ' + format_config_comment(['$k', 'len($v)']),
            'headerLines': 1}])

    def test_the_comment_shares_the_statements_line_when_indented(self):
        edits = _build_new_code_edits("if True:\n    xs = [1]\n", 2, "g", "f(xs)",
                                      config=['$'])
        self.assertEqual(edits[0]['text'],
                         '    g = f(xs)  ' + format_config_comment(['$']))

    def test_no_config_means_no_comment(self):
        edits = _build_new_code_edits("xs = [1]\n", 1, "g", "f(xs)")
        self.assertEqual(edits[0]['text'], 'g = f(xs)')

    def test_the_command_carries_it_out(self):
        dicts = _commands_to_dicts([('g', 'f(xs)', (), ['$'])], line=1,
                                   idx_in_line=0, model=None, source_code="xs = [1]\n")
        self.assertEqual(dicts[0]['edits'][0]['text'],
                         'g = f(xs)  ' + format_config_comment(['$']))
        self.assertEqual(dicts[0]['imports'], [])


class TestNewCodeImports(unittest.TestCase):
    """A visualizer says what its code needs imported. The runner carries that
    declaration out on the wire; it never reads the code to guess, and it never
    decides whether the file already has it."""

    def _dicts(self, command, source_code="s = 'a'\n"):
        return _commands_to_dicts([command], line=1, idx_in_line=0, model=None,
                                  source_code=source_code)

    def test_a_command_carries_what_it_declared(self):
        dicts = self._dicts(('found', "re.findall(r'a', s)", ('import re',)))
        self.assertEqual(dicts[0]['imports'], ['import re'])

    def test_a_command_declaring_nothing_needs_nothing(self):
        self.assertEqual(self._dicts(('picked', 'xs[1:]'))[0]['imports'], [])

    def test_the_runner_reads_the_declaration_and_not_the_code(self):
        # `re.` in the text says nothing on its own: the visualizer that wrote
        # it is what knows whether the module is really being used.
        dicts = self._dicts(('found', "re.findall(r'a', s)"))
        self.assertEqual(dicts[0]['imports'], [])
        self.assertEqual(len(dicts[0]['edits']), 1)

    def test_an_import_with_no_line_under_it_is_still_new_code(self):
        # A nested action keeps its code in the visualizer rather than the
        # file, so there is nothing to insert -- but the file still has to be
        # able to run it. The import is the whole edit.
        dicts = self._dicts(AddImports(imports=('import re',)))
        self.assertEqual(dicts[0]['type'], 'NewCode')
        self.assertEqual(dicts[0]['edits'], [])
        self.assertEqual(dicts[0]['imports'], ['import re'])
        self.assertEqual(dicts[0]['triggerLine'], 1)

    def test_an_import_command_with_nothing_to_add_is_not_sent(self):
        self.assertEqual(self._dicts(AddImports(imports=())), [])


@dataclass
class _FakeChangeCmd:
    """Stand-in for a dataclass command (e.g. ChangeSelectedText)."""
    expression: str
    suggested_var_name: Optional[str] = None


class TestCommandsToDicts(unittest.TestCase):
    """`_commands_to_dicts` converts visualizer commands to wire dicts."""

    def test_newcode_dedups_without_storing_concrete_name_in_model(self):
        # Source already binds str1, so a fresh `str1 = ...` must become `str2`.
        source = "str1 = open('f').read()\nstr1 = str1.upper()\n"
        model = {'linked_action': 'find_or_map'}
        dicts = _commands_to_dicts(
            [('str1', "str1.replace('a', 'b')")],
            line=2, idx_in_line=0, model=model, source_code=source,
        )
        self.assertEqual(len(dicts), 1)
        self.assertEqual(dicts[0]['type'], 'NewCode')
        # The inserted line uses the de-duplicated name.
        self.assertEqual(dicts[0]['edits'][0]['text'], "str2 = str1.replace('a', 'b')")
        self.assertNotIn('linked_prefix', model)

    def test_newcode_increments_past_existing_generated_names(self):
        # str1 and str2 already present -> next available is str3.
        source = "str1 = 'x'\nstr2 = 'y'\n"
        model = {'linked_action': 'find_or_map'}
        dicts = _commands_to_dicts(
            [('str1', "str1 + str2")],
            line=2, idx_in_line=0, model=model, source_code=source,
        )
        self.assertEqual(dicts[0]['edits'][0]['text'], "str3 = str1 + str2")
        self.assertNotIn('linked_prefix', model)

    def test_newcode_no_var_name_leaves_model_untouched(self):
        # Bare-expression insert (no assignment) must not touch linked_prefix.
        model = {'linked_action': 'loop'}
        dicts = _commands_to_dicts(
            [(None, "print(x)")],
            line=1, idx_in_line=0, model=model, source_code="x = 1\n",
        )
        self.assertEqual(dicts[0]['edits'][0]['text'], "print(x)")
        self.assertNotIn('linked_prefix', model)

    def test_dataclass_command_gets_trigger_identity(self):
        # Non-tuple commands must carry the emitting visualizer's identity so
        # the editor can route the update to that visualizer's own linked line.
        dicts = _commands_to_dicts(
            [_FakeChangeCmd(
                expression="str1.upper()",
                suggested_var_name='str2_upper',
            )],
            line=5, idx_in_line=1, model=None, source_code="",
        )
        self.assertEqual(len(dicts), 1)
        cmd = dicts[0]
        self.assertEqual(cmd['type'], '_FakeChangeCmd')
        self.assertEqual(cmd['expression'], "str1.upper()")
        self.assertEqual(cmd['suggested_var_name'], 'str2_upper')
        self.assertEqual(cmd['triggerLine'], 5)
        self.assertEqual(cmd['triggerVisIndex'], 1)


class _StaticVisStub:
    """Minimal static visualizer module: visualize(value) -> str."""
    def can_visualize(self, value):
        return True

    def visualize(self, value):
        return f'<b>{value}</b>'


class TestLogValueForwardsVarAndExp(unittest.TestCase):
    """log_value must pass var_and_exp into visualize so top-level generic
    values (e.g. stop_idx = 33) get an snc-py-exps drag handle. A generic
    visualizer has no interactions in either size, so its whole area is the
    handle; the interactive visualizers self-wrap only when small."""

    def _log_html(self, value, var_and_exp=None, focused_line=None):
        buf = io.StringIO()
        old_out = python_runner._stream_out
        old_counter = python_runner._run_models
        old_models = python_runner.models_and_events
        old_focused = python_runner._focused_line
        try:
            python_runner._stream_out = buf
            python_runner._run_models = {}
            python_runner.models_and_events = []
            python_runner._focused_line = focused_line
            log_value(1, value, var_and_exp=var_and_exp)
        finally:
            python_runner._stream_out = old_out
            python_runner._run_models = old_counter
            python_runner.models_and_events = old_models
            python_runner._focused_line = old_focused

        msgs = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
        return next(m['item'] for m in msgs if m.get('type') == 'item')['html']

    def test_log_value_generic_int_emits_snc_py_exp(self):
        html_out = self._log_html(33, var_and_exp=('stop_idx', 'stop_idx'))
        self.assertIn(exp_attr('stop_idx'), html_out)
        self.assertIn('draggable="true"', html_out)
        self.assertIn('class="py-exp-grab"', html_out)
        self.assertIn('33', html_out)

    def test_log_value_generic_int_emits_snc_py_exp_when_small(self):
        # Another line is focused, so line 1 renders small.
        html_out = self._log_html(33, var_and_exp=('stop_idx', 'stop_idx'), focused_line=2)
        self.assertIn(exp_attr('stop_idx'), html_out)
        self.assertIn('class="py-exp-grab"', html_out)

    def test_log_value_without_var_and_exp_has_no_snc_py_exp(self):
        html_out = self._log_html(33)
        self.assertNotIn('snc-py-exps', html_out)
        self.assertIn('33', html_out)


class TestGenericVisualizerDrag(unittest.TestCase):
    """The generic/static visualizers should wrap their output in a draggable
    snc-py-exps grab span when given an access-path expression via var_and_exp,
    so nested (non-interactive) values are draggable to extract."""

    def test_generic_wraps_with_py_exp_when_var_and_exp_given(self):
        out = GenericVisualizer.visualize(
            42, None, None, None, var_and_exp=(None, 'x[0]'))
        self.assertIn(exp_attr('x[0]'), out)
        self.assertIn('draggable="true"', out)
        self.assertIn('class="py-exp-grab"', out)
        self.assertIn('42', out)

    def test_generic_no_wrap_without_var_and_exp(self):
        out = GenericVisualizer.visualize(42, None, None, None)
        self.assertNotIn('snc-py-exps', out)
        self.assertNotIn('py-exp-grab', out)
        self.assertEqual(out, '<span class="snc-generic-visualizer">42</span>')

    def test_generic_wraps_in_small_mode_too(self):
        out = GenericVisualizer.visualize(
            42, None, None, None, small=True, var_and_exp=(None, 'x[0]'))
        self.assertIn(exp_attr('x[0]'), out)
        self.assertIn('class="py-exp-grab"', out)

    def test_generic_escapes_expression_and_value(self):
        out = GenericVisualizer.visualize(
            '<a>', None, None, None, var_and_exp=(None, 'd["<k>"]'))
        # Expression is HTML-escaped inside the attribute.
        self.assertIn(exp_attr('d["<k>"]'), out)
        # repr value is escaped (note repr adds quotes).
        self.assertIn('&lt;a&gt;', out)
        self.assertNotIn('<a>', out)

    def test_static_visualizer_wraps_with_py_exp(self):
        vis = VisualizerOfStaticVisualizer(_StaticVisStub())
        out = vis.visualize(7, None, None, None, var_and_exp=(None, 'items[2]'))
        self.assertIn(exp_attr('items[2]'), out)
        self.assertIn('draggable="true"', out)
        self.assertIn('class="py-exp-grab"', out)
        # Inner static-visualizer output is preserved.
        self.assertIn('<b>7</b>', out)

    def test_static_visualizer_no_wrap_without_var_and_exp(self):
        vis = VisualizerOfStaticVisualizer(_StaticVisStub())
        out = vis.visualize(7, None, None, None)
        self.assertNotIn('snc-py-exps', out)
        self.assertEqual(out, '<b>7</b>')


class TestUrlCacheAcrossRuns(unittest.TestCase):
    """The network read cache has to see through the source transform: the
    logging wrappers must not hide the user's line from the cache key."""

    def setUp(self):
        self.fetches = []

        def fake_urlopen(url, *args, **kwargs):
            self.fetches.append(url)
            return io.BytesIO(b'weather report')

        original = urllib.request.urlopen
        urllib.request.urlopen = fake_urlopen
        self.addCleanup(lambda: setattr(urllib.request, 'urlopen', original))

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        python_runner._file_path = os.path.join(tmp.name, 'weather.py')
        self.addCleanup(lambda: setattr(python_runner, '_file_path', ''))
        self.addCleanup(lambda: setattr(python_runner, '_source_code', ''))

        self.addCleanup(install_url_cache())
        self.assertIsNot(urllib.request.urlopen, fake_urlopen, 'cache did not install')

    def _run(self, source_code):
        """Transform and execute source_code the way a worker run does."""
        python_runner._source_code = source_code
        code_object = compile(transform_code_to_ast(source_code), filename='<string>', mode='exec')
        globals_dict = {
            '__name__': '__main__',
            '__file__': '<string>',
            '_log_value': lambda *a, **k: None,
            '_log_and_return': lambda line, value, *a, **k: value,
        }
        exec(code_object, globals_dict)
        return globals_dict

    def test_rerunning_unchanged_code_does_not_refetch(self):
        source = (
            'import urllib.request\n'
            'str1 = urllib.request.urlopen("https://example.com/report.txt").read().decode()\n'
        )
        self.assertEqual(self._run(source)['str1'], 'weather report')
        self.assertEqual(self._run(source)['str1'], 'weather report')
        self.assertEqual(len(self.fetches), 1)

    def test_editing_the_line_does_not_refetch(self):
        # The entry is keyed on the URL alone, so edits elsewhere on the line
        # leave it valid.
        source = (
            'import urllib.request\n'
            'str1 = urllib.request.urlopen("https://example.com/report.txt").read().decode()\n'
        )
        self._run(source)
        edited = source.replace('str1', 'text')
        self.assertEqual(self._run(edited)['text'], 'weather report')
        self.assertEqual(len(self.fetches), 1)

    def test_the_cache_lands_beside_the_edited_file(self):
        self._run('import urllib.request\n'
                  'str1 = urllib.request.urlopen("https://example.com/report.txt").read()\n')
        cache_dir = os.path.join(os.path.dirname(python_runner._file_path), url_cache.CACHE_DIR_NAME)
        self.assertTrue(any(f.endswith('.body') for f in os.listdir(cache_dir)))




class TestSourceSpan(unittest.TestCase):
    """Where the expression a visualizer is showing sits in the source, so a
    visualizer that can rewrite it (the list visualizer's Sort) has something
    exact to rewrite. Only the sites where the visualized value IS an
    expression written on the line hand one over."""

    def spans(self, source_code):
        """{line: source_span} for every _log_value the transform emits."""
        spans = {}

        def record(line, value, site=0, eval_in_scope=None, var_and_exp=None,
                   source_span=None):
            spans[line] = source_span

        globals_dict = {
            **python_runner._runtime_hooks(),
            '__name__': '__main__',
            '_log_value': record,
            '_log_and_return': (lambda line, value, *a, **k: value),
        }
        exec(compile(transform_code_to_ast(source_code), '<test>', 'exec'),
             globals_dict)
        return spans

    def text_at(self, source_code, span):
        return python_runner._span_text(span)[0]

    def test_an_assignments_right_hand_side_is_rewritable(self):
        source = 'data = [3, 1, 2]\n'
        span = self.spans(source)[1]
        self.assertEqual(span, (1, 7, 1, 16))

    def test_a_bare_expression_statement_is(self):
        self.assertEqual(self.spans('[3, 1, 2]\n')[1], (1, 0, 1, 9))

    def test_a_return_covers_the_value_and_not_the_keyword(self):
        source = 'def f():\n    return [3, 1, 2]\nf()\n'
        self.assertEqual(self.spans(source)[2], (2, 11, 2, 20))

    def test_a_multi_line_expression_spans_to_its_end(self):
        source = 'data = [\n    3,\n    1,\n]\n'
        self.assertEqual(self.spans(source)[1], (1, 7, 4, 1))

    def test_a_loop_variable_has_no_expression_to_rewrite(self):
        # It is bound by the statement rather than written on it.
        source = 'rows = [[1], [2]]\nfor row in rows:\n    pass\n'
        self.assertIsNone(self.spans(source)[2])

    def test_an_augmented_assignment_has_none(self):
        # `node.value` there is the increment, not the visualized value.
        source = 'x = 1\nx += 2\n'
        self.assertIsNone(self.spans(source)[2])

    def test_an_if_test_has_none(self):
        # Nothing is rebound, so a rewrite would change nothing downstream.
        source = 'xs = [1]\nif xs:\n    pass\n'
        self.assertIsNone(self.spans(source)[2])

    def test_a_tuple_target_assignment_has_none(self):
        # No one of its names holds the value logged for the line.
        self.assertIsNone(self.spans('a, b = 1, 2\n')[1])


class TestSpanText(unittest.TestCase):
    """The span with the text it covers put in front of it."""

    def setUp(self):
        self.old_source = python_runner._source_code

    def tearDown(self):
        python_runner._source_code = self.old_source

    def text(self, source_code, span):
        python_runner._source_code = source_code
        got = python_runner._span_text(span)
        return got if got is None else got[0]

    def test_it_reads_the_expression_off_the_line(self):
        self.assertEqual(self.text('data = [3, 1, 2]\n', (1, 7, 1, 16)),
                         '[3, 1, 2]')

    def test_a_multi_line_expression_comes_back_whole(self):
        self.assertEqual(self.text('data = [\n    3,\n]\n', (1, 7, 3, 1)),
                         '[\n    3,\n]')

    def test_the_span_rides_along_unchanged(self):
        python_runner._source_code = 'data = [3, 1, 2]\n'
        self.assertEqual(python_runner._span_text((1, 7, 1, 16)),
                         ('[3, 1, 2]', 1, 7, 1, 16))

    def test_offsets_count_utf8_bytes_the_way_the_parser_does(self):
        # An accented name ahead of the expression pushes the byte offset past
        # the character one; slicing in characters would cut mid-expression.
        import ast
        source = 'café = [3, 1, 2]\n'
        span = ast.parse(source).body[0].value
        self.assertEqual(
            self.text(source, (span.lineno, span.col_offset,
                               span.end_lineno, span.end_col_offset)),
            '[3, 1, 2]')

    def test_nothing_to_read_reads_nothing(self):
        self.assertIsNone(self.text('data = 1\n', None))

    def test_a_line_that_is_no_longer_there_reads_nothing(self):
        self.assertIsNone(self.text('data = 1\n', (99, 0, 99, 3)))


class TestSourceSig(unittest.TestCase):
    """What counts as the same source for reusing a cached model."""

    class _Plain:
        pass

    class _Canonical:
        @staticmethod
        def canonical_source_expr(expr):
            return expr.removeprefix('sorted(').removesuffix(')')

    def test_a_visualizer_with_nothing_to_say_keeps_the_expression(self):
        self.assertEqual(
            python_runner._source_sig(self._Plain(), (None, 'sorted(xs)')),
            [None, 'sorted(xs)'])

    def test_one_that_rewrites_its_own_line_says_which_part_is_incidental(self):
        self.assertEqual(
            python_runner._source_sig(self._Canonical(), (None, 'sorted(xs)')),
            [None, 'xs'])

    def test_a_rename_is_still_a_different_source(self):
        self.assertNotEqual(
            python_runner._source_sig(self._Canonical(), ('x', 'x')),
            python_runner._source_sig(self._Canonical(), ('y', 'y')))

    def test_no_expression_at_all_signs_as_nothing(self):
        self.assertIsNone(python_runner._source_sig(self._Plain(), None))


class TestSourceSpanReachesTheVisualizer(unittest.TestCase):
    """Offered to the visualizers that name the parameter, and to no others."""

    class _Wants:
        def can_visualize(self, value):
            return True

        def init_model(self, value, get_visualizer, eval_in_scope=None,
                       var_and_exp=None):
            return {}

        def visualize(self, value, model, get_visualizer, eval_in_scope,
                      max_width=None, max_height=None, small=False,
                      var_and_exp=None, source_span=None):
            return f'<i>{source_span}</i>'

    class _DoesNot:
        def can_visualize(self, value):
            return True

        def init_model(self, value, get_visualizer, eval_in_scope=None,
                       var_and_exp=None):
            return {}

        def visualize(self, value, model, get_visualizer, eval_in_scope,
                      max_width=None, max_height=None, small=False,
                      var_and_exp=None):
            return '<i>no span asked for</i>'

    def html(self, vis, source_span):
        buf = io.StringIO()
        saved = (python_runner._stream_out, python_runner._run_models,
                 python_runner.models_and_events, python_runner._source_code,
                 python_runner._visualizers)
        try:
            python_runner._stream_out = buf
            python_runner._run_models = {}
            python_runner.models_and_events = []
            python_runner._source_code = 'data = [3, 1, 2]\n'
            python_runner._visualizers = lambda: [vis]
            log_value(1, [3, 1, 2], var_and_exp=('data', 'data'),
                      source_span=source_span)
        finally:
            (python_runner._stream_out, python_runner._run_models,
             python_runner.models_and_events, python_runner._source_code,
             python_runner._visualizers) = saved
        msgs = [json.loads(line) for line in buf.getvalue().splitlines()
                if line.strip()]
        return next(m['item'] for m in msgs if m.get('type') == 'item')['html']

    def test_one_that_asks_is_handed_the_text_and_the_span(self):
        self.assertIn("('[3, 1, 2]', 1, 7, 1, 16)",
                      self.html(self._Wants(), (1, 7, 1, 16)))

    def test_a_site_with_nothing_to_rewrite_hands_over_nothing(self):
        self.assertIn('None', self.html(self._Wants(), None))

    def test_one_that_does_not_ask_still_renders(self):
        self.assertIn('no span asked for',
                      self.html(self._DoesNot(), (1, 7, 1, 16)))


class TestConfigComment(unittest.TestCase):
    """A visualizer's saved config lives in a trailing `#%click` comment on its
    line. The runner reads it for the visualizer and, when the visualizer
    saves, asks the editor to rewrite it."""

    class _Vis:
        """Is handed its config at init; saves on any event."""

        def can_visualize(self, value):
            return True

        def init_model(self, value, get_visualizer, eval_in_scope=None,
                       var_and_exp=None, slots_config=None, config_path=None):
            return {'loaded': slots_config, 'path': config_path, 'inits': 1}

        def update(self, event, var_and_exp, model, value, get_visualizer=None,
                   eval_in_scope=None):
            save_slots_at_path([], ['$.x'])
            return model, []

        def visualize(self, value, model, get_visualizer, eval_in_scope,
                      max_width=None, max_height=None, small=False,
                      var_and_exp=None):
            return '<i>vis</i>'

    def _log(self, source, line, models_and_events=None):
        buf = io.StringIO()
        saved = (python_runner._stream_out, python_runner._run_models,
                 python_runner.models_and_events, python_runner._source_code,
                 python_runner._visualizers)
        try:
            python_runner._stream_out = buf
            python_runner._run_models = {}
            python_runner.models_and_events = models_and_events or []
            python_runner._source_code = source
            python_runner._visualizers = lambda: [self._Vis()]
            log_value(line, [1], var_and_exp=('xs', 'xs'))
        finally:
            (python_runner._stream_out, python_runner._run_models,
             python_runner.models_and_events, python_runner._source_code,
             python_runner._visualizers) = saved
        msgs = [json.loads(l) for l in buf.getvalue().splitlines() if l.strip()]
        self._last_msgs = msgs
        item = next(m['item'] for m in msgs if m.get('type') == 'item')
        cmds = item.get('commands', [])
        return item, cmds

    SRC = 'xs = [1]  #%click ["$.a"]\n'

    def test_the_comment_is_the_visualizers_config(self):
        item, cmds = self._log(self.SRC, 1)
        self.assertEqual(item['model']['loaded'], ['$.a'])
        self.assertEqual(item['model']['path'], [])
        self.assertEqual(item['model']['_config_sig'], config_sig(['$.a']))
        self.assertEqual(cmds, [])

    def test_a_line_with_no_comment_has_no_config(self):
        item, cmds = self._log('xs = [1]\n', 1)
        self.assertIsNone(item['model']['loaded'])
        self.assertEqual(item['model']['_config_sig'], config_sig(None))
        self.assertEqual(cmds, [])

    def test_a_save_asks_the_editor_to_rewrite_the_comment(self):
        item, _ = self._log(self.SRC, 1)
        cached = {'line': 1, 'visIndex': 0, 'model': item['model'],
                  'events': [{'pythonEventStr': 'X', 'eventJSON': {}}]}
        item, cmds = self._log(self.SRC, 1, [cached])
        expected = [{'expr': '$.x'}]
        self.assertEqual(cmds, [{
            'type': 'SetConfigComment',
            'comment': format_config_comment(expected),
            'triggerLine': 1, 'triggerVisIndex': 0}])
        # The model already reflects what the comment will say.
        self.assertEqual(item['model']['_config_sig'], config_sig(expected))

    def test_commands_ride_on_the_item_that_answered_the_event(self):
        # One message, not two: the item retires the event from the editor's
        # queue, and a run superseded between an item and a trailing command
        # message would lose the command with the event already retired.
        item, _ = self._log(self.SRC, 1)
        cached = {'line': 1, 'visIndex': 0, 'model': item['model'],
                  'events': [{'id': 7, 'pythonEventStr': 'X', 'eventJSON': {}}]}
        item, cmds = self._log(self.SRC, 1, [cached])
        self.assertEqual([m['type'] for m in self._last_msgs], ['item'])
        self.assertEqual(item['handledEventIds'], [7])
        self.assertEqual([c['type'] for c in cmds], ['SetConfigComment'])

    def test_a_model_survives_a_rerun_while_the_comment_is_what_it_reflects(self):
        item, _ = self._log(self.SRC, 1)
        model = dict(item['model'], inits=2)
        cached = {'line': 1, 'visIndex': 0, 'model': model}
        item, _ = self._log(self.SRC, 1, [cached])
        self.assertEqual(item['model']['inits'], 2)

    def test_a_hand_edited_comment_rebuilds_the_model(self):
        item, _ = self._log(self.SRC, 1)
        model = dict(item['model'], inits=2)
        cached = {'line': 1, 'visIndex': 0, 'model': model}
        edited = 'xs = [1]  #%click ["$.b"]\n'
        item, _ = self._log(edited, 1, [cached])
        self.assertEqual(item['model']['inits'], 1)
        self.assertEqual(item['model']['loaded'], ['$.b'])

    def test_the_config_does_not_leak_to_the_next_line(self):
        src = 'xs = [1]  #%click ["$.a"]\nys = [2]\n'
        item, _ = self._log(src, 2)
        self.assertIsNone(item['model']['loaded'])


class TestProgramIO(unittest.TestCase):
    """The user program's stdout/stderr stream to the editor, and its stdin is
    replayed from the console document rather than read from a live pipe."""

    def _globals(self, logged):
        return {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
            "_log_and_return": lambda line, value, *a, **k: (logged.append((line, value)), value)[1],
        }

    def _run(self, source_code, stdin_text='', stdin_eof=True, **kwargs):
        """Run through the checkpoint 1 path; returns (result, messages, logged)."""
        logged = []
        import_code, body_code = split_leading_imports(source_code)
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *a, **k: logged.append((line, value))
        try:
            with capture_stream_messages() as msgs:
                result = execute_code(body_code, self._globals(logged), import_code=import_code,
                                      stdin_text=stdin_text, stdin_eof=stdin_eof, **kwargs)
        finally:
            python_runner.log_value = real_log_value
        return result, msgs, logged

    def test_print_reaches_the_editor_as_a_stdout_chunk(self):
        _, msgs, _ = self._run("print('hi')\n")
        self.assertEqual(msgs.text_of('stdout'), 'hi\n')

    def test_the_result_no_longer_carries_the_output(self):
        # It streams instead; leaving a copy in the result would double-render.
        result, _, _ = self._run("print('hi')\n")
        self.assertEqual(result["stdout"], '')
        self.assertEqual(result["stderr"], '')

    def test_input_is_replayed_from_the_recorded_stdin(self):
        _, _, logged = self._run("name = input('Name? ')\n", stdin_text='Brian\n')
        self.assertIn('Brian', [value for _, value in logged])

    def test_prompts_and_output_carry_the_offset_they_were_written_at(self):
        _, msgs, _ = self._run(
            "a = input('Name? ')\nb = input('Age? ')\nprint('hi', a, b)\n",
            stdin_text='Brian\n30\n')
        self.assertEqual(msgs.output(), [
            ('stdout', 'Name? ', 0),
            ('stdout', 'Age? ', 6),
            ('stdout', 'hi Brian 30\n', 9),
        ])

    def test_the_result_reports_how_much_stdin_was_consumed(self):
        result, _, _ = self._run("input()\n", stdin_text='Brian\n30\n')
        self.assertEqual(result["stdinConsumed"], 6)

    def test_stderr_is_tagged_separately_from_stdout(self):
        _, msgs, _ = self._run("import sys\nprint('out')\nprint('err', file=sys.stderr)\n")
        self.assertEqual(msgs.text_of('stdout'), 'out\n')
        self.assertEqual(msgs.text_of('stderr'), 'err\n')

    def test_output_interleaves_across_the_two_streams(self):
        _, msgs, _ = self._run(
            "import sys\nprint('a')\nprint('b', file=sys.stderr)\nprint('c')\n")
        self.assertEqual([(stream, text) for stream, text, _ in msgs.output()],
                         [('stdout', 'a\n'), ('stderr', 'b\n'), ('stdout', 'c\n')])


class TestStarvedRuns(unittest.TestCase):
    """A read past the end of an unterminated stdin document ends the run
    waiting for the user, not in an error."""

    _SOURCE = "a = input('Name? ')\nb = 2\n"

    def _run(self, source_code, stdin_text='', stdin_eof=False):
        logged = []
        import_code, body_code = split_leading_imports(source_code)
        globals_dict = {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda line, value, *a, **k: logged.append((line, value)),
            "_log_and_return": lambda line, value, *a, **k: (logged.append((line, value)), value)[1],
        }
        real_log_value = python_runner.log_value
        python_runner.log_value = lambda line, value, *a, **k: logged.append((line, value))
        try:
            with capture_stream_messages() as msgs:
                result = execute_code(body_code, globals_dict, import_code=import_code,
                                      stdin_text=stdin_text, stdin_eof=stdin_eof)
        finally:
            python_runner.log_value = real_log_value
        return result, msgs, logged

    def test_the_run_reports_that_it_is_awaiting_input(self):
        result, _, _ = self._run(self._SOURCE)
        self.assertTrue(result["awaitingInput"])
        self.assertEqual(result["awaitingKind"], 'line')

    def test_waiting_is_not_a_failure(self):
        result, _, _ = self._run(self._SOURCE)
        self.assertEqual(result["exitCode"], 0)
        self.assertFalse(result["syntaxError"])

    def test_no_red_error_item_is_logged(self):
        _, _, logged = self._run(self._SOURCE)
        self.assertEqual([v for _, v in logged if isinstance(v, UncaughtError)], [])

    def test_no_traceback_is_printed(self):
        _, msgs, _ = self._run(self._SOURCE)
        self.assertEqual(msgs.text_of('stderr'), '')

    def test_the_prompt_still_reaches_the_editor(self):
        _, msgs, _ = self._run(self._SOURCE)
        self.assertEqual(msgs.text_of('stdout'), 'Name? ')

    def test_statements_after_the_starved_read_do_not_run(self):
        _, _, logged = self._run(self._SOURCE)
        self.assertNotIn(2, [value for _, value in logged])

    def test_earlier_statements_still_visualize(self):
        _, _, logged = self._run("x = 1\ny = input()\n")
        self.assertIn(1, [value for _, value in logged])

    def test_a_read_to_end_of_stream_asks_for_eof(self):
        result, _, _ = self._run("import sys\ntext = sys.stdin.read()\n", stdin_text='a\n')
        self.assertEqual(result["awaitingKind"], 'eof')

    def test_ending_the_stream_lets_a_read_to_end_complete(self):
        result, _, logged = self._run("import sys\ntext = sys.stdin.read()\n",
                                      stdin_text='a\n', stdin_eof=True)
        self.assertNotIn("awaitingInput", result)
        self.assertIn('a\n', [value for _, value in logged])

    def test_a_user_except_exception_cannot_swallow_the_wait(self):
        result, _, _ = self._run("try:\n    a = input()\nexcept Exception:\n    a = 'swallowed'\n")
        self.assertTrue(result["awaitingInput"])

    def test_reading_past_a_stream_that_did_end_is_an_ordinary_eof_error(self):
        # Once the user marks the end, `input()` failing is the program's bug
        # and belongs in red like any other exception.
        result, _, logged = self._run("a = input()\n", stdin_text='', stdin_eof=True)
        self.assertNotIn("awaitingInput", result)
        self.assertEqual(result["exitCode"], 1)
        self.assertTrue(any(isinstance(v, UncaughtError) and isinstance(v.exception, EOFError)
                            for _, v in logged))


class TestCheckpointsAgreeOnOutput(unittest.TestCase):
    """A file whose imports print must look the same whichever pool served it.

    Checkpoint 2 runs the imports during pre-warm, before there's a run to
    attribute their output to, so it holds the chunks and replays them ahead of
    the body's. The module below prints when it is imported, which is the only
    way to get output out of the import phase.
    """

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.mkdtemp()
        pathlib.Path(cls._dir, 'snc_noisy_import.py').write_text("print('from imports')\n")
        sys.path.insert(0, cls._dir)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls._dir)

    _SOURCE = "import snc_noisy_import\nprint('from body')\n"

    def setUp(self):
        # Each run has to import for real; a cached module wouldn't print again.
        sys.modules.pop('snc_noisy_import', None)

    def _globals(self):
        return {
            "__name__": "__main__",
            "__file__": "<string>",
            "_log_value": lambda line, value, *a, **k: None,
            "_log_and_return": lambda line, value, *a, **k: value,
        }

    def _checkpoint1(self):
        import_code, body_code = split_leading_imports(self._SOURCE)
        with capture_stream_messages() as msgs:
            execute_code(body_code, self._globals(), import_code=import_code)
        return msgs.output()

    def _checkpoint2(self):
        import_code, body_code = split_leading_imports(self._SOURCE)
        globals_dict = self._globals()
        held = []
        import_streams = std_streams.StdStreams('', True, lambda *chunk: held.append(chunk))
        with import_streams.installed():
            exec(import_code, globals_dict)
        with capture_stream_messages() as msgs:
            execute_code(body_code, globals_dict, replay_output=held)
        return msgs.output()

    def test_the_import_really_does_print(self):
        # Guards the fixture: without this the two paths could agree trivially.
        self.assertIn('from imports', ''.join(t for _, t, _ in self._checkpoint1()))

    def test_import_output_is_not_dropped_by_checkpoint_2(self):
        self.assertIn('from imports', ''.join(t for _, t, _ in self._checkpoint2()))

    def test_both_checkpoints_produce_the_same_transcript(self):
        first = ''.join(t for _, t, _ in self._checkpoint1())
        self.setUp()
        self.assertEqual(first, ''.join(t for _, t, _ in self._checkpoint2()))


class TestImportsMatch(unittest.TestCase):
    """Whether a worker warmed with one program's imports may serve another.
    Editing a line of the body is the common case and must stay a match --
    that is the whole reason a warmed worker survives a keystroke."""

    def test_a_body_edit_is_a_match(self):
        self.assertTrue(imports_match("import re\nx = 1\n", "import re\nx = 2\n"))

    def test_a_body_edit_that_adds_lines_is_a_match(self):
        self.assertTrue(imports_match("import re\nx = 1\n", "import re\nx = 1\ny = x + 1\n"))

    def test_an_added_import_is_not_a_match(self):
        self.assertFalse(imports_match("import re\nx = 1\n", "import re\nimport os\nx = 1\n"))

    def test_a_removed_import_is_not_a_match(self):
        self.assertFalse(imports_match("import re\nimport os\nx = 1\n", "import re\nx = 1\n"))

    def test_a_renamed_alias_is_not_a_match(self):
        self.assertFalse(imports_match("import re as r\nx = 1\n", "import re as e\nx = 1\n"))

    def test_a_from_import_is_compared_by_what_it_binds(self):
        self.assertFalse(imports_match("from os import path\n", "from os import sep\n"))
        self.assertTrue(imports_match("from os import path\nx = 1\n", "from os import path\nx = 2\n"))

    def test_comments_and_blank_lines_among_the_imports_do_not_count(self):
        # Nothing executable changed, so the warmed globals are still correct.
        self.assertTrue(imports_match(
            "import re\nimport os\nx = 1\n",
            "import re\n# pull in the os module\n\nimport os\nx = 1\n"))

    def test_an_import_below_the_body_is_not_part_of_the_prefix(self):
        # Only leading imports are pre-executed, so a later one is body code
        # and editing around it must not invalidate the worker.
        self.assertTrue(imports_match(
            "import re\nx = 1\nimport os\n", "import re\nx = 2\nimport os\n"))

    def test_a_changed_module_docstring_is_not_a_match(self):
        # The docstring is executed in the import half, so it has to agree.
        self.assertFalse(imports_match('"""one"""\nimport re\n', '"""two"""\nimport re\n'))

    def test_unparseable_code_never_matches(self):
        # The caller should go report the syntax error, not reuse globals.
        self.assertFalse(imports_match("import re\nx = 1\n", "import re\nx = (\n"))
        self.assertFalse(imports_match("import re\nx = (\n", "import re\nx = (\n"))


class TestPoolWorkerCheckpoint2(unittest.TestCase):
    """A checkpoint 2 worker pre-executes one program's imports, then is asked
    to run whatever the editor has by the time a run arrives. It may reuse the
    warmed globals only when the edit left the leading imports alone."""

    _RUNNER = os.path.join(os.path.dirname(os.path.abspath(python_runner.__file__)), 'python_runner.py')

    @classmethod
    def setUpClass(cls):
        cls._dir = tempfile.mkdtemp()
        pathlib.Path(cls._dir, 'snc_chatty_import.py').write_text("print('from imports')\n")

    def _worker(self):
        env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONHASHSEED': '1234567'}
        env['PYTHONPATH'] = self._dir + os.pathsep + env.get('PYTHONPATH', '')
        return subprocess.Popen(
            [sys.executable, self._RUNNER, '--pool-worker', os.getcwd()],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, text=True)

    def _messages_until(self, proc, done):
        """Yield the worker's messages until `done` says one ends the phase."""
        collected = []
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            collected.append(msg)
            if done(msg):
                return collected
        self.fail(f'worker exited early; got {collected}')

    def _warm_then_run(self, warm_code, run_code):
        """Warm a worker on warm_code's imports, then hand it run_code.

        Returns (stdout_text, end_result).
        """
        proc = self._worker()
        try:
            self._messages_until(proc, lambda m: m.get('type') == 'checkpoint_ready' and m.get('checkpoint') == 1)
            proc.stdin.write(json.dumps({'type': 'init_imports', 'code': warm_code}) + '\n')
            proc.stdin.flush()
            self._messages_until(proc, lambda m: m.get('type') == 'checkpoint_ready' and m.get('checkpoint') == 2)
            proc.stdin.write(json.dumps({
                'type': 'run', 'run_id': 'r1', 'code': run_code,
                'models_and_events': '', 'stdin': '', 'stdin_eof': True,
            }) + '\n')
            proc.stdin.flush()
            msgs = self._messages_until(proc, lambda m: m.get('type') == 'end')
            text = ''.join(m.get('text', '') for m in msgs if m.get('type') == 'output')
            return text, msgs[-1].get('result')
        finally:
            proc.kill()
            proc.wait()

    def test_unedited_code_still_runs(self):
        text, result = self._warm_then_run("import re\nprint('hello')\n", "import re\nprint('hello')\n")
        self.assertIn('hello', text)
        self.assertEqual(result['exitCode'], 0)

    def test_a_body_edit_runs_the_edited_body(self):
        text, result = self._warm_then_run("import re\nprint('old')\n", "import re\nprint('new')\n")
        self.assertIn('new', text)
        self.assertNotIn('old', text)
        self.assertEqual(result['exitCode'], 0)

    def test_a_body_edit_replays_the_warmed_import_output(self):
        # The import already ran and printed before this run existed; its output
        # still belongs at the top of the transcript.
        text, _ = self._warm_then_run(
            "import snc_chatty_import\nprint('old')\n",
            "import snc_chatty_import\nprint('new')\n")
        self.assertEqual(text, 'from imports\nnew\n')

    def test_an_edited_import_is_executed_for_real(self):
        # `json` is bound by nothing the worker warmed with, so output at all
        # proves the new import ran.
        text, result = self._warm_then_run(
            "import re\nprint('old')\n",
            "import json\nprint(json.dumps([1, 2]))\n")
        self.assertIn('[1, 2]', text)
        self.assertEqual(result['exitCode'], 0)

    def test_an_edited_import_does_not_replay_the_stale_import_output(self):
        # The warmed import printed, but it is not this program's import.
        text, _ = self._warm_then_run(
            "import snc_chatty_import\nprint('a')\n",
            "import os\nprint('b')\n")
        self.assertEqual(text, 'b\n')

    def test_an_edit_that_breaks_the_syntax_still_runs_the_lines_above_it(self):
        text, result = self._warm_then_run("import re\nx = 1\n", "import re\nprint('above')\nx = (\n")
        self.assertIn('above', text)
        self.assertIn("SyntaxError: '(' was never closed", text)
        self.assertEqual(result['exitCode'], 1)
        self.assertFalse(result['syntaxError'])

    def test_a_body_edit_that_breaks_the_syntax_reuses_the_warmed_imports(self):
        # The broken line is in the body, so the imports still match and the
        # warmed import output still heads the transcript.
        text, _ = self._warm_then_run(
            "import snc_chatty_import\nprint('old')\n",
            "import snc_chatty_import\nprint('new')\nx = (\n")
        self.assertTrue(text.startswith('from imports\nnew\n'), text)

    def test_a_worker_warmed_on_broken_code_still_serves_the_run(self):
        code = "import re\nprint('above')\nx = (\n"
        text, result = self._warm_then_run(code, code)
        self.assertIn('above', text)
        self.assertIn("SyntaxError: '(' was never closed", text)
        self.assertEqual(result['exitCode'], 1)

    def test_an_edit_that_breaks_the_syntax_twice_reports_it(self):
        _, result = self._warm_then_run("import re\nx = 1\n", "import re\nx = 1 +\ny = 2\nz = 3 +\n")
        self.assertTrue(result['syntaxError'])
        self.assertEqual(result['exitCode'], 1)


PROBE_VISUALIZER = '''\
"""A visualizer for the checkpoint 3 tests: claims {"kind": "probe"} values,
counts the events replayed onto it, and emits a command for each one."""
from dataclasses import dataclass


@dataclass
class ProbeCommand:
    note: str


def can_visualize(value):
    return isinstance(value, dict) and value.get("kind") == "probe"


def init_model(value, get_visualizer):
    return {"clicks": 0}


def update(ui_event, var_and_exp, model, value, get_visualizer):
    return {"clicks": model["clicks"] + 1}, [ProbeCommand(value.get("name", ""))]


def visualize(value, model, get_visualizer):
    return '<div class="probe">%s:%d</div>' % (value.get("name", ""), model["clicks"])
'''


class TestPoolWorkerCheckpoint3(unittest.TestCase):
    """A checkpoint 3 worker runs the program up to one widget's log site and
    stops there holding its live state, so the run that arrives pays only for
    that visualizer and the tail of the program.

    Pre-pause items are dropped -- the editor already holds identical ones from
    the run that warmed this worker -- but output, loop counts, commands and
    warnings are held and replayed under the arriving run's id, because the
    front-end rebuilds all of those from scratch on every run.
    """

    _RUNNER = os.path.join(os.path.dirname(os.path.abspath(python_runner.__file__)), 'python_runner.py')

    # Five log sites, one per line; (3, 0) is the widget being interacted with.
    PROGRAM = (
        "print('prefix', flush=True)\n"                 # 1
        "a = {'kind': 'probe', 'name': 'a'}\n"          # 2
        "b = {'kind': 'probe', 'name': 'b'}\n"          # 3  <- the target
        "print('tail', flush=True)\n"                   # 4
        "c = {'kind': 'probe', 'name': 'c'}\n"          # 5
    )
    TARGET = (3, 0)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        vis_dir = pathlib.Path(self.dir, '.snc_visualizers')
        vis_dir.mkdir()
        (vis_dir / 'probe_visualizer.py').write_text(PROBE_VISUALIZER)

    # ---- talking to a worker ----------------------------------------------

    def _worker(self):
        """A pool worker whose cwd is this test's directory, so it finds the
        probe visualizer in `.snc_visualizers` and nothing else."""
        env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONHASHSEED': '1234567'}
        proc = subprocess.Popen(
            [sys.executable, self._RUNNER, '--pool-worker', self.dir],
            cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env, text=True)
        self.addCleanup(self._stop, proc)
        return proc

    @staticmethod
    def _stop(proc):
        proc.kill()
        proc.wait()

    @staticmethod
    def _send(proc, msg):
        proc.stdin.write(json.dumps(msg) + '\n')
        proc.stdin.flush()

    @staticmethod
    def _messages_until(proc, done):
        """Every message the worker writes up to the one `done` accepts, or up
        to its exit if it never writes one."""
        collected = []
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            collected.append(msg)
            if done(msg):
                break
        return collected

    def _expect(self, proc, done, what):
        msgs = self._messages_until(proc, done)
        if not msgs or not done(msgs[-1]):
            self.fail(f'worker exited before the {what}; got {msgs}')
        return msgs

    @staticmethod
    def _checkpoint(n):
        return lambda m: m.get('type') == 'checkpoint_ready' and m.get('checkpoint') == n

    def _paused(self, msgs):
        return bool(msgs) and self._checkpoint(3)(msgs[-1])

    # ---- the checkpoint 3 handshake ---------------------------------------

    def _warm(self, proc, code, target, before_run=None, **extra):
        """Take a fresh worker to the pause before `target`, and return
        everything it wrote getting there -- which ends in checkpoint_ready(3)
        only if it got there at all."""
        self._expect(proc, self._checkpoint(1), 'first checkpoint')
        if before_run is not None:
            before_run()
        self._send(proc, {'type': 'init_imports', 'code': code})
        self._expect(proc, self._checkpoint(2), 'second checkpoint')
        self._send(proc, {'type': 'init_run', 'code': code, 'file_path': '',
                          'models_and_events': '', 'stdin': '', 'stdin_eof': True,
                          'checkpoint3': {'line': target[0], 'visIndex': target[1]},
                          **extra})
        return self._messages_until(proc, self._checkpoint(3))

    def _warm_then_run(self, code, target, warm=None, **run_extra):
        """Warm to the pause, then hand the paused worker a run.

        Returns (what it wrote while warming, what it wrote for the run).
        """
        proc = self._worker()
        warm_msgs = self._warm(proc, code, target, **(warm or {}))
        if not self._paused(warm_msgs):
            self.fail(f'worker never paused at checkpoint 3; got {warm_msgs}')
        self._send(proc, {'type': 'run', 'run_id': 'r1', 'models_and_events': '', **run_extra})
        return warm_msgs, self._expect(proc, lambda m: m.get('type') == 'end', 'end of the run')

    def _run_at_checkpoint1(self, code):
        """A plain run on a fresh worker -- what the editor does before any
        interaction, and where the models a warm is seeded with come from."""
        proc = self._worker()
        self._expect(proc, self._checkpoint(1), 'first checkpoint')
        self._send(proc, {'type': 'run', 'run_id': 'r0', 'code': code,
                          'models_and_events': '', 'stdin': '', 'stdin_eof': True})
        return self._expect(proc, lambda m: m.get('type') == 'end', 'end of the run')

    @staticmethod
    def _items(msgs):
        return [m['item'] for m in msgs if m.get('type') == 'item']

    @staticmethod
    def _of_type(msgs, kind):
        return [m for m in msgs if m.get('type') == kind]

    def _models_with_event(self, code, widget, event_id):
        """The editor's `models_and_events` after a run, with one event queued
        on `widget`. Real models, so the fingerprint matches and it replays."""
        entries = [{'line': it['line'], 'visIndex': it['visIndex'], 'model': it['model']}
                   for it in self._items(self._run_at_checkpoint1(code)) if 'model' in it]
        entry = next(e for e in entries if (e['line'], e['visIndex']) == widget)
        entry['events'] = [{'id': event_id, 'type': 'click'}]
        return json.dumps(entries)

    # ---- the prefix ------------------------------------------------------

    def test_the_prefix_runs_once_and_its_output_is_replayed_under_the_run_id(self):
        warm, run = self._warm_then_run(self.PROGRAM, self.TARGET)
        # Nothing goes out while warming: there is no run to attribute it to,
        # and the service drops what it can't attribute.
        self.assertEqual(self._of_type(warm, 'output'), [])
        chunks = self._of_type(run, 'output')
        self.assertEqual(''.join(c['text'] for c in chunks), 'prefix\ntail\n')
        self.assertEqual({c.get('run_id') for c in chunks}, {'r1'})

    def test_a_pre_pause_widget_emits_no_item(self):
        # The editor already holds an identical one from the run that warmed
        # this worker; re-sending it is IPC and a re-render for nothing.
        _, run = self._warm_then_run(self.PROGRAM, self.TARGET)
        self.assertEqual([it['line'] for it in self._items(run)], [3, 4, 5])

    def test_a_loop_that_closed_before_the_pause_is_replayed(self):
        # The editor rebuilds every slider from what this run reported, so a
        # loop that finished during the warm still has to be reported. The loop
        # *enclosing* the target isn't held at all -- it exits after the resume.
        code = ("for i in range(2):\n"                          # 1
                "    x = i\n"                                   # 2
                "for j in range(2):\n"                          # 3
                "    y = {'kind': 'probe', 'name': 'y'}\n")     # 4  <- target
        warm, run = self._warm_then_run(code, (4, 0), warm={'loop_selections': {'3': 0}})
        self.assertEqual(self._of_type(warm, 'loop'), [])
        self.assertEqual([(m['loop']['line'], m['loop']['count'], m.get('run_id'))
                          for m in self._of_type(run, 'loop')],
                         [(1, 2, 'r1'), (3, 2, 'r1')])

    def test_a_warning_from_the_warm_is_replayed_under_the_runs_id(self):
        # A warning with no run id is routed to the main process console, where
        # nobody sees it: a broken visualizer would report itself on checkpoint
        # 2 runs and go quiet on checkpoint 3 ones.
        broken = pathlib.Path(self.dir, '.snc_visualizers', 'aa_broken_visualizer.py')
        proc = self._worker()
        warm = self._warm(proc, self.PROGRAM, self.TARGET,
                          before_run=lambda: broken.write_text('raise RuntimeError("boom")\n'))
        self.assertTrue(self._paused(warm))
        self.assertEqual(self._of_type(warm, 'warning'), [])
        self._send(proc, {'type': 'run', 'run_id': 'r1', 'models_and_events': ''})
        run = self._expect(proc, lambda m: m.get('type') == 'end', 'end of the run')
        warnings = self._of_type(run, 'warning')
        self.assertEqual([w.get('run_id') for w in warnings], ['r1'])
        self.assertIn('aa_broken_visualizer.py', warnings[0]['warning'])

    def test_the_url_cache_lands_beside_the_file_path_given_to_the_warm(self):
        # cache_dir_for(_file_path, os.getcwd()) is read at fetch time, so a
        # warm that never learned the file path caches the program's network
        # reads where no real run will look for them.
        beside = tempfile.TemporaryDirectory()
        self.addCleanup(beside.cleanup)
        code = ("import urllib.request\n"                                   # 1
                "try:\n"                                                    # 2
                "    urllib.request.urlopen('http://127.0.0.1:9/none')\n"   # 3
                "except Exception:\n"                                       # 4
                "    pass\n"                                                # 5
                "x = {'kind': 'probe', 'name': 'x'}\n")                     # 6  <- target
        self._warm_then_run(code, (6, 0),
                            warm={'file_path': os.path.join(beside.name, 'program.py')})
        self.assertTrue(os.path.isdir(os.path.join(beside.name, url_cache.CACHE_DIR_NAME)))
        self.assertFalse(os.path.isdir(os.path.join(self.dir, url_cache.CACHE_DIR_NAME)))

    # ---- events ----------------------------------------------------------

    def test_the_target_renders_with_the_event_that_arrived_with_the_run(self):
        _, run = self._warm_then_run(
            self.PROGRAM, self.TARGET,
            models_and_events=self._models_with_event(self.PROGRAM, self.TARGET, 'e1'))
        target = next(it for it in self._items(run) if (it['line'], it['visIndex']) == self.TARGET)
        self.assertEqual(target['handledEventIds'], ['e1'])
        self.assertIn('b:1', target['html'])

    def test_a_worker_paused_early_serves_a_target_further_on(self):
        # A worker paused at W serves any widget at or after W by running
        # forward. Matching on the exact widget instead would drop everything
        # below the warmed one back to checkpoint 2.
        _, run = self._warm_then_run(
            self.PROGRAM, self.TARGET,
            models_and_events=self._models_with_event(self.PROGRAM, (5, 0), 'e5'))
        by_line = {it['line']: it for it in self._items(run)}
        self.assertEqual(by_line[5]['handledEventIds'], ['e5'])
        self.assertIn('c:1', by_line[5]['html'])
        self.assertIn('b:0', by_line[3]['html'])

    def _warm_having_handled_a_pre_pause_event(self):
        return self._warm_then_run(
            self.PROGRAM, self.TARGET,
            warm={'models_and_events': self._models_with_event(self.PROGRAM, (2, 0), 'e0')})

    def test_a_held_item_is_replayed_when_it_handled_events(self):
        # Dropping this one would strand 'e0' in the editor's queue: the item
        # is the only thing that tells it which events were answered.
        _, run = self._warm_having_handled_a_pre_pause_event()
        item = next((it for it in self._items(run) if it['line'] == 2), None)
        self.assertIsNotNone(item, 'a pre-pause item that handled events was dropped')
        self.assertEqual(item['handledEventIds'], ['e0'])
        self.assertIn('a:1', item['html'])

    def test_a_held_command_is_replayed_under_the_run_id(self):
        # Every run today re-renders every widget and re-emits its commands;
        # replaying is what keeps the stream the editor sees unchanged.
        warm, run = self._warm_having_handled_a_pre_pause_event()
        self.assertEqual([it for it in self._items(warm) if it.get('commands')], [])
        self.assertEqual([(c['type'], c['triggerLine'], m.get('run_id'))
                          for m in self._of_type(run, 'item')
                          for c in m['item'].get('commands', [])],
                         [('ProbeCommand', 2, 'r1')])

    # ---- the step counter ------------------------------------------------

    def test_the_pause_step_is_the_targets_own_step(self):
        warm, run = self._warm_then_run(self.PROGRAM, self.TARGET)
        target = next(it for it in self._items(run) if (it['line'], it['visIndex']) == self.TARGET)
        self.assertEqual(warm[-1]['step'], target['execution_step'])
        self.assertEqual((warm[-1]['line'], warm[-1]['visIndex']), self.TARGET)

    def test_unselected_iterations_still_advance_the_step_counter(self):
        # The count has to mean the same thing here as on the run that measured
        # it, so it counts the iterations the editor isn't showing too. Move the
        # increment below the `_path_selected` guard and this reports 2.
        code = ("for i in range(3):\n"                          # 1
                "    x = {'kind': 'probe', 'name': 'x'}\n")     # 2  <- target
        proc = self._worker()
        warm = self._warm(proc, code, (2, 0), loop_selections={'1': 2})
        self.assertTrue(self._paused(warm))
        # Seven logged values: the loop's empty table, then the loop variable
        # and x, three times over.
        self.assertEqual(warm[-1]['step'], 7)

    def test_a_widget_hit_before_and_after_the_pause_reports_the_later_step(self):
        # The editor keeps the last emission's step, so this widget lands on
        # the far side of `execution_step < pauseStep` and is not carried.
        code = ("def f(v):\n"                                   # 1
                "    return v\n"                                # 2  hit either side
                "f(1)\n"                                        # 3
                "t = {'kind': 'probe', 'name': 't'}\n"          # 4  <- target
                "f(2)\n")                                       # 5
        warm, run = self._warm_then_run(code, (4, 0))
        emitted = [it for it in self._items(run) if (it['line'], it['visIndex']) == (2, 0)]
        self.assertEqual(len(emitted), 1)
        self.assertGreater(emitted[0]['execution_step'], warm[-1]['step'])

    def test_the_end_message_carries_the_runs_id(self):
        # _execute_run was handed an empty run id at warm time; the end has to
        # report the id of the run that actually arrived, or the service drops
        # it and the worker dies unaccounted for.
        _, run = self._warm_then_run(self.PROGRAM, self.TARGET)
        self.assertEqual(run[-1]['run_id'], 'r1')
        self.assertEqual(run[-1]['result']['exitCode'], 0)

    # ---- targets that never arrive ---------------------------------------

    def test_a_target_that_is_never_reached_discards_the_hold_and_exits(self):
        # Never reached means the widget doesn't render under this code and
        # loop selection -- both pinned by the pool's key -- so the user cannot
        # be interacting with it, and resuming would apply their gesture to a
        # program that has already finished and swallow it.
        code = ("print('before', flush=True)\n"                 # 1
                "if False:\n"                                   # 2
                "    x = {'kind': 'probe', 'name': 'x'}\n")     # 3  <- never runs
        proc = self._worker()
        msgs = self._warm(proc, code, (3, 0))
        self.assertFalse(self._paused(msgs), 'a worker that never reached the target offered itself')
        # Nothing was ever written, so nothing is owed to anyone.
        self.assertEqual([m for m in msgs if m.get('type') != 'meta'], [])
        self.assertEqual(proc.wait(timeout=10), 0)

    def test_an_uncaught_error_before_the_target_takes_the_same_exit(self):
        code = ("raise ValueError('boom')\n"                    # 1
                "x = {'kind': 'probe', 'name': 'x'}\n")         # 2  <- never runs
        proc = self._worker()
        msgs = self._warm(proc, code, (2, 0))
        self.assertFalse(self._paused(msgs))
        self.assertEqual([m for m in msgs if m.get('type') != 'meta'], [])
        self.assertEqual(proc.wait(timeout=10), 0)

    def test_the_error_handler_does_not_hijack_the_pause(self):
        # A crash is reported with log_value(error_line, UncaughtError(...)) at
        # site 0. Pausing there would hand back a worker whose only remaining
        # work is to finish erroring, while the editor carried its pre-pause
        # items forward on the strength of the step it reported.
        code = ("x = 1\n"                                       # 1
                "raise ValueError('boom')\n")                   # 2  <- reported at (2, 0)
        proc = self._worker()
        msgs = self._warm(proc, code, (2, 0))
        self.assertFalse(self._paused(msgs))
        self.assertEqual(proc.wait(timeout=10), 0)


class TestLoopIterations(unittest.TestCase):
    """A line inside a loop runs once per iteration. Each logged item carries
    the dynamic `path` it was logged under -- `[[loop_line, iteration], ...]`
    for the loops (and function calls) enclosing it -- and the editor can pin
    a loop to one iteration with `loop_selections`, in which case only items
    under that iteration are rendered at all."""

    def _run(self, source_code, loop_selections=None):
        import_code, body_code = split_leading_imports(source_code)
        with capture_stream_messages() as msgs:
            python_runner._execute_run(body_code, '', 'run-1', import_code=import_code,
                                       loop_selections=loop_selections)
        return msgs.all()

    @staticmethod
    def _items(msgs):
        """[(line, visIndex, path, value_text)] in emission order. A `for`
        loop's table is left out: it is TestForLoopTable's."""
        import re
        out = []
        for m in msgs:
            if m.get('type') != 'item' or 'forLoopLine' in m['item']:
                continue
            it = m['item']
            found = re.search(r'snc-generic-visualizer">(.*?)</span>', it['html'])
            out.append((it['line'], it['visIndex'], it['path'], found.group(1) if found else it['html']))
        return out

    @staticmethod
    def _loops(msgs):
        return [(m['loop']['line'], m['loop']['path'], m['loop']['count'])
                for m in msgs if m.get('type') == 'loop']

    def test_augmented_targets_log_the_result(self):
        cases = [
            ("d = {1: 0}", "d[1] += 1", '1'),
            ("obj = type('Box', (), {'n': 4})()", "obj.n += 1", '5'),
            ("a = [[7]]", "a[0][0] -= 2", '5'),
            ("self = type('Box', (), {})(); self.x = type('Box', (), {'y': 4})()",
             "self.x.y *= 3", '12'),
            ("x = 4", "x += 1", '5'),
        ]
        for setup, statement, result in cases:
            with self.subTest(statement=statement):
                items = self._items(self._run(setup + '\n' + statement + '\n'))
                self.assertEqual(items[-1], (2, 0, [], result))

    def test_augmented_targets_preserve_python_evaluation_order(self):
        # Fixtures run without instrumentation so the event trace measures only
        # the target's get, in-place operation, and store (including slices).
        fixture = """
events = []
class Value:
    def __iadd__(self, other):
        events.append(('iadd', other))
        return 42
    def __add__(self, other):
        raise AssertionError('must use __iadd__')
class Target:
    def __getitem__(self, key):
        events.append(('get', key))
        self.key = key
        return Value()
    def __setitem__(self, key, value):
        assert key == self.key
        events.append(('set', key, value))
    @property
    def n(self):
        events.append('getattr')
        return Value()
    @n.setter
    def n(self, value):
        events.append(('setattr', value))
obj = Target()
def container():
    events.append('container')
    return obj
def next_key():
    events.append('key')
    return 1
def rhs():
    events.append('rhs')
    return 3
"""
        for statement in ('container()[next_key()] += rhs()',
                          'container().n += rhs()',
                          'container()[next_key():next_key()] += rhs()',
                          'container()[next_key(), next_key():] += rhs()'):
            with self.subTest(statement=statement):
                expected, actual, logged = {}, {}, []
                exec(fixture, expected)
                exec(statement, expected)
                exec(fixture, actual)
                actual.update(python_runner._runtime_hooks())
                actual['_log_value'] = lambda line, value, *a, **kw: logged.append((line, value))
                exec(compile(transform_code_to_ast(statement), '<test>', 'exec'), actual)
                self.assertEqual(actual['events'], expected['events'])
                self.assertEqual(logged, [(1, 42)])

    def test_subscript_augassign_mutates_the_original_value(self):
        source = "d = {1: [0]}\nalias = d[1]\nd[1] += [2]\nassert alias is d[1]\nassert alias == [0, 2]\n99\n"
        self.assertEqual(self._items(self._run(source))[-1], (6, 0, [], '99'))

    def test_a_recursive_function_numbers_its_activations_in_entry_order(self):
        src = (
            "def fact(n):\n"
            "    if n == 0:\n"
            "        return 1\n"
            "    else:\n"
            "        return n * fact(n-1)\n"
            "fact(3)\n"
        )
        # Activation 2 is fact(1): its condition and its return.
        msgs = self._run(src, {'1': 2})
        self.assertEqual(self._items(msgs), [
            (1, 0, [[1, 0], [1, 1], [1, 2]], '1'),
            (2, 0, [[1, 0], [1, 1], [1, 2]], 'False'),
            (5, 0, [[1, 0], [1, 1], [1, 2]], '1'),
            (6, 0, [], '6'),
        ])
        # Every exit reports how many activations began; the outermost last.
        self.assertEqual(self._loops(msgs)[-1], (1, [], 4))
        self.assertEqual(self._run(src)[-1]['type'], 'end')
        kinds = {m['loop']['kind'] for m in self._run(src) if m.get('type') == 'loop'}
        self.assertEqual(kinds, {'call'})

    SRC = (
        "for i in range(3):\n"
        "    y = i * 10\n"
        "z = 1\n"
    )

    def test_every_iteration_is_emitted_when_the_loop_is_not_pinned(self):
        items = self._items(self._run(self.SRC))
        self.assertEqual(items, [
            (1, 0, [[1, 0]], '0'), (2, 0, [[1, 0]], '0'),
            (1, 0, [[1, 1]], '1'), (2, 0, [[1, 1]], '10'),
            (1, 0, [[1, 2]], '2'), (2, 0, [[1, 2]], '20'),
            (3, 0, [], '1'),
        ])

    def test_the_loop_reports_its_iteration_count_when_it_ends(self):
        self.assertEqual(self._loops(self._run(self.SRC)), [(1, [], 3)])

    def test_pinning_a_loop_renders_only_that_iteration(self):
        items = self._items(self._run(self.SRC, {'1': 1}))
        self.assertEqual(items, [(1, 0, [[1, 1]], '1'), (2, 0, [[1, 1]], '10'), (3, 0, [], '1')])

    def test_a_branch_not_taken_in_the_pinned_iteration_shows_nothing(self):
        src = (
            "for i in range(4):\n"
            "    if i % 2 == 0:\n"
            "        even = i\n"
        )
        items = self._items(self._run(src, {'1': 1}))
        self.assertEqual(items, [(1, 0, [[1, 1]], '1'), (2, 0, [[1, 1]], 'False')])

    def test_nested_loops_count_per_outer_iteration(self):
        src = (
            "for i in range(2):\n"
            "    for j in range(i + 1):\n"
            "        p = i * 10 + j\n"
        )
        msgs = self._run(src, {'1': 1, '2': 0})
        self.assertEqual(self._items(msgs), [
            (1, 0, [[1, 1]], '1'),
            (2, 0, [[1, 1], [2, 0]], '0'),
            (3, 0, [[1, 1], [2, 0]], '10'),
        ])
        # Only the pinned outer iteration's inner loop reports; the outer
        # loop itself reports once it ends.
        self.assertEqual(self._loops(msgs), [(2, [[1, 1]], 2), (1, [], 2)])

    def test_visindex_is_the_static_position_on_the_line(self):
        src = "for a, b in [(1, 2), (3, 4)]:\n    pass\n"
        items = self._items(self._run(src))
        self.assertEqual(items, [
            (1, 0, [[1, 0]], '1'), (1, 1, [[1, 0]], '2'),
            (1, 0, [[1, 1]], '3'), (1, 1, [[1, 1]], '4'),
        ])

    def test_a_function_is_a_loop_over_its_calls(self):
        src = (
            "def f(x):\n"
            "    return x + 1\n"
            "a = f(1)\n"
            "b = f(10)\n"
        )
        msgs = self._run(src, {'1': 1})
        self.assertEqual(self._items(msgs), [
            (3, 0, [], '2'),
            (1, 0, [[1, 1]], '10'),
            (2, 0, [[1, 1]], '11'),
            (4, 0, [], '11'),
        ])
        # Each call reports the count so far; the editor keeps the last.
        self.assertEqual(self._loops(msgs), [(1, [], 1), (1, [], 2)])

    def test_a_functions_parameters_are_logged_on_the_def_line(self):
        src = (
            "def f(a, b=2, *rest, k=3, **kw):\n"
            "    return a\n"
            "f(1, 5, 6, k=7, z=8)\n"
        )
        items = self._items(self._run(src))
        self.assertEqual([it[:3] for it in items[:5]], [
            (1, 0, [[1, 0]]), (1, 1, [[1, 0]]), (1, 2, [[1, 0]]), (1, 3, [[1, 0]]), (1, 4, [[1, 0]]),
        ])
        # (`rest` and `kw` are a tuple and a dict, which get real visualizers.)
        self.assertEqual([items[i][3] for i in (0, 1, 3)], ['1', '5', '7'])

    def test_a_break_still_pops_the_loop(self):
        src = (
            "for i in range(10):\n"
            "    if i == 1:\n"
            "        break\n"
            "after = 5\n"
        )
        msgs = self._run(src)
        self.assertEqual(self._loops(msgs), [(1, [], 2)])
        self.assertEqual(self._items(msgs)[-1], (4, 0, [], '5'))

    def test_a_while_loop_counts_too(self):
        src = "n = 0\nwhile n < 3:\n    n += 1\n"
        msgs = self._run(src, {'2': 2})
        self.assertEqual(self._items(msgs), [(1, 0, [], '0'), (3, 0, [[2, 2]], '3')])
        self.assertEqual(self._loops(msgs), [(2, [], 3)])

    def test_an_uncaught_error_belongs_to_the_iteration_that_raised_it(self):
        src = "for i in range(3):\n    x = 1 // (1 - i)\n"
        msgs = self._run(src)
        items = self._items(msgs)
        self.assertEqual(items[-1][:3], (2, 0, [[1, 1]]))
        self.assertEqual(self._loops(msgs), [(1, [], 2)])
        # Pinned elsewhere, the error isn't that iteration's to show.
        self.assertEqual([it[:3] for it in self._items(self._run(src, {'1': 0}))],
                         [(1, 0, [[1, 0]]), (2, 0, [[1, 0]])])

    def test_an_error_raised_in_a_call_belongs_to_that_call(self):
        src = "def f(n):\n    return 1 // n\nf(1)\nf(0)\n"
        items = self._items(self._run(src))
        # (Reported at the call site, as uncaught errors are; the path is the
        # call's.)
        self.assertEqual(items[-1][2], [[1, 1]])

    def test_events_replay_once_per_site_per_run(self):
        """A site logged three times in one run replays its pending events
        once and carries the resulting model forward, so a command a
        visualizer emits in response goes out once."""
        class Vis:
            def can_visualize(value): return isinstance(value, int)
            def init_model(value, get_visualizer): return {'n': 0}
            def visualize(value, model, get_visualizer, eval_in_scope): return f'<b>{model["n"]}</b>'
            def update(event, var_and_exp, model, value, get_visualizer): return ({'n': model['n'] + 1}, [])
        model = {'n': 5, '_type_fingerprint': python_runner._type_fingerprint(0),
                 '_source_expr_sig': ['y', 'y']}
        m_and_e = json.dumps([{'line': 2, 'visIndex': 0, 'model': model,
                               'events': [{'pythonEventStr': 'e', 'eventJSON': {}}]}])
        import_code, body_code = split_leading_imports(self.SRC)
        saved = python_runner._visualizers
        # The real ones behind it, for the loop's table.
        python_runner._visualizers = lambda: [Vis, *saved()]
        try:
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body_code, m_and_e, 'run-1', import_code=import_code)
        finally:
            python_runner._visualizers = saved
        htmls = [m['item']['html'] for m in msgs.all()
                 if m.get('type') == 'item' and (m['item']['line'], m['item']['visIndex']) == (2, 0)]
        self.assertEqual(htmls, ['<b>6</b>'] * 3)


class TestForLoopTable(unittest.TestCase):
    """A `for` loop logs, once it ends, a ForLoopTable on its last line: what
    each iteration did, for for_loop_visualizer to draw in place of the body.
    It logs one with no rows there before it starts, too, so a loop that never
    gets to the end -- a run killed partway, an endless body -- still has its
    table to fix it from.

    Columns are the names the loop binds and the assignments directly in its
    body, the latter labeled with their source; a variable only read gets
    none. Rows are recorded whichever iteration the editor has pinned for the
    inline widgets."""

    SRC = (
        "array_of_integers = [1, 2, 3, 4, 5]\n"
        "\n"
        "count = 0\n"
        "\n"
        "for element in array_of_integers:\n"
        "    count += 1\n"
        "\n"
        "count\n"
    )

    def _run(self, source_code, loop_selections=None):
        """(messages, every ForLoopTable logged, in order)."""
        from visualizer_utils import ForLoopTable
        tables = []

        class Recorder:
            @staticmethod
            def can_visualize(value):
                if isinstance(value, ForLoopTable):
                    tables.append(value)
                return False

        import_code, body_code = split_leading_imports(source_code)
        saved = python_runner._visualizers, python_runner._source_code
        python_runner._visualizers = lambda: [Recorder, *saved[0]()]
        # What a real run holds: the source its #%click comments are read from.
        python_runner._source_code = source_code
        try:
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body_code, '', 'run-1', import_code=import_code,
                                           loop_selections=loop_selections)
        finally:
            python_runner._visualizers, python_runner._source_code = saved
        return msgs, tables

    @staticmethod
    def _labels(table):
        return tuple(c.label for c in table.columns)

    @staticmethod
    def _table_items(msgs):
        return [(m['item']['line'], m['item']['visIndex'], m['item']['path'], m['item']['forLoopLine'])
                for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]

    def test_the_table_is_an_item_on_the_loops_last_line(self):
        msgs, _ = self._run(self.SRC)
        # Line 6's own site is the assignment's; the table takes the next.
        # Once before the loop, once after.
        self.assertEqual(self._table_items(msgs), [(6, 1, [], 5)] * 2)
        items = [m['item'] for m in msgs.all() if m.get('type') == 'item']
        self.assertEqual([(it['line'], it['path']) for it in items][-2:], [(6, []), (8, [])])
        self.assertIn('for-loop-visualizer', items[-2]['html'])

    def test_the_table_logged_as_the_loop_starts_says_it_is_still_running(self):
        # So the editor can keep showing the finished one it has, rather than
        # flash the empty one up on every run.
        msgs, _ = self._run(self.SRC)
        self.assertEqual([m['item'].get('forLoopRunning') for m in msgs.all()
                          if m.get('type') == 'item' and 'forLoopLine' in m['item']], [True, None])

    def test_subscript_augassign_does_not_interrupt_the_table(self):
        source = (
            "counts = {1: 0, 2: 0}; obj = type('Box', (), {'n': 0})()\n"
            "for k in [1, 2, 1]:\n"
            "    counts[k] += 1\n"
            "    obj.n += 1\n"
            "    total = sum(counts.values())\n"
            "assert counts == {1: 2, 2: 1} and obj.n == 3\n"
        )
        msgs, tables = self._run(source)
        self.assertEqual(tables[-1].rows, (('1', '1'), ('2', '2'), ('1', '3')))
        self.assertFalse(tables[-1].running)
        items = TestLoopIterations._items(msgs.all())
        self.assertEqual([(line, path, value) for line, _, path, value in items if line == 3],
                         [(3, [[2, 0]], '1'), (3, [[2, 1]], '1'), (3, [[2, 2]], '2')])

    def test_the_example_records_a_row_per_iteration(self):
        from visualizer_utils import ForLoopColumn, ForLoopTable
        _, tables = self._run(self.SRC)
        before = ForLoopTable(
            line=5, end_line=6, indent='', body_indent='    ',
            columns=(ForLoopColumn('element', subject='element'),
                     ForLoopColumn('count += 1', span=(6, 6), subject='count', underline=5,
                                   accumulator=True, init_span=(3, 3), indent='    ')),
            rows=(),
            targets=('element',),
            defined=frozenset({'array_of_integers', 'count', 'element'}),
            body_lines=(6, 6),
            running=True,
            init=(None, '0'),
        )
        self.assertEqual(tables, [before, dataclasses.replace(
            before, rows=(('1', '1'), ('2', '2'), ('3', '3'), ('4', '4'), ('5', '5')), running=False)])

    def test_a_column_knows_the_lines_its_statement_spans_and_the_body_stops_before_the_else(self):
        """What the table edits a column's statement through, and where it
        writes a new one: a name the loop binds has no statement of its own,
        and the `else:` is not the body."""
        src = (
            "for i in range(1):\n"
            "    for j in range(1):\n"
            "        x = (\n"
            "            i + j\n"
            "        )\n"
            "else:\n"
            "    x = 5\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(t.line, tuple(c.span for c in t.columns), t.body_lines) for t in tables[-2:]],
                         [(2, (None, (3, 5)), (3, 5)), (1, (None, (2, 5)), (2, 5))])

    def test_the_empty_table_is_logged_before_the_body_runs(self):
        """Ahead of everything the body logs, so a run killed partway through
        the loop -- an endless body, one waiting on input -- has shown it."""
        msgs, _ = self._run(self.SRC)
        items = [m['item'] for m in msgs.all() if m.get('type') == 'item']
        self.assertEqual([(it['line'], it['path'], 'forLoopLine' in it) for it in items], [
            (1, [], False), (3, [], False),
            (6, [], True),
            (5, [[5, 0]], False), (6, [[5, 0]], False),
            (5, [[5, 1]], False), (6, [[5, 1]], False),
            (5, [[5, 2]], False), (6, [[5, 2]], False),
            (5, [[5, 3]], False), (6, [[5, 3]], False),
            (5, [[5, 4]], False), (6, [[5, 4]], False),
            (6, [], True), (8, [], False),
        ])

    def test_an_event_on_the_table_is_answered_once_before_the_loop_runs(self):
        from visualizer_utils import ForLoopTable
        model = {'_type_fingerprint': python_runner._type_fingerprint(ForLoopTable(0, 0, '', '', (), ())),
                 '_source_expr_sig': None, 'adding_column': True, 'column_input': 'doubled = element * 2'}
        m_and_e = json.dumps([{'line': 6, 'visIndex': 1, 'model': model, 'events': [
            {'id': 1, 'pythonEventStr': 'ColumnKeyDown()', 'eventJSON': {'key': 'Enter'}}]}])
        import_code, body_code = split_leading_imports(self.SRC)
        with capture_stream_messages() as msgs:
            python_runner._execute_run(body_code, m_and_e, 'run-1', import_code=import_code)
        tables = [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]
        self.assertEqual([(t['handledEventIds'], len(t.get('commands', []))) for t in tables],
                         [([1], 1), ([], 0)])

    def _replay_table_events(self, source, events, model=None, line=2):
        """Replay against a real loop, including its empty entry log: the
        table logged on `line`, the loop's last."""
        from visualizer_utils import ForLoopTable
        cached = {'_type_fingerprint': python_runner._type_fingerprint(ForLoopTable(0, 0, '', '', (), ())),
                  '_source_expr_sig': None, **(model or {})}
        payload = json.dumps([{'line': line, 'visIndex': 1, 'model': cached, 'events': [
            {'id': i, 'pythonEventStr': event, 'eventJSON': data}
            for i, (event, data) in enumerate(events)]}])
        imports, body = split_leading_imports(source)
        saved = python_runner._source_code
        python_runner._source_code = source
        try:
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body, payload, 'run-1', import_code=imports)
        finally:
            python_runner._source_code = saved
        return [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']
                and m['item'].get('line', line) == line]

    def test_a_nested_table_opens_full_on_the_finished_table(self):
        """The table logged as the loop starts has no rows, so no nested
        table to open: the double-click waits for the finished one."""
        source = 'for l in [[1, 2], [3]]:\n    for x in l:\n        y = x\n    z = l\n'
        tables = self._replay_table_events(source, [("NestedTableOpen(row='1', label='for x in l')", {'detail': 2})],
                                           line=4)
        self.assertEqual([(t['handledEventIds'], t['model'].get('focused_child')) for t in tables],
                         [([], None), ([0], '1\x00for x in l')])

    def test_a_view_change_rewrites_the_comment_on_the_loops_header_once(self):
        # The table is logged on the loop's last line, twice; its view is
        # saved on its header, the one line every edit the table makes to
        # the body leaves where it is.
        tables = self._replay_table_events('for word in ["apple"]:\n    rest = word\n',
                                           [("ColumnToggle(label='rest = word')", {})])
        self.assertEqual([t.get('commands', []) for t in tables], [[{
            'type': 'SetConfigComment',
            'comment': '#%click [{"expr": "rest = word", "hidden": true}]',
            'line': 1, 'triggerLine': 2, 'triggerVisIndex': 1}], []])
        self.assertEqual(tables[1]['model']['_config_sig'],
                         config_sig([{'expr': 'rest = word', 'hidden': True}]))

    def test_the_view_saved_on_the_header_is_a_fresh_models(self):
        source = ('for word in ["apple"]:  #%click [{"expr": "rest = word", "hidden": true, "width": 90}]\n'
                  '    rest = word\n')
        msgs, _ = self._run(source)
        tables = [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]
        self.assertEqual([(t.get('forLoopRunning', False), t['model']['hidden_columns'], t['model']['widths'],
                           t.get('commands', [])) for t in tables],
                         [(True, ['rest = word'], {'rest = word': 90}, []),
                          (False, ['rest = word'], {'rest = word': 90}, [])])
        # Hidden in the running table and the finished one alike.
        self.assertTrue(all('>rest = word<' not in t['html'].split('</thead>')[0] for t in tables))

    def test_code_the_table_writes_keeps_the_comment_on_the_header(self):
        source = 'for word in ["apple"]:  #%click [{"expr": "word", "width": 90}]\n    rest = word\n'
        tables = self._replay_table_events(source, [
            ("ColumnClick(col=0, label='word', iterable=True)", {'detail': 2}),
            ("ColumnInput(value='[\"pear\"]')", {}), ('ColumnKeyDown()', {'key': 'Enter'})])
        self.assertEqual(tables[0]['commands'], [{
            'type': 'ReplaceLines', 'first': 1, 'last': 1,
            'text': 'for word in ["pear"]:  #%click [{"expr": "word", "width": 90}]',
            'triggerLine': 2, 'triggerVisIndex': 1}])
        # A rename moves the view saved under the old name to the new one.
        tables = self._replay_table_events(source, [
            ("ColumnClick(col=0, label='word')", {'detail': 2}),
            ("ColumnInput(value='item')", {}), ('ColumnKeyDown()', {'key': 'Enter'})],
            {'widths': {'word': 90}})
        self.assertEqual([(c['type'], c.get('text', c.get('comment')), c.get('line')) for c in tables[0]['commands']], [
            ('ReplaceLines', 'for item in ["apple"]:  #%click [{"expr": "word", "width": 90}]\n    rest = item', None),
            ('SetConfigComment', '#%click [{"expr": "item", "width": 90}]', 1)])
        # A line written into the body leaves the header alone.
        tables = self._replay_table_events(source, [
            ('AddColumnClick()', {}), ("ColumnInput(value='n = 1')", {}), ('ColumnKeyDown()', {'key': 'Enter'})])
        self.assertEqual([c['type'] for t in tables for c in t.get('commands', [])], ['NewCode'])

    def test_the_headers_own_values_read_their_columns_saved_config(self):
        # The names the loop binds are logged on its header too: each is a
        # column of the table, so it reads (and saves) its config where the
        # table's cells in that column do, under the column's slot.
        seen = []

        class Recorder:
            @staticmethod
            def can_visualize(value):
                return isinstance(value, str)

            @staticmethod
            def init_model(value, get_visualizer, slots_config=None, config_path=None, persist=True):
                seen.append((slots_config, config_path, persist))
                return {}

            @staticmethod
            def visualize(value, model, get_visualizer):
                return ''

        source = ('for word in ["apple"]:  #%click [{"expr": "word", "children": ["$.a"]}, "rest = word"]\n'
                  '    rest = word\n')
        import_code, body_code = split_leading_imports(source)
        saved = python_runner._visualizers, python_runner._source_code
        python_runner._visualizers = lambda: [Recorder, *saved[0]()]
        python_runner._source_code = source
        try:
            with capture_stream_messages():
                python_runner._execute_run(body_code, '', 'run-1', import_code=import_code)
        finally:
            python_runner._visualizers, python_runner._source_code = saved
        # The header's `word`, the body's `rest`, then the finished table's
        # cells: `word`'s under the same slot as the header's.
        self.assertEqual(seen, [(['$.a'], ['word'], True), (None, [], True),
                                (['$.a'], ['word'], True), (None, ['rest = word'], True)])

    def test_loop_header_edits_are_answered_before_a_raising_body(self):
        for iterable, text in ((False, 'item'), (True, '[2]')):
            tables = self._replay_table_events('for word in [1]:\n    result = word / 0\nanswer = word', [
                (f"ColumnClick(col=0, label='word', iterable={iterable!r})", {'detail': 2}),
                (f'ColumnInput(value={text!r})', {}), ('ColumnKeyDown()', {'key': 'Enter'})])
            self.assertEqual(tables[0]['handledEventIds'], [0, 1, 2])
            self.assertTrue(tables[0]['commands'])
            self.assertIn(text, tables[0]['commands'][0]['text'])

    def test_condition_edits_are_answered_at_loop_entry(self):
        tables = self._replay_table_events('for word in ["apple"]:\n    if word: continue\n', [
            ("ColumnClick(col=1, label='if word')", {'detail': 2}),
            ("ColumnInput(value='word.isalpha()')", {}),
            ('ColumnKeyDown()', {'key': 'Enter'})])
        self.assertEqual(tables[0]['handledEventIds'], [0, 1, 2])
        self.assertEqual(tables[0]['commands'][0],
                         {'type': 'ReplaceLines', 'first': 2, 'last': 2,
                          'text': '    if word.isalpha(): continue', 'triggerLine': 2, 'triggerVisIndex': 1})
        self.assertFalse(tables[1].get('commands'))

    def test_row_actions_use_the_finished_iterations(self):
        for action, after, text in (
                ('skip', 1, '    if score == 9: continue'),
                ('stop', 1, '    if score == 9: break'),
                ('extract', 2, "row_1 = {'score': 9, 'high': True}")):
            with self.subTest(action=action):
                tables = self._replay_table_events('for score in [3, 9, 4]:\n    high = score > 5\n',
                    [(f"RowActionClick(row=1, action={action!r})", {})], {'row_menu': 1})
                self.assertEqual(tables[0]['handledEventIds'], [])
                self.assertEqual(tables[0].get('commands', []), [])
                self.assertEqual(tables[1]['handledEventIds'], [0])
                self.assertIsNone(tables[1]['model']['row_menu'])
                self.assertEqual(tables[1]['commands'][0]['edits'], [{'type': 'insert', 'afterLine': after, 'text': text}])

    def test_the_running_table_names_the_events_it_holds_for_the_finished_one(self):
        """The editor retries what an item didn't answer, and drops what a
        retry doesn't either: these are answered, just later."""
        tables = self._replay_table_events('for score in [3, 9, 4]:\n    high = score > 5\n',
            [("RowActionClick(row=1, action='skip')", {}), ("ColumnToggle(label='high = score > 5')", {})],
            {'row_menu': 1})
        self.assertEqual([(t['handledEventIds'], t.get('heldEventIds')) for t in tables],
                         [([], [0, 1]), ([0, 1], None)])

    def test_tally_all_and_ticks_use_the_recorded_order(self):
        source = 'for score in [3, 9, 4, 9, 1]:\n    high = score > 5\n'
        for events, expected in (
                (["TallySelectAll(label='score')"], '[3, 9, 4, 1]'),
                (["TallyItemToggle(label='score', literal='1')",
                  "TallyItemToggle(label='score', literal='9')"], '[9, 1]'),
                (["TallySelectAll(label='score')", "TallySelectNone(label='score')"], '')):
            with self.subTest(events=events):
                tables = self._replay_table_events(source, [(e, {}) for e in events], {'col_menu': 'score'})
                self.assertEqual(tables[0]['handledEventIds'], [])
                self.assertEqual(tables[1]['handledEventIds'], list(range(len(events))))
                self.assertEqual(tables[1]['model']['col_search']['score']['text'], expected)
                self.assertFalse(tables[1].get('commands'))

    def test_add_column_names_an_immutable_method_result(self):
        tables = self._replay_table_events('for word in ["apple", "pear"]:\n    rest = word\n', [
            ('AddColumnClick()', {}), ("ColumnInput(value='word.upper()')", {}),
            ('ColumnKeyDown()', {'key': 'Enter'})])
        self.assertEqual([t['handledEventIds'] for t in tables], [[0, 1], [2]])
        self.assertTrue(tables[0]['model']['adding_column'])
        self.assertEqual(tables[0]['model']['column_input'], 'word.upper()')
        self.assertFalse(tables[1]['model']['adding_column'])
        self.assertEqual(tables[1]['commands'][0]['edits'],
                         [{'type': 'insert', 'afterLine': 2, 'text': '    result = word.upper()'}])

    def test_controls_after_a_deferred_submission_keep_their_order(self):
        tables = self._replay_table_events('for word in ["apple"]:\n    rest = word\n', [
            ('ColumnKeyDown()', {'key': 'Enter'}), ("ColumnInput(value='word.lower()')", {}),
            ('AddColumnClick()', {})], {'adding_column': True, 'column_input': 'word.upper()'})
        self.assertEqual([t['handledEventIds'] for t in tables], [[], [0, 1, 2]])
        self.assertEqual(tables[1]['commands'][0]['edits'][0]['text'], '    result = word.upper()')
        self.assertTrue(tables[1]['model']['adding_column'])
        self.assertEqual(tables[1]['model']['column_input'], '')

    def test_running_controls_carry_their_model_to_the_finished_render(self):
        tables = self._replay_table_events('for word in ["apple"]:\n    rest = word\n', [
            ("ColumnToggle(label='rest = word')", {}), ('AddColumnClick()', {}),
            ("ColumnInput(value='word.upper()')", {})])
        self.assertEqual([t['handledEventIds'] for t in tables], [[0, 1, 2], []])
        for item in tables:
            self.assertEqual(item['model']['hidden_columns'], ['rest = word'])
            self.assertTrue(item['model']['adding_column'])
            self.assertEqual(item['model']['column_input'], 'word.upper()')
            self.assertIn('word.upper()', item['html'])

    def test_running_table_controls_still_answer_when_the_body_raises(self):
        tables = self._replay_table_events('for word in ["apple"]:\n    rest = 1 / 0\n', [
            ('ColumnMenuToggle(label="word")', {}), ('AddColumnClick()', {}),
            ('ColumnInput(value="word.upper()")', {})])
        self.assertTrue(tables[0].get('forLoopRunning'))
        self.assertEqual(tables[0]['handledEventIds'], [0, 1, 2])
        self.assertTrue(tables[0]['model']['adding_column'])
        self.assertEqual(tables[0]['model']['column_input'], 'word.upper()')

    def test_an_event_on_a_cell_waits_for_the_finished_table(self):
        # The table logged as the loop starts has no values for a cell's
        # visualizer to be handed; the one at the end does, and answers it --
        # with what it writes riding on that item.
        from visualizer_utils import ChildEvent, ForLoopTable
        model = {'_type_fingerprint': python_runner._type_fingerprint(ForLoopTable(0, 0, '', '', (), ())),
                 '_source_expr_sig': None}
        cell = "4\x00count += 1"
        m_and_e = json.dumps([{'line': 6, 'visIndex': 1, 'model': model, 'events': [
            {'id': 1, 'pythonEventStr': repr(ChildEvent(cell, 'PinFocus()')), 'eventJSON': {'type': 'mousedown'}},
            {'id': 2, 'pythonEventStr': 'ColumnKeyDown()', 'eventJSON': {'key': 'Escape'}}]}])
        import_code, body_code = split_leading_imports(self.SRC)
        with capture_stream_messages() as msgs:
            python_runner._execute_run(body_code, m_and_e, 'run-1', import_code=import_code)
        tables = [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]
        self.assertEqual([(t['handledEventIds'], t['model'].get('focused_child'), 'during visualization' in t['html'])
                          for t in tables], [([2], None, False), ([1], cell, False)])

    def test_string_cell_action_commands_reach_the_finished_item(self):
        from visualizer_utils import ChildEvent, ForLoopTable
        source = 'for word in ["apple"]:\n    rest = word\n'
        model = {'_type_fingerprint': python_runner._type_fingerprint(ForLoopTable(0, 0, '', '', (), ())),
                 '_source_expr_sig': None}
        key = '0\x00rest = word'
        events = ["PinFocus()", "SearchBoxInput(value=\"r'a'\")",
                  "ActionButtonClick(action='match_strings', copy=False)"]
        from table_visualizer import PhantomColumnCommit
        payload = json.dumps([{'line': 2, 'visIndex': 1, 'model': model, 'events': [
            {'id': i, 'pythonEventStr': repr(PhantomColumnCommit()) if event is None else repr(ChildEvent(key, event)), 'eventJSON': {'type': 'mousedown'}}
            for i, event in enumerate([*events, None])]}])
        import_code, body_code = split_leading_imports(source)
        with capture_stream_messages() as msgs:
            python_runner._execute_run(body_code, payload, 'run-1', import_code=import_code)
        tables = [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]
        self.assertEqual([t['handledEventIds'] for t in tables], [[], [0, 1, 2, 3]])
        commands = tables[-1].get('commands', [])
        self.assertTrue(any('re.findall' in edit.get('text', '') and 'rest' in edit['text']
                            for c in commands for edit in c.get('edits', [])))
        python_runner._held_loop_events[(2, 0)] = [{'id': 99}]
        python_runner._reset_run_state()
        self.assertEqual(python_runner._held_loop_events, {})

    def test_array_cell_loop_reaches_the_editor_as_an_insert(self):
        from visualizer_utils import ChildEvent, ForLoopTable
        source = 'for word in ["apple"]:\n    rest_strings = list(word)\n'
        model = {'_type_fingerprint': python_runner._type_fingerprint(ForLoopTable(0, 0, '', '', (), ())),
                 '_source_expr_sig': None}
        key = '0\x00rest_strings = list(word)'
        events = ['PinFocus()', "ActionButtonClick(action='loop_no_idx', copy=False)"]
        payload = json.dumps([{'line': 2, 'visIndex': 1, 'model': model, 'events': [
            {'id': i, 'pythonEventStr': repr(ChildEvent(key, event)), 'eventJSON': {'type': 'mousedown'}}
            for i, event in enumerate(events)]}])
        imports, body = split_leading_imports(source)
        with capture_stream_messages() as msgs:
            python_runner._execute_run(body, payload, 'run-1', import_code=imports)
        tables = [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]
        self.assertEqual([t['handledEventIds'] for t in tables], [[], [0, 1]])
        edits = [e for c in tables[-1].get('commands', []) for e in c.get('edits', [])]
        self.assertTrue(edits)
        self.assertEqual(edits[0]['afterLine'], 2)
        self.assertIn('rest_strings', edits[0]['text'])
        compile(source + edits[0]['text'] + '\n', '<test>', 'exec')

    def test_the_rows_ignore_the_pinned_iteration(self):
        msgs, tables = self._run(self.SRC, {'5': 2})
        self.assertEqual(tables[-1].rows, (('1', '1'), ('2', '2'), ('3', '3'), ('4', '4'), ('5', '5')))
        # The inline items are still only the pinned iteration's.
        inline = [(m['item']['line'], m['item']['path']) for m in msgs.all()
                  if m.get('type') == 'item' and m['item']['path']]
        self.assertEqual(inline, [(5, [[5, 2]]), (6, [[5, 2]])])

    def test_cells_are_the_values_when_each_statement_ran(self):
        src = (
            "total = 0\n"
            "for n in [10, 20, 30]:\n"
            "    total += n\n"
            "    doubled = total * 2\n"
        )
        _, tables = self._run(src)
        self.assertEqual(self._labels(tables[-1]), ('n', 'total += n', 'doubled = total * 2'))
        self.assertEqual(tables[-1].rows, (('10', '10', '20'), ('20', '30', '60'), ('30', '60', '120')))

    def test_each_cell_also_keeps_a_copy_of_the_value_as_it_was(self):
        """What the table searches, sorts and draws cells with: the value
        itself, copied when the statement ran, so a list appended to later
        does not rewrite the rows before."""
        src = (
            "arr = []\n"
            "for x in [1, 2]:\n"
            "    arr.append(x)\n"
        )
        _, tables = self._run(src)
        values = tables[-1].values
        self.assertEqual(values, ((1, [1]), (2, [1, 2])))
        self.assertIsNot(values[0][1], values[1][1])

    def test_a_value_that_cannot_be_copied_or_was_never_reached_has_none_to_keep(self):
        from visualizer_utils import NO_VALUE
        src = (
            "for i in [1, 2]:\n"
            "    g = (n for n in range(i))\n"
            "    if i == 2:\n"
            "        break\n"
            "    b = i\n"
        )
        _, tables = self._run(src)
        # The `if` and its break are columns too: the condition's value, and
        # the break's none.
        self.assertEqual(tables[-1].values, ((1, NO_VALUE, False, NO_VALUE, 1), (2, NO_VALUE, True, NO_VALUE, NO_VALUE)))
        # The repr is still there for the one that couldn't be copied.
        self.assertTrue(tables[-1].rows[0][1].startswith('<generator'))

    def test_an_accumulators_starting_value_is_kept_too(self):
        from visualizer_utils import NO_VALUE
        _, tables = self._run(self.SRC)
        self.assertEqual([t.init_values for t in tables], [(NO_VALUE, 0)] * 2)

    def test_large_cells_bound_recording_work_before_repr_or_deepcopy(self):
        from visualizer_utils import NO_VALUE
        big = list(range(20000))
        for value in (big, [big, big], {'nested': big}):
            with self.subTest(kind=type(value)), \
                    _mock.patch.object(python_runner, '_copy_of') as copy_value, \
                    _mock.patch.object(python_runner, 'truncate_repr') as repr_value:
                text, snapshot = python_runner._for_table_snapshot(value)
                self.assertIs(snapshot, NO_VALUE)
                self.assertIn('too large to record', text)
                self.assertLess(len(text), 200)
                copy_value.assert_not_called()
                repr_value.assert_not_called()

    def test_large_accumulators_do_not_reach_deepcopy_on_any_iteration(self):
        from visualizer_utils import NO_VALUE
        original = python_runner._copy_of
        for n in (60, 200):
            with _mock.patch.object(python_runner, '_copy_of', wraps=original) as copied:
                _, tables = self._run(
                    f"big = list(range(20000))\nacc = []\nfor i in range({n}):\n    acc.append(big)\n")
            self.assertEqual(len(tables[-1].rows), n)
            self.assertTrue(all(row[1] is NO_VALUE for row in tables[-1].values))
            self.assertTrue(all('too large to record' in row[1] for row in tables[-1].rows))
            # Scalar loop targets and the empty init only; never the growing acc.
            self.assertEqual(copied.call_count, n + 1)

    def test_nested_mutation_never_rewrites_an_earlier_snapshot(self):
        _, tables = self._run(
            "inner = {'items': [0]}\n"
            "acc = [inner, inner]\n"
            "for i in range(3):\n"
            "    inner['items'][0] = i\n"
            "    recorded = acc\n")
        t = tables[-1]
        col = self._labels(t).index('recorded = acc')
        snapshots = [row[col] for row in t.values]
        self.assertEqual([v[0]['items'] for v in snapshots], [[0], [1], [2]])
        self.assertTrue(all(v[0] is v[1] for v in snapshots))
        self.assertIsNot(snapshots[0][0], snapshots[1][0])

    def test_values_play_no_part_in_comparing_tables(self):
        """A value's == can raise or answer elementwise (a numpy array), so
        the tables compare by their reprs alone."""
        from visualizer_utils import ForLoopTable
        a = ForLoopTable(0, 0, '', '', (), (('1',),), values=((1,),))
        self.assertEqual(a, dataclasses.replace(a, values=((2,),)))

    def test_recording_does_not_run_user_code_again(self):
        src = (
            "count = 0\n"
            "for element in [1, 2, 3]:\n"
            "    count += 1\n"
            "    print(element)\n"
        )
        msgs, tables = self._run(src)
        self.assertEqual(msgs.text_of('stdout'), '1\n2\n3\n')
        self.assertEqual(tables[-1].rows, (('1', '1'), ('2', '2'), ('3', '3')))

    def test_rerunning_starts_the_rows_afresh(self):
        self._run(self.SRC)
        src = self.SRC.replace('[1, 2, 3, 4, 5]', '[7, 8]').replace(
            '    count += 1', '    count += 1\n    count += 2')
        _, tables = self._run(src, {'5': 1})
        self.assertEqual([t.rows for t in tables], [(), (('7', '1', '3'), ('8', '4', '6'))])

    def test_an_iteration_cut_short_leaves_its_later_cells_empty(self):
        src = (
            "for i in [1, 2]:\n"
            "    a = i\n"
            "    if i == 2:\n"
            "        break\n"
            "    b = i\n"
        )
        _, tables = self._run(src)
        # a, the condition, the break, then b, which the break kept from running.
        self.assertEqual(tables[-1].rows, (('1', '1', 'False', None, '1'), ('2', '2', 'True', None, None)))

    def test_a_loop_that_raises_still_logs_what_it_did(self):
        msgs, tables = self._run("for i in [1, 2]:\n    x = 10 // (2 - i)\n")
        self.assertEqual(tables[-1].rows, (('1', '10'), ('2', None)))
        self.assertEqual([line for line, *_ in self._table_items(msgs)], [2, 2])

    def test_the_error_that_ended_the_loop_is_marked_as_one(self):
        """The editor keeps the error under the line that raised it while the
        loop shows as its table, so it has to tell that item from the body's
        values -- and from a table cell, which draws a raise the same way."""
        msgs, _ = self._run("for i in [1, 2]:\n    x = 10 // (2 - i)\n")
        items = [m['item'] for m in msgs.all() if m.get('type') == 'item']
        self.assertEqual([(it['line'], it['path']) for it in items if it.get('uncaughtError')],
                         [(2, [[1, 1]])])

    def test_the_last_line_includes_a_multiline_body_and_the_else(self):
        src = (
            "for i in range(1):\n"
            "    for j in range(1):\n"
            "        x = (\n"
            "            i + j\n"
            "        )\n"
            "else:\n"
            "    x = 5\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(t.line, t.end_line) for t in tables], [(1, 7), (2, 5), (2, 5), (1, 7)])

    def test_a_nested_loop_logs_under_the_outer_iteration_it_ran_in(self):
        src = (
            "for i in range(2):\n"
            "    for j in range(3):\n"
            "        y = i * j\n"
        )
        msgs, tables = self._run(src)
        self.assertEqual(self._table_items(msgs), [(3, 2, [], 1),
                                                   (3, 1, [[1, 0]], 2), (3, 1, [[1, 0]], 2),
                                                   (3, 1, [[1, 1]], 2), (3, 1, [[1, 1]], 2),
                                                   (3, 2, [], 1)])
        self.assertEqual(tables[4].rows, (('0', '0'), ('1', '1'), ('2', '2')))
        # The outer loop's columns are its own: `y` is not directly in its
        # body, and the inner loop, which is, is one column.
        self.assertEqual(self._labels(tables[-1]), ('i', 'for j in range(3)'))
        msgs, tables = self._run(src, {'1': 1})
        self.assertEqual(self._table_items(msgs), [(3, 2, [], 1), (3, 1, [[1, 1]], 2), (3, 1, [[1, 1]], 2), (3, 2, [], 1)])

    def test_a_loop_inside_a_function_knows_its_locals_and_indentation(self):
        src = (
            "def f(xs):\n"
            "    count = 0\n"
            "    for x in xs:\n"
            "        count += 1\n"
            "    return count\n"
            "f([7, 8])\n"
        )
        _, tables = self._run(src)
        t = tables[-1]
        self.assertEqual((t.line, t.end_line, t.indent, t.body_indent), (3, 4, '    ', '        '))
        self.assertEqual(t.rows, (('7', '1'), ('8', '2')))
        self.assertEqual(t.defined, frozenset({'xs', 'count', 'x'}))

    def test_a_method_called_on_a_name_is_a_column_of_that_name_after_the_call(self):
        """`arr2.append(x)` returns None, which says nothing: what the line
        does is change arr2, so its column is arr2 as the call left it."""
        src = (
            "arr2 = []\n"
            "for item in [0, 2]:\n"
            "    new_item = item + 1\n"
            "    arr2.append(new_item)\n"
        )
        _, tables = self._run(src)
        t = tables[-1]
        self.assertEqual((self._labels(t), t.rows),
                         (('item', 'new_item = item + 1', 'arr2.append(new_item)'),
                          (('0', '1', '[1]'), ('2', '3', '[1, 3]'))))

    def test_each_column_knows_what_it_shows_and_whether_it_carries_over(self):
        """The subject is the name the column shows, underlined in its header
        by how much of the label it is; an accumulator reads the value the
        iteration before left in it, and none other has a starting value."""
        src = (
            "total, d, seen = 0, {}, set()\n"
            "for x in [1]:\n"
            "    y = x + 1\n"
            "    total += x\n"
            "    total = total + y\n"
            "    d[x] = y\n"
            "    a, b = x, y\n"
            "    seen.add(x)\n"
            "    print(x)\n"
            "    s = []\n"
            "    s.append(x)\n"
            "    x += 1\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(c.label, c.subject, c.underline, c.accumulator, c.in_place) for c in tables[-1].columns], [
            ('x', 'x', 0, False, False),
            ('y = x + 1', 'y', 1, False, False),
            ('total += x', 'total', 5, True, False),
            # Reads the total the line above just set, not last iteration's.
            ('total = total + y', 'total', 5, False, False),
            ('d[x] = y', None, 4, False, False),
            ('a, b = x, y', None, 4, False, False),
            ('seen.add(x)', 'seen', 4, True, True),
            # Set fresh earlier in the same iteration: nothing carries over.
            ('s = []', 's', 1, False, False),
            ('s.append(x)', 's', 1, False, True),
            # The loop sets x itself each time round.
            ('x += 1', 'x', 1, False, False),
        ])

    IF_SRC = (
        "total = 0\n"
        "evens = []\n"
        "for x in [3, 8, 5]:\n"
        "    if x % 2 == 0:\n"
        "        evens.append(x)\n"
        "        tag = 'even'\n"
        "    elif x > 4:\n"
        "        tag = 'big'\n"
        "    else:\n"
        "        total += x\n"
        "        tag = 'odd'\n"
        "    done = True\n"
    )

    def test_statements_inside_an_if_are_columns_under_its_branch(self):
        """An `if` chain is a column per condition and per statement in its
        branches, each knowing the branch it is in by `path`: (the chain's
        first line, the branch's index, its header, its body's first and last
        lines). A condition column is `cond`, and an `elif` is a branch of the
        same chain rather than an `if` nested in the `else`."""
        _, tables = self._run(self.IF_SRC)
        t = tables[-1]
        if_branch = (4, 0, 'if x % 2 == 0', 5, 6)
        elif_branch = (4, 1, 'elif x > 4', 8, 8)
        else_branch = (4, 2, 'else', 10, 11)
        self.assertEqual([(c.label, c.span, c.subject, c.accumulator, c.cond, c.path, c.indent)
                          for c in t.columns], [
            ('x', None, 'x', False, False, (), None),
            ('if x % 2 == 0', None, None, False, True, (if_branch,), '    '),
            ('evens.append(x)', (5, 5), 'evens', True, False, (if_branch,), '        '),
            ("tag = 'even'", (6, 6), 'tag', False, False, (if_branch,), '        '),
            ('elif x > 4', None, None, False, True, (elif_branch,), '    '),
            ("tag = 'big'", (8, 8), 'tag', False, False, (elif_branch,), '        '),
            ('total += x', (10, 10), 'total', True, False, (else_branch,), '        '),
            ("tag = 'odd'", (11, 11), 'tag', False, False, (else_branch,), '        '),
            ('done = True', (12, 12), 'done', False, False, (), '    '),
        ])

    def test_a_branch_not_taken_leaves_its_cells_empty(self):
        """A condition's cell is its value; an `elif` that was never tested
        has none, as does every statement in a branch that didn't run."""
        _, tables = self._run(self.IF_SRC)
        self.assertEqual(tables[-1].rows, (
            ('3', 'False', None, None, 'False', None, '3', "'odd'", 'True'),
            ('8', 'True', '[8]', "'even'", None, None, None, None, 'True'),
            ('5', 'False', None, None, 'True', "'big'", None, None, 'True'),
        ))

    def test_ifs_nest_and_their_paths_say_so(self):
        """An `if` in a branch is a chain of its own, its path continuing the
        branch's; an `if` in an `else:` block -- not an `elif` -- nests too."""
        src = (
            "for x in [1]:\n"
            "    if x:\n"
            "        if x > 1:\n"
            "            y = 1\n"
            "    else:\n"
            "        if x < 0:\n"
            "            y = 2\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(c.label, tuple(p[:3] for p in c.path)) for c in tables[-1].columns], [
            ('x', ()),
            ('if x', ((2, 0, 'if x'),)),
            ('if x > 1', ((2, 0, 'if x'), (3, 0, 'if x > 1'))),
            ('y = 1', ((2, 0, 'if x'), (3, 0, 'if x > 1'))),
            ('if x < 0', ((2, 1, 'else'), (6, 0, 'if x < 0'))),
            ('y = 2', ((2, 1, 'else'), (6, 0, 'if x < 0'))),
        ])

    def test_a_guard_is_a_branch_like_any_other(self):
        """What the table writes from an iteration's menu, or its Filter
        button: `if cond: continue`. Drawn as any `if` is, so it can be
        changed later: its `continue` or `break` a placeholder, there being
        no value to show -- one on its `if`'s line, too."""
        src = (
            "for x in [1, 2]:\n"
            "    if x == 1: continue\n"
            "    if x == 5:\n"
            "        break\n"
            "    y = x\n"
        )
        _, tables = self._run(src)
        t = tables[-1]
        self.assertEqual([(c.label, c.span, c.cond, c.placeholder) for c in t.columns], [
            ('x', None, False, False),
            ('if x == 1', None, True, False),
            ('continue', (2, 2), False, True),
            ('if x == 5', None, True, False),
            ('break', (4, 4), False, True),
            ('y = x', (5, 5), False, False),
        ])
        self.assertEqual(t.rows, (('1', 'True', None, None, None, None), ('2', 'False', None, 'False', None, '2')))

    def test_an_empty_if_is_a_branch_with_a_placeholder_for_its_pass(self):
        """What the table writes for a new `if`, `elif` or `else`: a `pass`,
        to be written over. Unlike a guard, it is a branch waiting for its
        lines, so it is drawn: its `pass` a column showing nothing, whose
        cells stay empty however often the branch runs."""
        src = (
            "for x in [1, 2]:\n"
            "    if x > 1:\n"
            "        pass\n"
            "    else:\n"
            "        pass\n"
            "    y = x\n"
        )
        _, tables = self._run(src)
        t = tables[-1]
        if_branch, else_branch = (2, 0, 'if x > 1', 3, 3), (2, 1, 'else', 5, 5)
        self.assertEqual([(c.label, c.span, c.subject, c.cond, c.placeholder, c.path, c.indent)
                          for c in t.columns], [
            ('x', None, 'x', False, False, (), None),
            ('if x > 1', None, None, True, False, (if_branch,), '    '),
            ('pass', (3, 3), None, False, True, (if_branch,), '        '),
            ('pass', (5, 5), None, False, True, (else_branch,), '        '),
            ('y = x', (6, 6), 'y', False, False, (), '    '),
        ])
        self.assertEqual(t.rows, (('1', 'False', None, None, '1'), ('2', 'True', None, None, '2')))

    def test_the_table_carries_the_loops_own_lines(self):
        """What reordering an `if`'s branches rewrites them from: the loop's
        source, first line to last."""
        _, tables = self._run(self.IF_SRC)
        self.assertEqual(tables[-1].source, tuple(self.IF_SRC.split('\n')[2:12]))

    def test_a_branch_with_no_column_of_its_own_draws_its_first_line(self):
        """An `else` whose lines are none of them columns -- a print -- still
        has to be there to be found: its first line stands in for it, as a
        `pass` does, showing nothing."""
        src = (
            "for x in [1, 2]:\n"
            "    if x > 1:\n"
            "        y = x\n"
            "    else:\n"
            "        print(x)\n"
            "        print(x)\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(c.label, c.span, c.placeholder, c.path[-1][1] if c.path else None)
                          for c in tables[-1].columns], [
            ('x', None, False, None),
            ('if x > 1', None, False, 0),
            ('y = x', (3, 3), False, 0),
            ('print(x)', (5, 5), True, 1),
        ])

    def test_an_accumulator_starts_from_its_value_before_the_loop(self):
        """Taken as the loop starts, so the empty table logged then has it
        too, and as it was then: the loop appending to it later doesn't
        rewrite it."""
        src = (
            "arr2 = []\n"
            "for item in [1, 2]:\n"
            "    arr2.append(item)\n"
        )
        _, tables = self._run(src)
        self.assertEqual([t.init for t in tables], [(None, '[]'), (None, '[]')])

    def test_an_accumulator_never_set_before_the_loop_has_no_starting_value(self):
        """The loop dies on its first iteration, and its table says why."""
        msgs, tables = self._run("for x in [1, 2]:\n    total += x\n")
        self.assertEqual([(t.init, t.rows) for t in tables], [((None, None), ()), ((None, None), (('1', None),))])
        errors = [m['item']['line'] for m in msgs.all() if m.get('type') == 'item' and m['item'].get('uncaughtError')]
        self.assertEqual(errors, [2])

    def test_an_accumulator_starts_from_a_local_inside_a_function(self):
        src = (
            "total = 100\n"
            "def f(xs):\n"
            "    total = 5\n"
            "    for x in xs:\n"
            "        total += x\n"
            "    return total\n"
            "f([1])\n"
        )
        _, tables = self._run(src)
        self.assertEqual(tables[-1].init, (None, '5'))

    def test_a_local_not_yet_set_does_not_start_from_a_global_of_its_name(self):
        """Python raises UnboundLocalError there rather than reading the
        global, so the table mustn't show the global as where it starts."""
        src = (
            "total = 100\n"
            "def f(xs):\n"
            "    for x in xs:\n"
            "        total += x\n"
            "f([1])\n"
        )
        _, tables = self._run(src)
        self.assertEqual(tables[-1].init, (None, None))

    def test_an_accumulator_knows_the_line_that_last_set_it_before_the_loop(self):
        """What setting its starting value rewrites. Only an assignment of the
        name alone, the last thing before the loop to touch it at all: one
        changed after it would undo whatever was written over it, so then
        there is no such line and a new one goes in above the loop."""
        src = (
            "total = (\n"
            "    0\n"
            ")\n"
            "arr2 = []\n"
            "arr2.append(9)\n"
            "seen: set = set()\n"
            "for x in [1]:\n"
            "    total += x\n"
            "    arr2.append(x)\n"
            "    seen.add(x)\n"
        )
        _, tables = self._run(src)
        self.assertEqual([c.init_span for c in tables[-1].columns], [None, (1, 3), None, None])

    def test_an_accumulators_setting_line_is_looked_for_in_the_loops_own_block(self):
        src = (
            "total = 1\n"
            "if True:\n"
            "    for x in [1]:\n"
            "        total += x\n"
            "total = 5\n"
            "for x in [1]:\n"
            "    total += x\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(t.line, t.columns[1].init_span) for t in tables[1::2]], [(3, None), (6, (5, 5))])

    def test_a_long_loop_says_how_many_rows_it_left_out(self):
        _, tables = self._run(f"for i in range({python_runner.MAX_FOR_TABLE_ROWS + 3}):\n    pass\n")
        self.assertEqual((len(tables[-1].rows), tables[-1].hidden_rows), (python_runner.MAX_FOR_TABLE_ROWS, 3))

    def test_insert_lines_goes_out_as_unlinked_new_code(self):
        from visualizer_utils import InsertLines
        self.assertEqual(
            _commands_to_dicts([InsertLines(((4, 'total = 0'), (6, '    total += x')))],
                               line=6, idx_in_line=1, model=None, source_code=''),
            [{'type': 'NewCode', 'triggerLine': 6, 'triggerVisIndex': 1, 'imports': [], 'edits': [
                {'type': 'insert', 'afterLine': 4, 'text': 'total = 0'},
                {'type': 'insert', 'afterLine': 6, 'text': '    total += x'},
            ]}])


class TestNestedLoopTable(unittest.TestCase):
    """A loop directly in another loop's body -- or in a branch there -- is a
    column of the outer loop's table, whose cell in each iteration is the
    inner loop's own finished table for that iteration."""

    SRC = (
        "l_of_ls = [[1, 2, 3], [4, 5, 6]]\n"
        "total = 0\n"
        "for l in l_of_ls:\n"
        "    for x in l:\n"
        "        total += x\n"
    )

    def _run(self, source_code, loop_selections=None):
        return TestForLoopTable._run(self, source_code, loop_selections)

    @staticmethod
    def _outer(tables, line=3):
        return [t for t in tables if t.line == line and not t.running][-1]

    def test_the_inner_loop_is_a_column_of_the_outer_table(self):
        from visualizer_utils import ForLoopColumn
        _, tables = self._run(self.SRC)
        outer = self._outer(tables)
        self.assertEqual(outer.columns, (ForLoopColumn('l', subject='l'),
                                         ForLoopColumn('for x in l', span=(4, 5), indent='    ', loop=True)))

    def test_each_iteration_holds_the_inner_loops_table_for_it(self):
        _, tables = self._run(self.SRC)
        outer = self._outer(tables)
        inner = [row[1] for row in outer.values]
        self.assertEqual([(t.line, t.rows, t.init, t.running) for t in inner],
                         [(4, (('1', '1'), ('2', '3'), ('3', '6')), (None, '0'), False),
                          (4, (('4', '10'), ('5', '15'), ('6', '21')), (None, '6'), False)])
        self.assertEqual([row[1] for row in outer.rows], ['3 iterations', '3 iterations'])

    def test_every_iterations_inner_table_is_kept_with_the_outer_loop_pinned(self):
        _, tables = self._run(self.SRC, loop_selections={'3': 1})
        outer = self._outer(tables)
        self.assertEqual([row[1].rows[0] for row in outer.values], [('1', '1'), ('4', '10')])

    def test_a_loop_in_a_branch_and_a_while_are_columns_too(self):
        src = (
            "for i in range(3):\n"
            "    if i > 0:\n"
            "        n = i\n"
            "        while n:\n"
            "            n -= 1\n"
        )
        _, tables = self._run(src)
        outer = self._outer(tables, line=1)
        self.assertEqual([(c.label, c.loop) for c in outer.columns],
                         [('i', False), ('if i > 0', False), ('n = i', False), ('while n', True)])
        self.assertEqual([row[3].rows if row[3] is not NO_VALUE else None for row in outer.values],
                         [None, (('0',),), (('1',), ('0',))])
        self.assertEqual([row[3] for row in outer.rows], [None, '1 iteration', '2 iterations'])

    def test_three_deep_nests_twice(self):
        src = (
            "for a in [[[1, 2]], [[3]]]:\n"
            "    for b in a:\n"
            "        for c in b:\n"
            "            d = c\n"
        )
        _, tables = self._run(src)
        outer = self._outer(tables, line=1)
        middle = outer.values[0][1]
        self.assertEqual([c.label for c in middle.columns], ['b', 'for c in b'])
        self.assertEqual(middle.values[0][1].rows, (('1', '1'), ('2', '2')))


class TestWhileLoopTable(unittest.TestCase):
    """A `while` loop logs its table as a `for` does (see TestForLoopTable):
    once as it starts and once as it ends, on its last line, a row per
    iteration and a column per statement directly in its body. It binds no
    names, so none of its columns is one."""

    SRC = (
        "count = 0\n"
        "total = 0\n"
        "while count < 3:\n"
        "    count += 1\n"
        "    total += count\n"
        "\n"
        "total\n"
    )

    def _run(self, source_code, loop_selections=None):
        return TestForLoopTable._run(self, source_code, loop_selections)

    @staticmethod
    def _labels(table):
        return tuple(c.label for c in table.columns)

    def test_the_table_is_an_item_on_the_loops_last_line(self):
        msgs, _ = self._run(self.SRC)
        # Line 5's own site is the assignment's; the table takes the next.
        self.assertEqual(TestForLoopTable._table_items(msgs), [(5, 1, [], 3)] * 2)
        self.assertEqual([m['item'].get('forLoopRunning') for m in msgs.all()
                          if m.get('type') == 'item' and 'forLoopLine' in m['item']], [True, None])

    def test_the_example_records_a_row_per_iteration(self):
        from visualizer_utils import ForLoopColumn, ForLoopTable
        _, tables = self._run(self.SRC)
        before = ForLoopTable(
            line=3, end_line=5, indent='', body_indent='    ',
            columns=(ForLoopColumn('count += 1', span=(4, 4), subject='count', underline=5,
                                   accumulator=True, init_span=(1, 1), indent='    '),
                     ForLoopColumn('total += count', span=(5, 5), subject='total', underline=5,
                                   accumulator=True, init_span=(2, 2), indent='    ')),
            rows=(),
            targets=(),
            defined=frozenset({'count', 'total'}),
            body_lines=(4, 5),
            running=True,
            init=('0', '0'),
            keyword='while',
        )
        self.assertEqual(tables, [before, dataclasses.replace(
            before, rows=(('1', '1'), ('2', '3'), ('3', '6')), running=False)])

    def test_an_if_in_the_body_is_a_chain_of_columns_and_a_break_ends_the_rows(self):
        src = (
            "n = 6\n"
            "steps = 0\n"
            "while True:\n"
            "    if n == 1:\n"
            "        break\n"
            "    n = n // 2 if n % 2 == 0 else 3 * n + 1\n"
            "    steps += 1\n"
        )
        _, tables = self._run(src)
        t = tables[-1]
        self.assertEqual(self._labels(t), ('if n == 1', 'break', 'n = n // 2 if n % 2 == 0 else 3 * n + 1',
                                           'steps += 1'))
        # 6 3 10 5 16 8 4 2 1: eight steps, and a ninth iteration that breaks.
        self.assertEqual([row[0] for row in t.rows], ['False'] * 8 + ['True'])
        self.assertEqual(t.rows[-1][2:], (None, None))
        self.assertEqual(t.rows[-2][2:], ('1', '8'))

    def test_a_loop_nested_in_it_has_a_table_of_its_own(self):
        src = (
            "i = 0\n"
            "while i < 2:\n"
            "    for j in range(2):\n"
            "        k = i + j\n"
            "    i += 1\n"
        )
        _, tables = self._run(src)
        self.assertEqual([(t.line, t.keyword, self._labels(t)) for t in tables if not t.running], [
            (3, 'for', ('j', 'k = i + j')),
            (3, 'for', ('j', 'k = i + j')),
            (2, 'while', ('for j in range(2)', 'i += 1')),
        ])
        self.assertEqual(tables[-1].rows, (('2 iterations', '1'), ('2 iterations', '2')))

    def test_its_else_is_not_its_body(self):
        src = (
            "x = 0\n"
            "while x < 1:\n"
            "    x += 1\n"
            "else:\n"
            "    y = 5\n"
        )
        msgs, tables = self._run(src)
        self.assertEqual((tables[-1].end_line, tables[-1].body_lines), (5, (3, 3)))
        self.assertEqual(TestForLoopTable._table_items(msgs), [(5, 1, [], 2)] * 2)


class TestStreamCap(unittest.TestCase):
    """A loop the editor has pinned to no iteration streams only its first
    MAX_STREAMED_ITERATIONS: past those, every item would only replace the one
    before it on screen. Without this, a loop that never ends -- or just a
    long one -- buries the editor in items until the next edit kills the run.
    Nothing is stopped: the loop runs on, as long as it takes."""

    def setUp(self):
        self._saved = python_runner.MAX_STREAMED_ITERATIONS

    def tearDown(self):
        python_runner.MAX_STREAMED_ITERATIONS = self._saved

    def _run(self, source_code, loop_selections=None):
        return TestForLoopTable._run(self, source_code, loop_selections)

    def test_a_while_streams_only_its_first_iterations_and_runs_to_the_end(self):
        python_runner.MAX_STREAMED_ITERATIONS = 3
        msgs, tables = self._run("i = 0\nwhile i < 10:\n    i += 1\nafter = i\n")
        items = TestLoopIterations._items(msgs.all())
        self.assertEqual([path for line, _, path, _ in items if line == 3], [[[2, 0]], [[2, 1]], [[2, 2]]])
        self.assertEqual([value for line, _, _, value in items if line == 4], ['10'])
        self.assertEqual(len(tables[-1].rows), 10)

    def test_an_unpinned_loop_streams_only_its_first_iterations(self):
        python_runner.MAX_STREAMED_ITERATIONS = 3
        msgs, tables = self._run("for i in range(10):\n    x = i\n")
        self.assertEqual([path for line, _, path, _ in TestLoopIterations._items(msgs.all()) if line == 2],
                         [[[1, 0]], [[1, 1]], [[1, 2]]])
        # Its table and its count are still the whole loop's.
        self.assertEqual(len(tables[-1].rows), 10)
        self.assertEqual(TestLoopIterations._loops(msgs.all()), [(1, [], 10)])

    def test_a_pinned_iteration_streams_wherever_it_is(self):
        python_runner.MAX_STREAMED_ITERATIONS = 3
        msgs, _ = self._run("for i in range(10):\n    x = i\n", loop_selections={'1': 7})
        self.assertEqual([path for line, _, path, _ in TestLoopIterations._items(msgs.all()) if line == 2],
                         [[[1, 7]]])

    def test_a_loop_inside_a_late_iteration_is_not_streamed_either(self):
        python_runner.MAX_STREAMED_ITERATIONS = 2
        msgs, _ = self._run("for i in range(3):\n    for j in range(1):\n        x = j\n")
        self.assertEqual([path for line, _, path, _ in TestLoopIterations._items(msgs.all()) if line == 3],
                         [[[1, 0], [2, 0]], [[1, 1], [2, 0]]])

    def test_nested_unpinned_loops_stream_their_first_iterations_between_them(self):
        """Each would stream its first iterations in every iteration of the
        loop around it, so a loop in a loop streamed the square of them -- a
        million for two of a thousand -- the first time it runs, before the
        editor knows to pin either. Their iteration numbers multiply against
        the one cap: the loop around them early, the inner one later."""
        python_runner.MAX_STREAMED_ITERATIONS = 4
        msgs, tables = self._run("for i in range(3):\n    for j in range(3):\n        x = j\n")
        self.assertEqual([[k for _, k in path] for line, _, path, _ in TestLoopIterations._items(msgs.all())
                          if line == 3], [[0, 0], [0, 1], [0, 2], [1, 0], [1, 1], [2, 0]])
        # Every iteration is still in the tables.
        self.assertEqual([len(cell.rows) for _, cell in tables[-1].values], [3, 3, 3])

    def test_a_functions_calls_are_not_cut_off(self):
        """A function is a loop over its calls, but the editor shows whichever
        call came last: cutting them off would leave an earlier one showing."""
        python_runner.MAX_STREAMED_ITERATIONS = 2
        msgs, _ = self._run("def f(a):\n    b = a\n    return b\nf(0)\nf(1)\nf(2)\nf(3)\n")
        self.assertEqual([path for line, _, path, _ in TestLoopIterations._items(msgs.all()) if line == 2],
                         [[[1, 0]], [[1, 1]], [[1, 2]], [[1, 3]]])


class TestLiveLoopTables(unittest.TestCase):
    """A loop still going a moment after it started sends its table as it
    goes: the rows so far, still running, from the hooks that run in its body
    -- so a loop that never ends shows what it is doing. Nothing is stopped.
    Past the rows a table keeps, it is sent once more and no longer.

    These run on a clock of their own, which moves on by a tick each time it
    is read."""

    def setUp(self):
        self._saved = (python_runner._clock, python_runner.MAX_FOR_TABLE_ROWS)

    def tearDown(self):
        python_runner._clock, python_runner.MAX_FOR_TABLE_ROWS = self._saved

    def _ticking(self, tick):
        ticks = itertools.count(0, tick)
        python_runner._clock = lambda: next(ticks)

    def _run(self, source_code, loop_selections=None):
        return TestForLoopTable._run(self, source_code, loop_selections)

    @staticmethod
    def _table_items(msgs):
        return [m['item'] for m in msgs.all() if m.get('type') == 'item' and 'forLoopLine' in m['item']]

    def test_a_loop_that_ends_in_no_time_sends_nothing_more(self):
        self._ticking(0)
        _, tables = self._run("for i in range(5):\n    x = i\n")
        self.assertEqual([(t.running, len(t.rows)) for t in tables], [(True, 0), (False, 5)])

    def test_a_slow_one_sends_its_rows_so_far(self):
        self._ticking(0.1)
        _, tables = self._run("for i in range(5):\n    x = i\n")
        live = tables[1:-1]
        self.assertTrue(live)
        self.assertTrue(all(t.running and t.rows for t in live))
        # Each is the start of the finished one: the same rows, the last of
        # them as far as it had got.
        for t in live:
            self.assertEqual(t.rows[:-1], tables[-1].rows[:len(t.rows) - 1])
        self.assertEqual((tables[-1].running, len(tables[-1].rows)), (False, 5))

    def test_past_the_rows_it_keeps_it_is_sent_once_more_and_then_no_longer(self):
        python_runner.MAX_FOR_TABLE_ROWS = 3
        self._ticking(0.1)
        _, tables = self._run("i = 0\nwhile i < 200:\n    i += 1\n")
        live = tables[1:-1]
        self.assertEqual([t.hidden_rows > 0 for t in live], [False] * (len(live) - 1) + [True])
        self.assertEqual(len(live[-1].rows), 3)

    def test_it_goes_out_as_the_tables_item_without_moving_the_steps_on(self):
        """The same widget, under the same path, at the step the one logged
        as the loop starts has: a checkpoint 3 run finds every later widget
        where it would have been without it."""
        src = "for i in range(5):\n    x = i\ny = 1\n"
        self._ticking(0)
        quiet, _ = self._run(src)
        self._ticking(0.1)
        msgs, _ = self._run(src)
        items = self._table_items(msgs)
        self.assertGreater(len(items), 2)
        self.assertEqual({(t['line'], t['visIndex'], json.dumps(t['path'])) for t in items}, {(2, 1, '[]')})
        self.assertEqual({t['execution_step'] for t in items[:-1]}, {items[0]['execution_step']})
        after = lambda m: [it['execution_step'] for it in TestPoolWorkerCheckpoint3._items(m.all()) if it['line'] == 3]
        self.assertEqual(after(msgs), after(quiet))

    def test_a_loop_still_going_in_a_loops_body_says_how_far_it_has_got(self):
        """Its cell is its finished table, which a while that runs long -- or
        never ends -- doesn't have yet: the row the outer loop is in says how
        many iterations it has run so far instead of nothing."""
        self._ticking(0.1)
        _, tables = self._run("for j in range(2):\n    i = 0\n    while i < 30:\n        i += 1\n")
        outer = [t for t in tables if t.line == 1]
        so_far = [t.rows[-1][-1] for t in outer if t.running and t.rows]
        self.assertTrue(any(re.fullmatch(r'\d+ iterations? so far', text or '') for text in so_far), so_far)
        self.assertEqual([row[-1] for row in outer[-1].rows], ['30 iterations', '30 iterations'])

    def test_a_loop_inside_a_pinned_iteration_goes_out_under_it(self):
        self._ticking(0.1)
        msgs, _ = self._run("for j in range(2):\n    for i in range(3):\n        x = i\n", loop_selections={'1': 1})
        inner = [t for t in self._table_items(msgs) if t['forLoopLine'] == 2]
        self.assertGreater(len(inner), 2)
        self.assertEqual({json.dumps(t['path']) for t in inner}, {'[[1, 1]]'})

    def test_an_inner_loop_running_on_sends_the_outer_ones_rows_too(self):
        self._ticking(0.1)
        _, tables = self._run("for j in range(3):\n    k = 0\n    while k < 4:\n        k += 1\n")
        outer = [t for t in tables if t.line == 1]
        self.assertTrue(any(t.running and t.rows for t in outer))

    def test_a_warm_sends_none(self):
        """It has no run to send them to, and holds what it would send for
        the one that arrives -- which is past this loop by then."""
        self._ticking(0.1)
        imports, body = split_leading_imports("for i in range(5):\n    x = i\n")
        try:
            with capture_stream_messages():
                python_runner._execute_run(body, '', '', import_code=imports, checkpoint3_target=(99, 0))
            held = [m['item'] for m in python_runner._held or [] if m.get('type') == 'item']
        finally:
            python_runner._held = None
        self.assertEqual([bool(t.get('forLoopRunning')) for t in held if 'forLoopLine' in t], [True, False])


def fake_stdin(test):
    """Point the runner's protocol fd at a pipe for the duration of `test`.

    Restores the non-blocking flag too: leaving it set would let a later test
    drain the real fd 0, which blocks when pytest is run with a terminal.
    """
    r, w = os.pipe()
    saved = (python_runner._stdin_fd, python_runner._stdin_buf, python_runner._stdin_nonblocking)

    def restore():
        (python_runner._stdin_fd, python_runner._stdin_buf,
         python_runner._stdin_nonblocking) = saved
        for fd in (r, w):
            try:
                os.close(fd)
            except OSError:
                pass

    test.addCleanup(restore)
    python_runner._stdin_fd, python_runner._stdin_buf = r, b''
    python_runner._stdin_nonblocking = False
    return r, w


class TestStdinProtocolReader(unittest.TestCase):
    """One reader owns the protocol fd.

    The handshake used to use `sys.stdin.readline()`, whose TextIOWrapper reads
    ahead: bytes it buffers are invisible to a later raw read, so a message
    arriving hard behind another would vanish. These share one buffer instead.
    """

    def setUp(self):
        self.r, self.w = fake_stdin(self)

    def test_a_line_is_read_back(self):
        os.write(self.w, b'{"type": "run"}\n')
        self.assertEqual(read_stdin_line(), '{"type": "run"}')

    def test_a_message_arriving_behind_another_is_not_lost(self):
        # The two land in one read. The second must survive for the drain.
        os.write(self.w, b'{"type": "run"}\n{"type": "events"}\n')
        self.assertEqual(read_stdin_line(), '{"type": "run"}')
        python_runner.unblock_stdin()
        self.assertEqual(drain_stdin_lines(), ['{"type": "events"}'])

    def test_draining_an_empty_pipe_does_not_block(self):
        python_runner.unblock_stdin()
        self.assertEqual(drain_stdin_lines(), [])

    def test_a_partial_line_waits_for_its_newline(self):
        python_runner.unblock_stdin()
        os.write(self.w, b'{"type": "ev')
        self.assertEqual(drain_stdin_lines(), [])
        os.write(self.w, b'ents"}\n')
        self.assertEqual(drain_stdin_lines(), ['{"type": "events"}'])

    def test_the_drain_returns_everything_pending_in_order(self):
        python_runner.unblock_stdin()
        os.write(self.w, b'one\ntwo\nthree\n')
        self.assertEqual(drain_stdin_lines(), ['one', 'two', 'three'])


class TestHandledEventReporting(unittest.TestCase):
    """An item says which of the queued events it actually applied.

    The editor used to infer this from the snapshot it sent, which is wrong
    whenever the runner declines to replay -- the events were dropped from the
    queue having never reached a visualizer.
    """

    SRC = "x = 5\n"

    class SeenVis:
        def can_visualize(value):
            return isinstance(value, int)

        def init_model(value, get_visualizer):
            return {'seen': []}

        def visualize(value, model, get_visualizer):
            return f"<i>{','.join(model['seen'])}</i>"

        def update(event, var_and_exp, model, value, get_visualizer):
            return {'seen': model['seen'] + [event['eventJSON']['type']]}, []

    def _items(self, models_and_events):
        saved = python_runner._visualizers
        python_runner._visualizers = lambda: [self.SeenVis]
        try:
            import_code, body_code = split_leading_imports(self.SRC)
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body_code, json.dumps(models_and_events), 'run-1',
                                           import_code=import_code)
        finally:
            python_runner._visualizers = saved
        return [m['item'] for m in msgs.all() if m.get('type') == 'item']

    def _event(self, event_id, kind):
        return {'line': 1, 'visIndex': 0, 'id': event_id,
                'pythonEventStr': 'lambda e: None', 'eventJSON': {'type': kind}}

    def test_a_run_with_no_events_reports_none_handled(self):
        item = self._items([])[0]
        self.assertEqual(item['handledEventIds'], [])

    def test_replayed_events_are_reported_by_id(self):
        # The model has to come from a real run, so its fingerprint matches.
        model = self._items([])[0]['model']
        item = self._items([{'line': 1, 'visIndex': 0, 'model': model,
                             'events': [self._event(7, 'mousemove'), self._event(8, 'mouseup')]}])[0]

        self.assertEqual(item['handledEventIds'], [7, 8])
        self.assertIn('mousemove,mouseup', item['html'])

    def test_each_update_is_reported_with_the_model_before_and_after(self):
        # For the study log: one entry per `update` call, with the model as it
        # went in and came out, even when the visualizer mutates it in place.
        model = self._items([])[0]['model']
        item = self._items([{'line': 1, 'visIndex': 0, 'model': model,
                             'events': [self._event(7, 'mousemove'), self._event(8, 'mouseup')]}])[0]
        self.assertEqual(item['updates'], [
            {'event': self._event(7, 'mousemove'), 'modelBefore': {'seen': []},
             'modelAfter': {'seen': ['mousemove']}, 'commands': []},
            {'event': self._event(8, 'mouseup'), 'modelBefore': {'seen': ['mousemove']},
             'modelAfter': {'seen': ['mousemove', 'mouseup']}, 'commands': []},
        ])

    def test_an_item_with_no_updates_has_no_updates_key(self):
        self.assertNotIn('updates', self._items([])[0])

    def test_a_note_json_cannot_encode_is_stringified_not_fatal(self):
        # The item is written with json.dumps inside a try that swallows
        # failures, so an unencodable note would drop the whole item -- html,
        # commands, the events it retired -- with nothing to show for it.
        from visualizer_utils import study_note

        class BadNoteVis(self.SeenVis):
            def update(event, var_and_exp, model, value, get_visualizer):
                study_note(picked={'a', 'b'})
                return {'seen': model['seen'] + [event['eventJSON']['type']]}, []
        saved = self.SeenVis
        self.SeenVis = BadNoteVis
        try:
            model = self._items([])[0]['model']
            items = self._items([{'line': 1, 'visIndex': 0, 'model': model,
                                  'events': [self._event(7, 'mouseup')]}])
        finally:
            self.SeenVis = saved
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['handledEventIds'], [7])
        picked = items[0]['updates'][0]['notes']['picked']
        self.assertIsInstance(picked, str)
        self.assertIn('a', picked)

    def test_an_update_that_raises_still_gets_an_entry(self):
        from visualizer_utils import study_note

        class RaisingVis(self.SeenVis):
            def update(event, var_and_exp, model, value, get_visualizer):
                study_note(action='about-to-fail')
                raise ValueError('nope')
        saved = self.SeenVis
        self.SeenVis = RaisingVis
        try:
            model = self._items([])[0]['model']
            item = self._items([{'line': 1, 'visIndex': 0, 'model': model,
                                 'events': [self._event(7, 'mouseup')]}])[0]
        finally:
            self.SeenVis = saved
        self.assertEqual(len(item['updates']), 1)
        entry = item['updates'][0]
        self.assertEqual(entry['error'], 'ValueError: nope')
        self.assertEqual(entry['notes'], {'action': 'about-to-fail'})
        self.assertEqual(entry['modelBefore'], {'seen': []})
        self.assertNotIn('modelAfter', entry)
        self.assertIn('ValueError', item['html'])

    def test_what_update_notes_rides_on_its_entry(self):
        # `study_note` is how handling code says what an event meant to it
        # ("this mousemove is dragging out a segment"): it lands on that one
        # update's entry, and never leaks into the next.
        from visualizer_utils import study_note

        class NotingVis(self.SeenVis):
            def update(event, var_and_exp, model, value, get_visualizer):
                if event['eventJSON']['type'] == 'mousemove':
                    study_note(action='drag-segment')
                    study_note(chars=3)
                return {'seen': model['seen'] + [event['eventJSON']['type']]}, []
        saved = self.SeenVis
        self.SeenVis = NotingVis
        try:
            model = self._items([])[0]['model']
            item = self._items([{'line': 1, 'visIndex': 0, 'model': model,
                                 'events': [self._event(7, 'mousemove'), self._event(8, 'mouseup')]}])[0]
        finally:
            self.SeenVis = saved
        self.assertEqual([u.get('notes') for u in item['updates']],
                         [{'action': 'drag-segment', 'chars': 3}, None])

    def test_an_event_queued_after_dispatch_is_picked_up(self):
        # The editor keeps sending while a run is in flight; a visualizer is
        # reached long before the program ends, so the run answers the newest
        # events rather than only the ones it launched with.
        model = self._items([])[0]['model']
        _, w = fake_stdin(self)
        python_runner.unblock_stdin()
        os.write(w, (json.dumps({'type': 'events', 'events': [self._event(9, 'mouseup')]}) + '\n').encode())

        item = self._items([{'line': 1, 'visIndex': 0, 'model': model}])[0]

        self.assertEqual(item['handledEventIds'], [9])
        self.assertIn('mouseup', item['html'])

    def test_a_late_event_for_an_unknown_widget_is_left_queued(self):
        # No model for that widget in this run, so nothing replays onto it and
        # the editor has to keep the event for next time.
        _, w = fake_stdin(self)
        python_runner.unblock_stdin()
        late = {**self._event(9, 'mouseup'), 'line': 99}
        os.write(w, (json.dumps({'type': 'events', 'events': [late]}) + '\n').encode())

        item = self._items([])[0]

        self.assertEqual(item['handledEventIds'], [])

    def test_events_the_runner_declines_to_replay_are_not_reported(self):
        # A model whose fingerprint no longer matches is rebuilt, and its
        # events belong to what was there before -- so they go unapplied and
        # must stay queued rather than being silently dropped.
        model = self._items([])[0]['model']
        stale = {**model, '_type_fingerprint': 'something else'}
        item = self._items([{'line': 1, 'visIndex': 0, 'model': stale,
                             'events': [self._event(7, 'mousemove')]}])[0]

        self.assertEqual(item['handledEventIds'], [])
        self.assertNotIn('mousemove', item['html'])


class TestLiveOnly(unittest.TestCase):
    """A run asked for with `live_only` (clickacode.liveOnlyVisualizers) renders no
    code handles and sends the editor no command that would change the code --
    the one file change it may ask for is the line's #%click comment."""

    SRC = "x = 5\n"

    def setUp(self):
        # The flag is process-wide and these tests end on a live-only run, so
        # without this every visualizer test that runs after them in the same
        # pytest process renders with its affordances suppressed.
        from visualizer_utils import set_live_only
        self.addCleanup(set_live_only, False)

    def _run(self, live_only, visualizers=None):
        import_code, body_code = split_leading_imports(self.SRC)
        saved = python_runner._visualizers
        if visualizers is not None:
            python_runner._visualizers = lambda: visualizers
        try:
            with capture_stream_messages() as msgs:
                python_runner._execute_run(body_code, '', 'run-1', import_code=import_code,
                                           live_only=live_only)
        finally:
            python_runner._visualizers = saved
        return msgs.all()

    def test_flag_is_reset_between_runs(self):
        from visualizer_utils import is_live_only
        self._run(True)
        self.assertTrue(is_live_only())
        self._run(False)
        self.assertFalse(is_live_only())

    def test_generic_visualizer_has_no_handle(self):
        html_with = [m['item']['html'] for m in self._run(False) if m.get('type') == 'item'][0]
        html_without = [m['item']['html'] for m in self._run(True) if m.get('type') == 'item'][0]
        self.assertIn('snc-py-exps', html_with)
        self.assertNotIn('snc-py-exps', html_without)
        self.assertIn('snc-generic-visualizer', html_without)

    def test_the_config_comment_is_the_one_file_change_allowed(self):
        class SavingVis:
            def can_visualize(value): return isinstance(value, int)
            def init_model(value, get_visualizer): return {}
            def visualize(value, model, get_visualizer, eval_in_scope):
                from visualizer_utils import save_slots_at_path
                save_slots_at_path([], ['$.a'])
                return 'v'
            def update(event, var_and_exp, model, value, get_visualizer):
                return (model, [])
        def commands(msgs):
            return [c['type'] for m in msgs if m.get('type') == 'item'
                    for c in m['item'].get('commands', [])]
        self.assertEqual(commands(self._run(False, [SavingVis])), ['SetConfigComment'])
        self.assertEqual(commands(self._run(True, [SavingVis])), ['SetConfigComment'])


class TestPhantomNeverReachesTheEditor(unittest.TestCase):
    """A Phantom previews code inside a table; only a nested visualizer emits
    one, and the table that takes it consumes it. One that gets past every
    parent anyway is nothing the editor can act on, so it is dropped here."""

    def test_a_phantom_is_dropped(self):
        from visualizer_utils import Phantom
        self.assertEqual(
            _commands_to_dicts([Phantom(('n', 'len(s)'))], line=1, idx_in_line=0,
                               model=None, source_code="s = 'a'\n"),
            [])
