# Ember Wilds

A top-down roguelike survival game built with pygame-ce.

```sh
uv run roguelike-survival
```

Each run makes a new island. Gather resources, keep your hunger and thirst up, build campfires, and get through the nights. Each level-up gives you a choice of 3 random perks. When you die, the run is over.

## Controls

| Key | Action |
| --- | --- |
| WASD / arrows | Move (Shift to sprint) |
| Left mouse (hold) | Attack, and harvest the tile under the cursor (trees, rocks, berry bushes) |
| Right mouse | Place the selected building |
| Q | Switch between building a campfire and a wall |
| E | Eat (uses cooked meat first, then berries, then raw meat) |
| F | Drink at water, or add wood to a nearby fire |
| C | Cook raw meat next to a campfire |
| 1 / 2 | Upgrade your spear / craft a bandage |
| H | Use a bandage |
| M | Mute / unmute sound |
| Esc | Pause |

## Sound

The sound effects and music are generated in code with numpy when the game starts, so there are no audio files. There is a calm major-key track for the day and a darker minor-key track for the night, and the game crossfades between them at dusk and dawn. You hear a crackle when you're near a campfire.

## Tips

- Campfires keep enemies back, heal you, and light up the dark. They burn out, so feed them wood.
- Walls block enemies, but enemies can break them.
- A Brute shows up every third night. It ignores fire.
- Your high score is saved to `~/.ember_wilds_highscore.json`.
