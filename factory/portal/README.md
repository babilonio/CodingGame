# Bot Factory portal

Run from the root of a trusted clone with a local `master` branch, Git, Python 3.12+, GNU Make and g++.

```sh
python3 factory/portal/server.py
```

Open [the local portal](http://127.0.0.1:3000/). Use the product selector to switch games. Direct links accept the product directory name in `?product=`, followed by `#overview`, `#tickets`, `#history`, `#arena` or `#story`. The built-in server has no authentication. Keep the loopback binding on a personal computer.

## Explore the Git snapshot

Start with `python3 factory/portal/server.py --cached` to use the portal without credentials or network access. Each product’s `history/` directory holds its published ticket events, portal checks, report summaries and a dated arena snapshot with opponent names removed. The [Code Royale archive](../../products/code_royale/history/) and [Troll Farm archive](../../products/troll_farm/history/) also contain earlier match summaries.

The portal loads the archived checks and summaries from `history/portal.json`. Local records take precedence for the same ID. The Arena tab labels the archived snapshot as cached until a local snapshot is available. The [queue](../README.md#phase-31--ticket-queue) restores published events on its first start. Work after that stays local until a new snapshot is published.

## What changes live

- **Run checks** resolves the current local `master` commit, extracts it to a temporary directory, builds the selected bot and runs port, strategy, test and mutation checks. The five stages never submit code. Run details record the commit. The overview only shows a result for the current revision. History retains earlier revisions.
- **Tickets** shows the selected game’s queue. Choose a ticket to see its evidence, replay links, acceptance criteria and execution history. **Run checks** here links a run to that ticket. Open its result to inspect each stage and the exact commit. Checks launched on Overview or Run History stay independent. **Start work** records ownership only. Notes and changes persist across restarts. See [the queue guide](../README.md#phase-31--ticket-queue) for storage, recovery and command-line access.
- **Run history** reads the selected product's reports in `runs/<product>/` plus portal runs under `runs/portal/<product>/`. Existing reports can be copied into an `archive/` subdirectory of the latter. The server exposes selected fields and omits raw logs and holdout inputs.
- **Arena** optionally reads CodinGame progress and current battles using `~/.config/codingame/token` with read access. When the page is visible, the feed refreshes about every 75 seconds. It checks the submission ID on every page, skips entries without the account marker and labels old snapshots as cached.
- **Project story** and the evidence panels describe past milestones. Add a `portal.json` beside each product's adapter to describe the game, its contracts and the links to its evidence. Restart the server after changing product metadata or the server code. Pull changes into the trusted checkout to update the local branch.

## Publish paired results

Place the sanitized public result in `products/<product>/experiments/<ID>.paired.json`. Check the summary for private data before publishing. Restart the server to load the results. Overview shows the first open ticket’s paired verdict and required gain when available. The Tickets tab links to the matching review when `<ID>.md` exists. Otherwise it links to the paired results. Each score links to a replay with our score first and the final turn alongside it. The paired verdict is separate from ticket status and ranked submission. The full contents of these summary files are served to viewers. Keep raw reports, credentials and private scenarios outside the product tree.

## Private Cloud preview

Use `--preview` only behind an authenticated gateway. It binds the HTTP listener to all interfaces. When the preview runtime lacks network access, use `--preview --cached` with one separate `python3 factory/portal/server.py --collect` process in the network-enabled owner session. The collector reads only after a recent page view. The preview can restart on wake independently. If the reader stopped, start it again to refresh the cached rankings. The check runner works offline.

The private cache, ticket database, report archive and run records are stored in the ignored `runs/` tree. Only run code from a trusted local branch. Do not expose this portal on a public server.

Run portal tests with `python3 -m unittest factory.portal.test_server`.
