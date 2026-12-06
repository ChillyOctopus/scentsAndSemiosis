# Scents & Semiosis

Sam Kabo Ashwell's game about a private collection of old perfumes, ported from Inform 7 to Python: each bottle brings
back a memory, and you decide what its notes mean to you now.

**Play it at [scents.jistevenson.com](https://scents.jistevenson.com)**, where [Pyodide](https://pyodide.org) runs the
Python in the browser. His original is at [tsawac.itch.io/scents](https://tsawac.itch.io/scents).

## What's here

| File | What it does |
|---|---|
| `scents/story.py` | The rules around the generated text: the cover, the menus, the two modes, the bottles, the meanings, and the ending |
| `scents/engine.py`, `scents/state.py` | The text engine that writes the perfumes and memories, evaluating his templates (`[one of]`, `[pop memories]`...) as Inform does |
| `scents/data/corpus.json` | His word lists, tables, and themes, which the engine draws on |
| `scents/parse_i7.py` | Reads those out of his source into `corpus.json` |
| `scents/screen.py` | Puts the story's text and HTML on the page as his release's interpreter did, element for element |
| `scents/web.py` | The browser's part: keys, clicks, scrolling, and pictures |
| `scents/cli.py`, `scents/page.py` | The game in a terminal, on a small stand-in for the browser's page |
| `web/` | The site: the play page and its stylesheet (`src/`), his art and icons (`release/`), the build, and its checks |

The comments cite his Inform source by line (`sourceCode.txt:132`): it's the `source.txt` that comes with his release.

## Run it

The game in a terminal needs Python 3.11 or later, and nothing else:

```bash
python -m scents             # play
python -m scents --auto      # watch a game play itself (--seed N for the same game each time)
```

The site needs Node 24, and Google Chrome for `smoke.mjs`:

```bash
cd web
npm ci
node build.mjs        # assembles web/dist
node test.mjs         # checks the build
node smoke.mjs        # plays the game to the end in Chrome, at phone and desktop widths
node serve.mjs        # http://localhost:4332
```

Every push to main builds the site, checks it, and deploys it. The site header, between the `site-header` markers in
`web/src`, is written by jistevenson.com's `npm run sync-header`.

## License

The code is under the MIT License ([LICENSE](LICENSE)). The game's words and word lists (`scents/data/corpus.json` and the
text in `scents/story.py`), art, and icons (`web/release/`), and `web/src/scents.css`, which restyles his stylesheet, are
Sam Kabo Ashwell's. `web/release/interpreter/vorple.min.css` is Vorple's stylesheet, Copyright (c) 2011-2017 by Juhana
Leinonen, under the MIT License; it includes Flexbox Grid, Copyright 2013 Kristofer Joseph, under the Apache License 2.0.
