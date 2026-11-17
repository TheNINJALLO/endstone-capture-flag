[Download compatibility release v1.2.4](https://github.com/TheNINJALLO/endstone-capture-flag/releases/tag/v1.2.4).

> Compatibility update **1.2.4** targets **Endstone 0.11.16 / BDS 1.26.65.1**, protocol **2225**, Python **3.11+**. API level remains **0.11**. Keep configuration and player data when replacing the wheel. Earlier acceptance records below describe their original builds; current qualification is tracked in the workspace upgrade report.

<!-- endstone-professional-header:start -->
<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="Endstone Capture the Flag &mdash; A complete Capture the Flag plugin for Endstone servers with physical banner flags">
</p>

<p align="center">
  <a href="https://github.com/TheNINJALLO/endstone-capture-flag/actions/workflows/wheel-release.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/TheNINJALLO/endstone-capture-flag/wheel-release.yml?branch=main&amp;style=for-the-badge&amp;logo=githubactions&amp;logoColor=white&amp;label=Build"></a>
  <a href="https://github.com/TheNINJALLO/endstone-capture-flag/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/TheNINJALLO/endstone-capture-flag?display_name=tag&amp;style=for-the-badge&amp;label=Release"></a>
</p>

<p align="center">
  <img alt="Endstone 0.11.16" src="https://img.shields.io/badge/Endstone-0.11.16-52b7a8?style=flat-square">
  <img alt="API 0.11" src="https://img.shields.io/badge/API-0.11-63b8ff?style=flat-square">
  <img alt="BDS 1.26.65.1" src="https://img.shields.io/badge/BDS-1.26.65.1-8b7dff?style=flat-square">
  <img alt="Python >=3.11" src="https://img.shields.io/badge/Python-%3E=3.11-3776AB?style=flat-square&amp;logo=python&amp;logoColor=white">
</p>

<p align="center">
  <strong>A complete Capture the Flag plugin for Endstone servers with physical banner flags.</strong>
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> &bull;
  <a href="#how-to-use">How to use</a> &bull;
  <a href="#commands-and-permissions">Commands</a> &bull;
  <a href="#install">Install</a> &bull;
  <a href="https://github.com/TheNINJALLO/endstone-capture-flag/releases">Releases</a>
</p>

## Overview

A complete Capture the Flag plugin for Endstone servers with physical banner flags. This release is aligned with Endstone 0.11.14 and Minecraft Bedrock Dedicated Server 1.26.52.3, and is distributed as a Python wheel for direct installation in an Endstone server.

## What it does

- Runs team-based Capture the Flag matches with physical banner flags, team spawns, scoring, and statistics.
- Protects the match lifecycle with explicit start/stop controls and persistent arena configuration.
- Provides both a guided setup GUI and direct commands for precise arena placement.

## How to use

1. Run `/ctf` as an operator and configure each team's flag area, spawn, and flag stand.
2. Use `/ctfstart` after both teams are configured; players then capture the opposing banner and return it to score.
3. Players can inspect the match with `/ctfstats` or leave their team with `/ctfleaveteam`.
4. Use `/ctfstop` before changing an active arena.

## Commands and permissions

| Command / usage | What it does | Access |
|---|---|---|
| `/ctf` | Open CTF configuration menu (GUI) | `ctf.admin` |
| `/ctfstart` | Start the CTF game | `ctf.admin` |
| `/ctfstop` | Stop the CTF game | `ctf.admin` |
| `/ctfsetflag <team> <x1> <y1> <z1> <x2> <y2> <z2>` | Set flag area for a team | `ctf.admin` |
| `/ctfsetspawn <team>` | Set spawn point for a team | `ctf.admin` |
| `/ctfsetflagstand <team>` | Set flag stand location (where banner spawns) | `ctf.admin` |
| `/ctfstats` | Show CTF game statistics | `ctf.stats` |
| `/ctfleaveteam` | Leave your current team | `ctf.leaveteam` |

## Compatibility

| Component | Supported version |
|---|---|
| Endstone | `0.11.14` |
| Endstone API | `0.11` |
| Bedrock Dedicated Server | `1.26.52.3` |
| Python | `>=3.11` |
| Plugin release | `v1.2.3` |

## Install

Download the wheel from the matching GitHub release:

```bash
gh release download v1.2.4 --repo TheNINJALLO/endstone-capture-flag --pattern "*.whl"
```

Copy the downloaded wheel into the server's `plugins/` directory, remove any older wheel for the same plugin, and restart Endstone.

> [!IMPORTANT]
> Use Endstone `0.11.14` with BDS `1.26.52.3`. Back up worlds and plugin data before upgrading a production server.

## Configuration and secrets

Runtime databases, logs, local `.env` files, server directories, and root `config.toml` files are excluded from source releases. When an example configuration is provided, copy it locally and keep live tokens, passwords, webhook URLs, and server identifiers out of Git.

## Release automation

Every `v*` tag runs [the wheel release workflow](.github/workflows/wheel-release.yml), builds the package in a clean GitHub runner, stores the wheel as a workflow artifact, and attaches it to the matching GitHub release.
<!-- endstone-professional-header:end -->

---

## Project guide

A complete, immersive Capture the Flag plugin for Endstone 0.11.9+ servers featuring **physical banner flags** and an **intuitive GUI configuration system**!

## ⭐ NEW: Interactive GUI Configuration!

Configure everything with a single command - no need to memorize complex syntax!

```
/ctf
```

Opens a beautiful interactive menu where you can:
- ✨ Set up teams with one click (Quick Setup)
- 🎯 Configure flag areas, spawns, and flag stands
- ⚙️ Adjust game settings with sliders
- 📊 View real-time configuration status
- 🎮 Start/stop games with confirmation

**See [GUI_GUIDE.md](GUI_GUIDE.md) for complete GUI documentation!**

## 🎮 Features

### Physical Banner Flags
- **Red and Blue banner blocks** serve as team flags
- **Break enemy banners** to capture their flag
- Flags appear as **physical items in your inventory** with custom names
- **Cannot drop flags** - you must capture them or be eliminated
- Flags automatically **return to base after 5 seconds** if dropped

### Team System
- Join teams by standing in flag areas
- Color-coded team names and messages
- Team spawn points with auto-respawn
- Expandable to support more teams

### Game Mechanics
- **Low health auto-respawn**: When health drops below 6 (3 hearts), automatically respawn at team spawn with full health
- **Carved pumpkin mechanic**: Placing a carved pumpkin on your head triggers respawn
- **Flag carrier protection**: 25% damage reduction while carrying a flag
- **Area-based capture zones**: Return flags to your team's flag area to score
- **Timed games**: Configurable game duration with countdown warnings

### Scoring & Display
- Live scoreboard showing team scores
- Configurable points to win (default: 3)
- Real-time flag status display
- Epic victory announcements

## 📁 Installation

### File Structure
```
endstone-capture-flag/
├── pyproject.toml
└── src/
    └── endstone_capture_flag/
        ├── __init__.py
        └── capture_flag.py
```

### Build & Install

**Development Mode:**
```bash
cd endstone-capture-flag
pip install -e .
```

**Production Build:**
```bash
pip install build
python -m build --wheel
cp dist/endstone_capture_flag-1.0.0-py3-none-any.whl /path/to/server/plugins/
```

## 🎯 Setup Guide

### Method 1: GUI Setup (Recommended) ⭐

The easiest way to configure your CTF game!

**1. Open the Configuration Menu**
```
/ctf
```

**2. Quick Setup (Fastest)**
- Click "Setup Team" → Choose team → "Quick Setup"
- Adjust radius slider (default: 10 blocks)
- Submit - Done in seconds!
- Repeat for other team

**3. Start Game**
- Click "Start Game" from main menu
- Confirm and play!

See **[GUI_GUIDE.md](GUI_GUIDE.md)** for detailed GUI documentation.

---

### Method 2: Command-Line Setup (Advanced)

For precise control or scripting, use commands:

### 1. Define Team Flag Areas
These are the zones where players join teams and where flags must be captured:

```
/ctfsetflag red -50 64 -50 -40 70 -40
/ctfsetflag blue 40 64 40 50 70 50
```

### 2. Set Team Spawn Points
Stand at the desired spawn location and run:

```
/ctfsetspawn red
/ctfsetspawn blue
```

### 3. Set Flag Stand Locations
**This is where the physical banner blocks will appear!** Stand at the exact block where you want the banner to spawn:

```
/ctfsetflagstand red
/ctfsetflagstand blue
```

💡 **Tip**: Place the flag stand in the center of your flag area for easy visibility!

### 4. Start the Game

```
/ctfstart
```

## 🕹️ How to Play

### For Players

1. **Join a Team**
   - Walk into your team's flag area during the game
   - You'll be teleported to your team's spawn point

2. **Capture the Flag**
   - Run to the enemy's flag area
   - **Break their banner block** to pick up their flag
   - The flag will appear as an item in your inventory

3. **Score Points**
   - Carry the enemy flag back to **your team's flag area**
   - Enter your flag area to score a point!
   - First team to reach the target score wins!

4. **Defend Your Flag**
   - Protect your team's banner from enemy players
   - You cannot break or move your own team's flag

### Game Rules

- **Cannot drop flags**: You must capture them or be eliminated
- **Low health respawn**: Below 3 hearts = automatic respawn at base
- **Carved pumpkin respawn**: Putting on a carved pumpkin helmet respawns you
- **Flag protection**: Flag carriers take 25% less damage
- **Flag return**: Dropped flags return to base after 5 seconds
- **No building in flag areas**: Protected zones during games

## 🎮 Commands

### Admin Commands (Operator Only)

| Command | Description | Usage |
|---------|-------------|-------|
| `/ctf` | **Open GUI configuration menu** ⭐ | `/ctf` |
| `/ctfstart` | Start the CTF game | `/ctfstart` |
| `/ctfstop` | Stop the current game | `/ctfstop` |
| `/ctfsetflag <team>` | Set team's flag capture area | `/ctfsetflag red -50 64 -50 -40 70 -40` |
| `/ctfsetspawn <team>` | Set team's spawn point | `/ctfsetspawn red` |
| `/ctfsetflagstand <team>` | Set where team's banner spawns | `/ctfsetflagstand red` |

### Player Commands

| Command | Description |
|---------|-------------|
| `/ctfstats` | View current game statistics |
| `/ctfleaveteam` | Leave your current team |

## ⚙️ Configuration

The plugin creates `plugins/capture-flag/config.json` on first run:

```json
{
    "points_to_win": 3,
    "game_time_seconds": 600,
    "low_health_threshold": 6,
    "respawn_delay_ticks": 60,
    "teams": {
        "red": {
            "display_name": "Red Team",
            "color": "RED",
            "banner_color": "red",
            "flag_area": null,
            "spawn": null,
            "flag_stand": null
        },
        "blue": {
            "display_name": "Blue Team",
            "color": "BLUE",
            "banner_color": "blue",
            "flag_area": null,
            "spawn": null,
            "flag_stand": null
        }
    }
}
```

### Configuration Options

- **points_to_win**: Number of captures needed to win (default: 3)
- **game_time_seconds**: Game duration in seconds (default: 600 = 10 minutes)
- **low_health_threshold**: Health level for auto-respawn (default: 6 = 3 hearts)
- **respawn_delay_ticks**: Delay before respawn in ticks (default: 60 = 3 seconds)
- **banner_color**: Banner color for each team's flag (red, blue, etc.)

### Adding More Teams

Want green, yellow, or other teams? Just add them to config:

```json
"green": {
    "display_name": "Green Team",
    "color": "GREEN",
    "banner_color": "lime",
    "flag_area": null,
    "spawn": null,
    "flag_stand": null
}
```

Available banner colors: `white`, `orange`, `magenta`, `light_blue`, `yellow`, `lime`, `pink`, `gray`, `light_gray`, `cyan`, `purple`, `blue`, `brown`, `green`, `red`, `black`

## 🎨 Physical Banner Flag System

### How It Works

1. **Banner Blocks as Flags**
   - Each team has a colored banner block at their flag stand
   - Red team = Red banner (`minecraft:red_banner`)
   - Blue team = Blue banner (`minecraft:blue_banner`)

2. **Breaking Banners**
   - Players **break** enemy banner blocks to pick up the flag
   - The break event is intercepted by the plugin
   - Banner automatically becomes an inventory item

3. **Flag Items**
   - Appear in inventory with custom name and lore
   - Example: `§c§lRED FLAG` with description `§cReturn to your base to score!`
   - Cannot be dropped from inventory

4. **Flag Return**
   - When a flag carrier dies or respawns, flag is "dropped"
   - After 5 seconds, the banner block respawns at the flag stand
   - Server announces flag return to all players

5. **Capturing Flags**
   - Carry enemy flag into your team's flag area
   - Plugin detects you're in the capture zone
   - Point is awarded, enemy flag returns to their base

## 🔧 Technical Details

### Events Used
- `BlockBreakEvent`: Detect flag capture from banner breaking
- `PlayerMoveEvent`: Detect team joining and flag capture zones
- `PlayerDeathEvent`: Handle flag drops on death
- `PlayerDropItemEvent`: Prevent manual flag dropping
- `ActorDamageEvent`: Implement flag carrier damage reduction
- `PlayerInteractEvent`: Detect carved pumpkin placement

### Scheduled Tasks
- **Game Timer**: Runs every second (20 ticks) to update countdown
- **Health Monitor**: Runs every 2 seconds (40 ticks) to check player health

### Banner Block Manipulation
The plugin directly manipulates blocks in the world:
```python
# Place banner
block.type = f"minecraft:{team.banner_color}_banner"

# Remove banner
block.type = "minecraft:air"
```

## 🎯 Pro Tips

### For Server Admins
1. **Flag Stand Placement**: Place flag stands on elevated blocks or pedestals for visibility
2. **Area Balance**: Make flag areas and spawn points equal distance apart
3. **Protection**: Flag areas are protected from building during games
4. **Testing**: Test with `/ctfstats` to see flag status before starting official games

### For Players
1. **Teamwork**: Coordinate with teammates - some attack, some defend
2. **Timing**: Wait until enemies are distracted to grab their flag
3. **Health Management**: Keep health above 3 hearts to avoid auto-respawn
4. **Flag Return**: If a teammate drops the flag, let it return naturally (5s)
5. **Carrier Protection**: Flag carriers take less damage - use this strategically!

## 🐛 Troubleshooting

**Banner doesn't appear at flag stand**
- Ensure you set the flag stand location: `/ctfsetflagstand <team>`
- Check that the block at that location is air or replaceable
- Try restarting the game

**Players can't break banners**
- Make sure players are on a team (stand in flag area)
- Verify it's the enemy team's banner (can't break your own)
- Check that the banner is at the exact flag stand coordinates

**Flag not scoring**
- Ensure you're in YOUR team's flag area (not enemy's)
- Verify you're actually carrying a flag (check inventory)
- Check scoreboard to confirm game is active

## 📝 Requirements

- **Endstone**: Version 0.11.9 or higher
- **Python**: Version 3.9 or higher
- **Minecraft Bedrock**: Compatible server version

## 📄 License

MIT License - Feel free to modify and distribute!

## 🤝 Contributing

Found a bug? Have an idea? Contributions welcome!

## 🎉 Credits

Built with Endstone 0.11 API for Minecraft Bedrock Edition servers.
