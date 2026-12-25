#!/usr/bin/env bash
# In-game check for the Ad Astra wrench and pipe connection-mode cycling.
#
# Default leg (launcher-built game with this package installed, The End):
#   1. craft all three carried recipes in a real crafting table (wrench,
#      steel_cable x16, desh_fluid_pipe x16), asserting output id/count and
#      ingredient consumption, plus an unmatched stick control;
#   2. place both pipe blocks and read back all six `connected_*` properties
#      with `ctl block` and the mod's `/adastra pipe <pos>` command;
#   3. wrench clicks on `steel_cable` east face cycle none -> normal -> insert
#      -> extract -> none, checking the state string and the status feedback;
#   4. a sneaking wrench click on the east face cycles the OPPOSITE face
#      (`connected_west`), leaving `connected_east` unchanged — the differential
#      proving the hit-point/sneak branch;
#   5. a `desh_fluid_pipe` wrench click cycles `connected_up`;
#   6. a plain stick on a pipe and the wrench on vanilla stone both leave state
#      unchanged (counterfactuals);
#   7. capture a screenshot in the same default e2e leg.
#
# SELFTEST=1 inverts the first wrench cycle expectation (expects `insert` where
# the real port writes `normal`), so the run MUST fail with EXIT:1.
set -euo pipefail

CLONE=${CLONE:-/home/adlf/Desktop/all_the_mods_10_rust_rewrite}
# PORT is the directory containing this tools/ directory (the checkout on a
# hosted runner, the port tree locally); never a hard-coded host path.
PORT=${PORT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
CTL=${CTL:-$CLONE/ports/_shared/bin/horizon-ee172b7/horizon-ctl}
GAME=${GAME:-}
RES=${RES:-${HORIZON_RES:-/home/adlf/Desktop/horizon/.local/horizon-client/26.4.1}}
E2E_TMP=${E2E_TMP:-/tmp/opencode}
SOCK=${SOCK:-$E2E_TMP/ad_astra-e2e.sock}
SHOT_DIR=${SHOT_DIR:-$E2E_TMP/ad-astra-shots}
SELFTEST=${SELFTEST:-0}
WORLD=AdAstraE2E

if [ -n "${LOG:-}" ]; then
    mkdir -p "$(dirname "$LOG")"
    exec > >(tee "$LOG") 2>&1
fi

command -v jq >/dev/null || { echo "missing jq" >&2; exit 1; }
[ -x "$CTL" ] || { echo "missing horizon-ctl: $CTL" >&2; exit 1; }
[ -n "$GAME" ] && [ -x "$GAME" ] || { echo "missing horizon-client: $GAME" >&2; exit 1; }
[ -d "$RES/assets" ] || { echo "missing prepared 26.4.1 resources: $RES" >&2; exit 1; }
mkdir -p "$E2E_TMP" "$(dirname "$SOCK")" "$SHOT_DIR"

SCRATCH=$(mktemp -d "$E2E_TMP/ad-astra-home.XXXXXX")
export HORIZON_HOME=$SCRATCH/game
export HORIZON_LAUNCHER_HOME=$SCRATCH/launcher
export XDG_DATA_HOME=$SCRATCH/data
export XDG_CONFIG_HOME=$SCRATCH/config
export HORIZON_NO_AUDIO=1
mkdir -p "$XDG_CONFIG_HOME"
rm -f "$SOCK"
cd "$SCRATCH"

ctl() { "$CTL" --socket "$SOCK" "$@"; }
say() { echo "+ $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
end() { ctl command "execute in minecraft:the_end run $1" >/dev/null; }
state_at() { ctl block "$1" "$2" "$3" | jq -r '.block // "unknown"'; }
messages() { ctl messages 40 | jq -r '.chat | join("\n")'; }

cleanup() {
    local status=$?
    ctl quit >/dev/null 2>&1 || true
    sleep 1
    rm -rf "$SCRATCH" 2>/dev/null || true
    echo "EXIT:$status"
}
trap cleanup EXIT

say "launch $GAME (world $WORLD, offscreen, creative)"
rm -f "$SOCK"
reply=$(ctl launch --game "$GAME" --world "$WORLD" --seed 20261225 --creative --offscreen --wait --game-dir "$SCRATCH/game" --resources "$RES") \
    || { echo "LAUNCH FAILED: $reply" >&2; exit 3; }
echo "  launch: $reply"
ctl wait-ready 180
ctl wait 40
[ "$(ctl state | jq -r '.screen')" = "playing" ] || fail "the game is not playing after launch"

say "The End platform at y=79 and an empty box above it"
end "forceload add -16 -16 40 16"
end "tp @s 0.5 80 2.5"
ctl wait 40
end "fill -16 79 -16 40 79 16 minecraft:stone"
end "fill -16 80 -16 40 90 16 minecraft:air"
end "kill @e[type=minecraft:item]"
end "kill @e[type=minecraft:ender_dragon]"
end "kill @e[type=minecraft:end_crystal]"
end "difficulty peaceful"
end "tp @s 0.5 80 2.5"
ctl command "gamemode survival @s" >/dev/null
ctl command "effect clear @s" >/dev/null
ctl command "clear @s" >/dev/null
ctl wait 10

say "craft all three carried recipes in a real crafting table"
python3 "$PORT/tools/craft_check.py" "$SOCK" "$CTL" 6 80 2 || fail "recipe crafting failed"
ctl command "gamemode creative @s" >/dev/null
ctl command "clear @s" >/dev/null
end "tp @s 0.5 80 2.5"
ctl wait 5

say "place both pipe blocks and read back their six default connection modes"
ctl give ad_astra:wrench 1 >/dev/null
ctl give minecraft:stick 1 >/dev/null
ctl wait 3
end "setblock 0 80 0 ad_astra:steel_cable"
end "setblock 2 80 0 ad_astra:desh_fluid_pipe"
ctl wait 4
for x in 0 2; do
    s=$(state_at "$x" 80 0)
    echo "  block at $x,80,0: $s"
    case "$s" in
        *"connected_down=none"*"connected_up=none"*"connected_north=none"*"connected_south=none"*"connected_west=none"*"connected_east=none"*) ;;
        *) fail "pipe at $x,80,0 did not bind all six connected_* properties: $s" ;;
    esac
done
ctl chat "/adastra pipe 0 80 0" >/dev/null
ctl wait 3
messages | grep -q "AD_ASTRA_PIPE_STATE block=ad_astra:steel_cable 6/6" \
    || fail "/adastra pipe readback did not report all six modes: $(messages | tail -n 5)"

say "wrench cycles the east face through all four connection modes"
ctl select ad_astra:wrench >/dev/null
ctl wait 2
cycle=(normal insert extract none)
if [ "$SELFTEST" = 1 ]; then cycle=(insert insert extract none); fi
for expected in "${cycle[@]}"; do
    ctl interact 0 80 0 east >/dev/null
    ctl wait 3
    s=$(state_at 0 80 0)
    echo "  east click -> $s"
    echo "$s" | grep -q "connected_east=$expected" \
        || fail "expected connected_east=$expected, got $s"
    messages | grep -q "AD_ASTRA_PIPE face=connected_east mode=$expected" \
        || fail "wrench status feedback did not report mode=$expected"
done

say "sneak wrench click cycles the opposite (west) face, not the clicked east face"
ctl interact 0 80 0 east --sneak >/dev/null
ctl wait 3
s=$(state_at 0 80 0)
echo "  sneak east click -> $s"
echo "$s" | grep -q "connected_west=normal" || fail "sneak click did not cycle connected_west: $s"
echo "$s" | grep -q "connected_east=none" || fail "sneak click changed connected_east: $s"
messages | grep -q "AD_ASTRA_PIPE face=connected_west mode=normal" \
    || fail "sneak wrench status did not report connected_west=normal"

say "wrench cycles the up face of a desh fluid pipe"
ctl interact 2 80 0 up >/dev/null
ctl wait 3
s=$(state_at 2 80 0)
echo "  up click -> $s"
echo "$s" | grep -q "connected_up=normal" || fail "desh fluid pipe up face did not cycle: $s"

say "counterfactuals: plain stick on a pipe and wrench on vanilla stone"
ctl select minecraft:stick >/dev/null
before=$(state_at 0 80 0)
ctl interact 0 80 0 east >/dev/null
ctl wait 3
after=$(state_at 0 80 0)
[ "$before" = "$after" ] || fail "a plain stick cycled the pipe: $before -> $after"
end "setblock 4 80 0 minecraft:stone"
ctl select ad_astra:wrench >/dev/null
ctl interact 4 80 0 east >/dev/null
ctl wait 3
[ "$(state_at 4 80 0)" = "minecraft:stone" ] || fail "wrench changed vanilla stone"

say "final /adastra pipe readback"
ctl chat "/adastra pipe 0 80 0" >/dev/null
ctl wait 3
messages | grep -q "AD_ASTRA_PIPE_STATE block=ad_astra:steel_cable 6/6 .*connected_west=normal .*connected_east=none" \
    || fail "final readback did not report the cycled state: $(messages | tail -n 5)"

say "capture the default-leg frame"
ctl screenshot "$SHOT_DIR/ad-astra-pipe.png" >/dev/null
ls -l "$SHOT_DIR/ad-astra-pipe.png"

echo "PASS: ad_astra wrench and pipe connection-mode cycling verified in game"
