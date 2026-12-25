#!/usr/bin/env python3
"""Craft all three carried recipes in a real crafting table via horizon-ctl.

For each case: place the declared ingredients, assert the result slot's output
id and count, take the result, assert it reached the inventory and that the
grid is empty (ingredients consumed). Also runs one unmatched stick control
whose result must be empty.
"""
import json
import subprocess
import sys

GRID = list(range(100, 109))

CASES = [
    ("wrench", [("minecraft:iron_ingot", 3), ("minecraft:stick", 2)],
     [("minecraft:iron_ingot", [100, 102]), ("minecraft:stick", [104, 107])],
     "ad_astra:wrench", 1),
    ("steel_cable", [("minecraft:iron_ingot", 6), ("minecraft:copper_ingot", 3)],
     [("minecraft:iron_ingot", [100, 101, 102, 106, 107, 108]),
      ("minecraft:copper_ingot", [103, 104, 105])],
     "ad_astra:steel_cable", 16),
    ("desh_fluid_pipe", [("minecraft:copper_ingot", 6), ("minecraft:glass", 3)],
     [("minecraft:copper_ingot", [100, 101, 102, 106, 107, 108]),
      ("minecraft:glass", [103, 104, 105])],
     "ad_astra:desh_fluid_pipe", 16),
]


def main():
    sock, ctl, x, y, z = sys.argv[1:6]
    selftest = "--selftest" in sys.argv[6:]

    def run(*args):
        out = subprocess.run([ctl, "--socket", sock, *args], text=True, capture_output=True)
        try:
            return json.loads(out.stdout)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"ctl {' '.join(args)}: {out.stdout}{out.stderr}") from exc

    def slots():
        screen = run("screen")
        if "slots" not in screen:
            raise SystemExit(f"no menu is open: {screen}")
        return screen["slots"]

    def find(item):
        for slot in slots():
            if slot.get("item") == item:
                return slot["slot"]
        raise SystemExit(f"missing ingredient {item} in inventory")

    def result():
        stack = [s for s in slots() if s["slot"] == 200]
        return stack[0] if stack and stack[0].get("item") else None

    def setup(items):
        try:
            run("close")
        except SystemExit:
            pass
        run("wait", "5")
        run("setblock", x, y, z, "minecraft:air")
        run("setblock", x, y, z, "minecraft:crafting_table")
        run("wait", "3")
        run("command", f"tp @s {float(x) - 0.5} {y} {float(z) + 0.5}")
        run("command", "clear @s")
        for item, count in items:
            run("give", item, str(count))
        run("wait", "4")
        run("interact", x, y, z)
        run("wait", "5")

    def place(item, targets):
        slot = find(item)
        run("click-slot", str(slot))
        run("wait", "1")
        for target in targets:
            run("click-slot", str(target), "right")
            run("wait", "1")
        run("click-slot", str(slot))
        run("wait", "2")

    failures = []
    for label, items, placements, want_item, want_count in CASES:
        setup(items)
        for item, targets in placements:
            place(item, targets)
        got = result()
        expected_count = want_count + (1 if selftest else 0)
        print(f"{label} -> {json.dumps(got)} (expect {expected_count} {want_item})")
        if not got or got.get("item") != want_item or got.get("count") != expected_count:
            failures.append(f"{label}: expected {expected_count} {want_item}, got {got}")
            continue
        run("click-slot", "200")
        run("wait", "3")
        run("click-slot", "9")
        run("wait", "3")
        made = run("inventory")["counts"].get(want_item, 0)
        if made < want_count:
            failures.append(f"{label}: crafted stack reached inventory as {made}, not {want_count}")
        left = [s for s in slots() if s["slot"] in GRID and s.get("item")]
        if left:
            failures.append(f"{label}: grid still holds {left}")
        print(f"  consumed: grid empty, inventory holds {made} {want_item}")

    # Unmatched control: three sticks in a row craft nothing.
    setup([("minecraft:stick", 3)])
    place("minecraft:stick", [100, 101, 102])
    got = result()
    print(f"stick control -> {json.dumps(got)}")
    if got:
        failures.append(f"stick control produced {got}")

    if failures:
        for msg in failures:
            print("FAIL:", msg, file=sys.stderr)
        return 1
    print("PASS: all 3 carried recipes crafted with exact output/count and consumed ingredients; stick control empty")
    return 0


if __name__ == "__main__":
    sys.exit(main())
