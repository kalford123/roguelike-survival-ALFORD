# Ember Wilds — Implementation Walkthrough

- **Package**: `roguelike_survival` (`uv` project with `pygame-ce>=2.5.8`)
- **Entry point**: `uv run roguelike-survival` (`roguelike_survival:main`)

## Modules
- `src/roguelike_survival/constants.py`: Display, map, day/night cycle, spear tiers, enemy types, perks, and color palette.
- `src/roguelike_survival/world.py`: Fractal value-noise island generator (`World`), collision queries, water/fire proximity checks, and minimap surface.
- `src/roguelike_survival/entities.py`: Dataclasses for `Player`, `Enemy`, `Projectile`, `Drop`, `Particle`, and `FloatingText`.
- `src/roguelike_survival/game.py`: `Game` state machine (`menu`, `play`, `levelup`, `pause`, `dead`), survival stats, crafting/building, night lighting overlay, and HUD.
- `src/roguelike_survival/__init__.py`: Exports `Game` and `main`.
