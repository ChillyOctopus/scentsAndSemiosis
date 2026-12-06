"""Runtime state for the generator.

Every field here corresponds to a global in the Inform source. The groupings
and the `cleanup()` method mirror `To run cleanup` (sourceCode.txt:6221), which
is called after each perfume is resolved.

The one deliberate exception is `long_clique`, which survives cleanup so that
NPCs can recur across memories in Story mode (sourceCode.txt:598).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GenState:
    # --- Tracery-ish bookkeeping -------------------------------------------
    poplist: list[str] = field(default_factory=list)
    notelist: list[str] = field(default_factory=list)
    depthgauge: int = 0
    a_coming: bool = False
    a_depths: list[int] = field(default_factory=list)

    # --- resonance stores ---------------------------------------------------
    # socdirect holds literal strings; assoc_list holds *names of lists*, so
    # that fresh options can be regenerated on "reconsider" (sourceCode.txt:1664).
    socdirect: list[str] = field(default_factory=list)
    assoc_list: list[str] = field(default_factory=list)
    meaning_store: list[str] = field(default_factory=list)
    expandable_assoc: bool = False
    assoc_holder: str = ""

    # --- themes and scent sourcing -----------------------------------------
    themelist: list[str] = field(default_factory=list)
    scent_themed: bool = False
    stage_toggle: bool = False
    current_scent_stage: str = ""
    # Table of Scent Sourcing: (scent, stage) pairs
    scent_sourcing: list[tuple[str, str]] = field(default_factory=list)
    stage_list: list[str] = field(default_factory=list)
    temp_stink: list[str] = field(default_factory=lambda: ["butts"])

    # --- NPCs ---------------------------------------------------------------
    clique: list[str] = field(default_factory=list)
    long_clique: list[str] = field(default_factory=list)  # survives cleanup
    notalone: bool = False
    onefriend: bool = False
    npc_gender: int = 0  # 0 unset, 1 nonbinary, 2 female, 3 male

    # --- number agreement ---------------------------------------------------
    sing_last: int = 0  # 0 neutral, 1 singular, 2 plural
    sing_flip: bool = False
    plural_reckoned: bool = False

    # --- fragments and deferred clauses -------------------------------------
    fraglist: list[str] = field(default_factory=list)
    delaylist: list[str] = field(default_factory=list)

    # --- assorted one-shot toggles -----------------------------------------
    current_season: str = "none"
    lewdness_on: bool = True
    noadj: bool = False
    had_toggle: bool = False
    was_toggle: bool = False
    wearadjs_said: bool = False
    bff: bool = False
    yousaid: bool = False
    a_to_the: bool = False
    the_allowed: bool = True
    scented_trouble: bool = False
    commacetic: bool = False
    nocomma: bool = False
    godtoggle: int = 0

    # --- per-site memory for [one of] selectors ----------------------------
    # Keyed by id() of the parsed OneOf node, so each source site keeps its own
    # history exactly as Inform does.
    oneof_memory: dict[int, object] = field(default_factory=dict)

    def cleanup(self) -> None:
        """Reset between perfumes. Mirrors `To run cleanup`."""
        self.scent_sourcing.clear()
        self.onefriend = False
        self.stage_toggle = False
        self.themelist.clear()
        self.stage_list.clear()
        self.current_season = "none"
        self.a_to_the = False
        self.scented_trouble = False
        self.had_toggle = False
        self.was_toggle = False
        self.notalone = False
        self.wearadjs_said = False
        self.bff = False
        self.yousaid = False
        self.lewdness_on = True
        self.clique.clear()
        self.assoc_list.clear()
        self.socdirect.clear()
        self.poplist.clear()
        self.notelist.clear()
        self.fraglist.clear()
        self.delaylist.clear()
        self.commacetic = False
        self.depthgauge = 0
        self.a_depths.clear()
        self.the_allowed = True
        self.npc_gender = 0
        # Not in the original's cleanup, but these are per-perfume in effect:
        self.nocomma = False
        self.noadj = False
        self.godtoggle = 0
        self.sing_last = 0
        self.sing_flip = False
        self.plural_reckoned = False
        self.scent_themed = False
        self.temp_stink = ["butts"]
