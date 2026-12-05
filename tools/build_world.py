#!/usr/bin/env python3
"""Build and check the 2D tile world for a mystery case.

Usage: python3 build_world.py case.json world_plan.json out_dir
Writes out_dir/world.json (for the game), world.txt (to read), world.png (to look at).
Exit code 0 = world fits the story, 1 = errors.

The plan holds only meaning: areas as rectangles of floor, which areas have a door
or a window between them, where the player starts. This script does the geometry:
walls, door and window tiles, where objects and people stand, and every check.
"""
import json
import math
import os
import struct
import sys
import zlib
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def build(case, plan):
    err, notes = [], []
    areas = {a["id"]: a for a in plan.get("areas", [])}
    places = {p["id"]: p for p in case["places"]}

    for pid, p in places.items():
        if p.get("on_map", True) and pid not in areas:
            err.append("place %s is on the map in the case but has no area in the plan" % pid)
    for aid in areas:
        if aid not in places:
            err.append("area %s is not a place of the case" % aid)
    if err:
        return None, err, notes

    W = max(a["rect"][0] + a["rect"][2] for a in areas.values()) + 1
    H = max(a["rect"][1] + a["rect"][3] for a in areas.values()) + 1
    owner = {}
    for a in areas.values():
        x0, y0, w, h = a["rect"]
        if x0 < 1 or y0 < 1:
            err.append("area %s: rect must start at 1 or more (room for the outer wall)" % a["id"])
        if w < 3 or h < 3:
            err.append("area %s: smaller than 3 x 3 floor tiles" % a["id"])
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                if (x, y) in owner:
                    err.append("areas %s and %s overlap at %d,%d" % (owner[(x, y)], a["id"], x, y))
                owner[(x, y)] = a["id"]
    if err:
        return None, err, notes

    def kind(aid):
        return areas[aid].get("kind", "room")

    touching = set()
    for (x, y), a in owner.items():
        for dx, dy in N4:
            b = owner.get((x + dx, y + dy))
            if b and b != a and not (kind(a) == "outdoor" and kind(b) == "outdoor"):
                touching.add(tuple(sorted((a, b))))
    for a, b in sorted(touching):
        err.append("areas %s and %s touch without a wall: leave exactly 1 tile between their rects" % (a, b))

    tiles = [[" "] * W for _ in range(H)]
    for (x, y), a in owner.items():
        tiles[y][x] = "," if kind(a) == "outdoor" else "."
    for (x, y), a in owner.items():
        if kind(a) == "outdoor":
            continue
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in owner:
                    tiles[ny][nx] = "#"

    def shared_wall(a, b):
        out = []
        for y in range(H):
            for x in range(W):
                if tiles[y][x] != "#":
                    continue
                for (p, q) in (((x - 1, y), (x + 1, y)), ((x, y - 1), (x, y + 1))):
                    if {owner.get(p), owner.get(q)} == {a, b}:
                        out.append((x, y))
        return sorted(set(out))

    doors, windows = [], []
    for d in plan.get("doors", []):
        a, b = (d["a"], d["b"]) if isinstance(d, dict) else d
        if a not in areas or b not in areas:
            err.append("door %s-%s: unknown area" % (a, b))
            continue
        cand = shared_wall(a, b)
        if not cand:
            err.append("door %s-%s: the two areas share no wall (rects must be 1 tile apart and overlap sideways)" % (a, b))
            continue
        at = tuple(d["at"]) if isinstance(d, dict) and "at" in d else cand[len(cand) // 2]
        if at not in cand:
            err.append("door %s-%s: %s is not on their shared wall" % (a, b, list(at)))
            continue
        tiles[at[1]][at[0]] = "+"
        doors.append({"a": a, "b": b, "x": at[0], "y": at[1]})
    for wdw in plan.get("windows", []):
        a, b = (wdw["a"], wdw["b"]) if isinstance(wdw, dict) else wdw
        cand = [c for c in shared_wall(a, b) if tiles[c[1]][c[0]] == "#"] if a in areas and b in areas else []
        if not cand:
            err.append("window %s-%s: the two areas share no free wall" % (a, b))
            continue
        at = cand[len(cand) // 2]
        tiles[at[1]][at[0]] = "="
        windows.append({"a": a, "b": b, "x": at[0], "y": at[1]})
    if err:
        return None, err, notes

    # ---- objects (from the clues) and decoration
    objects, seen = [], set()
    for c in case["clues"]:
        srcs = c["source"] if isinstance(c["source"], list) else [c["source"]]
        for s in srcs:
            if s.get("kind") == "object" and s["object"] not in seen:
                seen.add(s["object"])
                objects.append({"id": s["object"], "name": s["name"], "area": s["place"], "clue": c["id"]})
    for i, d in enumerate(case.get("decor", [])):
        objects.append({"id": "decor_%d" % (i + 1), "name": d["name"], "area": d["place"], "clue": None})

    door_tiles = [(d["x"], d["y"]) for d in doors]
    taken = set()

    def near_door(x, y):
        return any(abs(x - dx) <= 1 and abs(y - dy) <= 1 for dx, dy in door_tiles)

    def centre(aid):
        x0, y0, w, h = areas[aid]["rect"]
        return x0 + (w - 1) / 2.0, y0 + (h - 1) / 2.0

    pins = plan.get("pins", {})
    for o in objects:
        if o["id"] in pins:
            x, y = pins[o["id"]]
            if owner.get((x, y)) != o["area"]:
                err.append("pin %s: %d,%d is not floor of %s" % (o["id"], x, y, o["area"]))
            elif (x, y) in taken:
                err.append("pin %s: tile %d,%d is already used" % (o["id"], x, y))
            else:
                o["x"], o["y"] = x, y
                taken.add((x, y))
    for aid in areas:
        mine = [o for o in objects if o["area"] == aid and "x" not in o]
        if not mine:
            continue
        cx, cy = centre(aid)
        cand = []
        for (x, y), a in owner.items():
            if a != aid or near_door(x, y) or (x, y) in taken:
                continue
            if any(owner.get((x + dx, y + dy)) != aid for dx, dy in N4):   # along the edge
                cand.append((x, y))
        cand.sort(key=lambda t: math.atan2(t[1] - cy, t[0] - cx))
        if len(cand) < 2 * len(mine):
            err.append("area %s is too small for its %d objects" % (aid, len(mine)))
            continue
        for i, o in enumerate(mine):
            x, y = cand[(i * len(cand)) // len(mine)]
            o["x"], o["y"] = x, y
            taken.add((x, y))

    def free_near(aid, avoid_objects=True):
        cx, cy = centre(aid)
        best = None
        for (x, y), a in owner.items():
            if a != aid or (x, y) in taken or near_door(x, y):
                continue
            if avoid_objects and any((x + dx, y + dy) in taken for dx, dy in N4):
                continue
            d = (x - cx) ** 2 + (y - cy) ** 2
            if best is None or d < best[0]:
                best = (d, x, y)
        return (best[1], best[2]) if best else None

    people = []
    for p in case["people"]:
        if not p.get("at"):
            continue
        spot = free_near(p["at"])
        if not spot:
            err.append("no free tile for %s in %s" % (p["id"], p["at"]))
            continue
        taken.add(spot)
        people.append({"id": p["id"], "name": p["name"], "area": p["at"], "x": spot[0], "y": spot[1]})
    start_area = plan.get("start")
    start = free_near(start_area) if start_area in areas else None
    if not start:
        err.append("plan.start must name an area with a free tile")
        return None, err, notes

    # ---- walking
    def passable(x, y, avoid=()):
        if not (0 <= x < W and 0 <= y < H):
            return False
        if tiles[y][x] == "+":
            return True
        a = owner.get((x, y))
        return a is not None and a not in avoid and (x, y) not in taken

    def bfs(src, avoid=()):
        dist, prev = {src: 0}, {}
        q = deque([src])
        while q:
            x, y = q.popleft()
            for dx, dy in N4:
                n = (x + dx, y + dy)
                if n not in dist and passable(n[0], n[1], avoid):
                    dist[n] = dist[(x, y)] + 1
                    prev[n] = (x, y)
                    q.append(n)
        return dist, prev

    dist, _ = bfs(start)
    for aid in areas:
        if not any(owner.get(t) == aid for t in dist):
            err.append("area %s cannot be reached from the start" % aid)
    for thing in objects + people:
        if "x" in thing and not any((thing["x"] + dx, thing["y"] + dy) in dist for dx, dy in N4):
            err.append("%s cannot be reached (no free tile next to it)" % thing["id"])

    def any_tile(aid, avoid=()):
        t = free_near(aid, avoid_objects=False)
        return t

    def path(a, b, avoid):
        src = any_tile(a)
        d, prev = bfs(src, tuple(x for x in avoid if x not in (a, b)))
        goal = [t for t in d if owner.get(t) == b]
        if not goal:
            return None
        t = min(goal, key=lambda t: d[t])
        out = [t]
        while t in prev:
            t = prev[t]
            out.append(t)
        return out[::-1]

    # ---- the story's constraints
    def has_opening(lst, a, b):
        return any({o["a"], o["b"]} == {a, b} for o in lst)

    for wc in case.get("world_constraints", []):
        t, why = wc["type"], wc.get("why", "")
        if t == "sees":
            ok = has_opening(windows, wc["from"], wc["to"]) or has_opening(doors, wc["from"], wc["to"])
            msg = "window or door between %s and %s" % (wc["from"], wc["to"])
        elif t == "outside_door":
            ok = has_opening(doors, wc["room"], wc["to"])
            msg = "door from %s to %s" % (wc["room"], wc["to"])
        elif t == "path_avoids":
            ok = path(wc["from"], wc["to"], wc.get("avoid", [])) is not None
            msg = "way from %s to %s without %s" % (wc["from"], wc["to"], ", ".join(wc.get("avoid", [])))
        elif t == "closer":
            def air(a, b):
                (ax, ay), (bx, by) = centre(a), centre(b)
                return math.hypot(ax - bx, ay - by)
            dn, df = air(wc["from"], wc["near"]), air(wc["from"], wc["far"])
            ok = dn * 1.5 <= df
            msg = "%s is clearly closer to %s (%.0f tiles) than to %s (%.0f tiles), straight line" % (
                wc["from"], wc["near"], dn, wc["far"], df)
        elif t == "on_path":
            obj = next((o for o in objects if o["id"] == wc["object"]), None)
            p = path(wc["from"], wc["to"], wc.get("avoid", []))
            if obj is None or "x" not in obj or p is None:
                ok, gap = False, None
            else:
                gap = min(abs(obj["x"] - x) + abs(obj["y"] - y) for x, y in p)
                ok = gap <= wc.get("within", 3)
            msg = "%s lies within %d tiles of the way %s -> %s (measured: %s)" % (
                wc["object"], wc.get("within", 3), wc["from"], wc["to"], gap)
        else:
            err.append("unknown world constraint type: %s" % t)
            continue
        (notes if ok else err).append("%s constraint %s: %s%s" % ("ok  " if ok else "FAILED", t, msg, ("  [" + why + "]") if why else ""))

    first = owner.get(start)
    crime_place = case["crime"]["place"]
    if first == crime_place:
        err.append("the player starts in the crime room; start elsewhere so clues are not found in the first second")

    world = {
        "case": case["id"], "w": W, "h": H, "tiles": ["".join(r) for r in tiles],
        "legend": {"#": "wall", ".": "floor", ",": "ground outside", "+": "door", "=": "window", " ": "nothing"},
        "areas": [{"id": a["id"], "name": places[a["id"]]["name"], "kind": kind(a["id"]), "rect": a["rect"]} for a in areas.values()],
        "doors": doors, "windows": windows, "objects": objects, "people": people,
        "start": {"x": start[0], "y": start[1], "area": first},
    }
    return world, err, notes


def as_text(world):
    rows = [list(r) for r in world["tiles"]]
    for o in world["objects"]:
        rows[o["y"]][o["x"]] = "o" if o["clue"] else "d"
    for p in world["people"]:
        rows[p["y"]][p["x"]] = "P"
    rows[world["start"]["y"]][world["start"]["x"]] = "@"
    lines = ["".join(r) for r in rows]
    lines.append("")
    lines.append("# wall  . floor  , outside  + door  = window  o clue object  d decoration  P person  @ start")
    for a in world["areas"]:
        things = ["%s (%d,%d)%s" % (o["name"], o["x"], o["y"], "" if o["clue"] else " [decor]") for o in world["objects"] if o["area"] == a["id"]]
        who = ["%s (%d,%d)" % (p["name"], p["x"], p["y"]) for p in world["people"] if p["area"] == a["id"]]
        lines.append("%-14s %s" % (a["name"] + ":", "; ".join(who + things) or "-"))
    return "\n".join(lines) + "\n"


def write_png(world, path, s=16):
    col = {"#": (58, 52, 48), ".": (214, 196, 160), ",": (120, 150, 96), "+": (150, 96, 48), "=": (120, 190, 230), " ": (24, 24, 28)}
    W, H = world["w"], world["h"]
    px = [[col[world["tiles"][y // s][x // s]] for x in range(W * s)] for y in range(H * s)]

    def box(x, y, c, inset):
        for yy in range(y * s + inset, (y + 1) * s - inset):
            for xx in range(x * s + inset, (x + 1) * s - inset):
                px[yy][xx] = c
    for o in world["objects"]:
        box(o["x"], o["y"], (200, 60, 50) if o["clue"] else (110, 100, 95), 3)
    for p in world["people"]:
        box(p["x"], p["y"], (40, 70, 170), 2)
    box(world["start"]["x"], world["start"]["y"], (250, 220, 40), 4)
    raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W * s, H * s, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    case = json.load(open(sys.argv[1], encoding="utf-8"))
    plan = json.load(open(sys.argv[2], encoding="utf-8"))
    world, err, notes = build(case, plan)
    for n in notes:
        print(n)
    for e in err:
        print("ERROR:  ", e)
    if world:
        os.makedirs(sys.argv[3], exist_ok=True)
        json.dump(world, open(os.path.join(sys.argv[3], "world.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        text = as_text(world)
        open(os.path.join(sys.argv[3], "world.txt"), "w", encoding="utf-8").write(text)
        write_png(world, os.path.join(sys.argv[3], "world.png"))
        print(text)
    print("RESULT: %s (%d errors)" % ("FAIL" if err else "PASS", len(err)))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
