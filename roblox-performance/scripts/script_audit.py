#!/usr/bin/env python3
"""Static performance audit for Luau source.

Finds code patterns that scale badly or run every frame. It does not execute
anything and cannot know how often a function is really called, so every
finding carries provenance "static" and a confidence. Treat results as places
to look and measure, not as proof.

    python script_audit.py src/                      # Rojo-style source tree
    python script_audit.py --dump scripts.json       # scripts exported from Studio
    python script_audit.py src/ --json out.json --min-severity medium
    python script_audit.py src/ --diff-base main     # Guard mode: changed lines only
    python script_audit.py src/ --streaming          # also check streaming assumptions

Suppress a reviewed line with a trailing comment:  -- perf-ok   or   -- perf-ok: rule-id
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
PER_FRAME_SIGNALS = "Heartbeat|RenderStepped|Stepped|PreRender|PreSimulation|PostSimulation|PreAnimation"

RULES: dict[str, dict] = {
    "busy-loop-no-yield": {
        "title": "Loop that never yields",
        "fix": "Add a yield (task.wait, an event :Wait()) or a break/return, or replace the loop with an event connection.",
    },
    "remote-in-hot-path": {
        "title": "Remote fired every frame or inside a loop",
        "fix": "Send on change, batch into one event per tick, lower the rate, and use UnreliableRemoteEvent for cosmetic or continuously superseded data. Keep gameplay-critical events reliable and server-validated.",
    },
    "per-frame-expensive-call": {
        "title": "Expensive call in per-frame code",
        "fix": "Cache the result outside the per-frame path and update it from events (ChildAdded, CollectionService signals), or run it on a slower timer.",
    },
    "connect-in-hot-path": {
        "title": "Connection created in per-frame code",
        "fix": "Connect once at setup. If it must be dynamic, store the connection and disconnect the previous one first.",
    },
    "connection-leak-risk": {
        "title": "Connection to a long-lived signal created repeatedly and not stored",
        "fix": "Store the connection and Disconnect it when the owner (character, round, UI) goes away, or use a cleanup scope (Trove/Maid/Janitor, ConnectionTracker.scope).",
    },
    "unbounded-table-growth": {
        "title": "Table grows without eviction",
        "fix": "Remove entries when their owner leaves (PlayerRemoving, Destroying), cap the size, or use a weak table for instance-keyed caches.",
    },
    "pathfinding-in-loop": {
        "title": "Pathfinding computed every frame or inside a loop",
        "fix": "Reuse the Path object, recompute on a timer or when Path.Blocked fires, share paths between NPCs heading to the same place, and stagger requests across frames.",
    },
    "nested-loop-scan": {
        "title": "Nested loops over instance collections",
        "fix": "Index once into a lookup table or use a spatial structure (assets/runtime/spatial_hash.luau) so the work is not N x M.",
    },
    "all-pairs-distance": {
        "title": "Distance checks inside nested loops",
        "fix": "Use spatial partitioning (assets/runtime/spatial_hash.luau) or workspace:GetPartBoundsInRadius so each entity only tests nearby candidates.",
    },
    "repeated-descendant-scan": {
        "title": "GetDescendants called repeatedly",
        "fix": "Scan once and keep the list current with DescendantAdded/DescendantRemoving or CollectionService tags.",
    },
    "clone-without-cleanup": {
        "title": "Instances cloned repeatedly with no visible cleanup",
        "fix": "Destroy clones when they finish (Debris:AddItem, :Destroy()) or reuse them through a pool (assets/runtime/object_pool.luau).",
    },
    "spawn-in-hot-path": {
        "title": "Thread created every frame or per loop iteration",
        "fix": "Run the work inline, or queue it for one long-lived worker loop (assets/runtime/update_scheduler.luau).",
    },
    "ui-write-per-frame": {
        "title": "UI text written every frame",
        "fix": "Update the label only when the underlying value changes (compare with the last value, or drive it from a Changed/attribute signal).",
    },
    "polling-loop": {
        "title": "Tight polling loop",
        "fix": "Replace polling with the event that signals the change (GetPropertyChangedSignal, attribute signals, a BindableEvent), or raise the wait interval.",
    },
    "table-copy-in-hot-path": {
        "title": "Table copied in per-frame code",
        "fix": "Reuse a scratch table (table.clear) or mutate in place.",
    },
    "deoptimizing-call": {
        "title": "getfenv/setfenv/loadstring disables Luau optimizations for the script",
        "fix": "Remove the call; pass state explicitly instead of through function environments.",
    },
    "legacy-scheduler": {
        "title": "Legacy wait/spawn/delay",
        "fix": "Use task.wait, task.spawn, task.delay.",
    },
    "instance-new-parent-arg": {
        "title": "Instance.new with a parent argument",
        "fix": "Create, set properties, then set Parent last.",
    },
    "server-side-cosmetics": {
        "title": "Cosmetic effects created on the server",
        "fix": "Fire one event and play the effect on each client; keep only the gameplay result on the server.",
    },
    "client-trusted-value": {
        "title": "Client sends a gameplay value to the server",
        "fix": "Send the intent (what was activated, at what target) and compute damage/rewards/prices on the server.",
    },
    "streaming-unsafe-reference": {
        "title": "Client code assumes a Workspace instance is loaded",
        "fix": "Use WaitForChild with a timeout, CollectionService signals, or make the model Persistent/Atomic if it is gameplay-critical.",
    },
}

LONG_LIVED = (
    r"(?:RunService|UserInputService|ContextActionService|Players|Workspace|workspace|game|Lighting|"
    r"ReplicatedStorage|CollectionService|GuiService|TextChatService|Teams|SoundService|MarketplaceService)"
)
YIELD_RE = re.compile(
    r"\btask\.wait\b|\bwait\s*\(|:Wait\s*\(|coroutine\.yield|Async\s*\(|:WaitForChild\s*\(|:InvokeServer\s*\(|:InvokeClient\s*\(|\.Yield\b"
)
CLEANUP_RE = re.compile(r":Destroy\s*\(|Debris|AddItem|[Pp]ool|:[Rr]elease\s*\(|ClearAllChildren|Trove|Janitor|Maid")
PLAYER_KEY_RE = re.compile(r"player|plr|userid|character|\bchar\b|humanoid|\bnpc\b|\binst\b|\bpart\b|\bmodel\b", re.I)
TRUSTED_VALUE_RE = re.compile(
    r"\b\w*(damage|dmg|amount|price|cost|coins?|cash|gems?|reward|xp|exp|health|heal|money|gold)\w*\b", re.I
)


@dataclass
class Block:
    kind: str  # function | for | while | repeat | if | do
    start: int  # char offset of the opening keyword
    line: int
    parent: "Block | None"
    end: int = -1
    header: str = ""  # text from the statement start to the block body
    hot: str = ""  # reason the block runs per frame / in a tight loop
    callback_of: str = ""  # signal this function literal is connected to
    name: str = ""
    children: list["Block"] = field(default_factory=list)

    def is_loop(self) -> bool:
        return self.kind in ("for", "while", "repeat")


def strip_code(source: str) -> str:
    """Blank out comments and string contents, keeping offsets and newlines."""
    out = list(source)
    i, n = 0, len(source)

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = source[i]
        if c == "-" and source.startswith("--", i):
            m = re.match(r"--\[(=*)\[", source[i:])
            if m:
                close = source.find("]" + m.group(1) + "]", i + len(m.group(0)))
                end = n if close < 0 else close + len(m.group(1)) + 2
            else:
                nl = source.find("\n", i)
                end = n if nl < 0 else nl
            blank(i, end)
            i = end
        elif c == "[" and re.match(r"\[=*\[", source[i:]):
            m = re.match(r"\[(=*)\[", source[i:])
            close = source.find("]" + m.group(1) + "]", i + len(m.group(0)))
            end = n if close < 0 else close + len(m.group(1)) + 2
            blank(i + len(m.group(0)), max(i + len(m.group(0)), end - len(m.group(1)) - 2))
            i = end
        elif c in "\"'`":
            j = i + 1
            while j < n and source[j] != c:
                if source[j] == "\\":
                    j += 1
                elif source[j] == "\n" and c != "`":
                    break
                j += 1
            blank(i + 1, min(j, n))
            i = j + 1
        else:
            i += 1
    return "".join(out)


TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\.\.\.|\.\.|[=~<>]=|[-+*/%^]=|->|::|\S")
EXPR_PRECEDERS = {
    "=", "(", ",", "return", "{", "[", "and", "or", "not", "..", "+", "-", "*", "/", "%", "^", "==", "~=", "<", ">",
    "<=", ">=", "+=", "-=", "*=", "/=", "..=", "then", "else", "elseif", "->",
}


def build_blocks(code: str) -> tuple[Block, list[Block]]:
    """Parse block structure from comment/string-stripped code."""
    line_starts = [0]
    for m in re.finditer("\n", code):
        line_starts.append(m.end())

    def line_of(pos: int) -> int:
        lo, hi = 0, len(line_starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if line_starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    root = Block("root", 0, 1, None, end=len(code))
    blocks: list[Block] = []
    stack: list[Block] = [root]
    awaiting_do: list[Block] = []
    prev = ""
    # `if` used as an expression (x = if a then b else c) opens no block. Track
    # how many expression-ifs are open so their then/else are ignored.
    for m in TOKEN_RE.finditer(code):
        tok = m.group(0)
        pos = m.start()

        def open_block(kind: str) -> Block:
            b = Block(kind, pos, line_of(pos), stack[-1])
            stmt_start = code.rfind("\n", 0, pos) + 1
            b.header = code[stmt_start:pos]
            stack[-1].children.append(b)
            blocks.append(b)
            stack.append(b)
            return b

        if tok == "function":
            b = open_block("function")
            after = code[m.end() : m.end() + 120]
            nm = re.match(r"\s*([A-Za-z_][\w.:]*)\s*\(", after)
            if nm:
                b.name = nm.group(1).split(".")[-1].split(":")[-1]
        elif tok == "if":
            # `else if` on one line is two tokens only in other languages; Luau uses elseif.
            if prev not in EXPR_PRECEDERS or prev in ("then", "else", "do"):
                # A statement `if` can directly follow then/else/do.
                if prev in EXPR_PRECEDERS and prev not in ("then", "else"):
                    pass
                else:
                    open_block("if")
            # expression-if: no block
        elif tok in ("for", "while"):
            awaiting_do.append(open_block(tok))
        elif tok == "do":
            if awaiting_do and awaiting_do[-1] is stack[-1]:
                b = awaiting_do.pop()
                b.header = code[b.start : pos]
            else:
                open_block("do")
        elif tok == "repeat":
            open_block("repeat")
        elif tok == "end":
            if len(stack) > 1 and stack[-1].kind != "repeat":
                stack.pop().end = m.end()
        elif tok == "until":
            if len(stack) > 1 and stack[-1].kind == "repeat":
                b = stack.pop()
                b.end = m.end()
                nl = code.find("\n", m.end())
                b.header = code[m.end() : (len(code) if nl < 0 else nl)]
        prev = tok
    for b in stack[1:]:
        b.end = len(code)
    return root, blocks


def own_text(code: str, block: Block) -> str:
    """Block text with nested function bodies blanked (they run separately)."""
    text = list(code[block.start : block.end])

    def walk(b: Block) -> None:
        for c in b.children:
            if c.kind == "function":
                for k in range(c.start - block.start, min(c.end, block.end) - block.start):
                    if 0 <= k < len(text) and text[k] != "\n":
                        text[k] = " "
            else:
                walk(c)

    walk(block)
    return "".join(text)


def classify(code: str, blocks: list[Block]) -> None:
    hot_names = set(re.findall(rf"\.(?:{PER_FRAME_SIGNALS})\s*:\s*Connect(?:Parallel)?\s*\(\s*([A-Za-z_]\w*)\s*[,)]", code))
    hot_names |= set(re.findall(r"BindToRenderStep\s*\([^()\n]*,\s*([A-Za-z_]\w*)\s*\)", code))
    for b in blocks:
        if b.kind == "function":
            m = re.search(rf"\.({PER_FRAME_SIGNALS})\s*:\s*Connect(?:Parallel)?\s*\(\s*$", b.header)
            if m:
                b.hot = f"RunService.{m.group(1)} callback"
            elif re.search(r"BindToRenderStep\s*\([^()\n]*,\s*$", b.header):
                b.hot = "BindToRenderStep callback"
            elif b.name and b.name in hot_names:
                b.hot = f"function '{b.name}' connected to a per-frame signal"
            cm = re.search(r"([A-Za-z_][\w.]*)\s*:\s*(?:Connect|Once|ConnectParallel)\s*\(\s*$", b.header)
            if cm:
                b.callback_of = cm.group(1)
        elif b.kind in ("while", "repeat"):
            body = own_text(code, b)
            cond = b.header
            waits = re.findall(r"\b(?:task\.)?wait\s*\(\s*([0-9.]*)\s*\)", body + " " + cond)
            if waits:
                fast = [w for w in waits if w == "" or (re.fullmatch(r"[0-9.]+", w) and float(w) <= 0.1)]
                if fast and re.search(r"\b(true|wait)\b", cond + " "):
                    b.hot = "loop that waits one frame (or <= 0.1 s) per iteration"
                elif fast and len(fast) == len(waits):
                    b.hot = "loop that waits one frame (or <= 0.1 s) per iteration"
            if re.search(rf"\.(?:{PER_FRAME_SIGNALS})\s*:\s*Wait\s*\(", body):
                b.hot = "loop stepping on a per-frame signal"


def context_of(block: Block | None) -> dict:
    """Walk outward from the innermost block collecting loop depth and hot state."""
    loops_local = 0
    loops_total = 0
    hot = ""
    crossed_function = False
    in_function = False
    callback_of = ""
    loop_headers: list[str] = []
    loop_kinds: list[str] = []
    b = block
    while b is not None and b.kind != "root":
        if b.is_loop():
            loops_total += 1
            if not crossed_function:
                loops_local += 1
                loop_headers.append(b.header)
                loop_kinds.append(b.kind)
        if b.hot and not hot:
            hot = b.hot
        if b.kind == "function":
            if not in_function:
                callback_of = b.callback_of
            in_function = True
            crossed_function = True
        b = b.parent
    return {
        "loops": loops_local,
        "loops_total": loops_total,
        "hot": hot,
        "in_function": in_function,
        "callback_of": callback_of,
        "loop_headers": loop_headers,
        "loop_kinds": loop_kinds,
    }


def script_kind(path: str, class_name: str | None) -> str:
    p = path.replace("\\", "/")
    low = p.lower()
    if class_name == "LocalScript" or ".client." in low:
        return "client"
    if class_name == "ModuleScript":
        if any(s in p for s in ("ServerScriptService", "ServerStorage")):
            return "server"
        if any(s in p for s in ("StarterPlayer", "StarterGui", "ReplicatedFirst", "StarterPack")):
            return "client"
        return "module"
    if class_name == "Script" or ".server." in low:
        return "server"
    if any(s in p for s in ("ServerScriptService", "ServerStorage")) or "/server/" in low:
        return "server"
    if any(s in p for s in ("StarterPlayer", "StarterGui", "ReplicatedFirst")) or "/client/" in low:
        return "client"
    return "module"


class FileAudit:
    def __init__(self, path: str, source: str, class_name: str | None, options: argparse.Namespace):
        self.path = path
        self.source = source
        self.lines = source.split("\n")
        self.code = strip_code(source)
        self.code_lines = self.code.split("\n")
        self.kind = script_kind(path, class_name)
        self.options = options
        self.root, self.blocks = build_blocks(self.code)
        classify(self.code, self.blocks)
        self.findings: list[dict] = []
        self._starts = [0]
        for m in re.finditer("\n", self.code):
            self._starts.append(m.end())
        self._sorted = sorted(self.blocks, key=lambda b: b.start)

    def line_of(self, pos: int) -> int:
        lo, hi = 0, len(self._starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self._starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    def block_at(self, pos: int) -> Block | None:
        best = None
        for b in self._sorted:
            if b.start > pos:
                break
            # The header of a block belongs to its parent's context.
            body_start = b.start + (len(b.header) if b.kind in ("for", "while") else 0)
            if body_start <= pos < b.end and (best is None or b.start >= best.start):
                best = b
        return best

    def ctx(self, pos: int) -> dict:
        return context_of(self.block_at(pos))

    def suppressed(self, line: int, rule: str) -> bool:
        for ln in (line, line - 1):
            if 1 <= ln <= len(self.lines):
                m = re.search(r"--\s*perf-ok(?::\s*([\w,\- ]+))?", self.lines[ln - 1])
                if m and (ln == line or self.lines[ln - 1].strip().startswith("--")):
                    if not m.group(1) or rule in [r.strip() for r in m.group(1).split(",")]:
                        return True
        return False

    def add(self, rule: str, severity: str, pos: int, message: str, confidence: str = "medium", context: str = "") -> None:
        line = self.line_of(pos)
        if self.suppressed(line, rule):
            return
        self.findings.append(
            {
                "rule": rule,
                "severity": severity,
                "confidence": confidence,
                "file": self.path,
                "line": line,
                "snippet": self.lines[line - 1].strip()[:200],
                "title": RULES[rule]["title"],
                "message": message,
                "context": context,
                "fix": RULES[rule]["fix"],
                "scriptKind": self.kind,
                "provenance": "static",
            }
        )

    # Rules ---------------------------------------------------------------
    def run(self) -> list[dict]:
        code = self.code
        self.rule_busy_loops()
        self.rule_calls()
        self.rule_connections()
        self.rule_tables()
        self.rule_file_level()
        if self.options.streaming and self.kind == "client":
            for m in re.finditer(r"\b(?:workspace|Workspace)((?:\.[A-Za-z_]\w*){2,})", code):
                if not re.match(r"\.(CurrentCamera|Terrain|Gravity)\b", m.group(1)):
                    self.add(
                        "streaming-unsafe-reference", "low", m.start(),
                        f"Direct path workspace{m.group(1)} errors if the instance has not streamed in.", "low",
                    )
        return self.findings

    def rule_busy_loops(self) -> None:
        for b in self.blocks:
            if b.kind == "while" and re.search(r"while\s+true\s*$", b.header.strip()):
                body = own_text(self.code, b)
                if not YIELD_RE.search(body) and not re.search(r"\b(break|return|error)\b", body):
                    self.add(
                        "busy-loop-no-yield", "critical", b.start,
                        "`while true do` with no yield, break or return freezes the script's thread and the frame.",
                        "medium",
                    )
            if b.is_loop() and b.hot and "per iteration" in b.hot:
                body = own_text(self.code, b)
                if not re.search(r":Connect\s*\(|:Wait\s*\(", body) and len(body.strip().split("\n")) <= 40:
                    ctx = context_of(b.parent)
                    if not ctx["hot"]:
                        self.add(
                            "polling-loop", "low", b.start,
                            "Loop re-checks state every frame (or faster than 10 Hz).", "low", b.hot,
                        )

    CALLS = [
        (r":GetDescendants\s*\(", "high", "GetDescendants walks and allocates the whole subtree"),
        (r":FindFirstChild\s*\([^()\n]*,\s*true\s*\)", "medium", "recursive FindFirstChild searches the whole subtree"),
        (r":WaitForChild\s*\(", "medium", "WaitForChild in per-frame code can yield mid-frame"),
        (r"\bInstance\.new\s*\(", "medium", "creates an instance every frame"),
        (r":Clone\s*\(", "medium", "clones an instance every frame"),
        (r":(?:GetPartBoundsInBox|GetPartBoundsInRadius|GetPartsInPart|GetTouchingParts)\s*\(", "medium", "spatial query every frame"),
        (r"\bHttpService\s*:\s*JSON(?:Encode|Decode)\s*\(", "medium", "JSON serialization every frame"),
        (r":SetAttribute\s*\(", "medium", "attribute writes replicate and fire change signals every frame"),
        (r"\bTweenService\s*:\s*Create\s*\(", "medium", "creates a Tween every frame"),
        (r":GetTagged\s*\(", "low", "CollectionService:GetTagged allocates a new list every call"),
        (r":GetChildren\s*\(", "low", "GetChildren allocates a new list every call"),
        (r"\btable\.sort\s*\(", "low", "sorts every frame"),
    ]

    def rule_calls(self) -> None:
        code = self.code
        for pattern, severity, why in self.CALLS:
            for m in re.finditer(pattern, code):
                ctx = self.ctx(m.start())
                if ctx["hot"]:
                    # A scan in the loop header of a per-frame loop is the same cost.
                    sev = severity
                    if ctx["loops"] >= 1 and severity == "medium":
                        sev = "high"
                    self.add("per-frame-expensive-call", sev, m.start(), f"{why}.", "medium", ctx["hot"])

        for m in re.finditer(r":(FireServer|FireClient|FireAllClients|InvokeServer|InvokeClient)\s*\(", code):
            ctx = self.ctx(m.start())
            if ctx["hot"]:
                self.add(
                    "remote-in-hot-path", "high", m.start(),
                    f"{m.group(1)} runs every frame: up to 60 network events per second per caller.", "medium", ctx["hot"],
                )
            elif "for" in ctx["loop_kinds"]:
                # A timed while-loop that sends once per tick is fine; a for-loop
                # sends once per element.
                self.add(
                    "remote-in-hot-path", "medium", m.start(),
                    f"{m.group(1)} inside a loop sends one event per iteration; one batched event is usually enough.",
                    "low", "inside a loop",
                )
            if m.group(1) == "FireServer" and self.kind == "client":
                line = self.lines[self.line_of(m.start()) - 1]
                args = line[line.find("FireServer") :]
                tv = TRUSTED_VALUE_RE.search(strip_code(args))
                if tv:
                    self.add(
                        "client-trusted-value", "medium", m.start(),
                        f"Argument `{tv.group(0)}` looks like a gameplay value chosen by the client. This is a security concern (exploitable), not only a performance one.",
                        "low",
                    )

        for m in re.finditer(r":ComputeAsync\s*\(|:CreatePath\s*\(", code):
            ctx = self.ctx(m.start())
            is_compute = "Compute" in m.group(0)
            if ctx["hot"]:
                self.add("pathfinding-in-loop", "high", m.start(), "Path computed in per-frame code.", "medium", ctx["hot"])
            elif ctx["loops"] >= 1:
                self.add(
                    "pathfinding-in-loop", "high" if is_compute else "medium", m.start(),
                    "Path created/computed for every loop iteration (one per NPC per pass).", "medium", "inside a loop",
                )

        for m in re.finditer(r"\b(?:task\.spawn|task\.defer|coroutine\.wrap|coroutine\.create)\s*\(", code):
            ctx = self.ctx(m.start())
            if ctx["hot"]:
                self.add("spawn-in-hot-path", "medium", m.start(), "A new thread is created every frame.", "medium", ctx["hot"])

        for m in re.finditer(r"\btable\.clone\s*\(|\{\s*(?:table\.)?unpack\s*\(", code):
            ctx = self.ctx(m.start())
            if ctx["hot"]:
                self.add("table-copy-in-hot-path", "low", m.start(), "Allocates a table copy every frame.", "medium", ctx["hot"])

        if self.kind != "server":
            for m in re.finditer(r"\.Text\s*=(?!=)", code):
                ctx = self.ctx(m.start())
                if ctx["hot"]:
                    self.add(
                        "ui-write-per-frame", "medium", m.start(),
                        "Text is assigned every frame; each change re-lays out and re-rasterizes the label.",
                        "medium", ctx["hot"],
                    )

        for m in re.finditer(r"\.Magnitude\b", code):
            ctx = self.ctx(m.start())
            if ctx["loops"] >= 2:
                self.add(
                    "all-pairs-distance", "high" if ctx["hot"] else "medium", m.start(),
                    "Distance computed inside nested loops: cost grows with the square of the entity count.",
                    "medium", ctx["hot"] or f"{ctx['loops']} nested loops",
                )

        scan = re.compile(r":(?:GetDescendants|GetChildren|GetPlayers|GetTagged)\s*\(")
        for b in self.blocks:
            if b.kind == "for":
                ctx = context_of(b)
                if ctx["loops"] >= 2:
                    headers = " ".join(ctx["loop_headers"])
                    if len(scan.findall(headers)) >= 2:
                        self.add(
                            "nested-loop-scan", "high" if ctx["hot"] else "medium", b.start,
                            "Nested iteration over two instance collections (N x M work).", "medium",
                            ctx["hot"] or "nested loops",
                        )

        for m in re.finditer(r":GetDescendants\s*\(", code):
            ctx = self.ctx(m.start())
            if ctx["loops"] >= 1 and not ctx["hot"]:
                self.add(
                    "repeated-descendant-scan", "medium", m.start(),
                    "GetDescendants inside a loop rescans the subtree every iteration.", "medium", "inside a loop",
                )

        for m in re.finditer(r"\b(getfenv|setfenv|loadstring)\s*\(", code):
            self.add("deoptimizing-call", "medium", m.start(), f"{m.group(1)} turns off Luau optimizations for this script.", "high")

    def rule_connections(self) -> None:
        code = self.code
        file_has_cleanup = bool(re.search(r":Disconnect\s*\(|Trove|Janitor|Maid|:cleanup\s*\(|:Cleanup\s*\(", code))
        for m in re.finditer(r"([A-Za-z_][\w.]*(?:\s*:\s*GetPropertyChangedSignal\s*\([^()\n]*\))?)\s*:\s*Connect\s*\(", code):
            pos = m.start()
            ctx = self.ctx(pos)
            if ctx["hot"]:
                self.add(
                    "connect-in-hot-path", "high", pos,
                    "A new connection is made every frame; they accumulate and all fire.", "medium", ctx["hot"],
                )
                continue
            if not ctx["in_function"]:
                continue
            signal = m.group(1)
            long_lived = re.match(LONG_LIVED + r"\b", signal) or re.search(rf"\.(?:{PER_FRAME_SIGNALS})$", signal)
            repeated_owner = re.search(
                r"(CharacterAdded|PlayerAdded|ChildAdded|DescendantAdded|CharacterAppearanceLoaded|Touched|Triggered|Activated|Equipped|OnServerEvent|OnClientEvent|Died)$",
                ctx["callback_of"],
            )
            if not long_lived or not (repeated_owner or ctx["loops"] >= 1):
                continue
            stmt_start = code.rfind("\n", 0, pos) + 1
            prefix = code[stmt_start:pos].strip()
            stored = bool(re.search(r"=\s*$|\(\s*$|,\s*$|return\s*$", prefix))
            if stored and file_has_cleanup:
                continue
            where = f"inside a {ctx['callback_of']} handler" if repeated_owner else "inside a loop"
            self.add(
                "connection-leak-risk", "medium" if stored else "high", pos,
                f"`{signal}` outlives the handler's owner, and a new connection is made {where}"
                + ("; no Disconnect found in this file." if stored else " without keeping the connection."),
                "medium" if not stored else "low", where,
            )

    def rule_tables(self) -> None:
        code = self.code
        top_tables = set()
        depth_zero = {id(b) for b in self.root.children}
        for m in re.finditer(r"^local\s+([A-Za-z_]\w*)\s*(?::[^=\n]+)?=\s*\{\s*\}", code, re.M):
            if self.block_at(m.start()) is None:
                top_tables.add(m.group(1))
        del depth_zero
        for name in top_tables:
            esc = re.escape(name)
            shrinks = re.search(
                rf"\b{esc}\s*\[[^\]\n]+\]\s*=\s*nil\b|table\.(?:remove|clear)\s*\(\s*{esc}\b|(?<!local )\b{esc}\s*=\s*\{{|setmetatable\s*\(\s*{esc}\s*,|__mode",
                code,
            )
            if shrinks:
                continue
            reported = False
            for m in re.finditer(rf"\b{esc}\s*\[([^\]\n]+)\]\s*=(?!=)|table\.insert\s*\(\s*{esc}\s*,", code):
                ctx = self.ctx(m.start())
                if not ctx["in_function"] or reported:
                    continue
                key = m.group(1) or ""
                player_keyed = bool(PLAYER_KEY_RE.search(key))
                in_event = bool(ctx["callback_of"]) or bool(ctx["hot"]) or ctx["loops"] >= 1
                if player_keyed:
                    self.add(
                        "unbounded-table-growth", "medium", m.start(),
                        f"`{name}` is keyed by `{key.strip()}` and nothing in this file ever removes entries: it grows with every player/instance that has existed.",
                        "medium",
                    )
                    reported = True
                elif in_event:
                    self.add(
                        "unbounded-table-growth", "medium" if ctx["hot"] else "low", m.start(),
                        f"Entries are added to module-level `{name}` at runtime and nothing in this file removes them.",
                        "low", ctx["hot"] or ("event handler" if ctx["callback_of"] else "loop"),
                    )
                    reported = True

    def rule_file_level(self) -> None:
        code = self.code
        legacy = [m for m in re.finditer(r"(?<![\w.:])(wait|spawn|delay)\s*\(", code)]
        if legacy:
            names = sorted({m.group(1) for m in legacy})
            self.add(
                "legacy-scheduler", "low", legacy[0].start(),
                f"{len(legacy)} call(s) to legacy {', '.join(names)}: these run on the 30 Hz legacy scheduler and can be throttled.",
                "high",
            )
        parent_arg = [m for m in re.finditer(r"\bInstance\.new\s*\(\s*[\"'][^\"'\n]*[\"']\s*,\s*[^\s)]", code)]
        if parent_arg:
            self.add(
                "instance-new-parent-arg", "low", parent_arg[0].start(),
                f"{len(parent_arg)} use(s) of Instance.new(class, parent): properties set afterwards replicate one by one.",
                "high",
            )
        scans = [m for m in re.finditer(r":GetDescendants\s*\(", code)]
        if len(scans) >= 3 and not any(f["rule"] in ("repeated-descendant-scan", "per-frame-expensive-call") for f in self.findings):
            self.add(
                "repeated-descendant-scan", "low", scans[0].start(),
                f"GetDescendants is called in {len(scans)} places in this file.", "low",
            )
        clones = []
        for m in re.finditer(r":Clone\s*\(", code):
            ctx = self.ctx(m.start())
            if ctx["in_function"] and not ctx["hot"] and (ctx["callback_of"] or ctx["loops"] >= 1):
                clones.append(m)
        if clones and not CLEANUP_RE.search(code):
            self.add(
                "clone-without-cleanup", "medium", clones[0].start(),
                f"{len(clones)} Clone() call(s) run from event handlers or loops and this file never destroys or pools anything.",
                "low",
            )
        if self.kind == "server":
            cosmetic = []
            for m in re.finditer(r"\bTweenService\s*:\s*Create\s*\(|:Emit\s*\(", code):
                cosmetic.append(m.start())
            for m in re.finditer(r"\bInstance\.new\s*\(", code):
                line = self.lines[self.line_of(m.start()) - 1]
                if re.search(r"Instance\.new\s*\(\s*[\"'](ParticleEmitter|Beam|Trail|Explosion|Fire|Smoke|Sparkles|PointLight|Highlight)[\"']", line):
                    cosmetic.append(m.start())
            if cosmetic:
                self.add(
                    "server-side-cosmetics", "low", min(cosmetic),
                    f"{len(cosmetic)} cosmetic effect call(s) in a server script: the server simulates and replicates each one to every client.",
                    "low",
                )


def load_inputs(args: argparse.Namespace) -> list[tuple[str, str, str | None]]:
    files: list[tuple[str, str, str | None]] = []
    if args.dump:
        data = json.loads(Path(args.dump).read_text(encoding="utf-8"))
        scripts = data.get("scripts", data) if isinstance(data, dict) else data
        for s in scripts:
            files.append((s["path"], s.get("source", ""), s.get("className")))
    for raw in args.paths:
        p = Path(raw)
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.suffix in (".luau", ".lua") and not any(part in args.exclude for part in f.parts):
                    files.append((f.as_posix(), f.read_text(encoding="utf-8", errors="replace"), None))
        elif p.is_file():
            files.append((p.as_posix(), p.read_text(encoding="utf-8", errors="replace"), None))
        else:
            print(f"warning: {raw} not found", file=sys.stderr)
    return files


def changed_lines(base: str, path: str) -> set[int] | None:
    try:
        out = subprocess.run(
            ["git", "diff", "-U0", base, "--", path], capture_output=True, text=True, check=True
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    lines: set[int] = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", out, re.M):
        start, count = int(m.group(1)), int(m.group(2) or "1")
        lines.update(range(start, start + count))
    return lines


def audit(files: list[tuple[str, str, str | None]], args: argparse.Namespace) -> dict:
    findings: list[dict] = []
    total_lines = 0
    errors: list[str] = []
    for path, source, class_name in files:
        total_lines += source.count("\n") + 1
        try:
            file_findings = FileAudit(path, source, class_name, args).run()
        except Exception as exc:  # keep auditing other files
            errors.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        if args.diff_base:
            changed = changed_lines(args.diff_base, path)
            if changed is not None:
                file_findings = [f for f in file_findings if f["line"] in changed]
        # Cap repeats of one rule per file so a single pattern cannot flood the report.
        per_rule: dict[str, int] = {}
        for f in sorted(file_findings, key=lambda f: (SEVERITY_ORDER[f["severity"]], f["line"])):
            per_rule[f["rule"]] = per_rule.get(f["rule"], 0) + 1
            if per_rule[f["rule"]] <= args.max_per_rule:
                findings.append(f)
            elif per_rule[f["rule"]] == args.max_per_rule + 1:
                findings[-1]["moreInFile"] = True
    min_rank = SEVERITY_ORDER[args.min_severity]
    findings = [f for f in findings if SEVERITY_ORDER[f["severity"]] <= min_rank]
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["file"], f["line"]))
    by_sev = {s: 0 for s in SEVERITY_ORDER}
    by_rule: dict[str, int] = {}
    for f in findings:
        by_sev[f["severity"]] += 1
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "schema": "perfkit.script_audit/1",
        "provenance": "static",
        "summary": {
            "files": len(files),
            "lines": total_lines,
            "findings": len(findings),
            "bySeverity": by_sev,
            "byRule": dict(sorted(by_rule.items(), key=lambda kv: -kv[1])),
            "minSeverity": args.min_severity,
            "guardMode": bool(args.diff_base),
            "errors": errors,
        },
        "findings": findings,
        "note": "Static analysis cannot see call frequency or data sizes. Confirm with a profile before changing code.",
    }


def print_text(result: dict, limit: int) -> None:
    s = result["summary"]
    sev = s["bySeverity"]
    print(
        f"script_audit: {s['files']} files, {s['lines']} lines -> {s['findings']} findings "
        f"(critical {sev['critical']}, high {sev['high']}, medium {sev['medium']}, low {sev['low']})"
    )
    for f in result["findings"][:limit]:
        ctx = f" [{f['context']}]" if f["context"] else ""
        print(f"\n{f['severity'].upper():8} {f['rule']}  {f['file']}:{f['line']}{ctx}")
        print(f"         {f['snippet']}")
        print(f"         {f['message']} (confidence: {f['confidence']})")
        print(f"         fix: {f['fix']}")
    if len(result["findings"]) > limit:
        print(f"\n... {len(result['findings']) - limit} more (use --json for the full list)")
    for e in s["errors"]:
        print(f"error: {e}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", help="files or directories of .luau/.lua source")
    parser.add_argument("--dump", help="JSON exported from Studio: [{path, className, source}]")
    parser.add_argument("--json", help="write full results to this file ('-' for stdout)")
    parser.add_argument("--min-severity", choices=list(SEVERITY_ORDER), default="low")
    parser.add_argument("--max-per-rule", type=int, default=5, help="findings of one rule kept per file")
    parser.add_argument("--streaming", action="store_true", help="check client code for instance-streaming assumptions")
    parser.add_argument("--diff-base", help="Guard mode: only report findings on lines changed since this git ref")
    parser.add_argument("--fail-on", choices=list(SEVERITY_ORDER), help="exit 1 if a finding at or above this severity exists")
    parser.add_argument("--exclude", nargs="*", default=["Packages", "node_modules", "_Index", ".git", "DevPackages"])
    parser.add_argument("--limit", type=int, default=40, help="findings printed in text mode")
    parser.add_argument("--list-rules", action="store_true")
    args = parser.parse_args(argv)

    if args.list_rules:
        for rule, info in RULES.items():
            print(f"{rule:28} {info['title']}")
        return 0
    if not args.paths and not args.dump:
        parser.error("give source paths or --dump")
    files = load_inputs(args)
    result = audit(files, args)
    if args.json == "-":
        json.dump(result, sys.stdout, indent=1)
    else:
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=1), encoding="utf-8")
        print_text(result, args.limit)
    if args.fail_on:
        rank = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER[f["severity"]] <= rank for f in result["findings"]):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
