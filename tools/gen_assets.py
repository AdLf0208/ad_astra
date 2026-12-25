#!/usr/bin/env python3
"""Regenerate every art/model/data file of this port from scratch.

This port's upstream (Terrarium License) reserves the art; the MIT code is
rewritten in Rust. Zero bytes are taken from the upstream jar: every PNG is
drawn procedurally here and every JSON is authored from the observed jar
inventory. Run `python3 tools/gen_assets.py --check` to verify the bytes.
"""
import argparse
import hashlib
import json
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = "ad_astra"
MODES = ["none", "normal", "insert", "extract"]
FACES = {
    "down": {"x": 90},
    "up": {"x": 270},
    "north": {},
    "east": {"y": 90},
    "south": {"y": 180},
    "west": {"y": 270},
}
PIPES = {
    "steel_cable": {
        "core": (48, 52, 58, 255),
        "arm": (126, 136, 145, 255),
        "insert": (54, 124, 214, 255),
        "extract": (214, 74, 62, 255),
        "tag": "#ad_astra:energy_cables",
        "hardness": 3.0,
    },
    "desh_fluid_pipe": {
        "core": (58, 44, 38, 255),
        "arm": (158, 122, 82, 255),
        "insert": (44, 168, 184, 255),
        "extract": (198, 92, 42, 255),
        "tag": "#ad_astra:fluid_pipes",
        "hardness": 3.0,
    },
}


def png_rgba(pixels, width=16, height=16):
    """Encode an RGBA pixel list as a minimal PNG (stdlib only)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(pixels[y * width + x])
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def fill_texture(colour, border, stripe=None):
    """A deterministic 16x16 pipe texture with a dark border and centre band."""
    pixels = []
    for y in range(16):
        for x in range(16):
            edge = x in (0, 15) or y in (0, 15)
            band = stripe is not None and 6 <= y <= 9
            if edge:
                pixels.append(border)
            elif band:
                pixels.append(stripe)
            else:
                pixels.append(colour)
    return png_rgba(pixels)


def wrench_texture():
    """A deterministic 16x16 diagonal wrench silhouette on a transparent field."""
    clear = (0, 0, 0, 0)
    steel = (176, 184, 192, 255)
    dark = (72, 80, 88, 255)
    pixels = [clear] * 256
    for i in range(3, 13):
        pixels[i * 16 + i] = steel
        pixels[i * 16 + i + 1] = dark
    # Open jaw at the top right, ring at the bottom left.
    for dx, dy in [(-1, -1), (0, -1), (-1, 0), (1, -2), (-2, -1)]:
        x, y = 12 + dx, 3 + dy
        if 0 <= x < 16 and 0 <= y < 16:
            pixels[y * 16 + x] = steel
    for dx, dy in [(-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (1, 1)]:
        x, y = 3 + dx, 12 + dy
        if 0 <= x < 16 and 0 <= y < 16:
            pixels[y * 16 + x] = dark
    return png_rgba(pixels)


def write(path, content):
    full = ROOT / path
    full.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (bytes, bytearray)):
        full.write_bytes(content)
    else:
        full.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def core_model(texture):
    return {
        "parent": "minecraft:block/block",
        "textures": {"particle": texture, "core": texture},
        "elements": [
            {"from": [5, 5, 5], "to": [11, 11, 11],
             "faces": {f: {"texture": "#core"} for f in ("north", "south", "east", "west", "up", "down")}}
        ],
    }


def arm_model(texture, kind):
    # A north-pointing arm; multipart rotations place it on each of the six faces.
    tunnel = 5 if kind == "arm" else 6
    colour = {"arm": None, "insert": (54, 124, 214, 255), "extract": (214, 74, 62, 255)}[kind]
    element = {
        "from": [tunnel, tunnel, 0], "to": [16 - tunnel, 16 - tunnel, 6],
        "faces": {
            "north": {"texture": "#arm"}, "south": {"texture": "#arm"},
            "east": {"texture": "#arm"}, "west": {"texture": "#arm"},
            "up": {"texture": "#arm"}, "down": {"texture": "#arm"},
        },
    }
    # Mark the mode arm visually with a distinct generated texture; the colour
    # tuple is kept in the generator so the model stays a plain JSON reference.
    _ = colour
    return {
        "parent": "minecraft:block/block",
        "textures": {"particle": texture, "arm": texture},
        "elements": [element],
    }


def mutate_blockstates(name):
    parts = [{"apply": {"model": f"{MOD}:block/{name}_core"}}]
    for face, rotation in FACES.items():
        for mode in ("normal", "insert", "extract"):
            model = f"{MOD}:block/{name}_{'arm' if mode == 'normal' else mode}"
            apply = {"model": model, **rotation}
            parts.append({"apply": apply, "when": {f"connected_{face}": mode}})
    return {"multipart": parts}


def block_declaration(name, cfg):
    # The six connected_* enums are 4^6 = 4,096 states. A pipe template such as
    # `minecraft:chorus_plant` already owns six boolean properties (64 states),
    # and 64 * 4,096 = 262,144 exceeds the SDK's 65,536-state block cap
    # (`DefinitionError::TooManyStates`); a plain template keeps the state count
    # at 4,096.
    properties = {
        "connected_" + face: {"type": "enum", "values": MODES}
        for face in FACES
    }
    default_state = {"connected_" + face: "none" for face in FACES}
    return {
        "template": "minecraft:stone",
        "properties": {
            "hardness": cfg["hardness"],
            "explosion_resistance": 6.0,
            "requires_tool": True,
            "sounds": "minecraft:iron_block",
        },
        "state_properties": properties,
        "default_state": default_state,
        "item": True,
    }


def generate():
    written = []
    for name, cfg in PIPES.items():
        for kind, colour in (
            ("core", cfg["core"]), ("arm", cfg["arm"]),
            ("insert", cfg["insert"]), ("extract", cfg["extract"]),
        ):
            tex = f"{MOD}:block/{name}_{kind}"
            path = f"assets/{MOD}/textures/block/{name}_{kind}.png"
            border = tuple(max(0, c - 40) if i < 3 else 255 for i, c in enumerate(colour))
            stripe = cfg["insert"] if kind == "insert" else (cfg["extract"] if kind == "extract" else None)
            write(path, fill_texture(colour, border, stripe))
            written.append(path)
            model_path = f"assets/{MOD}/models/block/{name}_{kind}.json"
            write(model_path, core_model(tex) if kind == "core" else arm_model(tex, kind))
            written.append(model_path)
        bs = f"assets/{MOD}/blockstates/{name}.json"
        write(bs, mutate_blockstates(name))
        written.append(bs)
        item = f"assets/{MOD}/items/{name}.json"
        write(item, {"model": {"type": "minecraft:model", "model": f"{MOD}:block/{name}_core"}})
        written.append(item)
        decl = f"data/{MOD}/horizon/block/{name}.json"
        write(decl, block_declaration(name, cfg))
        written.append(decl)
        loot = f"data/{MOD}/loot_table/blocks/{name}.json"
        write(loot, {
            "type": "minecraft:block",
            "pools": [{"condition": {"type": "minecraft:survives_explosion"}, "rolls": 1,
                       "entries": [{"type": "minecraft:item", "name": f"{MOD}:{name}"}]}],
            "random_sequence": f"{MOD}:blocks/{name}",
        })
        written.append(loot)

    # Wrench item: regenerated icon, model and declaration.
    wrench_tex = f"{MOD}:item/wrench"
    write(f"assets/{MOD}/textures/item/wrench.png", wrench_texture())
    written.append(f"assets/{MOD}/textures/item/wrench.png")
    write(f"assets/{MOD}/models/item/wrench.json", {
        "parent": "minecraft:item/generated",
        "textures": {"layer0": wrench_tex},
    })
    written.append(f"assets/{MOD}/models/item/wrench.json")
    write(f"assets/{MOD}/items/wrench.json", {
        "model": {"type": "minecraft:model", "model": f"{MOD}:item/wrench"}
    })
    written.append(f"assets/{MOD}/items/wrench.json")
    write(f"data/{MOD}/horizon/item/wrench.json", {
        "template": "minecraft:stick",
        "max_stack_size": 1,
    })
    written.append(f"data/{MOD}/horizon/item/wrench.json")

    write(f"assets/{MOD}/lang/en_us.json", {
        "item.ad_astra.wrench": "Wrench",
        "block.ad_astra.steel_cable": "Steel Cable",
        "block.ad_astra.desh_fluid_pipe": "Desh Fluid Pipe",
        "itemGroup.ad_astra.tab": "Ad Astra",
    })
    written.append(f"assets/{MOD}/lang/en_us.json")
    write(f"data/{MOD}/horizon/creative_tab/ad_astra.json", {
        "title": "Ad Astra",
        "icon": "ad_astra:wrench",
        "items": ["ad_astra:wrench", "ad_astra:steel_cable", "ad_astra:desh_fluid_pipe"],
    })
    written.append(f"data/{MOD}/horizon/creative_tab/ad_astra.json")

    # Exact vanilla-type recipes from the observed jar inventory, with plate/rod
    # tags satisfied by vanilla stand-ins (see notes.md deviations).
    write(f"data/{MOD}/recipe/wrench.json", {
        "type": "minecraft:crafting_shaped", "category": "misc",
        "key": {"#": {"tag": "ad_astra:iron_plates"}, "|": {"tag": "ad_astra:iron_rods"}},
        "pattern": ["# #", " | ", " | "],
        "result": {"count": 1, "id": "ad_astra:wrench"},
    })
    written.append(f"data/{MOD}/recipe/wrench.json")
    write(f"data/{MOD}/recipe/steel_cable.json", {
        "type": "minecraft:crafting_shaped", "category": "misc",
        "key": {"#": {"tag": "ad_astra:steel_plates"}, "C": {"item": "minecraft:copper_ingot"}},
        "pattern": ["###", "CCC", "###"],
        "result": {"count": 16, "id": "ad_astra:steel_cable"},
    })
    written.append(f"data/{MOD}/recipe/steel_cable.json")
    write(f"data/{MOD}/recipe/desh_fluid_pipe.json", {
        "type": "minecraft:crafting_shaped", "category": "misc",
        "key": {"#": {"tag": "ad_astra:desh_plates"}, "G": {"item": "minecraft:glass"}},
        "pattern": ["###", "GGG", "###"],
        "result": {"count": 16, "id": "ad_astra:desh_fluid_pipe"},
    })
    written.append(f"data/{MOD}/recipe/desh_fluid_pipe.json")

    for tag, values in {
        "iron_plates": ["minecraft:iron_ingot"],
        "steel_plates": ["minecraft:iron_ingot"],
        "desh_plates": ["minecraft:copper_ingot"],
        "iron_rods": ["minecraft:stick"],
    }.items():
        write(f"data/{MOD}/tags/item/{tag}.json", {"values": values})
        written.append(f"data/{MOD}/tags/item/{tag}.json")
    write(f"data/{MOD}/tags/block/energy_cables.json", {"values": ["ad_astra:steel_cable"]})
    written.append(f"data/{MOD}/tags/block/energy_cables.json")
    write(f"data/{MOD}/tags/block/fluid_pipes.json", {"values": ["ad_astra:desh_fluid_pipe"]})
    written.append(f"data/{MOD}/tags/block/fluid_pipes.json")

    return sorted(written)


def check():
    manifest = ROOT / "tools" / "assets-manifest.txt"
    if not manifest.is_file():
        raise SystemExit("missing tools/assets-manifest.txt")
    expected = dict(line.split("  ", 1)[::-1] for line in manifest.read_text().splitlines() if line.strip())
    bad = []
    for path, sha in expected.items():
        cur = ROOT / path
        if not cur.is_file() or hashlib.sha256(cur.read_bytes()).hexdigest() != sha:
            bad.append(path)
    if bad:
        raise SystemExit(f"asset mismatch: {len(bad)} file(s): {bad[:5]}")
    print(f"GEN_ASSETS_CHECK OK {len(expected)} files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
    else:
        files = generate()
        lines = [f"{hashlib.sha256((ROOT / p).read_bytes()).hexdigest()}  {p}" for p in files]
        (ROOT / "tools" / "assets-manifest.txt").write_text("\n".join(lines) + "\n")
        print(f"GEN_ASSETS OK {len(files)} files regenerated")
