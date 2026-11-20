"""Main game loop, simulation, input handling, and rendering for Ember Wilds."""

import json
import math
import os
import random
import sys
import pygame

from .constants import (
    BUILDS,
    C_BG,
    C_GOLD,
    C_HP,
    C_HUNGER,
    C_MUTED,
    C_STAMINA,
    C_THIRST,
    C_UI_BG,
    C_UI_BORDER,
    C_WHITE,
    C_XP,
    CYCLE,
    FIRE_FUEL,
    FIRE_RADIUS,
    FPS,
    G_WATER,
    H,
    MAP_H,
    MAP_W,
    NIGHT_START,
    O_BUSH,
    O_FIRE,
    O_NONE,
    O_ROCK,
    O_TREE,
    O_WALL,
    PERKS,
    SAVE_FILE,
    SPEAR_TIERS,
    TAU,
    TILE,
    W,
)
from .audio import Audio
from .entities import Drop, Enemy, FloatingText, Particle, Player, Projectile
from .world import World


def _angle_diff(a: float, b: float) -> float:
    return abs((a - b + math.pi) % TAU - math.pi)


def _load_best() -> dict:
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"score": 0, "days": 0.0}


def _save_best(data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(os.path.abspath(SAVE_FILE)), exist_ok=True)
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass


def _make_radial_light(radius: int, color: tuple[int, int, int]) -> pygame.Surface:
    size = radius * 2
    surf = pygame.Surface((size, size))
    surf.fill((0, 0, 0))
    steps = 24
    for i in range(steps, 0, -1):
        frac = i / steps
        intensity = (1.0 - frac) ** 1.6
        c = (
            int(color[0] * intensity),
            int(color[1] * intensity),
            int(color[2] * intensity),
        )
        pygame.draw.circle(surf, c, (radius, radius), int(radius * frac))
    return surf


class Game:
    """Top-level game state machine and renderer."""

    def __init__(self) -> None:
        pygame.mixer.pre_init(22050, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption("Ember Wilds — Roguelike Survival")
        self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.font_sm = pygame.font.SysFont("arial,dejavusans", 14)
        self.font_md = pygame.font.SysFont("arial,dejavusans", 18, bold=True)
        self.font_lg = pygame.font.SysFont("arial,dejavusans", 34, bold=True)
        self.font_xl = pygame.font.SysFont("arial,dejavusans", 54, bold=True)

        self.light_mask = pygame.Surface((W, H))
        self.player_glow = _make_radial_light(150, (210, 215, 230))
        self.fire_glow = _make_radial_light(190, (255, 200, 130))

        self.state = "menu"
        self.time = 0.0
        self.best = _load_best()

        # Run state initialized by new_run()
        self.world: World
        self.player: Player
        self.enemies: list[Enemy] = []
        self.projectiles: list[Projectile] = []
        self.drops: list[Drop] = []
        self.particles: list[Particle] = []
        self.texts: list[FloatingText] = []
        self.perk_choices: list[dict] = []
        self.build_mode = "campfire"
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.shake = 0.0
        self.cycle_t = 0.0
        self.day = 1
        self.kills = 0
        self.score = 0
        self.spawn_timer = 0.0
        self.brute_spawned_night = False
        self.was_night = False
        self.audio = Audio()
        self.new_run()
        self.audio.play_music("day")

    def new_run(self) -> None:
        self.world = World()
        sx = (self.world.spawn_tx + 0.5) * TILE
        sy = (self.world.spawn_ty + 0.5) * TILE
        self.player = Player(x=sx, y=sy)
        self.enemies.clear()
        self.projectiles.clear()
        self.drops.clear()
        self.particles.clear()
        self.texts.clear()
        self.perk_choices.clear()
        self.build_mode = "campfire"
        self.cam_x = sx - W / 2
        self.cam_y = sy - H / 2
        self.shake = 0.0
        self.cycle_t = 0.0
        self.day = 1
        self.kills = 0
        self.score = 0
        self.spawn_timer = 1.5
        self.brute_spawned_night = False
        self.was_night = False
        if hasattr(self, "audio"):
            self.audio.set_ambience(0)
            self.audio.play_music("day", 1500)

        # Seed a few passive rabbits nearby
        for _ in range(10):
            self._try_spawn_enemy("rabbit", near_player=False)

    # ------------------------------------------------------------ helpers
    @property
    def is_night(self) -> bool:
        return (self.cycle_t / CYCLE) >= NIGHT_START

    def _add_text(self, x: float, y: float, msg: str, color: tuple[int, int, int] = C_WHITE) -> None:
        self.texts.append(FloatingText(x, y, msg, color))

    def _burst(self, x: float, y: float, color: tuple[int, int, int], n: int = 8, spd: float = 90.0) -> None:
        for _ in range(n):
            ang = random.uniform(0, TAU)
            v = random.uniform(0.3, 1.0) * spd
            life = random.uniform(0.2, 0.5)
            self.particles.append(
                Particle(x, y, math.cos(ang) * v, math.sin(ang) * v, color, life, life, random.uniform(2, 4))
            )

    def _grant_xp(self, amount: int) -> None:
        p = self.player
        p.xp += amount
        self.score += amount * 2
        if p.xp >= p.next_xp:
            p.xp -= p.next_xp
            p.level += 1
            p.next_xp = int(p.next_xp * 1.35 + 10)
            self.perk_choices = random.sample(PERKS, k=3)
            self.state = "levelup"
            self.audio.play("levelup")

    def _apply_perk(self, perk: dict) -> None:
        p = self.player
        pid = perk["id"]
        p.perks.append(pid)
        if pid == "iron":
            p.max_hp += 25
            p.hp = min(p.max_hp, p.hp + 25)
        elif pid == "stamina":
            p.max_stamina += 25
            p.stamina = min(p.max_stamina, p.stamina + 25)
        self._add_text(p.x, p.y - 24, f"+ {perk['name']}!", C_GOLD)
        self.audio.play("select")
        self.state = "play"

    def _move_circle(self, x: float, y: float, dx: float, dy: float, r: float) -> tuple[float, float]:
        if dx != 0.0 and not self.world.is_blocked(x + dx, y, r):
            x += dx
        if dy != 0.0 and not self.world.is_blocked(x, y + dy, r):
            y += dy
        return x, y

    # ------------------------------------------------------------ actions
    def _attack(self) -> None:
        p = self.player
        if p.atk_cd > 0:
            return
        p.atk_cd = p.attack_cooldown
        p.atk_anim = 0.16
        reach = p.attack_range
        dmg = p.attack_dmg
        hit_any = False
        hit_enemy = False

        # Hit enemies in forward cone
        for e in list(self.enemies):
            dx = e.x - p.x
            dy = e.y - p.y
            dist = math.hypot(dx, dy)
            if dist <= reach + e.r:
                ang = math.atan2(dy, dx)
                if dist < 18 or _angle_diff(ang, p.aim_angle) <= 1.05:
                    e.hp -= dmg
                    e.hit_flash = 0.12
                    kb = 160.0 / max(10.0, e.r)
                    e.vx += math.cos(ang) * kb * 12
                    e.vy += math.sin(ang) * kb * 12
                    self._burst(e.x, e.y, (220, 60, 60), 6)
                    self._add_text(e.x, e.y - 12, f"-{int(dmg)}", (255, 110, 110))
                    hit_any = True
                    hit_enemy = True
                    if e.hp <= 0:
                        self._kill_enemy(e)

        # Harvest world objects if we didn't only cleave enemies, or always allow harvesting
        tx = int((p.x + math.cos(p.aim_angle) * min(reach, 44)) // TILE)
        ty = int((p.y + math.sin(p.aim_angle) * min(reach, 44)) // TILE)
        if self.world.in_bounds(tx, ty):
            obj = self.world.obj[ty][tx]
            if obj in (O_TREE, O_ROCK, O_BUSH):
                hp = self.world.obj_hp.get((tx, ty), 1) - 1
                self.world.obj_hp[(tx, ty)] = hp
                cx, cy = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                col = (120, 86, 52) if obj == O_TREE else (150, 155, 165) if obj == O_ROCK else (210, 60, 90)
                self._burst(cx, cy, col, 6, 70)
                hit_any = True
                self.audio.play({O_TREE: "chop", O_ROCK: "stone", O_BUSH: "rustle"}[obj])
                if hp <= 0:
                    self.world.remove_object(tx, ty)
                    self.audio.play("break", 0.6)
                    bonus = p.perk_count("forager")
                    if obj == O_TREE:
                        self.drops.append(Drop(cx, cy, "wood", 2 + bonus))
                    elif obj == O_ROCK:
                        self.drops.append(Drop(cx, cy, "stone", 2 + bonus))
                    elif obj == O_BUSH:
                        self.drops.append(Drop(cx, cy, "berries", 2 + bonus))
                    self._grant_xp(2)

        self.audio.play("hit" if hit_enemy else "swing")
        if hit_any:
            self.shake = max(self.shake, 3.5)

    def _kill_enemy(self, e: Enemy) -> None:
        if e in self.enemies:
            self.enemies.remove(e)
        self.kills += 1
        self.score += e.xp * 5
        self._burst(e.x, e.y, e.color, 12, 110)
        self.audio.play("squeak" if e.passive else "die", 1.0 if e.kind == "brute" else 0.7)
        if e.kind == "rabbit":
            self.drops.append(Drop(e.x, e.y, "raw_meat", 1))
        elif e.kind == "wolf":
            self.drops.append(Drop(e.x, e.y, "raw_meat", 1))
            if random.random() < 0.7:
                self.drops.append(Drop(e.x + 6, e.y, "leather", 1))
        elif e.kind == "brute":
            self.drops.append(Drop(e.x, e.y, "raw_meat", 3))
            self.drops.append(Drop(e.x + 8, e.y, "leather", 2))
        else:
            if random.random() < 0.45:
                self.drops.append(Drop(e.x, e.y, "stone", 1))
        vamp = self.player.perk_count("vampire")
        if vamp > 0:
            self.player.hp = min(self.player.max_hp, self.player.hp + 4 * vamp)
        self._grant_xp(e.xp)

    def _eat(self) -> None:
        p = self.player
        if p.inv["cooked_meat"] > 0 and (p.hunger < 95 or p.hp < p.max_hp):
            p.inv["cooked_meat"] -= 1
            p.hunger = min(100.0, p.hunger + 42)
            p.hp = min(p.max_hp, p.hp + 15)
            self._add_text(p.x, p.y - 18, "+42 Food +15 HP", C_HUNGER)
            self.audio.play("eat")
        elif p.inv["berries"] > 0 and (p.hunger < 95 or p.thirst < 95):
            p.inv["berries"] -= 1
            p.hunger = min(100.0, p.hunger + 16)
            p.thirst = min(100.0, p.thirst + 8)
            self._add_text(p.x, p.y - 18, "+16 Food", C_HUNGER)
            self.audio.play("eat")
        else:
            self.audio.play("error")

    def _use_bandage(self) -> None:
        p = self.player
        if p.inv["bandage"] > 0 and p.hp < p.max_hp:
            p.inv["bandage"] -= 1
            p.hp = min(p.max_hp, p.hp + 38)
            self._add_text(p.x, p.y - 18, "+38 HP", C_HP)
            self.audio.play("heal")

    def _interact(self) -> None:
        p = self.player
        if self.world.near_water(p.x, p.y):
            p.thirst = min(100.0, p.thirst + 45)
            self._burst(p.x, p.y, C_THIRST, 6, 50)
            self._add_text(p.x, p.y - 18, "+45 Water", C_THIRST)
            self.audio.play("drink")
            return
        fire = self.world.near_fire(p.x, p.y, TILE * 2.2)
        if fire and p.inv["wood"] > 0:
            p.inv["wood"] -= 1
            mult = 1.0 + 0.5 * p.perk_count("pyro")
            self.world.fires[fire] = min(FIRE_FUEL * mult, self.world.fires[fire] + 45 * mult)
            self._add_text(p.x, p.y - 18, "Refueled Fire", C_GOLD)
            self.audio.play("stoke")

    def _cook(self) -> None:
        p = self.player
        if p.inv["raw_meat"] <= 0:
            self._add_text(p.x, p.y - 18, "No raw meat", C_MUTED)
            self.audio.play("error")
            return
        if not self.world.near_fire(p.x, p.y, TILE * 2.5):
            self._add_text(p.x, p.y - 18, "Need lit campfire", C_MUTED)
            self.audio.play("error")
            return
        p.inv["raw_meat"] -= 1
        p.inv["cooked_meat"] += 1
        self._burst(p.x, p.y - 8, C_GOLD, 6, 50)
        self._add_text(p.x, p.y - 18, "Cooked Meat!", C_GOLD)
        self.audio.play("stoke")

    def _craft_spear(self) -> None:
        p = self.player
        if p.spear_tier + 1 >= len(SPEAR_TIERS):
            self._add_text(p.x, p.y - 18, "Max Spear!", C_GOLD)
            return
        nxt = SPEAR_TIERS[p.spear_tier + 1]
        if all(p.inv.get(k, 0) >= v for k, v in nxt["cost"].items()):
            for k, v in nxt["cost"].items():
                p.inv[k] -= v
            p.spear_tier += 1
            self._add_text(p.x, p.y - 22, f"Crafted {nxt['name']}!", C_GOLD)
            self.audio.play("craft")
        else:
            req = ", ".join(f"{v} {k}" for k, v in nxt["cost"].items())
            self._add_text(p.x, p.y - 22, f"Need: {req}", C_MUTED)
            self.audio.play("error")

    def _craft_bandage(self) -> None:
        p = self.player
        if p.inv["berries"] >= 2 and p.inv["wood"] >= 1:
            p.inv["berries"] -= 2
            p.inv["wood"] -= 1
            p.inv["bandage"] += 1
            self._add_text(p.x, p.y - 18, "+1 Bandage", C_HP)
            self.audio.play("craft")
        else:
            self._add_text(p.x, p.y - 18, "Need 2 berries + 1 wood", C_MUTED)
            self.audio.play("error")

    def _place_build(self) -> None:
        p = self.player
        spec = BUILDS[self.build_mode]
        if not all(p.inv.get(k, 0) >= v for k, v in spec["cost"].items()):
            req = ", ".join(f"{v} {k}" for k, v in spec["cost"].items())
            self._add_text(p.x, p.y - 18, f"Need: {req}", C_MUTED)
            self.audio.play("error")
            return
        mx, my = pygame.mouse.get_pos()
        wx = mx + self.cam_x
        wy = my + self.cam_y
        # Clamp placement within 2.5 tiles of player
        dx, dy = wx - p.x, wy - p.y
        dist = math.hypot(dx, dy)
        if dist > TILE * 2.5:
            wx = p.x + dx / dist * TILE * 2.5
            wy = p.y + dy / dist * TILE * 2.5
        tx, ty = int(wx // TILE), int(wy // TILE)
        # Don't place directly on top of player
        if math.hypot((tx + 0.5) * TILE - p.x, (ty + 0.5) * TILE - p.y) < p.r + 10:
            return
        mult = 1.0 + 0.5 * p.perk_count("pyro")
        if self.world.place_object(tx, ty, spec["obj"], fuel_mult=mult):
            for k, v in spec["cost"].items():
                p.inv[k] -= v
            self._burst((tx + 0.5) * TILE, (ty + 0.5) * TILE, C_GOLD, 8, 60)
            self.audio.play("build")
            if spec["obj"] == O_FIRE:
                self.audio.play("stoke")

    # ------------------------------------------------------------ simulation
    def _try_spawn_enemy(self, kind: str, near_player: bool = True) -> None:
        p = self.player
        for _ in range(20):
            if near_player:
                ang = random.uniform(0, TAU)
                dist = random.uniform(420, 640)
                wx = p.x + math.cos(ang) * dist
                wy = p.y + math.sin(ang) * dist
            else:
                wx = random.uniform(10, MAP_W - 10) * TILE
                wy = random.uniform(10, MAP_H - 10) * TILE
            tx, ty = int(wx // TILE), int(wy // TILE)
            if self.world.in_bounds(tx, ty) and self.world.ground[ty][tx] != G_WATER and self.world.obj[ty][tx] == O_NONE:
                self.enemies.append(Enemy.spawn(kind, wx, wy, self.day))
                return

    def update(self, dt: float) -> None:
        p = self.player

        # Day / night cycle
        self.cycle_t += dt
        if self.cycle_t >= CYCLE:
            self.cycle_t -= CYCLE
            self.day += 1
            self.score += 100
            self.brute_spawned_night = False
            self._add_text(p.x, p.y - 30, f"Day {self.day} Survived!", C_GOLD)
        if self.is_night != self.was_night:
            self.was_night = self.is_night
            if self.is_night:
                self.audio.play("night")
                self.audio.play_music("night", 4000)
            else:
                self.audio.play("dawn")
                self.audio.play_music("day", 4000)

        # Mouse aim
        mx, my = pygame.mouse.get_pos()
        p.aim_angle = math.atan2((my + self.cam_y) - p.y, (mx + self.cam_x) - p.x)

        # Movement + sprint
        keys = pygame.key.get_pressed()
        ix = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
        iy = (1 if keys[pygame.K_s] else 0) - (1 if keys[pygame.K_w] else 0)
        sprinting = keys[pygame.K_LSHIFT] and (ix != 0 or iy != 0) and p.stamina > 4.0
        spd = p.speed * (1.42 if sprinting else 1.0)
        if sprinting:
            p.stamina = max(0.0, p.stamina - 24.0 * dt)
        else:
            regen = 16.0 * (1.0 + 0.35 * p.perk_count("stamina"))
            p.stamina = min(p.max_stamina, p.stamina + regen * dt)

        if ix != 0 or iy != 0:
            mag = math.hypot(ix, iy)
            vx = (ix / mag) * spd * dt
            vy = (iy / mag) * spd * dt
            p.x, p.y = self._move_circle(p.x, p.y, vx, vy, p.r)

        # Hold left mouse button to attack
        if pygame.mouse.get_pressed()[0]:
            self._attack()

        # Timers
        p.atk_cd = max(0.0, p.atk_cd - dt)
        p.atk_anim = max(0.0, p.atk_anim - dt)
        p.hurt_timer = max(0.0, p.hurt_timer - dt)
        self.shake = max(0.0, self.shake - 18.0 * dt)

        # Hunger & thirst
        drain_mult = 0.75 ** p.perk_count("metabol")
        p.hunger = max(0.0, p.hunger - 0.85 * drain_mult * dt)
        p.thirst = max(0.0, p.thirst - 1.15 * drain_mult * dt)
        if p.hunger <= 0.0 or p.thirst <= 0.0:
            p.hp -= 3.5 * dt

        # Campfire fuel & warmth heal
        pyro = 1.0 + 0.5 * p.perk_count("pyro")
        for pos in list(self.world.fires.keys()):
            self.world.fires[pos] -= dt
            if self.world.fires[pos] <= 0:
                self.world.remove_object(*pos)
        if self.world.near_fire(p.x, p.y, FIRE_RADIUS * pyro):
            p.hp = min(p.max_hp, p.hp + 2.0 * dt)

        # Enemy spawning
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            if self.is_night:
                self.spawn_timer = max(1.1, 3.6 - 0.25 * self.day)
                if len(self.enemies) < 18 + self.day * 3:
                    pool = ["wolf", "ghoul"]
                    if self.day >= 2:
                        pool.append("spitter")
                    self._try_spawn_enemy(random.choice(pool))
                if self.day % 3 == 0 and not self.brute_spawned_night:
                    self.brute_spawned_night = True
                    self._try_spawn_enemy("brute")
                    self._add_text(p.x, p.y - 36, "A Night Brute approaches!", C_HP)
                    self.audio.play("roar")
            else:
                self.spawn_timer = 6.5
                if sum(1 for e in self.enemies if e.passive) < 8:
                    self._try_spawn_enemy("rabbit")

        # Update enemies
        for e in list(self.enemies):
            e.atk_cd = max(0.0, e.atk_cd - dt)
            e.hit_flash = max(0.0, e.hit_flash - dt)
            dx, dy = p.x - e.x, p.y - e.y
            dist = math.hypot(dx, dy)

            if e.passive:
                if dist < 160:
                    ang = math.atan2(-dy, -dx)
                    spd_e = e.speed * 1.25
                else:
                    e.wander_t -= dt
                    if e.wander_t <= 0:
                        e.wander_t = random.uniform(1.5, 3.5)
                        e.wander_ang = random.uniform(0, TAU)
                    ang = e.wander_ang
                    spd_e = e.speed * 0.45
                mx_e = math.cos(ang) * spd_e * dt + e.vx * dt
                my_e = math.sin(ang) * spd_e * dt + e.vy * dt
                e.x, e.y = self._move_circle(e.x, e.y, mx_e, my_e, e.r)
            else:
                # Hostile AI
                if e.ranged and 130 < dist < 340:
                    if e.atk_cd <= 0:
                        e.atk_cd = 2.0
                        ang = math.atan2(dy, dx)
                        self.projectiles.append(
                            Projectile(e.x, e.y, math.cos(ang) * 240, math.sin(ang) * 240, e.dmg)
                        )
                        self.audio.play("spit", 0.6)
                    mx_e = e.vx * dt
                    my_e = e.vy * dt
                else:
                    ang = math.atan2(dy, dx) if dist > 1 else 0.0
                    mx_e = math.cos(ang) * e.speed * dt + e.vx * dt
                    my_e = math.sin(ang) * e.speed * dt + e.vy * dt

                nx, ny = self._move_circle(e.x, e.y, mx_e, my_e, e.r)
                # Damage wooden walls blocking path
                if abs(nx - e.x) < 0.05 and abs(ny - e.y) < 0.05 and e.atk_cd <= 0:
                    tx = int((e.x + math.cos(math.atan2(dy, dx)) * (e.r + 12)) // TILE)
                    ty = int((e.y + math.sin(math.atan2(dy, dx)) * (e.r + 12)) // TILE)
                    if self.world.in_bounds(tx, ty) and self.world.obj[ty][tx] == O_WALL:
                        e.atk_cd = 0.9
                        whp = self.world.obj_hp.get((tx, ty), 1) - int(e.dmg)
                        self.world.obj_hp[(tx, ty)] = whp
                        self.audio.play("chop", 0.5)
                        if whp <= 0:
                            self.world.remove_object(tx, ty)
                            self.audio.play("break")
                e.x, e.y = nx, ny

                if dist <= p.r + e.r + 4 and e.atk_cd <= 0:
                    e.atk_cd = 0.85
                    self._damage_player(e.dmg)

            e.vx *= 0.84
            e.vy *= 0.84

        # Projectiles
        for pr in list(self.projectiles):
            pr.x += pr.vx * dt
            pr.y += pr.vy * dt
            pr.life -= dt
            if pr.life <= 0 or self.world.is_blocked(pr.x, pr.y, pr.r):
                self.projectiles.remove(pr)
                continue
            if math.hypot(pr.x - p.x, pr.y - p.y) <= pr.r + p.r:
                self._damage_player(pr.dmg)
                self.projectiles.remove(pr)

        # Pickups
        for d in list(self.drops):
            d.life -= dt
            d.bob += dt * 4.0
            if d.life <= 0:
                self.drops.remove(d)
                continue
            dist = math.hypot(p.x - d.x, p.y - d.y)
            if dist < 56:
                d.x += (p.x - d.x) * 8.0 * dt
                d.y += (p.y - d.y) * 8.0 * dt
            if dist < p.r + 12:
                p.inv[d.item] = p.inv.get(d.item, 0) + d.qty
                self._add_text(d.x, d.y - 10, f"+{d.qty} {d.item.replace('_', ' ')}", C_GOLD)
                self.audio.play("pickup", 0.7)
                self.drops.remove(d)

        # Particles & floating texts
        for pt in list(self.particles):
            pt.x += pt.vx * dt
            pt.y += pt.vy * dt
            pt.life -= dt
            if pt.life <= 0:
                self.particles.remove(pt)
        for ft in list(self.texts):
            ft.y -= 24.0 * dt
            ft.life -= dt
            if ft.life <= 0:
                self.texts.remove(ft)

        # Camera smooth follow
        target_cx = p.x - W / 2
        target_cy = p.y - H / 2
        self.cam_x += (target_cx - self.cam_x) * min(1.0, 10.0 * dt)
        self.cam_y += (target_cy - self.cam_y) * min(1.0, 10.0 * dt)

        # Campfire crackle ambience
        amb = 0.0
        for fx, fy in self.world.fires:
            d_f = math.hypot((fx + 0.5) * TILE - p.x, (fy + 0.5) * TILE - p.y)
            amb = max(amb, 1.0 - d_f / 450.0)
        self.audio.set_ambience(amb * 0.7)

        # Death check
        if p.hp <= 0:
            p.hp = 0
            days_total = (self.day - 1) + (self.cycle_t / CYCLE)
            if self.score > self.best.get("score", 0) or days_total > self.best.get("days", 0.0):
                self.best = {
                    "score": max(self.score, self.best.get("score", 0)),
                    "days": round(max(days_total, self.best.get("days", 0.0)), 2),
                }
                _save_best(self.best)
            self.state = "dead"
            self.audio.set_ambience(0)
            self.audio.play_music(None, 800)
            self.audio.play("death")

    def _damage_player(self, dmg: float) -> None:
        p = self.player
        p.hp -= dmg
        p.hurt_timer = 0.18
        self.shake = max(self.shake, 7.0)
        self.audio.play("hurt")
        self._burst(p.x, p.y, C_HP, 8, 95)
        self._add_text(p.x, p.y - 16, f"-{int(dmg)}", C_HP)

    # ------------------------------------------------------------ rendering
    def draw(self) -> None:
        if self.state == "menu":
            self._draw_menu()
            return

        ox = int(self.cam_x + random.uniform(-self.shake, self.shake))
        oy = int(self.cam_y + random.uniform(-self.shake, self.shake))

        self.screen.fill(C_BG)

        # Visible tiles
        tx0 = max(0, ox // TILE)
        ty0 = max(0, oy // TILE)
        tx1 = min(MAP_W - 1, (ox + W) // TILE + 1)
        ty1 = min(MAP_H - 1, (oy + H) // TILE + 1)

        for ty in range(ty0, ty1 + 1):
            sy = ty * TILE - oy
            for tx in range(tx0, tx1 + 1):
                sx = tx * TILE - ox
                self.world.draw_ground_tile(self.screen, tx, ty, sx, sy, self.time)

        # World objects
        for ty in range(ty0, ty1 + 1):
            sy = ty * TILE - oy
            for tx in range(tx0, tx1 + 1):
                obj = self.world.obj[ty][tx]
                if obj != O_NONE:
                    self._draw_object(obj, tx, ty, tx * TILE - ox, sy)

        # Drops
        for d in self.drops:
            sx, sy = int(d.x - ox), int(d.y - oy + math.sin(d.bob) * 3)
            col = {
                "wood": (156, 108, 60),
                "stone": (165, 170, 180),
                "berries": (220, 62, 95),
                "raw_meat": (210, 95, 95),
                "cooked_meat": (186, 118, 62),
                "leather": (148, 96, 56),
            }.get(d.item, C_GOLD)
            pygame.draw.circle(self.screen, col, (sx, sy), 6)
            pygame.draw.circle(self.screen, C_WHITE, (sx, sy), 6, 1)

        # Enemies
        for e in self.enemies:
            sx, sy = int(e.x - ox), int(e.y - oy)
            col = C_WHITE if e.hit_flash > 0 else e.color
            pygame.draw.circle(self.screen, col, (sx, sy), int(e.r))
            pygame.draw.circle(self.screen, (20, 20, 24), (sx, sy), int(e.r), 2)
            if e.hp < e.max_hp:
                bw = int(e.r * 2.2)
                pygame.draw.rect(self.screen, (30, 30, 34), (sx - bw // 2, sy - int(e.r) - 8, bw, 4))
                pygame.draw.rect(self.screen, C_HP, (sx - bw // 2, sy - int(e.r) - 8, int(bw * e.hp / e.max_hp), 4))

        # Projectiles
        for pr in self.projectiles:
            pygame.draw.circle(self.screen, pr.color, (int(pr.x - ox), int(pr.y - oy)), int(pr.r))

        # Player
        p = self.player
        px, py = int(p.x - ox), int(p.y - oy)
        # Spear / attack arc
        spear_len = p.attack_range if p.atk_anim > 0 else 22
        tip_x = px + math.cos(p.aim_angle) * spear_len
        tip_y = py + math.sin(p.aim_angle) * spear_len
        pygame.draw.line(self.screen, (200, 175, 130), (px, py), (tip_x, tip_y), 3)
        pygame.draw.circle(self.screen, (220, 230, 240), (int(tip_x), int(tip_y)), 3)
        if p.atk_anim > 0:
            arc_r = int(p.attack_range)
            pygame.draw.arc(
                self.screen,
                (245, 245, 220),
                (px - arc_r, py - arc_r, arc_r * 2, arc_r * 2),
                -p.aim_angle - 0.65,
                -p.aim_angle + 0.65,
                2,
            )

        p_col = C_HP if p.hurt_timer > 0 else (235, 220, 195)
        pygame.draw.circle(self.screen, p_col, (px, py), int(p.r))
        pygame.draw.circle(self.screen, (25, 28, 34), (px, py), int(p.r), 2)

        # Particles & floating text
        for pt in self.particles:
            pygame.draw.circle(self.screen, pt.color, (int(pt.x - ox), int(pt.y - oy)), max(1, int(pt.size)))
        for ft in self.texts:
            txt = self.font_sm.render(ft.text, True, ft.color)
            self.screen.blit(txt, (int(ft.x - ox - txt.get_width() // 2), int(ft.y - oy)))

        # Night lighting overlay
        self._draw_lighting(ox, oy, px, py)

        # HUD
        self._draw_hud()

        if self.state == "levelup":
            self._draw_levelup()
        elif self.state == "pause":
            self._draw_overlay("PAUSED", ["ESC — Resume", "Q — Main Menu"])
        elif self.state == "dead":
            self._draw_overlay(
                "YOU PERISHED",
                [
                    f"Days Survived: {self.day - 1 + self.cycle_t / CYCLE:.1f}   |   Score: {self.score}",
                    f"Kills: {self.kills}   |   Level: {self.player.level}",
                    f"Best: {self.best['days']:.1f} days / {self.best['score']} pts",
                    "R — New Run     ESC — Main Menu",
                ],
            )

    def _draw_object(self, obj: int, tx: int, ty: int, sx: int, sy: int) -> None:
        cx, cy = sx + TILE // 2, sy + TILE // 2
        if obj == O_TREE:
            pygame.draw.rect(self.screen, (96, 68, 42), (cx - 4, cy + 2, 8, 12))
            pygame.draw.circle(self.screen, (36, 86, 44), (cx, cy - 2), 14)
            pygame.draw.circle(self.screen, (48, 108, 56), (cx - 3, cy - 5), 10)
        elif obj == O_ROCK:
            pygame.draw.polygon(
                self.screen,
                (122, 128, 138),
                [(cx - 12, cy + 8), (cx - 8, cy - 9), (cx + 5, cy - 11), (cx + 12, cy + 4), (cx + 2, cy + 11)],
            )
            pygame.draw.polygon(
                self.screen,
                (150, 156, 166),
                [(cx - 6, cy - 7), (cx + 4, cy - 9), (cx + 8, cy), (cx - 2, cy + 2)],
            )
        elif obj == O_BUSH:
            pygame.draw.circle(self.screen, (44, 96, 48), (cx, cy + 2), 10)
            for bx, by in ((-4, -1), (4, 1), (0, -4)):
                pygame.draw.circle(self.screen, (218, 54, 88), (cx + bx, cy + by), 3)
        elif obj == O_WALL:
            pygame.draw.rect(self.screen, (132, 92, 54), (sx + 2, sy + 2, TILE - 4, TILE - 4), border_radius=3)
            pygame.draw.rect(self.screen, (88, 58, 32), (sx + 2, sy + 2, TILE - 4, TILE - 4), 2, border_radius=3)
        elif obj == O_FIRE:
            pygame.draw.circle(self.screen, (100, 100, 110), (cx, cy + 3), 11, 3)
            flick = math.sin(self.time * 14 + tx) * 2.5
            pygame.draw.circle(self.screen, (240, 110, 32), (cx, int(cy - 1 + flick * 0.4)), 9)
            pygame.draw.circle(self.screen, (255, 215, 90), (cx, int(cy - 3 + flick * 0.6)), 5)

    def _draw_lighting(self, ox: int, oy: int, px: int, py: int) -> None:
        frac = self.cycle_t / CYCLE
        if frac < NIGHT_START - 0.08:
            return
        if frac < NIGHT_START:
            t = (frac - (NIGHT_START - 0.08)) / 0.08
        elif frac > 0.94:
            t = 1.0 - (frac - 0.94) / 0.06
        else:
            t = 1.0
        amb = int(255 - 205 * max(0.0, min(1.0, t)))
        if amb >= 250:
            return

        self.light_mask.fill((amb, amb, min(255, amb + 20)))
        self.light_mask.blit(
            self.player_glow,
            (px - self.player_glow.get_width() // 2, py - self.player_glow.get_height() // 2),
            special_flags=pygame.BLEND_RGB_ADD,
        )
        for tx, ty in self.world.fires:
            fx = int((tx + 0.5) * TILE - ox)
            fy = int((ty + 0.5) * TILE - oy)
            self.light_mask.blit(
                self.fire_glow,
                (fx - self.fire_glow.get_width() // 2, fy - self.fire_glow.get_height() // 2),
                special_flags=pygame.BLEND_RGB_ADD,
            )
        self.screen.blit(self.light_mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def _draw_bar(self, x: int, y: int, w: int, h: int, frac: float, col: tuple[int, int, int], label: str) -> None:
        pygame.draw.rect(self.screen, (24, 28, 34), (x, y, w, h), border_radius=4)
        fill_w = max(0, min(w, int(w * frac)))
        if fill_w > 0:
            pygame.draw.rect(self.screen, col, (x, y, fill_w, h), border_radius=4)
        pygame.draw.rect(self.screen, C_UI_BORDER, (x, y, w, h), 1, border_radius=4)
        txt = self.font_sm.render(label, True, C_WHITE)
        self.screen.blit(txt, (x + 6, y + (h - txt.get_height()) // 2))

    def _draw_hud(self) -> None:
        p = self.player
        # Left status panel
        panel = pygame.Surface((230, 146), pygame.SRCALPHA)
        panel.fill(C_UI_BG)
        self.screen.blit(panel, (12, 12))
        self._draw_bar(22, 22, 210, 20, p.hp / p.max_hp, C_HP, f"HP  {int(p.hp)}/{int(p.max_hp)}")
        self._draw_bar(22, 48, 210, 18, p.hunger / 100.0, C_HUNGER, f"Food  {int(p.hunger)}%")
        self._draw_bar(22, 72, 210, 18, p.thirst / 100.0, C_THIRST, f"Water  {int(p.thirst)}%")
        self._draw_bar(22, 96, 210, 16, p.stamina / p.max_stamina, C_STAMINA, "Stamina")
        self._draw_bar(22, 118, 210, 16, p.xp / p.next_xp, C_XP, f"Lv {p.level}  ({p.xp}/{p.next_xp})")

        # Top center Day / Night banner
        phase = "NIGHT" if self.is_night else "DAY"
        phase_col = (180, 140, 255) if self.is_night else C_GOLD
        banner = self.font_md.render(f"Day {self.day}  •  {phase}  •  Score {self.score}", True, phase_col)
        bx = (W - banner.get_width()) // 2
        bg_b = pygame.Surface((banner.get_width() + 28, 32), pygame.SRCALPHA)
        bg_b.fill(C_UI_BG)
        self.screen.blit(bg_b, (bx - 14, 12))
        self.screen.blit(banner, (bx, 17))

        # Top-right Minimap
        mm_x, mm_y = W - MAP_W - 14, 14
        pygame.draw.rect(self.screen, C_UI_BORDER, (mm_x - 2, mm_y - 2, MAP_W + 4, MAP_H + 4))
        self.screen.blit(self.world.minimap, (mm_x, mm_y))
        ptx, pty = int(p.x // TILE), int(p.y // TILE)
        pygame.draw.circle(self.screen, C_WHITE, (mm_x + ptx, mm_y + pty), 3)

        # Bottom inventory & controls bar
        bar = pygame.Surface((W - 24, 48), pygame.SRCALPHA)
        bar.fill(C_UI_BG)
        self.screen.blit(bar, (12, H - 60))
        inv_str = (
            f"Wood:{p.inv['wood']}  Stone:{p.inv['stone']}  Leather:{p.inv['leather']}  "
            f"Berries:{p.inv['berries']}  Raw:{p.inv['raw_meat']}  Cooked:{p.inv['cooked_meat']}  "
            f"Bandage:{p.inv['bandage']}  |  {SPEAR_TIERS[p.spear_tier]['name']}"
        )
        self.screen.blit(self.font_sm.render(inv_str, True, C_WHITE), (22, H - 52))
        ctrl_str = (
            f"[LMB] Attack/Gather  [RMB] Build:{BUILDS[self.build_mode]['label']} ([Q] Switch)  "
            "[E] Eat  [F] Drink/Fuel  [C] Cook  [H] Bandage  [1] Upgrade Spear  [2] Bandage  [M] Mute"
        )
        self.screen.blit(self.font_sm.render(ctrl_str, True, C_MUTED), (22, H - 32))

    def _draw_levelup(self) -> None:
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 170))
        self.screen.blit(dim, (0, 0))
        title = self.font_lg.render(f"LEVEL {self.player.level}! Choose a Perk (1 / 2 / 3)", True, C_GOLD)
        self.screen.blit(title, ((W - title.get_width()) // 2, 160))

        cw, ch, gap = 280, 170, 28
        start_x = (W - (3 * cw + 2 * gap)) // 2
        for i, perk in enumerate(self.perk_choices):
            rx = start_x + i * (cw + gap)
            ry = 250
            pygame.draw.rect(self.screen, (28, 34, 44), (rx, ry, cw, ch), border_radius=10)
            pygame.draw.rect(self.screen, C_GOLD, (rx, ry, cw, ch), 2, border_radius=10)
            num = self.font_md.render(f"[{i + 1}] {perk['name']}", True, C_GOLD)
            desc = self.font_sm.render(perk["desc"], True, C_WHITE)
            self.screen.blit(num, (rx + 18, ry + 26))
            self.screen.blit(desc, (rx + 18, ry + 78))

    def _draw_overlay(self, title_str: str, lines: list[str]) -> None:
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 175))
        self.screen.blit(dim, (0, 0))
        t = self.font_xl.render(title_str, True, C_WHITE)
        self.screen.blit(t, ((W - t.get_width()) // 2, 220))
        for i, line in enumerate(lines):
            s = self.font_md.render(line, True, C_MUTED if i < len(lines) - 1 else C_GOLD)
            self.screen.blit(s, ((W - s.get_width()) // 2, 310 + i * 34))

    def _draw_menu(self) -> None:
        self.screen.fill((14, 20, 26))
        title = self.font_xl.render("EMBER WILDS", True, C_GOLD)
        sub = self.font_md.render("Top-Down Roguelike Survival", True, C_MUTED)
        self.screen.blit(title, ((W - title.get_width()) // 2, 170))
        self.screen.blit(sub, ((W - sub.get_width()) // 2, 240))

        lines = [
            f"Best Survival: {self.best['days']:.1f} days   |   High Score: {self.best['score']}",
            "",
            "WASD Move  •  Shift Sprint  •  LMB Attack / Gather  •  RMB Place Build",
            "Gather wood, stone & food by day. Light campfires & survive the night!",
            "",
            "Press ENTER or SPACE to Start   •   ESC to Quit",
        ]
        for i, line in enumerate(lines):
            col = C_GOLD if "ENTER" in line else C_WHITE
            s = self.font_md.render(line, True, col)
            self.screen.blit(s, ((W - s.get_width()) // 2, 320 + i * 36))

    # ------------------------------------------------------------ events & loop
    def handle_event(self, ev: pygame.event.Event) -> bool:
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_m:
            self.audio.toggle_mute()
            return True

        if self.state == "menu":
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.new_run()
                    self.state = "play"
                    self.audio.play("select")
                elif ev.key == pygame.K_ESCAPE:
                    return False
        elif self.state == "levelup":
            if ev.type == pygame.KEYDOWN:
                idx = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}.get(ev.key)
                if idx is not None and idx < len(self.perk_choices):
                    self._apply_perk(self.perk_choices[idx])
        elif self.state == "pause":
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.state = "play"
                elif ev.key == pygame.K_q:
                    self.state = "menu"
                    self.audio.set_ambience(0)
        elif self.state == "dead":
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_r:
                    self.new_run()
                    self.state = "play"
                elif ev.key == pygame.K_ESCAPE:
                    self.new_run()
                    self.state = "menu"
        elif self.state == "play":
            if ev.type == pygame.KEYDOWN:
                k = ev.key
                if k == pygame.K_ESCAPE:
                    self.state = "pause"
                elif k == pygame.K_e:
                    self._eat()
                elif k == pygame.K_f:
                    self._interact()
                elif k == pygame.K_c:
                    self._cook()
                elif k == pygame.K_h:
                    self._use_bandage()
                elif k == pygame.K_1:
                    self._craft_spear()
                elif k == pygame.K_2:
                    self._craft_bandage()
                elif k == pygame.K_q:
                    self.build_mode = "wall" if self.build_mode == "campfire" else "campfire"
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                self._place_build()
        return True

    def run(self) -> None:
        running = True
        while running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.time += dt
            for ev in pygame.event.get():
                if not self.handle_event(ev):
                    running = False
            if self.state == "play":
                self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


def main() -> None:
    Game().run()
    sys.exit(0)
