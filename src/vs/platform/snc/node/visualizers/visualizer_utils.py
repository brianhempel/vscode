"""Shared utilities for visualizer composition in Sculpt-n-Code."""

import ast
import keyword
import dataclasses
import functools
import html
import inspect
import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, FrozenSet, List, NamedTuple, Optional, Tuple


# =============================================================================
# VS Code theme colors (shared across all visualizers)
# =============================================================================

BLUE = "#569cd6"
STRING = "#ce9178"
VALUE = "#b5cea8"
TYPE = "#4ec9b0"
GRAY = "#808080"
GRAY_HALF_ALPHA = "rgba(128,128,128,0.5)"
ERROR_RED = "#f44747"
ADD_GREEN = "#89d185"
INPUT_BG = "#1e1e1e"
INPUT_BORDER = "#3c3c3c"
SUGGESTION_BG = "#252526"
SUGGESTION_HOVER = "#2a2d2e"
SELECTED_BG = "#094771"


# =============================================================================
# Shared SVG icons
# =============================================================================
#
# Each icon is loaded once at module import. The <svg> root gets the
# .search-icon CSS class so styling lives in CSS, and any inline style="..."
# attributes (Amadine's export format) are expanded to discrete fill="..." /
# stroke="..." attributes so CSS can override them.

ICONS: Dict[str, str] = {}

_STYLE_RE = re.compile(r'\bstyle="([^"]+)"', flags=re.M)
_ICON_NAMES = [
    "bin", "caps", "boolean-any", "boolean-all", "exists", "filter",
    "match-first", "regex-group", "split", "loop", "replace", "search",
    "search-str", "search-idx", "search-match", "pick-tool", "sort", "column-right", "plus"
]
for _icon in _ICON_NAMES:
    with open(os.path.join(os.path.dirname(__file__), f'icons/{_icon}.svg'), 'r') as _f:
        _svg_content = (_f.read()
                        .replace('<?xml version="1.0" encoding="utf-8"?>\n', '')
                        .replace('<svg ', '<svg class="search-icon" '))
        ICONS[_icon] = _STYLE_RE.sub(
            lambda m: ' '.join(f'{k}="{v}"'
                               for attr in m[1].rstrip(';').split(';')
                               for k, v in [attr.split(':', 2)]),
            _svg_content,
        )


# =============================================================================
# Shared HTML helpers
# =============================================================================

# A loop cell omitted by the runner's snapshot budget (not a Python literal).
FOR_TABLE_TOO_LARGE = '[value too large to record] '


def truncate_str(s, max_len):
    """Truncate a string, showing beginning + … + end if too long."""
    if len(s) <= max_len:
        return s
    half = max_len // 2
    if max_len >= 5:
        return s[:half] + '…' + s[-half + 1:]
    return s[:max(max_len - 1, 0)] + '…'


def truncate_repr(value, max_len=60):
    """A value's repr, cut down to somewhere it is only being NAMED.

    A menu row saying which value it acts on, a preview chip saying what an
    expression came to: places with one line's room, where a value long enough
    to need scrolling would push everything beside it off the screen.

    A repr that raises names nothing rather than taking the caller down with it
    -- the caller drawing a label has no better answer to give than the ellipsis
    a long value would have got.
    """
    try:
        return truncate_str(repr(value), max_len)
    except Exception:
        return '…'


def safe_repr(value):
    """HTML-escape repr(value), returning an error span on failure."""
    try:
        return html.escape(repr(value))
    except Exception:
        return f'<span style="color: {ERROR_RED};">[Error]</span>'


def span(text, color):
    """Wrap text in a colored <span>."""
    return f'<span style="color: {color};">{text}</span>'


def nerd_font_icon(glyph: str, size: int = 12) -> str:
    """Wrap a Pragmasevka nerd-font glyph so it renders in the icon font."""
    return f'<span style="font-family:Pragmasevka;font-size:{size}px">{glyph}</span>'


# The editor runs where this does, so the platform Python sees is the one the
# user's keyboard belongs to.
_IS_MAC = sys.platform == 'darwin'

_MODIFIER_LABELS = {
    'shift': ('\u21e7', 'Shift'),
    'alt': ('\u2325', 'Alt'),
    'ctrl': ('\u2303', 'Ctrl'),
    'cmd': ('\u2318', 'Ctrl'),
}


def modifier_key_label(modifier: str) -> str:
    """How the user's OS names a modifier key: `alt` is \u2325 on a Mac, `Alt`
    elsewhere. For tooltips and shortcut hints."""
    mac, other = _MODIFIER_LABELS[modifier]
    return mac if _IS_MAC else other


def render_tool_toolbar(tools, current: str, make_event, *, disabled=(), is_compact=False) -> str:
    """Render the upper-right tool toolbar shared by the visualizers.

    The string visualizer offers literal/fuzzy/index/pick; the list visualizer
    offers normal/pick. Only the tool list differs, so the markup lives here.

    Args:
      tools: sequence of (tool_id, icon_html, display_name[, tooltip]).
        icon_html is emitted verbatim -- callers escape their own labels,
        because some are plain text ('ab') and some are pre-rendered icon
        spans. The tooltip defaults to the display name.
      current: the active tool id, which gets the .active class.
      make_event: tool_id -> the repr'd event string for snc-mouse-down. Taken
        as a callback because each visualizer defines its own ToolSelect type,
        and the string is eval'd in that module's namespace.
      disabled: tool ids to render dimmed and click-inert (no handler at all).
    """
    btns = []
    for tool, icon_html, name, *rest in tools:
        tooltip = rest[0] if rest else name
        cls = 'tool-button'
        if tool == current:
            cls += ' active'
        is_disabled = tool in disabled
        if is_disabled:
            cls += ' dimmed'
        # Right-aligned tooltip: the toolbar sits in the upper-right corner,
        # where there is empty editor space to the right.
        attrs = (f'class="{cls}" data-tool="{tool}" '
                 f'data-tooltip="{html.escape(tooltip)}" data-tooltip-align="right"')
        if is_disabled:
            btns.append(f'<span {attrs}>{icon_html}</span>')
        else:
            event = html.escape(make_event(tool))
            btns.append(f'<span {attrs} snc-mouse-down="{event}">{icon_html}</span>')

    is_compact_class = ' tool-toolbar-compact-alt' if is_compact else ''
    return f'<div class="tool-toolbar{is_compact_class}">{"".join(btns)}</div>'


# How tall a pane opened by the expand toggle is allowed to get. The string
# visualizer sizes its pane in CSS (.visualizer-container.expanded
# .string-visualizer, in string-visualizer.css) and repeats the number there;
# the table works its height out here, so it reads it from Python.
EXPANDED_PANE_MAX_HEIGHT = 600
ENABLE_AUTO_EXPAND = True

def render_expand_toggle(expanded: bool, event: str, *, small: bool = False) -> str:
    """Render the full-width bar under a pane that is clipping its content.

    Offered by the string and list visualizers when the collapsed pane doesn't
    show everything. What opening one costs is each visualizer's own business
    (the string lifts a CSS max-height, the table recomputes its inline one);
    this draws the bar, points the chevron, and reports the click.

    The open/closed class sits on the bar rather than on the visualizer's
    container, so a container holding children -- a table's cells -- doesn't
    hand their panes a state that isn't theirs.

    Args:
      expanded: whether the pane is open, which picks the tooltip and turns
        the chevron over.
      event: the repr'd event string for snc-mouse-down. Taken as a string
        because each visualizer defines its own ExpandToggle type, and it is
        eval'd in that module's namespace.
      small: whether this is the non-focused preview, where the bar is the one
        control still offered. There it opts out of click-to-focus
        (snc-unfocused-clickable, see snc.ts) so a tall value can be peeked at
        without pinning focus to its line, and out of dragging, so a click the
        user slipped on isn't read as a drag of the cell around it.
    """
    preview_attrs = ' draggable="false" snc-unfocused-clickable' if small else ''
    return (
        f'<div class="expand-toggle{" expanded" if expanded else ""}"{preview_attrs}'
        f' snc-mouse-down="{html.escape(event)}"'
        f' data-tooltip="{"Collapse" if expanded else "Expand"}">'
        f'<span class="chevron">⌄</span></div>'
    )


# =============================================================================
# Per-line config: the `#%click` comment
# =============================================================================
#
# What a visualizer persists -- a table's columns, an object's fields -- is
# saved with the line of code that produced the value, in a trailing comment
# on that line:
#
#     people = [{'name': 'Alice'}, ...]  #%click [{"expr": "$['name']"}, {"expr": "$['age']"}]
#
# A loop's table is the one value saved elsewhere: it is logged on the loop's
# last line and saved on the loop's header, where the names the loop binds
# read their config under their column's slot (see for_loop_visualizer's
# "Saved view").
#
# The comment starts at the first `#%click` that opens the line or follows
# whitespace, and runs to the end of the line. Nothing is shared across lines:
# two lists of dicts on two lines each have their own comment (or none).
#
# The comment's JSON is a slot list; a slot is one column (for a list,
# evaluated per item) or one field (for an object, evaluated on the object),
# written as a bare expr string or {"expr": ..., "children": [slot, ...]}. A
# column is assumed homogeneous, so a slot's `children` is the one config of
# whatever visualizer its cells get. A cell's visualizer is handed those slots
# by its parent and never reads the line's comment itself -- which is what
# keeps a value nested inside a value of its own type from recursing.
#
# The visualizer that owns a level may keep more on a slot than its expr --
# the table's `width`, `cols` and `computes` (see table_visualizer's "COLUMN
# CONFIGURATION"), and a loop's table `hidden` and `folded` besides -- and
# every save of that level states all of them, so a key it stops stating is
# gone. `children` is the one key that outlives a
# save that doesn't mention it: it is the nested visualizer's, not the
# caller's, and the caller knows nothing about it.
#
# Visualizers never see the source. The runner parses the comment for a line,
# hands the slots to the root visualizer's init_model, and installs them here
# with `set_line_config`; a save (`save_slots_at_path`) rewrites this store,
# and afterwards `take_line_config` tells the runner whether anything changed
# -- if so, it asks the editor to rewrite the comment.

CONFIG_COMMENT_PREFIX = '#%click'

# The `#%click` must open the line or follow whitespace, and be followed by
# whitespace or the end of the line -- so `"#%click"` inside a string literal
# or a `#%clicker` comment is not one. Mirrors CONFIG_COMMENT_RE in snc.ts.
_CONFIG_COMMENT_RE = re.compile(
    r'(?:^|(?<=\s))' + re.escape(CONFIG_COMMENT_PREFIX) + r'(?=\s|$)')

_line_slots: 'list | None' = None
_line_slots_dirty: bool = False


def set_line_config(slots: 'list | None') -> None:
    """Install the slots the current line's comment holds (a deep copy, so
    saving never writes into the caller's list); None for no comment."""
    global _line_slots, _line_slots_dirty
    _line_slots = json.loads(json.dumps(slots)) if isinstance(slots, list) else None
    _line_slots_dirty = False


def take_line_config() -> 'tuple[list | None, bool]':
    """Hand back (slots, dirty) for the current line and reset to none."""
    global _line_slots, _line_slots_dirty
    result = (_line_slots, _line_slots_dirty)
    _line_slots = None
    _line_slots_dirty = False
    return result


def peek_line_config(path=None) -> 'list | None':
    """The slots saved at *path* in the current line's config, or None when
    nothing is saved there.

    Reading without emptying: take_line_config is the runner's, and resets the
    store for the next line. This is for a visualizer handing its own view
    state to a line it is writing (a NewCode config), so the answer is a copy
    the caller may hand away rather than a view into the store. *path*
    descends `children` the way save_slots_at_path does, so a nested
    visualizer asks with its _config_path and reads its own subtree.
    """
    slots = _line_slots
    for step_expr in (path or []):
        obj = _find_slot(slots, step_expr) if isinstance(slots, list) else None
        slots = obj.get('children') if obj else None
    if not isinstance(slots, list):
        return None
    return json.loads(json.dumps(slots))


def config_sig(slots: 'list | None') -> str:
    """A canonical rendering, for telling whether a comment changed."""
    return json.dumps(slots, sort_keys=True, separators=(',', ':'))


def format_config_comment(slots: list) -> str:
    """The comment text (no indentation) that holds `slots`."""
    return f'{CONFIG_COMMENT_PREFIX} {json.dumps(slots, ensure_ascii=False)}'


def config_comment_index(line_text: str) -> 'int | None':
    """Index in `line_text` where its `#%click` comment starts, or None."""
    m = _CONFIG_COMMENT_RE.search(line_text)
    return m.start() if m else None


def parse_config_comment(source_code: str, line: int) -> 'list | None':
    """The slots on `line`'s trailing comment, or None when there is no
    comment or it is unreadable."""
    lines = source_code.split('\n')
    if line < 1 or line > len(lines):
        return None
    text = lines[line - 1]
    i = config_comment_index(text)
    if i is None:
        return None
    try:
        slots = json.loads(text[i + len(CONFIG_COMMENT_PREFIX):])
    except (json.JSONDecodeError, TypeError):
        return None
    return slots if isinstance(slots, list) else None


# =============================================================================
# Class identification
# =============================================================================

def get_full_class_name(obj) -> str:
    """Return the full module.qualname for an object's class."""
    return obj.__class__.__module__ + '.' + obj.__class__.__qualname__


# =============================================================================
# Nested "slots" config (shared by the list + object visualizers)
# =============================================================================
#
# Nested config: see "Per-line config" above for the slot format. A visualizer
# drawn inside a cell is handed the cell's slot `children` as its own slots
# and a `config_path` -- the exprs leading down to it -- to save at.

MAX_NEST_DEPTH = 5


def parse_slots(slots_config, expr_transform=None):
    """Split a slot list into (exprs, slot_children).

    slot_children maps a slot's expr -> its [slot, ...] children list (only
    for slots that actually carry children). Bare-string entries are
    treated as childless slots. `expr_transform` is applied to each expr (used
    by the object visualizer to ensure a leading dollar).
    """
    exprs = []
    slot_children = {}
    for entry in (slots_config or []):
        if isinstance(entry, str):
            expr, children = entry, None
        elif isinstance(entry, dict) and 'expr' in entry:
            expr, children = entry['expr'], entry.get('children')
        else:
            continue
        if expr_transform is not None:
            expr = expr_transform(expr)
        exprs.append(expr)
        if isinstance(children, list) and children:
            slot_children[expr] = children
    return exprs, slot_children


def parse_slot_cols(slots_config) -> dict:
    """A slot's SUB-COLUMNS, keyed by slot expr -- {expr: [col, ...]}.

    Only splat slots carry these: `{'expr': '*$.members', 'cols': [...]}`, the
    columns written against ONE splatted element. Read apart from parse_slots
    because `children` and `cols` are different axes -- `children` is a nested
    visualizer's own config, `cols` is this table's sub-columns --
    and conflating them would let one overwrite the other.

    Slots without sub-columns are absent rather than present-and-empty, so a
    caller can ask `expr in cols` and mean it.
    """
    out = {}
    for entry in (slots_config or []):
        if not isinstance(entry, dict) or 'expr' not in entry:
            continue
        cols = entry.get('cols')
        if isinstance(cols, list) and cols:
            # A sub-column is a bare expression, or -- when it splats in turn --
            # an entry with `cols` of its own. Both are kept; the caller is what
            # knows how deep it is willing to go.
            out[entry['expr']] = [c for c in cols
                                  if isinstance(c, str)
                                  or (isinstance(c, dict) and 'expr' in c)]
    return out


def too_deep(config_path) -> bool:
    """True when nesting has reached the depth cap (a backstop against cyclic
    values that would otherwise RecursionError)."""
    return len(config_path or []) >= MAX_NEST_DEPTH


@functools.lru_cache(maxsize=None)
def keyword_params(fn: Callable, drop_first: bool = False) -> Optional[FrozenSet[str]]:
    """The names `fn` accepts as keyword arguments, or None for "anything".

    None means the signature is a blank check -- either it takes **kwargs, or
    it can't be introspected at all (some builtins), in which case the call
    itself is the better judge than a guess made here. `drop_first` discards
    the leading `self` of a method being inspected through its class.
    """
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return None
    if drop_first:
        params = params[1:]
    if any(p.kind is p.VAR_KEYWORD for p in params):
        return None
    return frozenset(p.name for p in params
                     if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY))


def _keyword_params_of(fn: Callable) -> Optional[FrozenSet[str]]:
    # Cache on the underlying function: attribute access on a visualizer object
    # makes a fresh bound method each time, but they all share one __func__
    # (and caching the method would pin its instance in the cache forever).
    unbound = getattr(fn, '__func__', None)
    if unbound is not None:
        return keyword_params(unbound, True)
    return keyword_params(fn)


def wants_kwarg(fn: Callable, name: str) -> bool:
    """True when `fn` would accept `name` as a keyword argument.

    Ask before computing an argument that most callees don't want -- in a table
    this is asked once per cell.
    """
    accepted = _keyword_params_of(fn)
    return accepted is None or name in accepted


def supported_kwargs(fn: Callable, **kwargs) -> dict:
    """Drop the kwargs `fn` doesn't ask for by name.

    Lets a caller offer every optional thing a visualizer function might want
    (nested config, eval_in_scope, ...) while a visualizer author opts in by
    simply naming the parameter -- no capability constant to also declare.
    """
    accepted = _keyword_params_of(fn)
    if accepted is None or kwargs.keys() <= accepted:
        return kwargs
    return {name: value for name, value in kwargs.items() if name in accepted}


def call_with_supported_kwargs(fn: Callable, *args, **kwargs):
    """Call `fn`, passing only the keyword arguments it asks for."""
    return fn(*args, **supported_kwargs(fn, **kwargs))


def child_nesting_kwargs(parent_model: dict, slot_expr: str,
                         child_init_model: Optional[Callable] = None) -> dict:
    """Compute the nesting kwargs to hand a child (sub-)visualizer.

    The child receives the slot's nested config (or None -> default), the path
    extended by this slot's expr (so it can persist edits at its own location),
    and whether edits persist at all (an answer the table worked out, rather
    than a cell of the value, has no place to be saved).

    A visualizer opts into all this by naming the parameters in its init_model;
    pass that function as `child_init_model` and a child that doesn't ask for
    them gets {} (and pays nothing for it -- this runs once per cell).
    """
    if child_init_model is not None and not wants_kwarg(child_init_model, 'slots_config'):
        return {}
    kwargs = {
        'slots_config': (parent_model.get('_slot_children') or {}).get(slot_expr),
        'config_path': (parent_model.get('_config_path') or []) + [slot_expr],
        'persist': parent_model.get('_config_persist', True),
    }
    if child_init_model is None:
        return kwargs
    return supported_kwargs(child_init_model, **kwargs)


def _normalize_slot_list(slot_list: list) -> None:
    """Convert any legacy bare-string entries to {'expr': ...} dicts in place."""
    for i, obj in enumerate(slot_list):
        if isinstance(obj, str):
            slot_list[i] = {'expr': obj}


def _find_slot(slot_list: list, expr: str):
    for obj in slot_list:
        if isinstance(obj, dict) and obj.get('expr') == expr:
            return obj
    return None


def save_slots_at_path(path, exprs: list) -> None:
    """Persist a (sub-)level's slot exprs at its path in the line's config.

    `path` is the list of slot exprs leading down from the root. Only this
    level's expr list is rewritten; each surviving slot keeps its existing
    `children` (matched by expr) and nothing else, and other branches already
    saved are left untouched. So an ancestor never clobbers a descendant's
    nested config, and a level never keeps a key its owner stopped stating --
    a bare entry means a slot with nothing configured.
    """
    global _line_slots, _line_slots_dirty
    if _line_slots is None:
        _line_slots = []
    target = _line_slots

    for step_expr in (path or []):
        _normalize_slot_list(target)
        obj = _find_slot(target, step_expr)
        if obj is None:
            obj = {'expr': step_expr}
            target.append(obj)
        children = obj.get('children')
        if not isinstance(children, list):
            children = []
            obj['children'] = children
        target = children

    _normalize_slot_list(target)
    old = list(target)
    rebuilt = []
    for entry in exprs:
        # An entry is either a bare expr or a slot carrying the level's own
        # keys (`width`, `cols`, `computes`). The slot is built afresh from
        # what the entry states; only `children` -- a nested visualizer's
        # config, which the caller knows nothing about -- is carried over from
        # the slot already on disk, so a key the caller no longer states (a
        # column's last aggregation unticked) is gone rather than lingering.
        expr = entry['expr'] if isinstance(entry, dict) else entry
        existing = _find_slot(old, expr)
        slot = {'expr': expr}
        if isinstance(entry, dict):
            for key, value in entry.items():
                if key not in ('expr', 'children'):
                    slot[key] = value
        if existing is not None and isinstance(existing.get('children'), list):
            slot['children'] = existing['children']
        rebuilt.append(slot)
    target[:] = rebuilt
    _line_slots_dirty = True


# =============================================================================
# Dollar ($) utilities
# =============================================================================

# $ is not a Python token at all, so it can only appear legally inside a string
# literal. replace only $ that are in variable position (not in strings, etc)
# does this by replace-and-check one by one to see if parse succeeds with the $ retained
#
# A trailing letter makes the token something ABOUT the value rather than the
# value: `$i` its index, `$k` a key, `$v` a value, `$j` a position within a
# splat. Each carries its own boundary, so `$item` is still a dollar beside a
# variable the program might have, `$i2` a dollar beside that name, and `$key`
# and `$ki` likewise -- only the bare letter is a sigil. A dollar RUN says how
# far out to look, and none of these is a scope of its own, so a sigil is never
# a run: see replace_dollars_in_py_exp.
#
# The two halves are captured so the token doesn't have to be taken apart by
# rstrip afterwards -- which read `$k` as a run of depth 2 and was the defect
# every consumer of this pattern shared. Group 1 is the run, group 2 the sigil
# or None. There is deliberately no `$ki`, so the character class needs no
# longest-first ordering.
DOLLARS_RE = re.compile(r'(?<!\$)(\$+)(?!\$)(?:([ijkv])(?![A-Za-z0-9_]))?')

# replace_exps should be array, where replace_exps[0] is the replacement for $, replace_exps[1] for $$, etc
# replace_exps should not have dollars in them. if necessary, run this on them first
# a run naming a scope beyond replace_exps is left as written - the caller only
# knows the scopes it was given, and must not invent a binding for the rest
# bindings maps a sigil to the expression it stands for -- {'i': ..., 'k': ...}
# -- and binds at depth 1 only: a container has one row number and one key to
# give, so a sigil means the same thing at every depth rather than one per
# scope. `$$i` and `$$k` name nothing, and are left as written like any other
# run with no binding for them.
# index_exp is the older spelling of bindings={'i': ...}, kept because
# string_visualizer and z_object_visualizer call it that way.
# capture=True is for a caller whose text is a TEMPLATE around the value rather
# than an expression about it: `min($$, key=lambda item: $)` binds `item` so
# that the column spliced in for `$` reads it. Everywhere else a binder the
# text already has is renamed out of the way of the names spliced in -- see
# _rename_binders_capturing.
def replace_dollars_in_py_exp(py_exp: str, replace_exps, index_exp=None,
                              bindings=None, capture=False) -> str:
    binds = dict(bindings or {})
    if index_exp is not None:
        binds.setdefault('i', index_exp)
    out, tokens = _scan_dollars(py_exp)

    # What each token is replaced by, or None for one left as written.
    def replacement(token):
        run, sigil = DOLLARS_RE.fullmatch(token).groups()
        n_dollars = len(run)
        if sigil is not None:
            # Sigils bind at depth 1 only, and an unbound one is left as
            # written -- which isn't Python, so the caller reads it as
            # "no value" rather than as something it can evaluate.
            return binds.get(sigil) if n_dollars == 1 else None
        if n_dollars <= len(replace_exps):
            return replace_exps[n_dollars-1]
        return None

    spliced = {name: replacement(token) for name, token in tokens}
    if not capture:
        out = _rename_binders_capturing(
            out, {n for r in spliced.values() if r is not None
                  for n in _identifiers_in(r)})
    for (name, token), rep in zip(tokens, spliced.values()):
        out = out.replace(name, token if rep is None else rep)
    return out


@functools.lru_cache(maxsize=1024)
def _scan_dollars(py_exp: str) -> tuple:
    """*py_exp* with each dollar token that is a scope reference swapped for
    a placeholder name, and those (placeholder, token) pairs in order.

    Which dollars are references and which are string content is settled by
    parsing: a $ is never legal Python outside a literal, so a token that
    parses where it stands is content and is put back. That is one parse per
    token and depends on the text alone, and the text is one column asked
    after once per cell -- so it is cached, and a cell pays the replaces.
    """
    temp_names = {} # temp name to the dollar token it stands for
    def temp_replacer(m):
        temp_name = f'_{len(m[0])}dollars_{len(temp_names)}_'
        temp_names[temp_name] = m[0]
        return temp_name
    out = DOLLARS_RE.sub(temp_replacer, py_exp)
    tokens = []
    for name, token in temp_names.items():
        try:
            temp_str = out.replace(name, token)
            ast.parse(temp_str)
            out = temp_str # parse succeeded, meaning the dollars were likely in a string and should not be replaced
        except SyntaxError:
            tokens.append((name, token))
    return out, tuple(tokens)


_IDENTIFIER_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _identifiers_in(code: str) -> set:
    """Every name-shaped token in *code*: what splicing it in could bring
    into scope. Over-counts (attributes, string content), and the cost of a
    name counted for nothing is one parse below."""
    return {t for t in _IDENTIFIER_RE.findall(code) if not keyword.iskeyword(t)}


def _rename_binders_capturing(code: str, names: set) -> str:
    """*code* with any binder of its own that would capture one of *names*
    renamed out of the way.

    The substitution above splices `item` (the row), `i` (its number) and the
    like into the user's expression wherever it says `$` -- and an expression
    can bind those names itself: `''.join(str(item) for item in $)` is what a
    join written in a cell comes back as. Spliced in as written, the `$`
    inside that generator reads the generator's own `item`, and the join
    reads one element of the row rather than the row.

    So the expression's binder is the one renamed -- `item2`, stepped past
    any name already in use -- rather than the row's. The row's name is what
    every generator writes and what a relink reads back off a line, so it
    stays put. A name the expression reads FREE anywhere is the program's own
    variable and is left alone: the collision with the row's name is then
    the user's to see, and renaming would only hide it.

    Called once per cell on a render, so the parse is done once per
    expression (see _capturing_binders) and a cell pays a regex and a set
    intersection.
    """
    hits = {n for n in names if re.search(rf'\b{re.escape(n)}\b', code)}
    if not hits:
        return code
    hits &= _capturing_binders(code)
    for name in sorted(hits):
        n = 2
        while (re.search(rf'\b{re.escape(name)}{n}\b', code)
               or f'{name}{n}' in names):
            n += 1
        code = _rename_name(code, name, f'{name}{n}')
    return code


def _parse_either(code: str):
    """*code* as a tree, as an expression first and a statement second, or
    None when it is neither."""
    for mode in ('eval', 'exec'):
        try:
            return ast.parse(code, mode=mode)
        except SyntaxError:
            continue
    return None


@functools.lru_cache(maxsize=1024)
def _capturing_binders(code: str) -> frozenset:
    """The names *code* binds and never reads free: the ones a substitution
    into it has to rename before splicing that name in.

    Bound or free is read off the tree rather than off the text, so a
    comprehension target, a lambda parameter and a walrus all count as
    binders and an attribute or a string that happens to spell the name does
    not. Scopes are walked the way Python reads them: a comprehension's
    targets reach its element, its conditions and every clause after the
    first (the first iterable is read outside), a lambda's parameters reach
    its body, and a walrus binds for the rest of the scope it sits in.
    Coarser than the compiler -- a walrus is taken to bind from wherever it
    is visited -- and enough to tell a binder that would capture from a
    variable the program owns. Text that doesn't parse binds nothing.

    Cached on the text: a column is one string asked after once per cell.
    """
    tree = _parse_either(code)
    if tree is None:
        return frozenset()
    bound = set()
    free = set()

    def visit(node, scope):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                if node.id not in scope:
                    free.add(node.id)
            else:
                bound.add(node.id)
                scope.add(node.id)
            return
        if isinstance(node, ast.Lambda):
            args = {a.arg for a in ast.walk(node.args) if isinstance(a, ast.arg)}
            bound.update(args)
            for default in node.args.defaults + [d for d in node.args.kw_defaults if d]:
                visit(default, scope)
            visit(node.body, scope | args)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp,
                             ast.DictComp)):
            inner = set(scope)
            for i, gen in enumerate(node.generators):
                visit(gen.iter, scope if i == 0 else inner)
                visit(gen.target, inner)
                for cond in gen.ifs:
                    visit(cond, inner)
            if isinstance(node, ast.DictComp):
                visit(node.key, inner)
                visit(node.value, inner)
            else:
                visit(node.elt, inner)
            return
        if isinstance(node, ast.NamedExpr):
            visit(node.value, scope)
            visit(node.target, scope)
            return
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, set())
    return frozenset(bound - free)


@functools.lru_cache(maxsize=1024)
def _rename_name(code: str, old: str, new: str) -> str:
    """Every Name and parameter spelled *old* in *code*, respelled *new*.
    Offsets are byte offsets, so each line is edited as bytes, and from the
    end, so earlier spans stay where they were. Cached for the reason
    _capturing_binders is: the same column, once per cell."""
    tree = _parse_either(code)
    spans = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == old:
            spans.setdefault(node.lineno, []).append((node.col_offset, node.end_col_offset))
        elif isinstance(node, ast.arg) and node.arg == old:
            spans.setdefault(node.lineno, []).append(
                (node.col_offset, node.col_offset + len(old.encode())))
    lines = code.split('\n')
    for lineno, line_spans in spans.items():
        raw = lines[lineno - 1].encode()
        for start, end in sorted(line_spans, reverse=True):
            raw = raw[:start] + new.encode() + raw[end:]
        lines[lineno - 1] = raw.decode()
    return '\n'.join(lines)


# A name no program has, standing in for the scopes while the question below is
# asked: a run left as written doesn't parse, and then every token after it would
# look like code too.
_NAMES_INDEX_PROBE = '_snc_names_i_'
_NAMES_INDEX_BINDER = '_snc_probe_'


# Bounded, unlike _is_pure_ref's: that one is keyed on a source expression,
# which changes when a line does, while this is keyed on text a box is being
# typed into -- a new key per keystroke, and only the last few ever asked again.
SIGILS = ('i', 'j', 'k', 'v')

# One probe per sigil, for the same reason as the pair above: a name no program
# has, so finding it in the result means the substitution bound it.
_SIGIL_PROBES = {s: f'_snc_sigil_{s}_' for s in SIGILS}


@functools.lru_cache(maxsize=1024)
def dollar_expr_sigils(expr: str) -> frozenset:
    """Which suffixed dollars *expr* actually binds.

    What every caller choosing a comprehension header has to know: `$v` alone
    wants `v in d.values()`, `$k` alone `k in d`, both `k, v in d.items()`.
    Asked through the substitution itself rather than by scanning for the
    characters, so a `$k` that is string content answers no for exactly the
    reason it isn't bound.

    Cached on the text: a column is one string asked after once per cell, and
    the answer is a parse of it.
    """
    depth = max((len(m[1]) for m in DOLLARS_RE.finditer(expr)), default=0)
    out = replace_dollars_in_py_exp(expr, [_NAMES_INDEX_BINDER] * depth,
                                    bindings=_SIGIL_PROBES)
    return frozenset(s for s, probe in _SIGIL_PROBES.items() if probe in out)


def dollar_expr_names_index(expr: str) -> bool:
    """Whether *expr* asks for the index of the value it is written against.

    What every caller choosing between `for item in lst` and
    `for i, item in enumerate(lst)` has to know. The one sigil most callers
    care about; the rest don't need the whole set.
    """
    return 'i' in dollar_expr_sigils(expr)


# --- Scopes: one declaration a box reads its legend off ----------------------
#
# A box the user writes Python into binds some set of dollar tokens, and the
# tooltip on it is the only place that set is written down. Written down TWICE
# -- once as the expressions the substitution threads, once as prose -- the two
# drift, and the prose is the half nobody notices is wrong.
#
# So a scope is declared once, as what each token stands for AND how it reads,
# and both halves are taken off that one declaration: `replace_exps` and
# `bindings` go to replace_dollars_in_py_exp, `legend` goes to the box. A token
# that isn't in the scope is in neither, which is the whole point.


@dataclasses.dataclass(frozen=True)
class Dollar:
    """One dollar token, what it stands for, and how it reads.

    *token* is the token as the user types it -- `$`, `$$`, `$i` -- and is the
    only place the depth and the sigil are recorded; DOLLARS_RE reads them back
    out, so a scope cannot say `$$` and mean depth 1.

    *expr* is what the substitution puts in its place, and is None for a scope
    built only to be read (a legend asked before there is a source expression to
    name).
    """
    token: str
    label: str
    expr: 'str | None' = None

    @property
    def parts(self) -> tuple:
        """(depth, sigil) -- what DOLLARS_RE makes of the token.

        Depth 0 for a token that isn't a bare run: `$[0]` is a READING of `$`
        rather than a scope of its own, and a legend is the right place to teach
        one. Levels count from 1, so depth 0 drops out of `replace_exps` and
        `bindings` without either having to know the difference.
        """
        m = DOLLARS_RE.fullmatch(self.token)
        return (len(m[1]), m[2]) if m else (0, None)


@dataclasses.dataclass(frozen=True)
class DollarScope:
    """Every dollar token a box binds, in the order it reads.

    Order is the declaring site's, because reading order is a fact about the
    prose rather than about the scope: a container's own tokens read between the
    innermost value and the scopes outside it.
    """
    dollars: tuple

    def __init__(self, *dollars):
        object.__setattr__(self, 'dollars', tuple(d for d in dollars if d))

    @property
    def replace_exps(self) -> list:
        """The depth-ordered expressions, as replace_dollars_in_py_exp wants
        them. Truncated at the first depth the scope doesn't name: a run past
        the end is left as written, which is what "not bound" has to look like.
        """
        by_depth = {d.parts[0]: d.expr for d in self.dollars
                    if d.parts[1] is None and d.parts[0]}
        out = []
        for depth in range(1, max(by_depth, default=0) + 1):
            if by_depth.get(depth) is None:
                break
            out.append(by_depth[depth])
        return out

    @property
    def bindings(self) -> dict:
        """The sigils, as replace_dollars_in_py_exp and eval_dollar_expr want
        them."""
        return {d.parts[1]: d.expr for d in self.dollars
                if d.parts[1] is not None and d.expr is not None}

    @property
    def carries_exprs(self) -> bool:
        """Whether this scope was built with the expressions as well as the
        prose.

        Some boxes have no substitution of their own to declare: a column search
        is rewritten into the main box's scope by lift_column_predicate rather
        than bound, and a sub-column's binding happens per cell, far from the
        box. Those scopes are prose only, and everything in them reads.
        """
        return any(d.expr is not None for d in self.dollars)

    def shows(self, dollar: Dollar) -> bool:
        """Whether *dollar* belongs in the legend.

        A scope that carries expressions is held to them: a token with nothing
        to stand for is a token the substitution leaves as written, and a box
        must not promise one. A reading like `$[0]` never carries an expression
        -- it is how to use another token, not a token -- so it always reads.
        """
        return (dollar.expr is not None
                or dollar.parts == (0, None)
                or not self.carries_exprs)

    @property
    def legend(self) -> str:
        """What the box says of itself.

        The first token reads as a sentence and the rest lean on it, which is
        how every one of these has always read.
        """
        return ', '.join(
            f'{d.token} is {d.label}' if n == 0 else f'{d.token} {d.label}'
            for n, d in enumerate(d for d in self.dollars if self.shows(d)))

    @property
    def tokens(self) -> tuple:
        return tuple(d.token for d in self.dollars)


def dollar_expr_parses(s: str, mode: str = 'eval') -> bool:
    """Whether *s* is valid Python once every dollar run is read as a value.

    Used to validate text the user typed, which may name any number of scopes,
    so the levels are collapsed to one placeholder rather than bound.
    """
    try:
        ast.parse(s, mode=mode)
        return True
    except SyntaxError:
        pass
    if '$' not in s:
        return False
    try:
        ast.parse(DOLLARS_RE.sub('_dlr_', s), mode=mode)
        return True
    except SyntaxError:
        return False


# --- Nesting: how a child visualizer talks about its own value ----------------
#
# A dollar run names a scope: $ is the innermost value, $$ its parent, and so on.
# A list column or object field is written in ITS OWN scope, where $ is the row
# or the object. A child visualizer nested in one of those cells introduces a
# new innermost scope (the string visualizer binds $ to the current regex
# match), so the cell's own value is one scope out: $$.
#
# The child never emits dollars in generated code, though. The parent binds the
# cell value to CHILD_SOURCE_BINDER and hands that over as the child's source
# expression; the child generates ordinary dollar-free Python against it, and the
# parent swaps its own (dollar-bearing) expression back in via
# nest_generated_expr when it takes the code. That keeps replace_exps dollar-free
# everywhere and keeps generated code parseable at every intermediate step.
#
# In its own UI the child still SHOWS that value as $$, which is what the user
# reads in the replace box.

CHILD_SOURCE_BINDER = '_snc_cell_'
CHILD_SOURCE_DISPLAY = '$$'


def is_nested(var_and_exp) -> bool:
    """Whether a visualizer is running inside a parent's cell.

    A nested visualizer's code becomes a column or field in its parent rather
    than a line in the editor, so it never links: there is no line for it to
    own, and no chain icon on a cell to break the link with. Linking one would
    also rewrite editor text on every mouse event that crossed it.
    """
    return bool(var_and_exp) and var_and_exp[1] == CHILD_SOURCE_BINDER


def nest_generated_expr(expr: str, parent_expr: str) -> str:
    """Bring a child's generated code into the parent's scope.

    *parent_expr* is how the parent refers to the child's value in the parent's
    own scope (a list column, an object field accessor) and may contain dollars.
    """
    # A binder of the child's own that would capture a name the parent's
    # expression reads is renamed first, as replace_dollars_in_py_exp does.
    expr = _rename_binders_capturing(expr, _identifiers_in(parent_expr))
    return expr.replace(CHILD_SOURCE_BINDER, f'({parent_expr})')


def new_code_command(result, code_imports=None, config=None) -> tuple:
    """A generated ``(suggest_name, code)`` pair as a NewCode command.

    An optional third slot says what the code can't run without: the visualizer
    that wrote it is the one that knows, so it declares it here rather than
    leaving the runner or the editor to read the text and guess. Whether the
    file already has those imports, and where a missing one would go, is the
    editor's to answer -- it is the only side that knows the file as it stands
    now.

    An optional fourth slot is the config (a slot list -- see "Per-line
    config") the new line should open with: it lands as a trailing `#%click`
    comment on the line, so what the visualizer knows about the value it is
    making is not lost to detection.

    Code that needs nothing stays the pair it has always been, so "no third
    slot" reads as "nothing to add" everywhere the command travels.
    """
    imports = tuple(code_imports(result[1])) if code_imports else ()
    if config is not None:
        return (result[0], result[1], imports, config)
    return (result[0], result[1], imports) if imports else (result[0], result[1])


def is_new_code(cmd) -> bool:
    """Whether a command is a NewCode tuple -- see new_code_command."""
    return isinstance(cmd, tuple) and 2 <= len(cmd) <= 4


def nest_child_command(cmd, code_expr: str, clipboard_expr: str):
    """Resolve the binder in one command coming back from a child visualizer.

    The two expressions differ by destination, not by scope depth. Generated
    code (a NewCode tuple) may be headed for the parent's own config, where a
    dollar expression is exactly right - a list column has to stay row-generic.
    Clipboard text is pasted into the editor verbatim, so it has to name the
    value concretely; a parent whose code_expr is already concrete passes the
    same expression twice.
    """
    if is_new_code(cmd):
        # Rebinding the scope doesn't change what the code needs imported, so
        # any declaration travels up with it untouched.
        return (cmd[0], nest_generated_expr(cmd[1], code_expr), *cmd[2:])
    if isinstance(cmd, Phantom):
        # A preview is rebound like the code it previews, and stays a preview.
        return Phantom(nest_child_command(cmd.new_code, code_expr, clipboard_expr))
    # Duck-typed: each visualizer declares its own CopyToClipboard.
    text = getattr(cmd, 'text', None)
    if isinstance(text, str) and CHILD_SOURCE_BINDER in text:
        return dataclasses.replace(cmd, text=nest_generated_expr(text, clipboard_expr))
    return cmd


def strip_leading_dollar(name: str) -> str:
    """Remove a single leading $, to read the attribute name out of an accessor.

    Not for display: an expression reads as the user wrote it, dollar included.
    """
    if name.startswith('$'):
        return name[1:]
    return name


def eval_dollar_expr(field_expr: str, value, eval_in_scope=None, outer=(),
                     index=None, bindings=None):
    """Evaluate a $-prefixed field expression against a value.

    The value comes in as an argument and the expression is compiled in the
    user's scope, so a column like `$ * factor` can name their program's
    variables alongside the dollar. Without a scope to compile it in -- an
    unfocused preview, a test -- this module's globals are all there is, which
    is enough for an expression that only reaches through the dollar.

    *outer* is the enclosing scopes, innermost first: what `$$` stands for,
    then `$$$`, and so on. A caller with nothing outside the value passes none,
    and then a longer run is left as written -- which won't compile, the right
    answer for a dollar with nothing to bind.

    *index* is where the value sits in whatever it came out of, which is what
    `$i` names. It comes in as an argument like the value does, so a row number
    of 0 binds as readily as any other. A caller that has no index to give
    leaves `$i` unbound, which is the same answer as the run above.

    *bindings* is the same for the other sigils -- {'k': ..., 'v': ...} for a
    row of a dict -- as VALUES, so a column can be evaluated against a row that
    has a key as well as a value. `index=` is the older spelling of {'i': ...}.
    """
    names = ['_v'] + [f'_v{n}' for n in range(2, len(outer) + 2)]
    binds = dict(bindings or {})
    if index is not None:
        binds['i'] = index
    # `_b` prefixed so a $v binding can't land on top of _v, the value itself.
    binders = {sigil: f'_b{sigil}' for sigil in binds}
    body = replace_dollars_in_py_exp(field_expr, names, bindings=binders)
    ordered = list(binds)
    params = names + [binders[s] for s in ordered]
    code = f'(lambda {", ".join(params)}: {body})'
    args = (value, *outer) + tuple(binds[s] for s in ordered)
    return (eval(code) if eval_in_scope is None else eval_in_scope(code))(*args)


@dataclass(frozen=True, slots=True)
class UncaughtError:
    """The exception that ended the user's run, logged on the line that raised.

    A wrapper rather than the bare exception because the two mean different
    things: an exception the program is holding -- `except ValueError as e` --
    is a value like any other and goes to the object visualizer, while the one
    that got away is an error and gets red text. Nothing distinguishes them at
    the object, so the runner says which it caught by wrapping it.
    """
    exception: BaseException


@dataclass(frozen=True)
class ForLoopColumn:
    """One column of a ForLoopTable: a name the loop binds, or a statement
    directly in its body that computes a value -- an assignment, or a method
    called on a name (`arr2.append(x)`), which shows the name after the call.

    Read off the source, so it says what the column would show even when the
    loop never gets to it: a statement updating a name nothing set yet is
    still an accumulator, and its missing starting value is what to fix.
    """
    # Its source, whitespace collapsed: what its header reads.
    label: str
    # The (first, last) lines of its statement, or None for a name the loop
    # binds: what editing or deleting the column rewrites.
    span: Optional[Tuple[int, int]] = None
    # The name whose value the column shows, if it is a bare name: what an
    # accumulator starts from, and what collecting the column collects.
    subject: Optional[str] = None
    # How much of the label, from its start, is the thing shown: underlined in
    # the header, since a statement is not itself a value.
    underline: int = 0
    # The statement reads the value the iteration before left in its subject,
    # so the value before the loop is where it starts (the table's `init`).
    accumulator: bool = False
    # The statement changes its subject in place rather than rebinding it, so
    # every row is the one object: collecting it would collect that object
    # over and over.
    in_place: bool = False
    # The lines of the assignment that sets an accumulator's starting value
    # right before the loop -- the last thing there to touch its name -- or
    # None, when setting it means a new line above the loop.
    init_span: Optional[Tuple[int, int]] = None
    # The `if` branches it is inside, outermost first, each (the chain's
    # first line, the branch's index in it, its header -- `if x > 0`,
    # `elif ...`, `else` -- and its body's first and last lines). An `elif` is
    # a branch of its chain, not an `if` nested in an `else`. Empty for one
    # directly in the loop's body.
    path: Tuple[Tuple[int, int, str, int, int], ...] = ()
    # The condition of the innermost branch on `path` (`if`/`elif`) rather
    # than a statement: its cell is the condition's value, and an empty one
    # means the chain never got to testing it.
    cond: bool = False
    # Its line's indentation, what rewriting its statement keeps; None for a
    # name the loop binds.
    indent: Optional[str] = None
    # A line standing in for a branch with no column of its own -- a `pass`
    # waiting to be written over, a print -- so the branch is drawn and can be
    # found. It has no value to show.
    placeholder: bool = False
    # A loop directly in the body -- or in a branch of it -- labeled by its
    # header (`for x in l`, `while n`) and spanning all its lines: its cell
    # is that loop's own ForLoopTable for the iteration it ran in.
    loop: bool = False


class _NoValue:
    """The value of a loop table's cell that has none to keep: the iteration
    never got to its statement, or the value would not copy."""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self):
        return 'NO_VALUE'

    def __deepcopy__(self, memo):
        return self


NO_VALUE = _NoValue()


@dataclass(frozen=True)
class ForLoopTable:
    """What a `for` or `while` loop did, logged on its last line once it has
    finished (and, with no rows yet, as it starts).

    A row per iteration and a column per value the loop computes (see
    ForLoopColumn). A cell is the value's repr when the statement ran -- a
    list appended to later must not rewrite the rows before -- or None where
    an iteration never got to it (it broke out or raised first).

    The rest is what code written into the loop needs: where it starts and
    ends, how its header and body are indented, the names it binds (what a
    step can be over) and the names already bound by the time it ends (an
    accumulator that needs no initializer). A `while` binds none.
    """
    line: int
    end_line: int
    indent: str
    body_indent: str
    columns: Tuple[ForLoopColumn, ...]
    rows: Tuple[Tuple[Optional[str], ...], ...]
    targets: Tuple[str, ...] = ()
    defined: FrozenSet[str] = frozenset()
    # Iterations that ran but have no row: past MAX_FOR_TABLE_ROWS in the runner.
    hidden_rows: int = 0
    # The first and last lines of the body -- not of an `else:` after it.
    body_lines: Tuple[int, int] = (0, 0)
    # Logged as the loop starts, before any row: the loop is still running.
    running: bool = False
    # Per column, an accumulator's value as the loop started, as a repr; None
    # for one with no value yet, and for every other column.
    init: Tuple[Optional[str], ...] = ()
    # The loop's keyword: 'for', or 'while' -- whose iterations bind nothing,
    # and whose end is up to its body, so code written into it must not skip
    # past the rest of an iteration.
    keyword: str = 'for'
    # The loop's own lines, `line` through `end_line`, as the run read them:
    # what rewriting a stretch of its body -- reordering an `if`'s branches --
    # rebuilds it from.
    source: Tuple[str, ...] = dataclasses.field(default=(), compare=False, repr=False)
    # Full source for lexical renames, including reads after the loop.
    program: str = dataclasses.field(default="", compare=False, repr=False)
    # The values themselves, parallel to `rows` and `init`: each copied when
    # its statement ran (NO_VALUE where there is none to keep), for what has
    # to read a value rather than its repr -- searching, sorting, a cell's own
    # visualizer. Left out of ==, which a value can answer elementwise or by
    # raising; the reprs say whether two tables are the same.
    values: Tuple[Tuple[Any, ...], ...] = dataclasses.field(default=(), compare=False, repr=False)
    init_values: Tuple[Any, ...] = dataclasses.field(default=(), compare=False, repr=False)


def error_text(exception: BaseException) -> str:
    """`TypeError: unsupported operand ...`, or a bare type name when the
    exception carries no message."""
    type_name = type(exception).__name__
    try:
        message = str(exception)
    except Exception:
        # A broken __str__ shouldn't cost the user the name of what went wrong.
        message = ''
    return f'{type_name}: {message}' if message else type_name


def error_html(exception: BaseException) -> str:
    """An exception as red text.

    What the error visualizer draws for the one that ended the run, and what a
    table cell or a tuple element draws for one raised on the way to drawing
    it -- the column expression that failed on this row, or the child
    visualizer that couldn't draw the value it was handed. One drawing rather
    than one per place, so an error reads the same wherever it appears.

    pre-wrap inline rather than in snc.css: assertion messages arrive
    multi-line, and this has to render right wherever it is nested.
    """
    return (f'<span class="snc-error-visualizer" '
            f'style="color: {ERROR_RED}; white-space: pre-wrap;">'
            f'{html.escape(error_text(exception))}</span>')


@dataclass(frozen=True, slots=True)
class ChildEvent:
    """Envelope wrapping a child visualizer's event for parent routing."""
    child_key: str
    py_ev_str: str

@dataclass(frozen=True, slots=True)
class AddImports:
    """Asks the editor for imports with no line of code under them.

    A visualizer that writes a line declares what it needs alongside it (see
    new_code_command), but a nested action writes no line: its code becomes a
    column of the parent instead. That column is still run in the user's own
    scope on every run, so a file with no `import re` has nothing to show for a
    column of `re.split(...)`. This is that action asking, with the code it
    wrote staying where it put it.

    Whether the file already has them, and where a missing one goes, stays the
    editor's to answer, exactly as for a NewCode command.
    """
    imports: Tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class InsertLines:
    """Asks the editor for lines of code at places the visualizer names.

    A NewCode tuple is an assignment going in under the visualizer's own line.
    Some code belongs elsewhere: a step added to a loop goes at the end of the
    loop's body, and the accumulator it updates is initialized above the
    loop's header. Each entry is ``(after_line, text)``: 1-indexed, 0 meaning
    before the first line, with `text` already indented.

    It goes out as a NewCode command whose edits are all incidental: none of
    them is linked to the visualizer, which has nothing to rewrite them with.
    """
    lines: Tuple[Tuple[int, str], ...]


@dataclass(frozen=True, slots=True)
class ReplaceLines:
    """Asks the editor to rewrite whole lines of code away from the
    visualizer's own: lines `first` through `last` (1-indexed, inclusive)
    become `text`, already indented, or go altogether when it is None. A loop's
    table edits and deletes the statements its columns are this way. Like
    InsertLines, nothing it writes is linked, and the cursor stays put.
    """
    first: int
    last: int
    text: Optional[str]


@dataclass(frozen=True, slots=True)
class Phantom:
    """A NewCode tuple that previews rather than writes.

    A visualizer in a table cell has no line to link, so what a linked line
    would have shown as the user works -- the current reading of the action --
    the table above shows as a PHANTOM column beside the cell's column, faded,
    and dropped when the cell loses focus. The child emits one of these
    wherever it would have rewritten a linked line; it travels up exactly as
    the tuple inside it would (see nest_child_command), and the outermost table
    takes it. Nothing hands it to the editor.
    """
    new_code: tuple


@dataclass(frozen=True, slots=True)
class Unlink:
    """Sent by the TypeScript front-end when an editor-visualizer link is broken."""
    pass

@dataclass(frozen=True, slots=True)
class LineChanged:
    """Sent by the TypeScript front-end when something other than the
    visualizer rewrote its linked line -- an editor undo or redo. `text` is
    the line as it now stands, which is what the visualizer should show."""
    text: str = ''

@dataclass(frozen=True, slots=True)
class Relink:
    """Sent by the TypeScript front-end when the user re-establishes a link via
    the chain icon.

    mode is either:
      - 'takeover': the front-end already linked an existing assignment line;
        the visualizer should replace its right-hand side (emit
        ChangeSelectedText).
      - 'insert':   there was no assignable line to take over; the visualizer
        should insert a fresh linked line (emit a NewCode tuple).

    text is the content of the taken-over line (only meaningful for takeover
    mode); a fresh model uses it to adopt the existing line instead of
    clobbering it with a default-generated expression.
    """
    mode: str = 'insert'
    text: str = ''


# Visualizers generate statements as bare headers (`for item in xs:`), because
# the header is what an editor link owns and rewrites; the body below it belongs
# to the user. These two helpers re-attach a placeholder body wherever the code
# has to stand on its own: insertion, clipboard, and syntax validation.

BLOCK_INDENT = '    '

def opens_block(code: str) -> bool:
    """Whether generated *code* ends with a `:` header and so needs a body."""
    return code.rstrip().endswith(':')


def with_pass_body(code: str) -> str:
    """Append a `pass` body to *code* when it opens a block, else return it as is.

    The body is indented one level past the last (deepest) header line, so a
    nested header like `for ...:\\n    if ...:` gets its `pass` at two levels.
    """
    if not opens_block(code):
        return code
    last_line = code.rstrip().split('\n')[-1]
    last_indent = last_line[:len(last_line) - len(last_line.lstrip())]
    return f'{code}\n{last_indent}{BLOCK_INDENT}pass'


def without_pass_body(code: str) -> str:
    """Drop a trailing placeholder `pass` body, leaving the bare header.

    Inverse of with_pass_body, for text coming back from the editor. A body the
    user has actually written is not scaffolding and is left alone.
    """
    lines = code.rstrip().split('\n')
    if len(lines) < 2 or lines[-1].strip() != 'pass':
        return code
    header = '\n'.join(lines[:-1])
    return header if opens_block(header) else code


# =============================================================================
# Relinking a visualizer to a line of code
# =============================================================================
#
# Re-establishing a link via the chain icon works the same way for every
# visualizer that generates code; only the grammar it parses/generates with and
# the actions it defaults to differ. Those differences travel in a LinkConfig
# built once per visualizer module, so the logic below exists once.

@dataclass(frozen=True, slots=True)
class LinkConfig:
    """One visualizer's wiring for the shared relink logic.

    parse_line, get_context, generate_action and ctx_to_model are the
    visualizer's own grammar/model plumbing; change_selected_text is its
    command dataclass. default_action / default_statement_action are what a
    relink falls back to when nothing is stashed (or when the stash generates
    the wrong shape), and statement_actions is the set of actions that generate
    a block header rather than an assignable expression.

    whole_value_context is an optional second context source, used when the
    model has no search: a list can still generate over the whole list, a
    string has nothing to generate without a search.

    code_imports is how the visualizer says what the code it just generated
    needs imported to run; a visualizer whose code never reaches outside the
    builtins leaves it off.

    new_code_config is what the line a relink INSERTS opens with (a slot list
    -- see new_code_command's config slot), asked as (action, ctx, model): the
    same question the visualizer answers for every other line it writes, so
    the chain icon's insert inherits view state exactly as a fresh action
    does. A visualizer with no view state to hand on leaves it off.
    """
    parse_line: Callable[[str], Tuple[Any, str]]
    get_context: Callable[..., 'dict | None']
    generate_action: Callable[[str, dict], 'Tuple[str | None, str] | None']
    ctx_to_model: Callable[[dict, dict], None]
    change_selected_text: Callable[..., Any]
    default_action: str
    default_statement_action: str
    statement_actions: 'frozenset[str]'
    whole_value_context: 'Callable[..., dict | None] | None' = None
    code_imports: 'Callable[[str], tuple] | None' = None
    new_code_config: 'Callable[[str, dict, dict], list | None] | None' = None


def link_source_expr(var_and_exp) -> 'str | None':
    """The expression a link generates from, even with no search yet."""
    if not var_and_exp:
        return None
    var_name, expr = var_and_exp
    return var_name if var_name else f"({expr})"


def parse_owned_line(cfg: LinkConfig, text: str, var_and_exp) -> 'tuple[dict, str] | None':
    """Parse *text* if it is code this visualizer could have written for this
    value, i.e. one of its actions over its own source expression.

    Returns ``(ctx, prefix)`` as the visualizer's parse_line does, or None when
    the line belongs to something else (or to nothing we recognize).
    """
    parsed, prefix = cfg.parse_line(text)
    if not (parsed and parsed.get('action') and parsed.get('source_expr')):
        return None
    if var_and_exp:
        line_var = var_and_exp[0]
        if line_var and parsed['source_expr'] != line_var:
            return None
    return (parsed, prefix)


def relink_action(cfg: LinkConfig, model: dict, mode: str, text: str) -> str:
    """The action a relink should resume.

    The action stashed by the matching Unlink wins, but only when it generates
    the same shape as the line being linked: writing an expression over a block
    header (or a header into an assignment) would break the code around it.
    """
    stashed = model.get('unlinked_action')
    if mode != 'takeover':
        return stashed or cfg.default_action
    wants_statement = opens_block(text)
    if stashed and (stashed in cfg.statement_actions) == wants_statement:
        return stashed
    return cfg.default_statement_action if wants_statement else cfg.default_action


def adopt_linked_line(cfg: LinkConfig, owned: 'tuple[dict, str]', var_and_exp,
                      model: dict, *, eval_in_scope=None) -> bool:
    """Adopt an already-parsed line (see parse_owned_line) into the model.

    Used when a fresh model is asked to take over a line that already contains
    a previously-generated linked expression (relink-takeover after a file
    reopen). Leaves the line's text untouched; only the model is updated.
    Returns True on success.
    """
    parsed, _ = owned
    cfg.ctx_to_model(parsed, model)
    model['linked_action'] = parsed['action']
    model['linked_source_expr'] = parsed['source_expr']
    model['auto_linked_once'] = True
    # Snapshot the expression already in the editor so the next no-op event
    # (hover, etc.) does not rewrite it identically. Only the search context is
    # consulted: the line just parsed into the model is what defines it, so a
    # whole-value fallback would be describing a different line.
    ctx = cfg.get_context(model, var_and_exp,
                          source_expr=model['linked_source_expr'],
                          eval_in_scope=eval_in_scope)
    if ctx:
        result = cfg.generate_action(parsed['action'], ctx)
        if result:
            model['last_linked_expr'] = result[1]
    return True


def _relink_context(cfg: LinkConfig, model: dict, var_and_exp, *, eval_in_scope=None):
    """The context a relink generates from: the model's search, falling back to
    the whole value for visualizers that can generate without one."""
    ctx = cfg.get_context(model, var_and_exp, eval_in_scope=eval_in_scope)
    if ctx is None and cfg.whole_value_context is not None:
        ctx = cfg.whole_value_context(model, var_and_exp)
    return ctx


def handle_relink(cfg: LinkConfig, mode: str, text: str, var_and_exp,
                  model: dict, commands: list, *, eval_in_scope=None) -> None:
    """Handle a Relink event: record the link in *model* and, where the link
    implies code, append the command that writes it to *commands*."""
    study_note(action='link.relink', mode=mode, outcome='none')
    owned = parse_owned_line(cfg, text, var_and_exp) if mode == 'takeover' else None
    if owned and not model.get('unlinked_action'):
        # Fresh model over an existing generated line: adopt the line as-is
        # (parse it into the model) instead of clobbering it.
        if adopt_linked_line(cfg, owned, var_and_exp, model, eval_in_scope=eval_in_scope):
            study_note(outcome='adopted')
            return

    action = relink_action(cfg, model, mode, text)
    ctx = _relink_context(cfg, model, var_and_exp, eval_in_scope=eval_in_scope)
    result = cfg.generate_action(action, ctx) if ctx else None
    source_expr = link_source_expr(var_and_exp)

    # Taking over a line we didn't write inserts and rewrites nothing: the link
    # alone is what the user asked for, and the next interaction is what edits
    # the line. So only an expression actually written below may be remembered
    # as last_linked_expr - remembering one we never wrote would make the next
    # interaction that regenerates it a no-op, stranding the user's text on a
    # line the chain icon claims is linked.
    written = None
    if result and owned:
        # Resuming a link on a line we wrote: bring it up to date with the
        # visualizer's current state, keeping the var name.
        written = result[1]
        study_note(outcome='updated')
        commands.append(cfg.change_selected_text(expression=written,
                                                 suggested_var_name=None))
    elif result and mode == 'insert':
        written = result[1]
        study_note(outcome='inserted')
        config = (cfg.new_code_config(action, ctx, model)
                  if cfg.new_code_config else None)
        commands.append(new_code_command(result, cfg.code_imports,
                                         config=config))

    if source_expr and (result or mode == 'takeover'):
        study_note(linked=action)
        model['linked_action'] = action
        model['linked_source_expr'] = source_expr
        model['unlinked_action'] = None
        model['auto_linked_once'] = True
        model['last_linked_expr'] = written


def handle_line_changed(cfg: LinkConfig, text: str, var_and_exp, model: dict, *,
                        eval_in_scope=None) -> bool:
    """Handle a LineChanged event: take the linked line as it now stands.

    The line was rewritten behind the visualizer's back (an editor undo or
    redo), so it, not the model, says what the selection is. Adopted when it
    parses as this visualizer's own code. A line it can't read changes
    nothing -- and nothing is written either way: regenerating the line from
    the model would undo the user's undo. Returns whether it was adopted.
    """
    study_note(action='link.line-changed', outcome='none')
    owned = parse_owned_line(cfg, text, var_and_exp)
    if not owned:
        study_note(outcome='unreadable')
        return False
    adopt_linked_line(cfg, owned, var_and_exp, model, eval_in_scope=eval_in_scope)
    study_note(outcome='adopted')
    return True


# What generated code reaches outside the builtins for, and the line that puts
# it back in reach. `re.` as the module rather than the tail of a name like
# `score.`, which is why these are patterns rather than substrings.
_CODE_NEEDS = tuple(
    (re.compile(rf'(?<![\w.]){pattern}'), line) for pattern, line in (
        (r're\.', 'import re'),
        (r'np\.', 'import numpy as np'),
        (r'math\.', 'import math'),
        (r'Counter\(', 'from collections import Counter'),
        # The reads the string visualizer's Fetch menu writes, and the drop
        # providers write for a dragged file or URL. `urllib.request` names the
        # corner of the package these reach for -- a file using another one
        # imports it itself.
        (r'json\.', 'import json'),
        (r'csv\.', 'import csv'),
        (r'urllib\.request\.', 'import urllib.request'),
        (r'pd\.', 'import pandas as pd'),
    ))

# A string literal, prefix and all -- but not an f-string, whose braces hold
# code like any other. The lookbehind is what tells the two apart: an `f` ahead
# of the quote is a letter, so nothing here can start at that quote.
_STRING_LITERAL_RE = re.compile(
    r'''(?<![A-Za-z0-9_])[rRbBuU]{0,2}'''
    r'''("""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\''''
    r'''|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')''',
    re.S)


def imports_for_code(code: str) -> tuple:
    """What an expression can't run without, read off the expression itself.

    A statement about the code these visualizers write, not a rule about Python
    at large: the handful of modules their templates reach for is the whole
    list, and a name is only one of them where it stands on its own.

    Read rather than declared because an expression is composed across
    visualizers -- a table hands out a column a string cell wrote, and a line it
    writes puts that column inside a `sorted`. Only the text crosses that
    boundary, so only the text can be asked. A producer that knows its own
    needs still declares them (see PyExp); this is what catches the rest.

    String literals are skipped: the pattern a string visualizer writes into a
    call is the user's own text, and importing numpy because they searched for
    "np." would break a file that hasn't got numpy over code that ran fine.
    """
    bare = _STRING_LITERAL_RE.sub("''", code or '')
    return tuple(line for pattern, line in _CODE_NEEDS if pattern.search(bare))


# Whether the editor asked for live-only visualizers (the
# `clickacode.liveOnlyVisualizers` setting). Set by python_runner once per run, before
# any visualizer draws. Under it nothing a visualizer renders may hand code to
# the editor: the shared helpers below write no drag handles and no
# action-button expressions, and each visualizer leaves out the controls of its
# own that would write code or config (menus, boxes, buttons). Whatever only
# changes the visualizer's own view -- expanding, scrolling, focusing a nested
# value -- is still offered.
_live_only: bool = False


def set_live_only(flag: bool) -> None:
    global _live_only
    _live_only = bool(flag)


def is_live_only() -> bool:
    return _live_only


# What the current `update` call wants the study log to know about itself.
# The event alone says "MouseMove"; the code handling it knows that this move
# is dragging out a string segment, and says so here. The runner empties the
# store before each update and attaches what it finds afterwards to that
# update's `vis.update` record, so a nested visualizer's notes land on the
# parent update they ran inside.
_study_notes: Dict[str, Any] = {}


def study_note(**info: Any) -> None:
    """Attach `info` to the study log's record of the current update call.

    Keys given twice in one update keep the later value. Values should be
    JSON-encodable (strings, numbers, lists, dicts).
    """
    _study_notes.update(info)


def take_study_notes() -> Dict[str, Any]:
    """Hand back what was noted since the last take, and reset. The runner's."""
    global _study_notes
    notes = _study_notes
    _study_notes = {}
    return notes


class PyExp(NamedTuple):
    """One expression a handle offers, and what it needs to be understood.

    *imports* is what the visualizer producing the code knows it can't run
    without, declared per expression because the editor adds the imports of the
    one the user actually took -- a handle offering both `Counter(data)` and
    `min(data)` must not import Counter for the second. Whatever goes
    undeclared is read off the expression by imports_for_code, so an expression
    that reached this handle from another visualizer still says what it needs.

    *label* is what the expression reads as, for a handle whose expressions are
    different values rather than different spellings of one value ("count" and
    "matching items", say). None where the code speaks for itself.
    """
    expr: Optional[str]
    imports: Tuple[str, ...] = ()
    label: Optional[str] = None


def py_exp_attrs(exprs, *, draggable: bool = True,
                 align: str = None, attr: str = 'snc-py-exps') -> str:
    """The attributes that hand Python expressions to the editor, ready to be
    dropped into a tag (they lead with a space).

    *exprs* is one expression or several -- a string, a PyExp, or a list of
    either. Several because one thing on screen can have more than one
    reasonable reading: a tally row is both how many times a value occurs and
    which rows it occurs in. They are offered in the order given, and the first
    is the one the handle itself drags; the rest are the tooltip's to show,
    stacked under it.

    Always the same shape, a JSON list, whether there is one expression or
    five, so nothing downstream has a second form to know about. What each one
    needs imported goes with it: what its producer declared, and then whatever
    imports_for_code reads off the text that nobody declared.

    *attr* is which tooltip system picks them up -- the py-exp one by default,
    or `data-action-expr` for an action button, whose tooltip offers the same
    copy, insert and drag.

    Renders nothing without an expression, so a caller with no access path to
    offer can drop this in unconditionally -- and pass None among several for
    the one reading it hasn't got.
    """
    if _live_only:
        return ''
    if isinstance(exprs, (str, PyExp)) or exprs is None:
        exprs = [exprs]
    entries = []
    for exp in exprs:
        exp = exp if isinstance(exp, PyExp) else PyExp(exp)
        if not exp.expr:
            continue
        entry = {'expr': exp.expr}
        imports = list(exp.imports) + [line for line in imports_for_code(exp.expr)
                                       if line not in exp.imports]
        if imports:
            entry['imports'] = imports
        if exp.label:
            entry['label'] = exp.label
        entries.append(entry)
    if not entries:
        return ''
    attrs = f' {attr}="{html.escape(json.dumps(entries))}"'
    if draggable:
        attrs += ' draggable="true"'
    if align:
        attrs += f' snc-py-exp-align="{html.escape(align)}"'
    return attrs


def wrap_drag_grab(inner_html: str, var_and_exp) -> str:
    """Wrap a visualizer's whole output in a draggable snc-py-exps grab span.

    Only for visualizers with no content of their own to hover - the generic
    and static ones. A visualizer that renders its own handles (list cells,
    field chips, characters) must not do this: the outer handle would claim
    every hover inside it and show the whole value's expression instead of the
    more specific one under the cursor. Renders bare when the parent supplies
    no access-path expression via var_and_exp.
    """
    expr = var_and_exp[1] if var_and_exp else None
    if not expr or _live_only:
        return inner_html
    return (f'<span{py_exp_attrs(expr)} '
            f'class="py-exp-grab">{inner_html}</span>')


def defer_drag_grab(child_html: str, expr: str) -> str:
    """Let a parent's handle answer for a child's whole-value one, when the two
    would say the same expression.

    A parent that is a handle itself -- an aggregation cell, whose label and
    answer are one thing to drag -- still passes the expression down, because a
    child with handles of its own builds the more specific ones out of it. The
    generic visualizers, having nothing of their own to hover, wrap the whole
    answer in the same handle instead, and two handles saying the same thing is
    one too many: the inner tooltip is drawn above the answer, over the label
    that says which aggregation is being read.

    So the expression comes off the wrapper and the wrapper stays: it is what
    draws the grab cursor and the border around the value, and hovering it or
    dragging it walks up to the parent's handle -- the same expression, from the
    one place that has room to show it.

    Only the exact wrapper `wrap_drag_grab` writes for *expr* is rewritten, and
    only when it is the whole of what the child drew -- handles the child drew
    inside its own content are its own and keep their expressions.
    """
    body = whole_grab_body(child_html, expr)
    if body is None:
        return child_html
    return f'<span class="py-exp-grab">{body}'


def whole_grab_body(child_html: str, expr: str) -> 'str | None':
    """What is inside the handle a child wrapped its WHOLE self in, or None.

    The test both rewriters make: a child that self-wrapped for *expr* -- the
    generic and static visualizers, which have nothing of their own to hover --
    has a handle its parent may speak for, and anything else does not.
    """
    prefix = f'<span{py_exp_attrs(expr)} class="py-exp-grab">'
    if not expr or not child_html.startswith(prefix):
        return None
    # Where the wrapper closes, which has to be the end of what the child drew:
    # one that drew two wrapped things side by side opens and closes the same
    # way, and rewriting the first tag would speak for the last as well.
    depth = 0
    for tag in re.finditer(r'</?span\b', child_html):
        depth += 1 if tag.group() == '<span' else -1
        if depth == 0:
            if child_html[tag.start():] != '</span>':
                return None
            return child_html[len(prefix):]
    return None


# What the readings on one handle are called once there is more than one: the
# value being pointed at, and the same question asked of the whole column.
# Named only in company -- a lone expression has nothing to be told apart from,
# which is why _column_header_exps leaves a list's single reading unlabelled.
READING_ONE = 'Cell Only'
READING_LIST = 'All'


def label_readings(primary, extras) -> list:
    """The readings of one value, named so the tooltip's rows can be told apart.

    The value itself leads and is `Cell Only`; anything that already said what
    it is -- a dict column's `List` and `Dict` -- keeps its own word, and the
    rest are `All`, the same question asked of every row. Returns PyExps with everything else about them (declared
    imports) carried through.
    """
    def as_exp(e):
        return e if isinstance(e, PyExp) else PyExp(e)

    first = as_exp(primary)
    out = [first._replace(label=first.label or READING_ONE)]
    for extra in extras:
        exp = as_exp(extra)
        out.append(exp._replace(label=exp.label or READING_LIST))
    return out


def add_drag_readings(child_html: str, expr: str, extra) -> str:
    """Give a child's whole-value handle the other ways its value can be read.

    A value drawn inside a table cell is also a value every row has: the `2` of
    a tuple in a cell is `x[0][1]`, and it is `[item[1] for item in x]` read
    down the column. A column header says that second thing for the cell itself,
    but nothing says it for what a nested visualizer draws INSIDE one, so the
    parent that knows both adds it to the handle that is already there.

    Added to the child's own wrapper rather than wrapped around it: two nested
    `py-exp-grab` spans would draw two borders on one hover and the outer would
    claim the gaps. A child with handles inside its own content keeps them
    untouched -- each names a different value, all more specific than this.
    """
    body = whole_grab_body(child_html, expr) if extra else None
    if body is None:
        return child_html
    return (f'<span{py_exp_attrs(label_readings(expr, extra))} '
            f'class="py-exp-grab">{body}')


# A name no program has, standing in for a scope while a dollar expression is
# rewritten against it -- see compose_dollar_expr.
_COMPOSE_HOLDER = '_snc_outer_'


def compose_dollar_expr(inner: str, outer: str) -> str:
    """Write *inner* -- a dollar expression about some value -- against the
    expression that reaches that value from one level out.

    `$[1]` inside a cell whose column is `$['data']` is `$['data'][1]` in the
    row's own scope. Substituted through a dollar-free placeholder rather than
    directly, for the reason _dict_value_columns gives: a replacement that
    itself holds a dollar would be re-read as a scope on the next pass.
    """
    return replace_dollars_in_py_exp(inner, [_COMPOSE_HOLDER]).replace(
        _COMPOSE_HOLDER, outer)


def wrap_child_prefix(child_key: str) -> str:
    return f'<span snc-child-key="{html.escape(repr(child_key))}">'

wrap_child_suffix = '</span>'

def wrap_child_html(child_html: str, child_key: str) -> str:
    """Wrap child HTML in a span whose snc-child-key attribute holds repr(child_key).

    The TypeScript frontend reads this attribute at event-dispatch time and
    wraps the pythonEventStr in a envelope: ChildEvent(child_key, pythonEventStr).
    """
    return f"{wrap_child_prefix(child_key)}{child_html}{wrap_child_suffix}"


def route_child_event(
    event: dict,
    model: dict,
    value: Any,
    child_value_getter: Callable[[str], Any],
    get_visualizer: Callable[[Any], Any],
    var_and_exp=None,
    eval_in_scope=None,
) -> Tuple[dict, List[Any]]:
    """Unwrap a ChildEvent and dispatch to the appropriate child visualizer.

    Args:
        event: The raw event dict with pythonEventStr and eventJSON.
        model: Parent model (must have 'children' dict).
        value: The parent's value (e.g. the list or object).
        child_value_getter: Maps child_key -> child value.
        get_visualizer: The standard visualizer resolver.
        var_and_exp: (var_name | None, expression) tuple for source context.
        eval_in_scope: Evaluator for the user's code scope.

    Returns:
        (updated_model, commands) with the child's model stored back.
    """
    try:
        make_python_event = eval(event['pythonEventStr'])
    except Exception as e:
        return (model, [])

    event_json = event['eventJSON']
    msg = make_python_event(event_json) if callable(make_python_event) else make_python_event

    if not isinstance(msg, ChildEvent):
        return (model, [])

    child_key = msg.child_key
    is_mousedown = (event_json or {}).get('type') == 'mousedown'
    is_focused = model.get('focused_child') == child_key
    # Outermost first, so a note a nested visualizer makes says where it was.
    _study_notes.setdefault('childPath', []).append(child_key)

    if not is_focused:
        # Non-focused children do not receive events. The FIRST mousedown on a
        # non-focused child pins focus (mirroring the top-level click-to-expand
        # pattern); every other event (mousemove, mouseup, keystrokes, hover)
        # is dropped so that hovering across cells, or finishing a drag begun
        # in a focused sibling, doesn't accidentally yank focus.
        if is_mousedown:
            model['focused_child'] = child_key
            study_note(action='child.focus')
        else:
            study_note(action='child.dropped')
        return (model, [])

    # Focused child: dispatch the event normally. focused_child is already
    # set to child_key, so no need to re-assign at the end.
    child_value = child_value_getter(child_key)
    child_vis = get_visualizer(child_value)

    children = model.get('children', {})
    child_model = children.get(child_key)
    if child_model is None:
        child_model = child_vis.init_model(child_value, get_visualizer,
                                           eval_in_scope=eval_in_scope)

    # The child's own update overwrites this with what it did.
    study_note(action='child.route')
    inner_event = {'pythonEventStr': msg.py_ev_str, 'eventJSON': event_json}
    new_child_model, commands = child_vis.update(
        inner_event, var_and_exp, child_model, child_value, get_visualizer,
        eval_in_scope=eval_in_scope,
    )

    children[child_key] = new_child_model
    model['children'] = children
    return (model, commands)


def aggregate_handled_keys(
    children_models: Dict[str, Any],
    own_keys: List[str] | None = None,
) -> List[str]:
    """Compute the union of handledKeys from all child models plus parent's own keys.

    Only reads one level deep; nested keys propagate because each child already aggregates its own descendants.
    """
    seen = set()
    result: List[str] = []

    for key in (own_keys or []):
        if key not in seen:
            seen.add(key)
            result.append(key)

    for child_model in children_models.values():
        if not isinstance(child_model, dict):
            continue
        for key in child_model.get('handledKeys', []):
            if key not in seen:
                seen.add(key)
                result.append(key)

    return result
