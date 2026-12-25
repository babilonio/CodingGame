# Factory Atlas

A standalone, offline field guide to the CodingGame software factory. Use a current browser with JavaScript enabled. There are no packages, build steps or remote assets.

## Open locally

From the repository root, open the file directly in your default browser.

```sh
python3 -m webbrowser -t "file://$PWD/docs/factory-atlas/index.html"
```

You can also double-click `docs/factory-atlas/index.html`. Keep the sibling scripts and stylesheet together.

## Serve the same files

```sh
python3 -m http.server -d docs/factory-atlas 8080
```

Open [the atlas on localhost](http://127.0.0.1:8080/). Use Ctrl+C to stop the server. Add `--bind 127.0.0.1` for a loopback-only listener.

## Explore

- Tab to a map node and use the arrow keys to explore. Enter or Space selects it. Previous and Next cycle through the inspector.
- In Pipeline, choose a fault and run to the affected guard. Reset clears the faults. Everything runs in browser memory. No job, database or external service is contacted.
- Case studies use the product experiment reports and archived ticket events. CR-004 v4 supersedes the earlier v3 account in the portal story. The published attribution comparison ends at CR-003.
- Roles distinguishes proposed access boundaries from enforced checks. The coverage matrix is bundled from `factory/IMPLEMENTATION_PLAN.md` for offline use. Update `data.js` alongside changes to that matrix. The regression test checks every ID, title and status.
- Build your own offers suggested translations outside the bot projects. Glossary searches terms, descriptions and repository references.

All source references are relative to the repository root. To verify the guide, run the following from that root.

```sh
python3 -m unittest factory/tests/test_factory_atlas.py -v
python3 -m unittest factory/portal/test_server.py -v
python3 -m factory.publish hygiene
```
