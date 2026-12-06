"""Parse the Inform 7 source of *Scents & Semiosis* into a JSON corpus.

The hard part is that Inform 7 uses square brackets for two different things:

    [ this is a comment, and comments nest ]
    "this is a string with a [substitution] in it"

so you cannot strip comments with a regex without destroying the corpus. This
module lexes the source properly (CODE / STRING / COMMENT states), blanks out
the comments, leaves string literals verbatim, and only then looks for list
assignments.

Usage:
    python -m scents.parse_i7 sourceCode.txt -o scents/data/corpus.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Lexer
# --------------------------------------------------------------------------

CODE, STRING, COMMENT = "code", "string", "comment"


@dataclass
class LexResult:
    """Source with comments blanked out, plus the spans of surviving strings."""

    text: str
    string_spans: list[tuple[int, int]]  # (start, end) of each literal, quotes included
    unterminated: str | None = None


def lex(source: str) -> LexResult:
    """Blank comments to spaces, preserving offsets and all string literals.

    Inform 7 rules we rely on:
      * Outside a string, ``[`` opens a comment and comments nest.
      * A string literal is delimited by ``"`` with no escape character; a
        literal double quote is written ``[quotation mark]``, so the first
        ``"`` always closes the string.
      * Inside a string, ``[...]`` is a text substitution and is *content*.
      * Inside a comment, quotes are not special; only bracket nesting counts.

    Offsets are preserved (comments become spaces, newlines kept) so that error
    messages can report accurate line numbers.
    """
    out: list[str] = []
    spans: list[tuple[int, int]] = []
    state = CODE
    depth = 0
    str_start = -1
    unterminated = None

    for i, ch in enumerate(source):
        if state == CODE:
            if ch == '"':
                state = STRING
                str_start = i
                out.append(ch)
            elif ch == "[":
                state = COMMENT
                depth = 1
                out.append(" ")
            else:
                out.append(ch)
        elif state == STRING:
            out.append(ch)
            if ch == '"':
                state = CODE
                spans.append((str_start, i + 1))
        else:  # COMMENT
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    state = CODE
            out.append("\n" if ch == "\n" else " ")

    if state == STRING:
        unterminated = f"unterminated string starting at offset {str_start}"
    elif state == COMMENT:
        unterminated = f"unterminated comment (depth {depth}) at end of file"

    return LexResult("".join(out), spans, unterminated)


# --------------------------------------------------------------------------
# Assignment finding
# --------------------------------------------------------------------------

# Identifiers may start with a digit ("3pre", "8finsyll") and may be several
# words long ("The generic composite list").
IDENT = r"[A-Za-z0-9][A-Za-z0-9'-]*"

# "foo is a list of texts that varies" — the authoritative set of list names.
# Non-greedy so the name stops before "is a list of".
LIST_DECL_RE = re.compile(
    rf"(?:^|[.;\n])\s*(?:[Tt]he\s+)?(?P<name>{IDENT}(?:[ \t]+{IDENT})*?)"
    r"\s+is\s+a\s+list\s+of\s+(?P<what>texts?|lists?|things?)\b"
)

# "A theme has a list of texts called the twist."
PROP_DECL_RE = re.compile(
    rf"\bhas\s+a\s+list\s+of\s+texts?\s+called\s+(?:the\s+)?(?P<prop>{IDENT})"
)

# Object declarations: "Goth is a theme in startroom." / "orchard is a scent-stage."
OBJ_DECL_RE = re.compile(
    rf"(?:^|[.\n])\s*(?P<name>{IDENT})\s+is\s+an?\s+"
    r"(?P<kind>theme|scent-stage|play-mode)\b",
    re.MULTILINE,
)

# Trailing "... is" / "... is a" immediately before a '{'. The stray article is
# a typo in the original source ("heretics is a {") that we tolerate.
ASSIGN_TAIL_RE = re.compile(r"\s+is(?:\s+an?)?\s*$")

TRAILING_WORDS_RE = re.compile(rf"({IDENT})\s*$")


def normalise(name: str) -> str:
    """Fold an Inform identifier to a corpus key."""
    name = name.strip().lower()
    name = re.sub(r"^the\s+", "", name)
    return re.sub(r"\s+", " ", name)


def find_list_bodies(text: str) -> list[tuple[int, int]]:
    """Return (brace_open, brace_close) for each top-level ``{...}``.

    Brace matching is string-aware: a ``}`` inside a literal does not close the
    list. (Nothing in this source nests braces, but we handle it anyway.)
    """
    bodies = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 1
            i += 1
            continue
        if ch == "{":
            start = i
            depth = 0
            while i < n:
                c = text[i]
                if c == '"':
                    i += 1
                    while i < n and text[i] != '"':
                        i += 1
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        bodies.append((start, i))
                        break
                i += 1
        i += 1
    return bodies


def split_entries(body: str) -> tuple[list[str], list[str]]:
    """Split a ``{...}`` body into string literals. Returns (entries, junk)."""
    entries: list[str] = []
    junk: list[str] = []
    i, n = 0, len(body)
    pending = ""
    while i < n:
        ch = body[i]
        if ch == '"':
            j = i + 1
            while j < n and body[j] != '"':
                j += 1
            entries.append(body[i + 1 : j])
            i = j + 1
            pending = ""
            continue
        if ch not in ", \t\r\n":
            pending += ch
        elif pending:
            junk.append(pending)
            pending = ""
        i += 1
    if pending:
        junk.append(pending)
    return entries, junk


def trailing_names(head: str, max_words: int = 4) -> list[tuple[str, int]]:
    """Candidate identifiers ending at `head`, longest first.

    Returns (normalised_name, start_offset_in_head) pairs.
    """
    words: list[tuple[str, int]] = []
    rest = head
    for _ in range(max_words):
        m = TRAILING_WORDS_RE.search(rest)
        if not m:
            break
        words.insert(0, (m.group(1), m.start(1)))
        rest = rest[: m.start()]
        # Only continue across a plain space, not across punctuation.
        if not rest.endswith((" ", "\t")):
            break
    return [
        (normalise(" ".join(w for w, _ in words[i:])), words[i][1])
        for i in range(len(words))
    ]


def starts_sentence(lhs: str, name_start: int) -> bool:
    """True if the identifier at `name_start` opens a sentence.

    Inform initialisations sit at the start of a sentence ("foo is {...}",
    "Goth is a theme. The twist of goth is {...}"), whereas runtime assignments
    are statements inside a phrase body ("now clique is {};"). Without this
    check, `now temp-stink is {}` in `To say scent-place` silently overwrites
    the real `temp-stink` corpus entry with an empty list.
    """
    before = re.sub(r"\b[Tt]he\s*$", "", lhs[:name_start])
    line_prefix = before.rsplit("\n", 1)[-1]
    if line_prefix == "":
        return True  # column 0: a top-level declaration
    if line_prefix.rstrip().endswith("."):
        return True  # second sentence on the same line
    return False  # indented => a statement inside a phrase body


@dataclass
class Corpus:
    lists: dict[str, list[str]] = field(default_factory=dict)
    themes: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    stages: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    play_modes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse(source: str) -> Corpus:
    lexed = lex(source)
    if lexed.unterminated:
        raise ValueError(f"lexing failed: {lexed.unterminated}")
    text = lexed.text
    corpus = Corpus()

    # Pass 1: declarations. These give us the authoritative name sets, so that
    # assignment-matching never has to guess whether a phrase like
    # "now the themelist is {}" is a declaration (it is not).
    declared: set[str] = set()
    for m in LIST_DECL_RE.finditer(text):
        if m.group("what").startswith("text"):
            declared.add(normalise(m.group("name")))

    prop_names = {normalise(m.group("prop")) for m in PROP_DECL_RE.finditer(text)}

    theme_names: list[str] = []
    stage_names: list[str] = []
    for m in OBJ_DECL_RE.finditer(text):
        name = normalise(m.group("name"))
        kind = m.group("kind")
        if kind == "theme" and name not in theme_names:
            theme_names.append(name)
        elif kind == "scent-stage" and name not in stage_names:
            stage_names.append(name)
        elif kind == "play-mode" and name not in corpus.play_modes:
            corpus.play_modes.append(name)
    corpus.themes = {n: {} for n in theme_names}
    corpus.stages = {n: {} for n in stage_names}
    objects = {**{n: "theme" for n in theme_names}, **{n: "stage" for n in stage_names}}

    def line_of(offset: int) -> int:
        return text.count("\n", 0, offset) + 1

    # Pass 2: assignments.
    for open_i, close_i in find_list_bodies(text):
        head = text[max(0, open_i - 200) : open_i]
        body = text[open_i + 1 : close_i]
        entries, junk = split_entries(body)
        line = line_of(open_i)

        tail = ASSIGN_TAIL_RE.search(head)
        if not tail:
            # Not an assignment at all, e.g. `preload images {"a.png", ...}`.
            continue
        lhs = head[: tail.start()]

        target: dict[str, list[str]] | None = None
        key: str | None = None
        label = ""

        # "<prop> of <object>"
        obj_m = re.search(rf"({IDENT})\s+of\s+({IDENT})\s*$", lhs)
        if obj_m:
            prop, obj = normalise(obj_m.group(1)), normalise(obj_m.group(2))
            if obj in objects and prop in prop_names and starts_sentence(lhs, obj_m.start(1)):
                kind = objects[obj]
                target = corpus.themes[obj] if kind == "theme" else corpus.stages[obj]
                key, label = prop, f"{obj}.{prop}"

        # plain list name
        if target is None:
            for cand, at in trailing_names(lhs):
                if cand in declared and starts_sentence(lhs, at):
                    target, key, label = corpus.lists, cand, cand
                    break

        if target is None or key is None:
            corpus.warnings.append(
                f"line {line}: unidentified {{...}} with {len(entries)} entries; "
                f"lhs={lhs[-60:]!r}"
            )
            continue

        if key in target:
            corpus.warnings.append(f"line {line}: duplicate '{label}' - overwriting")
        target[key] = entries

        if junk:
            corpus.warnings.append(
                f"line {line}: non-string tokens in '{label}': {junk[:5]}"
            )

    missing = sorted(declared - set(corpus.lists))
    for name in missing:
        # Runtime accumulators (poplist, notelist, clique...) are declared but
        # never given a literal. That is expected; note them without alarm.
        corpus.lists.setdefault(name, [])
    if missing:
        corpus.warnings.append(
            f"{len(missing)} declared list(s) have no literal (runtime state): "
            f"{', '.join(missing)}"
        )

    return corpus


# --------------------------------------------------------------------------
# Reference validation
# --------------------------------------------------------------------------

# Substitutions that take a list name as an argument.
LIST_TAKING = {
    "pop", "uppop", "downpop", "titlepop", "alldownpop", "noreppop",
    "scentpop", "notepop", "friendpop", "assoc", "m", "dject", "addfrag",
    "delay",
}

SUB_RE = re.compile(r"\[([^\[\]]*)\]")


def analyse(corpus: Corpus) -> dict:
    """Report on substitution verbs used and unresolved list references."""
    verbs: Counter[str] = Counter()
    refs: Counter[str] = Counter()
    unresolved: dict[str, list[str]] = {}

    def scan(owner: str, entries: list[str]) -> None:
        for entry in entries:
            for m in SUB_RE.finditer(entry):
                inner = m.group(1).strip()
                if not inner:
                    continue
                head = inner.split()[0].lower()
                verbs[head] += 1
                if head in LIST_TAKING and len(inner.split()) >= 2:
                    target = normalise(" ".join(inner.split()[1:]))
                    refs[target] += 1
                    if target not in corpus.lists:
                        unresolved.setdefault(target, []).append(owner)

    for name, entries in corpus.lists.items():
        scan(name, entries)
    for theme, props in corpus.themes.items():
        for prop, entries in props.items():
            scan(f"{theme}.{prop}", entries)
    for stage, props in corpus.stages.items():
        for prop, entries in props.items():
            scan(f"{stage}.{prop}", entries)

    return {
        "verbs": dict(verbs.most_common()),
        "unresolved_refs": {k: sorted(set(v)) for k, v in sorted(unresolved.items())},
        "referenced_lists": len(refs),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path, help="path to sourceCode.txt")
    ap.add_argument("-o", "--out", type=Path, default=Path("scents/data/corpus.json"))
    ap.add_argument("--report", action="store_true", help="print analysis to stderr")
    args = ap.parse_args(argv)

    source = args.source.read_text(encoding="utf-8")
    corpus = parse(source)
    report = analyse(corpus)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(
            {
                "lists": corpus.lists,
                "themes": corpus.themes,
                "stages": corpus.stages,
                "play_modes": corpus.play_modes,
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    total_entries = sum(len(v) for v in corpus.lists.values())
    total_entries += sum(len(e) for p in corpus.themes.values() for e in p.values())
    total_entries += sum(len(e) for p in corpus.stages.values() for e in p.values())

    print(f"lists      : {len(corpus.lists)}", file=sys.stderr)
    print(f"themes     : {len(corpus.themes)} {list(corpus.themes)}", file=sys.stderr)
    print(f"stages     : {len(corpus.stages)} {list(corpus.stages)}", file=sys.stderr)
    print(f"play modes : {corpus.play_modes}", file=sys.stderr)
    print(f"entries    : {total_entries}", file=sys.stderr)
    print(f"warnings   : {len(corpus.warnings)}", file=sys.stderr)
    for w in corpus.warnings:
        print(f"  ! {w}", file=sys.stderr)
    if args.report:
        print("\nverbs:", file=sys.stderr)
        for verb, n in report["verbs"].items():
            print(f"  {n:5d}  {verb}", file=sys.stderr)
        print(f"\nunresolved list refs: {len(report['unresolved_refs'])}", file=sys.stderr)
        for ref, owners in report["unresolved_refs"].items():
            print(f"  ? {ref}  <- {owners[:4]}", file=sys.stderr)
    print(f"\nwrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
