"""Scents & Semiosis in a terminal: the story the web page plays (story.py), on a page the terminal prints as the
story writes it.

    python -m scents             play
    python -m scents --seed 7    play the same game every time
    python -m scents --auto      watch a game play itself

Links get a number as they appear, and the menu's (Begin, Modes, Content) are listed after them: answer with the
number (or with what the link would send: advance, endnote...). Where the game waits for any key, press Enter; where
it takes a beat, it waits a second. q quits.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import re
import shutil
import sys

from .page import game_page
from .screen import Screen
from .story import Story

BLOCKS = {"div", "table", "tr", "h2", "ul", "li"}  # elements that start on a new line and end with one
MENUS = {"endnote", "warning", "mode"}  # what --auto doesn't choose
STYLE_CODES = {"roman": [], "italic": [3], "bold": [1]}
UNDERLINE, DIM = 4, 2


class Quit(Exception):
    pass


class Terminal(Screen):
    def __init__(self, colour: bool = True, auto: random.Random | None = None):
        super().__init__(game_page())
        self.colour = colour
        self.auto = auto  # chooses for the player, if set
        self.beat_seconds = 0 if auto else 1
        self.width = min(shutil.get_terminal_size((80, 24)).columns, 88)
        self.column = 0
        self.fresh = False  # whether there's anything new to read since the player last answered
        self.numbered: list = []  # command links put on the page since the last command, numbered from 1

    # -- Writing ---------------------------------------------------------------------------------------------------

    def write(self, text: str, codes: list[int] = ()) -> None:
        """Write text, wrapping words at the edge of the terminal."""
        on, off = (f"\033[{';'.join(map(str, codes))}m", "\033[0m") if codes and self.colour else ("", "")
        for number, line in enumerate(text.split("\n")):
            if number:
                sys.stdout.write("\n")
                self.column = 0
            for word in re.findall(r"\s*\S+|\s+", line):  # each word with the space before it
                if self.column and self.column + len(word.rstrip()) > self.width:
                    sys.stdout.write("\n")
                    self.column = 0
                    word = word.lstrip()
                if word:
                    sys.stdout.write(on + word + off)
                    self.column += len(word)
                    self.fresh = self.fresh or not word.isspace()
        sys.stdout.flush()

    def new_line(self) -> None:
        if self.column:
            self.write("\n")

    def flush(self) -> None:
        if self.line:
            link = self.container if self.container.localName == "a" else None
            href = link.getAttribute("href") if link else "#"
            if href == "#" or "://" in href:  # not the release's own pages, which a terminal doesn't have
                self.write(self.line, STYLE_CODES[self.current_style] + ([UNDERLINE] if link else []))
        super().flush()

    def open_tag(self, tag: str, classes: str = ""):
        self.flush()
        if "vorple-image" not in classes:  # pictures don't show here
            if tag in BLOCKS:
                self.new_line()
                if tag == "li":
                    self.write("  • ")
            elif tag == "td" and self.column:
                self.write("   ")
        return super().open_tag(tag, classes)

    def close_tag(self) -> None:
        closing = self.container
        super().close_tag()
        if closing is not self.window and closing.localName in BLOCKS and "vorple-image" not in closing.className:
            self.new_line()

    def clear(self, classes: str) -> None:
        super().clear(classes)
        self.new_line()
        self.write("\n")

    def open_command_link(self, command: str):
        link = super().open_command_link(command)
        self.numbered.append(link)
        self.write(f"[{len(self.numbered)}] ", [DIM])
        return link

    # -- The player ------------------------------------------------------------------------------------------------

    def ask(self, prompt: str) -> str:
        self.new_line()
        try:
            answer = input(f"\033[2m{prompt}\033[0m" if self.colour else prompt).strip()
        except EOFError:
            raise Quit from None
        self.column = 0
        self.fresh = False
        if answer.lower() in ("q", "quit"):
            raise Quit
        return answer

    def choices(self) -> dict[int, object]:
        """The numbers the player can answer with, and their links: the ones put on the page since the last
        command, or if there are none, the page's links, listed again; then the menu's, listed after them."""
        def showing(link):
            return link.inside(self.window) and not link.hidden()

        choices = {number: link for number, link in enumerate(self.numbered, 1) if showing(link)}
        self.numbered = []
        links = [] if choices else [link for link in self.every("vorple-commandlink") if showing(link)]
        listed = dict(enumerate(links + self.menu_bar.childNodes, max(choices, default=0) + 1))
        if listed:
            self.new_line()
            self.write("   ".join(f"[{number}] {link.textContent}" for number, link in listed.items()), [DIM])
        return choices | listed

    def command(self, answer: str, choices: dict) -> str:
        if answer.isdigit() and int(answer) in choices:
            return choices[int(answer)].getAttribute("data-command")
        return answer.lower()

    async def wait_for_key(self) -> None:
        self.flush()
        if self.auto or not self.fresh:  # nothing new to read: no need to stop
            return
        answer = self.ask("↵ ")
        if answer:
            # A choice made while the game waits for a key goes on, and the game gets the choice when it next asks,
            # as clicking a link does on the web page
            self.commands.append(self.command(answer, dict(enumerate(self.numbered, 1))))

    async def read_command(self) -> str:
        self.flush()
        if self.commands:
            self.numbered = []
            return self.commands.pop(0)
        choices = self.choices()
        if self.auto:
            options = [n for n, link in choices.items() if link.getAttribute("data-command") not in MENUS]
            if not options:
                raise Quit
            number = self.auto.choice(options)
            self.new_line()
            self.write(f"> {number}\n", [DIM])
            self.fresh = False
            return choices[number].getAttribute("data-command")
        while True:
            answer = self.ask("> ")
            if answer:
                return self.command(answer, choices)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m scents", description="Scents & Semiosis, in a terminal.")
    parser.add_argument("--seed", type=int, help="play the same game every time")
    parser.add_argument("--auto", action="store_true", help="watch a game play itself")
    parser.add_argument("--plain", action="store_true", help="no colours or underlining")
    args = parser.parse_args(argv)
    terminal = Terminal(
        colour=not args.plain and sys.stdout.isatty(),
        auto=random.Random(args.seed) if args.auto else None,
    )
    try:
        asyncio.run(Story(terminal, seed=args.seed).play())
    except (Quit, KeyboardInterrupt):
        terminal.new_line()


if __name__ == "__main__":
    main()
