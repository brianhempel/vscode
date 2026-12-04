#!/usr/bin/env python3
"""
Python runner for Sculpt-n-Code that uses source-to-source translation to inject logging.

This module implements a source-to-source transformation approach for capturing runtime
values in Python code. Instead of using runtime tracing (like sys.settrace), it:

1. Parses user code into an Abstract Syntax Tree (AST)
2. Transforms the AST by injecting logging statements
3. Generates new Python code with embedded logging calls
4. Executes the transformed code to capture visualization data
5. Outputs JSON-formatted visualization data for the VS Code frontend

The main flow is:
User Code → AST Parsing → AST Transformation → Code Generation → Execution → JSON Output
"""

import copy
import reprlib
import dataclasses
from dataclasses import dataclass
import sys
import json
import ast
import html
import traceback
import os
import re

import __future__  # the module, for its flag table — not a future statement
import importlib.util
import glob
import random
import time
from typing import List, Dict, Any, FrozenSet, Optional, Callable, Protocol, Set, TextIO, Tuple, cast

# Make the built-in visualizers dir importable so we can share helpers (e.g.
# wrap_drag_grab) with the visualizer modules. The same dir is also added per
# loaded visualizer at runtime; doing it here keeps shared imports available
# even when no third-party visualizer has been loaded yet.
_BUILTIN_VISUALIZERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'visualizers')
if _BUILTIN_VISUALIZERS_DIR not in sys.path:
    sys.path.insert(0, _BUILTIN_VISUALIZERS_DIR)

from visualizer_utils import wrap_drag_grab, with_pass_body, call_with_supported_kwargs, wants_kwarg, AddImports, ForLoopColumn, ForLoopTable, NO_VALUE, FOR_TABLE_TOO_LARGE, InsertLines, Phantom, UncaughtError, is_new_code, set_line_config, take_line_config, parse_config_comment, format_config_comment, config_sig, set_live_only, is_live_only, take_study_notes, truncate_repr  # type: ignore[import-not-found]  # resolved at runtime via the path inserted above

import std_streams
import url_cache

# This is the only way to make a Module type in Python
class StaticVisualizer(Protocol):
    can_visualize: Callable[[Any], bool]
    visualize: Callable[[Any], str]  # takes value

class Visualizer(Protocol):
    can_visualize: Callable[[Any], bool]
    visualize: Callable[..., str]  # (value, model, get_visualizer, **kwargs) -> str
    init_model: Callable[[Any, Callable[[Any], Any]], Any]  # takes value, get_visualizer
    update: Callable[[Any, Any, Any, Any, Callable[[Any], Any]], Any]  # takes ui_event, var_and_exp, model, value, get_visualizer; returns (new model, commands)


# Global state for logging - shared between the logging functions and main execution
# These variables accumulate data as the transformed code executes
execution_step = 0  # Incremental counter for each logged event
# Dynamic context of the code currently executing: one [id_line, iteration]
# frame per enclosing loop (id = the loop's header line) or function call
# (id = the def line, iteration = call number). A frame's iteration is -1
# before the first iteration begins. See `_current_path`.
_ctx_stack: List[List[int]] = []
# path key (see _path_key) -> {id_line: iterations so far}, so a loop or
# function re-entered under the same path continues its count.
_ctx_counts: Dict[str, Dict[int, int]] = {}
# The iteration the editor has pinned each loop/function to, by id line. A
# loop that isn't here renders every iteration (only loops the editor has
# never seen run; once it knows a loop it pins it, to iteration 0 by default).
_loop_selections: Dict[int, int] = {}
# (line, site) -> (type fingerprint, model): a site logged more than once in a
# run (inside a loop) replays its pending events on the first logging and
# carries the resulting model through the rest.
_run_models: Dict[Tuple[int, int], Tuple[str, Any]] = {}
# Value-dependent loop-table events, by (line, site), held off the table
# logged as the loop starts -- which has no recorded values yet -- for the
# finished one the same run logs at the end. A loop the run never finishes
# leaves them unanswered, and the editor sends them again.
_held_loop_events: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
# id(frame) -> the table a running `for` loop is filling in, one row per
# iteration (see loop_enter). Recorded before the pinned-iteration filter, so
# the editor's table shows every iteration whichever one is inline.
_for_tables: Dict[int, Dict[str, Any]] = {}
# Most rows a loop's table records. Past this the loop still runs; its table
# just says how many iterations it didn't show.
MAX_FOR_TABLE_ROWS = 500
# Longest repr a table cell carries.
MAX_FOR_TABLE_CELL_CHARS = 120
# Bound nested snapshot work before repr/deepcopy or cell visualization.
MAX_FOR_TABLE_VALUE_ITEMS = 10000
# Iterations a loop the editor hasn't pinned streams (see _path_selected).
MAX_STREAMED_ITERATIONS = 1000
# The site a loop inside another's body has as a column of the outer one's
# table: no log call takes it, since the cell is handed over by ctx_exit.
LOOP_SITE = 'loop'
# A loop still going this long after it started sends its table as it goes,
# and again each time this much longer has passed (see _flush_live_tables).
# It only decides when the table is drawn: nothing is ever stopped by it.
LIVE_TABLE_INTERVAL_S = 0.25
# What the live tables are timed by. The tests substitute a clock of their own.
_clock: Callable[[], float] = time.monotonic
# When the next loop's live table is due, or None while none is.
_live_due: Optional[float] = None
# The header lines of functions that have been called: their frames are calls,
# which the stream cap leaves alone (see _path_selected).
_call_lines: Set[int] = set()
_current_run_id: str = ""  # Run ID for preload mode, included in item/command messages
# 1-indexed line whose top-level visualizer should render full-size; everything
# else gets small=True. None means render everything full (e.g. before the
# editor has reported a cursor position).
_focused_line: Optional[int] = None

# Each entry is (filepath, mtime, visualizer_module)
_loaded_visualizers: List[tuple[str, float, Visualizer]] = []

# Source code context for visualizers (set before execution)
_source_code: str = ""

# Path of the file being run, when the editor knows it. Sites the network read
# cache beside the user's file.
_file_path: str = ""


# Prefer the original stdout stream for streaming messages; fall back to sys.stdout.
try:
    _stream_out: TextIO = cast(TextIO, getattr(sys, '__stdout__', None)) or sys.stdout  # type: ignore[assignment]
except Exception:
    _stream_out = sys.stdout  # type: ignore[assignment]


# ---- Checkpoint 3: warming past the program's prefix ----
#
# A checkpoint 3 worker runs the program up to the log site of the widget the
# user is interacting with and stops there holding its live state, so the run
# that arrives pays only for that visualizer and the tail of the program. See
# `_pause_at_checkpoint3`.
#
# While warming there is no run to attribute anything to -- and the editor
# drops what it can't attribute -- so everything the prefix would have written
# is held here instead, and released under the arriving run's id.
_held: Optional[List[Dict[str, Any]]] = None
# (line, site) of the widget to stop before. Cleared at the pause, so a second
# logging of the same site is an ordinary one.
_checkpoint3_target: Optional[Tuple[int, int]] = None


def _write_message(msg: Dict[str, Any]) -> None:
    """Write one message to the editor.

    Reads `_stream_out` at call time rather than binding it: the tests swap it
    for a buffer.
    """
    try:
        _stream_out.write(json.dumps(msg, ensure_ascii=False) + "\n")
        _stream_out.flush()
    except Exception:
        # Never let a reporting failure break the user's program.
        pass


def _emit(msg: Dict[str, Any]) -> None:
    """Send one message to the editor, or hold it if this is a warm.

    Stamping the run id happens on release rather than here: `_current_run_id`
    is empty while warming, and the run these messages belong to is the one
    that arrives at the pause.
    """
    if _held is not None:
        _held.append(msg)
        return
    if _current_run_id:
        msg["run_id"] = _current_run_id
    _write_message(msg)


# A JavaScript object enumerates integer-like keys first, in numeric order,
# ahead of every other key, however they were written -- and the editor holds
# every model as one between events. A table with a column named `1` would
# get it back first. Dicts whose order the editor would lose are spelled out
# on the wire as a list of pairs under this one key, and read back into dicts.
_ORDERED_KEY = '__snc_ordered__'
# 2**32 - 1 is the array length bound; `-1`, `01` and `1.5` are ordinary keys.
_ARRAY_INDEX_RE = re.compile(r'^(?:0|[1-9][0-9]*)$')


def _is_array_index(key: Any) -> bool:
    """Whether JavaScript would hoist this key (as json.dumps writes it)."""
    text = str(key) if isinstance(key, int) and not isinstance(key, bool) else key
    return (isinstance(text, str) and _ARRAY_INDEX_RE.match(text) is not None
            and int(text) < 2 ** 32 - 1)


def _js_safe(value: Any) -> Any:
    """`value` for the editor to hold: a dict with any key JavaScript would
    hoist becomes {_ORDERED_KEY: [[key, value], ...]}, recursively."""
    if isinstance(value, list):
        return [_js_safe(v) for v in value]
    if isinstance(value, dict):
        if any(_is_array_index(k) for k in value):
            return {_ORDERED_KEY: [[str(k), _js_safe(v)] for k, v in value.items()]}
        return {k: _js_safe(v) for k, v in value.items()}
    return value


def _js_restore(value: Any) -> Any:
    """The inverse of _js_safe, on what came back from the editor."""
    if isinstance(value, list):
        return [_js_restore(v) for v in value]
    if isinstance(value, dict):
        pairs = value.get(_ORDERED_KEY)
        if len(value) == 1 and isinstance(pairs, list):
            return {k: _js_restore(v) for k, v in pairs}
        return {k: _js_restore(v) for k, v in value.items()}
    return value


# list of:
# {
# 	"lineNumber": int,
# 	"visIndex": int,
# 	"events": List[Dict[str, Any]],
# 	"model": Any # May not be present
# }
models_and_events: List[Dict[str, Any]] = []
models_and_events_json = os.environ.get('SNC_MODELS_AND_EVENTS', '')
models_and_events = _js_restore(json.loads(models_and_events_json)) if (models_and_events_json and models_and_events_json.strip()) else []
# models_and_events = []
if not isinstance(models_and_events, list):
    _stream_out.write(json.dumps({"type": "vis_error", "error": f"Expected SNC_MODELS_AND_EVENTS to be a JSON of a list of dicts, but it parsed as {str(type(SNC_MODELS_AND_EVENTS))}"}, ensure_ascii=False) + "\n")
    _stream_out.flush()
if not all(isinstance(ev, dict) for ev in models_and_events):
    types_got = set(str(type(ev)) for ev in models_and_events)
    _stream_out.write(json.dumps({"type": "vis_error", "error": f"Expected SNC_MODELS_AND_EVENTS to be a JSON of a list of dicts, the items were {types_got}"}, ensure_ascii=False) + "\n")
    _stream_out.flush()


# List of directory paths to search for visualizers:
# 1. .snc/ (project-specific visualizers)
# 2. ~/.snc/ (user-global visualizers)
# 3. <python_runner_dir>/visualizers/ (built-in system visualizers)
search_paths = [
    os.path.join(os.getcwd(), '.snc_visualizers'),
    os.path.expanduser('~/.snc_visualizers'),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'visualizers')
]


# Final fallback if there are no visualizers.
# Use as a module singleton.
class GenericVisualizer(Visualizer):
    def can_visualize(value) -> bool:
        return True

    def init_model(value, get_visualizer, eval_in_scope=None, var_and_exp=None) -> Any:
        return None

    def visualize(value, model, get_visualizer, eval_in_scope, max_width=None, max_height=None, small=False, var_and_exp=None) -> str:
        return wrap_drag_grab(f'<span class="snc-generic-visualizer">{html.escape(repr(value))}</span>', var_and_exp)

    def update(event: Any, var_and_exp, model: Any, value: str, get_visualizer=None, eval_in_scope=None) -> Tuple[Any, List[Any]]:
        return (model, [])

# Wrapper that adds dummy `init_model` and `update` functions to static visualizers
# Actually make instances of this one.
class VisualizerOfStaticVisualizer():
    def __init__(self, static_visualizer_module: StaticVisualizer):
        self.vis = static_visualizer_module

    def __getattr__(self, name):
        return getattr(self.vis, name)

    def can_visualize(self, value) -> bool:
        return self.vis.can_visualize(value)

    def init_model(self, value, get_visualizer, eval_in_scope=None, var_and_exp=None) -> Any:
        return GenericVisualizer.init_model(value, get_visualizer)

    def visualize(self, value, model, get_visualizer, eval_in_scope, max_width=None, max_height=None, small=False, var_and_exp=None) -> str:
        return wrap_drag_grab(self.vis.visualize(value), var_and_exp)

    def update(self, event, var_and_exp, model, value, get_visualizer=None, eval_in_scope=None) -> Tuple[Any, List[Any]]:
        return GenericVisualizer.update(event, var_and_exp, model, value, get_visualizer)


def _type_fingerprint(value: Any, depth: int = 3) -> str:
    """Compute a recursive type fingerprint for model cache invalidation.

    Produces strings like "builtins.list[re.Match]" so that stale models
    from a previous run with a different value type are discarded.
    """
    try:
        if depth <= 0:
            return '*'

        cls = type(value)
        base = f"{cls.__module__}.{cls.__qualname__}"

        if isinstance(value, (list, tuple)):
            if not value:
                return base
            elem_fps = sorted({_type_fingerprint(v, depth - 1) for v in value[:3]})
            return f"{base}[{'|'.join(elem_fps)}]"

        if isinstance(value, dict):
            if not value:
                return base
            items = list(value.items())[:3]
            key_fps = sorted({_type_fingerprint(k, depth - 1) for k, _ in items})
            val_fps = sorted({_type_fingerprint(v, depth - 1) for _, v in items})
            return f"{base}[{','.join(key_fps)}:{','.join(val_fps)}]"

        if isinstance(value, (set, frozenset)):
            if not value:
                return base
            elem_fps = sorted({_type_fingerprint(v, depth - 1) for v in list(value)[:3]})
            return f"{base}[{'|'.join(elem_fps)}]"

        return base
    except Exception:
        return '?'


def _find_available_variable_name(source_code: str, desired_name: str) -> str:
    """Find a non-colliding variable name in source_code.

    If desired_name is already used, tries desired_name + "2", then + "3", etc.
    If desired_name already ends with digits, increments that numeric suffix.
    """
    import re as _re
    existing_names = set(_re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]*\b', source_code))
    if desired_name not in existing_names:
        return desired_name

    suffix_match = _re.match(r'^(.*?)(\d+)$', desired_name)
    if suffix_match:
        base_name = suffix_match.group(1)
        next_suffix = int(suffix_match.group(2)) + 1
    else:
        base_name = desired_name
        next_suffix = 2

    while True:
        candidate = f"{base_name}{next_suffix}"
        if candidate not in existing_names:
            return candidate
        next_suffix += 1


def _detect_insertion_indent(lines: List[str], line: int) -> str:
    """Indent string for code inserted after `line` (1-indexed).

    Uses the trigger line's own indent, but if the next non-empty line is
    more indented (i.e., the trigger line opens a block like `for x:`),
    uses that deeper indent so the new line lands inside the block body.
    """
    if not (1 <= line <= len(lines)):
        return ""
    current_line = lines[line - 1]
    current_indent_len = len(current_line) - len(current_line.lstrip())
    current_indent_str = current_line[:current_indent_len]

    for i in range(line, len(lines)):  # 0-indexed; line itself is index line-1
        nxt = lines[i]
        if nxt.strip() == '':
            continue
        nxt_indent_len = len(nxt) - len(nxt.lstrip())
        if nxt_indent_len > current_indent_len:
            return nxt[:nxt_indent_len]
        break

    return current_indent_str


def _build_new_code_edits(source_code: str, line: int, suggest_var_name: Optional[str], expr: str,
                          config: Optional[list] = None) -> List[Dict[str, Any]]:
    """Convert a (suggest_var_name, expr) tuple into a list of line-level edits.

    Each edit is {"type": "insert", "afterLine": N, "text": "..."} where afterLine
    is 1-indexed (0 means before the first line).

    `config` is the slot list the new line opens with, if the visualizer sent
    one: it goes in as a trailing `#%click` comment on the statement's first
    line -- the line the runner reads it back from.

    Handles variable name collision avoidance and indentation matching. What
    the code needs imported travels separately, as the visualizer's own
    declaration on the command: only the editor knows the file as it stands
    now, so it is the one that decides whether an import is missing and where
    it would go.
    """
    edits: List[Dict[str, Any]] = []

    if suggest_var_name:
        var_name = _find_available_variable_name(source_code, suggest_var_name)
        assignment = f"{var_name} = {expr}"
    else:
        # Statements are generated as bare headers so that linked editing can
        # rewrite the header without disturbing the body; a freshly inserted one
        # needs a placeholder body to be runnable.
        assignment = with_pass_body(expr)

    # The editor links only the header, so it needs to know where the body it
    # must leave alone begins.
    header_lines = len(expr.split('\n'))

    lines = source_code.split('\n')
    indent_str = _detect_insertion_indent(lines, line)

    # Apply base indentation to all lines (supports multi-line statements like for loops)
    assignment_lines = assignment.split('\n')
    if config is not None:
        assignment_lines[0] += '  ' + format_config_comment(config)
    text = '\n'.join(indent_str + aline for aline in assignment_lines)
    edits.append({"type": "insert", "afterLine": line, "text": text,
                  "headerLines": header_lines})

    return edits


@dataclass
class SetConfigComment:
    """Ask the editor to rewrite the trailing `#%click` comment on the trigger line.

    `comment` is the whole comment text; None removes it. The editor finds the
    existing comment by the same rule the runner reads it with -- trailing on
    the line itself -- and replaces it, or appends one at the end of the line.

    `line` is the line the comment is on when it isn't the trigger line: a
    loop's table is logged on the loop's last line and saved on its header.
    """
    comment: Optional[str]
    line: Optional[int] = None


def _json_safe(value: Any) -> Any:
    """`value` with anything JSON can't encode replaced by its str()."""
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _model_snapshot(model: Any) -> Any:
    """A copy of `model` as the wire would carry it, for the study log.

    Through JSON rather than deepcopy: that is the form the editor logs, and
    it detaches the copy from anything `update` mutates in place. A model the
    encoder can't take is reported as such instead of failing the run.
    """
    try:
        return json.loads(json.dumps(model, ensure_ascii=False))
    except Exception as err:
        return {'_unserializable': f'{type(err).__name__}: {err}'}


def _commands_to_dicts(commands: List[Any], line: int, idx_in_line: int,
                       model: Any, source_code: str) -> List[Dict[str, Any]]:
    """Convert visualizer commands into the wire dicts sent to the front-end.

    For a NewCode tuple ``(suggest_var_name, expr)`` the assignment name is
    de-duplicated against ``source_code`` (so a fresh ``str1 = ...`` next to an
    existing ``str1`` becomes ``str2``). Concrete linked assignment names are
    editor-owned and are intentionally not written into the visualizer model.

    An ``AddImports`` goes out as a NewCode with no edits of its own: the
    import IS the new code, and everything the editor does with one -- reading
    the file for what is already there, holding the scroll still while lines
    land above it -- is the same either way, so there is one command rather
    than two that would have to agree.

    All commands are tagged with ``triggerLine`` / ``triggerVisIndex`` so the
    editor can route each update to the specific visualizer that emitted it
    (its own linked line), rather than to a single global link.
    """
    cmd_dicts: List[Dict[str, Any]] = []
    for cmd in commands:
        try:
            if isinstance(cmd, Phantom):
                # A preview for a table to draw, not code for the editor. Only
                # a nested visualizer emits one and its table consumes it; one
                # that got past every parent is nothing the editor can act on.
                continue
            if isinstance(cmd, InsertLines):
                cmd_dict = {
                    "type": "NewCode",
                    "triggerLine": line,
                    "triggerVisIndex": idx_in_line,
                    # No headerLines: none of these is the visualizer's own
                    # line, so the editor links none of them.
                    "edits": [{"type": "insert", "afterLine": after, "text": text}
                              for after, text in cmd.lines],
                    "imports": [],
                }
            elif isinstance(cmd, AddImports):
                # Nothing to ask for is nothing to send: a command the editor
                # would answer with no edit at all never reaches it.
                if not cmd.imports:
                    continue
                cmd_dict: Dict[str, Any] = {
                    "type": "NewCode",
                    "triggerLine": line,
                    "triggerVisIndex": idx_in_line,
                    "edits": [],
                    "imports": list(cmd.imports),
                }
            elif is_new_code(cmd):
                suggest_var_name, expr = cmd[0], cmd[1]
                edits = _build_new_code_edits(source_code, line, suggest_var_name, expr,
                                              cmd[3] if len(cmd) > 3 else None)
                cmd_dict = {
                    "type": "NewCode",
                    "triggerLine": line,
                    "triggerVisIndex": idx_in_line,
                    "edits": edits,
                    # What the visualizer that wrote this code says it needs to
                    # run. Whether the file already has it, and where a missing
                    # one goes, is the editor's to answer.
                    "imports": list(cmd[2]) if len(cmd) > 2 else [],
                }
            else:
                cmd_dict = {"type": type(cmd).__name__}
                if hasattr(cmd, '__dataclass_fields__'):
                    for field_name in cmd.__dataclass_fields__:
                        cmd_dict[field_name] = getattr(cmd, field_name)
                if isinstance(cmd, SetConfigComment) and cmd.line is None:
                    # The comment is on the trigger line itself.
                    del cmd_dict["line"]
                cmd_dict["triggerLine"] = line
                cmd_dict["triggerVisIndex"] = idx_in_line
            cmd_dicts.append(cmd_dict)
        except Exception:
            # Never let a malformed command break user program execution.
            pass
    return cmd_dicts


def _span_text(source_span) -> 'tuple | None':
    """A source span with the text it covers put in front of it.

    Column offsets from the parser count utf-8 bytes, so the slice is taken in
    bytes; the columns handed on stay as the parser gave them, and the editor
    converts once, where it knows the encoding of the document it is editing.
    """
    if not source_span or not _source_code:
        return None
    start_line, start_col, end_line, end_col = source_span
    lines = _source_code.split('\n')
    if not (1 <= start_line <= len(lines) and 1 <= end_line <= len(lines)):
        return None
    if start_line == end_line:
        text = lines[start_line - 1].encode()[start_col:end_col].decode()
    else:
        middle = lines[start_line:end_line - 1]
        text = '\n'.join(
            [lines[start_line - 1].encode()[start_col:].decode()]
            + middle
            + [lines[end_line - 1].encode()[:end_col].decode()])
    return (text, *source_span)


def _source_sig(vis, var_and_exp) -> 'list | None':
    """What counts as the same source for reusing a cached model.

    The expression is in the key so that renaming x -> y rebuilds a model whose
    cells would otherwise eval the old name and blank out. But a visualizer that
    rewrites the expression its own line is showing -- the list visualizer's
    Sort -- would then throw away every search and aggregation the user set up
    on the table they were sorting. So a visualizer may say which part of its
    expression is incidental; one that doesn't is asked nothing.
    """
    if var_and_exp is None:
        return None
    canonical = getattr(vis, 'canonical_source_expr', None)
    expr = canonical(var_and_exp[1]) if canonical else var_and_exp[1]
    return [var_and_exp[0], expr]


def log_value(line: int, value: Any, site: int = 0, eval_in_scope=None, var_and_exp=None, source_span=None, path: Optional[List[List[int]]] = None, live_step: Optional[int] = None) -> None:
    """
    Log any runtime value for visualization using the custom visualizer system.

    Args:
        line: The original line number from the source code
        value: The value to be logged (can be any type including error messages)
        site: Static index of this log site among those on the same line,
            assigned by the transformer. An item is identified by (line, site)
            across runs and across iterations of a loop.
        eval_in_scope: Optional callable to eval expressions in the user's code scope
        var_and_exp: (var_name | None, expression_text) tuple, passed from the AST
            transformer which knows the assignment target and expression for each
            logged value.
        source_span: (start_line, start_col, end_line, end_col) of the expression
            this value came from, for a visualizer that can rewrite it. Only the
            log sites where the visualized value IS an expression written on the
            line pass one -- see ASTTransformer._node_span.
        path: Where the value was produced, when that isn't where it is being
            logged from: an uncaught error is logged after the loops it was
            raised in have unwound. Defaults to the current context.
        live_step: A loop's table sent while the loop is still going (see
            _flush_live_tables), at the step of the one logged as it started.
            It only redraws that widget: it takes no step of its own -- when
            it goes out depends on the clock, and a checkpoint 3 run finds
            every widget by its step -- and it answers no event, writes no
            code and is no checkpoint's target.
    """
    global execution_step
    if live_step is None:
        execution_step += 1

    # A `for` loop's table keeps every iteration, so it reads the value before
    # the pinned-iteration filter below drops it. (An explicit `path` is an
    # uncaught error logged after its loops unwound: no table's to keep.)
    if path is None and _for_tables:
        _record_for_table_cell(line, site, value)

    # Which iteration of which loops this value was produced under. A loop the
    # editor has pinned to some other iteration means this value isn't shown.
    if path is None:
        path = _current_path()
    # The error that ended the run is shown however late in a loop it came.
    if not _path_selected(path, stream_cap=not isinstance(value, UncaughtError)):
        return

    # A warm worker stops here: this is the widget the user is interacting with,
    # and everything it needs has just been computed. The first selected
    # occurrence is the right one -- the editor pins every loop it knows about,
    # so the selected one is the iteration on screen.
    #
    # Not for an error, though: `execute_code` reports a crash with
    # `log_value(error_line, UncaughtError(e))` at the default site 0, and a
    # target that happens to be (error_line, 0) would otherwise pause inside the
    # error handler and hand back a worker whose only remaining work is to
    # finish erroring. Fall through to the never-reached path instead.
    if live_step is None and _checkpoint3_target == (line, site) and not isinstance(value, UncaughtError):
        _pause_at_checkpoint3(line, site)

    visualizers = _visualizers()
    def get_visualizer(value):
        return next(v for v in visualizers if v.can_visualize(value))
    vis = get_visualizer(value)
    commands = []

    idx_in_line = site

    model = None

    # The queued events this item actually applied, by the id the editor gave
    # them. It requeues everything it doesn't see here, so an event the runner
    # declines to replay (below) survives instead of being silently dropped.
    handled_event_ids: List[Any] = []
    # Every `update` call this item makes, for the study log (see `updates`
    # on the item). Appended as we go, so the ones that ran before a raise
    # are still reported.
    updates: List[Dict[str, Any]] = []

    # What the line's `#%click` comment holds is this visualizer's saved config
    # (columns, fields, ...). It is installed for the visualizer to read while
    # it runs, and collected afterwards to see whether it saved anything.
    #
    # A loop's table is the exception: logged on the loop's last line, it is
    # saved on its header (see for_loop_visualizer's "Saved view"). What else
    # is logged on that header -- the names the loop binds -- is a column of
    # the table, so it reads and saves its config under the column's slot,
    # where the table's cells in that column do; anything else there has none.
    config_line = value.line if isinstance(value, ForLoopTable) else line
    line_slots = parse_config_comment(_source_code, config_line)
    line_config_sig = config_sig(line_slots)
    set_line_config(line_slots)
    nesting: Dict[str, Any] = {'slots_config': line_slots, 'config_path': []}
    loop_column = None if isinstance(value, ForLoopTable) else _loop_header_column(line, site)
    if loop_column is not None:
        # Read as parse_slots reads a slot's `children`, but a slot written
        # by hand into something it can't take is passed over, not raised.
        children = next((slot['children'] for slot in line_slots or []
                         if isinstance(slot, dict) and slot.get('expr') == loop_column
                         and isinstance(slot.get('children'), list) and slot['children']), None)
        nesting = ({'slots_config': children, 'config_path': [loop_column]}
                   if loop_column else {'slots_config': None, 'config_path': [], 'persist': False})

    # Take everything the editor has queued up to this instant, not just what
    # existed when the run launched. A visualizer the user is interacting with
    # is reached long before the program ends, so this is what lets one run
    # answer a whole gesture instead of one run per event.
    if live_step is None:
        merge_queued_events()

    try:
        item_model_and_events = next((m_e for m_e in models_and_events if m_e.get('line') == line and m_e.get('visIndex') == idx_in_line), {})

        fingerprint = _type_fingerprint(value)
        # Include the source expression in the cache key so renaming the
        # variable (x -> y) rebuilds the model instead of reusing one whose
        # cells eval the old name and blank out.
        source_sig = _source_sig(vis, var_and_exp)
        # Reading the line's own text is only worth it for a visualizer that
        # asked for it -- most never do, and this runs on every logged value.
        span = (_span_text(source_span)
                if wants_kwarg(vis.visualize, 'source_span') else None)
        cached_model = item_model_and_events.get('model')
        # A model is stamped with the config it reflects; a comment that says
        # something else was edited by hand (or a checkout), and the model is
        # rebuilt from it.
        fingerprint_matches = (
            cached_model is not None
            and isinstance(cached_model, dict)
            and cached_model.get('_type_fingerprint') == fingerprint
            and cached_model.get('_source_expr_sig') == source_sig
            and cached_model.get('_config_sig', line_config_sig) == line_config_sig
        )

        carried = _run_models.get((line, site))
        # The events this item answers: the editor's queue, when the model
        # they were made against is the one in hand.
        replay: List[Dict[str, Any]] = []
        if carried is not None and carried[0] == fingerprint:
            # Logged already this run (an earlier iteration): its events were
            # replayed then, and the model they produced carries forward --
            # all but the loop-table events that need recorded values (see
            # _running_loop_table).
            model = carried[1]
            fingerprint_matches = False
            if not _running_loop_table(value):
                replay = _held_loop_events.pop((line, site), [])
        elif fingerprint_matches:
            model = cached_model
            if isinstance(model, dict):
                del model['_type_fingerprint']
                del model['_source_expr_sig']
                model.pop('_config_sig', None)
        else:
            model = call_with_supported_kwargs(vis.init_model, value, get_visualizer,
                                               eval_in_scope=eval_in_scope,
                                               var_and_exp=var_and_exp,
                                               **nesting)

        # Only replay events when the cached model was reused; if the type
        # changed the old events belong to a different visualizer.
        if fingerprint_matches and 'events' in item_model_and_events:
            replay = item_model_and_events['events']
        if replay:
            hold_tail = False
            for ev in replay:
                if _running_loop_table(value) and (hold_tail or vis.needs_values(ev, model, value)):
                    _held_loop_events.setdefault((line, site), []).append(ev)
                    # Keep subsequent controls in order after a table action:
                    # e.g. typing after Enter must not change what Enter writes.
                    # Cells keep their existing independent routing.
                    hold_tail = hold_tail or not _is_cell_event(ev)
                    continue
                # Snapshotted before the call: `update` may mutate in place.
                entry: Dict[str, Any] = {'event': ev, 'modelBefore': _model_snapshot(model)}
                updates.append(entry)
                take_study_notes()  # anything left by a call that raised
                try:
                    model, cmds = call_with_supported_kwargs(
                        vis.update, ev, var_and_exp, model, value, get_visualizer,
                        eval_in_scope=eval_in_scope, source_span=span)
                except Exception as update_err:
                    # The entry stays, with what it managed to note: the event
                    # that broke a visualizer is the one worth having.
                    entry['error'] = f'{type(update_err).__name__}: {update_err}'
                    raise
                finally:
                    # Through JSON, like the models: a note the encoder can't
                    # take would otherwise take the whole item down with it
                    # (see _write_message), html, commands and all.
                    notes = take_study_notes()
                    if notes:
                        entry['notes'] = _json_safe(notes)
                commands.extend(cmds)
                entry['modelAfter'] = _model_snapshot(model)
                entry['commands'] = [type(c).__name__ for c in cmds]
                # Reported on the item so the editor drops exactly these from
                # its queue. Appended as we go: if `update` raises partway, the
                # ones already applied are still applied.
                if 'id' in ev:
                    handled_event_ids.append(ev['id'])

        if isinstance(model, dict):
            model['_type_fingerprint'] = fingerprint
            model['_source_expr_sig'] = source_sig

        # When the editor reports a focused line, every other line's top-level
        # visualizer renders compact (search box / tool toolbar / etc. hidden).
        # Mirrors the focused_child pattern that nested visualizers already use.
        is_small = (_focused_line is not None and line != _focused_line)
        # A visualizer that doesn't name `small`/`var_and_exp`/... (e.g. an
        # older 3rd-party one) just isn't handed them.
        html_content = call_with_supported_kwargs(
            vis.visualize, value, model, get_visualizer,
            eval_in_scope=eval_in_scope, small=is_small, var_and_exp=var_and_exp,
            source_span=span)

        assert isinstance(html_content, str)
        _run_models[(line, site)] = (fingerprint, model)

    except Exception as vis_err:
        html_content = f'<div style="white-space: pre-wrap;">{html.escape(type(vis_err).__name__)} during visualization. {html.escape(traceback.format_exc())}</div>'
    finally:
        line_slots, config_dirty = take_line_config()

    # A save is a change to the file: the line's trailing comment is rewritten
    # by the editor, and this model already reflects what it will say.
    #
    # Under live-only visualizers (clickacode.liveOnlyVisualizers) that comment
    # is the ONE change to the file a visualizer may ask for: what it holds is
    # the visualizer's own view of the value -- columns, widths, fields -- and
    # nothing the program computes. Every command that would write code is
    # dropped, which is every one but a copy to the clipboard. The front-end
    # refuses them too; this is the side that knows not to ask.
    if is_live_only():
        commands = [c for c in commands if type(c).__name__ == 'CopyToClipboard']
    if live_step is not None:
        commands = []
    elif config_dirty:
        commands.append(SetConfigComment(
            format_config_comment(line_slots) if line_slots is not None else None,
            config_line if config_line != line else None))
    # A model carried from an earlier logging this run (a loop's) already
    # says what any save it made there will leave the comment holding, which
    # the source this run read hasn't caught up with yet.
    if isinstance(model, dict) and (config_dirty or '_config_sig' not in model):
        model['_config_sig'] = config_sig(line_slots)

    # Convert commands to wire dicts before streaming them.
    cmd_dicts = _commands_to_dicts(commands, line, idx_in_line, model, _source_code)

    # Add to the global visualization data that will be output as JSON
    item = {
        "line": line,
        "visIndex": idx_in_line,
        "execution_step": execution_step if live_step is None else live_step,
        "path": path,
        "html": html_content,
        "handledEventIds": handled_event_ids
    }
    if model is not None:
        item["model"] = _js_safe(model)
    # For the study log: every `update` this item ran, with the model before
    # and after each. The editor logs them; nothing here reads them back.
    if updates:
        item["updates"] = updates
    # The commands ride on the item rather than following it as messages of
    # their own. The item is what retires the events it answered from the
    # editor's queue, and a run can be superseded (killed) at any instant: a
    # command that arrived a message later would then be lost, with the event
    # that produced it already retired -- a drag's new line of code silently
    # never written. On one message, the editor either applies both or neither.
    if cmd_dicts:
        item["commands"] = cmd_dicts
    # The editor shows a loop's table in place of the loop's body while the
    # cursor is outside it, so it has to know which loop the table is for.
    if isinstance(value, ForLoopTable):
        item["forLoopLine"] = value.line
        # The one logged as the loop starts, which the finished one replaces
        # a moment later: the editor holds off drawing it (see
        # IVisualizationItem.forLoopRunning).
        if value.running:
            item["forLoopRunning"] = True
            # The events it holds for the finished one (see
            # _running_loop_table): unanswered here, but not for retrying.
            held = [ev['id'] for ev in _held_loop_events.get((line, idx_in_line), []) if 'id' in ev]
            if held:
                item["heldEventIds"] = held
    # ...and it keeps the error that ended the run showing under the line that
    # raised it, even inside a loop shown as its table.
    if isinstance(value, UncaughtError):
        item["uncaughtError"] = True

    # Stream this item immediately to stdout (bypassing redirected stdout)
    _emit({"type": "item", "item": item})

def _running_loop_table(value: Any) -> bool:
    """Whether `value` is the table a `for` logs as it starts (see
    loop_enter), whose cells have no values yet."""
    return isinstance(value, ForLoopTable) and value.running


def _loop_header_column(line: int, site: int) -> Optional[str]:
    """For a value logged on the header of a `for` whose table is recording
    (see loop_enter): the label of the table's column it is -- a name the
    loop binds, or a statement of a one-line body -- or '' when it is none
    of the table's columns. None anywhere else."""
    for table in _for_tables.values():
        if table["table"].line == line:
            col = table["columns"].get((line, site))
            return table["table"].columns[col].label if col is not None else ''
    return None


def _is_cell_event(event: Dict[str, Any]) -> bool:
    """Whether an event is for a visualizer drawn in one of a widget's
    cells rather than for the widget itself."""
    return str(event.get('pythonEventStr', '')).startswith('ChildEvent(')


def log_and_return(line: int, value: Any, site: int = 0, eval_in_scope=None, var_and_exp=None) -> Any:
    """
    Log a value for visualization and return it unchanged.

    Args:
        line: The original line number from the source code
        value: The value to be logged and returned
        site: Static index of this log site on the line (see log_value)
        eval_in_scope: Optional callable to eval expressions in the user's code scope
        var_and_exp: (var_name | None, expression_text) from the AST transformer

    Returns:
        The same value that was passed in, unchanged
    """
    log_value(line, value, site, eval_in_scope, var_and_exp=var_and_exp)
    return value

def _path_key(path: List[List[int]]) -> str:
    return json.dumps(path)


def _current_path() -> List[List[int]]:
    """The [id_line, iteration] of every loop/call the running code is inside,
    outermost first. A loop whose first iteration hasn't begun (its iterable
    is still being evaluated) isn't part of the path yet."""
    return [[id_line, k] for id_line, k in _ctx_stack if k >= 0]


def _path_selected(path: List[List[int]], stream_cap: bool = True) -> bool:
    """Whether everything under `path` is what the editor asked to see: each
    pinned loop on it is at its pinned iteration. A recursive function is on
    the path once per activation; the innermost is the one the value belongs
    to, and the one the pin is checked against.

    A loop with no pin is one the editor knows nothing about yet, and every
    iteration it streams replaces the one before on screen, until the loop
    ends and reports how many it ran. So past its first
    MAX_STREAMED_ITERATIONS there is nothing to gain from more, and a long
    loop -- or one that never ends -- would bury the editor in them. Loops
    with no pin nested in each other share the cap: each would otherwise
    stream its first iterations in every iteration of the one around it --
    a million values for two loops of a thousand -- so it is their iteration
    numbers multiplied (each counting from 1) that must stay within it. A
    function's calls aren't cut off: there it is the last call that stays."""
    innermost: Dict[int, int] = {}
    for id_line, k in path:
        innermost[id_line] = k
    streamed = 1
    for id_line, k in innermost.items():
        pinned = _loop_selections.get(id_line)
        if pinned is not None:
            if pinned != k:
                return False
        elif stream_cap and id_line not in _call_lines:
            streamed *= k + 1
            if streamed > MAX_STREAMED_ITERATIONS:
                return False
    return True


def _count_key(id_line: int) -> str:
    """Where `id_line`'s count lives: its enclosing path, minus its own frames,
    so a recursive function's activations are numbered in entry order (the
    outermost is 0) rather than each being call 0 of its caller."""
    return _path_key([f for f in _current_path() if f[0] != id_line])


def loop_enter(id_line: int, table: Optional[Tuple[Any, ...]] = None) -> None:
    """Injected before a loop (`_snc_loop_enter`): push its frame. Counting
    resumes where an earlier entry under the same path left off, so a function
    body called twice from one place is call 0 and call 1.

    A `for` or `while` also passes the static half of its ForLoopTable (see
    CodeTransformer._loop_table): `(end_line, site, indent, body_indent,
    columns, targets, defined, body_lines, source, program, keyword)`, where `columns` is the (line,
    site, fields) of each log site whose value is a column, `fields` its
    ForLoopColumn's, and `body_lines` the body's first and last. Rows are
    recorded only for a loop running under a path the editor is looking at;
    one it isn't is never shown, so its table isn't either.

    Each accumulator's starting value is read here, from the scope the loop
    runs in, before its first iteration can change it.

    The table is logged here once already, with no rows, so a loop that never
    gets to its end -- a run killed partway through it, a body stuck waiting
    on input -- still has a table to be fixed from. It goes out before the
    frame is pushed: under the path the one logged at the end (see ctx_exit)
    goes out under, which then replaces it. An event on the table is answered
    by this one; the one at the end carries its model forward.

    A loop still going a while later sends it again as it goes, with its rows
    so far (see _flush_live_tables): under the same path, at this one's step."""
    global _live_due
    prev = _ctx_counts.get(_count_key(id_line), {}).get(id_line, 0)
    frame = [id_line, prev - 1]
    # One inside a loop with a table is recorded whatever is pinned: it is a
    # cell of that table in every iteration (see LOOP_SITE). log_value still
    # shows only the one under the path the editor is looking at.
    if table is not None and (_path_selected(_current_path()) or _in_recorded_row()):
        end_line, site, indent, body_indent, columns, targets, defined, body_lines, source, program, keyword = table
        for_columns = tuple(ForLoopColumn(*fields) for _, _, fields in columns)
        _for_tables[id(frame)] = {
            "frame": frame,
            "first": prev,
            "end_line": end_line,
            "site": site,
            "columns": {(line, col_site): i for i, (line, col_site, _) in enumerate(columns)},
            "rows": {},
            "values": {},
            "table": ForLoopTable(
                line=id_line, end_line=end_line, indent=indent, body_indent=body_indent,
                columns=for_columns, rows=(),
                targets=tuple(targets), defined=frozenset(defined),
                body_lines=body_lines, source=tuple(source), program=program, running=True, keyword=keyword,
                **_initial_values(for_columns, sys._getframe(1))),
        }
        entry = _for_tables[id(frame)]
        log_value(end_line, entry["table"], site)
        entry.update(path=_current_path(), step=execution_step, cells=0, sent=None, done=False,
                     due=_clock() + LIVE_TABLE_INTERVAL_S)
        _live_due = entry["due"] if _live_due is None else min(_live_due, entry["due"])
    _ctx_stack.append(frame)


def _in_recorded_row() -> bool:
    """Whether the innermost loop running has a table, and is in an
    iteration it keeps a row for."""
    if not _ctx_stack:
        return False
    frame = _ctx_stack[-1]
    table = _for_tables.get(id(frame))
    return table is not None and 0 <= frame[1] - table["first"] < MAX_FOR_TABLE_ROWS


def _copy_of(value: Any) -> Any:
    """`value` as it is now, for a loop table to keep: a later change to it
    must not reach the row it was recorded in. NO_VALUE when it won't copy."""
    try:
        return copy.deepcopy(value)
    except Exception:
        return NO_VALUE


def _for_table_snapshot(value: Any) -> Tuple[str, Any]:
    """Keep an exact snapshot, or visibly omit a container too big to record.

    Count container entries with a fresh identity set for EACH snapshot. A
    memo shared between iterations would miss in-place changes in children.
    No partial copies are handed to search, compute or cell visualizers.
    """
    remaining = MAX_FOR_TABLE_VALUE_ITEMS
    pending = [value]
    seen = set()
    while pending:
        item = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, (list, tuple, dict, set, frozenset)):
            remaining -= len(item) * (2 if isinstance(item, dict) else 1)
            if remaining < 0:
                preview = reprlib.Repr()
                preview.maxlevel = 3
                preview.maxlist = preview.maxtuple = preview.maxdict = 3
                try:
                    text = preview.repr(value)
                except Exception:
                    text = '…'
                return FOR_TABLE_TOO_LARGE + text[:MAX_FOR_TABLE_CELL_CHARS], NO_VALUE
            if isinstance(item, dict):
                pending.extend(item.keys())
                pending.extend(item.values())
            else:
                pending.extend(item)
    return truncate_repr(value, MAX_FOR_TABLE_CELL_CHARS), _copy_of(value)


def _initial_values(columns: Tuple[ForLoopColumn, ...], frame: Any) -> Dict[str, Tuple[Any, ...]]:
    """Each accumulator's value in `frame`, the scope its loop runs in: as a
    repr (`init`; None for one with no value yet, and for every other column)
    and copied (`init_values`; NO_VALUE where `init` is None). A local not yet
    set has none even with a global of its name, which Python wouldn't read
    either."""
    code = frame.f_code
    is_function = bool(code.co_flags & 0x02)  # CO_NEWLOCALS: a function's own scope

    def initial(column: ForLoopColumn) -> Tuple[Optional[str], Any]:
        name = column.subject
        if not column.accumulator or name is None:
            return None, NO_VALUE
        scopes = [frame.f_locals]
        if not (is_function and (name in code.co_varnames or name in code.co_cellvars)):
            scopes.append(frame.f_globals)
        for scope in scopes:
            if name in scope:
                try:
                    return _for_table_snapshot(scope[name])
                except Exception:
                    return None, NO_VALUE
        return None, NO_VALUE

    pairs = [initial(column) for column in columns]
    return {"init": tuple(r for r, _ in pairs), "init_values": tuple(v for _, v in pairs)}


def record_cell(line: int, site: int, value: Any) -> None:
    """Injected after a method called on a name in a `for` body
    (`_snc_record_cell`): the name, after the call, into its column. Nothing
    is logged -- the line's own item is the call's -- so it goes straight to
    the table."""
    if _for_tables:
        _record_for_table_cell(line, site, value)


def _iterations(table: ForLoopTable) -> str:
    """What a loop's table says, as text, in the cell of the table of the
    loop it is in: how many iterations it ran."""
    n = len(table.rows) + table.hidden_rows
    return f'{n} iteration{"" if n == 1 else "s"}'


def _record_for_table_cell(line: int, site: Any, value: Any, text: Optional[str] = None) -> None:
    """Put a just-logged value in its cell of the innermost loop's table, if
    (line, site) is one of its columns. Only the innermost frame is looked at:
    a column is a statement directly in the loop's body, so a value logged
    from inside a function the body calls belongs to no column of it.

    `text`, with `value` kept as it is rather than copied: a loop's own
    table, made for this and never changed after (see LOOP_SITE)."""
    if not _ctx_stack:
        return
    frame = _ctx_stack[-1]
    table = _for_tables.get(id(frame))
    if table is None or table["frame"] is not frame:
        return
    col = table["columns"].get((line, site))
    if col is None:
        return
    row = frame[1] - table["first"]
    if row < 0 or row >= MAX_FOR_TABLE_ROWS:
        return
    cells = table["rows"].setdefault(row, [None] * len(table["columns"]))
    # The value as it was when the statement ran: a list appended to later
    # must not rewrite the rows before.
    text, snapshot = _for_table_snapshot(value) if text is None else (text, value)
    cells[col] = text
    table["values"].setdefault(row, [NO_VALUE] * len(table["columns"]))[col] = snapshot
    table["cells"] += 1
    # Here as well as at the top of an iteration: one that stays a long time
    # in a single iteration still shows what it has done in it.
    if _live_due is not None and _clock() >= _live_due:
        _flush_live_tables()


def _log_for_table(frame: List[int], table: Dict[str, Any], running: bool = False) -> ForLoopTable:
    """Log what the loop that just ended did on its last line, for
    for_loop_visualizer: a row per iteration it ran. `running`, what one still
    going has done so far: the last row the iteration it is in. Returns the
    table logged."""
    ran = max(frame[1] + 1 - table["first"], 0)
    shown = min(ran, MAX_FOR_TABLE_ROWS)
    empty = (None,) * len(table["columns"])
    no_values = (NO_VALUE,) * len(table["columns"])
    value = dataclasses.replace(
        table["table"],
        rows=tuple(tuple(table["rows"][i]) if i in table["rows"] else empty for i in range(shown)),
        values=tuple(tuple(table["values"][i]) if i in table["values"] else no_values for i in range(shown)),
        hidden_rows=ran - shown,
        running=running)
    if running:
        # Values only once it has finished: the controls that need them wait
        # for that table (see _running_loop_table).
        value = dataclasses.replace(value, values=())
        log_value(table["end_line"], value, table["site"], path=table["path"], live_step=table["step"])
        _running_in_loop_around(frame, value)
    else:
        log_value(table["end_line"], value, table["site"])
    return value


def _running_in_loop_around(frame: List[int], value: ForLoopTable) -> None:
    """A loop still going whose cell is in the table of the loop around it
    (see LOOP_SITE): what the row that loop is in says meanwhile -- how many
    iterations it has run so far -- for its next live table to send. Its cell
    is its finished table once it ends (see ctx_exit), so a while that runs
    long, or never ends, shows it is going rather than nothing."""
    at = next((n for n, f in enumerate(_ctx_stack) if f is frame), 0)
    if at == 0:
        return
    around = _ctx_stack[at - 1]
    table = _for_tables.get(id(around))
    if table is None or table["frame"] is not around:
        return
    col = table["columns"].get((frame[0], LOOP_SITE))
    row = around[1] - table["first"]
    if col is None or not 0 <= row < MAX_FOR_TABLE_ROWS:
        return
    table["rows"].setdefault(row, [None] * len(table["columns"]))[col] = f'{_iterations(value)} so far'
    table["cells"] += 1


def _flush_live_tables() -> None:
    """Send the table of each loop still going whose turn it is, as far as it
    has got, and set when the next is due.

    Called from the hooks in a loop's body (loop_iter, and as a cell is
    recorded), so a loop that never ends shows what it is doing -- and every
    loop it is inside does too. A loop that ends before its first turn sends
    nothing more than it did. One past the rows a table keeps sends it once
    more and is done: the rows can't change after that, only the count.

    Not while warming: there is no run to send it to, and the one that
    arrives sends it from where the loop has got by then (see
    _restart_live_tables)."""
    global _live_due
    now = _clock()
    due: Optional[float] = None
    for table in list(_for_tables.values()):
        if table.get("done", True):
            continue
        if now >= table["due"]:
            frame = table["frame"]
            ran = frame[1] + 1 - table["first"]
            state = (frame[1], table["cells"])
            if _held is None and ran > 0 and state != table["sent"]:
                table["sent"] = state
                _log_for_table(frame, table, running=True)
                if ran > MAX_FOR_TABLE_ROWS:
                    table["done"] = True
                    continue
            table["due"] = _clock() + LIVE_TABLE_INTERVAL_S
        due = table["due"] if due is None else min(due, table["due"])
    _live_due = due


def _restart_live_tables() -> None:
    """A warm worker's run has arrived: the loops it is inside send their
    tables a while from now, as ones just begun would -- the time it waited
    was the user's, not theirs."""
    global _live_due
    _live_due = None
    for table in _for_tables.values():
        if not table.get("done", True):
            table["due"] = _clock() + LIVE_TABLE_INTERVAL_S
            _live_due = table["due"] if _live_due is None else min(_live_due, table["due"])


def loop_iter(id_line: int) -> None:
    """Injected at the top of a loop body (`_snc_loop_iter`): next iteration."""
    if _ctx_stack and _ctx_stack[-1][0] == id_line:
        frame = _ctx_stack[-1]
        frame[1] += 1
        # Recorded as it begins, not only at exit: a recursive call entered
        # before this one exits numbers itself after it.
        counts = _ctx_counts.setdefault(_count_key(id_line), {})
        counts[id_line] = max(counts.get(id_line, 0), _ctx_stack[-1][1] + 1)
    if _live_due is not None and _clock() >= _live_due:
        _flush_live_tables()


def call_enter(id_line: int) -> None:
    """Injected at the top of a function body (`_snc_call_enter`): a function
    is a loop over its calls, and each call is one iteration."""
    _call_lines.add(id_line)
    loop_enter(id_line)
    loop_iter(id_line)


def call_exit(id_line: int) -> None:
    ctx_exit(id_line, 'call')


def ctx_error(err: BaseException) -> None:
    """Injected in an `except` on every loop and function body
    (`_snc_ctx_error`): an exception passing through takes with it where it
    was raised, before the frame is popped. The innermost one writes it."""
    if not hasattr(err, '_snc_path'):
        try:
            err._snc_path = _current_path()  # type: ignore[attr-defined]
        except Exception:
            pass


def ctx_exit(id_line: int, kind: str = 'loop') -> None:
    """Injected in a `finally` after a loop or around a function body
    (`_snc_ctx_exit`): pop the frame, remember how many iterations it ran,
    and tell the editor -- which is what sizes the slider -- when the path
    it ran under is one the editor is looking at. A `for` that recorded a
    table (see loop_enter) logs it now, however the loop ended."""
    while _ctx_stack:
        frame = _ctx_stack.pop()
        table = _for_tables.pop(id(frame), None)
        if frame[0] == id_line:
            break
    else:
        return
    counts = _ctx_counts.setdefault(_count_key(id_line), {})
    # Recursive activations exit innermost first; the count is how many began.
    count = max(frame[1] + 1, counts.get(id_line, 0))
    counts[id_line] = count
    if table is not None and table["frame"] is frame:
        finished = _log_for_table(frame, table)
        # Its cell in the table of the loop it is in, if it is one's column.
        _record_for_table_cell(id_line, LOOP_SITE, finished, _iterations(finished))
    path = _current_path()
    if not _path_selected(path):
        return
    _emit({"type": "loop", "loop": {"line": id_line, "path": path, "count": count, "kind": kind}})


def _runtime_hooks() -> Dict[str, Any]:
    """The names the transformed code calls into."""
    return {
        '_log_value': log_value,
        '_log_and_return': log_and_return,
        '_snc_loop_enter': loop_enter,
        '_snc_loop_iter': loop_iter,
        '_snc_call_enter': call_enter,
        '_snc_ctx_exit': ctx_exit,
        '_snc_call_exit': call_exit,
        '_snc_ctx_error': ctx_error,
        '_snc_record_cell': record_cell,
        '_snc_slice': slice,
    }


def runtime_globals() -> Dict[str, Any]:
    """A fresh globals dict for running the user's transformed code in."""
    return {'__name__': '__main__', '__file__': '<string>', **_runtime_hooks()}


def _reset_run_state(loop_selections: Optional[Dict[str, int]] = None) -> None:
    global execution_step, _ctx_stack, _ctx_counts, _loop_selections, _run_models, _for_tables, _held_loop_events
    global _call_lines, _live_due
    execution_step = 0
    _call_lines = set()
    _live_due = None
    _ctx_stack = []
    _ctx_counts = {}
    _run_models = {}
    _held_loop_events = {}
    _for_tables = {}
    _loop_selections = {}
    for k, v in (loop_selections or {}).items():
        try:
            _loop_selections[int(k)] = int(v)
        except (TypeError, ValueError):
            pass


def _emit_vis_load_warning(warning_msg: str) -> None:
    # Held on a warm like everything else: a warning with no run id is routed
    # to the main process console, where nobody sees it -- so a broken
    # visualizer would report itself on checkpoint 2 runs and go quiet on
    # checkpoint 3 ones.
    _emit({"type": "warning", "warning": warning_msg})

def _visualizer_from_file(filepath: str) -> Optional[Visualizer]:
    """Load a visualizer module from a Python file."""
    try:
        vis_dir = os.path.dirname(os.path.abspath(filepath))
        if vis_dir not in sys.path:
            sys.path.insert(0, vis_dir) # so visualizers can import e.g. visualizer_utils.py

        spec = importlib.util.spec_from_file_location("visualizer", filepath)
        if spec is None or spec.loader is None:
            return None

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

    except Exception:
        _emit_vis_load_warning(f"Failed to load visualizer {filepath}:\n{traceback.format_exc()}")
        return None

    if not callable(getattr(module, 'can_visualize', None)) or not callable(getattr(module, 'visualize', None)):
        _emit_vis_load_warning(f"Visualizer {filepath} is missing can_visualize() or visualize()")
        return None

    if not callable(getattr(module, 'init_model', None)) or not callable(getattr(module, 'update', None)):
        # It's a static visualizer that only has can_visualize() and visualize()
        # Give it dummy init_model() and update()
        return cast(Visualizer, VisualizerOfStaticVisualizer(cast(StaticVisualizer, module)))

    # At runtime we validated presence and callability; inform type checker
    return cast(Visualizer, module)


def _visualizers() -> List[Visualizer]:
    """
    Discover and load all visualizer files from the search directories.

    On first call, scans search_paths for *_visualizer.py files and loads them,
    recording each file's mtime. Subsequent calls return the cached list.
    Use _reload_stale_visualizers() to refresh entries whose files have changed.

    Returns:
        List of loaded visualizer modules, in priority order (first found wins). Last visualizer is a generic catchall, so that next(vis for vis in _visualizers() if vis.can_visualize(v)) always returns something
    """
    if len(_loaded_visualizers) == 0:
        _reload_stale_visualizers()

    return [vis for _, _, vis in _loaded_visualizers] + [cast(Visualizer, GenericVisualizer)]


def _reload_stale_visualizers() -> None:
    """
    Check loaded visualizers against their files' mtimes and reload any that changed.
    Also picks up new visualizer files and drops deleted ones.
    """
    loaded_by_path: Dict[str, Tuple[str, float, Visualizer]] = {fp_mtime_vis[0]: fp_mtime_vis for fp_mtime_vis in _loaded_visualizers}

    _loaded_visualizers.clear()
    for dir_path in search_paths:
        if not os.path.isdir(dir_path):
            continue
        for fp in sorted(glob.glob(os.path.join(dir_path, '*_visualizer.py'))):
            fp_mtime_vis = loaded_by_path.get(fp)
            now_mtime = os.path.getmtime(fp)
            # use cached if mtime same
            if fp_mtime_vis is not None and now_mtime == fp_mtime_vis[1]:
                _loaded_visualizers.append(fp_mtime_vis)
            else:
                vis = _visualizer_from_file(fp)
                if vis is not None:
                    _loaded_visualizers.append((fp, now_mtime, vis))


# ============================================================================
# POOL WORKER INFRASTRUCTURE
# Pre-spawned process pool for fast, cross-platform execution
# ============================================================================


def emit_meta(meta: str) -> None:
    """Emit a meta message for debugging/timing."""
    _write_message({"type": "meta", "meta": meta, "t": time.time()})


def emit_output(stream: str, text: str, stdin_offset: int) -> None:
    """Stream a chunk of the program's stdout/stderr to the editor.

    `stdin_offset` is how much of the stdin document had been consumed when the
    text was written, which is what places the chunk between the right two lines
    of the console.
    """
    _emit({
        "type": "output",
        "stream": stream,
        "text": text,
        "stdin_offset": stdin_offset,
    })


def emit_checkpoint_ready(checkpoint: int, **detail: Any) -> None:
    """Emit a message indicating a checkpoint is ready.

    Never held: a checkpoint report is how the worker offers itself to the
    editor, so it belongs to no run. Checkpoint 3 reports the widget it paused
    before and the `step` it paused at -- which is how the editor knows which of
    its widgets this run will not re-emit, and which runs this worker can serve.
    """
    _write_message({
        "type": "checkpoint_ready",
        "checkpoint": checkpoint,
        "pid": os.getpid(),
        **detail,
    })


def _parse_models_and_events(models_and_events_json: str) -> List[Dict[str, Any]]:
    """The editor's snapshot of every widget's model and queued events."""
    if not models_and_events_json or not models_and_events_json.strip():
        return []
    try:
        return _js_restore(json.loads(models_and_events_json))
    except Exception:
        return []


def _install_run(cmd: Dict[str, Any]) -> None:
    """Adopt the arriving run's identity at the checkpoint 3 pause.

    Deliberately not `_reset_run_state`, and deliberately not the rest of
    `_execute_run`'s preamble: the interpreter is parked inside the user's live
    loops, and zeroing `execution_step`, `_ctx_stack`, `_ctx_counts` or
    `_run_models` under it would renumber every step the editor matched this
    worker on and throw away the models a site logged more than once carries
    forward. Everything else -- the code, the globals, the loop selections, the
    installed streams -- is identical by construction, because every input that
    determines it is part of the key the pool was warmed under.
    """
    global models_and_events, _current_run_id, _focused_line

    _current_run_id = cmd.get('run_id', '')
    _focused_line = cmd.get('focused_line')
    set_live_only(bool(cmd.get('live_only', False)))
    models_and_events = _parse_models_and_events(cmd.get('models_and_events', ''))


def _release_hold() -> None:
    """Write everything the warm held, under the run that just arrived.

    Items are dropped. The editor already holds byte-identical ones from the run
    that warmed this worker -- that is the same premise that makes the warm
    valid at all -- so re-sending them is IPC and a re-render for nothing. An
    item that answered queued events is the exception: it is the only thing that
    tells the editor which events were handled, so dropping it would strand them
    in its queue forever. So is one carrying commands, which travel on the item
    (see `log_value`) and are owed to the run that arrives.
    """
    global _held

    held, _held = _held or [], None
    for msg in held:
        if (msg.get("type") == "item" and not msg["item"].get("handledEventIds")
                and not msg["item"].get("commands")):
            continue
        # Assigned, not filled in: these were captured with no run id at all.
        msg["run_id"] = _current_run_id
        _write_message(msg)


def _pause_at_checkpoint3(line: int, site: int) -> None:
    """Stop just before visualizing this widget and wait for a run to resume.

    This is the whole point of checkpoint 3. Everything above this log site --
    reading the CSV, fitting the model, building the DataFrame -- has already
    run, and its result is live on the stack. The run that arrives gets all of
    it for free and pays only for this visualizer and the tail of the program.

    Either a run arrives and this returns -- and `log_value` carries on
    visualizing the widget as any run would -- or the worker exits here.
    """
    global _checkpoint3_target

    step = execution_step
    _checkpoint3_target = None  # a second logging of this site is an ordinary one

    emit_checkpoint_ready(3, line=line, visIndex=site, step=step)

    # Blocking on purpose: the protocol fd is still in blocking mode on this
    # path (see `_warm_to_checkpoint3`), so this waits rather than spins.
    text = read_stdin_line()
    cmd = None
    if text is not None:
        try:
            cmd = json.loads(text.strip())
        except ValueError:
            cmd = None

    if not isinstance(cmd, dict) or cmd.get('type') != 'run':
        # The editor killed us, or said something we don't understand. Nothing
        # has been written, so nothing is owed to anyone and there is nothing to
        # flush. `os._exit` rather than `sys.exit`: we are inside the user's call
        # stack, where a bare `except:` around the visualized expression would
        # swallow SystemExit and carry on running a program nobody is watching.
        os._exit(0)

    _install_run(cmd)
    emit_meta(f'checkpoint3-run-{_current_run_id}')
    # In-band and ahead of everything else this run will write, so the editor
    # learns which of its widgets this run will not re-emit before any of them
    # could arrive. The service doesn't synthesize this: on the same stream
    # there is no ordering left to argue about.
    _write_message({"type": "resumed", "run_id": _current_run_id,
                    "line": line, "visIndex": site, "step": step})
    _release_hold()
    _restart_live_tables()

    # Only now: from here the fd carries events for a run already under way,
    # drained when a visualizer is reached.
    unblock_stdin()




def _eval_in_scope_keyword(lineno: int, col_offset: int) -> ast.keyword:
    """Build AST for the keyword argument: eval_in_scope=lambda _c: eval(_c)"""
    param = ast.arg(arg='_c', lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset)
    body = ast.Call(
        func=ast.Name(id='eval', ctx=ast.Load(), lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset),
        args=[ast.Name(id='_c', ctx=ast.Load(), lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset)],
        keywords=[], lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset
    )
    lam = ast.Lambda(
        args=ast.arguments(posonlyargs=[], args=[param], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
        body=body, lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset
    )
    return ast.keyword(arg='eval_in_scope', value=lam, lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset)


def _stored_names(target: ast.AST) -> List[str]:
    """Names an assignment target binds, in source order."""
    return [n.id for n in ast.walk(target)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]


def _annotate_for_scopes(statements: List[ast.stmt], defined: FrozenSet[str] = frozenset()) -> Set[str]:
    """Note on each `for` and `while` loop, as `_snc_defined`, the names bound in its
    scope by the time it ends -- before it, or by it. A step added to the loop
    (see for_loop_visualizer) initializes its accumulator only when it isn't
    one of them. Returns the names `statements` bind.

    Each loop also gets, as `_snc_initializers`, the lines of the assignment
    that last set each name right before it in its own block: `name = ...`,
    with nothing between it and the loop touching the name. Setting an
    accumulator's starting value (see for_loop_visualizer) rewrites that line.

    Read off the source before the transformer rewrites it, so the names are
    the user's own. A function body is a scope of its own, starting from its
    parameters; whatever it binds stays inside it."""
    bound: Set[str] = set()
    initializers: Dict[str, Tuple[int, int]] = {}
    for node in statements:
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            node._snc_initializers = dict(initializers)  # type: ignore[attr-defined]
        # Anything after an initializer that so much as names it -- `x += 1`,
        # `x.append(1)` -- means rewriting it would no longer set the value
        # the loop starts from.
        for name in {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}:
            initializers.pop(name, None)
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            initializers[node.targets[0].id] = (node.lineno, node.end_lineno or node.lineno)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
            params.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
            _annotate_for_scopes(node.body, frozenset(params))
            bound.add(node.name)
            continue
        if isinstance(node, ast.ClassDef):
            _annotate_for_scopes(node.body)
            bound.add(node.name)
            continue
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            bound.update(name for target in targets for name in _stored_names(target))
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            if not isinstance(node, ast.While):
                bound.update(_stored_names(node.target))
            bound |= _annotate_for_scopes(node.body, defined | bound)
            node._snc_defined = defined | bound  # type: ignore[attr-defined]
            bound |= _annotate_for_scopes(node.orelse, defined | bound)
            continue
        # Any other block (if, while, with, try, match): its bodies run in
        # this scope, and might bind before the loop after it.
        bodies = [getattr(node, field, None) or [] for field in ('body', 'orelse', 'finalbody')]
        bodies += [h.body for h in getattr(node, 'handlers', [])]
        bodies += [c.body for c in getattr(node, 'cases', [])]
        for body in bodies:
            bound |= _annotate_for_scopes(body, defined | bound)
    return bound


class CodeTransformer(ast.NodeTransformer):
    """
    AST transformer that injects logging statements into Python code.

    This class inherits from ast.NodeTransformer, which provides a visitor pattern
    for traversing and modifying Abstract Syntax Trees. Each visit_* method
    corresponds to a specific AST node type (assignments, if statements, etc.).

    The transformer works by:
    1. Walking through each node in the AST
    2. For nodes we want to log (assignments, conditionals, loops), creating
       new AST nodes that include logging calls
    3. Using temporary variables to avoid side effects and ensure we capture
       the exact values that were computed

    The simplified logging function (_log_value) is injected into the transformed
    code and called at runtime for all types of values.

    Adds an underscore to the function to avoid infinite loop when we run it on this file itself.
    """

    def __init__(self, source_code: str = ''):
        """Initialize the transformer with a counter for generating unique temp variables."""
        self.temp_var_counter = 0  # Used to generate unique temporary variable names
        self.site_counter: Dict[int, int] = {}  # Log sites assigned so far, per line
        self.source_code = source_code

    def _get_temp_var(self) -> str:
        """
        Generate a unique temporary variable name.

        These temporary variables are used to store intermediate values so we can
        log them without affecting the original program's behavior. For example,
        instead of logging "x + 2" directly (which might have side effects if
        evaluated multiple times), we store it in a temp variable first.

        Returns:
            A unique variable name like "_snc_temp_1", "_snc_temp_2", etc.
        """
        self.temp_var_counter += 1
        return f"_snc_temp_{self.temp_var_counter}"

    def _next_site(self, line: int) -> int:
        """The static index of the next log site on `line`. (line, site) is
        what identifies a visualizer across runs and across the iterations of
        a loop, so it must not depend on how often the line runs."""
        site = self.site_counter.get(line, 0)
        self.site_counter[line] = site + 1
        return site

    def _site_keyword(self, line: int, lineno: int, col_offset: int) -> ast.keyword:
        return ast.keyword(
            arg='site',
            value=ast.Constant(value=self._next_site(line), lineno=lineno, col_offset=col_offset,
                               end_lineno=lineno, end_col_offset=col_offset),
            lineno=lineno, col_offset=col_offset, end_lineno=lineno, end_col_offset=col_offset,
        )

    @staticmethod
    def _loc(at: ast.AST) -> Dict[str, int]:
        """Location attributes for a generated node standing where `at` is."""
        return dict(lineno=at.lineno, col_offset=at.col_offset,
                    end_lineno=getattr(at, 'end_lineno', None) or at.lineno,
                    end_col_offset=getattr(at, 'end_col_offset', None) or at.col_offset)

    def _hook_call(self, name: str, id_line: int, at: ast.AST,
                   kwargs: Optional[Dict[str, ast.expr]] = None) -> ast.Expr:
        """`name(id_line, **kwargs)` as a statement, located where `at` is."""
        loc = self._loc(at)
        keywords = [ast.keyword(arg=k, value=v, **loc) for k, v in (kwargs or {}).items()]
        return ast.Expr(value=ast.Call(
            func=ast.Name(id=name, ctx=ast.Load(), **loc),
            args=[ast.Constant(value=id_line, **loc)], keywords=keywords, **loc), **loc)

    def _wrap_context(self, id_line: int, enter: str, body: List[ast.stmt], at: ast.AST, exit: str = '_snc_ctx_exit',
                      enter_kwargs: Optional[Dict[str, ast.expr]] = None) -> List[ast.stmt]:
        """`enter(id_line); try: body except BaseException as e:
        _snc_ctx_error(e); raise finally: exit(id_line)` -- the frame is popped
        however the body leaves (fall-through, break, return, or an exception),
        and an exception is told where it came from before that."""
        loc = self._loc(at)
        handler = ast.ExceptHandler(
            type=ast.Name(id='BaseException', ctx=ast.Load(), **loc), name='_snc_err',
            body=[
                ast.Expr(value=ast.Call(
                    func=ast.Name(id='_snc_ctx_error', ctx=ast.Load(), **loc),
                    args=[ast.Name(id='_snc_err', ctx=ast.Load(), **loc)], keywords=[], **loc), **loc),
                ast.Raise(exc=None, cause=None, **loc),
            ], **loc)
        return [
            self._hook_call(enter, id_line, at, enter_kwargs),
            ast.Try(body=body, handlers=[handler], orelse=[],
                    finalbody=[self._hook_call(exit, id_line, at)], **loc),
        ]

    def _line_indent(self, line: int) -> str:
        """The whitespace `line` of the source starts with."""
        lines = self.source_code.split('\n')
        text = lines[line - 1] if 1 <= line <= len(lines) else ''
        return text[:len(text) - len(text.lstrip())]

    def _source_segment(self, node: ast.AST) -> str:
        """Get the original source text for an AST node, falling back to ast.unparse."""
        seg = ast.get_source_segment(self.source_code, node) if self.source_code else None
        if seg:
            return seg
        try:
            return ast.unparse(node)
        except Exception:
            return "result"

    def _create_assignment(self, target_id: str, value: ast.expr, lineno: int, col_offset: int) -> ast.Assign:
        """
        Helper to create an AST assignment node with proper location information.

        Args:
            target_id: The variable name to assign to
            value: The expression to assign
            lineno: Line number for the AST node
            col_offset: Column offset for the AST node

        Returns:
            An AST assignment node with valid location ranges
        """
        # Create the target name node with proper locations
        target_name = ast.Name(
            id=target_id,
            ctx=ast.Store(),
            lineno=lineno,
            col_offset=col_offset,
            end_lineno=lineno,
            end_col_offset=col_offset + len(target_id)
        )

        # Estimate the end position for the entire assignment
        end_col = col_offset + len(target_id) + 3  # "var = "
        if hasattr(value, 'end_col_offset') and value.end_col_offset is not None:
            end_col = max(end_col, value.end_col_offset)
        else:
            end_col += 10  # Reasonable estimate for RHS

        return ast.Assign(
            targets=[target_name],
            value=value,
            lineno=lineno,
            col_offset=col_offset,
            end_lineno=lineno,
            end_col_offset=end_col
        )

    @staticmethod
    def _node_span(node: ast.expr) -> 'tuple[int, int, int, int] | None':
        """Where a node sits in the original source, for a visualizer that can
        rewrite the expression it is showing (the list visualizer's Sort).

        Only nodes whose value IS what gets visualized are worth a span, so this
        is called at the three log sites where that holds -- an assignment's
        right-hand side, a bare expression statement, a return -- and nowhere
        else. A `for` target is bound by its statement rather than written on
        it, and an `if` test rebinds nothing, so neither has an expression a
        rewrite could stand on.
        """
        end_lineno = getattr(node, 'end_lineno', None)
        end_col_offset = getattr(node, 'end_col_offset', None)
        if end_lineno is None or end_col_offset is None:
            return None
        return (node.lineno, node.col_offset, end_lineno, end_col_offset)

    def _create_log_call(self, func_name: str, line: int, var_name: str, lineno: int, col_offset: int,
                         var_and_exp: 'tuple[str | None, str] | None' = None,
                         source_span: 'tuple[int, int, int, int] | None' = None) -> ast.Expr:
        """
        Helper to create a logging function call with loop context information.

        Args:
            func_name: Name of the logging function to call
            line: The original line number to log
            var_name: The variable name containing the value to log
            lineno: Line number for the AST node
            col_offset: Column offset for the AST node
            var_and_exp: (original_var_name | None, expression_text) to embed
                as a keyword argument in the generated call

        Returns:
            An AST expression statement containing the function call with valid location ranges
        """
        # Create function name node with proper locations
        func_node = ast.Name(
            id=func_name,
            ctx=ast.Load(),
            lineno=lineno,
            col_offset=col_offset,
            end_lineno=lineno,
            end_col_offset=col_offset + len(func_name)
        )

        # Create constant argument for line number
        line_const = ast.Constant(
            value=line,
            lineno=lineno,
            col_offset=col_offset + len(func_name) + 1,  # After "func_name("
            end_lineno=lineno,
            end_col_offset=col_offset + len(func_name) + 1 + len(str(line))
        )

        # Create variable name argument
        var_arg_col = col_offset + len(func_name) + 1 + len(str(line)) + 2  # After "func_name(line, "
        var_node = ast.Name(
            id=var_name,
            ctx=ast.Load(),
            lineno=lineno,
            col_offset=var_arg_col,
            end_lineno=lineno,
            end_col_offset=var_arg_col + len(var_name)
        )

        # Build the arguments list
        args = [line_const, var_node]

        # Create the call node
        call_end_col = var_arg_col + len(var_name) + 1  # After closing paren

        keywords = [self._site_keyword(line, lineno, col_offset), _eval_in_scope_keyword(lineno, col_offset)]
        if var_and_exp is not None:
            vn, ex = var_and_exp
            tuple_node = ast.Tuple(
                elts=[
                    ast.Constant(value=vn, lineno=lineno, col_offset=col_offset,
                                 end_lineno=lineno, end_col_offset=col_offset),
                    ast.Constant(value=ex, lineno=lineno, col_offset=col_offset,
                                 end_lineno=lineno, end_col_offset=col_offset),
                ],
                ctx=ast.Load(), lineno=lineno, col_offset=col_offset,
                end_lineno=lineno, end_col_offset=col_offset,
            )
            keywords.append(ast.keyword(
                arg='var_and_exp', value=tuple_node,
                lineno=lineno, col_offset=col_offset,
                end_lineno=lineno, end_col_offset=col_offset,
            ))
        if source_span is not None:
            keywords.append(ast.keyword(
                arg='source_span',
                value=ast.Tuple(
                    elts=[ast.Constant(value=n, lineno=lineno, col_offset=col_offset,
                                       end_lineno=lineno, end_col_offset=col_offset)
                          for n in source_span],
                    ctx=ast.Load(), lineno=lineno, col_offset=col_offset,
                    end_lineno=lineno, end_col_offset=col_offset,
                ),
                lineno=lineno, col_offset=col_offset,
                end_lineno=lineno, end_col_offset=col_offset,
            ))

        call_node = ast.Call(
            func=func_node,
            args=args,
            keywords=keywords,
            lineno=lineno,
            col_offset=col_offset,
            end_lineno=lineno,
            end_col_offset=call_end_col
        )

        # Create the expression statement
        return ast.Expr(
            value=call_node,
            lineno=lineno,
            col_offset=col_offset,
            end_lineno=lineno,
            end_col_offset=call_end_col
        )

    def _transform_statement_list(self, statements: List[ast.stmt]) -> List[ast.stmt]:
        """
        Helper to recursively transform a list of statements.

        This handles the common pattern of transforming statement lists in
        if/for/while bodies and orelse clauses.

        Args:
            statements: List of statements to transform

        Returns:
            List of transformed statements (may be longer due to injected logging)
        """
        result = []
        for stmt in statements:
            transformed = self.visit(stmt)
            if isinstance(transformed, list):
                result.extend(transformed)
            else:
                result.append(transformed)
        return result

    def visit_Assign(self, node: ast.Assign) -> List[ast.stmt]:
        """
        Transform assignment statements to log RHS values.

        This method is called whenever the AST contains an assignment node (e.g., x = 5).
        We transform it into three statements to capture the RHS value:

        Original:  x = 5
        Becomes:   _snc_temp_1 = 5          # Store RHS in temp variable
                   x = _snc_temp_1          # Original assignment using temp
                   _log_value(1, _snc_temp_1)  # Log the value

        This approach ensures we capture the exact computed value without
        side effects, even for complex expressions like x = expensive_function().

        Args:
            node: The AST assignment node to transform

        Returns:
            List of three AST statements: temp assignment, original assignment, log call
        """
        # First, recursively transform any nested expressions in the assignment
        node = cast(ast.Assign, self.generic_visit(node))
        assert isinstance(node, ast.Assign)

        # Create a temporary variable to store the RHS value
        temp_var = self._get_temp_var()

        # Use different column offsets to avoid conflicts
        # Original statement at col 0, temp assignment at col 1000, log call at col 2000
        temp_col = 1000
        log_col = 2000

        # Create assignment to temp variable: temp_var = RHS
        temp_assign = self._create_assignment(temp_var, node.value, node.lineno, temp_col)

        # Create temp variable name node for original assignment
        temp_var_node = ast.Name(
            id=temp_var,
            ctx=ast.Load(),
            lineno=node.lineno,
            col_offset=node.col_offset + 20,  # After LHS =
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 20 + len(temp_var)
        )

        # Create the original assignment but using temp variable: LHS = temp_var
        original_assign = ast.Assign(
            targets=node.targets,  # The original LHS (could be multiple targets)
            value=temp_var_node,  # Use temp variable as RHS
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 20 + len(temp_var)
        )

        # Create logging call: _log_value(line, temp_var, var_and_exp=...)
        vae = None
        span = None
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            vn = node.targets[0].id
            vae = (vn, vn)
            # A single-name assignment's right-hand side is what the visualizer
            # is showing, so it is a thing the visualizer can rewrite. A tuple
            # target is not: no one of its names holds the value logged here.
            span = self._node_span(node.value)
        log_call = self._create_log_call('_log_value', node.lineno, temp_var, node.lineno, log_col, var_and_exp=vae, source_span=span)

        # Return all three statements as a list
        return [temp_assign, original_assign, log_call]

    def visit_AugAssign(self, node: ast.AugAssign) -> List[ast.stmt]:
        """
        Transform augmented assignment statements to log resulting values.

        This method handles operators like +=, -=, *=, /=, etc. We want to log
        the final value after the operation, not the RHS value.

        Original:  x += 5
        Becomes:   _snc_temp_1 = x + 5        # Calculate result
                   x = _snc_temp_1            # Do the assignment
                   _log_value(1, _snc_temp_1) # Log the result

        Args:
            node: The AST augmented assignment node to transform

        Returns:
            List of three AST statements: temp assignment, original assignment, log call
        """
        # First, recursively transform any nested expressions
        node = cast(ast.AugAssign, self.generic_visit(node))
        assert isinstance(node, ast.AugAssign)

        if isinstance(node.target, (ast.Subscript, ast.Attribute)):
            return self._transform_augmented_target(node)

        # Create a temporary variable to store the result
        temp_var = self._get_temp_var()

        # Use different column offsets to avoid conflicts
        temp_col = 1000
        log_col = 2000

        # Create a binary operation: target op value
        # For x += 5, this creates: x + 5
        binary_op = ast.BinOp(
            left=ast.Name(
                id=cast(ast.Name, node.target).id,
                ctx=ast.Load(),
                lineno=node.lineno,
                col_offset=node.col_offset,
                end_lineno=node.lineno,
                end_col_offset=node.col_offset + 10
            ),
            op=node.op,  # The operator (+, -, *, /, etc.)
            right=node.value,  # The RHS value
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 20
        )

        # Create assignment to temp variable: temp_var = target op value
        temp_assign = self._create_assignment(temp_var, binary_op, node.lineno, temp_col)

        # Create temp variable name node for original assignment
        temp_var_node = ast.Name(
            id=temp_var,
            ctx=ast.Load(),
            lineno=node.lineno,
            col_offset=node.col_offset + 20,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 20 + len(temp_var)
        )

        # Create regular assignment: target = temp_var
        original_assign = ast.Assign(
            targets=[node.target],  # The original target
            value=temp_var_node,   # Use temp variable as RHS
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 20 + len(temp_var)
        )

        vae = (node.target.id, node.target.id) if isinstance(node.target, ast.Name) else None
        log_call = self._create_log_call('_log_value', node.lineno, temp_var, node.lineno, log_col, var_and_exp=vae)

        # Return all three statements as a list
        return [temp_assign, original_assign, log_call]

    def _transform_augmented_target(self, node: ast.AugAssign) -> List[ast.stmt]:
        """Cache the target before the RHS, then use native in-place semantics.

        For d[key()] += rhs(): container = d; key = key(); result = container[key];
        result += rhs(); container[key] = result; _log_value(line, result).
        Neither logging nor the store may evaluate the original target again.
        """
        statements: List[ast.stmt] = []

        def capture(value: ast.expr) -> ast.Name:
            name = self._get_temp_var()
            statements.append(self._create_assignment(name, value, node.lineno, 1000))
            return ast.copy_location(ast.Name(id=name, ctx=ast.Load()), node)

        def slice_expression(key: ast.expr) -> ast.expr:
            # Slice nodes are only legal inside a subscript, not as an
            # assignment's RHS. Use the runtime builtin even if `slice` is shadowed.
            if isinstance(key, ast.Slice):
                return ast.copy_location(ast.Call(
                    func=ast.Name(id='_snc_slice', ctx=ast.Load()),
                    args=[part if part is not None else ast.Constant(value=None)
                          for part in (key.lower, key.upper, key.step)], keywords=[]), key)
            if isinstance(key, ast.Tuple):
                return ast.copy_location(ast.Tuple(
                    elts=[slice_expression(part) for part in key.elts], ctx=ast.Load()), key)
            return key

        target = copy.deepcopy(node.target)
        target.value = capture(target.value)
        if isinstance(target, ast.Subscript):
            target.slice = capture(slice_expression(target.slice))
        loaded_target = copy.deepcopy(target)
        loaded_target.ctx = ast.Load()
        result = capture(loaded_target)
        statements.append(ast.copy_location(ast.AugAssign(
            target=ast.Name(id=result.id, ctx=ast.Store()), op=node.op, value=node.value), node))
        statements.append(ast.copy_location(ast.Assign(targets=[target], value=result), node))
        statements.append(self._create_log_call(
            '_log_value', node.lineno, result.id, node.lineno, 2000))
        return statements

    def visit_If(self, node: ast.If) -> List[ast.stmt]:
        """Transform if statements to log condition results."""
        return self._transform_if(node, self._transform_statement_list, self._transform_statement_list)

    def _transform_if(self, node: ast.If, transform_body: Callable[[List[ast.stmt]], List[ast.stmt]],
                      transform_orelse: Callable[[List[ast.stmt]], List[ast.stmt]]) -> List[ast.stmt]:
        """visit_If, with its branches transformed by the functions given: a
        `for` body's (see CodeTransformer._for_if) notes the columns in them.
        The condition's log call takes the line's next site before either
        branch is transformed."""
        # Create temporary variable for condition
        temp_var = self._get_temp_var()

        # Use different column offsets to avoid conflicts
        temp_col = 1000
        log_col = 2000

        # Create assignment: temp_var = condition
        temp_assign = self._create_assignment(temp_var, node.test, node.lineno, temp_col)

        vae = (None, self._source_segment(node.test))
        log_call = self._create_log_call('_log_value', node.lineno, temp_var, node.lineno, log_col, var_and_exp=vae)

        # Transform the body and orelse recursively using helper
        new_body = transform_body(node.body)
        new_orelse = transform_orelse(node.orelse)

        # Create temp variable name node for the if condition
        temp_var_node = ast.Name(
            id=temp_var,
            ctx=ast.Load(),
            lineno=node.lineno,
            col_offset=node.col_offset + 3,  # After "if "
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 3 + len(temp_var)
        )

        # Create new if statement with temp variable as condition
        new_if = ast.If(
            test=temp_var_node,
            body=new_body,
            orelse=new_orelse,
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.end_lineno if hasattr(node, 'end_lineno') else node.lineno,
            end_col_offset=node.end_col_offset if hasattr(node, 'end_col_offset') else node.col_offset + 10
        )

        # Return a list: [temp_assign, log_call, new_if]
        return [temp_assign, log_call, new_if]

    def _extract_target_names(self, target: ast.expr) -> List[str]:
        """
        Extract all variable names from a loop target, handling both simple names and tuple unpacking.

        Args:
            target: The target expression (ast.Name for simple, ast.Tuple for unpacking)

        Returns:
            List of variable names as strings
        """
        if isinstance(target, ast.Name):
            # Simple case: for i in range(3)
            return [target.id]
        elif isinstance(target, ast.Tuple):
            # Tuple unpacking: for a, b in zip(list1, list2)
            names = []
            for elt in target.elts:
                if isinstance(elt, ast.Name):
                    names.append(elt.id)
                # Could handle nested tuples recursively, but that's rare
            return names
        else:
            # Other cases (lists, etc.) - not common in for loops
            return []

    def visit_For(self, node: ast.For) -> List[ast.stmt]:
        """Transform for loops to log iteration variables, including tuple
        unpacking, and to track which iteration is running (see loop_enter).

        The loop's table (see loop_enter) has a column per log site that is
        either a name the loop binds or an assignment directly in its body --
        its role, not whether a name appears: a variable the body only reads
        gets none. It is logged on the loop's last line, at a site of its own
        taken after the body's, so a loop nested inside takes the one before."""
        if True:
            # Each iteration begins by advancing the loop's frame, before any
            # of its values are logged.
            new_body = [self._hook_call('_snc_loop_iter', node.lineno, node)]
            columns: List[Tuple[int, int, Tuple[Any, ...]]] = []

            target_names = self._extract_target_names(node.target)
            for i, var_name in enumerate(target_names):
                col_offset = node.col_offset + (i * 50)
                vae = (var_name, var_name)
                columns.append((node.lineno, self.site_counter.get(node.lineno, 0),
                                dataclasses.astuple(ForLoopColumn(var_name, subject=var_name))))
                log_call = self._create_log_call('_log_value', node.lineno, var_name, node.lineno, col_offset, var_and_exp=vae)
                new_body.append(log_call)

            # Add the original body statements (transformed), noting the log
            # site of each one that is a column. Names the loop or an earlier
            # statement sets this iteration carry nothing over from the last.
            new_body.extend(self._for_body(node.body, set(target_names),
                                           getattr(node, '_snc_initializers', {}), columns, ()))

            # Transform orelse if present using helper
            new_orelse = self._transform_statement_list(node.orelse)

            new_for = ast.For(
                target=node.target,
                iter=self.visit(node.iter),
                body=new_body,
                orelse=new_orelse,
                lineno=node.lineno,
                col_offset=node.col_offset,
                end_lineno=node.end_lineno if hasattr(node, 'end_lineno') else node.lineno,
                end_col_offset=node.end_col_offset if hasattr(node, 'end_col_offset') else node.col_offset + 10
            )
            return self._wrap_context(node.lineno, '_snc_loop_enter', [new_for], node,
                                      enter_kwargs={'table': self._loop_table(node, columns, target_names, 'for')})

    def _loop_table(self, node: ast.stmt, columns: List[Tuple[int, int, Tuple[Any, ...]]],
                    target_names: List[str], keyword: str) -> ast.Constant:
        """The static half of a loop's ForLoopTable, as the constant
        loop_enter is passed. Called once its body is transformed: the table's
        site on the loop's last line is taken after every one the body takes
        there, so a loop nested inside takes the one before."""
        body = cast(List[ast.stmt], getattr(node, 'body'))
        end_line = node.end_lineno or node.lineno
        table = (end_line, self._next_site(end_line),
                 self._line_indent(node.lineno), self._line_indent(body[0].lineno),
                 tuple(columns), tuple(target_names),
                 tuple(sorted(getattr(node, '_snc_defined', ()))),
                 (body[0].lineno, body[-1].end_lineno or body[-1].lineno),
                 tuple(self.source_code.split('\n')[node.lineno - 1:end_line]) if self.source_code else (),
                 self.source_code, keyword)
        return ast.Constant(value=table, **self._loc(node))

    def _for_body(self, statements: List[ast.stmt], assigned: Set[str],
                  initializers: Dict[str, Tuple[int, int]],
                  columns: List[Tuple[int, int, Tuple[Any, ...]]],
                  path: Tuple[Tuple[int, int, str, int, int], ...]) -> List[ast.stmt]:
        """`statements` of a `for` body, or of an `if` branch in one at
        `path`, transformed, appending to `columns` the (line, site, fields)
        of each that is a column. `assigned` is what this iteration has set
        by the time they run, and grows as they do.

        A branch none of whose lines is a column gets its first as a
        placeholder, so it is drawn all the same: a new branch's `pass`, an
        `else` that only prints."""
        new_body: List[ast.stmt] = []
        had = len(columns)
        for stmt in statements:
            # Every `if` is a chain of branches -- a guard that only
            # continues or breaks too, so it can be changed from the table.
            if isinstance(stmt, ast.If):
                new_body.extend(self._for_if(stmt, assigned, initializers, columns, path, stmt.lineno, 0))
                continue
            if isinstance(stmt, (ast.For, ast.While)):
                # A loop inside is a column whose cell is its own table, which
                # ctx_exit hands over under LOOP_SITE as the loop ends.
                columns.append((stmt.lineno, LOOP_SITE, dataclasses.astuple(ForLoopColumn(
                    self._loop_header(stmt), (stmt.lineno, stmt.end_lineno or stmt.lineno),
                    path=path, indent=self._line_indent(stmt.lineno), loop=True))))
            column = self._for_column(stmt, assigned, initializers)
            assigned.update(n.id for n in ast.walk(stmt)
                            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
            transformed = self.visit(stmt)
            new_body.extend(transformed if isinstance(transformed, list) else [transformed])
            if column is None:
                continue
            column = dataclasses.replace(column, path=path)
            if column.in_place and column.subject:
                # Its line's own site is the call's return value. The name
                # after it is recorded under a key no log site has, one per
                # statement however many share the line.
                site = -1 - stmt.col_offset
                new_body.append(self._hook_call('_snc_record_cell', stmt.lineno, stmt, {
                    'site': ast.Constant(value=site, **self._loc(stmt)),
                    'value': ast.Name(id=column.subject, ctx=ast.Load(), **self._loc(stmt)),
                }))
            else:
                # The assignment's own log call is the last site visiting
                # it assigned on its line (see visit_Assign).
                site = self.site_counter[stmt.lineno] - 1
            # Plain tuples, to be a constant in the code; loop_enter rebuilds it.
            columns.append((stmt.lineno, site, dataclasses.astuple(column)))
        if path and statements and len(columns) == had:
            first = statements[0]
            # No site: nothing logged on its line is its value.
            columns.append((first.lineno, None, dataclasses.astuple(ForLoopColumn(
                ' '.join(self._source_segment(first).split()), (first.lineno, first.end_lineno or first.lineno),
                path=path, indent=self._line_indent(first.lineno), placeholder=True))))
        return new_body

    def _for_if(self, node: ast.If, assigned: Set[str], initializers: Dict[str, Tuple[int, int]],
                columns: List[Tuple[int, int, Tuple[Any, ...]]],
                path: Tuple[Tuple[int, int, str, int, int], ...],
                chain: int, branch: int) -> List[ast.stmt]:
        """An `if` in a `for` body, branch `branch` of the chain starting on
        line `chain`: a column for its condition, then its branches' columns
        under `path` and the branch. An `elif` continues the chain; an `if`
        inside an `else:` block starts one of its own.

        Each branch starts from what was set before the chain, since only one
        runs, and nothing it sets counts as set after it."""
        header = f"{'if' if branch == 0 else 'elif'} {' '.join(self._source_segment(node.test).split())}"
        here = path + ((chain, branch, header, node.body[0].lineno,
                        node.body[-1].end_lineno or node.body[-1].lineno),)
        # The site the condition's log call is about to take.
        cond_site = self.site_counter.get(node.lineno, 0)
        columns.append((node.lineno, cond_site, dataclasses.astuple(ForLoopColumn(
            header, path=here, cond=True, indent=self._line_indent(node.lineno)))))

        def transform_orelse(orelse: List[ast.stmt]) -> List[ast.stmt]:
            if not orelse:
                return []
            first = orelse[0]
            if (len(orelse) == 1 and isinstance(first, ast.If)
                    and first.col_offset == node.col_offset and first.lineno != node.lineno):
                return self._for_if(first, assigned, initializers, columns, path, chain, branch + 1)
            last = orelse[-1].end_lineno or orelse[-1].lineno
            return self._for_body(orelse, set(assigned), initializers, columns,
                                  path + ((chain, branch + 1, 'else', first.lineno, last),))

        return self._transform_if(
            node, lambda body: self._for_body(body, set(assigned), initializers, columns, here), transform_orelse)

    def _loop_header(self, node: ast.stmt) -> str:
        """A loop's header as its column reads it, whitespace collapsed and
        with no colon: `for x in l`, `while n > 0`."""
        if isinstance(node, ast.For):
            target, iterable = self._source_segment(node.target), self._source_segment(node.iter)
            return ' '.join(f'for {target} in {iterable}'.split())
        return ' '.join(f'while {self._source_segment(cast(ast.While, node).test)}'.split())

    def _for_column(self, stmt: ast.stmt, assigned: Set[str],
                    initializers: Dict[str, Tuple[int, int]]) -> Optional[ForLoopColumn]:
        """The ForLoopColumn of a statement directly in a `for` body,
        or None when it isn't a column: an assignment, or a method called on a
        name, whose column is the name after the call -- `arr2.append(x)`
        returns None, and its line is there to change arr2.

        An accumulator reads its subject's value from the iteration before:
        it reads the name, and nothing earlier in this iteration -- `assigned`
        -- has set it fresh."""
        subject: Optional[str] = None
        reads = in_place = False
        if isinstance(stmt, ast.Assign):
            shown: ast.expr = stmt.targets[0]
            if len(stmt.targets) == 1 and isinstance(shown, ast.Name):
                subject = shown.id
                reads = any(isinstance(n, ast.Name) and n.id == subject and isinstance(n.ctx, ast.Load)
                            for n in ast.walk(stmt.value))
        elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            shown = stmt.target
            subject, reads = shown.id, True
        elif (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
              and isinstance(stmt.value.func, ast.Attribute) and isinstance(stmt.value.func.value, ast.Name)):
            shown = stmt.value.func.value
            subject, reads, in_place = shown.id, True, True
        else:
            return None
        label = ' '.join(self._source_segment(stmt).split())
        # Whatever is shown starts the statement, unless it is parenthesized.
        shown_text = ' '.join(self._source_segment(shown).split())
        underline = len(shown_text) if label.startswith(shown_text) else 0
        accumulator = reads and subject not in assigned
        init_span = initializers.get(subject) if accumulator and subject is not None else None
        return ForLoopColumn(label, (stmt.lineno, stmt.end_lineno or stmt.lineno), subject, underline,
                             accumulator, in_place, init_span, indent=self._line_indent(stmt.lineno))

    def visit_While(self, node: ast.While) -> List[ast.stmt]:
        """Transform while loops: their bodies, and which iteration is running.

        A `while` has a table as a `for` does (see visit_For), its columns the
        statements of its body: it binds no names to be columns of their own."""
        new_body: List[ast.stmt] = [self._hook_call('_snc_loop_iter', node.lineno, node)]
        columns: List[Tuple[int, int, Tuple[Any, ...]]] = []
        new_body.extend(self._for_body(node.body, set(), getattr(node, '_snc_initializers', {}), columns, ()))
        new_orelse = self._transform_statement_list(node.orelse)

        new_while = ast.While(
            test=self.visit(node.test),
            body=new_body,
            orelse=new_orelse,
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.end_lineno if hasattr(node, 'end_lineno') else node.lineno,
            end_col_offset=node.end_col_offset if hasattr(node, 'end_col_offset') else node.col_offset + 10
        )
        return self._wrap_context(node.lineno, '_snc_loop_enter', [new_while], node,
                                  enter_kwargs={'table': self._loop_table(node, columns, [], 'while')})

    @staticmethod
    def _suspends(node: ast.FunctionDef) -> bool:
        """Whether the function is a generator: its body can be left and
        re-entered mid-way, which a call frame pushed on entry and popped on
        exit couldn't follow."""
        stack: List[ast.AST] = list(node.body)
        while stack:
            n = stack.pop()
            if isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)):
                return True
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                continue
            stack.extend(ast.iter_child_nodes(n))
        return False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """A function is a loop over its calls: each call runs its body under
        a [def_line, call_number] frame, so a slider on the def line picks a
        call the way one on a loop picks an iteration."""
        suspends = self._suspends(node)
        node = cast(ast.FunctionDef, self.generic_visit(node))
        if suspends:
            return node
        # The parameters are the call's inputs: logged on the def line, the
        # way a `for` target is logged on its line, one site each.
        a = node.args
        params = [p.arg for p in a.posonlyargs + a.args]
        if a.vararg:
            params.append(a.vararg.arg)
        params.extend(p.arg for p in a.kwonlyargs)
        if a.kwarg:
            params.append(a.kwarg.arg)
        param_logs = [
            self._create_log_call('_log_value', node.lineno, name, node.lineno,
                                  node.col_offset + i * 50, var_and_exp=(name, name))
            for i, name in enumerate(params)
        ]
        node.body = self._wrap_context(node.lineno, '_snc_call_enter', param_logs + node.body, node, exit='_snc_call_exit')
        return node

    def visit_Expr(self, node: ast.Expr) -> List[ast.stmt]:
        """
        Transform bare expression statements to log their values.

        A bare expression statement is an expression that stands alone on a line,
        like "x + 5" or "func()". We want to capture and visualize the result
        of these expressions.

        Original:  x + 5
        Becomes:   _snc_temp_1 = x + 5
                   _log_value(1, _snc_temp_1)
                   _snc_temp_1  # Preserve the original expression statement
        """
        # First, recursively transform any nested expressions
        node = cast(ast.Expr, self.generic_visit(node))

        # Skip logging for print calls since we handle them specially in visit_Call
        # This prevents showing the None return value of print() which clutters the display
        if (isinstance(node.value, ast.Call) and
            isinstance(node.value.func, ast.Name) and
            node.value.func.id == 'print'):
            # Just return the original expression without logging
            return [node]

        # Create a temporary variable to store the expression result
        temp_var = self._get_temp_var()

        # Use different column offsets to avoid conflicts
        temp_col = 1000
        log_col = 2000

        # Create assignment to temp variable: temp_var = expression
        temp_assign = self._create_assignment(temp_var, node.value, node.lineno, temp_col)

        # The statement IS the expression, so the span is the same node the
        # source segment above is read from, and no more trustworthy or less.
        vae = (None, self._source_segment(node.value))
        log_call = self._create_log_call('_log_value', node.lineno, temp_var, node.lineno, log_col, var_and_exp=vae, source_span=self._node_span(node.value))

        # Create temp variable name node for the original expression
        temp_var_node = ast.Name(
            id=temp_var,
            ctx=ast.Load(),
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + len(temp_var)
        )

        # Create the original expression statement using temp variable
        original_expr = ast.Expr(
            value=temp_var_node,
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + len(temp_var)
        )

        # Return all three statements as a list
        return [temp_assign, log_call, original_expr]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        """
        Transform print calls to log all their positional arguments.

        When we encounter a print() call, we want to capture and visualize
        ALL non-keyword positional arguments that are being printed.

        Original:  print("hello", "world", 123, sep="-")
        Becomes:   print(_log_and_return(line, "hello"), _log_and_return(line, "world"), _log_and_return(line, 123), sep="-")

        We inject logging for all positional arguments while preserving the
        original print call behavior and leaving keyword arguments unchanged.
        """
        # First, recursively transform any nested expressions
        node = cast(ast.Call, self.generic_visit(node))

        # Check if this is a print call
        if (isinstance(node.func, ast.Name) and
            node.func.id == 'print' and
            len(node.args) > 0):

            # We have a print call with at least one argument
            # Transform ALL positional arguments to include logging
            new_args = []

            for i, arg in enumerate(node.args):
                # Create a call to the helper function that logs and returns the value
                # _log_and_return(line, value, loop_context) -> logs the value and returns it
                log_args = [
                    ast.Constant(
                        value=node.lineno,
                        lineno=node.lineno,
                        col_offset=node.col_offset + (i * 20) + 16,
                        end_lineno=node.lineno,
                        end_col_offset=node.col_offset + (i * 20) + 16 + len(str(node.lineno))
                    ),
                    arg  # The original argument
                ]

                arg_seg = self._source_segment(arg)
                vn, ex = (None, arg_seg)
                vae_tuple = ast.Tuple(
                    elts=[
                        ast.Constant(value=vn, lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0),
                        ast.Constant(value=ex, lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0),
                    ],
                    ctx=ast.Load(), lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0,
                )
                log_and_return_call = ast.Call(
                    func=ast.Name(
                        id='_log_and_return',
                        ctx=ast.Load(),
                        lineno=node.lineno,
                        col_offset=node.col_offset + (i * 20),
                        end_lineno=node.lineno,
                        end_col_offset=node.col_offset + (i * 20) + 15
                    ),
                    args=log_args,
                    keywords=[
                        self._site_keyword(node.lineno, node.lineno, node.col_offset),
                        _eval_in_scope_keyword(node.lineno, node.col_offset),
                        ast.keyword(arg='var_and_exp', value=vae_tuple,
                                    lineno=node.lineno, col_offset=0,
                                    end_lineno=node.lineno, end_col_offset=0),
                    ],
                    lineno=node.lineno,
                    col_offset=node.col_offset + (i * 20),
                    end_lineno=node.lineno,
                    end_col_offset=node.col_offset + (i * 20) + 50
                )

                new_args.append(log_and_return_call)

            return ast.Call(
                func=node.func,
                args=new_args,
                keywords=node.keywords,  # Preserve keyword arguments unchanged
                lineno=node.lineno,
                col_offset=node.col_offset,
                end_lineno=node.end_lineno if hasattr(node, 'end_lineno') else node.lineno,
                end_col_offset=node.end_col_offset if hasattr(node, 'end_col_offset') else node.col_offset + 50
            )

        # If it's not a print call, return the node unchanged
        return node

    def visit_Return(self, node: ast.Return) -> List[ast.stmt]:
        """
        Transform return statements to log their return values.

        This method captures and visualizes the values being returned from functions.
        We want to show users what their functions are actually returning.

        Original:  return x + 5
        Becomes:   _temp_var = x + 5
                   _log_value(line, _temp_var)
                   return _temp_var

        For bare return statements (return with no value), we log None since
        that's what Python functions return by default.

        Args:
            node: The AST return node to transform

        Returns:
            List of statements: temp assignment, log call, and return statement
        """
        # First, recursively transform any nested expressions in the return value
        node = cast(ast.Return, self.generic_visit(node))

        # Handle bare return statements (return with no expression)
        if node.value is None:
            # For bare return, we need to log None using a constant
            # Create a direct log call with None constant
            none_constant = ast.Constant(
                value=None,
                lineno=node.lineno,
                col_offset=2020,
                end_lineno=node.lineno,
                end_col_offset=2024
            )

            log_call_expr = ast.Expr(
                value=ast.Call(
                    func=ast.Name(
                        id='_log_value',
                        ctx=ast.Load(),
                        lineno=node.lineno,
                        col_offset=2000,
                        end_lineno=node.lineno,
                        end_col_offset=2010
                    ),
                    args=[
                        ast.Constant(
                            value=node.lineno,
                            lineno=node.lineno,
                            col_offset=2011,
                            end_lineno=node.lineno,
                            end_col_offset=2011 + len(str(node.lineno))
                        ),
                        none_constant
                    ],
                    keywords=[
                        self._site_keyword(node.lineno, node.lineno, 2000),
                        _eval_in_scope_keyword(node.lineno, 2000),
                        ast.keyword(
                            arg='var_and_exp',
                            value=ast.Tuple(
                                elts=[
                                    ast.Constant(value=None, lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0),
                                    ast.Constant(value='return', lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0),
                                ],
                                ctx=ast.Load(), lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0,
                            ),
                            lineno=node.lineno, col_offset=0, end_lineno=node.lineno, end_col_offset=0,
                        ),
                    ],
                    lineno=node.lineno,
                    col_offset=2000,
                    end_lineno=node.lineno,
                    end_col_offset=2030
                ),
                lineno=node.lineno,
                col_offset=2000,
                end_lineno=node.lineno,
                end_col_offset=2030
            )

            # Create the original return statement (bare return)
            original_return = ast.Return(
                value=None,
                lineno=node.lineno,
                col_offset=node.col_offset,
                end_lineno=node.lineno,
                end_col_offset=node.col_offset + 6  # "return" is 6 chars
            )

            return [log_call_expr, original_return]

        # Handle return statements with expressions
        # Create a temporary variable to store the return value
        temp_var = self._get_temp_var()

        # Use different column offsets to avoid conflicts
        temp_col = 1000
        log_col = 2000

        # Create assignment to temp variable: temp_var = return_expression
        temp_assign = self._create_assignment(temp_var, node.value, node.lineno, temp_col)

        # The returned expression is what is visualized, and the `return`
        # keyword sits outside the span, so a rewrite can't touch it.
        vae = (None, self._source_segment(node.value))
        log_call = self._create_log_call('_log_value', node.lineno, temp_var, node.lineno, log_col, var_and_exp=vae, source_span=self._node_span(node.value))

        # Create temp variable name node for the return statement
        temp_var_node = ast.Name(
            id=temp_var,
            ctx=ast.Load(),
            lineno=node.lineno,
            col_offset=node.col_offset + 7,  # After "return "
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 7 + len(temp_var)
        )

        # Create the return statement using temp variable: return temp_var
        original_return = ast.Return(
            value=temp_var_node,
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.lineno,
            end_col_offset=node.col_offset + 7 + len(temp_var)
        )

        # Return all three statements as a list
        return [temp_assign, log_call, original_return]

def extract_error_line_from_traceback(tb_str: str) -> int:
    """
    Extract the line number where an error occurred from a traceback string.

    This function parses the traceback to find the line number in the user's code
    where the error occurred. It looks for the user code execution in the traceback,
    which appears as 'File "<string>"' when code is executed via exec().

    Args:
        tb_str: The traceback string from traceback.format_exc()

    Returns:
        The line number where the error occurred, or 1 if no line can be determined
    """
    try:
        # Split traceback into lines and look for line number information
        lines = tb_str.strip().split('\n')

        # Look for the last occurrence of user code execution
        # User code appears as 'File "<string>", line X, in <module>'
        user_code_line = None
        for line in lines:
            if 'File "<string>"' in line and 'line' in line and 'in <module>' in line:
                # Extract line number using string parsing
                # Format is: File "<string>", line X, in <module>
                parts = line.split(',')
                for part in parts:
                    if 'line' in part:
                        try:
                            # Extract the number after 'line'
                            line_num = int(part.strip().split()[1])
                            user_code_line = line_num
                            break
                        except (ValueError, IndexError):
                            continue

        if user_code_line is not None:
            # With compiled AST, line numbers should be preserved accurately
            return user_code_line

        # Fallback: look for any line number in the traceback
        for line in lines:
            if 'line' in line.lower() and 'File' in line:
                try:
                    # Try to extract any number that might be a line number
                    words = line.split()
                    for i, word in enumerate(words):
                        if word == 'line' and i + 1 < len(words):
                            line_num = int(words[i + 1].rstrip(','))
                            return line_num
                except (ValueError, IndexError):
                    continue

    except Exception:
        # If parsing fails completely, just return line 1
        pass

    # Default to line 1 if we can't determine the actual error line
    return 1


# A traceback frame header: `  File "somewhere.py", line 12, in f`.
_TRACEBACK_FRAME_RE = re.compile(r'^(?P<indent>\s*)File "(?P<file>.*)", (?P<where>line \d+.*)$')

# Everything of ours the user's stack can pass through: the runner, the stream
# shims, the visualizers beside them.
_RUNNER_DIR = os.path.dirname(os.path.abspath(__file__))


def user_facing_traceback(tb_str: str) -> str:
    """Strip our scaffolding out of a traceback before the user reads it.

    A traceback from a run starts with the frames that got us into the user's
    code -- `exec(code_object, globals_dict)` inside this file -- and names
    every frame of theirs `File "<string>"`, because the body is exec'd rather
    than imported. None of that is a place they can go look, and the runner's
    own path is long enough to bury the part that matters. So: drop the frames
    that live in our directory, along with the source and caret lines that hang
    off them, and reduce `File "<string>", line 9, in f` to `line 9, in f`.

    Frames in files the user actually has (a module they imported) are left
    exactly as Python wrote them. A stack with nothing of theirs in it is left
    alone too -- that is a bug in our code, and it should be reported in full
    rather than as a traceback with no frames.
    """
    lines = tb_str.splitlines(keepends=True)
    kept: List[str] = []
    frames_kept = 0
    frames_seen = 0
    i = 0
    while i < len(lines):
        frame = _TRACEBACK_FRAME_RE.match(lines[i].rstrip('\n'))
        if frame is None:
            kept.append(lines[i])
            i += 1
            continue
        frames_seen += 1
        indent = frame.group('indent')
        # The source line, the carets under it and any note Python added are
        # indented past the header, and belong to the frame it opened.
        end = i + 1
        while end < len(lines) and lines[end].strip() and _leading_spaces(lines[end]) > len(indent):
            end += 1
        path = frame.group('file')
        if not _is_ours(path):
            frames_kept += 1
            if path == '<string>':
                # Same frame, minus a filename that names our exec rather than
                # anything the user wrote.
                kept.append(f"{indent}{frame.group('where')}\n")
                kept.extend(lines[i + 1:end])
            else:
                kept.extend(lines[i:end])
        i = end
    if frames_seen and not frames_kept:
        return tb_str
    return ''.join(kept)


def _is_ours(path: str) -> bool:
    """Whether a traceback frame's file is Sculpt-n-Code's rather than the
    user's -- this runner, the stream shims, the visualizers beside them."""
    return os.path.abspath(path).startswith(_RUNNER_DIR + os.sep) if os.sep in path else False


def _leading_spaces(line: str) -> int:
    return len(line) - len(line.lstrip())


# Every `from __future__ import ...` flag, so the body can be compiled with
# whichever ones the user declared. A future statement applies to one
# compilation unit, and the split puts it in a different unit than the code it
# is meant to govern.
_ALL_FUTURE_FLAGS = 0
for _feature_name in __future__.all_feature_names:
    _ALL_FUTURE_FLAGS |= getattr(__future__, _feature_name).compiler_flag


def _leading_import_stmts(tree: ast.Module) -> Tuple[List[ast.stmt], List[ast.stmt]]:
    """
    Partition top-level statements into the leading imports and the rest.

    Collects contiguous Import/ImportFrom statements from the top of the module,
    plus the module docstring if there is one. A bare string *after* imports is
    executable code and must remain in the body so reruns still emit a
    visualization item for that line.
    """
    split_idx = 0
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            split_idx += 1
        elif (
            split_idx == 0
            and isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            # Only the very first top-level string literal is a module docstring.
            split_idx += 1
        else:
            break

    return tree.body[:split_idx], tree.body[split_idx:]


def imports_match(code_a: str, code_b: str) -> bool:
    """
    Whether two programs' leading imports are the same ones.

    A checkpoint 2 worker has already executed one program's imports into its
    globals. It can serve a different program only if that program's imports are
    identical -- otherwise the globals are missing names the body needs, or hold
    stale ones it doesn't.

    Comparison is on the unparsed AST, so reformatting, comments, and blank
    lines between the imports don't read as a change: only what would actually
    be executed counts. Code that doesn't parse never matches -- the caller
    should go report the syntax error rather than reuse anything.
    """
    try:
        return _leading_import_source(code_a) == _leading_import_source(code_b)
    except SyntaxError:
        return False


def _leading_import_source(source_code: str) -> str:
    """The canonical source of a program's leading imports, for comparison."""
    import_stmts, _ = _leading_import_stmts(ast.parse(source_code))
    return ast.unparse(ast.Module(body=import_stmts, type_ignores=[]))


def split_leading_imports(source_code: str):
    """
    Split source code into leading import statements and the remaining body.

    Parses the source into an AST, collects contiguous Import/ImportFrom
    statements (and module docstrings) from the top of the file, and returns
    two compiled code objects: one for the imports and one for the body.

    The imports code object is NOT transformed (no logging injected) so it
    can be safely exec'd in the parent process for checkpoint 2 caching.
    The body code object IS transformed with logging statements.

    Returns:
        (import_code_object, body_code_object) — either may be None on error.
        import_code_object: compiled imports (no transformation/logging).
        body_code_object: compiled transformed body (with logging).
    """
    tree = ast.parse(source_code)
    _annotate_for_scopes(tree.body)
    import_stmts, body_stmts = _leading_import_stmts(tree)

    # Compile raw imports (no transformation — no logging side effects)
    import_module = ast.Module(body=import_stmts, type_ignores=[])
    ast.fix_missing_locations(import_module)
    import_code = compile(import_module, filename='<string>', mode='exec')

    # Transform and compile body with logging
    transformer = CodeTransformer(source_code)
    new_body = []
    for stmt in body_stmts:
        transformed = transformer.visit(stmt)
        if isinstance(transformed, list):
            new_body.extend(transformed)
        else:
            new_body.append(transformed)

    body_module = ast.Module(body=new_body, type_ignores=[])
    for node in ast.walk(body_module):
        if hasattr(node, 'lineno') and not hasattr(node, 'col_offset'):
            setattr(node, 'col_offset', 0)
        if hasattr(node, 'end_lineno') and not hasattr(node, 'end_col_offset'):
            setattr(node, 'end_col_offset', 0)
    ast.fix_missing_locations(body_module)
    # Carry over the future statements from the import half. `dont_inherit`
    # keeps this runner's own compilation context out of the user's code, so the
    # flags are exactly the ones they asked for.
    future_flags = import_code.co_flags & _ALL_FUTURE_FLAGS
    body_code = compile(body_module, filename='<string>', mode='exec', flags=future_flags, dont_inherit=True)

    return import_code, body_code


# How many times a recovery attempt gets to blank the line Python complains
# about next and try again. Each try is a full transform and compile.
_SYNTAX_RECOVERY_STEPS = 6
# A line that only closes what an earlier line opened: `)`, `]),`, `}:`.
_CLOSER_LINE_RE = re.compile(r'^[\)\]\},]+:?$')
# A clause that continues the block a header opened.
_CLAUSE_LINE_RE = re.compile(r'^(?:else|elif|except|finally)\b')
_EXPECTED_BLOCK_RE = re.compile(r"^expected an indented block after .* on line (\d+)$")
_HANDLER_CLAUSE_RE = re.compile(r'^(except|finally)\b')


def _indent_of(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def compile_program(source_code: str) -> Tuple[Any, Any, str]:
    """`split_leading_imports`, recovering from a syntax error when it can.

    A file being typed into spends much of its time not parsing, and nothing
    the user has already written should stop showing values for that. So when
    the program doesn't compile, the line Python points at is replaced by one
    that raises a SyntaxError carrying Python's message, and the result is
    compiled instead: everything above still runs, the broken line comes out
    as a red item, and everything below never runs -- as it wouldn't have.

    Returns the two code objects and the source they were compiled from,
    which is the program as written when it parsed. Raises the original
    SyntaxError when no single-line swap makes the program compile -- two
    separately broken statements, for instance -- for the caller to report.
    """
    try:
        import_code, body_code = split_leading_imports(source_code)
        return import_code, body_code, source_code
    except SyntaxError as e:
        error = e

    lines = source_code.split('\n')
    message = error.msg or 'invalid syntax'
    recovered = _recover_syntax_error(lines, error.lineno, message)
    if recovered is None:
        raise error
    patched_source, import_code, body_code = recovered
    return import_code, body_code, patched_source


def _recover_syntax_error(lines: List[str], lineno: Optional[int], message: str) -> Optional[Tuple[str, Any, Any]]:
    """Compile `lines` with line `lineno` swapped for `raise SyntaxError(message)`.

    Lines are replaced, never removed, so line numbers still mean what they do
    in the editor. The raise is tried at the line's own indent, at the
    surrounding indent (an unexpected indent) and one level deeper (a header
    with no body yet). When Python names the header that has no body, the raise
    goes one level under *it*, and on a blank line between the two if there is
    one, so the code Python tripped over is left to run.

    When the swap leaves lines dangling -- the body or clauses under a broken
    block header, the rest of a call whose opening line is gone -- those are
    blanked too, a few rounds of asking Python what it complains about next.
    A line that would have run on its own is never blanked; that is a second
    broken statement, and the attempt gives up. A broken line inside a bracket
    opened on an earlier line can't be swapped for a statement at all, so the
    raise goes on the line that opened the bracket, naming the line it came
    from, and the rest of that statement is swept up as dangling.

    Returns (source, import_code, body_code), or None when nothing works.
    """
    if lineno is None or not 1 <= lineno <= len(lines):
        return None
    opener = _unclosed_opener_above(lines, lineno)
    if opener is not None:
        return _recover_syntax_error(lines, opener, f'{message} (line {lineno})')
    own_indent = _indent_of(lines[lineno - 1])
    surrounding_indent = next((_indent_of(l) for l in reversed(lines[:lineno - 1]) if l.strip()), '')

    raise_stmt = f'raise SyntaxError({message!r})'
    # (1-based line to put the raise on, its indent, the statement to put there)
    attempts: List[Tuple[int, str, str]] = []
    expected_block = _EXPECTED_BLOCK_RE.match(message)
    if expected_block:
        header = int(expected_block.group(1))
        body_indent = _indent_of(lines[header - 1]) + '    '
        blank = next((n for n in range(header + 1, lineno) if not lines[n - 1].strip()), None)
        if blank is not None:
            attempts.append((blank, body_indent, raise_stmt))
        attempts.append((lineno, body_indent, raise_stmt))
    clause = _HANDLER_CLAUSE_RE.match(lines[lineno - 1].strip())
    if clause:
        # A `try` needs a handler right after its body, so a bare raise can't
        # stand in for a broken one: keep the clause, make it raise.
        handler = 'except BaseException' if clause.group(1) == 'except' else 'finally'
        attempts.append((lineno, own_indent, f'{handler}: {raise_stmt}'))
    attempts += [(lineno, indent, raise_stmt) for indent in dict.fromkeys([own_indent, surrounding_indent, own_indent + '    '])]

    for raise_line, indent, stmt in attempts:
        patched = list(lines)
        patched[raise_line - 1] = indent + stmt
        blanked_through = raise_line
        for _ in range(_SYNTAX_RECOVERY_STEPS):
            try:
                import_code, body_code = split_leading_imports('\n'.join(patched))
                return '\n'.join(patched), import_code, body_code
            except SyntaxError as again:
                complained = again.lineno
                if complained is None or complained > len(lines):
                    break
                if complained <= blanked_through or not _dangles(patched[complained - 1], indent):
                    break
                # Blank through the line complained about, and on past it while
                # the lines sit deeper than the replaced statement: its body,
                # or the continuation of what it opened.
                end = complained
                while end < len(lines) and (not patched[end].strip() or len(_indent_of(patched[end])) > len(indent)):
                    end += 1
                for i in range(blanked_through, end):
                    patched[i] = ''
                blanked_through = end
    return None


def _unclosed_opener_above(lines: List[str], lineno: int) -> Optional[int]:
    """The line of a bracket opened above line `lineno` and still open there,
    which is to say line `lineno` is inside it. None when the lines above
    stand on their own."""
    try:
        ast.parse('\n'.join(lines[:lineno - 1]))
    except SyntaxError as e:
        if e.msg and e.msg.endswith('was never closed') and e.lineno is not None and e.lineno < lineno:
            return e.lineno
    return None


def _dangles(line: str, statement_indent: str) -> bool:
    """Whether `line` could only be part of the statement at `statement_indent`
    that was replaced: deeper than it, a closer for a bracket it opened, or a
    clause of the block it headed."""
    stripped = line.strip()
    if len(_indent_of(line)) > len(statement_indent):
        return True
    if _CLOSER_LINE_RE.match(stripped):
        return True
    return _indent_of(line) == statement_indent and bool(_CLAUSE_LINE_RE.match(stripped))


def transform_code_to_ast(source_code: str) -> ast.Module:
    """
    Transform the source code by injecting logging statements, returning an AST.

    This function coordinates the AST transformation process while preserving
    original line numbers. Unlike the previous approach that converted the AST
    back to a string, this returns the transformed AST directly, which allows
    us to compile it to a code object that preserves line number information.

    The transformation process:
    1. Parse the source code into an Abstract Syntax Tree (AST)
    2. Use CodeTransformer to walk the AST and inject logging statements
    3. Return the transformed AST with preserved line numbers

    Args:
        source_code: The original Python code as a string

    Returns:
        The transformed AST with logging statements injected, can raise an error
    """
    # Parse the source code into an AST
    # This converts the string code into a tree structure we can manipulate
    tree = ast.parse(source_code)

    # Transform the AST using our custom transformer
    # This is where the magic happens - assignments, conditionals, and loops
    # get transformed to include logging calls
    _annotate_for_scopes(tree.body)
    transformer = CodeTransformer(source_code)

    # Transform each statement in the module
    # Some transformations return single nodes, others return lists of nodes
    new_body = []
    for stmt in tree.body:
        transformed = transformer.visit(stmt)
        if isinstance(transformed, list):
            # If transformation returned multiple statements (e.g., assignment transformation)
            new_body.extend(transformed)
        else:
            # If transformation returned a single statement
            new_body.append(transformed)

    # Create new module with transformed statements
    # This rebuilds the AST with our modifications
    new_tree = ast.Module(body=new_body, type_ignores=[])

    # This ensures that error tracebacks point to the correct lines
    # We need to be more careful about line number assignment
    for node in ast.walk(new_tree):
        if hasattr(node, 'lineno') and not hasattr(node, 'col_offset'):
            setattr(node, 'col_offset', 0)
        if hasattr(node, 'end_lineno') and not hasattr(node, 'end_col_offset'):
            setattr(node, 'end_col_offset', 0)

    ast.fix_missing_locations(new_tree)

    return new_tree


# Fixed so that reruns of unchanged code produce unchanged values. Sculpt-n-Code
# reruns the whole file on a 100ms debounce and again on every UI event, each in
# a brand-new worker process, so an unseeded `random.random()` would give the
# user a different number on every keystroke — and would reshuffle a
# visualization mid-drag, since interactions rerun the file too.
SEED = 1234567


def reseed(seed: int = SEED) -> None:
    """Put every generator the user's program might draw from at a known state.

    Called after the user's imports and before their body, so that both the
    checkpoint 1 and checkpoint 2 paths enter the body identically, and so that
    a generator belonging to a module the user imports (numpy's) exists by the
    time we reach for it. An explicit `random.seed(...)` in the user's own code
    runs later still and overrides this, as it should.

    Nothing here is a promise of unpredictability: `os.urandom`, `secrets`,
    `uuid.uuid4` and `random.SystemRandom` don't route through these generators
    and are deliberately left alone.

    These generators are the user's. A visualizer that wants randomness (row
    sampling does) must make its own `random.Random(...)` rather than call
    `random.sample` and friends: visualizers run in between the user's
    statements, so a draw from the module generator lands in the middle of
    their stream and shifts every value after it -- by an amount that depends
    on what is on screen. See table_visualizer._sample_indices.
    """
    random.seed(seed)

    numpy = sys.modules.get('numpy')
    if numpy is not None:
        try:
            numpy.random.seed(seed)
        except Exception:
            # Something on the user's path is named numpy but isn't; their
            # program shouldn't fail over our seeding it.
            pass


def run_with_visualization(code: str) -> Dict[str, Any]:
    """
    Run the given code with visualization logging using source-to-source translation.

    This is the main entry point that orchestrates the entire process:
    1. Reset global state for a fresh run
    2. Transform the user's code to inject logging, these are streamed to stdout as NDJSON
    3. Execute the transformed code in a controlled environment
    4. Return a JSON-serializable dictionary containing stdout, stderr, and exitCode

    Args:
        code: The user's Python code as a string

    Returns:
        A dict: {
            "stdout": str,
            "stderr": str,
            "exitCode": int
        }
    """
    # Handle empty program
    if code.strip() == "":
        return {
            "stdout": "",
            "stderr": "",
            "exitCode": 0,
            "syntaxError": False
        }

    global _source_code
    _reset_run_state()
    _source_code = code      # Store source code for visualizers to access

    # Transform and compile. Split like the pool worker paths do, so this path
    # seeds at the same point they do and produces the same values.
    try:
        import_code, code_object, compiled_source = compile_program(code)
    except SyntaxError as e:
        return {
            "stdout": "",
            "stderr": str(e),
            "exitCode": 1,
            "syntaxError": True
        }

    # Optional: write transformed code for debugging (enable by setting SNC_WRITE_TRANSFORMED=1)
    if False or os.environ.get('SNC_WRITE_TRANSFORMED'):
        with open('transformed.py', 'w') as f:
            try:
                transformed_code = ast.unparse(transform_code_to_ast(compiled_source))
                print(transformed_code, file=f)
            except Exception as unparse_error:
                print(f"Warning: Could not unparse transformed AST: {unparse_error}", file=f)

    globals_dict = runtime_globals()

    sys.argv = []  # Prevent infinite recursion when we run this on itself

    return execute_code(code_object, globals_dict, import_code=import_code)


# ============================================================================
# PRELOAD MODE FUNCTIONS
# ============================================================================


def execute_code(
    code_object: Any,
    globals_dict: Dict[str, Any],
    import_code: Any = None,
    stdin_text: str = '',
    stdin_eof: bool = True,
    replay_output: Optional[List[Tuple[str, str, int]]] = None,
) -> Dict[str, Any]:
    """Execute compiled code and return the run's result.

    `import_code` is the user's leading imports, when they haven't been run
    already (the checkpoint 1 path). They execute inside the same try as the
    body so that a failing import stays an inline error item on its own line,
    and they execute before `reseed` so that generators owned by the modules
    they pull in are seeded too.

    `stdin_text` is the console document the editor recorded for this file, and
    `stdin_eof` says whether the stream ends there. `replay_output` is output
    captured before this call (the checkpoint 2 import phase), emitted first so
    both checkpoint paths produce the same transcript.

    stdout/stderr are streamed as they're written rather than returned, so the
    `stdout`/`stderr` keys here stay empty; they remain in the result only
    because the syntax-error path still fills `stderr` in.
    """
    exit_code = 0
    awaiting: Optional[std_streams.NeedsInput] = None

    for chunk in (replay_output or []):
        emit_output(*chunk)

    # The transformed code calls into these; a caller that built its own
    # globals (the tests do) still gets them.
    for name, hook in _runtime_hooks().items():
        globals_dict.setdefault(name, hook)

    streams = std_streams.StdStreams(stdin_text, stdin_eof, emit_output)
    with streams.installed():
        emit_meta('exec-start')
        try:
            if import_code is not None:
                exec(import_code, globals_dict)
            reseed()
            exec(code_object, globals_dict)
        except std_streams.NeedsInput as e:
            # Not an error: the program is asking the user for input we don't
            # have yet. It gets no red item and no traceback — the editor shows
            # the prompt and waits. The statements after the read simply don't
            # run, exactly as they wouldn't have in a terminal.
            awaiting = e
        except Exception as e:
            tb_str = traceback.format_exc()
            error_line = extract_error_line_from_traceback(tb_str)
            # Wrapped, not a message string: error_visualizer claims the
            # wrapper and renders red, where a string would have gone to the
            # string visualizer and read as a value the program produced. The
            # wrapper is also what keeps this red while an exception the
            # program caught stays an ordinary value.
            log_value(error_line, UncaughtError(e), path=getattr(e, '_snc_path', None))
            print(user_facing_traceback(tb_str), file=sys.stderr)
            exit_code = 1

    result: Dict[str, Any] = {
        "stdout": "",
        "stderr": "",
        "exitCode": exit_code,
        "syntaxError": False,
        "stdinConsumed": streams.consumed,
    }
    if awaiting is not None:
        result["awaitingInput"] = True
        result["awaitingKind"] = awaiting.kind
    return result


def _execute_run(code_object: Any, models_and_events_json: str, run_id: str, focused_line: Optional[int] = None, globals_dict: Optional[Dict[str, Any]] = None, import_code: Any = None, stdin_text: str = '', stdin_eof: bool = False, replay_output: Optional[List[Tuple[str, str, int]]] = None, loop_selections: Optional[Dict[str, int]] = None, live_only: bool = False, checkpoint3_target: Optional[Tuple[int, int]] = None) -> None:
    """Execute a run with the given code object and models/events.

    If globals_dict is provided (e.g. pre-populated with imports for checkpoint 2),
    it is used directly. Otherwise a fresh globals dict is created.

    `import_code` is passed through to `execute_code` on the checkpoint 1 path,
    where the imports haven't been run yet.

    `stdin_eof` defaults to False here because a pool run with no console
    document yet should *starve* on a read rather than see EOF — starving is
    what opens the console and lets the user type.

    `loop_selections` is `{loop_line: iteration}` from the editor's sliders;
    see `_loop_selections`.

    `live_only` is the editor's clickacode.liveOnlyVisualizers setting: visualizers
    render without any affordance that would change the file, and no command
    that would change it is sent. See visualizer_utils.set_live_only.

    `checkpoint3_target` makes this a warm: run with `run_id` empty, holding
    everything, and stop at that widget's log site to wait for a run. See
    `_pause_at_checkpoint3`.
    """
    global models_and_events, _current_run_id, _focused_line, _checkpoint3_target, _held

    _reset_run_state(loop_selections)
    # After the reset, not before: `_reset_run_state` is the first thing that
    # happens here, so a caller that set these itself would find them wiped.
    _checkpoint3_target = checkpoint3_target
    if checkpoint3_target is None:
        _held = None
    elif _held is None:
        # Usually the warm is already holding -- it starts before reloading the
        # visualizers, so a broken one is reported to the run that arrives
        # rather than to nobody.
        _held = []
    _current_run_id = run_id
    _focused_line = focused_line
    set_live_only(live_only)

    models_and_events = _parse_models_and_events(models_and_events_json)

    if globals_dict is None:
        globals_dict = runtime_globals()
    sys.argv = []

    result = execute_code(code_object, globals_dict, import_code=import_code,
                          stdin_text=stdin_text, stdin_eof=stdin_eof, replay_output=replay_output)
    # `_current_run_id`, not `run_id`: a warm is handed an empty one and adopts
    # the arriving run's at the pause. An `end` with no run id is dropped by the
    # editor, and the worker would die unaccounted for.
    _emit({"type": "end", "result": result})


def install_url_cache() -> Callable[[], None]:
    """Serve the user program's network reads from disk across reruns.

    Must run before the user's imports so `from urllib.request import urlopen`
    binds the caching wrapper too. Returns a function that undoes the patch.
    """
    try:
        return url_cache.install(
            lambda: url_cache.cache_dir_for(_file_path, os.getcwd()),
        )
    except Exception as e:
        emit_meta(f'url-cache-install-failed-{type(e).__name__}')
        return lambda: None


# ---- The protocol channel on stdin ----
#
# One reader owns this fd and its buffer. Nothing may use `sys.stdin.readline()`
# alongside it: that is a TextIOWrapper over a BufferedReader, which reads ahead
# by whole chunks, and bytes sitting in its buffer are invisible to the raw
# reads here -- a message arriving hard behind another would simply vanish.
#
# `sys.stdin` is the user program's stand-in stream (see std_streams); it is
# unrelated to this fd, so draining here is safe while user code runs.
_stdin_fd = 0
_stdin_buf = b''
# Draining is only safe once the fd is non-blocking, which only the pool worker
# does. Direct mode reads its program off stdin and never drains.
_stdin_nonblocking = False


def _buffered_line() -> Optional[str]:
    """A complete line already in the buffer, or None. Consumes it."""
    global _stdin_buf
    idx = _stdin_buf.find(b'\n')
    if idx == -1:
        return None
    line, _stdin_buf = _stdin_buf[:idx], _stdin_buf[idx + 1:]
    return line.decode('utf-8', 'replace')


def read_stdin_line() -> Optional[str]:
    """Wait for the next protocol line. None at end of stream."""
    global _stdin_buf
    while True:
        line = _buffered_line()
        if line is not None:
            return line
        try:
            chunk = os.read(_stdin_fd, 65536)
        except OSError:
            return None
        if not chunk:
            return None
        _stdin_buf += chunk


def unblock_stdin() -> None:
    """Switch the protocol fd to non-blocking, for `drain_stdin_lines`.

    Only once the handshake has been read -- `read_stdin_line` needs to block.
    Wants python 3.12+ on Windows, where pipes gained non-blocking support.
    """
    global _stdin_nonblocking
    try:
        os.set_blocking(_stdin_fd, False)
        _stdin_nonblocking = True
    except OSError:
        pass


def drain_stdin_lines() -> List[str]:
    """Every complete protocol line that has arrived, without waiting.

    A trailing partial line stays buffered for the next drain, so a message
    split across reads is never torn in half. Empty until `unblock_stdin`:
    reading a blocking fd here would stall the user's program.
    """
    global _stdin_buf
    if not _stdin_nonblocking:
        return []
    while True:
        try:
            chunk = os.read(_stdin_fd, 65536)
        except (BlockingIOError, OSError):
            break
        if not chunk:
            break
        _stdin_buf += chunk

    lines: List[str] = []
    while True:
        line = _buffered_line()
        if line is None:
            return lines
        lines.append(line)


def merge_queued_events() -> None:
    """Fold events that arrived since dispatch into `models_and_events`.

    The editor keeps sending `{"type": "events", "events": [...]}` while a run
    is in flight, so that a run reaching a visualizer can answer everything the
    user has done up to that instant. An event for a widget that isn't in the
    snapshot gets an entry with no model, so it won't replay onto a rebuilt
    model -- it just goes unhandled and the editor keeps it queued.
    """
    for text in drain_stdin_lines():
        try:
            msg = json.loads(text)
        except ValueError:
            continue
        if not isinstance(msg, dict) or msg.get('type') != 'events':
            continue
        for ev in msg.get('events') or []:
            entry = next((m_e for m_e in models_and_events
                          if m_e.get('line') == ev.get('line')
                          and m_e.get('visIndex') == ev.get('visIndex')), None)
            if entry is None:
                entry = {'line': ev.get('line'), 'visIndex': ev.get('visIndex')}
                models_and_events.append(entry)
            entry.setdefault('events', []).append(ev)


def _warm_to_checkpoint3(cmd: Dict[str, Any], code: str, body_code: Any,
                         import_globals: Dict[str, Any],
                         import_output: List[Tuple[str, str, int]]) -> None:
    """Run the program up to one widget's log site and stop there.

    Everything the prefix writes is held (see `_emit`), and the run that arrives
    at the pause resumes from it and runs on to the end of the program.

    The target may never log at all -- an untaken branch, an exception above it,
    a read that starved. Then the widget does not render under this code, loop
    selection and stdin, all of which the pool's key pins, so the user cannot be
    interacting with it: a resumed worker would be a finished program applying
    their gesture to nothing, and swallowing it. Nothing was ever written, so the
    worker discards the hold and exits owing no one an item.

    `code` is the program this worker warmed its imports on, and is what runs:
    the key pins it, so there is no edited-code case to handle. That is also why
    this doesn't reuse the checkpoint 2 run path -- one of its arms reports a
    SyntaxError by writing an `end` with an empty run id, which the editor drops,
    leaving the worker to die unaccounted for.
    """
    global _source_code, _file_path, _held

    target = cmd.get('checkpoint3') or {}
    target_line, target_site = target.get('line'), target.get('visIndex')
    if not isinstance(target_line, int) or not isinstance(target_site, int):
        # Nothing to warm towards. Better to exit than to execute the whole
        # program speculatively and stop nowhere.
        sys.exit(1)

    _source_code = code
    # Not optional: `install_url_cache` reads `_file_path` at fetch time, so a
    # warm that never learned it would cache the program's network reads in a
    # directory no real run looks in.
    _file_path = cmd.get('file_path') or ''
    # Hold from here rather than from inside `_execute_run`: reloading can
    # report a visualizer that no longer imports, and that warning belongs to
    # the run that arrives -- one with no run id goes to the main process
    # console, where nobody sees it.
    _held = []
    _reload_stale_visualizers()

    emit_meta('checkpoint3-warm-start')

    # NO `unblock_stdin()` here, unlike the run paths below. `read_stdin_line()`
    # at the pause needs a blocking fd: on a non-blocking one it raises
    # BlockingIOError, which it cannot tell from a killed worker, so every warm
    # would exit the instant it paused. The pause unblocks the fd itself once it
    # has its run.
    globals_dict = dict(import_globals)
    globals_dict.update(_runtime_hooks())

    _execute_run(body_code, cmd.get('models_and_events', ''), '',
                 focused_line=cmd.get('focused_line'), globals_dict=globals_dict,
                 stdin_text=cmd.get('stdin', ''), stdin_eof=bool(cmd.get('stdin_eof', False)),
                 replay_output=import_output, loop_selections=cmd.get('loop_selections'),
                 live_only=bool(cmd.get('live_only', False)),
                 checkpoint3_target=(target_line, target_site))

    if _held is not None:
        # Still holding, so the pause never happened. Drop it all.
        emit_meta('checkpoint3-target-never-reached')
    sys.exit(0)


def run_pool_worker_mode(working_directory: str) -> None:
    """
    Run as a pool worker process (cross-platform, no os.fork).

    Each worker handles exactly one run then exits. The lifecycle:

    1. Start up, chdir, load visualizers.
    2. Emit checkpoint_ready(1) and wait for a message on stdin.
    3a. If the message is {"type": "run", ...}: transform, compile, execute, emit
        results, and exit.  (Checkpoint 1 path — used when code has changed.)
    3b. If the message is {"type": "init_imports", "code": "..."}: split imports
        from body, execute imports, cache globals, emit checkpoint_ready(2), then
        wait for a {"type": "run", ...} message.  Execute that run's body with the
        pre-loaded import globals, emit results, and exit.  (Checkpoint 2 path —
        used when the imports are already loaded.)
    3c. If the message waited for in 3b is {"type": "init_run", ...} instead:
        run the body up to one widget's log site and pause there holding
        everything, then serve the run that arrives at the pause.  (Checkpoint 3
        path — see `_warm_to_checkpoint3`.)

    The run that reaches a checkpoint 2 worker need not be the code it warmed on:
    the user keeps typing. The warmed globals are reused whenever the edit left
    the leading imports alone (`imports_match`), which is nearly every keystroke,
    and the edited body is compiled here. An edit that does reach the imports
    falls back to the checkpoint 1 behaviour in place, so a worker can always
    serve the run it is handed.
    """
    global models_and_events, _source_code, _file_path, _current_run_id

    emit_meta('pool-worker-start')

    try:
        os.chdir(working_directory)
    except OSError as e:
        _stream_out.write(json.dumps({"type": "error", "error": f"Cannot chdir: {e}"}) + "\n")
        _stream_out.flush()
        sys.exit(1)

    emit_meta('chdir-done')

    _visualizers()
    emit_meta('visualizers-loaded')

    install_url_cache()
    emit_meta('url-cache-installed')

    emit_checkpoint_ready(1)

    # ---- Wait for first message ----
    line = read_stdin_line()
    if line is None:
        sys.exit(0)

    try:
        cmd = json.loads(line.strip())
    except json.JSONDecodeError:
        sys.exit(1)

    if cmd.get('type') == 'init_imports':
        # Advance to checkpoint 2: pre-execute imports, then wait for run.
        code = cmd.get('code', '')
        emit_meta('init-imports-start')

        # Held rather than emitted: there is no run yet to attribute it to. It
        # goes out ahead of the body's output on the run below, so that a file
        # whose imports print looks the same whichever checkpoint served it.
        import_output: List[Tuple[str, str, int]] = []

        try:
            # `compiled_code` is `code` unless recovering from a syntax error
            # rewrote a line; it is what the run's imports are compared with.
            import_code, body_code, compiled_code = compile_program(code)

            import_globals: Dict[str, Any] = runtime_globals()
            # No console document exists at import time, so an import that reads
            # stdin sees EOF — what it would get from any non-interactive run.
            # (Checkpoint 1 would starve it instead; imports that read stdin are
            # pathological enough not to be worth reconciling.)
            import_streams = std_streams.StdStreams(
                '', True, lambda *chunk: import_output.append(chunk))
            with import_streams.installed():
                exec(import_code, import_globals)
        except Exception as e:
            _stream_out.write(json.dumps({"type": "error", "error": f"Import error: {e}"}) + "\n")
            _stream_out.flush()
            sys.exit(1)

        emit_meta('init-imports-done')
        emit_checkpoint_ready(2)

        # ---- Wait for run message ----
        line = read_stdin_line()
        if line is None:
            sys.exit(0)

        try:
            cmd = json.loads(line.strip())
        except json.JSONDecodeError:
            sys.exit(1)

        if cmd.get('type') == 'init_run':
            # Advance to checkpoint 3 instead: run the program up to one
            # widget and stop there holding everything. Either a run arrives
            # at the pause and is served from inside `_execute_run`, or the
            # target never logs and this exits.
            _warm_to_checkpoint3(cmd, code, body_code, import_globals, import_output)

        if cmd.get('type') != 'run':
            sys.exit(1)

        run_id = cmd.get('run_id', '')
        m_and_e_json = cmd.get('models_and_events', '')
        focused_line = cmd.get('focused_line')
        # The editor keeps typing while a worker warms, so the code that arrives
        # to be run is not always the code we warmed on.
        run_code = cmd.get('code') or code
        _source_code = run_code
        _file_path = cmd.get('file_path') or ''
        _current_run_id = run_id
        _reload_stale_visualizers()

        emit_meta(f'checkpoint2-run-{run_id}')

        # The handshake is done; from here the fd carries events for a run
        # already under way, drained when a visualizer is reached.
        unblock_stdin()

        globals_dict: Optional[Dict[str, Any]] = None
        run_import_code: Any = None
        replay_output: Optional[List[Tuple[str, str, int]]] = None

        if run_code == code:
            body_to_run = body_code
        else:
            try:
                edited_import_code, body_to_run, compiled_run_code = compile_program(run_code)
            except SyntaxError as e:
                result = {"stdout": "", "stderr": str(e), "exitCode": 1, "syntaxError": True}
                _stream_out.write(json.dumps({"type": "end", "result": result, "run_id": run_id}) + "\n")
                _stream_out.flush()
                sys.exit(0)
            if not imports_match(compiled_run_code, compiled_code):
                # The edit reached the imports, so the warmed globals are the
                # wrong ones. Run as checkpoint 1 would: fresh globals, and let
                # `execute_code` run these imports so their output is this run's.
                # The warmed import output stays held — it isn't this program's.
                emit_meta('checkpoint2-imports-stale')
                run_import_code = edited_import_code

        if run_import_code is None:
            # Reusing the warmed imports: the body still needs the names they
            # bound, and their output still belongs at the top of the transcript.
            globals_dict = dict(import_globals)
            globals_dict.update(_runtime_hooks())
            replay_output = import_output

        _execute_run(body_to_run, m_and_e_json, run_id, focused_line=focused_line, globals_dict=globals_dict,
                     import_code=run_import_code,
                     stdin_text=cmd.get('stdin', ''), stdin_eof=bool(cmd.get('stdin_eof', False)),
                     replay_output=replay_output, loop_selections=cmd.get('loop_selections'),
                     live_only=bool(cmd.get('live_only', False)))
        sys.exit(0)

    elif cmd.get('type') == 'run':
        # Checkpoint 1 path: full transform + compile + execute.
        code = cmd.get('code', '')
        run_id = cmd.get('run_id', '')
        m_and_e_json = cmd.get('models_and_events', '')
        focused_line = cmd.get('focused_line')
        _source_code = code
        _file_path = cmd.get('file_path') or ''
        _current_run_id = run_id
        _reload_stale_visualizers()

        emit_meta(f'checkpoint1-run-{run_id}')

        # The handshake is done; from here the fd carries events for a run
        # already under way, drained when a visualizer is reached.
        unblock_stdin()

        if not code.strip():
            result = {"stdout": "", "stderr": "", "exitCode": 0, "syntaxError": False}
            _stream_out.write(json.dumps({"type": "end", "result": result, "run_id": run_id}) + "\n")
            _stream_out.flush()
            sys.exit(0)

        emit_meta('transform-start')
        try:
            # Split the same way checkpoint 2 does, so the two paths compile the
            # user's code identically and `reseed` gets its seam between the
            # imports and the body. The imports are executed by `execute_code`.
            import_code, code_object, _ = compile_program(code)
        except SyntaxError as e:
            result = {"stdout": "", "stderr": str(e), "exitCode": 1, "syntaxError": True}
            _stream_out.write(json.dumps({"type": "end", "result": result, "run_id": run_id}) + "\n")
            _stream_out.flush()
            sys.exit(0)

        emit_meta('compile-done')  # split_leading_imports transforms and compiles in one step
        _execute_run(code_object, m_and_e_json, run_id, focused_line=focused_line, import_code=import_code,
                     stdin_text=cmd.get('stdin', ''), stdin_eof=bool(cmd.get('stdin_eof', False)),
                     loop_selections=cmd.get('loop_selections'),
                     live_only=bool(cmd.get('live_only', False)))
        sys.exit(0)

    else:
        sys.exit(1)


if __name__ == "__main__":
    """
    Main execution block - handles command line usage of the python_runner.

    Modes:
    1. Pool worker mode: python_runner.py --pool-worker <working_dir>
    2. Direct mode: python_runner.py <working_dir>
    """

    emit_meta('runner-started')

    if len(sys.argv) < 2:
        print("Error: Working directory required as argument", file=sys.stderr)
        sys.exit(1)

    if sys.argv[1] == '--pool-worker':
        if len(sys.argv) < 3:
            print("Error: --pool-worker requires working directory", file=sys.stderr)
            sys.exit(1)
        run_pool_worker_mode(sys.argv[2])
        sys.exit(0)

    _, working_directory, *_ = sys.argv

    try:
        os.chdir(working_directory)
    except OSError as e:
        print(f"Error: Cannot change to directory '{working_directory}': {e}", file=sys.stderr)
        sys.exit(1)

    emit_meta('chdir-done')
    install_url_cache()
    code = sys.stdin.read()
    emit_meta('code-received')

    result = run_with_visualization(code)
    try:
        _stream_out.write(json.dumps({"type": "end", "result": result}, ensure_ascii=False) + "\n")
        _stream_out.flush()
    except Exception:
        pass
