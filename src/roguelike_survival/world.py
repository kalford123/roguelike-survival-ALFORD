"""Procedural island generation, tile queries, and minimap rendering."""

import math
import random
import pygame

from .constants import (
    C_GRASS_A,
    C_GRASS_B,
    C_SAND,
    C_WATER,
    C_WATER_DEEP,
    FIRE_FUEL,
    G_GRASS,
    G_SAND,
    G_WATER,
    MAP_H,
    MAP_W,
    O_BUSH,
    O_FIRE,
    O_NONE,
    O_ROCK,
    O_TREE,
    O_WALL,
    OBJ_HP,
    SOLID_OBJ,
    TILE,
)


def _fbm(w: int, h: int, rng: random.Random) -> list[list[float]]:
    """Fractal value noise in roughly [0, 1]."""
    total = [[0.0] * w for _ in range(h)]
    for scale, weight in ((24, 1.0), (12, 0.5), (6, 0.25)):
        gw, gh = w // scale + 2, h // scale + 2
        grid = [[rng.random() for _ in range(gw)] for _ in range(gh)]
        for y in range(h):
            fy = y / scale
            y0 = int(fy)
            ty = fy - y0
            ty = ty * ty * (3 - 2 * ty)
            r0, r1 = grid[y0], grid[y0 + 1]
            row = total[y]
            for x in range(w):
                fx = x / scale
                x0 = int(fx)
                tx = fx - x0
                tx = tx * tx * (3 - 2 * tx)
                top = r0[x0] + (r0[x0 + 1] - r0[x0]) * tx
                bot = r1[x0] + (r1[x0 + 1] - r1[x0]) * tx
                row[x] += (top + (bot - top) * ty) * weight
    for row in total:
        for x in range(w):
            row[x] /= 1.75
    return total


class World:
    """Holds tile terrain, objects, campfire fuel, and minimap surface."""

    def __init__(self, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.ground: list[list[int]] = [[G_WATER] * MAP_W for _ in range(MAP_H)]
        self.obj: list[list[int]] = [[O_NONE] * MAP_W for _ in range(MAP_H)]
        self.obj_hp: dict[tuple[int, int], int] = {}
        self.fires: dict[tuple[int, int], float] = {}
        self.spawn_tx = MAP_W // 2
        self.spawn_ty = MAP_H // 2
        self._generate()
        self.minimap = self._build_minimap()

    def _generate(self) -> None:
        elev = _fbm(MAP_W, MAP_H, self.rng)
        moist = _fbm(MAP_W, MAP_H, self.rng)
        cx, cy = MAP_W / 2.0, MAP_H / 2.0
        max_r = MAP_W * 0.46

        for y in range(MAP_H):
            for x in range(MAP_W):
                dx = (x - cx) / max_r
                dy = (y - cy) / max_r
                falloff = (dx * dx + dy * dy) ** 1.25
                h = elev[y][x] - 0.55 * falloff
                if h < 0.24:
                    self.ground[y][x] = G_WATER
                elif h < 0.31:
                    self.ground[y][x] = G_SAND
                else:
                    self.ground[y][x] = G_GRASS
                    r = self.rng.random()
                    if moist[y][x] > 0.54 and r < 0.14:
                        self.obj[y][x] = O_TREE
                        self.obj_hp[(x, y)] = OBJ_HP[O_TREE]
                    elif r < 0.045:
                        self.obj[y][x] = O_ROCK
                        self.obj_hp[(x, y)] = OBJ_HP[O_ROCK]
                    elif r < 0.085:
                        self.obj[y][x] = O_BUSH
                        self.obj_hp[(x, y)] = OBJ_HP[O_BUSH]

        # Find a clean grass spawn near the center
        best = (MAP_W // 2, MAP_H // 2)
        best_dist = 1e9
        for y in range(MAP_H // 3, 2 * MAP_H // 3):
            for x in range(MAP_W // 3, 2 * MAP_W // 3):
                if self.ground[y][x] == G_GRASS and self.obj[y][x] == O_NONE:
                    d = math.hypot(x - cx, y - cy)
                    if d < best_dist:
                        best_dist = d
                        best = (x, y)
        self.spawn_tx, self.spawn_ty = best
        # Clear a small starter glade around spawn
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                tx, ty = self.spawn_tx + dx, self.spawn_ty + dy
                if 0 <= tx < MAP_W and 0 <= ty < MAP_H and self.obj[ty][tx] != O_NONE:
                    self.obj[ty][tx] = O_NONE
                    self.obj_hp.pop((tx, ty), None)

    def _build_minimap(self) -> pygame.Surface:
        surf = pygame.Surface((MAP_W, MAP_H))
        for y in range(MAP_H):
            for x in range(MAP_W):
                g = self.ground[y][x]
                if g == G_WATER:
                    c = C_WATER_DEEP
                elif g == G_SAND:
                    c = C_SAND
                else:
                    c = C_GRASS_A
                surf.set_at((x, y), c)
        return surf

    def in_bounds(self, tx: int, ty: int) -> bool:
        return 0 <= tx < MAP_W and 0 <= ty < MAP_H

    def is_blocked(self, wx: float, wy: float, radius: float = 10.0) -> bool:
        """Check circle vs water/solid object tiles."""
        min_tx = int((wx - radius) // TILE)
        max_tx = int((wx + radius) // TILE)
        min_ty = int((wy - radius) // TILE)
        max_ty = int((wy + radius) // TILE)
        for ty in range(min_ty, max_ty + 1):
            for tx in range(min_tx, max_tx + 1):
                if not self.in_bounds(tx, ty):
                    return True
                if self.ground[ty][tx] == G_WATER or self.obj[ty][tx] in SOLID_OBJ:
                    rx = max(tx * TILE, min(wx, (tx + 1) * TILE))
                    ry = max(ty * TILE, min(wy, (ty + 1) * TILE))
                    if (wx - rx) ** 2 + (wy - ry) ** 2 < radius * radius:
                        return True
        return False

    def near_water(self, wx: float, wy: float, dist_tiles: float = 1.6) -> bool:
        tx0, ty0 = int(wx // TILE), int(wy // TILE)
        r = int(math.ceil(dist_tiles))
        for ty in range(ty0 - r, ty0 + r + 1):
            for tx in range(tx0 - r, tx0 + r + 1):
                if self.in_bounds(tx, ty) and self.ground[ty][tx] == G_WATER:
                    cx, cy = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                    if math.hypot(wx - cx, wy - cy) <= dist_tiles * TILE:
                        return True
        return False

    def near_fire(self, wx: float, wy: float, radius: float) -> tuple[int, int] | None:
        for (tx, ty), fuel in self.fires.items():
            if fuel > 0:
                cx, cy = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                if math.hypot(wx - cx, wy - cy) <= radius:
                    return (tx, ty)
        return None

    def place_object(self, tx: int, ty: int, obj_type: int, fuel_mult: float = 1.0) -> bool:
        if not self.in_bounds(tx, ty):
            return False
        if self.ground[ty][tx] == G_WATER or self.obj[ty][tx] != O_NONE:
            return False
        self.obj[ty][tx] = obj_type
        if obj_type == O_WALL:
            self.obj_hp[(tx, ty)] = OBJ_HP[O_WALL]
        elif obj_type == O_FIRE:
            self.obj_hp[(tx, ty)] = 40
            self.fires[(tx, ty)] = FIRE_FUEL * fuel_mult
        return True

    def remove_object(self, tx: int, ty: int) -> None:
        self.obj[ty][tx] = O_NONE
        self.obj_hp.pop((tx, ty), None)
        self.fires.pop((tx, ty), None)

    def draw_ground_tile(self, surf: pygame.Surface, tx: int, ty: int, sx: int, sy: int, t: float) -> None:
        g = self.ground[ty][tx]
        if g == G_WATER:
            wave = math.sin(t * 2.2 + tx * 0.6 + ty * 0.4) > 0.4
            pygame.draw.rect(surf, C_WATER if wave else C_WATER_DEEP, (sx, sy, TILE, TILE))
        elif g == G_SAND:
            pygame.draw.rect(surf, C_SAND, (sx, sy, TILE, TILE))
        else:
            c = C_GRASS_A if (tx + ty) % 2 == 0 else C_GRASS_B
            pygame.draw.rect(surf, c, (sx, sy, TILE, TILE))
