/*---------------------------------------------------------------------------------------------
 *  Copyright (c) Microsoft Corporation. All rights reserved.
 *  Licensed under the MIT License. See License.txt in the project root for license information.
 *--------------------------------------------------------------------------------------------*/

import { createDecorator } from '../../../platform/instantiation/common/instantiation.js';
import { Event } from '../../../base/common/event.js';

export interface IVisualizationItem {
	line: number;
	visIndex: number; // static index of the log site within the line
	runId: string;
	execution_step: number;
	html: string;
	model?: unknown;
	unhandledEvents?: UiEvent[];
	/**
	 * Ids of the queued events this item applied. The editor requeues every
	 * event it doesn't find here, so events the runner declined to replay (a
	 * rebuilt model, an update that raised partway) are not lost.
	 */
	handledEventIds?: number[];
	/**
	 * Ids of queued events a loop's running table holds for the finished one:
	 * they need the values only that one has. Unanswered here but not
	 * declined, so the editor neither retries them nor drops them -- the
	 * finished table answers them, and a run superseded first sends them again.
	 */
	heldEventIds?: number[];
	/**
	 * What the visualizer asked the editor to do while producing this item
	 * (a NewCode line, a linked-line update, ...). Carried on the item, not
	 * sent after it: the item retires the events it answered from the queue,
	 * and a superseded run is killed mid-stream, so a command that trailed by
	 * one message could be lost with its event already retired. Applied in the
	 * same step the item is taken, so both land or neither does.
	 */
	commands?: SNCCommand[];
	/**
	 * Every `update` call the visualizer made while producing this item, in
	 * order, for the study log. Stripped from the item on arrival: the editor
	 * logs them and nothing else reads them.
	 */
	updates?: IVisualizerUpdate[];
	/**
	 * Which iteration of which loops the value was produced under: one
	 * `[headerLine, iteration]` per enclosing loop, outermost first. A function
	 * body counts as a loop over its calls (`[defLine, callNumber]`).
	 */
	path: LoopPath;
	/**
	 * Set on the table a `for` or `while` loop logs on its last line -- empty as it
	 * starts, filled in once it ends: the loop's header line. While the cursor is outside the loop, the table is
	 * shown in place of the loop's body; while it is inside, the body is.
	 */
	forLoopLine?: number;
	/**
	 * Set on a loop table sent while the loop is still going, which has no
	 * values: the one logged as the loop starts, with no rows, and -- for a
	 * loop that takes a while, or never ends -- the ones sent as it goes, with
	 * its rows so far. The finished one replaces them. Drawn on each run, the
	 * empty one would flash every focused cell back to its repr, so the editor
	 * keeps showing the table it had unless the loop takes a while to finish.
	 */
	forLoopRunning?: boolean;
	/**
	 * Set on the error that ended the run. It stays under the line that raised
	 * it even while that line's loop shows as its table: the table says where
	 * the loop got to, this says why it stopped there.
	 */
	uncaughtError?: boolean;
}

export type LoopPath = [number, number][];

/** One `update` call in a visualizer, as the runner reports it. */
export interface IVisualizerUpdate {
	event: UiEvent;
	modelBefore: unknown;
	/** Absent, along with `commands`, when the call raised. */
	modelAfter?: unknown;
	/** Type names of the commands this call returned. */
	commands?: string[];
	/** `ExcName: message` when the call raised; the runner's error box follows as the item's html. */
	error?: string;
	/** What the handling code said about itself via `study_note(...)`, if anything. */
	notes?: Record<string, unknown>;
}

/**
 * A loop (or function) finished running under `path`, having run `count`
 * iterations (calls). Sizes the slider on its header line.
 */
export interface ILoopReport {
	line: number;
	path: LoopPath;
	count: number;
	/** A real loop, or a function body (`count` is then its activations, numbered in entry order). */
	kind: 'loop' | 'call';
}

/**
 * A queued interaction awaiting a visualizer. `id` is stamped by
 * `sendEventToPython` and is how the runner reports back which events it
 * applied (`IVisualizationItem.handledEventIds`) -- the objects themselves
 * don't survive the trip to python and back.
 */
export type UiEvent = { id: number, line: number; visIndex: number, pythonEventStr: string, eventJSON: any };

/** A UI event as its callers build it, before it is given a queue id. */
export type UiEventSpec = Omit<UiEvent, 'id'>;

export interface IProcessResult {
	stdout: string; // Always empty from a run: program output streams as `output` messages
	stderr: string; // As above, except on the syntax-error path, which reports the error here
	exitCode: number;
	syntaxError?: boolean;
	/**
	 * The run stopped on a read past the end of the recorded stdin. Not a
	 * failure: the program is waiting for the user to type, so `exitCode` is 0
	 * and no error item was logged.
	 */
	awaitingInput?: boolean;
	/** `'line'` if more typing satisfies the read, `'eof'` if only ending the stream will. */
	awaitingKind?: 'line' | 'eof';
	/** Characters of the stdin document the program consumed. */
	stdinConsumed?: number;
}

/**
 * The setting behind live-only visualizers. When on, a visualizer is a view
 * and nothing more: every affordance that would write to the file -- action
 * buttons, drag handles, column and field menus, the link chain -- is left out
 * of the render (Python's side, see visualizer_utils.set_live_only) and
 * refused if it somehow arrives (the editor's side, see SNCController).
 */
export const SNC_LIVE_ONLY_VISUALIZERS_SETTING = 'clickacode.liveOnlyVisualizers';

export interface IProcessOptions {
	timeout?: number; // Optional timeout in milliseconds
	workingDirectory: string; // Required working directory for code execution
	filePath?: string; // Path of the file being run; sites the .snc_url_cache dir beside it
	modelsAndEventsJson?: string; // visualizers state, and events to apply
	focusedLine?: number; // 1-indexed line whose top-level visualizer should render full-size; others render with small=True
	loopSelections?: Record<string, number>; // header line -> iteration (0-based) the loop is pinned to; unpinned loops render every iteration
	stdin?: string; // The console document, replayed through the program's stdin
	stdinEof?: boolean; // Whether the document ends the stream; false makes a read past its end starve rather than see EOF
	liveOnly?: boolean; // Render visualizers without any code-writing affordance and send no code-changing command; see SNC_LIVE_ONLY_VISUALIZERS_SETTING
	/**
	 * The widget newly warmed workers should pause just before -- the one the
	 * user last interacted with. Absent means don't warm any: with nothing being
	 * interacted with there is no prefix worth skipping, and the checkpoint 3
	 * pool stays empty.
	 */
	checkpoint3WarmAt?: { line: number; visIndex: number };
	/**
	 * The `execution_step` of the earliest widget this run has to render itself.
	 * A worker paused at or before it can serve this run by running forward; one
	 * paused after it cannot, because the widget's log site is already behind it.
	 *
	 * Separate from `checkpoint3WarmAt` because they answer different questions:
	 * where to warm the next workers, versus how far into the program this run
	 * may start. They differ exactly when the user has just moved to a different
	 * widget, and keeping them apart is what lets that run take a checkpoint 2
	 * worker immediately instead of waiting for the pool to re-warm.
	 */
	checkpoint3ResumeAtStep?: number;
}

/**
 * Mime type an snc-py-exps drag carries alongside `text/plain`, holding
 * `{ expr, imports }` as JSON. `text/plain` stays the expression on its own, so
 * dropping anywhere else still works; this is what lets a drop into a Python
 * editor bring the imports the expression needs with it.
 */
export const SNC_PY_EXP_MIME = 'application/vnd.snc.py-exp';

export interface NewCodeEdit {
	type: 'insert';
	afterLine: number; // 1-indexed; 0 means insert before line 1
	text: string;
	// How many of the inserted lines are the statement's header. A visualizer
	// links only its header; the body below belongs to the user. Absent on
	// incidental edits (e.g. an auto-added import, or a step a loop's table
	// adds to the loop), which are never linked.
	headerLines?: number;
}

export type SNCCommand =
	// `imports` is what the visualizer that generated this code says it needs to
	// run. Whether the file already has them, and where a missing one goes, is
	// the editor's to decide — see pythonImports.ts.
	| { type: 'NewCode'; triggerLine: number; triggerVisIndex: number; edits: NewCodeEdit[]; imports?: string[] }
	| { type: 'CopyToClipboard'; text: string }
	// Rewrite the trailing `#%click` comment that holds the trigger line's
	// visualizer config (its columns, fields, ...). `comment` is the whole
	// comment text; null removes it. The editor finds the existing comment by
	// the rule the runner reads it with -- trailing on the trigger line
	// itself -- and replaces it, or appends one at the end of the line.
	// `line`, when present, is the line the comment is on instead: a loop's
	// table is logged on the loop's last line and saved on its header.
	| { type: 'SetConfigComment'; comment: string | null; line?: number; triggerLine: number; triggerVisIndex: number }
	// The backend supplies expression intent; the editor's linked range remains
	// authoritative for the concrete assignment target. On semantic action
	// changes, suggested_var_name requests a safe editor-side rename.
	// triggerLine/triggerVisIndex identify the visualizer that emitted this
	// update, so the editor can find that visualizer's own linked range instead
	// of a single global one (avoids cross-talk between multiple linked lines).
	| {
		type: 'ChangeSelectedText';
		expression: string;
		suggested_var_name?: string | null;
		triggerLine: number;
		triggerVisIndex: number;
	}
	// Rewrite the expression a visualizer's OWN line is showing, in place —
	// what the list visualizer's Sort does. Unlike ChangeSelectedText, which
	// edits a line the visualizer wrote and tracks by decoration, this replaces
	// an exact range of the user's own source. A range rather than a line, so a
	// `return xs` or `if xs:` can never have its keyword eaten and a multi-line
	// expression needs no special case.
	//
	// Columns are 0-based UTF-8 byte offsets, as Python's parser reports them;
	// the editor converts to its own 1-based columns, being the side that knows
	// the encoding of the document it is editing.
	| {
		type: 'ChangeSourceExpr';
		expression: string;
		start_line: number;
		start_col: number;
		end_line: number;
		end_col: number;
		triggerLine: number;
		triggerVisIndex: number;
	}
	// Rewrite whole lines `first` through `last` (1-indexed, inclusive) as
	// `text`, already indented, or remove them when it is null -- how a for
	// loop's table edits and deletes the statements its columns are. Nothing
	// is linked and the cursor stays where it is.
	| { type: 'ReplaceLines'; first: number; last: number; text: string | null; triggerLine: number; triggerVisIndex: number };

/**
 * Timing data for visualizer performance measurement.
 * All times are in milliseconds and relative to spawn time unless otherwise noted.
 */
export interface SNCTimingData {
	/** Backend timestamp (Date.now()) when spawn was called */
	spawnTimeMs: number;
	/** Time from spawn to stdin end (code sent) */
	spawnToStdinEndMs?: number;
	/** Time from spawn to first byte on stdout */
	spawnToStdoutFirstMs?: number;
	/** Time from spawn to first visualization item parsed */
	spawnToFirstItemMs?: number;
	/** Time from spawn to run completion */
	spawnToEndMs?: number;
}

export type SNCStreamMessage =
	// A command is not a message of its own: it rides on the item that produced
	// it, so a run killed between the two can't lose it. See
	// `IVisualizationItem.commands`.
	| { runId: string; type: 'item'; item: IVisualizationItem }
	| { runId: string; type: 'loop'; loop: ILoopReport }
	| { runId: string; type: 'end'; result: IProcessResult; timing?: SNCTimingData }
	| { runId: string; type: 'spawn'; timing: SNCTimingData }
	| { runId: string; type: 'error'; error: string }
	| { runId: string; type: 'warning'; warning: string }
	/**
	 * A worker warmed to checkpoint 3 accepted this run at its pause, and the
	 * program is resuming from `step`. Every widget the editor holds from before
	 * `step` has already run and will not be re-emitted, so this run's items are
	 * only part of the picture -- see SNCController's handling.
	 */
	| { runId: string; type: 'resumed'; line: number; visIndex: number; step: number }
	/**
	 * A chunk of the program's stdout/stderr. `stdinOffset` is how much of the
	 * stdin document had been consumed when it was written, which is what
	 * places the chunk between the right two lines of the console.
	 */
	| { runId: string; type: 'output'; stream: 'stdout' | 'stderr'; text: string; stdinOffset: number };

export const ISNCProcessService = createDecorator<ISNCProcessService>('sncProcessService');

export interface ISNCProcessService {
	/**
	 * Streaming API: event that delivers incremental visualization items and completion.
	 * Listen via `channel.listen('onStream')` on the renderer side.
	 */
	readonly onStream: Event<SNCStreamMessage>;

	/**
	 * Start a streaming run. Use `runId` to correlate `onStream` messages.
	 * Returns when the child process is successfully spawned and stdin sent.
	 */
	startProgram(content: string, options: IProcessOptions, runId: string): Promise<void>;

	/**
	 * Cancel a streaming run by runId. No-op if already finished or not found.
	 */
	cancel(runId: string): Promise<void>;

	/**
	 * Hand events to the run already in flight, for a visualizer it hasn't
	 * reached yet. Lets one run answer a whole gesture instead of starting a
	 * run per event; the run reports back what it managed to apply. A no-op if
	 * nothing is running -- the editor still has them queued either way.
	 */
	sendEvents(events: UiEvent[]): Promise<void>;

	/**
	 * Set the Python executable to use for spawning workers. The renderer
	 * resolves this from the Python extension via `python.interpreterPath`
	 * (or falls back to `'python3'`) and forwards it here. If the value
	 * differs from the current one, both pools are drained and refilled
	 * with the new interpreter.
	 */
	setPythonExecutable(executable: string): Promise<void>;
}
