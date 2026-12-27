#!/usr/bin/env python3
"""Standalone latency, source-size and adapter-equivalence runner for CR-011.

Compiles a standalone C++17 bot (or one of the frozen controls) and a matching
``cr011::ControlAdapter`` protocol driver, feeds identical deterministic
protocol sessions to both, verifies byte-for-byte stdin/stdout equivalence,
checks basic protocol grammar, enforces the <100,000-byte source limit, and
measures turn-0 and per-turn wall-clock latency.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]

CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic", "-Werror"]
SOURCE_SIZE_LIMIT = 100_000
TURN0_LIMIT_MS = 1000.0
TURN_LIMIT_MS = 50.0
DEFAULT_TURNS_PER_SCENARIO = 32
DEFAULT_BUILD_SUBDIR = Path("build") / "cr011" / "w0" / "contracts" / "latency"

KNOWN_CONTROLS = {
    (ROOT / "products/code_royale/releases/42109365.cpp").resolve(): (
        "cr005",
        "cr011_cr005",
    ),
    (ROOT / "products/code_royale/experiments/cr007/candidate.cpp").resolve(): (
        "cr007",
        "cr011_cr007",
    ),
    (ROOT / "products/code_royale/experiments/cr008/candidate.cpp").resolve(): (
        "cr008",
        "cr011_cr008",
    ),
    (ROOT / "products/code_royale/experiments/cr009/candidate.cpp").resolve(): (
        "cr009",
        "cr011_cr009",
    ),
    (ROOT / "products/code_royale/experiments/cr010/candidate.cpp").resolve(): (
        "cr010",
        "cr011_cr010",
    ),
}
CONTROL_ID_BY_ADAPTER_NAMESPACE = {
    "cr011_cr005": "CR005",
    "cr011_cr007": "CR007",
    "cr011_cr008": "CR008",
    "cr011_cr009": "CR009",
    "cr011_cr010": "CR010",
}

# Fixed deterministic synthetic geometry (24 sites on the 1920 x 1000 world).
SITE_DEFS = [
    (350, 200, 70),
    (200, 400, 70),
    (520, 260, 65),
    (420, 560, 75),
    (760, 260, 70),
    (720, 560, 70),
    (980, 480, 75),
    (1180, 380, 70),
    (1320, 640, 70),
    (1260, 300, 65),
    (1520, 520, 75),
    (1580, 760, 70),
    (1760, 940, 60),
    (1680, 280, 65),
    (1500, 180, 70),
    (1200, 160, 65),
    (900, 180, 70),
    (640, 820, 70),
    (380, 800, 75),
    (920, 860, 60),
    (1260, 880, 70),
    (1500, 900, 65),
    (1080, 680, 65),
    (180, 700, 65),
]

ACTION_RE = re.compile(
    r"^(?:WAIT|MOVE -?\d+ -?\d+|"
    r"BUILD -?\d+ (?:MINE|TOWER|BARRACKS-KNIGHT|BARRACKS-ARCHER|BARRACKS-GIANT))$"
)
TRAIN_RE = re.compile(r"^TRAIN(?: -?\d+)*$")


@dataclass
class Scenario:
    name: str
    geometry: bytes
    turns: list[bytes]
    site_ids: tuple[int, ...]


def _base_sites() -> list[dict[str, Any]]:
    sites = []
    for i, (x, y, r) in enumerate(SITE_DEFS):
        sites.append(
            {
                "id": i,
                "x": x,
                "y": y,
                "r": r,
                "gold": 120 + (i * 17) % 140,
                "cap": 2 + i % 3,
                "kind": -1,
                "side": -1,
                "value": -1,
                "sub": -1,
            }
        )
    return sites


def _set_structure(
    sites: list[dict[str, Any]],
    site_id: int,
    *,
    side: int,
    kind: int,
    value: int = 0,
    sub: int = -1,
    gold: int = 0,
    cap: int = 3,
) -> None:
    s = sites[site_id]
    s["side"] = side
    s["kind"] = kind
    s["value"] = value
    s["sub"] = sub
    s["gold"] = gold
    s["cap"] = cap


def _own_queen(profile: str, t: int) -> tuple[int, int]:
    if profile == "late":
        x = 310 + (t % 5) * 8
        y = 320 + (t % 4) * 10
        return x, y
    if t < 2:
        return 200 + 60 * t, 200
    if t < 8:
        return 315, 200
    if t < 16:
        return 200, 470
    if profile == "raid":
        return 520, 260
    return 520, 280


def _compute_touched(sites: list[dict[str, Any]], qx: int, qy: int) -> int:
    touched = -1
    for s in sites:
        dx = s["x"] - qx
        dy = s["y"] - qy
        limit = s["r"] + 35
        if dx * dx + dy * dy < limit * limit:
            if touched != -1:
                return -1
            touched = s["id"]
    return touched


def _clamp(v: float, lo: int, hi: int) -> int:
    return int(max(lo, min(hi, round(v))))


def _turn_state(profile: str, t: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int, int]:
    sites = _base_sites()
    qx, qy = _own_queen(profile, t)
    own_units: list[dict[str, Any]] = []
    enemy_units: list[dict[str, Any]] = []

    # Own structures.
    if t >= 1:
        _set_structure(sites, 0, side=0, kind=0, value=1, gold=140)
    if profile == "economy":
        if t >= 4:
            _set_structure(sites, 1, side=0, kind=1, value=200 + min(300, t * 12))
        if t >= 6:
            timer = 0 if t % 5 == 0 else 1 + (t % 5)
            _set_structure(sites, 2, side=0, kind=2, value=timer, sub=0)
        if t >= 10:
            _set_structure(sites, 3, side=0, kind=0, value=2, gold=150)
        if t >= 18:
            _set_structure(sites, 5, side=0, kind=2, value=(t + 2) % 5, sub=0)
    elif profile == "raid":
        if t >= 3:
            _set_structure(sites, 1, side=0, kind=1, value=240 + min(260, t * 15))
        if t >= 5:
            timer = 0 if t % 5 == 0 else 1 + (t % 5)
            _set_structure(sites, 2, side=0, kind=2, value=timer, sub=0)
        if t >= 9:
            _set_structure(sites, 4, side=0, kind=1, value=260 + min(200, t * 8))
        if t >= 12:
            _set_structure(sites, 3, side=0, kind=0, value=2, gold=160)
        if t >= 20:
            _set_structure(sites, 5, side=0, kind=2, value=t % 5, sub=0)
    else:  # late
        _set_structure(sites, 0, side=0, kind=0, value=3, gold=180)
        _set_structure(sites, 1, side=0, kind=1, value=620 - (t % 7) * 10)
        _set_structure(sites, 2, side=0, kind=2, value=0 if t % 5 == 0 else 1 + t % 4, sub=0)
        _set_structure(sites, 3, side=0, kind=0, value=3, gold=170)
        _set_structure(sites, 4, side=0, kind=1, value=580 - (t % 5) * 12)
        _set_structure(sites, 5, side=0, kind=2, value=0 if (t + 2) % 5 == 0 else 1 + (t + 2) % 4, sub=0)
        _set_structure(sites, 7, side=0, kind=1, value=500 - (t % 6) * 8)

    # Enemy structures (public tower HP / barracks timers; mines hidden by fog).
    if profile == "economy":
        if t >= 3:
            _set_structure(sites, 11, side=1, kind=0, value=2)
        if t >= 6:
            _set_structure(sites, 10, side=1, kind=1, value=300)
        if t >= 8:
            _set_structure(sites, 13, side=1, kind=2, value=t % 5, sub=0)
    elif profile == "raid":
        if t >= 2:
            _set_structure(sites, 13, side=1, kind=2, value=t % 5, sub=0)
        if t >= 3:
            _set_structure(sites, 11, side=1, kind=0, value=2)
        if t >= 5:
            _set_structure(sites, 10, side=1, kind=1, value=320)
        if t >= 18:
            _set_structure(sites, 20, side=1, kind=1, value=280)
    else:
        _set_structure(sites, 10, side=1, kind=1, value=700 - (t % 8) * 10)
        _set_structure(sites, 11, side=1, kind=0, value=3)
        _set_structure(sites, 12, side=1, kind=0, value=2)
        _set_structure(sites, 13, side=1, kind=2, value=0 if t % 5 == 0 else 1 + t % 4, sub=0)
        _set_structure(sites, 14, side=1, kind=1, value=640 - (t % 6) * 9)
        _set_structure(sites, 15, side=1, kind=1, value=560)

    # Own creep units.
    if profile == "economy":
        if t >= 12:
            count = min(4, 1 + (t - 12) // 4)
            for i in range(count):
                own_units.append(
                    {
                        "x": _clamp(760 + i * 55 + t * 6, 30, 1890),
                        "y": _clamp(500 + (i % 2) * 80, 30, 970),
                        "side": 0,
                        "type": 0,
                        "hp": max(5, 25 - (t // 5)),
                    }
                )
    elif profile == "raid":
        if t >= 9:
            count = min(4, 1 + (t - 9) // 4)
            for i in range(count):
                own_units.append(
                    {
                        "x": _clamp(700 + i * 70 + t * 8, 30, 1890),
                        "y": _clamp(520 + (i % 2) * 60, 30, 970),
                        "side": 0,
                        "type": 0,
                        "hp": max(4, 25 - (t // 4)),
                    }
                )
    else:
        for i in range(8):
            own_units.append(
                {
                    "x": _clamp(720 + i * 65 + (t % 4) * 10, 30, 1890),
                    "y": _clamp(420 + (i % 3) * 90, 30, 970),
                    "side": 0,
                    "type": 0,
                    "hp": max(3, 25 - (i % 4) * 4),
                }
            )
        own_units.append(
            {
                "x": 760,
                "y": 700,
                "side": 0,
                "type": 2,
                "hp": 160,
            }
        )

    # Enemy creep units.
    if profile == "economy":
        if t >= 24:
            enemy_units.append(
                {
                    "x": _clamp(1240 - (t - 24) * 10, 30, 1890),
                    "y": 620,
                    "side": 1,
                    "type": 0,
                    "hp": 24,
                }
            )
    elif profile == "raid":
        for i in range(6):
            spawn = 4 + i * 2
            if t < spawn:
                continue
            age = t - spawn
            dist = max(62.0, 760.0 - age * 100.0)
            ang = 2.0 * math.pi * i / 6.0 + 0.11 * t
            enemy_units.append(
                {
                    "x": _clamp(qx + dist * math.cos(ang), 30, 1890),
                    "y": _clamp(qy + dist * math.sin(ang), 30, 970),
                    "side": 1,
                    "type": 0,
                    "hp": max(4, 25 - age),
                }
            )
            if i == 0 and t >= 10:
                enemy_units.append(
                    {
                        "x": _clamp(qx + 250, 30, 1890),
                        "y": _clamp(qy + 40, 30, 970),
                        "side": 1,
                        "type": 0,
                        "hp": 20,
                    }
                )
    else:
        for i in range(8):
            ang = 2.0 * math.pi * i / 8.0 + 0.08 * t
            dist = 120.0 + (i % 4) * 110.0
            enemy_units.append(
                {
                    "x": _clamp(qx + dist * math.cos(ang), 30, 1890),
                    "y": _clamp(qy + dist * math.sin(ang), 30, 970),
                    "side": 1,
                    "type": 0,
                    "hp": max(4, 25 - (i % 5) * 3),
                }
            )
        enemy_units.extend(
            [
                {"x": 1380, "y": 720, "side": 1, "type": 2, "hp": 170},
                {"x": 1320, "y": 560, "side": 1, "type": 1, "hp": 40},
            ]
        )

    units: list[dict[str, Any]] = []
    units.extend(own_units)
    own_hp = {
        "economy": 50,
        "raid": 44 - min(14, t // 4),
        "late": 32,
    }[profile]
    enemy_hp = {
        "economy": 50,
        "raid": 58,
        "late": 66,
    }[profile]
    eqx, eqy = (1720, 800) if profile != "late" else (1600, 700)
    units.append({"x": qx, "y": qy, "side": 0, "type": -1, "hp": max(1, own_hp)})
    units.extend(enemy_units)
    units.append({"x": eqx, "y": eqy, "side": 1, "type": -1, "hp": enemy_hp})

    # Apply the protocol's 300-unit fog-of-war mask from the own-queen view.
    for s in sites:
        if s["side"] == 0:
            continue
        dx = s["x"] - qx
        dy = s["y"] - qy
        if dx * dx + dy * dy >= 90000:
            s["gold"] = -1
            s["cap"] = -1
            if s["kind"] == 0:
                s["value"] = -1

    gold = {
        "economy": 100 + 17 * t,
        "raid": 100 + 9 * t + (35 if t % 3 == 0 else 0),
        "late": 120 + (t * 37) % 460,
    }[profile]
    touched = _compute_touched(sites, qx, qy)
    return sites, units, int(gold), int(touched)


def _encode_turn(sites, units, gold: int, touched: int) -> bytes:
    out: list[str] = [f"{gold} {touched}\n"]
    for s in sites:
        out.append(
            f"{s['id']} {s['gold']} {s['cap']} {s['kind']} {s['side']} "
            f"{s['value']} {s['sub']}\n"
        )
    out.append(f"{len(units)}\n")
    for u in units:
        out.append(
            f"{u['x']} {u['y']} {u['side']} {u['type']} {u['hp']}\n"
        )
    return "".join(out).encode("utf-8")


def build_scenario(name: str, turns_per_scenario: int) -> Scenario:
    geometry = f"{len(SITE_DEFS)}\n" + "".join(
        f"{i} {x} {y} {r}\n" for i, (x, y, r) in enumerate(SITE_DEFS)
    )
    turns = [
        _encode_turn(*_turn_state(name, t)) for t in range(turns_per_scenario)
    ]
    return Scenario(
        name=name,
        geometry=geometry.encode("utf-8"),
        turns=turns,
        site_ids=tuple(range(len(SITE_DEFS))),
    )


def build_scenarios(turns_per_scenario: int = DEFAULT_TURNS_PER_SCENARIO) -> list[Scenario]:
    if turns_per_scenario < 2:
        raise ValueError("turns_per_scenario must be >= 2")
    return [
        build_scenario(name, turns_per_scenario)
        for name in ("economy", "raid", "late")
    ]


class _InteractiveProcess:
    def __init__(self, command: list[str]) -> None:
        self.proc = subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self.buf = bytearray()

    def write(self, data: bytes) -> None:
        assert self.proc.stdin is not None
        fd = self.proc.stdin.fileno()
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise RuntimeError("short write to bot stdin")
            view = view[written:]

    def _fill(self, deadline: float) -> None:
        assert self.proc.stdout is not None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("timed out waiting for bot output")
        ready, _, _ = select.select([self.proc.stdout.fileno()], [], [], remaining)
        if not ready:
            raise TimeoutError("timed out waiting for bot output")
        chunk = os.read(self.proc.stdout.fileno(), 65536)
        if not chunk:
            raise EOFError("bot closed stdout early")
        self.buf.extend(chunk)

    def readline(self, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        while True:
            idx = self.buf.find(b"\n")
            if idx != -1:
                line = bytes(self.buf[: idx + 1])
                del self.buf[: idx + 1]
                return line
            self._fill(deadline)

    def close_and_wait(self, timeout: float = 5.0) -> tuple[int, bytes, bytes]:
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        deadline = time.monotonic() + timeout
        trailing = bytes(self.buf)
        self.buf.clear()
        if self.proc.stdout is not None:
            fd = self.proc.stdout.fileno()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    try:
                        self.proc.kill()
                    except OSError:
                        pass
                    try:
                        self.proc.wait(timeout=timeout)
                    except Exception:
                        pass
                    raise TimeoutError("timed out draining bot stdout at exit")
                ready, _, _ = select.select([fd], [], [], remaining)
                if not ready:
                    try:
                        self.proc.kill()
                    except OSError:
                        pass
                    try:
                        self.proc.wait(timeout=timeout)
                    except Exception:
                        pass
                    raise TimeoutError("timed out draining bot stdout at exit")
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                trailing += chunk
        try:
            self.proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=timeout)
            raise
        stderr = b""
        if self.proc.stderr is not None:
            stderr = self.proc.stderr.read()
            self.proc.stderr.close()
        if self.proc.stdout is not None:
            self.proc.stdout.close()
        return self.proc.returncode, stderr, trailing

    def abort(self) -> None:
        try:
            self.proc.kill()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=2.0)
        except Exception:
            pass
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


def _measure_binary(
    binary: Path,
    scenarios: list[Scenario],
    *,
    timeout: float = 5.0,
) -> tuple[dict[str, Any], list[list[bytes]]]:
    turn0_ms_by_scenario: dict[str, float] = {}
    later_ms: list[float] = []
    all_outputs: list[list[bytes]] = []
    for scenario in scenarios:
        proc = _InteractiveProcess([str(binary)])
        outputs: list[bytes] = []
        try:
            start = time.monotonic()
            proc.write(scenario.geometry + scenario.turns[0])
            first = proc.readline(timeout) + proc.readline(timeout)
            turn0_ms = (time.monotonic() - start) * 1000.0
            turn0_ms_by_scenario[scenario.name] = round(turn0_ms, 4)
            outputs.append(first)
            for block in scenario.turns[1:]:
                start = time.monotonic()
                proc.write(block)
                raw = proc.readline(timeout) + proc.readline(timeout)
                later_ms.append((time.monotonic() - start) * 1000.0)
                outputs.append(raw)
            returncode, stderr, trailing = proc.close_and_wait(timeout=5.0)
            if returncode != 0:
                raise RuntimeError(
                    f"binary {binary} exited {returncode} in scenario "
                    f"{scenario.name}: {stderr.decode('utf-8', 'replace').strip()}"
                )
            if stderr:
                raise RuntimeError(
                    f"binary {binary} wrote stderr in scenario {scenario.name}: "
                    f"{stderr.decode('utf-8', 'replace').strip()}"
                )
            if trailing:
                raise RuntimeError(
                    f"binary {binary} emitted trailing stdout bytes in scenario "
                    f"{scenario.name}: {trailing!r}"
                )
        except Exception:
            proc.abort()
            raise
        all_outputs.append(outputs)
    later_ms.sort()

    def percentile(values: list[float], p: float) -> float:
        if not values:
            return 0.0
        index = min(len(values) - 1, max(0, math.ceil(len(values) * p / 100.0) - 1))
        return round(values[index], 4)

    metrics = {
        "turn0_ms": round(max(turn0_ms_by_scenario.values()), 4),
        "turn0_ms_by_scenario": turn0_ms_by_scenario,
        "per_turn": {
            "n": len(later_ms),
            "min": round(later_ms[0], 4) if later_ms else 0.0,
            "p50": percentile(later_ms, 50),
            "p95": percentile(later_ms, 95),
            "p99": percentile(later_ms, 99),
            "max": round(later_ms[-1], 4) if later_ms else 0.0,
            "mean": round(sum(later_ms) / len(later_ms), 4) if later_ms else 0.0,
        },
    }
    return metrics, all_outputs


def _adapter_driver_source(control_id: str) -> str:
    return f"""// Generated CR-011 adapter protocol driver (untracked build artifact).
#include "public_view.hpp"
#include "controls.hpp"

#include <algorithm>
#include <iostream>
#include <map>

int main() {{
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int n = 0;
    if (!(std::cin >> n)) return 0;
    if (n < 0) return 1;
    struct Geometry {{ double x; double y; int r; }};
    std::map<int, Geometry> geometry;
    for (int i = 0; i < n; ++i) {{
        int id = 0;
        double x = 0.0, y = 0.0;
        int r = 0;
        if (!(std::cin >> id >> x >> y >> r)) return 1;
        geometry[id] = Geometry{{x, y, r}};
    }}
    auto bot = cr011::make_control(cr011::ControlId::{control_id});
    int turn = 0;
    while (true) {{
        int gold = 0, touched = -1;
        if (!(std::cin >> gold >> touched)) break;
        ++turn;
        cr011::PublicView view;
        view.turn = turn;
        view.remaining = std::max(0, 250 - turn + 1);
        view.gold = gold;
        view.touched = touched;
        view.sites.reserve(static_cast<std::size_t>(n));
        for (int i = 0; i < n; ++i) {{
            int id = 0, g = 0, cap = 0, kind = 0, side = 0, value = 0, sub = 0;
            if (!(std::cin >> id >> g >> cap >> kind >> side >> value >> sub))
                return 1;
            auto it = geometry.find(id);
            if (it == geometry.end()) return 1;
            cr011::PublicSite s;
            s.id = id;
            s.x = it->second.x;
            s.y = it->second.y;
            s.r = it->second.r;
            s.gold = g;
            s.cap = cap;
            s.kind = kind;
            s.side = side;
            s.value = value;
            s.sub = sub;
            view.sites.push_back(s);
        }}
        int m = 0;
        if (!(std::cin >> m) || m < 0) return 1;
        view.units.reserve(static_cast<std::size_t>(m));
        for (int i = 0; i < m; ++i) {{
            double x = 0.0, y = 0.0;
            int side = 0, type = 0, hp = 0;
            if (!(std::cin >> x >> y >> side >> type >> hp)) return 1;
            cr011::PublicUnit u;
            u.x = x;
            u.y = y;
            u.side = side;
            u.type = type;
            u.hp = hp;
            view.units.push_back(u);
        }}
        cr011::enforce_public_visibility(view);
        auto decision = bot->play(view);
        std::cout << cr011::format_decision(decision) << std::flush;
    }}
    return 0;
}}
"""


def _check_protocol_output(
    outputs: list[list[bytes]],
    scenarios: list[Scenario],
    label: str,
) -> int:
    checked = 0
    if len(outputs) != len(scenarios):
        raise RuntimeError(f"{label}: scenario output count mismatch")
    for scenario, scenario_outputs in zip(scenarios, outputs):
        if len(scenario_outputs) != len(scenario.turns):
            raise RuntimeError(f"{label}: turn output count mismatch in {scenario.name}")
        valid_ids = set(scenario.site_ids)
        for index, raw in enumerate(scenario_outputs):
            lines = raw.split(b"\n")
            if lines and lines[-1] == b"":
                lines = lines[:-1]
            if len(lines) != 2:
                raise RuntimeError(
                    f"{label}: {scenario.name} turn {index} emitted {len(lines)} lines"
                )
            try:
                action = lines[0].decode("ascii")
                train = lines[1].decode("ascii")
            except UnicodeDecodeError as exc:
                raise RuntimeError(
                    f"{label}: non-ASCII protocol output in {scenario.name}"
                ) from exc
            if not ACTION_RE.fullmatch(action):
                raise RuntimeError(f"{label}: illegal action line {action!r}")
            if not TRAIN_RE.fullmatch(train):
                raise RuntimeError(f"{label}: illegal train line {train!r}")
            if action.startswith("BUILD "):
                site_id = int(action.split()[1])
                if site_id not in valid_ids:
                    raise RuntimeError(f"{label}: invalid BUILD site id {site_id}")
            for token in train.split()[1:]:
                if int(token) not in valid_ids:
                    raise RuntimeError(f"{label}: invalid TRAIN site id {token}")
            checked += 1
    return checked


def _compile(command: list[str], label: str) -> None:
    proc = subprocess.run(
        command,
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"compile failed for {label}: {proc.stderr.strip() or proc.stdout.strip()}"
        )


def run_latency(
    source: Path,
    *,
    label: str | None = None,
    adapter_namespace: str | None = None,
    turns_per_scenario: int = DEFAULT_TURNS_PER_SCENARIO,
    build_dir: Path | None = None,
) -> dict[str, Any]:
    source = Path(source).resolve()
    if not source.is_file():
        raise ValueError(f"source not found: {source}")
    source_size = source.stat().st_size
    if adapter_namespace is None and label is None:
        mapped = KNOWN_CONTROLS.get(source)
        if mapped is None:
            raise ValueError(
                "unknown source; pass --label and --adapter-namespace for custom sources"
            )
        label, adapter_namespace = mapped
    elif adapter_namespace is None:
        mapped = KNOWN_CONTROLS.get(source)
        if mapped is None:
            raise ValueError("pass --adapter-namespace for a custom source")
        adapter_namespace = mapped[1]
    if label is None:
        label = KNOWN_CONTROLS.get(source, (source.stem, ""))[0]
    control_id = CONTROL_ID_BY_ADAPTER_NAMESPACE.get(adapter_namespace)
    if control_id is None:
        raise ValueError(f"unknown adapter namespace: {adapter_namespace}")
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
    build_dir = (
        ROOT / DEFAULT_BUILD_SUBDIR if build_dir is None else Path(build_dir)
    )
    build_dir.mkdir(parents=True, exist_ok=True)

    standalone_binary = build_dir / f"standalone_{safe_label}"
    adapter_binary = build_dir / f"adapter_{safe_label}"
    driver_source = build_dir / f"adapter_{safe_label}.cpp"
    driver_source.write_text(
        _adapter_driver_source(control_id), encoding="utf-8"
    )

    _compile([*CXX, str(source), "-o", str(standalone_binary)], label)
    _compile(
        [
            *CXX,
            "-I",
            str(HERE),
            str(driver_source),
            str(HERE / "controls.cpp"),
            "-o",
            str(adapter_binary),
        ],
        f"{label} adapter",
    )

    scenarios = build_scenarios(turns_per_scenario)
    standalone_metrics, standalone_outputs = _measure_binary(
        standalone_binary, scenarios
    )
    adapter_metrics, adapter_outputs = _measure_binary(adapter_binary, scenarios)
    if standalone_outputs != adapter_outputs:
        for s_idx, (so, ao) in enumerate(zip(standalone_outputs, adapter_outputs)):
            for t_idx, (s_turn, a_turn) in enumerate(zip(so, ao)):
                if s_turn != a_turn:
                    raise RuntimeError(
                        "standalone/adapter mismatch in "
                        f"{scenarios[s_idx].name} turn {t_idx}: "
                        f"standalone={s_turn!r} adapter={a_turn!r}"
                    )
        raise RuntimeError("standalone/adapter output mismatch")
    grammar_checks = _check_protocol_output(standalone_outputs, scenarios, safe_label)
    total_turns = sum(len(s.turns) for s in scenarios)
    size_ok = source_size < SOURCE_SIZE_LIMIT
    turn0_ok = standalone_metrics["turn0_ms"] < TURN0_LIMIT_MS
    turn_ok = standalone_metrics["per_turn"]["max"] < TURN_LIMIT_MS
    result = {
        "label": label,
        "source": str(source.relative_to(ROOT).as_posix())
        if source.is_relative_to(ROOT)
        else source.name,
        "source_bytes": source_size,
        "source_size_limit": SOURCE_SIZE_LIMIT,
        "source_size_ok": bool(size_ok),
        "adapter_namespace": adapter_namespace,
        "scenarios": [s.name for s in scenarios],
        "turns_per_scenario": turns_per_scenario,
        "total_turns": total_turns,
        "equivalence": True,
        "grammar_checks": grammar_checks,
        "turn0_ms": standalone_metrics["turn0_ms"],
        "turn0_ms_by_scenario": standalone_metrics["turn0_ms_by_scenario"],
        "per_turn": standalone_metrics["per_turn"],
        "adapter_per_turn": adapter_metrics["per_turn"],
        "limits": {
            "turn0_ms_limit": TURN0_LIMIT_MS,
            "turn_ms_limit": TURN_LIMIT_MS,
            "turn0_ok": bool(turn0_ok),
            "turn_ok": bool(turn_ok),
            "all_ok": bool(size_ok and turn0_ok and turn_ok),
        },
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--label", default=None)
    parser.add_argument("--adapter-namespace", default=None)
    parser.add_argument(
        "--turns-per-scenario",
        type=int,
        default=DEFAULT_TURNS_PER_SCENARIO,
    )
    parser.add_argument("--build-dir", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)
    result = run_latency(
        args.source,
        label=args.label,
        adapter_namespace=args.adapter_namespace,
        turns_per_scenario=args.turns_per_scenario,
        build_dir=args.build_dir,
    )
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload, encoding="utf-8")
    print(payload, end="")
    if not result["limits"]["all_ok"] or not result["equivalence"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
