"""Simulate a depth-four deadline in a generated offline-only build."""
import json
import os

from evaluate import HERE, old, c, run

BUILD = c.BUILD.parent/HERE.name/"depth4"


def prepare():
    BUILD.mkdir(parents=True,exist_ok=True)
    # Force the exact same return as the clock guard, before expanding a
    # fifth layer. Do not change the natural horizon or the terminal scoring.
    source = old.substitute((HERE/"candidate.cpp").read_text(),
        "if(layer==horizon) break;", "if(layer==horizon || layer==4) break;")
    adapter = old.substitute((HERE/"adapter.hpp").read_text(),
        "crown::completedDepth!=std::min(8,251-view.turn)",
        "crown::completedDepth!=std::min(4,251-view.turn)")
    adapter = adapter.replace('"../cr011/', f'"{c.OLD}/')
    runner = old.substitute((HERE/"bench.cpp").read_text(),
        '"../../cr015/adapter.hpp"', f'"{BUILD}/adapter.hpp"')
    runner = runner.replace('"../cr011/',f'"{c.OLD}/')
    (BUILD/"candidate.cpp").write_text(source)
    (BUILD/"adapter.hpp").write_text(adapter)
    (BUILD/"bench.cpp").write_text(runner)
    return c.digest(BUILD/"candidate.cpp")


def main():
    os.chdir(HERE)
    sha = c.digest(HERE/"candidate.cpp")
    report = dict(sha256=sha,offline_sha256=prepare(),groups={})
    pairs = []
    for group in ("focus","transfer"):
        spec = c.design(group,("gold",))
        control,full = map(list,zip(*run(group,10)))
        # Use the same development seeds as the full search.
        # The generated runner uses the absolute path pinned by the manifest.
        rows, manifest = c.play_bench("depth4",group,spec,10,BUILD/"bench.cpp",(),
                                     BUILD,c.RUNS.parent/HERE.name)
        summary = dict(manifest=manifest,short=c.diagnostics(rows),
                       vs_full=c.comparison(full,rows,spec)["overall"],
                       vs_cr013=c.comparison(control,rows,spec)["overall"])
        report["groups"][group] = summary
        pairs.extend(zip(full,rows,strict=True))
        print(group,summary["vs_full"],summary["vs_cr013"],flush=True)
    report["vs_full"] = old.pooled(pairs)
    if sha!=c.digest(HERE/"candidate.cpp"):
        raise ValueError("candidate changed")
    (HERE/"sensitivity.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report["vs_full"])


if __name__=="__main__":
    main()
