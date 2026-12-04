"""For loop visualizer for Sculpt-n-Code.

When a `for` loop finishes, the runner logs a ForLoopTable on its last line:
a row per iteration, a column per value the loop computed. It logs one with
no rows there as the loop starts too, so a loop that never finishes still
shows its columns. The editor shows it
in place of the loop's body while the cursor is outside the loop, so a loop
reads as what it did rather than as one iteration of it.

    itr | element | count += 1
    0   | 1       | 1
    1   | 2       | 2

**A `while` loop has the same table** (ForLoopTable.keyword says which). It
binds no names, so its columns are only its body's statements, and what reads
the names a `for` binds -- renaming them, Edit Iterable, a row's Skip and Stop
-- has nothing to read. Filter is off: its `continue` at the top of the body
would skip whatever brings the loop to its end, and the loop would never end.

**The (+) opens the menu a table's does.** Add Column, then a box per name
the loop binds, then Show all and Hide all over a box per line of its body --
the shape of a table's, whose row columns are what every table has and whose
fields are what this one's rows turned out to hold. A loop's columns are code,
though, so a box only shows or hides a column of the table, by its label;
Remove, in the column's menu, is what deletes the line. Like a table's, the menu stays open as boxes are
ticked, and a click anywhere else puts it away.

**Add Column adds a column of the user's own.** It opens a box at the end of
the header row, as a table's does. A loop's column is a line of its
body rather than a table's view of its rows, so what is typed is a statement --
`doubled = element * 2` -- and Enter writes it at the end of the body, where the
next run draws it as the last column. That code lands away from the line this
visualizer sits on, so it goes out as InsertLines rather than a NewCode tuple.
An expression alone -- `element * 2`, `word.upper()` -- leaves its value in no
name for a column to show, so Enter writes it as `result = ...` (`result2`, ...
when the loop has one); a method called on a name that can change
(`arr2.append(x)`) and a `print` are written as typed.
Leaving the box closes it unwritten: a table's column box writes on blur, but
that is a view, and this is code. The (+) is a bar beside the table, as a
table's is, except that a table only draws its own once it is focused, and this
one draws it either way. A body that is only a `pass` -- a loop as written new,
or one whose last column was removed -- has nothing in it yet, so the first
line written into it, by the box or anything else, goes over the pass.

**A column is edited through its header.** Double-clicking a statement's
header opens the same box over it, holding the statement; Enter writes what it
then holds over the statement's lines. A bound name's header opens on its
name; Enter renames its binding and the reads it reaches, including after the
loop until an unconditional rebinding. Shadowing parameters and comprehension
targets keep their names; closures follow the rename. An ambiguous rebinding,
prior binding, dynamic scope or a name already used leaves the box open.
Edit Iterable in that name's menu opens the same box after `in`, and Enter
replaces only the expression, keeping the rest of the header as written. A branch's header opens the
same box with its keyword beside the condition as written in the source;
Enter replaces only that condition, keeping its colon, comment and any body
on the same line. An else has no condition to edit.

**A header underlines what its column shows.** A statement is not a value:
`arr2.append(x)` shows arr2 after the call, `total += x` shows total. The
underlined part is the start of the label (see ForLoopColumn.underline).

**The init row is where an accumulator starts.** It is always drawn, above the
first iteration, blank under a column that isn't one. A column whose statement
reads the value the iteration before left -- `total += x`, `arr2.append(x)` --
has a cell there: the value before the loop, or a `set…` when
there is none, which is why the loop died. Double-clicking it opens the box on
that value; Enter writes `name = value` over the line that set it right before
the loop, or as a new line above the loop when nothing there did. A column
added with the (+) that turns out to need one opens that box by itself once it
is back.

**A column's ▾ opens a table's column menu**, held open by the model as a
table's is (`col_menu`, and `submenu` for the one flying out of it), and put
away by a click anywhere else. What it does to a loop is write loop code:

- Remove deletes the statement, leaving a `pass` when nothing else would be
  left in the body. Insert Left / Right open the box beside the column, and
  Enter writes the line before or after its statement -- right of a name the
  loop binds is the top of the body, and there is nothing left of one.
- Group By opens the box on a name for a dict; Enter writes `name = {}` above
  the loop and `name.setdefault(subject, []).append(item)` at the end of its
  body, `item` being the names the loop binds.
- Change Type ticks a type to wrap a plain assignment's value in it (and
  unticking unwraps it); beside each, a button writes `subject_int =
  int(subject)` beside the column.
- Compute previews the table's catalog of answers off the column's values, and
  a tick keeps one under the table, as a table's does. Sum, Min and Max, and
  the Unique and Tally rows, also write what builds the answer up as the loop
  runs: a name set above it, and a line at the end of its body. The boxes in
  an answer's question are editable in the menu and under the table, as a
  table's are; each answer has its own visualizer, a label to edit and a ✕
  to take it away. Min Item and Max Item answer with the names the loop binds
  -- a tuple of several -- as Group By's item does.
- Collect into List opens the box on a name for the list, and Enter writes
  `name = []` above the loop and `name.append(subject)` at the end of its
  body, which comes back as a column of its own, starting from []. A column
  that changes its name in place has one object in every row, so it offers
  none.
- Join flies out the separators it can put between the column's values --
  none, a newline, or one typed into its box, as it reads -- and picking one
  opens the box on a name for the string. Enter writes `name_parts = []`
  above the loop, `name_parts.append(subject)` where Collect into List would
  (`str(subject)` unless every value was a string already), and
  `name = sep.join(name_parts)` after the loop. It goes where Collect does.

**Lists spread down as a table's do.** Expand list items into rows, in the
column's menu, spreads its elements into rows; Collapse lists to single cells
puts them back. The table's row model supplies dotted child keys, zipped and
padded lists, and span starts at every depth. Subcolumns reads the elements,
and each iteration stays together through paging, sorting and searching.
The loop keeps the stars among its subcolumns, whose tree is the table's
column-map shape. Like the table, only lists spread, to MAX_SPLAT_DEPTH.
An element column cannot sort or search iterations or tick a tally value.
Its compute answers still read the elements; it has no name in the loop's
body, so code-writing compute buttons and cell previews are off there.
The footer's writing buttons and Pick are off while lists are spread: their
loop code builds answers per iteration, not per element. Tally values and
counts drag out as literals. There is no iteration-list expression in the
user's program to drag a live Counter or count query out against.

**Searching, sorting and tallying are views, as a table's are.** The footer's
search box takes a table's search -- dollars, row indices and slices, values
and predicate functions -- with $ reading the names the loop binds (a tuple
of several), and $i the iteration number. A condition over the loop's names
(`score > 5`) still reads each row's values bound to them; the iterations it
holds for are marked and the rest
dimmed, and 1st keeps only the first. The box and column search rows fill
each other in as a table's do. A column's menu opens with a search row
of its own, its value compared against what is typed, composed with the
searches before it; its tally, at the menu's foot, is the table's -- ticking
values writes them into that row as a table's does. Sort draws the iterations
in a column's order, still numbered by when they ran. Changing the search
writes no code: a loop's iterations are not a list to filter, and all of it
reads the values the runner copied, so a loop still running has none to
search. Enter in a column's search row is what writes it: the search, as the
footer's buttons would test it, becomes `if condition:` at the end of the
body holding a pass, which opens in the box once it is back, as Add If's
does -- and the search, code now, is cleared. The tally's Filter is the
footer's, beside the ticks that make the search it writes.

**A cell is its value's own visualizer**, as a table's is: small until a
press focuses it (then routed its events, as a ChildEvent keyed by row and
column), nested so a table in one draws as its repr, and saving its own
config under its column's slot in the header's comment (see below), as a
table's cell does under its column's. Only the page of rows
being drawn is visualized. A child's preview is a phantom column, as a
table's is, after its source column (after the parent for a sub-column).
A press on its header or a cell keeps it as `result = ...` (`result2`, ...)
beside the source's statement, in its branch; a bound name writes at the top
of the body. Moving focus to another cell or pressing elsewhere puts it away.
A column with no subject has no expression to write, so has no preview.
A value exceeding the runner’s snapshot budget
shows a labeled preview instead; it has no recorded value for interactions.
Subcolumns, in a column's menu, spreads its values'
fields into columns of their own under its header, as a table's does: a view,
so nothing is written. Each is a full column: its own search, sort, tally,
compute answers and Subcolumns menu, and its expression edited on a
double-click. Its dollars read its parent's value, and the pick tool hands
that expression over against the parent's subject. Hide puts it away; a
derived value has no statement to remove, insert beside or change the type of.

**What a table writes about its rows, a loop writes as loop code.** The
footer's buttons -- Count, Extract, Filter, Any, All -- turn the search into
a name set above the loop and a line at the end of its body building it up
(Filter: a `continue` at the top); an index search adds a counter at the
top of the body, before any continue. A search on the whole collection ($$),
or a broadcast slice or collection of ranges, has no loop code form, so its
buttons are disabled. Pick draws a table's before/match/after bands around
the first matching iteration, or whole columns with no search, including itr.
Its picked region ids and dollar expression are a table's; Extract collects
them with no search, and Filter builds the picked answer with one. Count,
Any and All are off while picking, as a table's are. A pick on an in-place
accumulator, or a body that can break, continue, return or raise past the
step, leaves its writing buttons off rather than collecting the wrong cells.
An iteration's ▾ writes
`if score == 9: continue` or `break`
at the top of the body, or its cells as a dict after the loop. A header hands
over the name its column shows. Not the table's chain link: what a loop's
buttons write lands in two places, and a link is one line under the
visualizer's own.

**While the loop runs, the rows of last time.** The table logged as the loop
starts has none of its own yet, and the finished one replaces it a moment
later. Drawn empty, it would shrink and regrow the table on every run -- every
key typed in its box -- and move everything under it with it. So a finished
table leaves its rows in the model, and the running one draws them, matched to
its columns by label. Events that need recorded values -- cells, row actions,
tally selections, and submitting a bare method call -- wait for the finished
table. Other controls update the running table and carry their model forward.
After a value-dependent table action, queued controls wait with it to preserve
their order. A run that never finishes leaves those events unanswered.

**A loop that hasn't ended sends its rows so far.** One still going a moment
after it started -- a slow one, or one that never ends -- has the runner send
its table again every so often, still running, with the rows it has: the
last is the iteration it is in, marked as such. Once it is past the rows a
table keeps, it is sent once more and no longer: the count under it says only
that there are more. A note under a running table says it is still running,
and whose rows these are. Its rows are only drawn: the controls that need
values wait for the finished table as before, and they are never remembered
as the loop's rows of last time.

**Focused by a click, as a table is.** The table only shows while the cursor
is outside the loop, so a press on it pins focus to the table itself and the
editor keeps the loop collapsed (see collapsedForLoops in snc.ts); the cursor
going into the loop's code is what opens it. Focused, it is drawn as a focused
table is -- a taller pane, and the rest of a table's chrome. Its expanded
flag and expand bar are a table's too: ENABLE_AUTO_EXPAND currently opens
focused panes automatically and hides the bar; with it off, the bar lifts
the ceiling even in the unfocused preview. Unfocused, the
(+), the headers, the init cells and the menus still work without spending
the press on focus: they are snc-unfocused-clickable. The box takes the
keyboard as it opens, for the same reason.

**A page of rows at a time.** Fifty, then the last three, with a row between
that loads the next fifty -- a table's paging. Columns drag wider by their
header's right edge, the width kept by label in the model and saved on the
header (see below). A statement's
⣿ moves its source lines onto another statement, before it from later and
after it from earlier, as a table's column does. Its AST line span moves
verbatim, including inline comments and comments inside it; adjacent comment
lines stay. Moving into or out of a branch reindents the lines, opens a
one-line branch out first, and leaves a pass in an emptied body or replaces
one holding the destination's place. Bound names, conditions, subcolumns,
phantoms and folded chains have no statement handle. Statements sharing a
physical line, one-line loops and repeated labels have none either: each
handle has to name one statement.

**An `if` is a group of columns.** Each branch of a chain heads the columns
in it -- its condition, its statements, the chains inside it -- a header row
per level of nesting, and a column in no branch reaches down past them all:

    itr | x |        if x % 2 == 0         | elif x > 4 |    else
        |   | cond | evens.append(x) | tag | cond | tag  | total += x
    0   | 3 | False| ///////////////////// | False| //// | 3
    1   | 8 | True | [8]             | 'even' | ////////////////////

A condition's header just says `cond`, the branch's reading the condition.
A cell in a branch the iteration didn't take is hatched and empty, which an
iteration that never got that far (a break, a raise) is not: that is an em
dash, as anywhere. Lines down the table mark where a chain starts and ends.
A condition has no line of its own, so its menu keeps only what reads its
values, and Insert Right, which writes at the top of its branch.

**A loop in the body is a column too** -- directly in it, or in a branch.
Its header reads as the loop's does (`for x in l`, `while n`), and its cell
in each iteration is that loop's own table for the iteration: its headers,
its init row and a row per inner iteration, drawn inside the outer row, the
outer row's other cells beside the middle of it. A loop inside that one
nests again. The runner keeps every iteration's inner table, whichever one
the editor has pinned. Double-clicking its header opens the box on the
loop's header as written; Enter writes what it holds over it, keeping its
colon, comment and body, and a `for` whose one name changes takes the reads
of it in its body along -- as renaming its name in its own table, opened
full, does. Either stays open when the block around the loop names it
anywhere else, which would read the loop's last value. A header binding a
name the loop's scope already has -- reading another loop's name over --
stays open. While the inner loop is still going, the row the outer loop is
in says how many iterations it has run so far (see the runner's
_running_in_loop_around), so a while that runs long or never ends shows it. Its menu has Remove,
Insert Left and Right, as a statement's, and Add Column Inside; the (+)
beside each inner table opens the same box at the end of that table's
header row. Enter writes the line at the end of the inner loop's body (over
its pass when that is all there is; a loop written on one line opens out
first), an expression alone kept in a name as
the outer (+) keeps one. It has no ⣿, and the inner table's cells are only
read.

**A nested table is compact until double-clicked.** Compact, it draws its
first NESTED_ROWS rows and says how many more there are -- every row, in
every row of the table around it, would be thousands -- and offers the
basics: a statement's header is edited on a double-click, in the box over
it, and taken out by the ✕ that shows on hover (leaving a pass when it was
all there was); its (+) and its init cells are as above. Double-clicking it
anywhere else opens it as a full table: the loop's own visualizer, focused
in its cell as any cell's visualizer is -- every menu, the search, the tally,
compute, row actions -- its events routed to it and the code it writes
written. It saves its view under the loop column's slot, as a cell's
visualizer does. A press anywhere else puts it back to compact.

**An accumulator in a nested loop starts at a level.** `count2 = 0` above
the outermost loop is one count across everything; above a loop inside it,
the count starts over each iteration of the loop around that. A nested
table's init cell shows where this run of the loop started (`set…` when
nothing sets it, which is why the run died); double-clicked, it opens the
box on the value, and under it a chip per level -- `once`, `each item`, ...
-- the one it is set at now lit, or `once` when it isn't set. Enter writes
`name = value` right above the loop of the level picked (over the line
setting it there, if one does), and takes out the line it started from
before when that was at another level. A line written through a nested
table's (+) that comes back an accumulator with nothing to start from opens
the box by itself. The inner loop's own table -- opened full in its row, or
drawn alone -- has the same chips under its init box: the levels are read
off the program, every loop around it up to its function's or the module's
edge (see _loop_levels). A loop in no other has one level, and its box sets
the value right above it, as it always has.

**Add For Loop, in the (+) menu, writes a loop into the body.** Its box
reads `for [x in xs]` at the end of the header row; Enter writes the loop at
the end of the body holding a `pass` (over the body's own pass when that is
all there is), and it comes back as a loop column, whose inner tables' (+)
writes over that pass. One that doesn't parse, or binds a name the loop's
scope already has, stays open.

**A loop a cell writes binds names of its own.** A list cell's Loop writes
`for item in <the cell's name>:`; when the loop's scope has the name already
-- the cell being `item` -- it is stepped past (`item2`), and so are the
reads of it under the header, so the inner loop doesn't read the outer's
name over.

**A loop column collapses as a chain folds.** Its menu's Collapse draws
each iteration's cell as a line saying what the inner loop did -- how many
times it ran, or the iteration it broke at, then the last value of each
name it sets that outlives it: one carried from an iteration to the next,
one read outside the loop, or one nothing reads yet -- not its scratch, a
name only read inside it, nor its own variable unless read outside it
(`2 iterations · total = 3`, `broke at 1 · found = 2`), the first three,
values cut short. Both are left off when some iterations have no row to
read them from. In place of its table, and Expand draws the tables again. Double-clicked,
a collapsed cell still opens the table full. A view, kept by the loop's
line in the model and saved as `folded` on its column's slot on the
header, so it works live-only too; a loop starts expanded.

**A chain's ▾ opens its menu.** The ▾ on its `if` -- or on the chain,
folded -- opens Collapse (or Expand), Add Elif, Add Else and Remove, which
takes out the whole chain (leaving a `pass` when nothing else would be left
in its block). The ▾ on an `elif` or `else` only has Remove, taking out that
branch and its lines. An `elif` drags by its ⣿, as a table's column does,
onto another conditional branch of its chain -- never the `else`, which is
always last -- to be tested in that one's place, before it when coming from
later and after it from earlier. The branches are rewritten from the loop's
own lines, which the table carries, whichever ends up first becoming the
`if`. Collapse folds the
whole of it -- every branch, every chain inside -- into a column saying which
branch each iteration took (`if`, the `elif`'s header, `else`; a dash when
none did), and Expand unfolds it again. A chain directly in the loop's body
starts unfolded and one inside a branch folded, so nesting costs a header
row only when asked for. A folded header can edit its condition when the
chain has just one conditional branch; several conditions have no one to edit.
Folding is a view, kept by the chain's line in the
model and saved on its `if`'s slot on the header, so it works live-only too.
A folded chain's init cell is where each accumulator in it starts.

**Its view is saved on the loop's header**, in the `#%click` comment a
table saves its own in (see "Saved view" below): what a table saves -- a
column's width, its compute answers, its sub-columns with their stars, a
cell's own visualizer's config -- and, as a loop's own, the columns hidden
and the chains folded or unfolded. Not on the line the table is logged on:
the last line of the body is wherever the table last wrote a line, and the
header is where none of its writing goes, so it stays put; a rename or Edit
Iterable rewrites the header around the comment. The names the loop binds,
logged on the header too, are the table's columns, and read and save their
config under their column's slot, as its cells do. A save goes out once,
from whichever of the two tables answered what changed the view; the rows
of last time are not part of it. A line written over through the table --
its box, Change Type, a rename, a condition -- takes its view to the label
it comes back under; one edited in the editor leaves its view behind, and
the next save drops it. A table opened fresh -- a reload, or a body whose
last line moved -- opens on the saved view, passing over what no longer fits.

**Branches are written from the table.** Add If, in the (+) menu, opens a box
reading `if [condition]` at the end of the header row; Enter writes the `if`
at the end of the body. Add Elif opens an `elif [condition]` box where the
branch will be drawn -- after the chain's last but its `else` -- unfolding the
chain to show it; Enter writes it there. Add Else, offered while the chain has
none, writes one at its end. A condition that doesn't parse leaves its box
open. Each new branch holds a `pass`, which the runner draws as a muted
column showing nothing (a branch with no column of its own gets its first
line so, and is drawn all the same). So is a guard -- `if cond: continue`,
as an iteration's menu writes it -- whose continue (or break) is marked in the
iterations it ended, and which can be changed as any branch can; written on
one line, it opens out into a block before anything is written into it, so
the `if` sharing the line survives. Once the loop comes back with the new
branch, its pass opens in the box by itself, saying when the branch runs, so
what it runs is the next thing typed; double-clicking a pass, or inserting
beside it, writes over it too.

Sorts before `z_object_visualizer` (which claims everything) so that the table
reaches it rather than being shown as a dataclass's fields.
"""

import ast
import builtins
import collections
import functools
import html
import io
import json
import keyword
import math
import re
import textwrap
import tokenize
import types
from dataclasses import dataclass, replace
from typing import Any, List, Optional, Tuple

from table_visualizer import (SplatColumnClick, UnsplatColumnClick, ExpandToggle,
                              _rows as _table_rows, _rows_are_lists, _split_splat,
                              _default_columns, _slots_from_columns, _sub_columns_from_entries,
                              _config_from_slot, save_columns_config)
from visualizer_utils import ENABLE_AUTO_EXPAND, render_expand_toggle, py_exp_attrs

from table_visualizer import (PickToggle, _build_pick_expr, _pick_bands_by_column,
                               _pick_shared_range, _parse_pick_region_id, PICK_BANDS,
                               _pick_band_for_row,
                               _render_pick_region as _table_pick_region,
                               _search_context_for, _get_matching_indices, _search_as_predicate,
                               _UNEVALUABLE, decompose_search, compose_column_searches,
                               COLUMN_SEARCH_COMPOSE, COLUMN_SEARCH_OPS, CONVERT_TYPES, NO_THING,
                               DeselectChildren, PhantomColumnCommit, _phantom, _drop_phantom, _set_phantom,
                               _drawn_columns, _phantom_scope, _render_column_header, _reads_field,
                               MAX_SPLAT_DEPTH, _rename_column_children,
                               ComputeHoleInput, ComputeExprInput, ComputeExprKeyDown,
                               ComputeToggle as TableComputeToggle, _agg_holes, _agg_set_hole,
                               _agg_is_row, _agg_child_key, _parse_agg_child_key,
                               _agg_label_html, _agg_remove_x_html, _render_agg_answer,
                               _compute_rows, _compute_free_rows, _compute_expr_event,
                               _compute_hole_event, _agg_hole_tooltip,
                               _box_name, _ordered_computes, _drop_agg_children,
                               TALLY_COUNT_EXTREME_OPS, TALLY_COUNT_OPS, TALLY_SORTS, _TALLY_NOTES,
                               _TOOL_TOOLBAR_TOOLS, _agg_answer_html,
                               _agg_value, _compose_sub, _leaf_columns, _column_search_value_label, _get_all_possible_columns, _in_tally_order,
                               _tally, _tally_count_op,
                               _tally_count_op_label, _tally_extreme, _tally_lists, _tally_rows, _tally_selection,
                               _tally_literal, _tally_shown, _tally_sort, _tally_sort_label)
from visualizer_utils import (CHILD_SOURCE_BINDER, EXPANDED_PANE_MAX_HEIGHT, ICONS, NO_VALUE, FOR_TABLE_TOO_LARGE, AddImports, ChildEvent,
                              ForLoopColumn, ForLoopTable, InsertLines, Phantom, ReplaceLines, aggregate_handled_keys,
                              call_with_supported_kwargs, child_nesting_kwargs, error_html, eval_dollar_expr,
                              replace_dollars_in_py_exp,
                              is_live_only, is_new_code, nest_generated_expr, parse_slots, peek_line_config,
                              py_exp_attrs,
                              imports_for_code, render_tool_toolbar, route_child_event, truncate_repr, with_pass_body, opens_block, wrap_child_prefix,
                              wrap_child_suffix)


@dataclass(frozen=True)
class AddMenuToggle:
    """A press on the (+): open its menu, or put it away."""


@dataclass(frozen=True)
class AddMenuDismiss:
    """A press outside the open (+) menu: put it away."""


@dataclass(frozen=True)
class AddColumnClick:
    """Add Column, in the (+) menu: open the box a column is written in."""


@dataclass(frozen=True)
class ColumnToggle:
    """The box of the column labeled `label`, in the (+) menu: hide it, or
    show it again."""
    label: str


@dataclass(frozen=True)
class ColumnShowAll:
    """Show all, in the (+) menu: every line of the body gets its column back."""


@dataclass(frozen=True)
class ColumnHideAll:
    """Hide all, in the (+) menu: every line of the body's column goes, and the
    names the loop binds stay."""


@dataclass(frozen=True)
class ColumnClick:
    """A press on the header of column `col`, labeled `label` when it was
    drawn; a double-click opens the box over it."""
    col: int
    label: str
    iterable: bool = False


@dataclass(frozen=True)
class DeleteColumnClick:
    """A press on the x of column `col`, labeled `label` when it was drawn."""
    col: int
    label: str


@dataclass(frozen=True)
class InitCellClick:
    """A press on the init cell of column `col`, labeled `label` when it was
    drawn; a double-click opens the box setting where it starts."""
    col: int
    label: str


@dataclass(frozen=True)
class CollectClick:
    """Collect into List, in the menu of column `col`, labeled `label` when it
    was drawn: open the box naming the list."""
    col: int
    label: str


@dataclass(frozen=True)
class JoinClick:
    """A separator in the Join submenu of column `col`, labeled `label` when
    it was drawn: open the box naming the string its values are joined into,
    with `sep` between them."""
    col: int
    label: str
    sep: str


@dataclass(frozen=True)
class JoinSepInput:
    """The Join submenu's own box, of the column labeled `label`, now holds
    `value`: a separator, as it reads."""
    label: str
    value: str


@dataclass(frozen=True)
class JoinSepKeyDown:
    """A key in the Join submenu's box: Enter picks what it holds as the
    separator, as a separator listed above it is picked."""
    col: int
    label: str


@dataclass(frozen=True)
class ColumnResize:
    """The column labeled `label` was dragged to `width` pixels. The width
    comes first: the editor writes it over the `width=0` it was drawn with."""
    width: Any
    label: str


@dataclass(frozen=True)
class LoadMoreRows:
    """The row standing in for the iterations not drawn: draw another page."""


@dataclass(frozen=True)
class ColumnMenuToggle:
    """A press on the ▾ of the column labeled `label`: open its menu, or put
    it away."""
    label: str


@dataclass(frozen=True)
class ColumnMenuDismiss:
    """A press outside the open column menu: put it away."""


@dataclass(frozen=True)
class SubmenuToggle:
    """A press on a row of the column menu that opens a submenu (`compute`,
    `convert`): open it, or put it away."""
    submenu: str


@dataclass(frozen=True)
class SubmenuDwell:
    """The pointer came to rest on a row of the column menu: open the
    submenu it has, or put away the open one when it has none (None)."""
    submenu: Optional[str]


@dataclass(frozen=True)
class InsertColumnClick:
    """Insert Left or Right, in the menu of column `col`: open the box, beside
    it, that writes a line before or after its statement."""
    col: int
    label: str
    after: bool


@dataclass(frozen=True)
class GroupByClick:
    """Group By, in the menu of column `col`: open the box naming the dict the
    loop's iterations are grouped into by the column's value."""
    col: int
    label: str


@dataclass(frozen=True)
class ConvertToggle:
    """A type ticked in the Change Type submenu of column `col`: its
    assignment reads its value as `to`, or stops reading it as one."""
    col: int
    label: str
    to: str


@dataclass(frozen=True)
class ConvertColumnClick:
    """A type's new-column button in the Change Type submenu: a line beside the
    column's that reads its value as `to`."""
    col: int
    label: str
    to: str


@dataclass(frozen=True)
class ComputeToggle:
    """An answer ticked in the Compute submenu of the column labeled `label`:
    keep it under the table, or stop."""
    label: str
    template: str


@dataclass(frozen=True)
class ComputeFreeInput:
    """The Compute submenu's own box, for an answer of the user's, now holds
    `value`."""
    label: str
    value: str


@dataclass(frozen=True)
class ComputeCodeClick:
    """A Compute row that writes code: what builds the answer up as the loop
    runs (`unique`, `tally`, `sum`, `min`, `max`)."""
    col: int
    label: str
    kind: str


@dataclass(frozen=True)
class SearchBoxInput:
    """The footer's search box now holds `value`: a condition over the loop's
    names, marking the iterations it holds for."""
    value: str


@dataclass(frozen=True)
class FirstMatchToggle:
    """The 1st beside the search box: mark only the first match, or every one."""


@dataclass(frozen=True)
class ColumnSearchInput:
    """The search row atop the menu of the column labeled `label` now holds
    `value`, what the column's value is compared against."""
    label: str
    value: str


@dataclass(frozen=True)
class ColumnSearchOpSelect:
    """The comparison a column's search makes."""
    label: str
    op: str


@dataclass(frozen=True)
class ColumnSearchComposeSelect:
    """How a column's search goes with the searches before it."""
    label: str
    compose: str


@dataclass(frozen=True)
class ColumnSearchKeyDown:
    """A key in the search row atop the menu of the column labeled `label`:
    Enter writes the search as an `if` at the end of the body, Escape walks
    out of the menu a level at a time."""
    label: str


@dataclass(frozen=True)
class SortToggle:
    """Ascending or Descending, in the Sort submenu of the column labeled
    `label`: draw the iterations in that order, or in the loop's again."""
    label: str
    direction: str


@dataclass(frozen=True)
class TallyItemToggle:
    """A value in a column's tally: search for it too, or stop."""
    label: str
    literal: str


@dataclass(frozen=True)
class TallySelectAll:
    """All, in a column's tally: search for every value it shows."""
    label: str


@dataclass(frozen=True)
class TallySelectNone:
    """None, in a column's tally: search for none of the values it shows."""
    label: str


@dataclass(frozen=True)
class TallyExcludeToggle:
    """Exclude, in a column's tally: search for everything but its values."""
    label: str


@dataclass(frozen=True)
class TallyFilterInput:
    """The tally's own box now holds `value`: only values reading so are shown."""
    label: str
    value: str


@dataclass(frozen=True)
class TallyCountFilterInput:
    """The tally's count box now holds `value`: only values with so many
    iterations are shown."""
    label: str
    value: str


@dataclass(frozen=True)
class TallyCountOpSelect:
    """How the tally's count box compares."""
    label: str
    op: str


@dataclass(frozen=True)
class TallySortSelect:
    """The order the tally lists its values in."""
    sort: str


@dataclass(frozen=True)
class SubcolToggle:
    """A field ticked in the Subcolumns submenu of the column labeled `label`:
    spread it into a column of its own under the column's header, or stop."""
    label: str
    expr: str


@dataclass(frozen=True)
class SubcolShowAll:
    """Show all, in the Subcolumns submenu: every field the values have."""
    label: str


@dataclass(frozen=True)
class SubcolHideAll:
    """Hide all, in the Subcolumns submenu: none of them."""
    label: str


@dataclass(frozen=True)
class SubcolExprInput:
    """The Subcolumns submenu's own box, for a sub-column of the user's, now
    holds `value`: an expression in `$`, the column's value."""
    label: str
    value: str


@dataclass(frozen=True)
class ActionButtonClick:
    """A button in the footer: write what it names about the iterations the
    search holds for (`count`, `extract`, `filter`, `any`, `all`)."""
    action: str


@dataclass(frozen=True)
class RowMenuToggle:
    """The ▾ on iteration `row`'s number: open its menu, or put it away."""
    row: int


@dataclass(frozen=True)
class RowActionClick:
    """A row of iteration `row`'s menu: skip iterations like it, stop at the
    first, or write its cells after the loop (`skip`, `stop`, `extract`)."""
    row: int
    action: str


@dataclass(frozen=True)
class ToolSelect:
    """A tool in the corner's toolbar: `normal`, or `pick`."""
    tool: str


@dataclass(frozen=True)
class ChainToggle:
    """Collapse (or Expand), in an `if` chain's menu: folds the chain
    starting on line `chain` into one column, or unfolds it."""
    chain: int


@dataclass(frozen=True)
class LoopToggle:
    """Collapse (or Expand), in a loop column's menu: draws each cell of the
    loop starting on line `line` as a line saying what it did, in place of
    its table, or as its table again."""
    line: int


@dataclass(frozen=True)
class ChainMenuToggle:
    """The ▾ on branch `branch` of the `if` chain starting on line `chain`:
    open its menu, or put it away."""
    chain: int
    branch: int = 0


@dataclass(frozen=True)
class RemoveBranchClick:
    """Remove, in the menu of branch `branch` of the chain starting on line
    `chain`: delete an `elif` or `else` with its lines, or -- the `if` -- the
    whole chain."""
    chain: int
    branch: int


@dataclass(frozen=True)
class BranchDrop:
    """An `elif` -- branch `branch` of the chain starting on line `chain` --
    dragged by its ⣿ and let go on the `after` side of branch `onto`'s
    header: it is tested there. The editor follows the drag itself (see
    _reorder_handle), so this is the one event a drag sends."""
    chain: int
    branch: int
    onto: int
    after: bool


@dataclass(frozen=True)
class ColumnDrop:
    """The statement column labeled `col`, dragged by its ⣿ and let go on the
    `after` side of `onto`: another statement's column, by its label; a
    condition, by its label, for the first line of its branch; or a whole `if`
    chain, by its first line. The editor follows the drag itself (see
    _reorder_handle), so this is the one event a drag sends."""
    col: str
    onto: Any
    after: bool


@dataclass(frozen=True)
class AddIfClick:
    """Add If, in the (+) menu: open the box an `if`'s condition is written in."""


@dataclass(frozen=True)
class AddLoopClick:
    """Add For Loop, in the (+) menu: open the box a loop's header is written in."""


@dataclass(frozen=True)
class AddElifClick:
    """Add Elif, in the menu of the chain starting on line `chain`: open the
    box the new branch's condition is written in."""
    chain: int


@dataclass(frozen=True)
class AddElseClick:
    """Add Else, in the menu of the chain starting on line `chain`: write an
    `else` at its end."""
    chain: int


@dataclass(frozen=True)
class AddInnerColumnClick:
    """The (+) beside a loop's table nested in a row -- `row`, a path of row
    numbers down through the tables it is nested in -- or Add Column Inside,
    in the menu of its column (`row` None): open the box a line at the end of
    the loop on line `line`'s body is written in."""
    line: int
    row: Optional[str] = None


@dataclass(frozen=True)
class NestedTableOpen:
    """A press on the nested table in row `row` of the loop column labeled
    `label`, anywhere nothing else in it takes: a double-click opens it as a
    full table, the loop's own visualizer focused in its cell."""
    row: str
    label: str


@dataclass(frozen=True)
class NestedColumnClick:
    """A press on the header of column `col`, labeled `label`, of the table of
    the loop on line `line` nested in row `row` (see AddInnerColumnClick): a
    double-click opens the box over it."""
    line: int
    row: str
    col: int
    label: str


@dataclass(frozen=True)
class NestedDeleteColumnClick:
    """The ✕ on that header: take out the line the column is."""
    line: int
    row: str
    col: int
    label: str


@dataclass(frozen=True)
class InnerInitCellClick:
    """A press on the init cell of the column labeled `label` -- a statement
    building up `name` -- in the table of the loop on line `line` nested in
    row `row` (see AddInnerColumnClick): a double-click opens the box setting
    where it starts."""
    line: int
    row: str
    label: str
    name: str


@dataclass(frozen=True)
class InitLevelSelect:
    """A level under the box setting where a nested loop's accumulator
    starts: set it right above the loop whose header is on line `level`."""
    level: int


@dataclass(frozen=True)
class ColumnInput:
    """The column box now holds `value`."""
    value: str


@dataclass(frozen=True)
class ColumnKeyDown:
    """A key in the column box: Enter or Tab writes it, Escape closes it."""


@dataclass(frozen=True)
class ColumnInputBlur:
    """The column box lost the keyboard: it closes, unwritten."""


# A page of rows at a time, and the last few always, as a table draws them.
ROWS_PER_PAGE = 50

# The rows a nested table draws compact, in each row of the table it is in:
# every one, down every row, would be thousands. Opened full, it pages.
NESTED_ROWS = 10
TAIL_ROWS = 3

# How tall the pane gets: a table's, on a line that isn't focused and on one
# that is.
SMALL_MAX_HEIGHT = 212


# What separates the parts of a cell's child key -- its row and its column --
# and a sub-column from the column it is spread out of.
CELL_KEY_SEP = '\x00'
SUBCOL_SEP = '\x01'
# What tells apart columns whose lines read the same (see _distinct_labels).
REPEAT_SEP = '\x02'

# The keys the table answers itself, before any its cells' visualizers do.
OWN_KEYS = ['Enter', 'Escape', 'Tab']

# How wide a cell's own visualizer may draw.
CELL_MAX_WIDTH = 400


def can_visualize(value):
    return isinstance(value, ForLoopTable)


def _distinct_labels(value: ForLoopTable) -> ForLoopTable:
    """The table with no two columns under one label. A column is known by its
    label -- its view, its events, its slot in the saved comment -- and two
    lines of the body can read the same (`n += 1` twice). The second and on
    are labeled `n += 1` REPEAT_SEP `2`, ..., which their headers and boxes
    read without (see _text); the first keeps its own, so a view saved before
    there was a second stays with it."""
    seen = {}
    columns = []
    for column in value.columns:
        seen[column.label] = seen.get(column.label, 0) + 1
        repeat = seen[column.label]
        columns.append(replace(column, label=f'{column.label}{REPEAT_SEP}{repeat}') if repeat > 1 else column)
    return replace(value, columns=tuple(columns)) if len(seen) < len(value.columns) else value


def _text(label: str) -> str:
    """A column's label as its line reads: without what tells it apart from
    another reading the same (see _distinct_labels)."""
    return label.partition(REPEAT_SEP)[0]


def init_model(value, get_visualizer=None, slots_config=None, config_path=None, persist=True):
    """`slots_config`, `config_path` and `persist` are the nesting parameters
    a table's init_model takes (see child_nesting_kwargs). At the root the
    runner passes the slots saved on the loop's header, and the model opens
    on that view. A slot that no longer fits -- a label the loop doesn't
    have, a key of the wrong type -- is passed over."""
    value = _distinct_labels(value)
    slots = _readable_slots(slots_config)
    return {'_config_path': list(config_path or []), '_config_persist': persist,
            '_slot_children': parse_slots(slots)[1], **_view_from_slots(value, slots)}


# === Saved view (the header's #%click comment) ===
#
# A table's view is saved in its line's #%click comment; a loop's table is
# logged on its last line, which every line the table writes at the end of
# the body moves, so its view is saved on its header instead, which nothing
# the table writes into the body moves. The slots are the table's: one per
# column, keyed by its label, with `width`, `computes`, and `cols` -- the
# sub-columns, stars and all, in the table's column-map shape -- and
# `children`, a cell's own visualizer's. Two keys are a loop's own, since a
# table has neither: `hidden`, because a loop's columns are its code and
# one left out of the comment is a line the comment hasn't seen rather than
# one taken off, and `folded`, kept on the slot of a chain's `if`. A column
# with nothing saved has no slot. What a table keeps only in its model --
# search, sort, paging, menus, the expand bar -- a loop's keeps there too.


def _chain_heads(value: ForLoopTable) -> dict:
    """Each `if` chain's first condition's label, to the line it starts on."""
    return {c.label: c.path[-1][0] for c in value.columns if c.cond and c.path and c.path[-1][1] == 0}


def _loop_heads(value: ForLoopTable) -> dict:
    """Each loop column's label -- its header -- to the line it starts on."""
    return {c.label: c.span[0] for c in value.columns if c.loop and c.span}


def _readable_slots(slots) -> list:
    """The slots of a saved list that name a column at all: a hand-edited
    comment is a real input, and the table's readers take it on trust."""
    return [slot for slot in slots if isinstance(slot, str)
            or isinstance(slot, dict) and isinstance(slot.get('expr'), str)] if isinstance(slots, list) else []


def _view_from_slots(value: ForLoopTable, slots) -> dict:
    """The model keys a saved slot list opens the table on."""
    labels = {c.label for c in value.columns}
    heads = _chain_heads(value)
    loops = _loop_heads(value)
    view = {'hidden_columns': [], 'widths': {}, 'computes': {}, 'subcols': {}, 'chains': {}, 'loops': {}}

    def load(label, config):
        if 'width' in config:
            view['widths'][label] = config['width']
        if config.get('computes'):
            view['computes'][label] = config['computes']
        if config.get('cols'):
            view['subcols'][label] = list(config['cols'])
            for sub, sub_config in config['cols'].items():
                load(_leaf_label(label, sub), sub_config)

    for entry in slots:
        if not isinstance(entry, dict) or entry.get('expr') not in labels:
            continue
        label = entry['expr']
        if entry.get('hidden') is True and label not in view['hidden_columns']:
            view['hidden_columns'].append(label)
        if isinstance(entry.get('folded'), bool) and label in heads:
            view['chains'][str(heads[label])] = not entry['folded']
        if isinstance(entry.get('folded'), bool) and label in loops:
            view['loops'][str(loops[label])] = not entry['folded']
        config = _config_from_slot(entry)
        if isinstance(entry.get('cols'), list):
            try:
                config['cols'] = _sub_columns_from_entries(entry['cols'], 1)
            except Exception:
                pass  # sub-columns written into something they can't be
        load(label, config)
    return {key: kept for key, kept in view.items() if kept}


def _view_slots(value: ForLoopTable, model, stored) -> list:
    """The model's view as the slots it is saved as, a column's sub-columns
    in the table's shape (see _slots_from_columns). Labels the loop no longer
    has are left out, so a save drops them; a column whose only config is
    its cells' (in `stored`, the slots saved now) keeps a bare slot, so the
    save keeps that config."""
    stored_children = parse_slots(_readable_slots(stored))[1]
    widths, computes, subcols = (model.get(k) or {} for k in ('widths', 'computes', 'subcols'))
    hidden = set(model.get('hidden_columns') or [])
    folded = {label: not (model.get('chains') or {})[str(chain)] for label, chain in _chain_heads(value).items()
              if (model.get('chains') or {}).get(str(chain)) is not None}
    folded.update({label: not (model.get('loops') or {})[str(line)] for label, line in _loop_heads(value).items()
                   if (model.get('loops') or {}).get(str(line)) is not None})

    def config(label, depth=0):
        found = {}
        if label in widths:
            found['width'] = widths[label]
        if computes.get(label):
            found['computes'] = computes[label]
        if subcols.get(label) and depth < MAX_SPLAT_DEPTH:
            found['cols'] = {sub: config(_leaf_label(label, sub), depth + 1) for sub in subcols[label]}
        return found

    columns = {}
    for column in value.columns:
        columns.setdefault(column.label, config(column.label))
    slots = []
    for slot in _slots_from_columns(columns):
        label = slot if isinstance(slot, str) else slot['expr']
        own = {**({'hidden': True} if label in hidden else {}),
               **({'folded': folded[label]} if label in folded else {})}
        if own:
            slot = {**({'expr': slot} if isinstance(slot, str) else slot), **own}
        elif isinstance(slot, str) and label not in stored_children:
            continue
        slots.append(slot)
    return slots


def _without_children(slots) -> list:
    """Slots as the table's own keys state them, its cells' configs aside."""
    return [{k: v for k, v in ({'expr': slot} if isinstance(slot, str) else slot).items() if k != 'children'}
            for slot in slots or [] if isinstance(slot, (str, dict))]


def _stored(model):
    """The slots saved for the table now, as the runner installed them."""
    return peek_line_config(model.get('_config_path'))


def _save_view(value: ForLoopTable, model, before: list, stored_before) -> None:
    """Save the view, as a table saves its columns, when it is not the one
    `before` says was there: once per change, whichever of the loop's two
    tables answered it. A cell's visualizer saving its own config saves on
    the slots as the runner read them, before this run's changes, so the
    table's own keys are stated again with it."""
    if not model.get('_config_persist', True):
        return
    stored = _stored(model)
    slots = _view_slots(value, model, stored)
    if slots != before or (stored != stored_before and _without_children(stored) != _without_children(slots)):
        save_columns_config(model.get('_config_path') or [], slots)


def _column(value: ForLoopTable, col: int, label: str) -> Optional[ForLoopColumn]:
    """Column `col`, if it is still the one that was drawn as `label`. The
    event was drawn against the code as it was, and the loop may have changed
    under it."""
    if not isinstance(col, int) or not 0 <= col < len(value.columns) or value.columns[col].label != label:
        return None
    return value.columns[col]


def _view_column(value: ForLoopTable, col) -> ForLoopColumn:
    """A statement column, or a derived view read against its parent's subject."""
    if isinstance(col, int):
        return value.columns[col]
    label, *parts = col.split(SUBCOL_SEP)
    column = next(c for c in value.columns if c.label == label)
    if not parts:
        return column
    subject = column.subject
    for part in parts:
        if _split_splat(part)[0]:
            subject = None
            break
        subject = _compose_sub(part, subject) if subject else None
    return ForLoopColumn(col, subject=subject)


def _view_labels(value: ForLoopTable, model) -> list:
    """The columns and their descendants, including parents carrying columns."""
    labels = []
    def walk(label, depth=0):
        labels.append(label)
        if depth < MAX_SPLAT_DEPTH:
            for sub in (model.get('subcols') or {}).get(label) or []:
                walk(_leaf_label(label, sub), depth + 1)
    for column in value.columns:
        walk(column.label)
    return labels


def _subcolumn_tree(model, label: str, depth=0) -> dict:
    """The ordinary table's column-map shape, for its leaf/header arithmetic."""
    return {sub: {'cols': _subcolumn_tree(model, _leaf_label(label, sub), depth + 1)}
            for sub in (model.get('subcols') or {}).get(label) or []} if depth < MAX_SPLAT_DEPTH else {}


def _statement_span(value: ForLoopTable, col: int, label: str) -> Optional[Tuple[int, int]]:
    """The lines of column `col`'s statement, if it is still the column that
    was drawn as `label` and is a statement at all."""
    column = _column(value, col, label)
    return column.span if column is not None else None


def _accumulator(value: ForLoopTable, col: int, label: str) -> Optional[ForLoopColumn]:
    column = _column(value, col, label)
    return column if column is not None and column.accumulator and column.subject else None


def _collectable(value: ForLoopTable, col: int, label: str) -> Optional[ForLoopColumn]:
    column = _column(value, col, label)
    return column if column is not None and column.subject and not column.in_place else None


def _init_of(value: ForLoopTable, col: int) -> Optional[str]:
    return value.init[col] if col < len(value.init) else None


# What branch_ran says when no branch of the chain with any column ran: every
# condition was false and there is no `else` with a column in it.
NO_BRANCH = -1

# A condition's repr when there is no copy of its value to ask: the falsy
# values a condition is most often.
FALSY_REPRS = frozenset({'False', 'None', '0', '0.0', "''", '""', '[]', '{}', '()', 'set()'})


def _truthy(value: ForLoopTable, i: int, col: int) -> bool:
    """Whether condition column `col` held in iteration `i`: its copied
    value's truth, or, with none (the loop still running), its repr's."""
    if i < len(value.values) and col < len(value.values[i]) and value.values[i][col] is not NO_VALUE:
        try:
            return bool(value.values[i][col])
        except Exception:
            pass
    return value.rows[i][col] not in FALSY_REPRS


def branch_ran(value: ForLoopTable, i: int, chain: int) -> Optional[int]:
    """The index of the branch of the `if` chain starting on line `chain`
    that iteration `i` took: the first whose condition held, else the `else`.
    None when the iteration never got to the chain, and NO_BRANCH when every
    condition was false and no `else` with a column in it follows."""
    row = value.rows[i]
    conds = sorted((column.path[-1][1], col) for col, column in enumerate(value.columns)
                   if column.cond and column.path and column.path[-1][0] == chain)
    for branch, col in conds:
        if col >= len(row) or row[col] is None:
            return None
        if _truthy(value, i, col):
            return branch
    otherwise = len(conds)
    if any((chain, otherwise) == step[:2] for column in value.columns for step in column.path):
        return otherwise
    return NO_BRANCH


def cell_ran(value: ForLoopTable, i: int, col: int) -> bool:
    """Whether column `col`'s statement got to run in iteration `i`, as far
    as the branches it is in say: every one of them was the one taken. A
    condition ran when it was tested, which its cell says by being there."""
    column = value.columns[col]
    if column.cond:
        row = value.rows[i]
        return col < len(row) and row[col] is not None
    return all(branch_ran(value, i, step[0]) == step[1] for step in column.path)


def cell_skipped(value: ForLoopTable, i: int, col: int) -> bool:
    """Whether iteration `i` got to column `col`'s chain and went another way
    round it: a branch the column is in was not the one taken, or -- for a
    condition -- one before it held. What didn't run without getting that far
    (a break or a raise first) is an empty cell instead, as it is anywhere."""
    column = value.columns[col]
    for chain, branch, *_ in column.path[:-1] if column.cond else column.path:
        took = branch_ran(value, i, chain)
        if took is None:
            return False
        if took != branch:
            return True
    if not column.cond:
        return False
    return not cell_ran(value, i, col) and branch_ran(value, i, column.path[-1][0]) is not None


def _of_body(column: ForLoopColumn) -> bool:
    """Whether a column is a line of the body -- a statement or a condition --
    rather than a name the loop binds."""
    return column.span is not None or column.cond


def _nesting(path, depth: Optional[int] = None) -> Tuple[set, set]:
    """The chains and the branches `path` is in, as ids that say where each
    is nested, down to `depth` levels."""
    steps = [step[:2] for step in path][:depth]
    chains = {tuple(steps[:k]) + (steps[k][0],) for k in range(len(steps))}
    return chains, {tuple(steps[:k + 1]) for k in range(len(steps))}


def _edges(before, first, last, after, depth: Optional[int] = None) -> str:
    """The classes edging cells over the columns at paths `first` to `last`,
    the paths of the columns drawn either side being `before` and `after`
    (() at the table's ends): where a chain starts or ends, and where a
    branch starts inside one. A header `depth` levels down only edges the
    chains it is under."""
    chains, branches = _nesting(first, depth)
    starts = not chains <= _nesting(before)[0]
    between = not starts and not branches <= _nesting(before)[1]
    ends = not _nesting(last, depth)[0] <= _nesting(after)[0]
    return ''.join(f' for-loop-{name}' for name, on in
                   (('chain-start', starts), ('branch-start', between), ('chain-end', ends)) if on)


def _chain_depths(value: ForLoopTable) -> dict:
    """Each `if` chain's first line, to how many chains it is inside."""
    return {step[0]: k for column in value.columns for k, step in enumerate(column.path)}


def _chain_open(value: ForLoopTable, model, chain: int) -> bool:
    """Whether the chain starting on line `chain` is drawn unfolded: as the
    user last left it, or, before they touch it, unfolded only directly in the
    loop's body, so nesting never costs more than a header row on its own."""
    chosen = (model.get('chains') or {}).get(str(chain))
    return chosen if chosen is not None else _chain_depths(value).get(chain) == 0


def _loop_open(model, line: int) -> bool:
    """Whether the loop column starting on line `line` draws each cell as the
    inner loop's table: until the user collapses it."""
    return (model.get('loops') or {}).get(str(line)) is not False


# A collapsed loop column's cell names this many of what its loop left
# behind, each value cut to SUMMARY_VALUE_CHARS.
SUMMARY_NAMES = 3
SUMMARY_VALUE_CHARS = 30


def _loop_summary(inner: ForLoopTable) -> str:
    """A collapsed loop column's cell: what the inner loop left behind,
    whatever its logic. How it ended -- after so many iterations, or broken
    out of at one -- then the last value of each name it sets that outlives
    it (see _outlives). Every iteration needs its row for either: past the
    rows kept, it says only how many there were."""
    n = len(inner.rows) + inner.hidden_rows
    head = f'{n} iteration{"" if n == 1 else "s"}'
    if inner.hidden_rows or not inner.rows:
        return head
    reads = _loop_reads(inner.program, inner.line) if inner.program else None
    if reads is not None and _broke(inner, reads[1]):
        head = f'broke at {len(inner.rows) - 1}'
    # Row by row, column by column: whatever set a name last is where it ended.
    last = {}
    for row in inner.rows:
        for col, column in enumerate(inner.columns):
            if column.subject and col < len(row) and row[col] is not None \
                    and _outlives(inner, column, None if reads is None else reads[0]):
                last[column.subject] = row[col]
    # In the order the names first appear in the loop, as its columns are.
    order = list(dict.fromkeys(c.subject for c in inner.columns if c.subject in last))
    shown = [f'{name} = {_shortened(last[name])}' for name in order[:SUMMARY_NAMES]]
    if len(order) > SUMMARY_NAMES:
        shown.append(f'+{len(order) - SUMMARY_NAMES} more')
    return ' · '.join([head] + ([', '.join(shown)] if shown else []))


def _shortened(text: str) -> str:
    return text if len(text) <= SUMMARY_VALUE_CHARS else text[:SUMMARY_VALUE_CHARS - 1] + '…'


def _outlives(inner: ForLoopTable, column: ForLoopColumn, reads: Optional[dict]) -> bool:
    """Whether the name `column` shows is something the loop leaves behind
    rather than its scratch: one carried from an iteration to the next; one
    read outside the loop -- after it, or before it in a loop around it,
    whose next pass reads it -- or one nothing reads yet, a result still
    being written. The loop's own variable only when read outside it. With
    no source to read (`reads` None), only one carried across iterations."""
    if column.cond or column.placeholder or column.loop:
        return False
    target = column.span is None
    if not target and (column.accumulator or column.in_place):
        return True
    if reads is None:
        return False
    lines = reads.get(column.subject, ())
    if any(not inner.line <= line <= inner.end_line for line in lines):
        return True
    return not target and not lines


@functools.lru_cache(maxsize=32)
def _loop_reads(program: str, line: int) -> Optional[Tuple[dict, Tuple[int, ...]]]:
    """For the loop on line `line`: each name read in its scope -- its
    function, or the module, not a scope nested in it -- to the lines it is
    read on; and the lines of the loop's own breaks, not a loop's inside it.
    None when the program doesn't parse or has no loop there. Read once per
    program, since every row's cell asks."""
    try:
        tree = ast.parse(program)
    except SyntaxError:
        return None
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    loop = next((n for n in ast.walk(tree) if isinstance(n, LOOPS) and n.lineno == line), None)
    if loop is None:
        return None
    scope = parents.get(loop)
    while scope is not None and not isinstance(scope, SCOPES):
        scope = parents.get(scope)
    reads = {}

    def walk(node, stop, found):
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, stop):
                found(child)
                walk(child, stop, found)

    def read(node):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            reads.setdefault(node.id, []).append(node.lineno)

    walk(scope or tree, SCOPES, read)
    breaks = []
    for stmt in loop.body:
        if isinstance(stmt, ast.Break):
            breaks.append(stmt.lineno)
        elif not isinstance(stmt, LOOPS + SCOPES):
            walk(stmt, LOOPS + SCOPES, lambda n: breaks.append(n.lineno) if isinstance(n, ast.Break) else None)
    return {name: tuple(lines) for name, lines in reads.items()}, tuple(breaks)


def _broke(inner: ForLoopTable, breaks: Tuple[int, ...]) -> bool:
    """Whether the loop's last iteration broke out of it: it took every
    branch one of its breaks is in -- each branch whose lines hold it -- and
    a break in none breaks the first."""
    i = len(inner.rows) - 1
    steps = {step[:2] + step[3:] for column in inner.columns for step in column.path}
    return any(all(branch_ran(inner, i, chain) == branch
                   for chain, branch, first, last in steps if first <= at <= last)
               for at in breaks)


def _folds(value: ForLoopTable, model, shown: List[int]) -> Tuple[List[int], dict]:
    """`shown`, each folded chain's columns given way to its first: and that
    first column of each, to how many chains its fold is inside. A chain in a
    folded one is folded with it, whatever it was left as."""
    kept, folds, placed = [], {}, set()
    for col in shown:
        path = value.columns[col].path
        k = next((k for k, step in enumerate(path) if not _chain_open(value, model, step[0])), None)
        if k is None:
            kept.append(col)
        elif path[k][0] not in placed:
            placed.add(path[k][0])
            kept.append(col)
            folds[col] = k
    return kept, folds


def _fold_path(value: ForLoopTable, col: int, folds: dict):
    """Where the cells of column `col` sit among the chains: its own path, or,
    for a folded chain's column, the branches the chain is in and a step of
    its own, so it is edged as a chain is."""
    path = value.columns[col].path
    if col not in folds:
        return path
    k = folds[col]
    return path[:k] + ((path[k][0], -1, '', 0, 0),)


def _fold_headers(value: ForLoopTable, chain: int) -> List[str]:
    """The headers of the chain's branches, in order."""
    headers = {}
    for column in value.columns:
        for step in column.path:
            if step[0] == chain:
                headers[step[1]] = step[2]
    return [headers[b] for b in sorted(headers)]


def _fold_label(value: ForLoopTable, chain: int) -> str:
    """A folded chain's header: its first branch and its last."""
    headers = _fold_headers(value, chain)
    return headers[0] if len(headers) == 1 else f'{headers[0]} … {headers[-1]}'


def _chain_branches(value: ForLoopTable, chain: int) -> dict:
    """The steps of the chain starting on line `chain`, by branch index:
    each branch's header, and its body's first and last lines."""
    return {step[1]: step for column in value.columns for step in column.path if step[0] == chain}


def _chain_else(value: ForLoopTable, chain: int) -> Optional[int]:
    """The index of the chain's `else`, or None while it has none. Every
    branch has a column -- an empty one its `pass` -- so one isn't missed."""
    return next((b for b, step in _chain_branches(value, chain).items() if step[2] == 'else'), None)


def _draggable_statement(value: ForLoopTable, label: Optional[str]) -> Optional[ForLoopColumn]:
    """A column with a whole, unshared statement in the loop's source."""
    matches = [c for c in value.columns if c.label == label]
    column = matches[0] if len(matches) == 1 else None
    if column is None or column.span is None or column.cond or not value.source:
        return None
    first, last = column.span
    if first <= value.line or last > value.end_line:
        return None
    one = _one_liner(value, column)
    text = one[3] if one else '\n'.join(value.source[first - value.line:last - value.line + 1])
    try:
        body = ast.parse(text).body if one else ast.parse('if True:\n' + text).body[0].body
        # Shared physical lines have no independent line edit. A compound
        # placeholder is not a statement column to move as a unit.
        if len(body) != 1 or hasattr(body[0], 'body'):
            return None
        if any(t.type == tokenize.OP and t.string == ';'
               for t in tokenize.generate_tokens(io.StringIO(text).readline)):
            return None
    except (SyntaxError, tokenize.TokenError, IndentationError):
        return None
    return column


def _statement_reordered(value: ForLoopTable, moving: Optional[str], onto: Any,
                         after: bool) -> Optional[ReplaceLines]:
    """Move exact statement lines to the `after` side of `onto`: a statement
    column, by its label; a condition, by its label, which is its branch's
    first line whichever side; or the `if` chain starting on line `onto`,
    which is beside the whole chain -- out of it, if that is where the
    statement was. None when nothing would move."""
    source = _draggable_statement(value, moving)
    if source is None:
        return None
    cond = _condition_named(value, onto)
    if cond is not None:
        onto, after = _branch_first(value, cond), False
    if isinstance(onto, int) and not isinstance(onto, bool):
        return _beside_chain(value, source, onto, after)
    target = _draggable_statement(value, onto)
    if target is None or source is target:
        return None
    first, last = source.span
    start, end = target.span
    if not (last < start or end < first):
        return None
    before = not after
    target_one = _one_liner(value, target)
    new_indent = _indent(value, target)
    if target_one:
        new_indent = target_one[1] + value.body_indent[len(value.indent):]
    piece, removed = _lifted(value, source, new_indent)
    target_block = target.path[-1][3:5] if target.path else value.body_lines
    replace_pass = _text(target.label) == 'pass' and target.span == tuple(target_block)
    if target_one:
        existing = [] if replace_pass else [new_indent + target_one[3]]
        inserted = piece + existing if before else existing + piece
        destination = [target_one[1] + target_one[2] + ':'] + inserted
        edits = [(first, last, removed), (start, end, destination)]
    elif replace_pass:
        edits = [(first, last, removed), (start, end, piece)]
    else:
        at = start if before else end + 1
        edits = [(first, last, removed), (at, at - 1, piece)]
    return _with_edits(value, edits, min(first, start), max(last, end))


def _condition_named(value: ForLoopTable, label: Any) -> Optional[ForLoopColumn]:
    """The condition column labeled `label`, if there is just the one."""
    matches = [c for c in value.columns if c.label == label]
    return matches[0] if len(matches) == 1 and matches[0].cond else None


def _branch_first(value: ForLoopTable, cond: ForLoopColumn) -> Any:
    """What a statement dropped on `cond` is put before: the first column of
    its branch's body -- a statement's label, or the first line of the chain
    the body opens with."""
    depth = len(cond.path)
    for column in value.columns:
        if column is not cond and not column.cond and column.path[:depth] == cond.path:
            return column.path[depth][0] if len(column.path) > depth else column.label
    return None


def _lifted(value: ForLoopTable, source: ForLoopColumn, new_indent: str) -> Tuple[List[str], List[str]]:
    """`source`'s lines indented to `new_indent`, and what is left where they
    were: nothing, or a `pass` for a block it was all of."""
    first, last = source.span
    one = _one_liner(value, source)
    old_indent = _indent(value, source)
    piece = (one[3].split('\n') if one else
             list(value.source[first - value.line:last - value.line + 1]))
    if one:
        piece = [old_indent + line for line in piece]
    # Continuation lines inside a multiline string are its value, not its
    # block indentation. Reindenting those would change the user's string.
    protected = set()
    for token in tokenize.generate_tokens(io.StringIO('\n'.join(piece)).readline):
        if token.type == tokenize.STRING and token.end[0] > token.start[0]:
            protected.update(range(token.start[0] + 1, token.end[0] + 1))
    piece = [line if n in protected or not line.strip() else
             new_indent + line[len(old_indent):] if line.startswith(old_indent) else line
             for n, line in enumerate(piece, 1)]
    block = source.path[-1][3:5] if source.path else value.body_lines
    removed = [old_indent + 'pass'] if first == block[0] and last == block[1] else []
    if one:
        removed = _opened_out(value, one, ['pass']).text.split('\n')
    return piece, removed


def _beside_chain(value: ForLoopTable, source: ForLoopColumn, chain: int, after: bool) -> Optional[ReplaceLines]:
    """`source`'s lines moved to just before the `if` chain starting on line
    `chain`, or just after its last branch, at the chain's indentation."""
    branches = _chain_branches(value, chain)
    if not branches or not 0 <= chain - value.line < len(value.source):
        return None
    start, end = chain, max(step[4] for step in branches.values())
    first, last = source.span
    if not (last < start or end < first or start < first <= last <= end):
        return None
    header = value.source[chain - value.line]
    piece, removed = _lifted(value, source, header[:len(header) - len(header.lstrip())])
    at = end + 1 if after else start
    return _with_edits(value, [(first, last, removed), (at, at - 1, piece)], min(first, start), max(last, end))


def _with_edits(value: ForLoopTable, edits, low: int, high: int) -> Optional[ReplaceLines]:
    """The loop's lines `low` to `high` with `edits` -- each (first, last,
    lines) in the loop's own line numbers -- made, as one replacement: which
    keeps the original coordinates stable, as branch dragging does. None when
    they change nothing or would not compile in the complete program's scope
    (return/nonlocal included)."""
    lines = list(value.source)
    for a, b, text in sorted(edits, reverse=True):
        lines[a - value.line:b - value.line + 1] = text
    if lines == list(value.source):
        return None
    if value.program:
        program = value.program.split('\n')
        program[value.line - 1:value.end_line] = lines
        try:
            compile('\n'.join(program), '<reordered loop>', 'exec')
        except (SyntaxError, ValueError):
            return None
    tail = value.end_line - high
    return ReplaceLines(low, high, '\n'.join(lines[low - value.line:len(lines) - tail]))


def _conditional(value: ForLoopTable, chain: int) -> List[int]:
    """The chain's branches that test a condition -- its `if` and `elif`s, in
    the order they are tested -- which is what reordering moves among."""
    otherwise = _chain_else(value, chain)
    return sorted(b for b in _chain_branches(value, chain) if b != otherwise)


def _branches_reordered(value: ForLoopTable, chain: int, moving: int, onto: int,
                        after: bool) -> Optional[ReplaceLines]:
    """The chain's conditional branches rewritten with `moving`, an elif,
    tested on the `after` side of `onto` -- each with its own lines, and
    whichever ends up first the `if`. None when nothing moves, or the loop's
    lines aren't to hand."""
    branches, conditional = _chain_branches(value, chain), _conditional(value, chain)
    if moving == onto or moving == 0 or moving not in conditional or onto not in conditional:
        return None
    order = [b for b in conditional if b != moving]
    order.insert(order.index(onto) + after, moving)
    if order == conditional:
        return None
    # A branch runs from the line after the one before it ends: its header,
    # and whatever precedes that, go with it.
    starts = {b: chain if b == 0 else branches[b - 1][4] + 1 for b in conditional}
    pieces = {}
    for b in conditional:
        lo, hi = starts[b] - value.line, branches[b][4] - value.line + 1
        if lo < 0 or hi > len(value.source):
            return None
        pieces[b] = list(value.source[lo:hi])
    lines = []
    for n, b in enumerate(order):
        piece = pieces[b]
        at = next((k for k, text in enumerate(piece) if re.match(r'\s*(?:if|elif)\b', text)), None)
        if at is None:
            return None
        keyword = 'if' if n == 0 else 'elif'
        piece[at] = re.sub(r'^(\s*)(?:if|elif)\b', lambda m: m.group(1) + keyword, piece[at], count=1)
        lines += piece
    return ReplaceLines(starts[conditional[0]], branches[conditional[-1]][4], '\n'.join(lines))


def _bound_column(value, col, label=None):
    return (isinstance(col, int) and 0 <= col < len(value.columns)
            and value.columns[col].span is None and value.columns[col].label in value.targets
            and (label is None or value.columns[col].label == label))


def _loop_ast(value):
    if not value.program:
        return None
    try:
        tree = ast.parse(value.program)
    except SyntaxError:
        return None
    loop = next((n for n in ast.walk(tree) if isinstance(n, ast.For) and n.lineno == value.line), None)
    return (tree, loop) if loop is not None else None


class _LocalBindings(ast.NodeVisitor):
    """Bindings in one lexical scope, without walking its children's bodies."""
    def __init__(self):
        self.names = set()

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.add(node.id)

    def visit_FunctionDef(self, node):
        self.names.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass

    def visit_ListComp(self, node):
        self.visit(node.generators[0].iter)

    visit_SetComp = visit_ListComp
    visit_DictComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp

    def visit_Import(self, node):
        self.names.update(a.asname or a.name.split('.')[0] for a in node.names)

    def visit_ImportFrom(self, node):
        self.names.update(a.asname or a.name for a in node.names)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.names.add(node.name)
        self.generic_visit(node)


def _bindings(nodes):
    visitor = _LocalBindings()
    for node in nodes:
        visitor.visit(node)
    return visitor.names


class _BindingReads(ast.NodeVisitor):
    """Exact Name nodes reached by the loop binding, crossing closures but
    stopping at a child's local binding. Comprehension iterables are outside
    the target's scope until its first generator has been entered."""
    def __init__(self, name):
        self.name = name
        self.nodes = []
        self.closure = False

    def visit_Name(self, node):
        if node.id == self.name:
            self.nodes.append(node)

    def _function(self, node):
        for exp in [*node.args.defaults, *node.args.kw_defaults,
                    *[a.annotation for a in ast.walk(node.args) if isinstance(a, ast.arg)],
                    *getattr(node, 'decorator_list', []), getattr(node, 'returns', None)]:
            if exp is not None:
                self.visit(exp)
        body = [node.body] if isinstance(node, ast.Lambda) else node.body
        local = _bindings(body) | {a.arg for a in ast.walk(node.args) if isinstance(a, ast.arg)}
        if self.name not in local:
            before = len(self.nodes)
            for stmt in body:
                self.visit(stmt)
            self.closure |= len(self.nodes) != before

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function
    visit_Lambda = _function

    def _comprehension(self, node):
        self.visit(node.generators[0].iter)
        if any(self.name in _bindings([g.target]) for g in node.generators):
            return
        for i, generator in enumerate(node.generators):
            if i:
                self.visit(generator.iter)
            if self.name in _bindings([generator.target]):
                return
            for condition in generator.ifs:
                self.visit(condition)
        for exp in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
            self.visit(exp)
        if isinstance(node, ast.GeneratorExp):
            self.closure = True

    visit_ListComp = _comprehension
    visit_SetComp = _comprehension
    visit_DictComp = _comprehension
    visit_GeneratorExp = _comprehension


def _rename_nodes(tree, loop, old, new):
    """Refuse uncertain lifetimes rather than silently splitting one binding.
    A direct assignment after the loop ends its lifetime; a closure plus such
    a rebinding is ambiguous because Python's closures read the later value.
    """
    scope = next((n for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)) and loop in n.body), None)
    all_nodes = list(ast.walk(tree))
    used = {n.id for n in all_nodes if isinstance(n, ast.Name)}
    used |= {n.arg for n in all_nodes if isinstance(n, ast.arg)}
    used |= {n.name for n in all_nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    used |= {n.asname or n.name.split('.')[0] for n in all_nodes if isinstance(n, ast.alias)}
    used |= set(dir(builtins))
    if new in used:
        return None
    # These constructs require analysis beyond lexical Name positions, or
    # can observe names dynamically. Leave their source alone.
    if any(isinstance(n, (ast.Global, ast.Nonlocal, ast.ClassDef, ast.NamedExpr, ast.Match))
           or bool(getattr(n, 'type_params', None))
           or isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
           and n.func.id in ('exec', 'eval', 'locals', 'globals', 'vars') for n in all_nodes):
        return None
    if scope is None:
        return _nested_rename_nodes(tree, loop, old)
    index = scope.body.index(loop)
    prior_reads = _BindingReads(old)
    for stmt in scope.body[:index]:
        prior_reads.visit(stmt)
    if prior_reads.nodes:
        return None
    if old in _bindings(scope.body[:index]) or (isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(a.arg == old for a in ast.walk(scope.args) if isinstance(a, ast.arg))):
        return None
    if old in _bindings(loop.body + loop.orelse) or any(
            isinstance(n, ast.Name) and n.id == old for n in ast.walk(loop.iter)):
        return None
    targets = [n for n in ast.walk(loop.target) if isinstance(n, ast.Name) and n.id == old]
    if len(targets) != 1:
        return None
    reads = _BindingReads(old)
    for stmt in loop.body + loop.orelse:
        reads.visit(stmt)
    for stmt in scope.body[index + 1:]:
        if old in _bindings([stmt]):
            if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name) and stmt.targets[0].id == old):
                return None
            reads.visit(stmt.value)
            if reads.closure:
                return None
            break
        reads.visit(stmt)
    return targets + reads.nodes


def _replaced_source(program, replacements):
    """`program` with each (node, text) of `replacements` written over the
    source of the node -- anything with AST positions. AST columns count
    UTF-8 bytes, including on lines containing Unicode."""
    lines = program.encode('utf-8').split(b'\n')
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)
    edits = [(offsets[n.lineno - 1] + n.col_offset,
              offsets[n.end_lineno - 1] + n.end_col_offset, text.encode('utf-8')) for n, text in replacements]
    raw = program.encode('utf-8')
    for start, end, text in sorted(set(edits), reverse=True):
        raw = raw[:start] + text + raw[end:]
    return raw.decode('utf-8')


def _nested_rename_nodes(tree, loop, old):
    """A rename's nodes for a loop not directly in a module's or function's
    body -- in another loop's, or a branch there: its name and the reads of
    it in its own body. Outside the loop, in the block around it, the name
    would read the loop's last value -- after it, or in the next iteration
    of the loop around it, before it -- so a block naming it anywhere else is
    refused, as an uncertain lifetime is (see _rename_nodes)."""
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    block = next((field for _, field in ast.iter_fields(parents.get(loop))
                  if isinstance(field, list) and any(stmt is loop for stmt in field)), None)
    if block is None or not any(isinstance(n, LOOPS) for n in _ancestors(parents, loop)):
        return None
    if any(isinstance(n, ast.Name) and n.id == old for stmt in block if stmt is not loop for n in ast.walk(stmt)):
        return None
    if old in _bindings(loop.body + loop.orelse) or any(
            isinstance(n, ast.Name) and n.id == old for n in ast.walk(loop.iter)):
        return None
    targets = [n for n in ast.walk(loop.target) if isinstance(n, ast.Name) and n.id == old]
    if len(targets) != 1:
        return None
    reads = _BindingReads(old)
    for stmt in loop.body + loop.orelse:
        reads.visit(stmt)
    return targets + reads.nodes


def _ancestors(parents, node):
    while node in parents:
        node = parents[node]
        yield node


def _source_replacements(program, replacements):
    """The ReplaceLines writing _replaced_source's edits over the lines they
    touch, if the program still compiles after them."""
    rewritten = _replaced_source(program, replacements)
    # One source-only command avoids overlapping line edits for a one-line loop.
    first = min(n.lineno for n, _ in replacements)
    last = max(n.end_lineno for n, _ in replacements)
    tail = len(program.split('\n')) - last
    compile(rewritten, '<loop header edit>', 'exec')
    lines = rewritten.split('\n')
    return ReplaceLines(first, last, '\n'.join(lines[first - 1:len(lines) - tail]))


def _renamed_loop_model(model, old, new):
    def rename(label):
        return new + label[len(old):] if label == old or label.startswith(old + SUBCOL_SEP) else label
    model = {**model, 'children': dict(model.get('children') or {})}
    labels = _view_model_labels(model) | {k.split(CELL_KEY_SEP, 1)[1]
                for k in model['children'] if CELL_KEY_SEP in k}
    for label in [old, *(k for k in labels if k.startswith(old + SUBCOL_SEP))]:
        _rename_column_children(model, label, rename(label))
    for key in ('widths', 'col_search', 'computes', 'subcols'):
        if key in model:
            model[key] = {rename(k): v for k, v in model[key].items()}
    if 'hidden_columns' in model:
        model['hidden_columns'] = [rename(k) for k in model['hidden_columns']]
    if model.get('sort'):
        model['sort'] = {**model['sort'], 'label': rename(model['sort']['label'])}
    if model.get('focused_child'):
        row, sep, label = model['focused_child'].partition(CELL_KEY_SEP)
        model['focused_child'] = row + sep + rename(label)
    return model


def _view_model_labels(model):
    return set().union(*(set(model.get(k) or {}) for k in ('subcols', 'widths', 'col_search', 'computes')))


def _write_loop_header(model, value):
    header = _loop_ast(value)
    if header is None or is_live_only():
        return (model, [])
    tree, loop = header
    col = model['editing_column']
    text = model.get('column_input', '').strip()
    if isinstance(col, list):
        if not _is_value(text):
            return (model, [])
        if text == ast.get_source_segment(value.program, loop.iter):
            return (_closed(model), [])
        try:
            command = _source_replacements(value.program, [(loop.iter, text)])
        except (SyntaxError, ValueError):
            return (model, [])
        return (_closed(model), [command])
    old = value.columns[col].label
    if text == old:
        return (_closed(model), [])
    if not text.isidentifier() or keyword.iskeyword(text) or text in value.defined:
        return (model, [])
    if ast.parse(text, mode='eval').body.id != text:
        return (model, [])
    nodes = _rename_nodes(tree, loop, old, text)
    if nodes is None:
        return (model, [])
    try:
        command = _source_replacements(value.program, [(n, text) for n in nodes])
    except (SyntaxError, ValueError):
        return (model, [])
    return (_closed(_renamed_loop_model(model, old, text)), [command])


def _condition_source(value: ForLoopTable, col: int):
    """The condition as written, with the header lines and the text on either
    side. Read the loop's own lines, as reordering does: labels collapse spaces,
    even inside strings, and leave out parentheses around a whole condition."""
    if not isinstance(col, int) or not 0 <= col < len(value.columns):
        return None
    column = value.columns[col]
    if not column.cond or not column.path:
        return None
    chain, branch, _, first, _ = column.path[-1]
    branches = _chain_branches(value, chain)
    start = chain if branch == 0 else branches[branch - 1][4] + 1
    for line in range(start, first + 1):
        at = line - value.line
        if not 0 <= at < len(value.source):
            return None
        match = re.match(r'\s*(if|elif)\b', value.source[at])
        if match:
            break
    else:
        return None
    source = '\n'.join(value.source[at:])
    lines = source.splitlines(keepends=True)
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type != tokenize.OP or token.string != ':':
                continue
            end = sum(map(len, lines[:token.start[0] - 1])) + token.start[1]
            raw = source[match.end():end]
            condition = raw.strip()
            if not condition or not _is_value(condition):
                continue
            left = match.end() + len(raw) - len(raw.lstrip())
            right = end - (len(raw) - len(raw.rstrip()))
            last = token.start[0]
            return (line, line + last - 1, source[:left], condition,
                    source[right:sum(map(len, lines[:last]))].rstrip('\n'))
    except (tokenize.TokenError, IndentationError):
        pass
    return None


def _condition_column(value: ForLoopTable, step):
    """The branch's condition column, which also carries its editing state."""
    return next((i for i, c in enumerate(value.columns)
                 if c.cond and c.path[-1][:2] == step[:2]), None)


def _condition_box(value: ForLoopTable, model, col: int, span_attrs: str):
    return _render_box(model, select_all=True, keyword='if' if value.columns[col].path[-1][1] == 0 else 'elif',
                       placeholder='Condition', tooltip="Written over this branch's condition", span_attrs=span_attrs)


def _condition_edit_attrs(value: ForLoopTable, col):
    if col is None or is_live_only() or _condition_source(value, col) is None:
        return ''
    return (f' snc-unfocused-clickable snc-mouse-down="{html.escape(repr(ColumnClick(col, value.columns[col].label)))}"'
            f' data-tooltip="Double-click to edit"')


def _chain_indent(value: ForLoopTable, chain: int) -> str:
    """The indentation of the chain's `if` line, which its `elif`s and its
    `else` line up with: its first condition's."""
    return next((column.indent for column in value.columns
                 if column.cond and column.path[-1][:2] == (chain, 0) and column.indent is not None),
                value.body_indent)


def _one_liner(value: ForLoopTable, column: ForLoopColumn) -> Optional[Tuple[int, str, str, str]]:
    """When the branch `column` is in is written on one line -- `if x == 1:
    continue`, as the row menu writes it -- that line, its indentation, its
    header and its body as written; None for a branch written as a block.
    Writing into its body has to open it out first, or the `if` sharing the
    line goes with what is written over it."""
    if not column.path:
        return None
    chain, branch, _, first, last = column.path[-1]
    branches = _chain_branches(value, chain)
    header_line = chain if branch == 0 else branches[branch - 1][4] + 1
    at = header_line - value.line
    if header_line != first or first != last or not 0 <= at < len(value.source):
        return None
    text = value.source[at]
    parts = _split_one_liner(text.strip())
    if parts is None:
        return None
    return (header_line, text[:len(text) - len(text.lstrip())], *parts)


def _split_one_liner(text: str) -> Optional[Tuple[str, str]]:
    """`if x == 1: continue` as ('if x == 1', 'continue'), by where Python
    reads the body to start -- a colon in the condition (a slice, a lambda)
    isn't the one ending the header. An `elif` reads as an `if`, and an
    `else` has no condition to read past."""
    otherwise = re.match(r'else\s*:\s*(.+)$', text)
    if otherwise:
        return ('else', otherwise.group(1))
    probe = text[2:] if text.startswith('elif') else text
    try:
        node = ast.parse(probe).body[0]
    except (SyntaxError, IndexError):
        return None
    if not isinstance(node, ast.If) or not node.body or node.body[0].lineno != 1:
        return None
    # Offsets are in UTF-8 bytes.
    encoded = probe.encode()
    head = encoded[:node.body[0].col_offset].decode().rstrip().removesuffix(':').rstrip()
    return (('el' if probe is not text else '') + head, encoded[node.body[0].col_offset:].decode())


def _opened_out(value: ForLoopTable, one: Tuple[int, str, str, str], lines: List[str]) -> ReplaceLines:
    """A one-line branch written as a block of `lines` under its header."""
    line, indent, head, _ = one
    inner = indent + value.body_indent[len(value.indent):]
    return ReplaceLines(line, line, f'{indent}{head}:' + ''.join(f'\n{inner}{text}' for text in lines))


def _new_branch(value: ForLoopTable, indent: str, header: str) -> str:
    """A branch's lines as written new: its header, and a `pass` to be
    written over, a level in."""
    return f'{indent}{header}:\n{indent}{value.body_indent[len(value.indent):]}pass'


def _render_chain_trigger(value: ForLoopTable, model, chain: int, branch: int = 0) -> str:
    """The ▾ on a branch of a chain -- or on the chain, folded -- and the menu
    it opens, drawn as a column's is: at the header's right end, shown on
    hover, and lit while open."""
    menu_open = model.get('chain_menu') == [chain, branch]
    classes = 'col-menu snc-hover-hidden full-opacity-on-hover' + (' open' if menu_open else '')
    toggle = ChainMenuToggle(chain=chain, branch=branch)
    return (f'<span class="snc-dropdown-trigger col-menu-trigger">'
            f'<span snc-mouse-down="{html.escape(repr(toggle))}" snc-unfocused-clickable '
            f'draggable="false" data-tooltip="If actions" class="{classes}">▾</span>'
            f'{_render_chain_menu(value, model, chain, branch) if menu_open else ""}</span>')


def _render_chain_menu(value: ForLoopTable, model, chain: int, branch: int = 0) -> str:
    """The `if`'s menu, which is the chain's: Collapse or Expand, a view,
    then what writes a branch into it -- an `elif` after its last, and an
    `else` while it has none -- and Remove, which takes out the whole chain.
    An `elif`'s or `else`'s only has Remove, for itself. Live-only, only the
    view."""
    writes = not is_live_only()
    has_else = _chain_else(value, chain) is not None
    if branch != 0:
        # The chain is its `if`'s to fold and add to; an elif or else only
        # takes itself out.
        kind = 'else' if branch == _chain_else(value, chain) else 'elif'
        remove = _render_option(model, 'Remove', RemoveBranchClick(chain=chain, branch=branch) if writes else None,
                                f'Remove this {kind} and its lines')
        return (f'<div class="snc-dropdown-panel flyout col-menu-panel col-menu-no-search for-loop-chain-menu" snc-dropdown-align="flyout" '
                f'snc-dismiss="{html.escape(repr(ColumnMenuDismiss()))}">{remove}</div><!--/chain-menu-->')
    rows = [
        _render_option(model, 'Collapse' if _chain_open(value, model, chain) else 'Expand', ChainToggle(chain=chain),
                       'Fold this if into one column' if _chain_open(value, model, chain) else 'Unfold this if'),
        _render_option(model, 'Add Elif', AddElifClick(chain=chain) if writes else None,
                       'A branch tested after the last one'),
        _render_option(model, 'Add Else', AddElseClick(chain=chain) if writes and not has_else else None,
                       'This if already has an else' if has_else else 'What runs when no condition holds'),
        '<div class="col-compute-sep"></div>',
        _render_option(model, 'Remove', RemoveBranchClick(chain=chain, branch=0) if writes else None,
                       'Remove this if, with its elifs, its else and every line in them'),
    ]
    return (f'<div class="snc-dropdown-panel flyout col-menu-panel col-menu-no-search for-loop-chain-menu" snc-dropdown-align="flyout" '
            f'snc-dismiss="{html.escape(repr(ColumnMenuDismiss()))}">{"".join(rows)}</div><!--/chain-menu-->')


def _render_fold_header(value: ForLoopTable, model, col: int, folds: dict, span_attrs: str = '',
                        classes: str = '') -> str:
    """A folded chain's header: its first and last branch, and its ▾."""
    chain = value.columns[col].path[folds[col]][0]
    label = _fold_label(value, chain)
    col = _condition_column(value, _chain_branches(value, chain)[0]) if len(_conditional(value, chain)) == 1 else None
    if not is_live_only() and col is not None and model.get('editing_column') == col:
        return _condition_box(value, model, col, span_attrs)
    edit_attrs = _condition_edit_attrs(value, col)
    resize = (f'<span snc-resize-col="{html.escape(repr(ColumnResize(width=0, label=label)))}" '
              f'data-tooltip="Resize" class="col-handle col-resize-handle col-resize-right"></span>')
    items = {} if is_live_only() else {STATEMENTS: str(chain)}
    return (f'<th class="snc-hover-hidden-parent col-header for-loop-col for-loop-fold-header{classes}"{span_attrs}'
            f'{_col_attrs(model, label, clip=False)}{_reorder_items(items)}><span class="col-header-inner">'
            f'<span class="col-name"{edit_attrs}>{html.escape(label)}</span>{_render_chain_trigger(value, model, chain)}'
            f'{resize}</span></th>')


def _render_fold_cell(value: ForLoopTable, model, i: int, col: int, folds: dict, classes: str = '') -> str:
    """A folded chain's cell: which branch iteration `i` took -- `if`, the
    elif's header, `else` -- a dash when none did, nothing when it never got
    to the chain, and hatched when a branch the chain is in wasn't taken."""
    k = folds[col]
    path = value.columns[col].path
    chain = path[k][0]
    label = _fold_label(value, chain)
    for step in path[:k]:
        took = branch_ran(value, i, step[0])
        if took is None:
            return f'<td class="list-table-cell{classes}"{_col_attrs(model, label)}></td>'
        if took != step[1]:
            return (f'<td class="list-table-cell for-loop-skipped{classes}"{_col_attrs(model, label)} '
                    f'data-tooltip="This iteration took another branch"></td>')
    took = branch_ran(value, i, chain)
    if took is None:
        text = ''
    elif took == NO_BRANCH:
        text = '<span class="for-loop-no-branch" data-tooltip="No branch ran">—</span>'
    else:
        header = _fold_headers(value, chain)[took]
        text = (f'<span class="for-loop-fold-branch branch-{header.split()[0]}">'
                f'{html.escape("if" if took == 0 else header)}</span>')
    return f'<td class="list-table-cell for-loop-fold-cell{classes}"{_col_attrs(model, label)}>{text}</td>'


def _render_fold_init(value: ForLoopTable, model, col: int, folds: dict, live_only: bool, classes: str = '') -> str:
    """A folded chain's init cell: where each accumulator in it starts, each
    double-clicked open as its own column's would be."""
    chain = value.columns[col].path[folds[col]][0]
    label = _fold_label(value, chain)
    members = [c for c, column in enumerate(value.columns)
               if column.accumulator and column.subject and any(step[0] == chain for step in column.path)]
    if not live_only and model.get('editing_init') in members:
        member = value.columns[model['editing_init']]
        return _render_box(model, tag='td', select_all=True, placeholder='Starting value',
                           tooltip=f'Sets {member.subject} before the loop')
    chips = []
    for c in members:
        column = value.columns[c]
        init = _init_of(value, c)
        text = html.escape(f'{column.subject} = {init}' if init is not None else f'set {column.subject}')
        if live_only:
            chips.append(f'<span class="snc-code">{text}</span>')
        else:
            chips.append(f'<span class="snc-code" snc-unfocused-clickable draggable="false" '
                         f'snc-mouse-down="{html.escape(repr(InitCellClick(col=c, label=column.label)))}" '
                         f'data-tooltip="Double-click to set where it starts">{text}</span>')
    return (f'<td class="list-table-cell for-loop-init-cell{classes}"{_col_attrs(model, label)}>'
            f'{" ".join(chips)}</td>')


def _indent(value: ForLoopTable, column: ForLoopColumn) -> str:
    """What a statement written over `column`'s, or beside it, is indented
    by: its own line's, in whatever branch it is in. A condition's beside is
    its branch's body, a level in from it."""
    if column.cond:
        return (column.indent or '') + value.body_indent[len(value.indent):]
    return column.indent if column.indent is not None else value.body_indent


def _parses(statement: str) -> bool:
    try:
        ast.parse(statement)
    except SyntaxError:
        return False
    return True


def _is_value(text: str) -> bool:
    """Whether `text` is an expression alone, as a starting value must be."""
    try:
        ast.parse(text, mode='eval')
    except SyntaxError:
        return False
    return True


def _list_name(value: ForLoopTable, subject: str) -> str:
    """A name for the list `subject` is collected into, that nothing in the
    loop's scope has: `elements` for `element`, `items_list` for `items`."""
    base = f'{subject}_list' if subject.endswith('s') else f'{subject}s'
    name, n = base, 2
    while name in value.defined:
        name, n = f'{base}{n}', n + 1
    return name


BOX_KEYS = ('adding_column', 'editing_column', 'editing_init', 'collecting_column', 'grouping_column',
            'adding_if', 'adding_elif', 'adding_inner', 'adding_loop', 'editing_inner_init', 'editing_nested')

# The boxes a new branch's condition is typed in, which nothing else closes
# by name: they are only ever in the model while open.
BRANCH_BOX_KEYS = ('adding_if', 'adding_elif')

# Those, the boxes writing a line into a loop nested in the body, a new loop
# into it, where an accumulator of a nested loop starts, and over a nested
# table's statement.
OPEN_ONLY_BOX_KEYS = BRANCH_BOX_KEYS + ('adding_inner', 'adding_loop', 'editing_inner_init', 'editing_nested',
                                         'init_level')

# What a box opening puts away: the menus it was opened from, and where an
# earlier Insert would have put the line.
MENU_KEYS = ('add_menu_open', 'col_menu', 'submenu', 'insert_at', 'row_menu', 'chain_menu')

# Join's separator, picked in its submenu (`join_free` being what its own box
# holds) and kept while the box naming the string is open: the list box it
# shares with Collect into List writes a join while one is in the model.
JOIN_KEYS = ('join_sep', 'join_free')

# The separators Join's submenu lists above its box for one of the user's own.
JOIN_SEPARATORS = ('', '\n')


def _box_open(model) -> bool:
    return bool(model.get('adding_column')) or any(model.get(k) is not None for k in BOX_KEYS[1:])


def _opened(model, key: str, col, text: str):
    """The model with one box open -- `key`, on column `col` -- holding
    `text`, and the (+) menu put away."""
    model = {k: v for k, v in model.items() if k not in MENU_KEYS + OPEN_ONLY_BOX_KEYS + JOIN_KEYS}
    return {**model, 'adding_column': False, 'editing_column': None, 'editing_init': None,
            'collecting_column': None, 'grouping_column': None, key: col, 'column_input': text}


def _render_box(model, tag: str = 'th', select_all: bool = False, placeholder: str = 'Line of code',
                tooltip: str = 'Written at the end of the loop', span_attrs: str = '',
                keyword: str = '', after: str = '') -> str:
    """The box code is typed in: a new column's, one being edited, a starting
    value, the name of a list a column is collected into, or -- after its
    `keyword`, `if` or `elif` -- a branch's condition. Multiline conditions
    use the same box with a textarea, so the browser keeps their newlines."""
    input_event = "lambda e: ColumnInput(value=e.get('value', ''))"
    select = ' snc-select-all' if select_all else ''
    lead = f'<span class="for-loop-box-keyword">{html.escape(keyword)}</span>' if keyword else ''
    text = model.get('column_input', '')
    multiline = bool(keyword and '\n' in text)
    field = 'textarea' if multiline else 'input'
    value_attr = '' if multiline else f' value="{html.escape(text)}"'
    field_attrs = f' rows="{text.count(chr(10)) + 1}"' if multiline else ' type="text"'
    ending = f'>{html.escape(text)}</textarea>' if multiline else ' />'
    return (f'<{tag}{span_attrs}><span class="snc-dropdown-trigger{" for-loop-branch-box" if keyword else ""}">'
            f'{lead}<{field}{field_attrs} class="col-input" autofocus{select} snc-unfocused-clickable spellcheck="false" '
            f'snc-input="{html.escape(input_event)}" '
            f'snc-blur="{html.escape(repr(ColumnInputBlur()))}"{value_attr} '
            f'placeholder="{html.escape(placeholder)}" '
            f'data-tooltip="{html.escape(tooltip)}"{ending}</span>{after}</{tag}>')


def _render_label(column: ForLoopColumn) -> str:
    """The column's label, the part of it that is the value shown underlined."""
    text = _text(column.label)
    shown, rest = text[:column.underline], text[column.underline:]
    if not shown:
        return html.escape(text)
    return f'<span class="for-loop-col-subject">{html.escape(shown)}</span>{html.escape(rest)}'


# A column's search, before anything is typed into it: the same shape as a
# table's, which is what lets its tally read its selection back out of it.
COLUMN_SEARCH_DEFAULT = {'compose': 'and', 'op': '==', 'text': '', 'exclude': False}

# The submenu slot holds the chips on the search row and the tally too; resting
# on the row a chip belongs to is not a way of leaving it.
SEARCH_CHIPS = ('op', 'compose')
TALLY_CHIPS = ('tally-sort', 'tally-count-op')
SORT_DIRECTIONS = (('asc', 'Ascending'), ('desc', 'Descending'))


def _column_search(model, label: str) -> dict:
    return {**COLUMN_SEARCH_DEFAULT, **((model.get('col_search') or {}).get(label) or {})}


def _set_column_search(model, label: str, **fields) -> dict:
    """The model with the search of the column labeled `label` changed."""
    searches = dict(model.get('col_search') or {})
    searches[label] = {**_column_search(model, label), **fields}
    return {**model, 'col_search': searches}


def _write_selection(model, label: str, literals, exclude: bool) -> dict:
    """A tally's selection written as its column's search, as a table writes
    it: nothing selected is no search, one value compares, several are a
    membership."""
    if not literals:
        return _set_column_search(model, label, op='==', text='', exclude=exclude)
    if len(literals) == 1:
        return _set_column_search(model, label, op='!=' if exclude else '==', text=literals[0], exclude=exclude)
    return _set_column_search(model, label, op='not in' if exclude else 'in', text=f'[{", ".join(literals)}]',
                              exclude=exclude)


def _eval(code: str, names: dict):
    return eval(code, {'math': math, **names})


def _row_names(value: ForLoopTable, row: Tuple[Any, ...]) -> dict:
    """What each of the loop's names held in one iteration, for a search to
    read: the names it binds, and those its statements set."""
    return {column.subject: cell for column, cell in zip(value.columns, row)
            if column.subject and cell is not NO_VALUE}


def _holds(code: str, names: dict, eval_in_scope=None) -> bool:
    try:
        if eval_in_scope is not None:
            names = {k: v for k, v in names.items() if k.isidentifier() and not keyword.iskeyword(k)}
            return bool(eval_in_scope(f'(lambda {", ".join(names)}: {code})')(**names))
        return bool(_eval(code, names))
    except Exception:
        return False


def _active_searches(value: ForLoopTable, model) -> List[Tuple[str, dict]]:
    return [(label, _column_search(model, label)) for label in _view_labels(value, model)
            if _column_search(model, label)['text'].strip()]


def _search_columns(value, model):
    """The table parser's expression keys paired with the loop's column labels."""
    return {column.subject: label for label in _view_labels(value, model)
            if (column := _view_column(value, label)).subject}


def _search_adapter(value, model):
    columns = _search_columns(value, model)
    return columns, {expr: _column_search(model, label) for expr, label in columns.items()}


def _search_text(value, model):
    # Older models have independent column searches. New edits keep the main
    # box and the rows in step, with the table's leftovers preserving hand code.
    if 'search_leftovers' in model:
        return model.get('search')
    columns, searches = _search_adapter(value, model)
    return compose_column_searches(list(columns), searches, _search_eval,
                                   [{'text': model['search']}] if model.get('search') else None)


def _search_eval(code):
    return _eval(code, {})


def _search_context(value, model, eval_in_scope=None):
    search = _search_text(value, model)
    return _search_context_for({'search': search}, source_expr='_snc_iterations',
                               eval_in_scope=eval_in_scope or _search_eval) if search else None


def _predicate(value, search, index, collection=None, eval_in_scope=None):
    try:
        val = (eval_in_scope or _search_eval)(search)
    except Exception:
        val = _UNEVALUABLE
    return replace_dollars_in_py_exp(_search_as_predicate(search, val),
                                    [_items(value)] + ([collection] if collection else []),
                                    index_exp=index)


def _matches(value: ForLoopTable, model, eval_in_scope=None) -> Optional[List[int]]:
    """Read the table's search forms against iterations, with raw loop names
    still bound to the values that iteration left."""
    search = _search_text(value, model)
    if not search:
        return None
    context = _search_context(value, model, eval_in_scope)
    if context and not context.get('is_predicate'):
        matched = _get_matching_indices(search, list(value.values), eval_in_scope or _search_eval)
    else:
        index = _unique_name(value, '_iteration')
        collection = _unique_name(value, '_iterations')
        code = _predicate(value, search, index, collection, eval_in_scope)
        items = []
        for row in value.values:
            try:
                items.append(_eval(_items(value), _row_names(value, row)))
            except Exception:
                items.append(NO_VALUE)
        matched = [i for i, row in enumerate(value.values)
                   if _holds(code, {**_row_names(value, row), index: i, collection: items}, eval_in_scope)]
    return matched[:1] if model.get('first_match') or model.get('tool') == 'pick' else matched


def _draw_order(value: ForLoopTable, model, n_rows: int) -> List[int]:
    """The iterations in the order they are drawn: the loop's, or a column's
    when it is sorted -- by value, or by how the values read when they won't
    order -- with the ones that never got to it last."""
    order = list(range(n_rows))
    sort = model.get('sort') or {}
    labels = _view_labels(value, model)
    if _splat_depth(sort.get('label', '')) or not sort or sort.get('label') not in labels or len(value.values) != n_rows:
        return order
    col = sort['label']
    def sort_value(i):
        try:
            return _value_at(value, i, col)
        except Exception:
            return NO_VALUE
    have = [i for i in order if sort_value(i) is not NO_VALUE]
    lacking = [i for i in order if i not in set(have)]
    reverse = sort.get('direction') == 'desc'
    try:
        have = sorted(have, key=sort_value, reverse=reverse)
    except Exception:
        have = sorted(have, key=lambda i: repr(sort_value(i)), reverse=reverse)
    return have + lacking


def _row_columns(value, model):
    # The table's expander reads each star in the scope of the enclosing
    # star. Fold plain ancestors into that expression before handing it over.
    columns = {}
    def walk(label, expression, into, depth=0):
        if depth >= MAX_SPLAT_DEPTH:
            return
        for sub in (model.get('subcols') or {}).get(label) or []:
            splat, inner = _split_splat(sub)
            composed = _compose_sub(inner, expression)
            target = into
            if splat:
                target = into.setdefault('*' + composed, {}).setdefault('cols', {})
            walk(_leaf_label(label, sub), '$' if splat else composed, target, depth + 1)
    for i, c in enumerate(value.columns):
        walk(c.label, f'$[{i}]', columns)
    return columns


def _expanded_rows(value, model):
    return _table_rows(value.values, _row_columns(value, model))


def _splat_depth(label):
    return sum(_split_splat(part)[0] for part in label.split(SUBCOL_SEP))


def _has_splats(model):
    return any(_split_splat(sub)[0] for subs in (model.get('subcols') or {}).values() for sub in subs)


def _render_restar(value, model, col):
    label = _view_column(value, col).label
    subs = (model.get('subcols') or {}).get(label) or []
    splat = _split_splat(label.split(SUBCOL_SEP)[-1])[0]
    if splat or subs == ['*$']:
        event, text = UnsplatColumnClick(col=label), 'Collapse lists to single cells'
    elif label.count(SUBCOL_SEP) < MAX_SPLAT_DEPTH and _rows_are_lists(_column_values(value, col, model)):
        event, text = SplatColumnClick(col=label), 'Expand list items into rows'
    else:
        return ''
    return _render_option(model, text, event).replace('snc-dropdown-option"', 'snc-dropdown-option col-expand-rows"')


def _subcols(model, value: ForLoopTable, shown: List[int]) -> dict:
    """The sub-columns of each drawn column that has any."""
    subs = model.get('subcols') or {}
    return {col: [SUBCOL_SEP.join(leaf.header) for leaf in _leaf_columns(_subcolumn_tree(model, value.columns[col].label))]
            for col in shown if subs.get(value.columns[col].label)}


def _leaf_label(label: str, sub: Optional[str]) -> str:
    return label if sub is None else f'{label}{SUBCOL_SEP}{sub}'


def _cell_key(i: int, label: str, sub: Optional[str]) -> str:
    return f'{i}{CELL_KEY_SEP}{_leaf_label(label, sub)}'


def _cell_value(value: ForLoopTable, i: int, col: int, sub: Optional[str], eval_in_scope=None):
    """What one cell holds: the value its statement left in iteration `i`, or
    -- under a sub-column -- that read through the sub-column's expression.
    NO_VALUE where there is none; a sub-column that won't read raises."""
    positions = str(i).split('.')
    index = int(positions[0])
    row = value.values[index] if index < len(value.values) else ()
    cell = row[col] if col < len(row) else NO_VALUE
    if cell is NO_VALUE or sub is None:
        return cell
    depth = 0
    for expr in sub.split(SUBCOL_SEP):
        splat, inner = _split_splat(expr)
        cell = eval_dollar_expr(inner, cell, eval_in_scope)
        if splat:
            depth += 1
            pos = int(positions[depth]) if depth < len(positions) else 0
            cell = cell[pos] if isinstance(cell, list) and pos < len(cell) else None
    return cell


def _child_value(value: ForLoopTable, key: str, eval_in_scope=None):
    """The value under a cell's child key, for an event routed to it."""
    i, leaf = key.split(CELL_KEY_SEP, 1)
    label, _, sub = leaf.partition(SUBCOL_SEP)
    col = next(n for n, column in enumerate(value.columns) if column.label == label)
    return _cell_value(value, i, col, sub or None, eval_in_scope)


def _has_cell(value: ForLoopTable, key: str) -> bool:
    """Whether the table has a value under a cell's child key: a row that
    ran, of a column it still has, that the iteration left a value in."""
    i, leaf = key.split(CELL_KEY_SEP, 1)
    label = leaf.partition(SUBCOL_SEP)[0]
    col = next((n for n, column in enumerate(value.columns) if column.label == label), None)
    root = i.split('.')[0]
    row = value.values[int(root)] if root.isdigit() and int(root) < len(value.values) else ()
    return col is not None and col < len(row) and row[col] is not NO_VALUE


def _cell_name(value: ForLoopTable, key: str) -> Optional[str]:
    """The name a cell's value goes by in the loop's body: its column's
    subject, which the body can read after the statement that set it. None
    for a condition, whose cell is its truth."""
    label, _, sub = key.split(CELL_KEY_SEP, 1)[1].partition(SUBCOL_SEP)
    column = next((c for c in value.columns if c.label == label), None)
    if column is None or column.cond or column.placeholder or not column.subject:
        return None
    return _view_column(value, _leaf_label(label, sub or None)).subject


def _cell_commands(value: ForLoopTable, msg: ChildEvent, name: Optional[str], commands: List[Any]) -> List[Any]:
    """What a cell's visualizer asked for, as the loop writes it. Code is a
    line beside the statement that made the value, reading the column's name
    -- as the line box writes one beside a column -- with its imports. A
    preview is taken by the table before this, as a table's is. A cell with
    no name writes nothing."""
    out: List[Any] = []
    for command in commands:
        if not is_new_code(command):
            # Text for the clipboard: pasted into the body, it reads the name.
            text = getattr(command, 'text', None)
            if name and isinstance(text, str) and CHILD_SOURCE_BINDER in text:
                command = replace(command, text=_against(text, name))
            out.append(command)
            continue
        if name is None:
            continue
        suggested, code, imports = command[0], command[1], command[2] if len(command) > 2 else ()
        code = _against(code, name)
        base = (suggested or '').replace(CHILD_SOURCE_BINDER, name.rpartition('.')[2])
        statement = (with_pass_body(_with_fresh_targets(value, code)) if opens_block(code)
                     else f'{_unique_name(value, base if base.isidentifier() else "result")} = {code}')
        if imports:
            out.append(AddImports(tuple(imports)))
        out.append(_written_beside(value, _column_named(value, msg.child_key), statement))
    return out


def _with_fresh_targets(value: ForLoopTable, code: str) -> str:
    """A loop header a cell wrote, with each name it binds that the loop's
    scope has already -- `for item in item:`, the cell being `item` --
    stepped past it (`item2`), and the reads of it in the lines under the
    header with it. Bound over, the outer loop's name would be the inner
    one's last value for the rest of the iteration."""
    try:
        loop = ast.parse(with_pass_body(code)).body[0]
    except (SyntaxError, IndexError):
        return code
    if not isinstance(loop, (ast.For, ast.AsyncFor)):
        return code
    taken = set(value.defined) | set(value.targets) | {
        n.id for n in ast.walk(loop) if isinstance(n, ast.Name)}
    renames: List[Tuple[Any, str]] = []
    for name in dict.fromkeys(n.id for n in ast.walk(loop.target) if isinstance(n, ast.Name)):
        if name not in value.defined and name not in value.targets:
            continue
        fresh, n = f'{name}2', 3
        while fresh in taken:
            fresh, n = f'{name}{n}', n + 1
        taken.add(fresh)
        reads = _BindingReads(name)
        for stmt in loop.body:
            reads.visit(stmt)
        renames += [(node, fresh) for node in ast.walk(loop.target)
                    if isinstance(node, ast.Name) and node.id == name]
        renames += [(node, fresh) for node in reads.nodes]
    return _replaced_source(code, renames) if renames else code


def _preview_cell(model, value, msg, code):
    """Keep a table's phantom on its source leaf; its dollars read the
    recorded parent column, just as a plain table sub-column's do."""
    had = _phantom(model.get('columns'))
    columns = {c.label: {'cols': _subcolumn_tree(model, c.label)} for c in value.columns}
    model['columns'] = columns
    leaf = msg.child_key.split(CELL_KEY_SEP, 1)[1]
    _, *subs = leaf.split(SUBCOL_SEP)
    parent = '$'
    for sub in subs:
        parent = _compose_sub(sub, parent)
    expr = nest_generated_expr(code[1], parent)
    key = _set_phantom(model, leaf, expr)
    if key is not None and (had is None or had[0] != leaf):
        model['_scroll_to_cell'] = key


def _preview_for(model, column):
    found = _phantom(model.get('columns'))
    return found if found and found[0].split(SUBCOL_SEP)[0] == column.label else None


def _render_phantom(value, model, i, col, get_visualizer, eval_in_scope):
    expr = _preview_for(model, value.columns[col])[1]
    attrs = (f' class="phantom" data-col="{repr(html.escape(expr))}" '
             f'snc-mouse-down="{html.escape(repr(PhantomColumnCommit()))}"')
    drawn = ''
    try:
        cell = _cell_value(value, i, col, None)
        if cell is not NO_VALUE and not cell_skipped(value, i, col):
            cell = eval_dollar_expr(expr, cell, _phantom_scope(eval_in_scope or (lambda code: eval(code)), expr))
            if get_visualizer is None:
                drawn = f'<span class="snc-code">{html.escape(truncate_repr(cell, 120))}</span>'
            else:
                vis = get_visualizer(cell)
                nesting = child_nesting_kwargs({'_config_persist': False}, expr, vis.init_model)
                cm = call_with_supported_kwargs(vis.init_model, cell, get_visualizer,
                                                eval_in_scope=eval_in_scope, **nesting)
                drawn = call_with_supported_kwargs(vis.visualize, cell, cm, get_visualizer,
                                                   eval_in_scope=eval_in_scope, small=True, var_and_exp=None)
    except Exception as e:
        drawn = '' if _reads_field(expr) else error_html(e)
    return f'<td{attrs}>{drawn}</td>'


def _against(code: str, name: str) -> str:
    """A cell's code, bound to a name for it, written against the column's
    name instead -- without the parentheses the binder is swapped for, which
    are for an expression and which a name needs none of."""
    return nest_generated_expr(code, name).replace(f'({name})', name)


def _column_named(value: ForLoopTable, key: str) -> ForLoopColumn:
    label = key.split(CELL_KEY_SEP, 1)[1].partition(SUBCOL_SEP)[0]
    return next(c for c in value.columns if c.label == label)


def _written_beside(value: ForLoopTable, column: ForLoopColumn, statement: str):
    """`statement` written just after `column`'s, in its branch -- one written
    on its `if`'s line opens out to take it, as the line box's does."""
    one = _one_liner(value, column)
    if one is not None:
        return _opened_out(value, one, [one[3], *statement.split("\n")])
    return InsertLines(((_beside(value, column, True), '\n'.join(_indent(value, column) + line for line in statement.split('\n'))),))


def _show_or_hide_all(model, value: ForLoopTable, label: str, show: bool, get_visualizer):
    """The model with every field the column labeled `label`'s values have
    spread into sub-columns (`show`) or none of them, the user's own kept."""
    col = label if label in _view_labels(value, model) else None
    if col is None:
        return model
    subs = dict(model.get('subcols') or {})
    candidates = _subcol_candidates(value, col, get_visualizer, model)
    kept = [expr for expr in subs.get(label) or [] if expr not in candidates]
    subs[label] = (kept + candidates) if show else kept
    return {**model, 'subcols': subs}


def _answer_held_subcol_all(value: ForLoopTable, model, get_visualizer) -> None:
    """Apply the Show all and Hide all the running table kept (see _update),
    now that there are values to find the fields in."""
    if value.running:
        return
    for label, show in model.pop('held_subcol_all', None) or []:
        model['subcols'] = _show_or_hide_all(model, value, label, show, get_visualizer).get('subcols')


def _subcol_candidates(value: ForLoopTable, col: int, get_visualizer, model=None) -> List[str]:
    """The fields a column's values have, as a table's Subcolumns finds them."""
    values = _column_values(value, col, model)
    if get_visualizer is None or not values:
        return []
    return _get_all_possible_columns(values, get_visualizer) or []


# The tools of the corner's toolbar: a table's Normal and Pick.
TOOLS = _TOOL_TOOLBAR_TOOLS

def _condition(value: ForLoopTable, model, eval_in_scope=None) -> Optional[str]:
    """The search, as the condition loop code would test: the footer's, and
    each column's in turn, composed as it says. '' when nothing is searched for;
    None when it can't be written -- a search that isn't Python, or one on a
    column with no name to compare."""
    search = _search_text(value, model)
    if not search:
        return ''
    context = _search_context(value, model, eval_in_scope)
    if not context:
        return None
    index = _unique_name(value, '_iteration')
    if context.get('is_slice'):
        # The table clamps slices to the recorded row range. An iteration
        # counter is already nonnegative and the loop supplies the upper bound.
        start, stop = context['slice_start'], context['slice_stop']
        try:
            if any(part and type(ast.literal_eval(part)) is not int for part in (start, stop)):
                return None
        except Exception:
            return None
        return f'{start} <= {index}' + (f' < {stop}' if stop else '') if start else (
            f'{index} < {stop}' if stop else 'True')
    if context.get('is_index'):
        return f'{index} == ({context["index_expr"]})'
    if context.get('is_multi_index'):
        return f'{index} in ({context["indices_expr"]})'
    if not context.get('is_predicate'):
        # Broadcast slices and collections of ranges have no loop code form.
        return None
    code = _predicate(value, search, index, eval_in_scope=eval_in_scope)
    return code if _is_value(code) else None


def _items(value: ForLoopTable, subjects: Optional[List[str]] = None) -> str:
    """What one iteration hands over: the names given, or those the loop binds
    -- a tuple of several."""
    names = subjects or list(value.targets) or [c.subject for c in value.columns if c.subject][:1]
    return names[0] if len(names) == 1 else f'({", ".join(names)})'


def _guarded(value: ForLoopTable, condition: str, step: str, negate: bool = False) -> str:
    """`step` at the end of the body, under the condition when there is one."""
    indent = value.body_indent
    if not condition:
        return f'{indent}{step}'
    test = f'not ({condition})' if negate else condition
    return f'{indent}if {test}:\n{indent}    {step}'


def _pick_columns(value, model):
    """A table's drawn-column ids, with dollars reading a recorded row's names."""
    shown = [i for i, column in enumerate(value.columns)
             if column.label not in (model.get('hidden_columns') or [])]
    shown, folds = _folds(value, model, shown)
    subs = _subcols(model, value, [i for i in shown if i not in folds])
    return [_leaf_label(value.columns[i].label, sub)
            for i in shown if i not in folds for sub in (subs.get(i) or [None])
            if _view_column(value, _leaf_label(value.columns[i].label, sub)).subject]


def _pick_model(value, model):
    return {**model, 'columns': [f'$[{label!r}]' for label in _pick_columns(value, model)]}


def _pick_action_code(value, model, action, condition):
    """A table's extraction, built as the iterations run rather than sliced
    out of a list. Pre/post refer to the first matching iteration only."""
    if action != ('filter' if condition else 'extract'):
        return []
    pm = _pick_model(value, model)
    bands = _pick_bands_by_column(pm)
    if not bands:
        return []
    labels = _pick_columns(value, model)
    # Like Collect into List, never collect repeated references to an
    # accumulator changed in place. A step at the body's end also cannot
    # account for an iteration that leaves before it gets there.
    for i, label in enumerate(labels):
        column = _view_column(value, label)
        if f'col_{i}' in bands and column.in_place:
            return []
    if value.source:
        try:
            body = ast.parse(textwrap.dedent('\n'.join(value.source)))
        except SyntaxError:
            return []
        if any(isinstance(node, (ast.Break, ast.Continue, ast.Return, ast.Raise)) for node in ast.walk(body)):
            return []
    index = _unique_name(value, '_iteration')
    subjects = {'idx': index, **{f'col_{i}': _view_column(value, label).subject
                               for i, label in enumerate(labels)}}
    # Use the table's decision about zipping columns over one shared range.
    shared = _pick_shared_range(bands)
    components = []
    if len(bands) > 1 and shared is not None:
        ids = [col for col in subjects if col in bands]
        components.append((set(bands[ids[0]]), _items(value, [subjects[col] for col in ids])))
    else:
        for col in subjects:
            chosen = bands.get(col, set())
            if _pick_shared_range({col: chosen}) is not None:
                components.append((chosen, subjects[col]))
            else:
                components.extend(({band}, subjects[col]) for band in PICK_BANDS if band in chosen)
    if not components:
        return []
    name = _unique_name(value, 'matching')
    if not condition:
        # Without a search all selected columns cover the same run of rows.
        item = _items(value, [subjects[col] for col in subjects if col in bands])
        return [InsertLines(((value.line - 1, f'{value.indent}{name} = []'),
                             (_body_end(value), f'{value.body_indent}{name}.append({item})')))]
    reserved = value
    def fresh(base):
        nonlocal reserved
        result = _unique_name(reserved, base)
        reserved = replace(reserved, defined=reserved.defined | {result})
        return result
    found, band_name = fresh('_matched'), fresh('_band')
    init = [f'{name} = None', f'{found} = False']
    body = [f'if {found}:', f"    {band_name} = 'post'", f'elif {condition}:',
            f'    {found} = True', f"    {band_name} = 'match'", 'else:', f"    {band_name} = 'pre'"]
    answers = []
    for chosen, subject in components:
        part = fresh('_picked')
        scalar = chosen == {'match'}
        init.append(f'{part} = ' + ('None' if scalar else '[]'))
        test = 'True' if 'all' in chosen else f'{band_name} in {tuple(b for b in PICK_BANDS if b in chosen)!r}'
        body += [f'if {test}:', f'    {part} = {subject}' if scalar else f'    {part}.append({subject})']
        answers.append(part)
    body += [f'if {found}:', f'    {name} = {_items(value, answers)}']
    return [InsertLines(((value.line - 1, '\n'.join(value.indent + line for line in init)),
                         (_body_end(value), '\n'.join(value.body_indent + line for line in body))))]


def _action_code(value: ForLoopTable, model, action: str, eval_in_scope=None) -> List[Any]:
    if _has_splats(model):
        return []
    commands = _action_code_without_index(value, model, action, eval_in_scope)
    index = _unique_name(value, '_iteration')
    if commands and any(index in {node.id for node in ast.walk(ast.parse(textwrap.dedent(text)))
                                     if isinstance(node, ast.Name)}
                            for command in commands for _, text in command.lines):
        # The displayed itr is runner metadata, not a name in the program.
        # Count at the top, so continue (including Filter's) still counts it.
        init = (value.line - 1, f'{value.indent}{index} = -1')
        step = (value.body_lines[0] - 1, f'{value.body_indent}{index} += 1')
        commands = [InsertLines(tuple(
            (after, '\n'.join(text for at, text in (init, step, *command.lines) if at == after))
            for after in dict.fromkeys(at for at, _ in (init, step, *command.lines))))
                    for command in commands]
    return commands


def _action_code_without_index(value: ForLoopTable, model, action: str, eval_in_scope=None) -> List[Any]:
    """What a footer button writes: a name above the loop and a line at the
    end of its body that builds it up over the iterations the search holds for
    -- or, for Filter, a line at the top skipping the rest."""
    condition = _condition(value, model, eval_in_scope)
    if condition is None or (not condition and action in ('filter', 'any', 'all', 'if')):
        return []
    if action == 'if':
        # A column's search row: the search as a branch of its own, holding a
        # pass to be written over.
        return [InsertLines(((_body_end(value), _new_branch(value, value.body_indent, f'if {condition}')),))]
    if model.get('tool') == 'pick':
        return _pick_action_code(value, model, action, condition)
    item = _items(value)
    end = _body_end(value)
    above = value.line - 1
    if action == 'filter':
        if value.keyword == 'while':
            # A `while` ends by what its body does: a `continue` at its top
            # would skip that too, and loop forever.
            return []
        return [InsertLines(((value.body_lines[0] - 1, _guarded(value, condition, 'continue', negate=True)),))]
    if action == 'count':
        name = _unique_name(value, 'n_matching' if condition else 'n_iterations')
        return [InsertLines(((above, f'{value.indent}{name} = 0'), (end, _guarded(value, condition, f'{name} += 1'))))]
    if action == 'extract' and model.get('first_match') and condition:
        name = _unique_name(value, 'first_matching')
        return [InsertLines(((above, f'{value.indent}{name} = None'),
                             (end, _guarded(value, f'{name} is None and {condition}', f'{name} = {item}'))))]
    if action == 'extract':
        name = _unique_name(value, 'matching')
        return [InsertLines(((above, f'{value.indent}{name} = []'),
                             (end, _guarded(value, condition, f'{name}.append({item})'))))]
    if action == 'any':
        name = _unique_name(value, 'any_matching')
        return [InsertLines(((above, f'{value.indent}{name} = False'),
                             (end, _guarded(value, condition, f'{name} = True'))))]
    if action == 'all':
        name = _unique_name(value, 'all_matching')
        return [InsertLines(((above, f'{value.indent}{name} = True'),
                             (end, _guarded(value, condition, f'{name} = False', negate=True))))]
    return []


def _row_literals(value: ForLoopTable, i: int, bound_only: bool) -> List[Tuple[str, str]]:
    """(name, literal) of each name iteration `i` held that can be written as
    Python: the names the loop binds, or every name it has."""
    row = value.values[i] if i < len(value.values) else ()
    out = []
    for column, cell in zip(value.columns, row):
        if not column.subject or cell is NO_VALUE or (bound_only and column.span is not None):
            continue
        literal = _tally_literal(cell)
        if literal is not None and column.subject not in dict(out):
            out.append((column.subject, literal))
    return out


def _row_condition(value: ForLoopTable, i: int) -> Optional[str]:
    literals = _row_literals(value, i, bound_only=True)
    if not literals or len(literals) < len([c for c in value.columns if c.span is None and c.subject]):
        return None
    return ' and '.join(f'{name} == {literal}' for name, literal in literals)


def _row_action_code(value: ForLoopTable, i: int, action: str) -> List[Any]:
    if action in ('skip', 'stop'):
        condition = _row_condition(value, i)
        if condition is None:
            return []
        step = 'continue' if action == 'skip' else 'break'
        return [InsertLines(((value.body_lines[0] - 1, f'{value.body_indent}if {condition}: {step}'),))]
    if action == 'extract':
        literals = _row_literals(value, i, bound_only=False)
        if not literals:
            return []
        name = _unique_name(value, f'row_{i}')
        cells = ', '.join(f'{n!r}: {literal}' for n, literal in literals)
        return [InsertLines(((value.end_line, f'{value.indent}{name} = {{{cells}}}'),))]
    return []


def _render_row_menu(value: ForLoopTable, model, i: int) -> str:
    """Iteration `i`'s ▾ and its menu, as a table row's."""
    is_open = model.get('row_menu') == i
    panel = ''
    if is_open:
        condition = _row_condition(value, i)
        options = [(f'Skip Iterations Where {condition}' if condition else 'Skip Iterations Like This',
                    'skip', condition is not None),
                   (f'Stop at the First Where {condition}' if condition else 'Stop at the First Like This',
                    'stop', condition is not None),
                   ('Extract Row Cells', 'extract', bool(_row_literals(value, i, bound_only=False)))]
        rows = ''.join(_render_option(model, text, RowActionClick(row=i, action=action) if enabled else None)
                       for text, action, enabled in options)
        panel = (f'<div class="snc-dropdown-panel flyout row-menu-panel" snc-dropdown-align="flyout" '
                 f'snc-dismiss="{html.escape(repr(ColumnMenuDismiss()))}">{rows}</div><!--/row-menu-->')
    open_class = ' open' if is_open else ''
    return (f'<span class="snc-dropdown-trigger row-menu-trigger{open_class}"><span class="row-menu{open_class}" '
            f'data-tooltip="Row actions"{_press(RowMenuToggle(row=i))}>▾</span>{panel}</span>')


def _press(event) -> str:
    """What a row of a menu sends when pressed, focused or not."""
    return f' snc-unfocused-clickable draggable="false" snc-mouse-down="{html.escape(repr(event))}"'


def _dwell(model, opens: Optional[str] = None, owns=()) -> str:
    """What resting on a row of the column menu does, as a table's: a row with
    a submenu opens it, the rest put away the one open -- unless it is one of
    the chips the row `owns`. Only where that would change something -- every
    event costs a run."""
    if model.get('submenu') == opens or (opens is None and model.get('submenu') in owns):
        return ''
    return f' snc-dwell="{html.escape(repr(SubmenuDwell(submenu=opens)))}"'


def _render_option(model, text: str, event, tooltip: str = '') -> str:
    """A plain row of the column menu: inert without an event."""
    tip = f' data-tooltip="{html.escape(tooltip)}"' if tooltip else ''
    if event is None:
        return (f'<div class="snc-dropdown-option unselectable"{_dwell(model)}{tip}>'
                f'<span class="snc-dropdown-option-label">{html.escape(text)}</span></div>')
    return (f'<div class="snc-dropdown-option"{_dwell(model)}{tip}>'
            f'<span class="snc-dropdown-option-label"{_press(event)}>{html.escape(text)}</span></div>')


def _render_submenu_row(model, submenu: str, text: str, tooltip: str, panel) -> str:
    """A row of the column menu that opens a submenu flying out of it."""
    is_open = model.get('submenu') == submenu
    return (f'<div class="snc-dropdown-trigger col-compute col-{submenu}"{_dwell(model, submenu)}>'
            f'<div class="snc-dropdown-option col-compute-trigger{" open" if is_open else ""}" '
            f'data-tooltip="{html.escape(tooltip)}"{_press(SubmenuToggle(submenu=submenu))}>'
            f'<span class="snc-dropdown-option-label col-compute-title">{html.escape(text)}</span>'
            f'<span class="submenu-right-arrow">▸</span></div>'
            f'{panel() if is_open else ""}</div>')


def _render_column_menu(value: ForLoopTable, model, col: int, get_visualizer=None) -> str:
    """What can be done to a whole column, in a table's order: Remove and
    Insert, then the rows that ask about its values. A condition has no line
    of its own to remove or write left of, nor a name to group by, retype or
    collect, so it only gets the rows that read its values, and Insert Right,
    which writes at the top of its branch."""
    column = _view_column(value, col)
    label = column.label
    if (model.get('subcols') or {}).get(label) == ['*$']:
        return _render_column_menu(value, model, _leaf_label(label, '*$'), get_visualizer)
    statement = column.span is not None
    # (row, whether a condition gets it too)
    rows = [
        (_render_search_row(model, label) if not _splat_depth(label) else '', True),
        (_render_restar(value, model, col), True),
        *([(_render_option(model, 'Edit Iterable', ColumnClick(col, label, iterable=True)), False)]
          if label in value.targets and column.span is None else []),
        (_render_option(model, 'Remove', DeleteColumnClick(col=col, label=label)
                        if statement and not (column.placeholder and _text(label) == 'pass') else None,
                        '' if statement else 'A name the loop binds has no line to remove'), False),
        (_render_option(model, 'Insert Left', InsertColumnClick(col=col, label=label, after=False)
                        if statement else None), False),
        (_render_option(model, 'Insert Right', InsertColumnClick(col=col, label=label, after=True)), True),
        ('<div class="col-compute-sep"></div>', True),
        (_render_submenu_row(model, 'subcols', 'Subcolumns', 'Spread this column across several',
                             lambda: _render_subcol_panel(value, model, col, get_visualizer)), False),
        (_render_submenu_row(model, 'sort', 'Sort', 'Draw the iterations in this column\'s order',
                             lambda: '' if _splat_depth(label) else _render_sort_panel(model, label)), True),
        (_render_option(model, 'Group By', GroupByClick(col=col, label=label) if column.subject else None,
                        f'Every iteration, grouped by {column.subject}' if column.subject else ''), False),
        (_render_submenu_row(model, 'convert', 'Change Type', "Read this column's values as another type",
                             lambda: _render_convert_panel(value, col)), False),
        (_render_submenu_row(model, 'compute', 'Compute', 'Summarize this column',
                             lambda: _render_compute_panel(value, model, col)), True),
        (_render_option(model, 'Collect into List', CollectClick(col=col, label=label)
                        if _collectable(value, col, label) is not None else None,
                        f'A list of every {column.subject}, built as the loop runs' if column.subject else ''),
         False),
        (_render_submenu_row(model, 'join', 'Join', f'Every {column.subject} joined into one string',
                             lambda: _render_join_panel(model, col, label))
         if _collectable(value, col, label) is not None and not is_live_only()
         else _render_option(model, 'Join', None), False),
        ('<div class="col-compute-sep"></div>', True),
        (_render_tally(value, model, col), True),
    ]
    if isinstance(col, str) and SUBCOL_SEP in col:
        rows = [
            (_render_search_row(model, label) if not _splat_depth(label) else '', True),
        (_render_restar(value, model, col), True),
        *([(_render_option(model, 'Edit Iterable', ColumnClick(col, label, iterable=True)), False)]
          if label in value.targets and column.span is None else []),
            (_render_option(model, 'Hide', ColumnToggle(label=label)), True),
            (_render_submenu_row(model, 'subcols', 'Subcolumns', 'Spread this column across several',
                                 lambda: _render_subcol_panel(value, model, col, get_visualizer)), True),
            (_render_submenu_row(model, 'sort', 'Sort', "Draw the iterations in this column's order",
                                 lambda: '' if _splat_depth(label) else _render_sort_panel(model, label)), True),
            (_render_submenu_row(model, 'compute', 'Compute', 'Summarize this column',
                                 lambda: _render_compute_panel(value, model, col)), True),
            (_render_tally(value, model, col), True),
        ]
    if column.placeholder:
        # A line with no value: only what writes beside it, or takes it out.
        rows = rows[1:4]
    if column.loop:
        # Its cells are tables, which nothing that reads a column's values
        # reads: what writes beside it or takes it out, and what writes in it.
        opened = _loop_open(model, column.span[0])
        rows = [(_render_option(model, 'Collapse' if opened else 'Expand', LoopToggle(line=column.span[0]),
                                'Draw each iteration as a line saying what this loop did' if opened
                                else "Draw each iteration's table"), False),
                (_render_option(model, 'Remove', DeleteColumnClick(col=col, label=label)), False),
                (_render_option(model, 'Insert Left', InsertColumnClick(col=col, label=label, after=False)), False),
                (_render_option(model, 'Insert Right', InsertColumnClick(col=col, label=label, after=True)), False),
                (_render_option(model, 'Add Column Inside', AddInnerColumnClick(line=column.span[0]),
                                "A line at the end of this loop's body"), False)]
    shown = ''.join(row for row, for_cond in rows if for_cond or not column.cond)
    # The panel keeps room at its top for the search row laid over it; one
    # drawn without -- a loop's, a placeholder's, a spread list's -- gives it back.
    no_search = '' if 'col-search-input' in shown else ' col-menu-no-search'
    return (f'<div class="snc-dropdown-panel flyout col-menu-panel{no_search}" snc-dropdown-align="flyout" '
            f'snc-dismiss="{html.escape(repr(ColumnMenuDismiss()))}">{shown}</div><!--/col-menu-->')


def _render_join_panel(model, col: int, label: str) -> str:
    """Join's submenu: a row per separator it lists, each written as the
    string literal it will be, then a box for one of the user's own, typed as
    it reads."""
    rows = [f'<div class="col-compute-row col-join-row">'
            f'<span class="col-compute-toggle"{_press(JoinClick(col=col, label=label, sep=sep))}>'
            f'<span class="col-compute-name">{html.escape(repr(sep))}</span></span></div>'
            for sep in JOIN_SEPARATORS]
    free = model.get('join_free') or {}
    text = free.get('text', '') if free.get('label') == label else ''
    input_event = f"lambda e: JoinSepInput(label={label!r}, value=e.get('value', ''))"
    rows.append(f'<div class="col-compute-row col-join-row col-join-free">'
                f'<input type="text" class="col-compute-expr col-join-sep search-box" snc-unfocused-clickable spellcheck="false" '
                f'snc-input="{html.escape(input_event)}" '
                f'snc-key-down="{html.escape(repr(JoinSepKeyDown(col=col, label=label)))}" '
                f'value="{html.escape(text)}" placeholder="Separator" '
                f'data-tooltip="Typed as it reads. Enter picks it" /></div>')
    return _submenu('join', rows)


def _render_chip(model, chip: str, current: str, options, make_event, chip_class: str, tooltip: str = '',
                 label=_column_search_value_label) -> str:
    """One of the small drop-downs in a column's menu -- the search row's two,
    and the tally's -- held open by the submenu slot, as a table's are."""
    is_open = model.get('submenu') == chip
    panel = ''
    if is_open:
        rows = ''.join(f'<div class="snc-dropdown-option{" selected" if option == current else ""}"'
                       f'{_press(make_event(option))}>{label(option)}</div>' for option in options)
        panel = f'<div class="snc-dropdown-panel flyout col-search-chip-panel" snc-dropdown-align="flyout">{rows}</div>'
    tip = f' data-tooltip="{html.escape(tooltip)}"' if tooltip else ''
    return (f'<span class="snc-dropdown-trigger"><span class="col-search-chip {chip_class}{" open" if is_open else ""}"'
            f'{tip}{_press(SubmenuToggle(submenu=chip))}>{label(current)}'
            f'<span class="col-search-chip-arrow">▾</span></span>{panel}</span>')


def _render_search_row(model, label: str) -> str:
    """A column's search, atop its menu as a table's is: what its value is
    compared against, the comparison, and how it goes with the searches
    before it. Enter in it writes the search as an `if`; Escape walks out of
    the menu a level at a time."""
    search = _column_search(model, label)
    op = _render_chip(model, 'op', search['op'], COLUMN_SEARCH_OPS,
                      lambda v: ColumnSearchOpSelect(label=label, op=v), 'col-search-op', 'Search Operation')
    compose = _render_chip(model, 'compose', search['compose'], COLUMN_SEARCH_COMPOSE,
                           lambda v: ColumnSearchComposeSelect(label=label, compose=v), 'col-search-compose',
                           "How this composes with the other searches")
    input_event = f"lambda e: ColumnSearchInput(label={label!r}, value=e.get('value', ''))"
    return (f'<div class="col-search-area"{_dwell(model, owns=SEARCH_CHIPS)}><div class="search-box-wrapper">'
            f'<input type="text" class="col-search-input search-box" snc-unfocused-clickable spellcheck="false" '
            f'snc-input="{html.escape(input_event)}" '
            f'snc-key-down="{html.escape(repr(ColumnSearchKeyDown(label=label)))}" '
            f'value="{html.escape(search["text"])}" placeholder="Search" '
            f'data-tooltip="$ is this column\'s value. Enter writes the search as an if" />'
            f'<span class="col-search-chips-right">{op}{compose}</span></div></div>')


def _render_subcol_panel(value: ForLoopTable, model, col: int, get_visualizer=None) -> str:
    """Show all and Hide all, a box per field the column's values have, then
    the sub-columns of the user's own and a box to write another."""
    label = _view_column(value, col).label
    subs = (model.get('subcols') or {}).get(label) or []
    candidates = _subcol_candidates(value, col, get_visualizer, model)

    def row(text: str, event, checked: Optional[bool]) -> str:
        check = '<span class="col-compute-nocheck"></span>' if checked is None else _check(checked)
        return (f'<div class="col-compute-row col-subcol-row{" checked" if checked else ""}">'
                f'<span class="col-compute-toggle"{_press(event)}>{check}'
                f'<span class="col-compute-name">{html.escape(text)}</span></span></div>')

    rows = [row('Show all', SubcolShowAll(label=label), None), row('Hide all', SubcolHideAll(label=label), None)]
    if candidates:
        rows.append('<div class="col-compute-sep"></div>')
        rows += [row(expr, SubcolToggle(label=label, expr=expr), expr in subs) for expr in candidates]
    rows.append('<div class="col-compute-sep"></div>')
    rows += [row(expr, SubcolToggle(label=label, expr=expr), True) for expr in subs if expr not in candidates]
    free = model.get('subcol_free') or {}
    text = free.get('text', '') if free.get('label') == label else ''
    input_event = f"lambda e: SubcolExprInput(label={label!r}, value=e.get('value', ''))"
    rows.append(f'<div class="col-compute-row col-subcol-row col-subcol-free">'
                f'<input type="text" class="col-compute-expr search-box" snc-unfocused-clickable spellcheck="false" '
                f'snc-input="{html.escape(input_event)}" snc-key-down="{html.escape(repr(ColumnKeyDown()))}" '
                f'value="{html.escape(text)}" placeholder="Subcolumn" '
                f'data-tooltip="$ is this column\'s value" /></div>')
    return _submenu('subcol', rows)


def _render_sort_panel(model, label: str) -> str:
    """Ascending and Descending, ticked while the iterations are drawn so."""
    sort = model.get('sort') or {}
    rows = []
    for direction, name in SORT_DIRECTIONS:
        checked = sort.get('label') == label and sort.get('direction') == direction
        rows.append(f'<div class="col-compute-row col-sort-row{" checked" if checked else ""}">'
                    f'<span class="col-compute-toggle"{_press(SortToggle(label=label, direction=direction))}>'
                    f'{_check(checked)}<span class="col-compute-name">{name}</span></span></div>')
    return _submenu('sort', rows)


def _render_tally(value: ForLoopTable, model, col: int) -> str:
    """Each value the column took and how many iterations took it, as a
    table's tally: ticked to search for them, narrowed by what they read as
    or how often they occur, and listed in the order picked."""
    label = _view_column(value, col).label
    values = _column_values(value, col, model)
    tally = _tally(values) if values is not None else None
    dwell = _dwell(model, owns=TALLY_CHIPS)
    if tally is None:
        return ''
    if not isinstance(tally, dict):
        return f'<div class="col-tally"{dwell}><div class="col-tally-note">{_TALLY_NOTES[tally]}</div></div>'
    selected, exclude = _tally_selection(_column_search(model, label))
    rows = _tally_rows(tally, model)
    extreme = _tally_extreme(model, rows)
    items = []
    for text, count, literal in rows:
        if not _tally_lists(model, text, count, extreme):
            continue
        shown = html.escape(text if len(text) <= 60 else text[:59] + '…')
        if literal is None or _splat_depth(label):
            items.append(f'<div class="col-tally-row unselectable">{_check(False, disabled=True)}'
                         f'<span class="col-tally-item snc-code"{py_exp_attrs(literal)}>{shown}</span>'
                         f'<span class="col-tally-count"{py_exp_attrs(str(count), align="right")}>{count}</span></div>')
            continue
        checked = literal in selected
        items.append(f'<div class="col-tally-row{" checked" if checked else ""}"'
                     f'{_press(TallyItemToggle(label=label, literal=literal))}>{_check(checked)}'
                     f'<span class="col-tally-item snc-code"{py_exp_attrs(literal)}>{shown}</span>'
                     f'<span class="col-tally-count"{py_exp_attrs(str(count), align="right")}>{count}</span></div>')
    filter_event = f"lambda e: TallyFilterInput(label={label!r}, value=e.get('value', ''))"
    count_event = f"lambda e: TallyCountFilterInput(label={label!r}, value=e.get('value', ''))"
    count_op = _tally_count_op(model)
    extreme_op = count_op in TALLY_COUNT_EXTREME_OPS
    count_box = (f'<div class="search-box-wrapper col-tally-count-box">'
                 f'<input type="text" class="col-tally-count-filter search-box" snc-unfocused-clickable '
                 f'snc-input="{html.escape(count_event)}" '
                 f'value="{"" if extreme_op else html.escape(model.get("tally_count_filter") or "")}" '
                 f'placeholder="{"" if extreme_op else "N"}" spellcheck="false"{" disabled" if extreme_op else ""} />'
                 f'<span class="col-search-chips">'
                 + _render_chip(model, 'tally-count-op', count_op, TALLY_COUNT_OPS,
                                lambda v: TallyCountOpSelect(label=label, op=v), 'col-tally-count-op',
                                label=_tally_count_op_label)
                 + '</span></div>')
    sort = _render_chip(model, 'tally-sort', _tally_sort(model), TALLY_SORTS, lambda v: TallySortSelect(sort=v),
                        'col-tally-sort', 'Order the values are listed in', _tally_sort_label)
    controls = (f'<div class="col-tally-controls">'
                f'<span class="col-search-chip" data-tooltip="Select every value shown"'
                f'{_press(TallySelectAll(label=label))}>All</span>'
                f'<span class="col-search-chip" data-tooltip="Select none of the values shown"'
                f'{_press(TallySelectNone(label=label))}>None</span>'
                f'<span class="col-tally-exclude{" checked" if exclude else ""}" '
                f'data-tooltip="Search for everything but the selected values"'
                f'{_press(TallyExcludeToggle(label=label))}>Exclude</span>'
                f'{_render_tally_filter(value, model)}'
                f'<div class="col-tally-sort-box"><div class="col-tally-sort-icon">{ICONS["sort"]}</div>{sort}</div>'
                f'</div>')
    if _splat_depth(label):
        controls = sort
    recorded = _recorded_of(value)
    heading = f'Tally of the first {recorded[0]}' if recorded else 'Tally'
    body = (f'<div class="col-tally-list-header"><span class="col-tally-item-header">{heading}</span>'
            f'<span class="col-tally-count-header">Counts {count_box}</span></div>')
    body += (f'<div class="col-tally-list">{"".join(items)}</div>' if items
             else '<div class="col-tally-note">No values match</div>')
    filter_box = (f'<div class="col-tally-filter-wrapper"><input type="text" class="col-tally-filter search-box" '
                  f'snc-unfocused-clickable snc-input="{html.escape(filter_event)}" '
                  f'value="{html.escape(model.get("tally_filter") or "")}" placeholder="Search tally" '
                  f'data-tooltip="Show only values containing this text" spellcheck="false" /></div>')
    return f'<div class="col-tally"{dwell}>{filter_box}{controls}{body}</div>'


def _recorded_of(value: ForLoopTable) -> Optional[Tuple[int, int]]:
    """(rows recorded, iterations run) when the loop ran past the rows the
    runner keeps (MAX_FOR_TABLE_ROWS): every answer read off the rows -- a
    count, a compute, a tally -- covers only the first of them. None when
    every iteration has its row."""
    if not value.hidden_rows:
        return None
    return (len(value.rows), len(value.rows) + value.hidden_rows)


def _render_tally_filter(value: ForLoopTable, model) -> str:
    """Filter, beside the tally's selection: the footer's Filter, writing the
    search the ticks made as a guard at the top of the body. Dimmed until
    there is a search to write, and while picking, where the footer's is Find
    One instead."""
    writes = (model.get('tool') != 'pick' and not is_live_only()
              and bool(_action_code(value, model, 'filter')))
    press = _press(ActionButtonClick(action='filter')) if writes else ''
    return (f'<span class="col-search-chip col-tally-filter-code{"" if writes else " dimmed"}" '
            f'data-tooltip="Skip the iterations that don\'t match"{press}>Filter</span>')


def _render_action_buttons(value: ForLoopTable, model, count: int, eval_in_scope=None,
                           recorded: Optional[Tuple[int, int]] = None) -> str:
    """The footer's buttons, as a table's: each writes what it names about the
    iterations the search holds for. Those that need a search to say anything
    are dimmed without one, and all of them while it isn't Python. Past the
    rows drawn -- `recorded`, (rows, iterations run), as _recorded_of reads
    them -- the count is only of those, so at least that many match."""
    buttons = []
    count_label, count_title = f'Count: {count}', 'Count of matches'
    if recorded:
        count_label = f'Count: {count}+'
        count_title = f'Count of matches in the first {recorded[0]} of {recorded[1]} iterations'
    for action, label, title in (
            ('count', count_label, count_title),
            ('extract', 'Extract', 'Every matching iteration\'s names'),
            ('filter', 'Filter', 'Skip the iterations that don\'t match'),
            ('any', 'Any', 'Whether any iteration matches'),
            ('all', 'All', 'Whether every iteration matches')):
        enabled = bool(_action_code(value, model, action, eval_in_scope))
        if model.get('tool') == 'pick' and action == 'filter':
            label, title = 'Find One', 'Extract the pick around the first match'
        press = _press(ActionButtonClick(action=action)) if enabled else ''
        buttons.append(f'<span class="action-button{"" if enabled else " dimmed"}" title="{html.escape(title)}"'
                       f'{press}><span class="text">{html.escape(label)}</span></span>')
    return ''.join(buttons)


def _so_far(value: ForLoopTable) -> str:
    """How many iterations a loop still running has begun, as of the table
    it sent. Past the rows a table keeps, the count it sent with them is out
    of date by the time it is read: it only says there are more."""
    n = len(value.rows)
    return f'{n}{"+" if value.hidden_rows else ""} iteration{"" if n == 1 and not value.hidden_rows else "s"} so far'


def _running_note(value: ForLoopTable, rows) -> str:
    """Under a loop's table while the loop hasn't ended: that it hasn't, and
    whose rows these are -- its own so far, or the last run's while it has
    none of its own yet."""
    if value.rows:
        return f'Still running · {_so_far(value)}'
    return 'Still running · rows from the last run' if rows else 'Still running'


def _render_footer(value: ForLoopTable, model, matches: Optional[List[int]], n_rows: int, hidden_rows: int, eval_in_scope=None) -> str:
    """A focused table's footer, as a table's: the search box and its 1st,
    how many iterations matched, and a tab counting every one the loop ran."""
    input_event = "lambda e: SearchBoxInput(value=e.get('value', ''))"
    picking = model.get('tool') == 'pick'
    first = bool(_search_text(value, model)) if picking else bool(model.get('first_match'))
    names = ', '.join(column.subject for column in value.columns if column.subject)
    count = n_rows if matches is None else len(matches)
    ran = n_rows + hidden_rows
    tiny_len = _so_far(value) if value.running and value.rows else f'{ran} iteration{"" if ran == 1 else "s"}'
    first_tip = ('Pick uses the first match only' if first else 'Pick covers every row') if picking else 'First match only'
    return (f'<div class="search-div toolbar-anchor">'
            f'<div class="search-div-row"><div class="search-replace-container"><div class="search-box-wrapper">'
            f'<input type="text" tabindex="0" snc-input="{html.escape(input_event)}" '
            f'value="{html.escape(model.get("search") or "")}" placeholder="Search" '
            f'data-tooltip="Search iterations: $, $i, slices, predicates, or a condition over {html.escape(names)}" '
            f'spellcheck="false" class="search-box" />'
            f'<span class="search-toggles-container">'
            f'<span class="search-button {"active" if first else "inactive"}" data-tooltip="{first_tip}"'
            f'{_press(FirstMatchToggle()) if model.get('tool') != 'pick' else ''}>{ICONS["match-first"]}</span></span>'
            f'</div></div></div>'
            f'<div class="search-div-row"><div class="action-buttons">{_render_action_buttons(value, model, count, eval_in_scope, (n_rows, ran) if hidden_rows and not value.running else None)}'
            f'</div></div>'
            f'<div class="auxiliary-attributes"><div class="tiny-len">{tiny_len}</div>'
            f'</div></div>')


def _check(checked: bool, disabled: bool = False) -> str:
    """A menu row's box, which only reports `checked`: the click is the row's."""
    return (f'<input type="checkbox" class="col-tally-check"{" checked" if checked else ""}'
            f'{" disabled" if disabled else ""} />')


def _submenu(kind: str, rows: List[str]) -> str:
    return (f'<div class="snc-dropdown-panel flyout col-compute-panel col-{kind}-panel" '
            f'snc-dropdown-align="flyout">{"".join(rows)}</div><!--/submenu-->')


def _render_convert_panel(value: ForLoopTable, col: int) -> str:
    """A box per type, ticked while the column's assignment reads its value as
    that type, and beside each a button writing a line that reads it so."""
    column = value.columns[col]
    assignment = _plain_assignment(_text(column.label)) if column.span is not None else None
    current = _converted(assignment[1])[0] if assignment else None
    rows = []
    for to in CONVERT_TYPES:
        checked = current == to
        toggle = '' if assignment is None else _press(ConvertToggle(col=col, label=column.label, to=to))
        row = (f'<div class="col-compute-row col-convert-row{" checked" if checked else ""}'
               f'{"" if assignment else " unselectable"}">'
               f'<span class="col-compute-toggle"{toggle}>{_check(checked, disabled=assignment is None)}'
               f'<span class="col-compute-name">{to}</span></span></div>')
        aside_press = '' if not column.subject else _press(ConvertColumnClick(col=col, label=column.label, to=to))
        aside = (f'<div class="col-compute-row col-convert-row col-compute-row-aside'
                 f'{"" if column.subject else " unselectable"}">'
                 f'<span class="col-compute-toggle"{aside_press} data-tooltip="Insert as a new column">'
                 f'{ICONS["column-right"]}</span></div>')
        rows.append(f'<div class="col-convert-wrapper">{row}{aside}</div>')
    return _submenu('convert', rows)


# The Compute rows that also write what builds their answer up as the loop runs.
COMPUTE_CODE_KINDS = {'sum($)': 'sum', 'min($)': 'min', 'max($)': 'max'}
COMPUTE_CODE_ROWS = (('Unique', 'unique'), ('Tally', 'tally'))


def _value_at(value: ForLoopTable, i: int, col):
    if isinstance(col, int):
        return _cell_value(value, i, col, None)
    label, _, sub = col.partition(SUBCOL_SEP)
    index = next(n for n, c in enumerate(value.columns) if c.label == label)
    return _cell_value(value, i, index, sub or None)


def _column_values(value: ForLoopTable, col: int, model=None) -> Optional[list]:
    """Every value column `col` had, in order, skipping the iterations that
    never got to it; None while the loop runs and there are none yet."""
    if not value.values:
        return None
    values = []
    label = _view_column(value, col).label
    depth = _splat_depth(label)
    seen = set()
    for row in _expanded_rows(value, model or {}):
        group = '.'.join(row.key.split('.')[:depth + 1])
        if group in seen:
            continue
        seen.add(group)
        try:
            cell = _value_at(value, row.key, col)
        except Exception:
            continue
        if cell is not NO_VALUE:
            values.append(cell)
    return values


def _answer(template: str, value: ForLoopTable, col, eval_in_scope=None, model=None):
    """Ask the table's question, with an iteration's bound item as its row.

    A pair keeps each item's column value alongside it: a statement can be
    missing in some iterations, and two equal items can have different values.
    """
    values = _column_values(value, col, model)
    if values is None:
        return NO_THING
    pairs = []
    depth = _splat_depth(_view_column(value, col).label)
    seen = set()
    for row in _expanded_rows(value, model or {}):
        group = '.'.join(row.key.split('.')[:depth + 1])
        if group in seen:
            continue
        seen.add(group)
        try:
            cell = _value_at(value, row.key, col)
            names = _row_names(value, row.item)
            item = eval(_items(value), {}, names)
        except Exception:
            continue
        if cell is not NO_VALUE:
            pairs.append((item, cell))
    if _agg_is_row(template):
        answer = _agg_value(template, values, eval_in_scope, pairs, '$[1]')
        return answer[0] if answer is not NO_THING else NO_THING
    return _agg_value(template, values, eval_in_scope, [item for item, _ in pairs])


def _set_computes(model, col, exprs):
    computes = dict(model.get('computes') or {})
    computes[col] = _ordered_computes(exprs)
    model['computes'] = computes
    _drop_agg_children(model, col, set(computes[col]))


def _render_compute_panel(value: ForLoopTable, model, col: int) -> str:
    """The table's catalog of answers, each previewed from the column's values
    and ticked to keep it under the table; the rows that write what builds an
    answer up as the loop runs; and the answers of the user's own, with a box
    at the foot to write another."""
    column = _view_column(value, col)
    label = column.label
    kept = (model.get('computes') or {}).get(label, [])
    catalog_model = {'columns': {label: {'computes': kept}}}

    def answer_row(name: str, template: str, classes: str = '') -> str:
        answer = _answer(template, value, col, model=model)
        checked = template in kept
        inert = answer is NO_THING and not checked
        press = '' if inert else _press(ComputeToggle(label=label, template=template))
        preview = '' if answer is NO_THING else _agg_answer_html(template, answer)
        holes = ''.join(
            f'<input type="text" class="col-compute-hole search-box" '
            f'snc-input="{html.escape(_compute_hole_event(label, template, i))}" '
            f'{_agg_hole_tooltip(template)}'
            f'value="{html.escape(text)}" spellcheck="false" />'
            for i, text in enumerate(_agg_holes(template)))
        return (f'<div class="col-compute-row{classes}{" checked" if checked else ""}{" unselectable" if inert else ""}">'
                f'<span class="col-compute-toggle"{press}>{_check(checked, disabled=inert)}'
                f'<span class="col-compute-name">{html.escape(name)}</span>'
                f'{holes}<span class="col-compute-preview">{preview}</span></span></div>')

    def code_button(kind: str, inner: str, tooltip: str, aside: bool) -> str:
        press = '' if not column.subject else _press(ComputeCodeClick(col=col, label=label, kind=kind))
        classes = ' col-compute-row-aside' if aside else ' col-compute-code'
        return (f'<div class="col-compute-row{classes}{"" if column.subject else " unselectable"}">'
                f'<span class="col-compute-toggle"{press} data-tooltip="{html.escape(tooltip)}">{inner}</span></div>')

    rows = []
    recorded = _recorded_of(value)
    if recorded:
        rows.append(f'<div class="col-compute-note">Answers cover the first {recorded[0]} of {recorded[1]} '
                    f'iterations</div>')
    for name, template, _ in _compute_rows(catalog_model, label):
        row = answer_row(name, template)
        if template in COMPUTE_CODE_KINDS:
            row = (f'<div class="col-convert-wrapper">{row}'
                   f'{code_button(COMPUTE_CODE_KINDS[template], ICONS["plus"], "Insert as new code", True)}</div>')
        rows.append(row)
    rows.append('<div class="col-compute-sep"></div>')
    rows += [code_button(kind, f'<span class="col-compute-nocheck"></span><span class="col-compute-name">{name}</span>',
                         f'Write what builds this up as the loop runs', False)
             for name, kind in COMPUTE_CODE_ROWS]
    rows.append('<div class="col-compute-sep"></div>')
    for template in _compute_free_rows(catalog_model, label):
        checked = template in kept
        toggle = _press(ComputeToggle(label=label, template=template)) if template else ''
        rows.append(f'<div class="col-compute-row col-compute-free">'
                    f'<span class="col-compute-toggle"{toggle}>{_check(checked)}</span>'
                    f'<input type="text" class="col-compute-expr search-box" spellcheck="false" '
                    f'snc-input="{html.escape(_compute_expr_event(label, template))}" '
                    f'snc-key-down="{html.escape(repr(ComputeExprKeyDown()))}" '
                    f'value="{html.escape(template)}" placeholder="Expr" '
                    f'data-tooltip="$ is every value of this column; $$ is the iterations’ items" /></div>')
    return _submenu('compute', rows)


def _render_agg_rows(value: ForLoopTable, model, shown: List[int], spans=None, edges=None,
                     get_visualizer=None, eval_in_scope=None) -> str:
    """The answers kept under the table, a row per level, as a table's: each
    column's answers stacked in the catalog's order."""
    computes = model.get('computes') or {}
    asked = [computes.get(value.columns[col].label if isinstance(col, int) else col) or []
             for col in shown]
    levels = max((len(templates) for templates in asked), default=0)
    if not levels:
        return ''
    rows = []
    recorded = _recorded_of(value)
    partial = f'<div class="col-agg-partial">first {recorded[0]} of {recorded[1]}</div>' if recorded else ''
    for level in range(levels):
        cells = []
        for col, templates in zip(shown, asked):
            span = f' colspan="{spans[col]}"' if spans and spans.get(col, 1) > 1 else ''
            edge = (edges or {}).get(col, '')
            if level >= len(templates):
                cells.append(f'<td class="col-agg-blank{edge}"{span}></td>')
                continue
            template = templates[level]
            label = _view_column(value, col).label
            answer = _answer(template, value, col, eval_in_scope, model)
            key = _agg_child_key(label, template, label)
            text = (_render_agg_answer(template, answer, key, None, model, get_visualizer, eval_in_scope)
                    if get_visualizer else '' if answer is NO_THING else _agg_answer_html(template, answer))
            cells.append(f'<td class="col-agg-cell snc-hover-hidden-parent{edge}"{span}{_col_attrs(model, _view_column(value, col).label)}>'
                         f'<div class="col-agg">{_agg_label_html(template, label, level)}'
                         f'{_agg_remove_x_html(template, label)}<div class="col-agg-value">{text}</div>{partial}</div></td>')
        rows.append(f'<tr class="col-agg-row"><td class="row-index col-agg-blank"></td>{"".join(cells)}</tr>')
    return f'<tfoot class="col-agg-rows">{"".join(rows)}</tfoot>'


def _plain_assignment(label: str) -> Optional[Tuple[str, str]]:
    """(name, right-hand side) of `name = value`, or None for any other
    statement: the only kind whose value can be read as another type in place."""
    try:
        tree = ast.parse(label)
    except SyntaxError:
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assign):
        return None
    stmt = tree.body[0]
    if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
        return None
    return stmt.targets[0].id, ast.get_source_segment(label, stmt.value)


def _converted(rhs: str) -> Tuple[Optional[str], str]:
    """(type, what it converts) when `rhs` is a conversion to one of the
    types, else (None, rhs)."""
    try:
        node = ast.parse(rhs, mode='eval').body
    except SyntaxError:
        return None, rhs
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in CONVERT_TYPES
            and len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred)):
        return node.func.id, ast.get_source_segment(rhs, node.args[0])
    return None, rhs


def _unique_name(value: ForLoopTable, base: str) -> str:
    """`base`, or `base2`, ... -- whichever nothing in the loop's scope has."""
    name, n = base, 2
    while name in value.defined:
        name, n = f'{base}{n}', n + 1
    return name


# What a value of can't be changed by a method called on it.
IMMUTABLE_TYPES = (str, bytes, int, float, complex, bool, tuple, frozenset, range, type(None))

# The methods that change a built-in container in place: any other called on
# one only reads it -- `seen.get(k)`, `xs.count(x)`.
MUTATING_METHODS = (
    (list, {'append', 'extend', 'insert', 'remove', 'pop', 'clear', 'sort', 'reverse'}),
    (bytearray, {'append', 'extend', 'insert', 'remove', 'pop', 'clear', 'reverse'}),
    (dict, {'update', 'setdefault', 'pop', 'popitem', 'clear'}),
    (set, {'add', 'discard', 'remove', 'update', 'difference_update', 'intersection_update',
           'symmetric_difference_update', 'pop', 'clear'}),
    (collections.deque, {'append', 'appendleft', 'extend', 'extendleft', 'insert', 'remove', 'pop',
                         'popleft', 'clear', 'rotate', 'reverse'}),
)


def _named(value: ForLoopTable, statement: str, eval_in_scope=None) -> str:
    """`statement`, or `result = statement` when it is an expression alone: a
    column shows the value a line leaves in a name, and an expression alone
    leaves it nowhere. A method called on a name is a column already -- the
    name after the call -- unless the call can't change what the name holds:
    a module's function, a class's, a string's method, a dict's `get`. And a
    print is there for what it prints."""
    body = ast.parse(statement).body
    if len(body) != 1 or not isinstance(body[0], ast.Expr):
        return statement
    node = body[0].value
    if isinstance(node, ast.Constant) and node.value is Ellipsis:
        return statement
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id == 'print':
            return statement
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) \
                and _may_change(value, func.value.id, func.attr, eval_in_scope):
            return statement
    return f'{_unique_name(value, "result")} = {statement}'


def _may_change(value: ForLoopTable, name: str, method: str, eval_in_scope=None) -> bool:
    """Whether calling `method` on `name` can change what it holds: what the
    loop saw in it, or else what it holds in scope now. True when that is
    nothing to go on -- a name the loop never set, and not in scope -- or an
    object whose methods aren't known."""
    cols = [i for i, column in enumerate(value.columns) if column.subject == name]
    seen = [row[i] for row in value.values for i in cols if i < len(row) and row[i] is not NO_VALUE]
    if not seen and eval_in_scope is not None:
        try:
            seen = [eval_in_scope(name)]
        except Exception:
            pass
    if not seen:
        return True
    return any(_changed_by(held, method) for held in seen)


def _changed_by(held, method: str) -> bool:
    if isinstance(held, (IMMUTABLE_TYPES, type, types.ModuleType)):
        return False
    for kind, mutating in MUTATING_METHODS:
        if isinstance(held, kind):
            return method in mutating
    return True


def _beside(value: ForLoopTable, column: ForLoopColumn, after: bool) -> int:
    """The line a new statement goes after to be drawn beside `column`: a
    bound name's right is the top of the body, and a condition's the top of
    its branch."""
    if column.cond:
        return column.path[-1][3] - 1
    if column.span is None:
        return value.body_lines[0] - 1
    return column.span[1] if after else column.span[0] - 1


def _body_end(value: ForLoopTable) -> int:
    return value.body_lines[1] or value.end_line


def _valid_width(width) -> Optional[int]:
    """A dragged width in whole pixels, or None when it is not one (a bool is
    an int, so it is refused by name)."""
    if isinstance(width, bool) or not isinstance(width, (int, float)) or not math.isfinite(width) or width <= 0:
        return None
    return round(width)


def _width_style(model, label: str, clip: bool = True) -> str:
    """The style pinning a column to the width it was dragged to, as a table's
    does: a body cell clips to it, a header cell can't, since its resize
    handle hangs past its edge (.col-header-inner clips instead)."""
    width = _valid_width((model.get('widths') or {}).get(label))
    if width is None:
        return ''
    overflow = ' overflow: hidden;' if clip else ''
    return f' style="min-width: {width}px; max-width: {width}px;{overflow}"'


def _col_attrs(model, label: str, clip: bool = True) -> str:
    """What ties a cell to its column for the editor: which cells a resize
    drags along with the header, and the width it was left at."""
    return f' data-col="{html.escape(repr(label))}"{_width_style(model, label, clip)}'


# What a statement's ⣿ drags among (see _reorder_handle): the other
# statements, the conditions, and the `if` chains.
STATEMENTS = 'statements'


def _reorder_handle(group: str, drop: str, tooltip: str) -> str:
    """The ⣿ a header is dragged by. The editor follows the drag itself -- the
    drop line, the scrolling, Escape -- sending the program nothing, since
    each event is a run of it, until the drop: then `drop`, with `{onto}`
    filled in with what the header let go beside stands for to `group`, and
    `{after}` with which side of it (see _reorder_items)."""
    return (f'<span snc-reorder-handle="{html.escape(group)}" snc-reorder-drop="{html.escape(drop)}" '
            f'draggable="false" data-tooltip="{tooltip}" class="col-handle col-drag-handle">⣿</span>')


def _reorder_items(items: dict) -> str:
    """The attribute saying what a header stands for to each kind of drag
    that can land beside it: a Python literal, or one and the only side of it
    a drop lands on."""
    return f' snc-reorder-items="{html.escape(json.dumps(items))}"' if items else ''


def _render_header(value: ForLoopTable, model, col: int, live_only: bool, span_attrs: str = '',
                   get_visualizer=None, classes: str = '') -> str:
    """A column's header, marked up as a table's: its label, then the ▾ and
    the x, then the handle on its right edge that drags it wider. A
    condition's says only `cond`, under its branch's header, which reads the
    condition; the whole of it is in its tooltip."""
    column = value.columns[col]
    label = column.label
    if not live_only and model.get('editing_column') == [col, 'iterable']:
        return _render_box(model, select_all=True, keyword='in', placeholder='Iterable', span_attrs=span_attrs)
    if not live_only and model.get('editing_column') == col and column.loop:
        return _render_box(model, select_all=True, placeholder='for x in xs',
                           tooltip="Written over this loop's header", span_attrs=span_attrs)
    if not live_only and column.loop and model.get('adding_inner') == {'line': column.span[0], 'row': None}:
        return _render_box(model, tooltip="Written at the end of this loop's body", span_attrs=span_attrs)
    if not live_only and model.get('editing_column') == col:
        if column.placeholder and _text(label) == 'pass':
            return _render_box(model, placeholder=_runs_when(column), tooltip="Written over this branch's pass",
                               span_attrs=span_attrs)
        return _render_box(model, select_all=True, tooltip='Written over this line of the loop',
                           span_attrs=span_attrs)
    resize = (f'<span snc-resize-col="{html.escape(repr(ColumnResize(width=0, label=label)))}" '
              f'data-tooltip="Resize" class="col-handle col-resize-handle col-resize-right"></span>')
    if column.cond:
        inner = f'<span class="col-name for-loop-cond-label" data-tooltip="{html.escape(_text(label))}">cond</span>'
        if not live_only:
            inner += _render_menu_trigger(value, model, col, get_visualizer)
    elif live_only:
        inner = _render_label(column)
    elif column.span is None:
        inner = (f'<span class="col-name" snc-unfocused-clickable '
                 f'snc-mouse-down="{html.escape(repr(ColumnClick(col, label)))}" data-tooltip="Double-click to edit"'
                 f'{py_exp_attrs(column.subject)}>{_render_label(column)}</span>'
                 f'{_render_menu_trigger(value, model, col, get_visualizer)}')
    else:
        edit = repr(ColumnClick(col=col, label=label))
        tip = ("Double-click to write this branch's first line" if column.placeholder and _text(label) == 'pass'
               else "Double-click to edit the loop's header" if column.loop else 'Double-click to edit')
        if column.placeholder:
            classes += ' for-loop-placeholder'
        if column.loop and not _loop_open(model, column.span[0]):
            # Tinted as a folded chain's, saying its cells are folded too.
            classes += ' for-loop-fold-header'
        inner = (f'<span class="col-name for-loop-col-label" snc-unfocused-clickable '
                 f'snc-mouse-down="{html.escape(edit)}" data-tooltip="{tip}"'
                 f'{py_exp_attrs(column.subject) or ' draggable="false"'}>'
                 f'{_render_label(column)}</span>'
                 f'{_render_menu_trigger(value, model, col, get_visualizer)}')
    handle, items = '', {}
    if not live_only and _draggable_statement(value, label) is not None:
        handle = _reorder_handle(STATEMENTS, f'ColumnDrop(col={label!r}, onto={{onto}}, after={{after}})',
                                 'Drag to reorder')
        items[STATEMENTS] = repr(label)
    elif not live_only and column.cond:
        # Either side of a condition is inside its branch: before its first line.
        items[STATEMENTS] = {'value': repr(label), 'side': 'after'}
    filtered = ' col-filtered' if _column_search(model, label)['text'].strip() else ''
    return (f'<th class="snc-hover-hidden-parent col-header for-loop-col{filtered}{classes}"{span_attrs}'
            f'{_col_attrs(model, label, clip=False)}{_reorder_items(items)}><span class="col-header-inner">{handle}{inner}{resize}</span></th>')


def _render_subheader(value, model, label: str, sub: str, span_attrs: str = '', classes: str = '',
                      get_visualizer=None) -> str:
    """A derived column has the same menu and editable expression as a table's."""
    leaf = _leaf_label(label, sub)
    if model.get('editing_column') == leaf:
        return _render_box(model, select_all=True, span_attrs=span_attrs,
                           tooltip="$ is the parent column's value")
    resize = (f'<span snc-resize-col="{html.escape(repr(ColumnResize(width=0, label=leaf)))}" '
              f'data-tooltip="Resize" class="col-handle col-resize-handle col-resize-right"></span>')
    edit = html.escape(repr(ColumnClick(col=leaf, label=leaf)))
    return (f'<th class="snc-hover-hidden-parent col-header col-subheader{classes}"{span_attrs}'
            f'{_col_attrs(model, leaf, clip=False)}><span class="col-header-inner">'
            f'<span class="col-name" snc-unfocused-clickable snc-mouse-down="{edit}" '
            f'data-tooltip="Double-click to edit">{html.escape(sub.split(SUBCOL_SEP)[-1])}</span>'
            f'{_render_menu_trigger(value, model, leaf, get_visualizer)}{resize}</span></th>')


def _render_branch_header(value: ForLoopTable, model, step, span_attrs: str = '', classes: str = '') -> str:
    """The header over a branch's columns -- its condition, its statements,
    the chains in it -- reading as the branch does in the code, and saying in
    its tooltip how many of the iterations drawn took it, and ending, as a
    column's header does, with the ▾ that opens its menu."""
    chain, branch, header = step[:3]
    col = _condition_column(value, step)
    if not is_live_only() and col is not None and model.get('editing_column') == col:
        return _condition_box(value, model, col, span_attrs)
    edit_attrs = _condition_edit_attrs(value, col)
    n = len(value.rows)
    taken = sum(branch_ran(value, i, chain) == branch for i in range(n))
    tip = f' data-tooltip="Taken in {taken} of {n} iteration{"" if n == 1 else "s"}"' if n else ''
    handle, items = '', {}
    if not is_live_only():
        # Every branch's header stands for the whole chain to a statement
        # dragged beside it: its lines go before or after the chain.
        items[STATEMENTS] = str(chain)
        if branch in _conditional(value, chain):
            items[f'branches:{chain}'] = str(branch)
            if branch != 0:
                handle = _reorder_handle(f'branches:{chain}',
                                         f'BranchDrop(chain={chain}, branch={branch}, onto={{onto}}, after={{after}})',
                                         'Drag to test it earlier or later')
    return (f'<th class="snc-hover-hidden-parent col-header for-loop-branch-header{classes}"{span_attrs}{tip}'
            f'{_reorder_items(items)}><span class="col-header-inner">{handle}<span class="col-name"{edit_attrs}>{html.escape(header)}</span>'
            f'{_render_chain_trigger(value, model, chain, branch)}</span></th>')


def _render_menu_trigger(value: ForLoopTable, model, col: int, get_visualizer=None) -> str:
    """The ▾ at a header's right end, and the menu it opens, as a table's: lit
    while open, since the panel is lifted out of the header and the pointer
    leaves it to reach it."""
    label = _view_column(value, col).label
    menu_open = model.get('col_menu') == label
    classes = 'col-menu snc-hover-hidden full-opacity-on-hover' + (' open' if menu_open else '')
    return (f'<span class="snc-dropdown-trigger col-menu-trigger">'
            f'<span snc-mouse-down="{html.escape(repr(ColumnMenuToggle(label=label)))}" snc-unfocused-clickable '
            f'draggable="false" data-tooltip="Column actions" class="{classes}">▾</span>'
            f'{_render_column_menu(value, model, col, get_visualizer) if menu_open else ""}</span>')


def _render_add_bar(value: ForLoopTable, model) -> str:
    """The (+), a bar down the table's right edge, and the menu it opens, as a
    table's are. The open menu pins the (+) lit, as a table's does: the panel
    is lifted out of the table, so the pointer leaves the bar to reach it."""
    menu_open = bool(model.get('add_menu_open'))
    icon_classes = 'col-add-icon full-opacity-on-hover' + (' open' if menu_open else '')
    return (f'<div class="snc-dropdown-trigger col-add-trigger">'
            f'<span class="{icon_classes}" snc-unfocused-clickable draggable="false" '
            f'snc-mouse-down="{html.escape(repr(AddMenuToggle()))}" '
            f'data-tooltip="Add or hide columns">+</span>'
            f'{_render_add_menu(value, model) if menu_open else ""}</div>')


def _render_menu_row(text: str, event, checked: Optional[bool] = None, classes: str = '', depth: int = 0) -> str:
    """A row of the (+) menu, drawn as a table's: a box when it has one, which
    only reports `checked` -- the click is the row's. Indented `depth` levels,
    as its line is in the body; with no event it only heads the rows under
    it."""
    check = ('<span class="col-compute-nocheck"></span>' if checked is None else
             f'<input type="checkbox" class="col-tally-check"{" checked" if checked else ""} />')
    press = '' if event is None else _press(event)
    indent = f' style="--for-loop-depth: {depth}"' if depth else ''
    return (f'<div class="col-compute-row col-add-row{classes}{" checked" if checked else ""}">'
            f'<span class="col-compute-toggle{" for-loop-indented" if depth else ""}"{press}{indent}>'
            f'{check}<span class="col-compute-name">{html.escape(text)}</span></span></div>')


def _render_add_menu(value: ForLoopTable, model) -> str:
    """Add Column, the names the loop binds, then Show all and Hide all over
    the lines of the body: the pair acts on the section below it, as a
    table's acts on its fields. A box is ticked while its column is shown.

    The lines of the body read as the code does: a condition's box is its
    branch's header, the branch's lines indented under it, and an `else`,
    which has no condition, a header with no box."""
    hidden = set(model.get('hidden_columns') or [])
    sep = '<div class="col-compute-sep"></div>'

    def check_row(column: ForLoopColumn, depth: int = 0) -> str:
        return _render_menu_row(_text(column.label), ColumnToggle(label=column.label), column.label not in hidden,
                                depth=depth)

    bound = [column for column in value.columns if not _of_body(column)]
    lines = []
    above = ()
    for column in value.columns:
        if not _of_body(column):
            continue
        depth = len(column.path) - 1 if column.cond else len(column.path)
        lines += [_render_menu_row(step[2], None, classes=' col-add-branch unselectable', depth=k)
                  for k, step in enumerate(column.path[:depth]) if column.path[:k + 1] != above[:k + 1]]
        lines.append(check_row(column, depth))
        above = column.path
    rows = [_render_menu_row('Add Column', AddColumnClick(), classes=' col-add-write'),
            _render_menu_row('Add If', AddIfClick(), classes=' col-add-write'),
            _render_menu_row('Add For Loop', AddLoopClick(), classes=' col-add-write'), sep,
            *(check_row(column) for column in bound), sep,
            _render_menu_row('Show all', ColumnShowAll(), classes=' col-add-all'),
            _render_menu_row('Hide all', ColumnHideAll(), classes=' col-add-all')]
    if lines:
        rows += [sep, *lines]
    return (f'<div class="snc-dropdown-panel left col-compute-panel col-add-panel" snc-dropdown-align="left" '
            f'snc-dismiss="{html.escape(repr(AddMenuDismiss()))}">{"".join(rows)}</div>')


def _render_cell(model, label: str, text, classes: str = '') -> str:
    attrs = _col_attrs(model, label)
    if text is None:
        return f'<td class="list-table-cell{classes}"{attrs}>—</td>'
    return f'<td class="list-table-cell{classes}"{attrs}><span class="snc-code">{html.escape(text)}</span></td>'


def _render_leaf(value: ForLoopTable, model, i: int, col: int, sub: Optional[str], text, has_values: bool,
                 get_visualizer, eval_in_scope, small: bool, classes: str = '') -> str:
    """One cell: its value drawn by the value's own visualizer, as a table's
    cells are -- small until a press focuses it -- or, with no visualizer to
    ask or no value kept, its repr. A cell another branch skipped is hatched
    and empty, and a condition's says whether it held."""
    column = value.columns[col]
    label = column.label
    leaf = _leaf_label(label, sub)
    if column.path and cell_skipped(value, int(str(i).split('.')[0]), col):
        return (f'<td class="list-table-cell for-loop-skipped{classes}"{_col_attrs(model, leaf)} '
                f'data-tooltip="This iteration took another branch"></td>')
    if column.placeholder:
        # No value; a continue or break says it is where the iteration ended.
        said = (f'<span class="for-loop-placeholder-cell">{html.escape(_text(label))}</span>'
                if _text(label) in ('continue', 'break') else '')
        return f'<td class="list-table-cell{classes}"{_col_attrs(model, leaf)}>{said}</td>'
    if column.cond and text is not None:
        classes += ' for-loop-cond-true' if _truthy(value, int(str(i).split('.')[0]), col) else ' for-loop-cond-false'
    if column.loop and has_values and sub is None and model.get('focused_child') != _cell_key(i, label, None):
        # Compact until a double-click opens it as a full table: then it is
        # the cell's own visualizer, focused, as any cell's is (below).
        inner = _cell_value(value, i, col, None)
        if isinstance(inner, ForLoopTable) and not _loop_open(model, column.span[0]):
            opens = ('' if is_live_only() else
                     f' snc-unfocused-clickable snc-mouse-down="{html.escape(repr(NestedTableOpen(row=str(i), label=label)))}" '
                     f'data-tooltip="Double-click to open as a full table"')
            return (f'<td class="list-table-cell for-loop-fold-cell{classes}"{_col_attrs(model, leaf)}>'
                    f'<span class="for-loop-loop-summary"{opens}>{html.escape(_loop_summary(inner))}</span></td>')
        if isinstance(inner, ForLoopTable):
            return (f'<td class="list-table-cell for-loop-nested-cell{classes}"{_col_attrs(model, leaf, clip=False)}>'
                    f'{_render_nested(inner, model, str(i), value, NestedTableOpen(row=str(i), label=label))}</td>')
    if not has_values:
        return _render_cell(model, leaf, text if sub is None else None, classes)
    try:
        cell = _cell_value(value, i, col, sub, eval_in_scope)
    except Exception as e:
        return f'<td class="list-table-cell{classes}"{_col_attrs(model, leaf)}>{error_html(e)}</td>'
    if cell is NO_VALUE:
        omitted = text if sub is None and text and text.startswith(FOR_TABLE_TOO_LARGE) else None
        return _render_cell(model, leaf, omitted, classes)
    if get_visualizer is None:
        return _render_cell(model, leaf, text if sub is None else truncate_repr(cell, 120), classes)
    key = _cell_key(i, label, sub)
    try:
        vis = get_visualizer(cell)
        child_model = (model.get('children') or {}).get(key)
        if child_model is None:
            # Nested, as a table's cells are -- so a table in one draws as its
            # repr until pressed -- and saving its own config under its
            # column's slot in the header's comment, as a table's cell does.
            nesting = child_nesting_kwargs(model, leaf, vis.init_model)
            child_model = call_with_supported_kwargs(vis.init_model, cell, get_visualizer,
                                                     eval_in_scope=eval_in_scope, **nesting)
            if model.get('focused_child') == key:
                # Kept, so the events it is about to be sent reach this one.
                model['children'] = {**(model.get('children') or {}), key: child_model}
        drawn = call_with_supported_kwargs(vis.visualize, cell, child_model, get_visualizer,
                                           eval_in_scope=eval_in_scope, max_width=CELL_MAX_WIDTH, max_height=200,
                                           small=small or model.get('focused_child') != key, var_and_exp=None)
    except Exception as e:
        return f'<td class="list-table-cell{classes}"{_col_attrs(model, leaf)}>{error_html(e)}</td>'
    return (f'<td class="list-table-cell{classes}"{_col_attrs(model, leaf)}>'
            f'{wrap_child_prefix(key)}{drawn}{wrap_child_suffix}</td>')


def _render_nested(value: ForLoopTable, model, path: str, top: ForLoopTable,
                   opens: Optional[NestedTableOpen] = None) -> str:
    """A loop inside another's body, as its table for one iteration of the
    outer loop -- `path`, the row numbers down to it through the tables it
    is nested in: its headers, its init row and a row per iteration, each
    cell its repr, and a loop inside it nested again. Its cells are only
    read; the (+) beside it opens the box at the end of its header row, and
    Enter writes a line at the end of the loop's body (see _write_inner). A
    statement's header is edited on a double-click and taken out by its ✕.
    `opens`, for a table directly in a row: what a double-click anywhere
    else in it sends, to open it as a full table."""
    value = _distinct_labels(value)
    adding = model.get('adding_inner') == {'line': value.line, 'row': path}
    open_attrs = ''
    if opens is not None and not is_live_only():
        open_attrs = (f' snc-unfocused-clickable snc-mouse-down="{html.escape(repr(opens))}" '
                      f'data-tooltip="Double-click to open as a full table"')
    strs = [f'<div class="for-loop-nested-wrap"{open_attrs}><div class="for-loop-nested-main">'
            '<table class="for-loop-nested"><thead><tr><th class="col-header">itr</th>']
    strs += [_render_nested_header(value, model, path, col) for col in range(len(value.columns))]
    if adding:
        strs.append(_render_box(model, tooltip="Written at the end of this loop's body"))
    strs.append('</tr></thead><tbody><tr class="for-loop-init-row"><td class="row-index">init</td>')
    for col in range(len(value.columns)):
        strs.append(_render_nested_init(value, model, path, col, top))
    strs.append('</tr>')
    for i, row in enumerate(value.rows[:NESTED_ROWS]):
        strs.append(f'<tr><td class="row-index">{i}</td>')
        for col, column in enumerate(value.columns):
            text = row[col] if col < len(row) else None
            inner = _cell_value(value, i, col, None) if column.loop else None
            if column.path and cell_skipped(value, i, col):
                strs.append('<td class="list-table-cell for-loop-skipped"></td>')
            elif column.placeholder:
                strs.append('<td class="list-table-cell"></td>')
            elif isinstance(inner, ForLoopTable):
                strs.append(f'<td class="list-table-cell for-loop-nested-cell">'
                            f'{_render_nested(inner, model, f"{path}/{i}", top)}</td>')
            else:
                strs.append(_render_cell({}, column.label, text))
        strs.append('</tr>')
    strs.append('</tbody></table>')
    more = max(len(value.rows) - NESTED_ROWS, 0) + value.hidden_rows
    if more:
        noun = 'iteration' if more == 1 else 'iterations'
        strs.append(f'<div class="for-loop-note">{more} more {noun}</div>')
    strs.append('</div>')
    if not adding and not is_live_only():
        press = html.escape(repr(AddInnerColumnClick(line=value.line, row=path)))
        strs.append(f'<div class="snc-dropdown-trigger col-add-trigger for-loop-nested-add">'
                    f'<span class="col-add-icon full-opacity-on-hover" snc-unfocused-clickable draggable="false" '
                    f'snc-mouse-down="{press}" data-tooltip="Add a line to this loop">+</span></div>')
    strs.append('</div><!--/nested-->')
    return ''.join(strs)


def _render_nested_header(value: ForLoopTable, model, path: str, col: int) -> str:
    """A nested table's header: a statement's edited on a double-click, in
    the box over it, and taken out by the ✕ that shows on hover."""
    column = value.columns[col]
    live_only = is_live_only()
    box = model.get('editing_nested') or {}
    if not live_only and (box.get('line'), box.get('row'), box.get('col')) == (value.line, path, col):
        return _render_box(model, select_all=True, tooltip='Written over this line of the loop')
    label = _render_label(column)
    if live_only or column.span is None or column.cond or column.loop or column.placeholder:
        return f'<th class="col-header for-loop-col"><span class="col-name">{label}</span></th>'
    edit = html.escape(repr(NestedColumnClick(line=value.line, row=path, col=col, label=column.label)))
    remove = html.escape(repr(NestedDeleteColumnClick(line=value.line, row=path, col=col, label=column.label)))
    return (f'<th class="snc-hover-hidden-parent col-header for-loop-col"><span class="col-header-inner">'
            f'<span class="col-name" snc-unfocused-clickable draggable="false" snc-mouse-down="{edit}" '
            f'data-tooltip="Double-click to edit">{label}</span>'
            f'<span class="for-loop-nested-delete snc-hover-hidden full-opacity-on-hover" snc-unfocused-clickable '
            f'draggable="false" snc-mouse-down="{remove}" data-tooltip="Remove this line">✕</span>'
            f'</span></th>')


def _render_nested_init(value: ForLoopTable, model, path: str, col: int, top: ForLoopTable) -> str:
    """Where a nested table's column `col` starts: blank unless it is an
    accumulator; `set…` when nothing sets it. Double-clicked, the box
    setting it, and under it the levels it can start at (see _init_levels)."""
    column = value.columns[col]
    if not column.accumulator or not column.subject:
        return '<td class="list-table-cell"></td>'
    init = _init_of(value, col)
    live_only = is_live_only()
    box = model.get('editing_inner_init') or {}
    if not live_only and (box.get('line'), box.get('row'), box.get('label')) == (value.line, path, column.label):
        return _render_box(model, tag='td', select_all=True, placeholder='Starting value',
                           tooltip=f'Sets {column.subject} before the loop picked below',
                           after=_render_level_chips(_init_levels(top, value.line, column.subject),
                                                     box.get('level')))
    if init is None:
        text = '' if live_only else '<span class="for-loop-init-unset">set…</span>'
    else:
        text = f'<span class="snc-code">{html.escape(init)}</span>'
    if live_only:
        return f'<td class="list-table-cell">{text}</td>'
    click = repr(InnerInitCellClick(line=value.line, row=path, label=column.label, name=column.subject))
    return (f'<td class="list-table-cell for-loop-init-cell">'
            f'<span snc-unfocused-clickable draggable="false" snc-mouse-down="{html.escape(click)}" '
            f'data-tooltip="Double-click to set where it starts">{text}</span></td>')


def _hidden_page(n_rows: int, model) -> Optional[Tuple[int, int]]:
    """The rows left out, as [start, stop), or None when every row is drawn:
    a page, then however many more were loaded, then the last few -- nothing
    held back when the gap would be empty."""
    stop = n_rows - TAIL_ROWS
    shown = model.get('shown_rows', ROWS_PER_PAGE)
    return (shown, stop) if stop > shown else None


def _render_load_more_row(n_hidden: int, colspan: int, small: bool) -> str:
    """The row standing in for the rows not drawn, as a table's: what a click
    does and how much is behind it. Unfocused it acts on the press."""
    next_n = min(ROWS_PER_PAGE, n_hidden)
    label = f'Load {next_n} more' + (f' ({n_hidden} hidden)' if n_hidden > next_n else '')
    preview_attrs = ' draggable="false" snc-unfocused-clickable' if small else ''
    return (f'<tr class="row-load-more"><td class="load-more" colspan="{colspan}"{preview_attrs} '
            f'snc-mouse-down="{html.escape(repr(LoadMoreRows()))}">{label}</td></tr>')


def _render_init_cell(value: ForLoopTable, model, col: int, live_only: bool, span_attrs: str = '',
                      classes: str = '') -> str:
    """Where column `col` starts: blank unless it is an accumulator."""
    column = value.columns[col]
    attrs = span_attrs + _col_attrs(model, column.label)
    if not column.accumulator or not column.subject:
        return f'<td class="list-table-cell{classes}"{attrs}></td>'
    if not live_only and model.get('editing_init') == col:
        levels = _own_levels(value, col)
        if levels:
            return _render_box(model, tag='td', select_all=True, placeholder='Starting value',
                               tooltip=f'Sets {column.subject} before the loop picked below',
                               after=_render_level_chips(levels, model.get('init_level')))
        return _render_box(model, tag='td', select_all=True, placeholder='Starting value',
                           tooltip=f'Sets {column.subject} before the loop')
    init = _init_of(value, col)
    if init is None:
        text = '' if live_only else '<span class="for-loop-init-unset">set…</span>'
    else:
        text = f'<span class="snc-code">{html.escape(init)}</span>'
    if live_only:
        return f'<td class="list-table-cell{classes}"{attrs}>{text}</td>'
    click = repr(InitCellClick(col=col, label=column.label))
    return (f'<td class="list-table-cell for-loop-init-cell{classes}"{attrs}>'
            f'<span snc-unfocused-clickable draggable="false" snc-mouse-down="{html.escape(click)}" '
            f'data-tooltip="Double-click to set where it starts">{text}</span></td>')


def _rows_to_draw(value: ForLoopTable, model) -> Tuple[Tuple[Tuple[Optional[str], ...], ...], int]:
    """The rows to draw, and how many iterations go without one: the table's
    own once the loop has finished, which are remembered; the ones remembered
    from last time while it is still running."""
    labels = [column.label for column in value.columns]
    if not value.running:
        model['last_rows'] = [dict(zip(labels, row)) for row in value.rows]
        model['last_hidden_rows'] = value.hidden_rows
        return value.rows, value.hidden_rows
    if value.rows:
        return value.rows, value.hidden_rows
    rows = tuple(tuple(row.get(label) for label in labels) for row in model.get('last_rows') or [])
    return rows, model.get('last_hidden_rows', 0)


def _open_pending_init(value: ForLoopTable, model) -> None:
    """Open the starting value box of a column just added with the (+), once
    it is back and turns out to be an accumulator with nothing to start from.
    The run the Enter came in on still draws the loop as it was, so only a
    finished table whose columns changed some other way gives up on it."""
    pending = model.get('pending_init')
    if not pending:
        return
    labels = [column.label for column in value.columns]
    # The column that wasn't there before: a line reading as one already
    # there comes back under a label of its own (see _distinct_labels).
    col = next((c for c, label in enumerate(labels)
                if _text(label) == pending['label'] and label not in pending['labels']), None)
    if col is not None:
        model.pop('pending_init')
        if value.columns[col].accumulator and _init_of(value, col) is None and not _box_open(model):
            model.update(_open_init(model, value, col))
    elif not value.running and labels != pending['labels']:
        model.pop('pending_init')


def _open_pending_branch(value: ForLoopTable, model) -> None:
    """Open the box over a branch just written, on its pass, once the loop
    comes back with it: what the branch runs is the next thing to type. The
    run the Enter came in on still draws the loop as it was, so its columns
    have to have changed; a finished table that changed without the branch
    gives up on it."""
    pending = model.get('pending_branch')
    if not pending:
        return
    labels = [column.label for column in value.columns]
    if labels == pending['labels']:
        return
    col = next((c for c, column in enumerate(value.columns)
                if column.placeholder and column.span == (pending['line'], pending['line'])), None)
    if col is not None:
        model.pop('pending_branch')
        if not _box_open(model):
            model.update(_opened(model, 'editing_column', col, ''))
    elif not value.running:
        model.pop('pending_branch')


def _runs_when(column: ForLoopColumn) -> str:
    """When the branch a placeholder holds the place of runs, in words."""
    header = column.path[-1][2] if column.path else ''
    if header == 'else':
        return 'Runs when no condition holds'
    return f'Runs when {header.split(" ", 1)[-1]}'


def _span(attr: str, n: int) -> str:
    return f' {attr}="{n}"' if n > 1 else ''


def _edge_list(paths) -> List[str]:
    """The chain edges of each of a row of cells, at `paths`."""
    return [_edges(paths[n - 1] if n else (), path, path, paths[n + 1] if n + 1 < len(paths) else ())
            for n, path in enumerate(paths)]


def _render_header_rows(value: ForLoopTable, model, shown: List[int], subcols: dict, live_only: bool,
                        get_visualizer=None, folds=None) -> List[str]:
    """The header rows. Every header but the top row's hangs off a group over
    it -- a branch of an `if` chain over the columns in it, a column over its
    sub-columns -- one row per level, and a cell with nothing under it reaches
    down to the bottom: `itr`, every column in no branch, and a folded chain
    (`folds`, see _folds), which is under only the branches it is in."""
    folds = folds or {}
    def branches(path):
        # The groups a column in the branches at `path` is under: (what they
        # are known by, how many chains deep their edges count, what draws them).
        return [(('branch',) + tuple(s[:2] for s in path[:k + 1]), k + 1, ('branch', step))
                for k, step in enumerate(path)]

    # Each header with nothing under it: the path of its column, the groups
    # over it, outermost first, and what draws it.
    leaves = []
    # Insert Left / Right put the box beside its column, in its branch;
    # anywhere else, or once that column is gone, it ends the row.
    insert_at = model.get('insert_at') if not live_only and model.get('adding_column') else None
    beside = next((col for col in shown if insert_at and value.columns[col].label == insert_at['label']), None)
    for col in shown:
        column = value.columns[col]
        if col in folds:
            leaves.append((_fold_path(value, col, folds), branches(column.path[:folds[col]]), ('fold', col)))
            continue
        over = branches(column.path)
        box = (column.path, over, ('box', {}))
        if col == beside and not insert_at['after']:
            leaves.append(box)
        if col in subcols:
            for sub in subcols[col]:
                ancestors = [(('column', col), None, ('column', col))]
                parts = sub.split(SUBCOL_SEP)
                for n in range(1, len(parts)):
                    prefix = SUBCOL_SEP.join(parts[:n])
                    ancestors.append((('sub', col, prefix), None, ('sub', col, prefix)))
                leaves.append((column.path, over + ancestors, ('sub', col, sub)))
        else:
            leaves.append((column.path, over, ('column', col)))
        if _preview_for(model, column):
            leaves.append((column.path, over, ('phantom', col)))
        if col == beside and insert_at['after']:
            leaves.append(box)
    # Every column it adds is code, so live-only leaves it out.
    if not live_only and model.get('adding_column') and beside is None:
        leaves.append(((), [], ('box', {})))
    if not live_only and model.get('adding_if'):
        leaves.append(((), [], ('box', {'keyword': 'if', 'placeholder': 'Condition',
                                        'tooltip': 'An if written at the end of the loop'})))
    if not live_only and model.get('adding_loop'):
        leaves.append(((), [], ('box', {'keyword': 'for', 'placeholder': 'x in xs',
                                        'tooltip': 'A for loop written at the end of the loop'})))
    elif_chain = model.get('adding_elif')
    depth_of = _chain_depths(value).get(elif_chain) if not live_only else None
    if depth_of is not None:
        # Where the branch will be drawn: after the chain's last columns but
        # its else's, in the branches the chain is in.
        k, otherwise = depth_of, _chain_else(value, elif_chain)
        parent = next(column.path[:k] for column in value.columns
                      if len(column.path) > k and column.path[k][0] == elif_chain)
        last = max((n for n, (path, _, _) in enumerate(leaves)
                    if len(path) > k and path[k][0] == elif_chain and path[k][1] != otherwise), default=None)
        if last is not None:
            # A branch index no branch has, so it edges as a branch of its own.
            path = parent + ((elif_chain, -2, 'elif', 0, 0),)
            leaves.insert(last + 1, (path, branches(parent), ('box', {
                'keyword': 'elif', 'placeholder': 'Condition', 'tooltip': 'Tested after the branches before it'})))
    collecting = model.get('collecting_column')
    if not live_only and collecting is not None and 0 <= collecting < len(value.columns):
        subject = value.columns[collecting].subject
        joins = model.get('join_sep') is not None
        leaves.append(((), [], ('box', {'select_all': True, 'placeholder': 'String name' if joins else 'List name',
                                        'tooltip': f'Every {subject}, joined into this string' if joins
                                        else f'Every {subject}, collected into this list'})))
    grouping = model.get('grouping_column')
    if not live_only and grouping is not None and 0 <= grouping < len(value.columns):
        subject = value.columns[grouping].subject
        leaves.append(((), [], ('box', {'select_all': True, 'placeholder': 'Dict name',
                                        'tooltip': f'Every iteration, grouped by {subject}'})))

    def draw(what, span_attrs: str, classes: str) -> str:
        match what:
            case ('branch', step):
                return _render_branch_header(value, model, step, span_attrs, classes)
            case ('column', col):
                return _render_header(value, model, col, live_only, span_attrs, get_visualizer, classes)
            case ('fold', col):
                return _render_fold_header(value, model, col, folds, span_attrs, classes)
            case ('sub', col, sub):
                return _render_subheader(value, model, value.columns[col].label, sub, span_attrs, classes, get_visualizer)
            case ('phantom', col):
                expr = _preview_for(model, value.columns[col])[1]
                return _render_column_header(expr, {**model, 'columns': _drawn_columns(model['columns'])}, [],
                                             span_attrs=span_attrs, extra_classes=classes)
            case ('box', kwargs):
                return _render_box(model, span_attrs=span_attrs, **kwargs)

    def group_at(n: int, level: int):
        over = leaves[n][1] if 0 <= n < len(leaves) else []
        return over[level][0] if level < len(over) else None

    def path_at(n: int):
        return leaves[n][0] if 0 <= n < len(leaves) else ()

    depth = max((len(over) + 1 for _, over, _ in leaves), default=1)
    rows = []
    for level in range(depth):
        cells = [] if level else [f'<th class="row-index-header"{_span("rowspan", depth)} '
                                  f'data-tooltip="itr is the iteration, counting from 0">itr</th>']
        for n, (path, over, what) in enumerate(leaves):
            if level < len(over) and group_at(n - 1, level) != over[level][0]:
                key, chains, group = over[level]
                end = n
                while group_at(end + 1, level) == key:
                    end += 1
                cells.append(draw(group, _span('colspan', end - n + 1),
                                  _edges(path_at(n - 1), path, path_at(end), path_at(end + 1), chains)))
            elif level == len(over):
                cells.append(draw(what, _span('rowspan', depth - level),
                                  _edges(path_at(n - 1), path, path, path_at(n + 1))))
        rows.append(f'<tr>{"".join(cells)}</tr>')
    return rows


def visualize(value: ForLoopTable, model=None, get_visualizer=None, small=False, eval_in_scope=None):
    value = _distinct_labels(value)
    if model is None:
        model = {}
    live_only = is_live_only()
    if small or live_only:
        _drop_phantom(model.get('columns'))
    rows, hidden_rows = _rows_to_draw(value, model)
    if not live_only:
        _open_pending_init(value, model)
        _open_pending_inner_init(value, model)
        _open_pending_branch(value, model)
    if model.get('held_subcol_all') and not value.running:
        stored = _stored(model)
        before = _view_slots(value, model, stored)
        _answer_held_subcol_all(value, model, get_visualizer)
        _save_view(value, model, before, stored)
    key_handler = '' if live_only else f' snc-key-down="{html.escape(repr(ColumnKeyDown()))}"'
    if model.get('focused_child') and not live_only:
        # A press anywhere a cell's visualizer, a header or a menu doesn't
        # take puts the focused cell away, as a table's does.
        key_handler += f' snc-mouse-down="{html.escape(repr(DeselectChildren()))}"'
    small_class = ' small' if small else ''
    can_expand = not ENABLE_AUTO_EXPAND
    expanded = bool(model.get('expanded') or model.get('focused_child') or (not small if ENABLE_AUTO_EXPAND else False))
    max_height = EXPANDED_PANE_MAX_HEIGHT if expanded else SMALL_MAX_HEIGHT
    pick = model.get('tool') == 'pick' and not small and not live_only and not _has_splats(model)
    tool_class = '' if small else f' {"pick" if pick else "normal"}-tool-selected'
    strs = [f'<div class="visualizer-container list-visualizer for-loop-visualizer{small_class}{tool_class}{' is-expandable' if can_expand else ''}"'
            f'{key_handler}>',
            '<div class="snc-tool-and-visualizer">']
    if not small and not live_only:
        strs.append(render_tool_toolbar(TOOLS, model.get('tool', 'normal'), lambda tool: repr(ToolSelect(tool=tool))))
    strs += [
            f'<div class="list-table-scroll snc-base-visualizer" style="max-height: {max_height}px;">',
            '<table><thead class="col-header-rows">']
    hidden = set(model.get('hidden_columns') or [])
    shown = [col for col, column in enumerate(value.columns) if column.label not in hidden]
    # A folded chain is one column, in place of its first.
    shown, folds = _folds(value, model, shown)
    # A column spread into sub-columns spans them, a header row down.
    subcols = _subcols(model, value, [col for col in shown if col not in folds])
    spans = {col: len(subs) for col, subs in subcols.items()}
    leaves = [(col, sub) for col in shown for sub in (subcols.get(col) or [None])]
    # The table as drawn: while the loop runs, the rows of last time, read off
    # their reprs, are what say which branch each iteration took.
    drawn_table = value if rows is value.rows else replace(value, rows=rows, values=())
    strs += _render_header_rows(drawn_table, model, shown, subcols, live_only, get_visualizer, folds)
    strs.append('</thead><tbody>')
    # Drawn whatever the columns are, so the table keeps its shape.
    strs.append('<tr class="for-loop-init-row"><td class="row-index">init</td>')
    col_edges = dict(zip(shown, _edge_list([_fold_path(value, col, folds) for col in shown])))
    for col in shown:
        strs.append(_render_fold_init(value, model, col, folds, live_only, col_edges[col]) if col in folds else
                    _render_init_cell(value, model, col, live_only, _span('colspan', spans.get(col, 1)), col_edges[col]))
        if col not in folds and _preview_for(model, value.columns[col]):
            strs.append('<td></td>')
    strs.append('</tr>')
    has_values = not value.running and len(value.values) == len(rows)
    # A loop still going sends the rows it has so far (see the runner's
    # _flush_live_tables): the last is the iteration it is in -- unless it is
    # past the rows a table keeps, and that one isn't drawn.
    in_progress = len(rows) - 1 if value.running and value.rows and not value.hidden_rows else None
    gap = _hidden_page(len(rows), model)
    matches = None if small or live_only and not model.get('search') else _matches(value, model, eval_in_scope)
    marked = set(matches) if matches else set()
    order = _draw_order(value, model, len(rows))
    first_idx = matches[0] if matches else None
    pick_here = pick and (first_idx is not None or not _search_text(value, model))
    pick_labels = _pick_columns(value, model)
    def overlay(i, label=None):
        if not pick_here or label is not None and label not in pick_labels:
            return ''
        col_id = 'idx' if label is None else f'col_{pick_labels.index(label)}'
        return _table_pick_region(i, col_id, model, first_idx, len(rows), {})
    leaf_edges = _edge_list([_fold_path(value, col, folds) for col, _ in leaves])
    phantom_count = sum(bool(_preview_for(model, value.columns[c])) for c in shown if c not in folds)
    expanded_rows = _expanded_rows(value, model) if has_values else _table_rows(rows)
    by_iteration = {}
    for expanded_row in expanded_rows:
        by_iteration.setdefault(expanded_row.index, []).append(expanded_row)
    for position, expanded_row in ((position, r) for position, i in enumerate(order) for r in by_iteration.get(i, [])):
        i = expanded_row.index
        row = rows[i]
        if gap is not None and gap[0] <= position < gap[1]:
            if position == gap[0] and expanded_row.span_start:
                strs.append(_render_load_more_row(gap[1] - gap[0], len(leaves) + 1 + phantom_count, small))
            continue
        row_classes = [] if not marked else ['row-match' if i in marked else 'row-dim']
        if pick_here:
            row_classes = [f'pick-row-{_pick_band_for_row(i, first_idx)}']
        if i == in_progress:
            row_classes.append('for-loop-row-in-progress')
        row_class = f' class="{" ".join(row_classes)}"' if row_classes else ''
        number = expanded_row.key
        if small or live_only:
            strs.append(f'<tr{row_class}><td class="row-index">{number}</td>')
        else:
            # The number and its ▾ in a wrapper inside the cell, as a table's.
            strs.append(f'<tr{row_class}><td class="row-index"><div class="row-index-inner">{number}'
                        f'{_render_row_menu(value, model, i) if not pick_here and expanded_row.span_start else ""}</div>{overlay(i)}</td>')
        for (col, sub), edges in zip(leaves, leaf_edges):
            depth = _splat_depth(sub or '')
            if not expanded_row.starts_at(depth):
                continue
            span = _span('rowspan', expanded_row.span_at(depth))
            if col in folds:
                strs.append(_render_fold_cell(drawn_table, model, i, col, folds, edges).replace('<td ', f'<td{span} ', 1))
                continue
            cell = _render_leaf(drawn_table, model, expanded_row.key, col, sub, row[col] if col < len(row) else None, has_values,
                                get_visualizer, eval_in_scope, small, edges)
            cell = cell.replace('<td ', f'<td{span} ', 1)
            if pick_here:
                cell = cell[:-len('</td>')] + overlay(i, _leaf_label(value.columns[col].label, sub)) + '</td>'
            strs.append(cell)
            if sub == (subcols.get(col) or [None])[-1] and _preview_for(model, value.columns[col]):
                strs.append((_render_phantom(drawn_table, model, i, col, get_visualizer, eval_in_scope) if has_values else '<td></td>').replace('<td', f'<td{span}', 1))
        strs.append('</tr>')
    strs.append('</tbody>')
    agg_rows = []
    depth = max((len((sub or '').split(SUBCOL_SEP)) if sub else 0 for _, sub in leaves), default=0)
    for level in range(depth + 1):
        columns, widths = [], {}
        for col, sub in leaves:
            if col in folds:
                continue
            parts = [value.columns[col].label] + (sub.split(SUBCOL_SEP) if sub else [])
            label = SUBCOL_SEP.join(parts[:level + 1])
            if not columns or columns[-1] != label:
                columns.append(label)
            widths[label] = widths.get(label, 0) + 1
            if sub == (subcols.get(col) or [None])[-1] and _preview_for(model, value.columns[col]):
                phantom_label = _preview_for(model, value.columns[col])[1]
                columns.append(phantom_label)
                widths[phantom_label] = 1
        computes = {label: templates for label, templates in (model.get('computes') or {}).items()
                    if label.count(SUBCOL_SEP) == level}
        agg_model = {**model, 'computes': computes}
        agg_model['children'] = model.setdefault('children', {})
        rendered = _render_agg_rows(value, agg_model, columns, widths,
                                    get_visualizer=get_visualizer, eval_in_scope=eval_in_scope)
        if rendered:
            agg_rows.append(rendered.removeprefix('<tfoot class="col-agg-rows">').removesuffix('</tfoot>'))
    if agg_rows:
        strs.append(f'<tfoot class="col-agg-rows">{"".join(agg_rows)}</tfoot>')
    strs.append('</table></div>')
    if can_expand:
        strs.append('<div class="expand-and-len">' + render_expand_toggle(expanded, repr(ExpandToggle()), small=small) + '</div>')
    if not live_only:
        strs.append(_render_add_bar(value, model))
    strs.append('</div>')
    if value.running:
        strs.append(f'<div class="for-loop-note for-loop-running-note">{_running_note(value, rows)}</div>')
    elif hidden_rows:
        noun = 'iteration' if hidden_rows == 1 else 'iterations'
        strs.append(f'<div class="for-loop-note">{hidden_rows} more {noun}</div>')
    if not small and not live_only:
        strs.append(_render_footer(value, model, matches, len(rows), hidden_rows, eval_in_scope))
    strs.append('</div>')
    # What the editor stops from reaching itself while a key is pressed in the
    # table: its own, and whatever its cells' visualizers answer.
    model['handledKeys'] = aggregate_handled_keys(model.get('children') or {}, OWN_KEYS)
    return ''.join(strs)


def needs_values(event, model, value=None) -> bool:
    """Whether replay needs the finished table's recorded values.

    Menus, typing and edits based only on source still work if the loop never
    finishes. A bare method call needs its receiver's values so _named can
    distinguish an immutable result from a mutation.
    """
    text = str(event.get('pythonEventStr', ''))
    # The nested tables are rows' values too: the table logged as the loop
    # starts has none to open, edit or take a line out of.
    if text.startswith(('ChildEvent(', 'PhantomColumnCommit(', 'RowActionClick(', 'TallyItemToggle(',
                        'TallySelectAll(', 'TallySelectNone(', 'SplatColumnClick(', 'NestedTableOpen(',
                        'NestedColumnClick(', 'NestedDeleteColumnClick(')):
        return True
    if text != 'ColumnKeyDown()' or (event.get('eventJSON') or {}).get('key') not in ('Enter', 'Tab'):
        return False
    model = model or {}
    if model.get('editing_nested') is not None:
        return True
    if not (model.get('adding_column') or model.get('editing_column') is not None):
        return False
    col = model.get('editing_column')
    if isinstance(col, list) or (value is not None and (_bound_column(value, col) or _condition_source(value, col) is not None)):
        return False
    try:
        body = ast.parse(model.get('column_input', '').strip()).body
    except SyntaxError:
        return False
    if len(body) != 1 or not isinstance(body[0], ast.Expr):
        return False
    node = body[0].value
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name))


def update(event, var_and_exp, model, value: ForLoopTable, get_visualizer=None,
           eval_in_scope=None) -> Tuple[Any, List[Any]]:
    value = _distinct_labels(value)
    original_model = model or {}
    stored_before = _stored(original_model)
    saved_before = _view_slots(value, original_model, stored_before)
    model, commands = _update(event, var_and_exp, model, value, get_visualizer, eval_in_scope)
    event_text = (event or {}).get('pythonEventStr', '')
    col = original_model.get('editing_column')
    if commands and _bound_column(value, col):
        old, new = value.columns[col].label, original_model['column_input'].strip()
        # Search rows compose against the columns the source edit will return.
        value = replace(value, columns=tuple(replace(c, label=new, subject=new) if i == col else c
                                             for i, c in enumerate(value.columns)),
                        targets=tuple(new if t == old else t for t in value.targets))
    else:
        relabeled = _relabeled(event, original_model, value, commands, eval_in_scope)
        if relabeled is not None:
            # A line written over through the table comes back under a new
            # label: its view goes with it, as a renamed name's does.
            col, new = relabeled
            model = _renamed_loop_model(model, value.columns[col].label, new)
            value = replace(value, columns=tuple(replace(c, label=new) if i == col else c
                                                 for i, c in enumerate(value.columns)))
    if event_text.startswith('SearchBoxInput('):
        columns = _search_columns(value, model)
        search = replace_dollars_in_py_exp(model.get('search') or '', [_items(value)])
        searches, leftovers = decompose_search(search, list(columns), eval_in_scope)
        previous = model.get('col_search') or {}
        model = {**model, 'col_search': {
            columns[expr]: {**row, 'exclude': bool((previous.get(columns[expr]) or {}).get('exclude'))}
            for expr, row in searches.items()}, 'search_leftovers': leftovers or None}
    elif model.get('col_search') != (original_model.get('col_search')) and not (
            event_text.startswith('ColumnSearchKeyDown(') and commands):
        columns, searches = _search_adapter(value, model)
        leftovers = original_model.get('search_leftovers') if 'search_leftovers' in original_model else (
            [{'text': original_model['search']}] if original_model.get('search') else None)
        search = compose_column_searches(list(columns), searches, eval_in_scope, leftovers)
        model = {**model, 'search': search, 'search_leftovers': leftovers}
    if bool(_search_text(value, original_model)) != bool(_search_text(value, model)):
        model = {**model, 'picked': None, 'pick_expr': None}
    model, commands = _over_lone_pass(value, model, commands)
    _save_view(value, model, saved_before, stored_before)
    return (model, commands)


def _relabeled(event, model, value: ForLoopTable, commands, eval_in_scope=None) -> Optional[Tuple[int, str]]:
    """(col, label) when what `event` wrote is column `col`'s own line,
    written over through the table -- its box, Change Type -- and the label
    it will come back under. The label is the runner's: the statement with
    its whitespace collapsed, and a condition's after its keyword."""
    if not commands or not isinstance(event, dict):
        return None
    text = str(event.get('pythonEventStr', ''))
    col = model.get('editing_column')
    if text == repr(ColumnKeyDown()) and isinstance(col, int) and 0 <= col < len(value.columns):
        column = value.columns[col]
        typed = (model.get('column_input') or '').strip()
        if _condition_source(value, col) is not None:
            return (col, f"{'if' if column.path[-1][1] == 0 else 'elif'} {' '.join(typed.split())}")
        if column.loop:
            return (col, ' '.join(typed.removesuffix(':').split()))
        if _statement_span(value, col, column.label) is not None:
            return (col, ' '.join(_named(value, typed, eval_in_scope).split()))
        return None
    if text.startswith('ConvertToggle('):
        try:
            msg = eval(text, globals())
        except Exception:
            return None
        written = next((c for c in commands if isinstance(c, ReplaceLines)), None)
        if _column(value, msg.col, msg.label) is not None and written is not None and written.text:
            return (msg.col, ' '.join(written.text.split()))
    return None


def _lone_pass(value: ForLoopTable) -> Optional[int]:
    """The line of the `pass` that is all of the loop's body, on a line of
    its own; None when the body has anything else in it."""
    first, last = value.body_lines
    at = first - value.line
    if first != last or at <= 0 or at >= len(value.source):
        return None
    try:
        body = ast.parse(value.source[at].strip()).body
    except SyntaxError:
        return None
    return first if len(body) == 1 and isinstance(body[0], ast.Pass) else None


def _over_lone_pass(value: ForLoopTable, model, commands: List[Any]) -> Tuple[Any, List[Any]]:
    """What an update wrote, with the lines it put into a body that is only a
    `pass` written over the pass instead -- it was only holding the body's
    place. Those are the lines going in just before or after the pass at the
    body's indent; a line after the loop lands there too, at the loop's.

    The rewrite goes first: the editor applies each command to the file as
    the one before left it, and a line going in above the loop would move the
    pass. Whatever was waited for below the pass is a line higher for it."""
    line = _lone_pass(value)
    if line is None or len(value.body_indent) <= len(value.indent):
        return (model, commands)
    before, after, rest = [], [], []
    for command in commands:
        if not isinstance(command, InsertLines):
            rest.append(command)
            continue
        kept = []
        for at, text in command.lines:
            if at in (line - 1, line) and text.startswith(value.body_indent):
                (before if at < line else after).append(text)
            else:
                kept.append((at, text))
        if kept:
            rest.append(InsertLines(tuple(kept)))
    if not before and not after:
        return (model, commands)
    text = '\n'.join(before + after)
    # The pass's one line became the text's: what goes in below it moves down.
    grown = text.count('\n')
    rest = [InsertLines(tuple((at + grown if at >= line else at, t) for at, t in command.lines))
            if isinstance(command, InsertLines) and grown else command for command in rest]
    pending = model.get('pending_branch')
    if pending and pending['line'] > line:
        model = {**model, 'pending_branch': {**pending, 'line': pending['line'] - 1}}
    return (model, [ReplaceLines(line, line, text), *rest])


def _update(event, var_and_exp, model, value: ForLoopTable, get_visualizer=None,
            eval_in_scope=None) -> Tuple[Any, List[Any]]:
    if not isinstance(event, dict) or not event.get('pythonEventStr'):
        return (model, [])
    event_json = event.get('eventJSON') or {}
    try:
        # Shared answer chrome emits the ordinary table's event shape. Older
        # loop checkboxes still name their column as label/template.
        event_scope = globals()
        if event['pythonEventStr'].startswith('ComputeToggle(col='):
            event_scope = {**event_scope, 'ComputeToggle': TableComputeToggle}
        make_event = eval(event['pythonEventStr'], event_scope)
        msg = make_event(event_json) if callable(make_event) else make_event
    except Exception:
        return (model, [])
    model = dict(model or {})
    model.pop('_scroll_to_cell', None)
    if str(event_json.get('type', '')).lower() == 'mousedown' and _focused_nested(value, model) \
            and not (isinstance(msg, ChildEvent) and msg.child_key == model['focused_child']):
        # A nested table opened full is put back to compact by a press
        # anywhere outside it -- another row's table, a header, a menu --
        # which then does what it was pressed for. Most of the table is
        # nested tables and headers, each taking its press for itself, so
        # waiting for one nothing takes (DeselectChildren) would leave it
        # open.
        model['focused_child'] = None
    if isinstance(msg, ExpandToggle):
        return ({**model, 'expanded': not model.get('expanded', False)}, [])
    if isinstance(msg, (SplatColumnClick, UnsplatColumnClick)):
        label = msg.col
        parent, _, expr = label.rpartition(SUBCOL_SEP)
        if isinstance(msg, UnsplatColumnClick) and expr == '*$' and (model.get('subcols') or {}).get(parent) == ['*$']:
            label = parent
        if label not in _view_labels(value, model):
            return (model, [])
        subs = {k: list(v) for k, v in (model.get('subcols') or {}).items()}
        if isinstance(msg, SplatColumnClick):
            if (model.get('subcols') or {}).get(label) == ['*$']:
                return (model, [])
            if label.count(SUBCOL_SEP) >= MAX_SPLAT_DEPTH or not _rows_are_lists(_column_values(value, label, model)):
                return (model, [])
            if SUBCOL_SEP not in label:
                subs[label] = ['*$']
            else:
                parent, _, expr = label.rpartition(SUBCOL_SEP)
                if _split_splat(expr)[0]:
                    return (model, [])
                subs[parent] = ['*' + expr if s == expr else s for s in subs.get(parent, [])]
                subs.pop(label, None)
        elif subs.get(label) == ['*$']:
            subs.pop(label, None)
        elif SUBCOL_SEP in label and _split_splat(label.split(SUBCOL_SEP)[-1])[0]:
            parent, _, expr = label.rpartition(SUBCOL_SEP)
            subs[parent] = [_split_splat(expr)[1] if s == expr else s for s in subs.get(parent, [])]
            subs.pop(label, None)
        else:
            return (model, [])
        subs = {k: v for k, v in subs.items() if not k.startswith(label + SUBCOL_SEP)}
        if isinstance(msg, SplatColumnClick):
            target = (_leaf_label(label, '*$') if SUBCOL_SEP not in label else
                      _leaf_label(parent, '*' + expr))
            elements = [item for group in (_column_values(value, label, model) or [])
                        if isinstance(group, list) for item in group]
            defaults = _default_columns(elements, get_visualizer) if get_visualizer else ['$']
            if defaults != ['$']:
                subs[target] = defaults
        _drop_phantom(model.get('columns'))
        return ({**model, 'subcols': subs, 'col_menu': None, 'submenu': None,
                 'focused_child': None, 'picked': None}, [])
    if _has_splats(model) and (isinstance(msg, (ActionButtonClick, PickToggle)) or isinstance(msg, ToolSelect) and msg.tool == 'pick'):
        return (model, [])
    if isinstance(msg, (TallyItemToggle, TallySelectAll, TallySelectNone, TallyExcludeToggle,
                        ColumnSearchInput, ColumnSearchOpSelect, ColumnSearchComposeSelect, SortToggle)) and _splat_depth(msg.label):
        return (model, [])
    if isinstance(msg, ChildEvent) and _parse_agg_child_key(msg.child_key) is not None:
        col, expr, _ = _parse_agg_child_key(msg.child_key)
        if expr not in (model.get('computes') or {}).get(col, []) or col not in _view_labels(value, model):
            return (model, [])
        answer = _answer(expr, value, col, eval_in_scope, model)
        if answer is NO_THING:
            return (model, [])
        return route_child_event(event, model, value, lambda key: answer,
                                 get_visualizer, None, eval_in_scope)
    if isinstance(msg, ChildEvent):
        # The runner holds a cell's events off the table logged as the loop
        # starts, which has no values, for the finished one; a cell this table
        # doesn't have -- the loop changed under the event -- is no one's.
        row_key, leaf = msg.child_key.split(CELL_KEY_SEP, 1)
        if leaf not in _view_labels(value, model) or row_key not in {r.key for r in _expanded_rows(value, model)} or not _has_cell(value, msg.child_key):
            return (model, [])
        # A cell's own visualizer: the first press focuses it, as a table's.
        # Its value is bound to a name for it, as a table's cells are, so the
        # code it makes comes back to be written against the column's.
        focus_before = model.get('focused_child')
        name = None if _splat_depth(msg.child_key.split(CELL_KEY_SEP, 1)[1]) else _cell_name(value, msg.child_key)
        # Block actions cannot be preview columns. Give the child a named
        # source for that press so it emits the block, which we place in the
        # loop body ourselves, then discard its link to that generated line.
        inner = msg.py_ev_str
        block_press = any(inner.startswith(f"ActionButtonClick(action={action!r},")
                          for action in ('loop', 'loop_match_strings', 'loop_no_idx',
                                         'loop_orig_idx', 'loop_new_idx', 'if_any', 'if_all'))
        source = name if block_press else CHILD_SOURCE_BINDER
        if block_press:
            child_model = (model.get('children') or {}).get(msg.child_key)
            if isinstance(child_model, dict):
                child_model['linked_action'] = None
        model, commands = route_child_event(event, model, value, lambda key: _child_value(value, key, eval_in_scope),
                                            get_visualizer, (None, source) if name else None,
                                            eval_in_scope)
        if block_press:
            child_model = (model.get('children') or {}).get(msg.child_key)
            if isinstance(child_model, dict):
                child_model['linked_action'] = None
        if model.get('focused_child') != focus_before:
            _drop_phantom(model.get('columns'))
        filtered = []
        for command in commands:
            if isinstance(command, Phantom):
                if name:
                    _preview_cell(model, value, msg, command.new_code)
            else:
                if is_new_code(command):
                    _drop_phantom(model.get('columns'))
                filtered.append(command)
        return (model, _cell_commands(value, msg, name, filtered))
    double_click = event_json.get('detail', 1) >= 2
    match msg:
        case PhantomColumnCommit():
            found = _phantom(model.get('columns'))
            _drop_phantom(model.get('columns'))
            if found is None:
                return (model, [])
            leaf, expr = found
            column = next((c for c in value.columns if c.label == leaf.split(SUBCOL_SEP)[0]), None)
            if column is None or not column.subject or column.cond or column.placeholder:
                return (model, [])
            code = replace_dollars_in_py_exp(expr, [CHILD_SOURCE_BINDER]).replace(
                f'({CHILD_SOURCE_BINDER})', CHILD_SOURCE_BINDER)
            return (model, _cell_commands(value, ChildEvent(f'0{CELL_KEY_SEP}{column.label}', ''),
                                          column.subject, [('result', code, imports_for_code(expr))]))
        case DeselectChildren():
            _drop_phantom(model.get('columns'))
            return ({**model, 'focused_child': None}, [])
        case LoadMoreRows():
            return ({**model, 'shown_rows': model.get('shown_rows', ROWS_PER_PAGE) + ROWS_PER_PAGE}, [])
        case ColumnResize(width=width, label=label):
            width = _valid_width(width)
            if width is not None and label in _view_labels(value, model):
                return ({**model, 'widths': {**(model.get('widths') or {}), label: width}}, [])
        case AddMenuToggle():
            others = {k: v for k, v in model.items() if k not in ('col_menu', 'submenu')}
            return ({**others, 'add_menu_open': not model.get('add_menu_open')}, [])
        case ColumnMenuToggle(label=label):
            opening = model.get('col_menu') != label
            # The tally's view belongs to the menu it was narrowed in.
            others = {k: v for k, v in model.items() if k not in ('tally_filter', 'tally_count_filter')}
            return ({**others, 'add_menu_open': False, 'col_menu': label if opening else None, 'submenu': None}, [])
        case SearchBoxInput(value=text):
            return ({**model, 'search': text or None}, [])
        case FirstMatchToggle() if model.get('tool') != 'pick':
            return ({**model, 'first_match': not model.get('first_match')}, [])
        case ColumnSearchInput(label=label, value=text):
            return (_set_column_search(model, label, text=text), [])
        case ColumnSearchOpSelect(label=label, op=op) if op in COLUMN_SEARCH_OPS:
            return ({**_set_column_search(model, label, op=op), 'submenu': None}, [])
        case ColumnSearchComposeSelect(label=label, compose=compose) if compose in COLUMN_SEARCH_COMPOSE:
            return ({**_set_column_search(model, label, compose=compose), 'submenu': None}, [])
        case SortToggle(label=label, direction=direction):
            same = model.get('sort') == {'label': label, 'direction': direction}
            return ({**model, 'sort': None if same else {'label': label, 'direction': direction}}, [])
        case TallyItemToggle(label=label, literal=literal):
            col = label if label in _view_labels(value, model) else None
            if col is not None:
                selected, exclude = _tally_selection(_column_search(model, label))
                selected = [lit for lit in selected if lit != literal] if literal in selected else selected + [literal]
                return (_write_selection(model, label, _in_tally_order(selected, _tally_order(value, model, col)),
                                         exclude), [])
        case TallySelectAll(label=label) | TallySelectNone(label=label):
            col = label if label in _view_labels(value, model) else None
            if col is not None:
                selected, exclude = _tally_selection(_column_search(model, label))
                rows = _tally_rows_of(value, model, col)
                shown = _tally_shown(model, rows)
                kept = [lit for lit in selected if lit not in set(shown)]
                if isinstance(msg, TallySelectAll):
                    kept = kept + shown
                return (_write_selection(model, label, _in_tally_order(kept, _tally_order(value, model, col)),
                                         exclude), [])
        case TallyExcludeToggle(label=label):
            selected, exclude = _tally_selection(_column_search(model, label))
            return (_write_selection(model, label, selected, not exclude), [])
        case SubcolToggle(label=label, expr=expr):
            subs = dict(model.get('subcols') or {})
            kept = list(subs.get(label) or [])
            if expr in kept:
                kept.remove(expr)
            elif label in _view_labels(value, model):
                kept.append(expr)
            subs[label] = kept
            return ({**model, 'subcols': subs}, [])
        case SubcolShowAll(label=label) | SubcolHideAll(label=label):
            show = isinstance(msg, SubcolShowAll)
            if value.running:
                # The fields are found in the values, which the table logged
                # as the loop starts hasn't got: kept for the finished one.
                return ({**model, 'held_subcol_all': [*(model.get('held_subcol_all') or []), [label, show]]}, [])
            return (_show_or_hide_all(model, value, label, show, get_visualizer), [])
        case SubcolExprInput(label=label, value=text):
            return ({**model, 'subcol_free': {'label': label, 'text': text}}, [])
        case ColumnKeyDown() if not _box_open(model) and (model.get('subcol_free') or {}).get('text'):
            free = model['subcol_free']
            if event_json.get('key') == 'Enter':
                subs = dict(model.get('subcols') or {})
                kept = list(subs.get(free['label']) or [])
                if free['text'].strip() not in kept:
                    kept.append(free['text'].strip())
                subs[free['label']] = kept
                return ({**model, 'subcols': subs, 'subcol_free': None}, [])
            if event_json.get('key') == 'Escape':
                return ({**model, 'subcol_free': None}, [])
        case TallyFilterInput(value=text):
            return ({**model, 'tally_filter': text}, [])
        case TallyCountFilterInput(value=text):
            return ({**model, 'tally_count_filter': text}, [])
        case TallyCountOpSelect(op=op) if op in TALLY_COUNT_OPS:
            return ({**model, 'tally_count_op': op, 'submenu': None}, [])
        case TallySortSelect(sort=sort) if sort in TALLY_SORTS:
            return ({**model, 'tally_sort': sort, 'submenu': None}, [])
        case ColumnMenuDismiss():
            return (_menus_closed(model), [])
        case SubmenuToggle(submenu=submenu):
            return ({**model, 'submenu': None if model.get('submenu') == submenu else submenu}, [])
        case SubmenuDwell(submenu=submenu):
            return ({**model, 'submenu': submenu}, [])
        case InsertColumnClick(col=col, label=label, after=after):
            column = _column(value, col, label)
            if column is not None and (after or column.span is not None) and not is_live_only():
                return ({**_opened(model, 'adding_column', True, ''), 'insert_at': {'label': label, 'after': after}},
                        [])
        case GroupByClick(col=col, label=label):
            column = _column(value, col, label)
            if column is not None and column.subject and not is_live_only():
                return (_opened(model, 'grouping_column', col, _unique_name(value, f'by_{column.subject}')), [])
        case ConvertToggle(col=col, label=label, to=to):
            column = _column(value, col, label)
            assignment = _plain_assignment(label) if column is not None and column.span else None
            if assignment is not None and to in CONVERT_TYPES and not is_live_only():
                name, rhs = assignment
                current, inner = _converted(rhs)
                new_rhs = inner if current == to else f'{to}({inner})'
                return (_menus_closed(model),
                        [ReplaceLines(column.span[0], column.span[1], f'{_indent(value, column)}{name} = {new_rhs}')])
        case ConvertColumnClick(col=col, label=label, to=to):
            column = _column(value, col, label)
            if column is not None and column.subject and to in CONVERT_TYPES and not is_live_only():
                name = _unique_name(value, f'{column.subject}_{to}')
                line = f'{_indent(value, column)}{name} = {to}({column.subject})'
                return (_menus_closed(model), [InsertLines(((_beside(value, column, True), line),))])
        case ComputeHoleInput(col=label, expr=expr, hole=hole, value=text, previous=previous) if label in _view_labels(value, model):
            kept = list((model.get('computes') or {}).get(label, []))
            before = _agg_set_hole(expr, hole, previous) if previous is not None else expr
            was = _box_name(kept, expr, before)
            edited = _agg_set_hole(was or expr, hole, text)
            if was is not None:
                kept[kept.index(was)] = edited
            else:
                kept.append(edited)
            _set_computes(model, label, kept)
            return (model, [])
        case ComputeExprInput(col=label, expr=expr, value=text, previous=previous) if label in _view_labels(value, model):
            kept = list((model.get('computes') or {}).get(label, []))
            was = _box_name(kept, expr, previous)
            if was is not None:
                kept[kept.index(was)] = text
            else:
                kept.append(text)
            _set_computes(model, label, kept)
            return (model, [])
        case ComputeExprKeyDown():
            if event_json.get('key') == 'Enter':
                return (_menus_closed(model), [])
            if event_json.get('key') == 'Escape':
                return ({**model, 'submenu': None}, [])
        case ComputeToggle(label=label, template=template) | TableComputeToggle(col=label, expr=template):
            computes = dict(model.get('computes') or {})
            kept = list(computes.get(label, []))
            if template in kept:
                kept.remove(template)
            elif label in _view_labels(value, model):
                kept.append(template)
            else:
                return (model, [])
            _set_computes(model, label, kept)
            return (model, [])
        case ComputeFreeInput(label=label, value=text):
            return ({**model, 'compute_free': {'label': label, 'text': text}}, [])
        case ColumnKeyDown() if not _box_open(model) and model.get('col_menu') and event_json.get('key') == 'Escape' \
                and not (model.get('compute_free') or {}).get('text') and not (model.get('subcol_free') or {}).get('text'):
            # Out a level at a time, as a table's menu walks out.
            if model.get('submenu'):
                return ({**model, 'submenu': None}, [])
            return (_menus_closed(model), [])
        case ColumnKeyDown() if not _box_open(model) and (model.get('compute_free') or {}).get('text'):
            free = model['compute_free']
            if event_json.get('key') == 'Enter':
                computes = dict(model.get('computes') or {})
                kept = list(computes.get(free['label'], []))
                if free['text'].strip() not in kept:
                    kept.append(free['text'].strip())
                computes[free['label']] = kept
                return ({**model, 'computes': computes, 'compute_free': None}, [])
            if event_json.get('key') == 'Escape':
                return ({**model, 'compute_free': None}, [])
        case ComputeCodeClick(col=col, label=label, kind=kind):
            column = _view_column(value, label) if label in _view_labels(value, model) else None
            if column is not None and column.subject and not is_live_only():
                placement = next(c for c in value.columns if c.label == label.partition(SUBCOL_SEP)[0])
                code = _compute_code(value, column.subject, kind, placement)
                if code:
                    return (_menus_closed(model), code)
        case AddMenuDismiss():
            return ({**model, 'add_menu_open': False}, [])
        case ColumnToggle(label=label):
            if SUBCOL_SEP in label and label in _view_labels(value, model):
                parent, expr = label.rsplit(SUBCOL_SEP, 1)
                subs = dict(model.get('subcols') or {})
                subs[parent] = [s for s in subs[parent] if s != expr]
                return ({**model, 'subcols': subs}, [])
            hidden = list(model.get('hidden_columns') or [])
            if label in hidden:
                hidden.remove(label)
            elif label in _view_labels(value, model):
                hidden.append(label)
            return ({**model, 'hidden_columns': hidden}, [])
        case ColumnShowAll():
            statements = {column.label for column in value.columns if _of_body(column)}
            return ({**model, 'hidden_columns': [h for h in model.get('hidden_columns') or []
                                                 if h not in statements]}, [])
        case ColumnHideAll():
            hidden = list(model.get('hidden_columns') or [])
            hidden += [column.label for column in value.columns if _of_body(column) and column.label not in hidden]
            return ({**model, 'hidden_columns': hidden}, [])
        case AddColumnClick():
            return (_opened(model, 'adding_column', True, ''), [])
        case ColumnClick(col=col, label=label, iterable=iterable):
            if not is_live_only() and _bound_column(value, col, label):
                if iterable:
                    header = _loop_ast(value)
                    if header is not None:
                        return (_opened(model, 'editing_column', [col, 'iterable'],
                                        ast.get_source_segment(value.program, header[1].iter)), [])
                elif double_click:
                    return (_opened(model, 'editing_column', col, label), [])
            if double_click and SUBCOL_SEP in label and label in _view_labels(value, model):
                return (_opened(model, 'editing_column', label, label.rsplit(SUBCOL_SEP, 1)[1]), [])
            if double_click and not is_live_only():
                condition = _condition_source(value, col)
                if condition is not None and value.columns[col].label == label:
                    return (_opened(model, 'editing_column', col, condition[3]), [])
            if double_click and _column(value, col, label) is not None and value.columns[col].loop:
                # Its box holds the loop's header, never its lines.
                header = None if is_live_only() else _inner_header(value, value.columns[col].span[0])
                return (model, []) if header is None else (_opened(model, 'editing_column', col, header[1]), [])
            if double_click and _statement_span(value, col, label) is not None:
                return (_opened(model, 'editing_column', col, _text(label)), [])
        case InnerInitCellClick(line=line, row=row, label=label, name=name) if double_click \
                and not is_live_only() and name.isidentifier():
            opened = _inner_init_box(value, line, row, label, name)
            if opened is not None:
                return (_opened(model, 'editing_inner_init', *opened), [])
        case InitLevelSelect(level=level) if model.get('init_level') is not None:
            if level in [loop.lineno for loop, *_ in _own_levels(value, model.get('editing_init'))]:
                return ({**model, 'init_level': level}, [])
        case InitLevelSelect(level=level) if model.get('editing_inner_init') is not None:
            box = model['editing_inner_init']
            if level in [loop.lineno for loop, *_ in _init_levels(value, box['line'], box['name'])]:
                return ({**model, 'editing_inner_init': {**box, 'level': level}}, [])
        case AddInnerColumnClick(line=line, row=row) if not is_live_only() \
                and _inner_header(value, line) is not None:
            return (_opened(model, 'adding_inner', {'line': line, 'row': row}, ''), [])
        case InitCellClick(col=col, label=label):
            if double_click and _accumulator(value, col, label) is not None and not is_live_only():
                return (_open_init(model, value, col), [])
        case CollectClick(col=col, label=label):
            column = _collectable(value, col, label)
            if column is not None and not is_live_only():
                return (_opened(model, 'collecting_column', col, _list_name(value, column.subject)), [])
        case JoinClick(col=col, label=label, sep=sep):
            column = _collectable(value, col, label)
            if column is not None and not is_live_only():
                name = _unique_name(value, f'{column.subject}_text')
                return ({**_opened(model, 'collecting_column', col, name), 'join_sep': sep}, [])
        case JoinSepInput(label=label, value=text):
            return ({**model, 'join_free': {'label': label, 'text': text}}, [])
        case JoinSepKeyDown(col=col, label=label):
            key = event_json.get('key')
            free = model.get('join_free') or {}
            column = _collectable(value, col, label)
            if key == 'Enter' and free.get('label') == label and free.get('text') and column is not None \
                    and not is_live_only():
                name = _unique_name(value, f'{column.subject}_text')
                return ({**_opened(model, 'collecting_column', col, name), 'join_sep': free['text']}, [])
            if key == 'Escape':
                return ({**model, 'submenu': None, 'join_free': None}, [])
        case ColumnSearchKeyDown() if event_json.get('key') == 'Enter':
            code = [] if is_live_only() else _action_code(value, model, 'if', eval_in_scope)
            if code:
                # The branch's pass is the next thing to type, under whatever
                # else went in before it: an iteration counter, for one.
                end = _body_end(value)
                pending = _pending_branch(value, end)
                pending['line'] += sum(text.count('\n') + 1 for command in code
                                       for at, text in command.lines if at < end)
                # Written, the search is code: the rows stop being marked.
                return ({**_menus_closed(model), 'col_search': {}, 'search': None, 'search_leftovers': None,
                         'picked': None, 'pick_expr': None, 'pending_branch': pending}, code)
        case ColumnSearchKeyDown() if event_json.get('key') == 'Escape':
            # Out a level at a time, as a table's menu walks out.
            if model.get('submenu'):
                return ({**model, 'submenu': None}, [])
            return (_menus_closed(model), [])
        case DeleteColumnClick(col=col, label=label):
            removed = None if is_live_only() else _statement_removed(value, col, label)
            if removed is not None:
                return (_menus_closed(model), [removed])
        case NestedTableOpen(row=row, label=label) if double_click and not is_live_only():
            key = f'{row}{CELL_KEY_SEP}{label}'
            inner = _child_value(value, key) if label in _view_labels(value, model) and row.isdigit() \
                and _has_cell(value, key) else None
            if isinstance(inner, ForLoopTable):
                _drop_phantom(model.get('columns'))
                children = dict(model.get('children') or {})
                if key not in children:
                    # Saving its view under its column's slot, as a cell's
                    # visualizer does, not over this loop's own.
                    children[key] = init_model(inner, get_visualizer, **child_nesting_kwargs(model, label, init_model))
                return ({**_menus_closed(model), 'focused_child': key, 'children': children}, [])
        case NestedColumnClick(line=line, row=row, col=col, label=label) if double_click and not is_live_only():
            inner = _nested_table(value, line, row)
            if inner is not None and _statement_span(inner, col, label) is not None:
                return (_opened(model, 'editing_nested', {'line': line, 'row': row, 'col': col, 'label': label},
                                _text(label)), [])
        case NestedDeleteColumnClick(line=line, row=row, col=col, label=label) if not is_live_only():
            inner = _nested_table(value, line, row)
            removed = None if inner is None else _statement_removed(inner, col, label)
            if removed is not None:
                return (_menus_closed(model), [removed])
        case ColumnInput(value=typed) if _box_open(model):
            return ({**model, 'column_input': typed}, [])
        case ActionButtonClick(action=action) if not is_live_only():
            code = _action_code(value, model, action, eval_in_scope)
            if code:
                return (model, code)
        case RowMenuToggle(row=row):
            return ({**_menus_closed(model), 'add_menu_open': False,
                     'row_menu': None if model.get('row_menu') == row else row}, [])
        case RowActionClick(row=row, action=action) if not is_live_only():
            code = _row_action_code(value, row, action)
            if code:
                return (_menus_closed(model), code)
        case ChainToggle(chain=chain) if chain in _chain_depths(value):
            # A view, so live-only folds too.
            others = {k: v for k, v in model.items() if k != 'chain_menu'}
            return ({**others, 'chains': {**(model.get('chains') or {}),
                                          str(chain): not _chain_open(value, model, chain)}}, [])
        case LoopToggle(line=line) if line in _loop_heads(value).values():
            # A view, so live-only collapses too.
            return ({**_menus_closed(model), 'loops': {**(model.get('loops') or {}),
                                                       str(line): not _loop_open(model, line)}}, [])
        case ChainMenuToggle(chain=chain, branch=branch) if branch in _chain_branches(value, chain):
            opening = model.get('chain_menu') != [chain, branch]
            return ({**_menus_closed(model), 'add_menu_open': False,
                     'chain_menu': [chain, branch] if opening else None}, [])
        case ColumnDrop(col=label, onto=onto, after=after):
            moved = None if is_live_only() else _statement_reordered(value, label, onto, after)
            return (_menus_closed(model), [moved] if moved else [])
        case BranchDrop(chain=chain, branch=branch, onto=onto, after=after):
            moved = None if is_live_only() else _branches_reordered(value, chain, branch, onto, after)
            return (_menus_closed(model), [moved] if moved else [])
        case RemoveBranchClick(chain=chain, branch=branch) if branch in _chain_branches(value, chain) \
                and not is_live_only():
            others = {k: v for k, v in model.items() if k != 'chain_menu'}
            return (others, [_branch_removed(value, chain, branch)])
        case AddIfClick() if not is_live_only():
            return (_opened(model, 'adding_if', True, ''), [])
        case AddLoopClick() if not is_live_only():
            return (_opened(model, 'adding_loop', True, ''), [])
        case AddElifClick(chain=chain) if chain in _chain_depths(value) and not is_live_only():
            # Unfolded, so the box can sit where the branch will be drawn.
            opened = _opened(model, 'adding_elif', chain, '')
            return ({**opened, 'chains': {**(model.get('chains') or {}), str(chain): True}}, [])
        case AddElseClick(chain=chain) if chain in _chain_depths(value) and _chain_else(value, chain) is None \
                and not is_live_only():
            end = max(step[4] for step in _chain_branches(value, chain).values())
            others = {k: v for k, v in model.items() if k != 'chain_menu'}
            return ({**others, 'pending_branch': _pending_branch(value, end)},
                    [InsertLines(((end, _new_branch(value, _chain_indent(value, chain), 'else')),))])
        case ToolSelect(tool=tool) if tool in ('normal', 'pick'):
            return ({**model, 'tool': tool, 'picked': None, 'pick_expr': None}, [])
        case PickToggle(region_id=region_id) if model.get('tool') == 'pick':
            picked = list(model.get('picked') or [])
            if region_id in picked:
                picked.remove(region_id)
            elif _parse_pick_region_id(region_id):
                picked.append(region_id)
            result = {**model, 'picked': picked or None}
            result['pick_expr'] = _build_pick_expr(_pick_model(value, result), '_iterations')
            return (result, [])
        case ColumnKeyDown() if _box_open(model):
            key = event_json.get('key')
            if key in ('Enter', 'Tab'):
                return _write_box(model, value, eval_in_scope)
            if key == 'Escape':
                return (_closed(model), [])
        case ColumnInputBlur() if _box_open(model):
            return _write_box(model, value, eval_in_scope) if isinstance(model.get('editing_column'), str) else (_closed(model), [])
    return (model, [])


def _closed(model):
    model = {k: v for k, v in model.items() if k not in ('insert_at',) + OPEN_ONLY_BOX_KEYS + JOIN_KEYS}
    return {**model, 'adding_column': False, 'editing_column': None, 'editing_init': None,
            'collecting_column': None, 'grouping_column': None, 'column_input': ''}


def _menus_closed(model):
    """The model with the column menu put away, as anything it did does, and
    an `if` chain's with it."""
    model = {k: v for k, v in model.items() if k != 'chain_menu'}
    return {**model, 'col_menu': None, 'submenu': None, 'row_menu': None}


def _tally_rows_of(value: ForLoopTable, model, col: int):
    tally = _tally(_column_values(value, col, model) or [])
    return _tally_rows(tally, model) if isinstance(tally, dict) else []


def _tally_order(value: ForLoopTable, model, col: int) -> List[str]:
    """Every literal a column's tally can search for, in the order it lists them."""
    return [literal for _text, _count, literal in _tally_rows_of(value, model, col) if literal is not None]


def _compute_code(value: ForLoopTable, subject: str, kind: str, placement: ForLoopColumn) -> List[Any]:
    """What builds an answer about `subject` up as the loop runs: a name set
    above the loop, and a line adding to it each iteration where `placement`
    -- the column, or the one a sub-column is of -- has its value (see
    _built_up)."""
    lines = {
        'unique': ('unique', 'set()', '{n}.add({s})'),
        'tally': ('tally', 'Counter()', '{n}[{s}] += 1'),
        'sum': ('sum', '0', '{n} += {s}'),
        'min': ('min', 'None', '{n} = {s} if {n} is None else min({n}, {s})'),
        'max': ('max', 'None', '{n} = {s} if {n} is None else max({n}, {s})'),
    }.get(kind)
    if lines is None:
        return []
    prefix, start, step = lines
    name = _unique_name(value, re.sub(r'\W+', '_', f'{prefix}_{subject}').strip('_'))
    written = _built_up(value, placement, f'{name} = {start}', step.format(n=name, s=subject))
    return [AddImports(('from collections import Counter',)), *written] if kind == 'tally' else written


def _built_up(value: ForLoopTable, column: ForLoopColumn, start: str, step: str) -> List[Any]:
    """`start` above the loop, and `step` where each iteration has `column`'s
    value: the end of the body, or, for a column in an `if` branch, right
    after its statement there -- an iteration that skipped the branch has no
    value of it, and the end of the body would read a name never set, or the
    one an earlier iteration left. A branch on its `if`'s line opens out
    first, before the line above the loop moves it."""
    above = (value.line - 1, f'{value.indent}{start}')
    if not column.path or column.cond:
        return [InsertLines((above, (_body_end(value), f'{value.body_indent}{step}')))]
    beside = _written_beside(value, column, step)
    if isinstance(beside, InsertLines):
        return [InsertLines((above, *beside.lines))]
    return [beside, InsertLines((above,))]


def _write_box(model, value: ForLoopTable, eval_in_scope=None) -> Tuple[Any, List[Any]]:
    """Enter in the box: write what it holds, as whatever the box is for."""
    if isinstance(model.get('editing_column'), str):
        label = model['editing_column']
        parent, expr = label.rsplit(SUBCOL_SEP, 1)
        text = model.get('column_input', '').strip()
        subs = dict(model.get('subcols') or {})
        siblings = list(subs.get(parent) or [])
        if text and expr in siblings and text != expr and text not in siblings:
            siblings[siblings.index(expr)] = text
            subs[parent] = siblings
            renamed = _leaf_label(parent, text)
            def rename(key):
                return renamed + key[len(label):] if key == label or key.startswith(label + SUBCOL_SEP) else key
            subs = {rename(k): v for k, v in subs.items()}
            _rename_column_children(model, label, renamed)
            model = {**model, 'computes': {rename(k): v for k, v in (model.get('computes') or {}).items()},
                     'widths': {rename(k): v for k, v in (model.get('widths') or {}).items()},
                     'col_search': {k: v for k, v in (model.get('col_search') or {}).items()
                                    if k != label and not k.startswith(label + SUBCOL_SEP)}}
        return ({**_closed(model), 'subcols': subs}, [])
    if model.get('adding_inner') is not None:
        return _write_inner(model, value, eval_in_scope)
    if model.get('editing_inner_init') is not None:
        return _write_inner_init(model, value)
    if model.get('editing_nested') is not None:
        return _write_nested_statement(model, value, eval_in_scope)
    col = model.get('editing_column')
    if isinstance(col, list) or _bound_column(value, col):
        return _write_loop_header(model, value)
    if isinstance(col, int) and 0 <= col < len(value.columns) and value.columns[col].loop:
        return _write_inner_header(model, value)
    condition = _condition_source(value, col)
    if condition is not None:
        text = model.get('column_input', '').strip()
        if not _is_value(text):
            return (model, [])
        first, last, prefix, old, suffix = condition
        if text == old or is_live_only():
            return (_closed(model), [])
        return (_closed(model), [ReplaceLines(first, last, prefix + text + suffix)])
    if model.get('editing_init') is not None:
        return _write_init(model, value)
    if model.get('collecting_column') is not None and model.get('join_sep') is not None:
        return _write_join(model, value)
    if model.get('collecting_column') is not None:
        return _write_collect(model, value)
    if model.get('grouping_column') is not None:
        return _write_group_by(model, value)
    if model.get('adding_if') or model.get('adding_elif') is not None:
        return _write_branch(model, value)
    if model.get('adding_loop'):
        return _write_loop(model, value)
    statement = model.get('column_input', '').strip()
    if statement and not _parses(statement):
        # Left open, as typed: written, it would break the whole file.
        return (model, [])
    col = model.get('editing_column')
    if not statement or is_live_only():
        return (_closed(model), [])
    statement = _named(value, statement, eval_in_scope)
    if col is None:
        after, indent = _body_end(value), value.body_indent
        insert_at = model.get('insert_at')
        column = next((c for c in value.columns if insert_at and c.label == insert_at['label']), None)
        if column is not None:
            after, indent = _beside(value, column, insert_at['after']), _indent(value, column)
        # If it comes back an accumulator with nothing to start from, its
        # starting value is the next thing to type.
        pending = {'label': ' '.join(statement.split()), 'labels': [c.label for c in value.columns]}
        one = _one_liner(value, column) if column is not None else None
        if one is not None:
            # Beside a statement on its `if`'s line, or right of the condition
            # -- the top of the branch -- the branch opens out to take it.
            if column.placeholder and _text(column.label) == 'pass':
                lines = [statement]
            elif column.cond or not insert_at['after']:
                lines = [statement, one[3]]
            else:
                lines = [one[3], statement]
            return ({**_closed(model), 'pending_init': pending}, [_opened_out(value, one, lines)])
        if column is not None and column.placeholder and _text(column.label) == 'pass':
            # A new branch's pass was only holding its place.
            return ({**_closed(model), 'pending_init': pending},
                    [ReplaceLines(column.span[0], column.span[1], f'{indent}{statement}')])
        return ({**_closed(model), 'pending_init': pending},
                [InsertLines(((after, f'{indent}{statement}'),))])
    written = _statement_written_over(value, col, statement)
    return (_closed(model), [written] if written is not None else [])


def _statement_removed(value: ForLoopTable, col: int, label: str) -> Optional[ReplaceLines]:
    """What takes out the statement column `col` is, if it is still the one
    drawn as `label`. A body can't be empty, nor can a branch: the last
    statement in it leaves a pass."""
    span = _statement_span(value, col, label)
    if span is None:
        return None
    column = value.columns[col]
    alone = span == value.body_lines or bool(column.path) and span == column.path[-1][3:5]
    text = f'{_indent(value, column)}pass' if alone else None
    one = _one_liner(value, column)
    if one is not None and alone:
        # It shares its line with its `if`, which stays.
        text = f'{one[1]}{one[2]}: pass'
    return ReplaceLines(span[0], span[1], text)


def _statement_written_over(value: ForLoopTable, col: int, statement: str):
    """What writes `statement` over column `col`'s, or None when there is
    nothing to write: no statement there, or the same one."""
    label = value.columns[col].label if 0 <= col < len(value.columns) else ''
    span = _statement_span(value, col, label)
    if span is None or statement == label:
        return None
    one = _one_liner(value, value.columns[col])
    if one is not None:
        return _opened_out(value, one, [statement])
    return ReplaceLines(span[0], span[1], f'{_indent(value, value.columns[col])}{statement}')


def _nested_table(value: ForLoopTable, line: int, row: str) -> Optional[ForLoopTable]:
    """The table of the loop on line `line` nested in row `row` (see
    _nested_tables), labeled as it is drawn; None once it isn't there."""
    found = next((table for path, table in _nested_tables(value) if table.line == line and path == row), None)
    return _distinct_labels(found) if found is not None else None


def _write_nested_statement(model, value: ForLoopTable, eval_in_scope=None) -> Tuple[Any, List[Any]]:
    """Enter in the box over a nested table's header: what it holds written
    over the statement, as the box over one of this table's own writes. A
    line that doesn't parse stays open."""
    box = model['editing_nested']
    statement = model.get('column_input', '').strip()
    if statement and not _parses(statement):
        return (model, [])
    inner = _nested_table(value, box['line'], box['row'])
    if not statement or is_live_only() or inner is None or _statement_span(inner, box['col'], box['label']) is None:
        return (_closed(model), [])
    written = _statement_written_over(inner, box['col'], _named(inner, statement, eval_in_scope))
    return (_closed(model), [written] if written is not None else [])


def _write_branch(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in a new branch's box: `if condition:` at the end of the body,
    or `elif condition:` after its chain's last branch but its else -- each
    holding a `pass` to be written over. A condition that doesn't parse stays
    open, as typed."""
    condition = ' '.join(model.get('column_input', '').split())
    if condition and not _is_value(condition):
        return (model, [])
    chain = model.get('adding_elif')
    if not condition or is_live_only() or (chain is not None and chain not in _chain_depths(value)):
        return (_closed(model), [])
    if chain is None:
        after, indent, header = _body_end(value), value.body_indent, f'if {condition}'
    else:
        branches = _chain_branches(value, chain)
        otherwise = _chain_else(value, chain)
        after = branches[max(b for b in branches if b != otherwise)][4]
        indent, header = _chain_indent(value, chain), f'elif {condition}'
    return ({**_closed(model), 'pending_branch': _pending_branch(value, after)},
            [InsertLines(((after, _new_branch(value, indent, header)),))])


def _inner_loop(value: ForLoopTable, line: int):
    """The loop whose header is on line `line`, if it is one in this loop's
    body -- directly, in a branch, or in a loop there."""
    if not value.program or not value.line < line <= value.end_line:
        return None
    try:
        tree = ast.parse(value.program)
    except SyntaxError:
        return None
    return next((n for n in ast.walk(tree)
                 if isinstance(n, (ast.For, ast.AsyncFor, ast.While)) and n.lineno == line), None)


def _inner_header(value: ForLoopTable, line: int):
    """(the loop on line `line`, the header from its keyword to its colon
    as one line of text, and that stretch of source as a node can stand for
    it: what writing over it replaces). None when it isn't a loop in this
    one's body."""
    loop = _inner_loop(value, line)
    if loop is None:
        return None
    lines = value.program.split('\n')
    start = len(lines[loop.lineno - 1].encode('utf-8')[:loop.col_offset].decode('utf-8', 'replace'))
    source = '\n'.join(lines[loop.lineno - 1:])
    depth = 0
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.start < (1, start) or token.type != tokenize.OP:
                continue
            if token.string in '([{':
                depth += 1
            elif token.string in ')]}':
                depth -= 1
            elif token.string == ':' and depth == 0:
                break
        else:
            return None
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    last, column = loop.lineno + token.start[0] - 1, token.start[1]
    end = sum(len(text) + 1 for text in lines[loop.lineno - 1:last - 1]) + column
    text = source[start:end]
    span = types.SimpleNamespace(lineno=loop.lineno, col_offset=loop.col_offset, end_lineno=last,
                                 end_col_offset=len(lines[last - 1][:column].encode('utf-8')))
    return (loop, ' '.join(text.split()), span)


def _loop_names(loop) -> set:
    """The names a loop header binds: a `for`'s targets, and none for a `while`."""
    if not isinstance(loop, (ast.For, ast.AsyncFor)):
        return set()
    return {n.id for n in ast.walk(loop.target) if isinstance(n, ast.Name)}


def _write_inner_header(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in the box over a loop column's header: what it holds written
    over the inner loop's header, keeping its colon, its comment and its
    body. A `for` whose one name changes takes the reads of it in its body
    along. One that isn't a loop's header, or that would bind a name the
    loop's scope already has -- reading another loop's name over -- stays
    open, as typed."""
    column = value.columns[model['editing_column']]
    header = _inner_header(value, column.span[0])
    if header is None or is_live_only():
        return (_closed(model), [])
    loop, old, span = header
    typed = model.get('column_input', '').strip().removesuffix(':').rstrip()
    try:
        written = ast.parse(f'{typed}:\n    pass').body
    except SyntaxError:
        return (model, [])
    if len(written) != 1 or not isinstance(written[0], (ast.For, ast.AsyncFor, ast.While)):
        return (model, [])
    if ' '.join(typed.split()) == old:
        return (_closed(model), [])
    before, after = _loop_names(loop), _loop_names(written[0])
    if (after - before) & set(value.defined):
        return (model, [])
    replacements = [(span, typed)]
    if len(before) == 1 and len(after) == 1 and before != after and isinstance(loop.target, ast.Name) \
            and isinstance(written[0].target, ast.Name):
        [name], [new] = before, after
        if any(isinstance(n, ast.Name) and n.id == new for stmt in loop.body for n in ast.walk(stmt)):
            return (model, [])
        tree = ast.parse(value.program)
        renamed = _nested_rename_nodes(tree, next(n for n in ast.walk(tree) if isinstance(n, LOOPS)
                                                  and n.lineno == loop.lineno), name)
        if renamed is None:
            return (model, [])
        # Its name itself is in the header, written over whole.
        replacements += [(node, new) for node in renamed[1:]]
    try:
        command = _source_replacements(value.program, replacements)
    except (SyntaxError, ValueError):
        return (model, [])
    return (_closed(model), [command])


def _write_inner(model, value: ForLoopTable, eval_in_scope=None) -> Tuple[Any, List[Any]]:
    """Enter in the box of a loop nested in the body: the line it holds at
    the end of that loop's body, at its indent -- over its `pass` when that
    is all the body is, as the (+) writes into this loop's. An expression
    alone is kept in a name, as there. A line that doesn't parse stays open."""
    statement = model.get('column_input', '').strip()
    if statement and not _parses(statement):
        return (model, [])
    header = _inner_header(value, model['adding_inner']['line'])
    if not statement or is_live_only() or header is None:
        return (_closed(model), [])
    loop, _, span = header
    first, last = loop.body[0], loop.body[-1]
    lines = value.program.split('\n')
    named = _named(value, statement, eval_in_scope)
    # If it comes back an accumulator with nothing to start from, where it
    # starts is the next thing to type, as for a line the (+) writes.
    inner = next((table for _, table in _nested_tables(value) if table.line == loop.lineno), None)
    pending = {'line': loop.lineno, 'row': model['adding_inner']['row'], 'label': ' '.join(named.split()),
               'labels': [column.label for column in inner.columns] if inner is not None else []}
    closed = {**_closed(model), 'pending_inner_init': pending}
    if first.lineno == span.end_lineno:
        # Its body shares the header's line, so it opens out first: the
        # header alone, then what was after its colon (unless only a pass)
        # and the new line under it, a level in.
        return (closed, [_opened_out_loop(value, loop, span, lines, named)])
    text = lines[first.lineno - 1]
    indent = text[:len(text) - len(text.lstrip())]
    statement = f'{indent}{named}'
    if len(loop.body) == 1 and isinstance(first, ast.Pass) and text.strip() == 'pass':
        return (closed, [ReplaceLines(first.lineno, first.lineno, statement)])
    return (closed, [InsertLines(((last.end_lineno or last.lineno, statement),))])


def _focused_nested(value: ForLoopTable, model) -> bool:
    """Whether the cell focused is a nested loop's table, opened full."""
    key = model.get('focused_child')
    if not isinstance(key, str) or CELL_KEY_SEP not in key:
        return False
    label = key.split(CELL_KEY_SEP, 1)[1]
    return any(column.loop and column.label == label for column in value.columns)


def _opened_out_loop(value: ForLoopTable, loop, span, lines: List[str], statement: str) -> ReplaceLines:
    """The loop on one line -- `for v in l: w = v` -- opened out into a block,
    `statement` written at the end of it."""
    line = lines[span.end_lineno - 1]
    colon = len(line.encode('utf-8')[:span.end_col_offset].decode('utf-8', 'replace'))
    header = lines[loop.lineno - 1:span.end_lineno - 1] + [line[:colon + 1].rstrip()]
    after = line[colon + 1:].strip()
    lead = lines[loop.lineno - 1]
    level = lead[:len(lead) - len(lead.lstrip())] + (value.body_indent[len(value.indent):] or '    ')
    body = [] if after == 'pass' else [level + after]
    return ReplaceLines(loop.lineno, loop.end_lineno or span.end_lineno,
                        '\n'.join(header + body + [level + statement]))


def _nested_tables(value: ForLoopTable, path: str = ''):
    """(row path, table) of each loop's table nested in this one's rows, at
    every depth: a path being the row numbers down to it, `/` between."""
    for i, row in enumerate(value.values):
        for cell in row:
            if isinstance(cell, ForLoopTable):
                here = f'{path}/{i}' if path else str(i)
                yield here, cell
                yield from _nested_tables(cell, here)


def _initializer(parents, loop, name: str):
    """The `name = ...` right before `loop` in its block -- nothing between
    them so much as naming it, as the runner reads an initializer -- or None."""
    block = next((field for _, field in ast.iter_fields(parents.get(loop))
                  if isinstance(field, list) and any(stmt is loop for stmt in field)), None)
    if block is None:
        return None
    for stmt in reversed(block[:next(n for n, s in enumerate(block) if s is loop)]):
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) \
                and stmt.targets[0].id == name:
            return stmt
        if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(stmt)):
            return None
    return None


def _init_levels(value: ForLoopTable, line: int, name: str) -> list:
    """Where an accumulator of the loop on line `line`, nested in this one,
    can start (see _loop_levels)."""
    if not value.program or not value.line < line <= value.end_line:
        return []
    return _loop_levels(value.program, line, name)


# What a starting value can't be set outside of: a function's locals are its
# own, and a class body is a scope of its own too.
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.Module)


def _loop_levels(program: str, line: int, name: str) -> list:
    """Where an accumulator of the loop on line `line` can start: right above
    each loop from the outermost one it is in -- in its function, or the
    module -- down to itself, outermost first. Each is (that loop, what
    starting there means -- `once`, or `each item` of the loop around it --
    that loop's header, the `name = ...` already right above it or None). A
    loop in no other has the one level."""
    try:
        tree = ast.parse(program)
    except SyntaxError:
        return []
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    node = next((n for n in ast.walk(tree) if isinstance(n, LOOPS) and n.lineno == line), None)
    chain = []
    while node is not None and not isinstance(node, SCOPES):
        if isinstance(node, LOOPS):
            chain.insert(0, node)
        node = parents.get(node)
    levels = []
    for k, loop in enumerate(chain):
        around = chain[k - 1] if k else None
        if around is None:
            meaning = 'once'
        elif isinstance(around, ast.While):
            meaning = 'each pass'
        else:
            meaning = f"each {' '.join(ast.get_source_segment(program, around.target).split())}"
        levels.append((loop, meaning, _header_text(program, loop), _initializer(parents, loop, name)))
    return levels


def _level_writes(program: str, levels: list, level: int, name: str, typed: str) -> Optional[List[Any]]:
    """What sets `name` to `typed` right above the loop on line `level`, one
    of `levels` -- over the line already setting it there, if one does --
    and takes out the line it started from before, when that was at another
    level. [] when that is already so; None when no level is on that line."""
    target = next((each for each in levels if each[0].lineno == level), None)
    if target is None:
        return None
    current = next((each for each in reversed(levels) if each[3] is not None), None)
    loop, _, _, there = target
    header = program.split('\n')[loop.lineno - 1]
    text = f'{header[:len(header) - len(header.lstrip())]}{name} = {typed}'
    if current is target and ast.get_source_segment(program, there.value) == typed:
        return []
    # Each command applies to the file the one before left: the lower one in
    # the file goes last, so the line numbers above it still hold.
    commands = [(there.lineno, ReplaceLines(there.lineno, there.end_lineno, text)) if there is not None
                else (loop.lineno - 0.5, InsertLines(((loop.lineno - 1, text),)))]
    if current is not None and current is not target:
        commands.append((current[3].lineno, ReplaceLines(current[3].lineno, current[3].end_lineno, None)))
    return [command for _, command in sorted(commands, key=lambda c: -c[0])]


def _current_level(levels: list) -> int:
    """The level a value starts at now -- the innermost one setting it, which
    is the one the loop starts from -- or once, when nothing sets it."""
    current = next((each for each in reversed(levels) if each[3] is not None), levels[0])
    return current[0].lineno


def _render_level_chips(levels: list, selected: Optional[int]) -> str:
    """The levels under a starting value's box, the one picked lit."""
    chips = ''.join(
        f'<span class="for-loop-init-level{" selected" if loop.lineno == selected else ""}" '
        f'snc-unfocused-clickable draggable="false" '
        f'snc-mouse-down="{html.escape(repr(InitLevelSelect(level=loop.lineno)))}" '
        f'data-tooltip="{html.escape(f"Set before {header}")}">{html.escape(meaning)}</span>'
        for loop, meaning, header, _ in levels)
    return f'<div class="for-loop-init-levels">{chips}</div>'


def _own_levels(value: ForLoopTable, col: int) -> list:
    """The levels column `col`'s accumulator can start at, when this loop is
    in another -- opened full in its row, or drawn alone -- and so has more
    than one; [] otherwise, and the box sets it right above this loop."""
    column = value.columns[col] if isinstance(col, int) and 0 <= col < len(value.columns) else None
    if column is None or not column.subject or not value.program:
        return []
    levels = _loop_levels(value.program, value.line, column.subject)
    return levels if len(levels) > 1 else []


def _open_init(model, value: ForLoopTable, col: int):
    """The model with column `col`'s starting value box open, on the value
    it starts from, at the level it is set at now when there are levels."""
    opened = _opened(model, 'editing_init', col, _init_of(value, col) or '')
    levels = _own_levels(value, col)
    if levels:
        opened['init_level'] = _current_level(levels)
    return opened


LOOPS = (ast.For, ast.AsyncFor, ast.While)


def _header_text(program: str, loop) -> str:
    """A loop's header as a column reads it: `for x in l`, `while n`."""
    if isinstance(loop, ast.While):
        return ' '.join(f'while {ast.get_source_segment(program, loop.test)}'.split())
    target, iterable = ast.get_source_segment(program, loop.target), ast.get_source_segment(program, loop.iter)
    return ' '.join(f'for {target} in {iterable}'.split())


def _inner_init_box(value: ForLoopTable, line: int, row: str, label: str, name: str):
    """(what the box setting where `name` starts holds as it opens, the
    value it opens on): the level it is set at now -- the innermost, which is
    the one the loop starts from -- or once, by default."""
    levels = _init_levels(value, line, name)
    if not levels:
        return None
    current = next((level for level in reversed(levels) if level[3] is not None), None)
    text = ast.get_source_segment(value.program, current[3].value) if current is not None else ''
    return ({'line': line, 'row': row, 'label': label, 'name': name, 'level': _current_level(levels)}, text or '')


def _write_inner_init(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in the box setting where a nested loop's accumulator starts:
    `name = value` right above the loop of the level picked -- over the
    line already setting it there, if one does -- and the line it started
    from before taken out, when that was at another level. What isn't a value
    stays open."""
    box = model['editing_inner_init']
    typed = model.get('column_input', '').strip()
    if typed and not _is_value(typed):
        return (model, [])
    if not typed or is_live_only():
        return (_closed(model), [])
    levels = _init_levels(value, box['line'], box['name'])
    return (_closed(model), _level_writes(value.program, levels, box['level'], box['name'], typed) or [])


def _open_pending_inner_init(value: ForLoopTable, model) -> None:
    """Open the box setting where a line written into a nested loop starts,
    once it is back and turns out to be an accumulator with nothing to start
    from: in the table it was written from, or the first there is when that
    iteration no longer ran. A table of that loop whose columns changed some
    other way gives up on it."""
    pending = model.get('pending_inner_init')
    if not pending:
        return
    tables = [(path, table) for path, table in _nested_tables(value) if table.line == pending['line']]
    path, table = next(((p, t) for p, t in tables if p == pending['row']), tables[0] if tables else (None, None))
    if table is None:
        return
    column = next((c for c in table.columns if _text(c.label) == pending['label']), None)
    if column is None:
        if not value.running and [c.label for c in table.columns] != pending['labels']:
            model.pop('pending_inner_init')
        return
    model.pop('pending_inner_init')
    col = table.columns.index(column)
    if column.accumulator and column.subject and _init_of(table, col) is None and not _box_open(model):
        opened = _inner_init_box(value, table.line, path, column.label, column.subject)
        if opened is not None:
            model.update(_opened(model, 'editing_inner_init', *opened))


def _write_loop(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in Add For Loop's box: `for` what it holds at the end of the
    body, holding a `pass` for the new loop's own (+) to write over. One that
    doesn't parse, or that binds a name the loop's scope already has -- which
    would read the outer loop's names over -- stays open, as typed."""
    typed = model.get('column_input', '').strip().removesuffix(':').rstrip().removeprefix('for ').lstrip()
    if not typed or is_live_only():
        return (_closed(model), [])
    try:
        written = ast.parse(f'for {typed}:\n    pass').body
    except SyntaxError:
        return (model, [])
    if len(written) != 1 or _loop_names(written[0]) & (set(value.defined) | set(value.targets)):
        return (model, [])
    return (_closed(model),
            [InsertLines(((_body_end(value), _new_branch(value, value.body_indent, f'for {typed}')),))])


def _branch_removed(value: ForLoopTable, chain: int, branch: int) -> ReplaceLines:
    """What deletes branch `branch` of the chain: an `elif` or `else` from
    the line after the branch before it ends to its own end, or -- the `if`,
    which the rest can't stand without -- the whole chain, leaving a `pass`
    when nothing else would be left in the block it is in."""
    branches = _chain_branches(value, chain)
    if branch > 0:
        return ReplaceLines(branches[branch - 1][4] + 1, branches[branch][4], None)
    first, last = chain, max(step[4] for step in branches.values())
    k = _chain_depths(value)[chain]
    parent = next(column.path[k - 1] for column in value.columns
                  if len(column.path) > k and column.path[k][0] == chain) if k else None
    block = (value.body_lines[0], _body_end(value)) if parent is None else parent[3:5]
    return ReplaceLines(first, last, f'{_chain_indent(value, chain)}pass' if tuple(block) == (first, last) else None)


def _pending_branch(value: ForLoopTable, after: int) -> dict:
    """What a branch written after line `after` is waited for by: the line
    its pass lands on, under its header, and the columns there were before."""
    return {'line': after + 2, 'labels': [column.label for column in value.columns]}


def _write_init(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in an init cell: `name = value` over the line that set the
    accumulator right before the loop, or as a new line above the loop."""
    typed = model.get('column_input', '').strip()
    if typed and not _is_value(typed):
        return (model, [])
    col = model['editing_init']
    column = value.columns[col] if 0 <= col < len(value.columns) else None
    if (not typed or is_live_only() or column is None or _accumulator(value, col, column.label) is None
            or typed == _init_of(value, col)):
        return (_closed(model), [])
    levels = _own_levels(value, col)
    if levels and model.get('init_level') is not None:
        return (_closed(model), _level_writes(value.program, levels, model['init_level'], column.subject, typed) or [])
    text = f'{value.indent}{column.subject} = {typed}'
    if column.init_span is not None:
        return (_closed(model), [ReplaceLines(column.init_span[0], column.init_span[1], text)])
    return (_closed(model), [InsertLines(((value.line - 1, text),))])


def _write_group_by(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in the box naming a dict: the dict above the loop, and the line
    at the end of its body putting each iteration's names under its value of
    the column."""
    name = model.get('column_input', '').strip()
    col = model['grouping_column']
    column = value.columns[col] if 0 <= col < len(value.columns) else None
    if not name or is_live_only() or column is None or not column.subject:
        return (_closed(model), [])
    if not name.isidentifier() or keyword.iskeyword(name) or name in value.defined:
        return (model, [])
    targets = value.targets or (column.subject,)
    item = targets[0] if len(targets) == 1 else f'({", ".join(targets)})'
    return (_closed(model), _built_up(value, column, f'{name} = {{}}',
                                      f'{name}.setdefault({column.subject}, []).append({item})'))


def _write_collect(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in the box naming a list: the list above the loop, and the line
    appending to it at the end of the body."""
    name = model.get('column_input', '').strip()
    col = model['collecting_column']
    column = value.columns[col] if 0 <= col < len(value.columns) else None
    if not name or is_live_only() or column is None or _collectable(value, col, column.label) is None:
        return (_closed(model), [])
    if not name.isidentifier() or keyword.iskeyword(name) or name in value.defined:
        # Left open, as typed: a name already in use would be overwritten.
        return (model, [])
    return (_closed(model), _built_up(value, column, f'{name} = []', f'{name}.append({column.subject})'))


def _write_join(model, value: ForLoopTable) -> Tuple[Any, List[Any]]:
    """Enter in the box naming a string: a list of its parts above the loop,
    the line appending to it where each iteration has the column's value, as
    Collect into List writes them, and the string joined from them after the
    loop. A value that isn't a string already is read as one."""
    name = model.get('column_input', '').strip()
    col = model['collecting_column']
    column = value.columns[col] if 0 <= col < len(value.columns) else None
    if not name or is_live_only() or column is None or _collectable(value, col, column.label) is None:
        return (_closed(model), [])
    if not name.isidentifier() or keyword.iskeyword(name) or name in value.defined:
        # Left open, as typed: a name already in use would be overwritten.
        return (model, [])
    parts = _unique_name(replace(value, defined=value.defined | {name}), f'{column.subject}_parts')
    values = _column_values(value, col)
    piece = column.subject if values and all(isinstance(v, str) for v in values) else f'str({column.subject})'
    after = value.body_lines[1] or value.end_line
    step = f'{value.body_indent}{parts}.append({piece})'
    joined = f'{value.indent}{name} = {model["join_sep"]!r}.join({parts})'
    ends = ((after, f'{step}\n{joined}'),) if after == value.end_line else ((after, step), (value.end_line, joined))
    return (_closed(model), [InsertLines(((value.line - 1, f'{value.indent}{parts} = []'), *ends))])
