"""Entities: Player, Enemies, Projectiles, Drops, Particles, FloatingText."""

import math
import random
from dataclasses import dataclass, field

from .constants import ENEMY_TYPES, SPEAR_TIERS


@dataclass
class Player:
    x: float
    y: float
    r: float = 12.0
    hp: float = 100.0
    max_hp: float = 100.0
    hunger: float = 100.0
    thirst: float = 100.0
    stamina: float = 100.0
    max_stamina: float = 100.0
    base_speed: float = 185.0
    aim_angle: float = 0.0
    spear_tier: int = 0
    xp: int = 0
    level: int = 1
    next_xp: int = 20
    atk_cd: float = 0.0
    atk_anim: float = 0.0
    hurt_timer: float = 0.0
    inv: dict[str, int] = field(
        default_factory=lambda: {
            "wood": 2,
            "stone": 0,
            "berries": 2,
            "raw_meat": 0,
            "cooked_meat": 1,
            "leather": 0,
            "bandage": 1,
        }
    )
    perks: list[str] = field(default_factory=list)

    def perk_count(self, pid: str) -> int:
        return self.perks.count(pid)

    @property
    def speed(self) -> float:
        return self.base_speed * (1.0 + 0.15 * self.perk_count("swift"))

    @property
    def attack_dmg(self) -> float:
        base = SPEAR_TIERS[self.spear_tier]["dmg"]
        return base * (1.0 + 0.25 * self.perk_count("might"))

    @property
    def attack_range(self) -> float:
        base = SPEAR_TIERS[self.spear_tier]["range"]
        return base * (1.0 + 0.18 * self.perk_count("reach"))

    @property
    def attack_cooldown(self) -> float:
        return 0.34 / (1.0 + 0.20 * self.perk_count("quick"))


@dataclass
class Enemy:
    kind: str
    x: float
    y: float
    hp: float
    max_hp: float
    speed: float
    dmg: float
    r: float
    color: tuple[int, int, int]
    xp: int
    passive: bool = False
    ranged: bool = False
    vx: float = 0.0
    vy: float = 0.0
    atk_cd: float = 0.0
    wander_t: float = 0.0
    wander_ang: float = 0.0
    hit_flash: float = 0.0

    @classmethod
    def spawn(cls, kind: str, x: float, y: float, day: int) -> "Enemy":
        spec = ENEMY_TYPES[kind]
        scale = 1.0 + 0.12 * max(0, day - 1)
        hp = spec["hp"] * scale
        return cls(
            kind=kind,
            x=x,
            y=y,
            hp=hp,
            max_hp=hp,
            speed=spec["speed"],
            dmg=spec["dmg"] * (1.0 + 0.08 * max(0, day - 1)),
            r=spec["r"],
            color=spec["color"],
            xp=spec["xp"],
            passive=spec.get("passive", False),
            ranged=spec.get("ranged", False),
            wander_ang=random.uniform(0, math.tau),
        )


@dataclass
class Projectile:
    x: float
    y: float
    vx: float
    vy: float
    dmg: float
    life: float = 2.2
    r: float = 5.0
    color: tuple[int, int, int] = (200, 90, 220)


@dataclass
class Drop:
    x: float
    y: float
    item: str
    qty: int = 1
    life: float = 45.0
    bob: float = field(default_factory=lambda: random.uniform(0, math.tau))


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    life: float
    max_life: float
    size: float = 3.0


@dataclass
class FloatingText:
    x: float
    y: float
    text: str
    color: tuple[int, int, int]
    life: float = 0.9
