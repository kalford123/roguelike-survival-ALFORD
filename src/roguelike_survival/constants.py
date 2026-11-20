"""Game constants, palettes, enemy definitions, and roguelike perks."""

import math
import os

W, H = 1280, 720
TILE = 32
MAP_W = MAP_H = 120
FPS = 60
TAU = math.tau

CYCLE = 140.0       # seconds per full day + night
NIGHT_START = 0.60  # fraction of cycle when night begins
FIRE_RADIUS = 4.0 * TILE
FIRE_FUEL = 120.0
WALL_HP = 65

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "highscore.json")

# Ground tile types
G_GRASS, G_SAND, G_WATER = 0, 1, 2

# World object types
O_NONE, O_TREE, O_ROCK, O_BUSH, O_WALL, O_FIRE = range(6)
SOLID_OBJ = {O_TREE, O_ROCK, O_WALL, O_FIRE}
OBJ_HP = {O_TREE: 3, O_ROCK: 5, O_BUSH: 1, O_WALL: WALL_HP}

BUILDS = {
    "campfire": {"cost": {"wood": 4, "stone": 3}, "obj": O_FIRE, "label": "Campfire"},
    "wall": {"cost": {"wood": 2}, "obj": O_WALL, "label": "Wood Wall"},
}

SPEAR_TIERS = [
    {"name": "Bare Hands", "dmg": 8, "range": 38, "cost": {}},
    {"name": "Sharp Stick", "dmg": 15, "range": 48, "cost": {"wood": 4}},
    {"name": "Stone Spear", "dmg": 24, "range": 54, "cost": {"wood": 5, "stone": 4}},
    {"name": "Flint Spear", "dmg": 34, "range": 58, "cost": {"wood": 6, "stone": 8}},
    {"name": "Bone Spear", "dmg": 46, "range": 62, "cost": {"wood": 8, "stone": 10, "leather": 4}},
    {"name": "Obsidian Spear", "dmg": 62, "range": 68, "cost": {"wood": 12, "stone": 16, "leather": 6}},
]

ENEMY_TYPES = {
    "rabbit": {"hp": 12, "speed": 130, "dmg": 0, "r": 8, "color": (210, 190, 160), "xp": 2, "passive": True},
    "wolf": {"hp": 28, "speed": 155, "dmg": 9, "r": 11, "color": (135, 140, 155), "xp": 5},
    "ghoul": {"hp": 58, "speed": 85, "dmg": 15, "r": 13, "color": (95, 145, 95), "xp": 8},
    "spitter": {"hp": 34, "speed": 92, "dmg": 11, "r": 11, "color": (170, 90, 180), "xp": 8, "ranged": True},
    "brute": {"hp": 260, "speed": 74, "dmg": 28, "r": 21, "color": (180, 60, 50), "xp": 45},
}

PERKS = [
    {"id": "swift", "name": "Swift Foot", "desc": "+15% movement speed"},
    {"id": "might", "name": "Heavy Strike", "desc": "+25% melee damage"},
    {"id": "iron", "name": "Iron Skin", "desc": "+25 max HP & heal 25"},
    {"id": "reach", "name": "Long Reach", "desc": "+18% spear attack range"},
    {"id": "forager", "name": "Forager", "desc": "+1 bonus resource on harvest"},
    {"id": "stamina", "name": "Endurance", "desc": "+35% stamina regen & +25 max"},
    {"id": "vampire", "name": "Bloodlust", "desc": "Heal 4 HP on enemy kill"},
    {"id": "pyro", "name": "Pyromancer", "desc": "Campfires burn 50% longer & wider"},
    {"id": "metabol", "name": "Efficient", "desc": "Hunger & thirst drain 25% slower"},
    {"id": "quick", "name": "Quick Hands", "desc": "+20% attack speed"},
]

# Colors
C_BG = (14, 18, 22)
C_WATER = (34, 88, 132)
C_WATER_DEEP = (25, 68, 108)
C_SAND = (206, 188, 134)
C_GRASS_A = (62, 118, 64)
C_GRASS_B = (54, 106, 58)
C_UI_BG = (18, 22, 28, 210)
C_UI_BORDER = (75, 85, 100)
C_WHITE = (240, 244, 248)
C_MUTED = (160, 170, 182)
C_GOLD = (242, 198, 72)
C_HP = (214, 68, 68)
C_HUNGER = (224, 146, 54)
C_THIRST = (68, 164, 226)
C_STAMINA = (96, 206, 128)
C_XP = (168, 112, 232)
