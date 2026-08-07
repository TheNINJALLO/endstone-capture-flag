"""
Endstone Capture the Flag Plugin
Complete CTF game implementation with physical banner flags, team management, and scoring
"""

from endstone.plugin import Plugin
from endstone.command import CommandSender
from endstone import ColorFormat, Player
from endstone.event import (
    event_handler,
    PlayerJoinEvent,
    PlayerQuitEvent,
    PlayerDeathEvent,
    PlayerRespawnEvent,
    PlayerMoveEvent,
    BlockBreakEvent,
    PlayerDropItemEvent,
    ActorDamageEvent,
    BlockPlaceEvent,
    PlayerInteractEvent
)
from endstone.scoreboard import DisplaySlot, Criteria, ObjectiveSortOrder
try:
    from endstone.scoreboard import RenderType
    HAS_RENDER_TYPE = True
except ImportError:
    HAS_RENDER_TYPE = False
from endstone.form import ActionForm, ModalForm, MessageForm, Dropdown, Label, TextInput, Slider, Toggle
from endstone.level import Location
from endstone.inventory import ItemStack
import json
from typing import Dict, Optional, Set, List


class Area:
    """Represents a 3D rectangular area in the game world"""

    def __init__(self, dimension_name: str, min_x: float, min_y: float, min_z: float,
                 max_x: float, max_y: float, max_z: float):
        self.dimension_name = dimension_name
        self.min_x = min(min_x, max_x)
        self.min_y = min(min_y, max_y)
        self.min_z = min(min_z, max_z)
        self.max_x = max(min_x, max_x)
        self.max_y = max(min_y, max_y)
        self.max_z = max(min_z, max_z)

    def contains(self, location) -> bool:
        """Check if a location is within this area"""
        if location.dimension.name != self.dimension_name:
            return False
        return (self.min_x <= location.x <= self.max_x and
                self.min_y <= location.y <= self.max_y and
                self.min_z <= location.z <= self.max_z)

    def to_dict(self) -> dict:
        """Convert area to dictionary for config storage"""
        return {
            "dimension": self.dimension_name,
            "min_x": self.min_x,
            "min_y": self.min_y,
            "min_z": self.min_z,
            "max_x": self.max_x,
            "max_y": self.max_y,
            "max_z": self.max_z
        }

    @classmethod
    def from_dict(cls, data: dict):
        """Create area from dictionary"""
        return cls(
            data["dimension"],
            data["min_x"], data["min_y"], data["min_z"],
            data["max_x"], data["max_y"], data["max_z"]
        )


class TeamData:
    """Stores data for a CTF team"""

    def __init__(self, name: str, color_format: str, banner_color: str):
        self.name = name
        self.color_format = color_format
        self.banner_color = banner_color  # e.g., "red", "blue"
        self.score = 0
        self.members: Set[str] = set()  # Player UUIDs
        self.flag_area: Optional[Area] = None
        self.spawn_location: Optional[Location] = None
        self.flag_stand_location: Optional[Location] = None  # Where banner is placed
        self.flag_at_base: bool = True  # Is flag currently at base?


class CaptureFlagPlugin(Plugin):
    """Main CTF Plugin class"""

    api_version = "0.11"
    description = "Complete Capture the Flag game with physical banner flags"
    authors = ["CTF Developer"]
    website = "https://endstone.dev"

    # Define commands
    commands = {
        "ctf": {
            "description": "Open CTF configuration menu (GUI)",
            "usages": ["/ctf"],
            "permissions": ["ctf.admin"]
        },
        "ctfstart": {
            "description": "Start the CTF game",
            "usages": ["/ctfstart"],
            "permissions": ["ctf.admin"]
        },
        "ctfstop": {
            "description": "Stop the CTF game",
            "usages": ["/ctfstop"],
            "permissions": ["ctf.admin"]
        },
        "ctfsetflag": {
            "description": "Set flag area for a team",
            "usages": ["/ctfsetflag <team> <x1> <y1> <z1> <x2> <y2> <z2>"],
            "permissions": ["ctf.admin"]
        },
        "ctfsetspawn": {
            "description": "Set spawn point for a team",
            "usages": ["/ctfsetspawn <team>"],
            "permissions": ["ctf.admin"]
        },
        "ctfsetflagstand": {
            "description": "Set flag stand location (where banner spawns)",
            "usages": ["/ctfsetflagstand <team>"],
            "permissions": ["ctf.admin"]
        },
        "ctfstats": {
            "description": "Show CTF game statistics",
            "usages": ["/ctfstats"],
            "permissions": ["ctf.stats"]
        },
        "ctfleaveteam": {
            "description": "Leave your current team",
            "usages": ["/ctfleaveteam"],
            "permissions": ["ctf.leaveteam"]
        }
    }

    # Define permissions
    permissions = {
        "ctf.admin": {
            "description": "Allows access to CTF admin commands",
            "default": "op"
        },
        "ctf.stats": {
            "description": "Allows viewing CTF statistics",
            "default": True
        },
        "ctf.leaveteam": {
            "description": "Allows leaving a team",
            "default": True
        }
    }

    def __init__(self):
        super().__init__()
        # Game state
        self.game_active = False
        self.game_time_remaining = 0

        # Teams
        self.teams: Dict[str, TeamData] = {}

        # Player tracking
        self.player_teams: Dict[str, str] = {}  # UUID -> team name
        self.players_with_flag: Set[str] = set()  # Player UUIDs with enemy flags
        self.player_flag_team: Dict[str, str] = {}  # UUID -> which team's flag they carry

        # Tasks
        self.game_timer_task = None
        self.health_monitor_task = None

        # Scoreboard
        self.ctf_scoreboard = None
        self.score_objective = None

        # Config
        self.config_data = {}

    def on_load(self):
        """Called when plugin is loaded"""
        self.logger.info(f"{ColorFormat.AQUA}Loading CTF Plugin...{ColorFormat.RESET}")
        self.load_config()

    def on_enable(self):
        """Called when plugin is enabled"""
        self.logger.info(f"{ColorFormat.GREEN}CTF Plugin Enabled!{ColorFormat.RESET}")

        # Initialize teams now that server.level is available
        self.initialize_teams()

        # Register event listeners
        self.register_events(self)

        # Clean up any stale CTF scoreboard objective left over from previous sessions
        try:
            scoreboard = self.server.scoreboard
            existing = scoreboard.get_objective("ctf_scores")
            if existing:
                existing.unregister()
                self.logger.info("Cleaned up stale CTF objective from scoreboard")
        except Exception as e:
            self.logger.warning(f"Failed to clean up stale CTF objective: {e}")

    def on_disable(self):
        """Called when plugin is disabled"""
        self.logger.info(f"{ColorFormat.YELLOW}CTF Plugin Disabled!{ColorFormat.RESET}")
        self.stop_game()
        self.save_config()

    def on_command(self, sender: CommandSender, command, args: list[str]) -> bool:
        """Handle all commands"""
        if command.name == "ctf":
            return self.cmd_ctf_menu(sender, command, args)
        elif command.name == "ctfstart":
            return self.cmd_start_game(sender, command, args)
        elif command.name == "ctfstop":
            return self.cmd_stop_game(sender, command, args)
        elif command.name == "ctfsetflag":
            return self.cmd_set_flag_area(sender, command, args)
        elif command.name == "ctfsetspawn":
            return self.cmd_set_spawn(sender, command, args)
        elif command.name == "ctfsetflagstand":
            return self.cmd_set_flag_stand(sender, command, args)
        elif command.name == "ctfstats":
            return self.cmd_show_stats(sender, command, args)
        elif command.name == "ctfleaveteam":
            return self.cmd_leave_team(sender, command, args)
        return False

    # ==================== Configuration Management ====================

    def load_config(self):
        """Load configuration from file"""
        try:
            self.logger.info(f"Data folder: {self.data_folder}")
            config_path = self.data_folder / "config.json"
            self.logger.info(f"Config path: {config_path}")

            if config_path.exists():
                try:
                    with open(config_path, 'r', encoding='utf-8') as f:
                        self.config_data = json.load(f)
                    self.logger.info("Configuration loaded successfully")
                except Exception as e:
                    self.logger.error(f"Failed to load config: {e}")
                    self.create_default_config()
            else:
                self.create_default_config()
        except Exception as e:
            self.logger.error(f"Error in load_config: {e}")
            import traceback
            self.logger.error(traceback.format_exc())

    def create_default_config(self):
        """Create default configuration"""
        self.config_data = {
            "points_to_win": 3,
            "game_time_seconds": 600,
            "low_health_threshold": 6,
            "respawn_delay_ticks": 60,
            "teams": {
                "red": {
                    "display_name": "Red Team",
                    "color": "RED",
                    "banner_color": "red",
                    "flag_area": None,
                    "spawn": None,
                    "flag_stand": None
                },
                "blue": {
                    "display_name": "Blue Team",
                    "color": "BLUE",
                    "banner_color": "blue",
                    "flag_area": None,
                    "spawn": None,
                    "flag_stand": None
                }
            }
        }
        self.save_config()
        self.logger.info("Default configuration created")

    def save_config(self):
        """Save configuration to file"""
        try:
            # Ensure data folder exists
            self.data_folder.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"Data folder: {self.data_folder}")

            # Update team data in config
            for team_name, team in self.teams.items():
                if team_name in self.config_data["teams"]:
                    if team.flag_area:
                        self.config_data["teams"][team_name]["flag_area"] = team.flag_area.to_dict()
                    if team.spawn_location:
                        self.config_data["teams"][team_name]["spawn"] = {
                            "dimension": team.spawn_location.dimension.name,
                            "x": team.spawn_location.x,
                            "y": team.spawn_location.y,
                            "z": team.spawn_location.z,
                            "pitch": team.spawn_location.pitch,
                            "yaw": team.spawn_location.yaw
                        }
                    if team.flag_stand_location:
                        self.config_data["teams"][team_name]["flag_stand"] = {
                            "dimension": team.flag_stand_location.dimension.name,
                            "x": team.flag_stand_location.x,
                            "y": team.flag_stand_location.y,
                            "z": team.flag_stand_location.z
                        }

            config_path = self.data_folder / "config.json"
            self.logger.info(f"Saving config to: {config_path}")

            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(self.config_data, f, indent=4)

            self.logger.info(f"Config saved successfully!")
        except Exception as e:
            self.logger.error(f"Failed to save config: {e}")
            import traceback
            self.logger.error(traceback.format_exc())

    def initialize_teams(self):
        """Initialize teams from configuration"""
        teams_config = self.config_data.get("teams", {})

        for team_id, team_config in teams_config.items():
            color_name = team_config.get("color", "WHITE")
            color_format = getattr(ColorFormat, color_name, ColorFormat.WHITE)
            banner_color = team_config.get("banner_color", team_id)

            team = TeamData(team_id, color_format, banner_color)

            # Load flag area if configured
            if team_config.get("flag_area"):
                team.flag_area = Area.from_dict(team_config["flag_area"])

            # Load spawn location if configured
            if team_config.get("spawn") and self.server.level:
                spawn_data = team_config["spawn"]
                dimension = self.server.level.get_dimension(spawn_data["dimension"])
                if dimension:
                    team.spawn_location = Location(
                        dimension,
                        spawn_data["x"], spawn_data["y"], spawn_data["z"],
                        spawn_data.get("pitch", 0), spawn_data.get("yaw", 0)
                    )

            # Load flag stand location if configured
            if team_config.get("flag_stand") and self.server.level:
                stand_data = team_config["flag_stand"]
                dimension = self.server.level.get_dimension(stand_data["dimension"])
                if dimension:
                    team.flag_stand_location = Location(
                        dimension,
                        stand_data["x"], stand_data["y"], stand_data["z"]
                    )

            self.teams[team_id] = team

    # ==================== Scoreboard Management ====================

    def setup_scoreboard(self):
        """Add the CTF objective to the existing server scoreboard.
        
        Uses the server's existing scoreboard instead of creating a new one
        so that other objectives (e.g. Money) are preserved.
        """
        try:
            # Use the server's existing scoreboard to preserve other objectives
            self.ctf_scoreboard = self.server.scoreboard

            # Remove stale CTF objective from a previous session if it exists
            existing = self.ctf_scoreboard.get_objective("ctf_scores")
            if existing:
                existing.unregister()

            # Create objective with or without RenderType depending on API version
            if HAS_RENDER_TYPE:
                self.score_objective = self.ctf_scoreboard.add_objective(
                    "ctf_scores",
                    Criteria.Type.DUMMY,
                    f"{ColorFormat.GOLD}{ColorFormat.BOLD}⚑ CAPTURE THE FLAG ⚑{ColorFormat.RESET}",
                    RenderType.INTEGER
                )
            else:
                # Older API version without RenderType parameter
                self.score_objective = self.ctf_scoreboard.add_objective(
                    "ctf_scores",
                    Criteria.Type.DUMMY,
                    f"{ColorFormat.GOLD}{ColorFormat.BOLD}⚑ CAPTURE THE FLAG ⚑{ColorFormat.RESET}"
                )

            self.score_objective.display_slot = DisplaySlot.SIDE_BAR
            self.score_objective.sort_order = ObjectiveSortOrder.DESCENDING

            # Initialize team scores
            for team_name, team in self.teams.items():
                score_entry = f"{team.color_format}{team_name.upper()} TEAM"
                score = self.score_objective.get_score(score_entry)
                score.value = 0

            self.logger.info("CTF objective added to server scoreboard (existing objectives preserved)")
        except Exception as e:
            self.logger.error(f"Failed to create scoreboard: {e}")

    def update_scoreboard(self):
        """Update scoreboard with current scores"""
        if not self.score_objective:
            return

        for team_name, team in self.teams.items():
            score_entry = f"{team.color_format}{team_name.upper()} TEAM"
            score = self.score_objective.get_score(score_entry)
            score.value = team.score

    def show_scoreboard_to_player(self, player):
        """Ensure the player sees the server scoreboard with the CTF objective.
        
        Since we add the CTF objective directly to the server scoreboard,
        players already see it by default. This is kept as a no-op for
        compatibility with existing call sites.
        """
        # No-op: the CTF objective lives on the server's main scoreboard,
        # so all players already see it. Assigning player.scoreboard would
        # wipe other objectives like Money.
        pass

    # ==================== Banner/Flag Management ====================

    def place_flag_at_base(self, team_name: str):
        """Place a team's flag banner at their flag stand"""
        team = self.teams.get(team_name)
        if not team or not team.flag_stand_location:
            return

        try:
            # Get the block at flag stand location
            dimension = team.flag_stand_location.dimension
            block = dimension.get_block_at(team.flag_stand_location)

            # Use colored wool blocks as flag markers since banner colors are complex in Bedrock
            # Map team colors to wool block types
            flag_block_types = {
                "red": "minecraft:red_wool",
                "blue": "minecraft:blue_wool"
            }
            block_type = flag_block_types.get(team.banner_color, "minecraft:white_wool")

            # Set the block to colored wool
            block.set_type(block_type, apply_physics=False)

            team.flag_at_base = True
            self.logger.info(f"Placed {team_name} flag at base (using {block_type})")
        except Exception as e:
            self.logger.error(f"Failed to place flag for {team_name}: {e}")

    def remove_flag_from_base(self, team_name: str):
        """Remove flag banner from base (when picked up)"""
        team = self.teams.get(team_name)
        if not team or not team.flag_stand_location:
            return

        try:
            dimension = team.flag_stand_location.dimension
            block = dimension.get_block_at(team.flag_stand_location)

            # Set to air
            block.set_type("minecraft:air", apply_physics=False)

            team.flag_at_base = False
        except Exception as e:
            self.logger.error(f"Failed to remove flag for {team_name}: {e}")

    def create_flag_item(self, team_name: str) -> Optional[ItemStack]:
        """Create a banner item to represent the flag"""
        team = self.teams.get(team_name)
        if not team:
            return None

        try:
            # Banner data values: 1=red, 4=blue
            banner_data_values = {
                "red": 1,
                "blue": 4
            }
            data_value = banner_data_values.get(team.banner_color, 0)

            # Create banner item with data value
            flag_item = ItemStack("minecraft:banner", 1, data_value)

            # Set custom name and lore using item_meta property and set_item_meta method
            meta = flag_item.item_meta
            meta.display_name = f"{team.color_format}{ColorFormat.BOLD}{team_name.upper()} FLAG{ColorFormat.RESET}"
            meta.lore = [f"{team.color_format}Return to your base to score!"]
            flag_item.set_item_meta(meta)

            return flag_item
        except Exception as e:
            self.logger.error(f"Failed to create flag item: {e}")
            return None

    def is_flag_item(self, item: ItemStack, team_name: str) -> bool:
        """Check if an item is a specific team's flag"""
        if not item:
            return False

        team = self.teams.get(team_name)
        if not team:
            return False

        # Check if item is a banner with the correct data value
        # item.type is an ItemType object, use .id to get the string identifier
        item_type_id = item.type.id.lower()
        if "banner" not in item_type_id:
            return False

        # Banner data values: 1=red, 4=blue
        banner_data_values = {
            "red": 1,
            "blue": 4
        }
        expected_data = banner_data_values.get(team.banner_color, 0)

        # Check data value
        return item.data == expected_data

    # ==================== Game State Management ====================

    def start_game(self):
        """Start a new CTF game"""
        if self.game_active:
            return False

        # Validate setup
        for team_name, team in self.teams.items():
            if not team.flag_area or not team.spawn_location or not team.flag_stand_location:
                self.logger.warning(f"Team {team_name} not fully configured!")
                return False

        # Create and setup scoreboard
        self.setup_scoreboard()

        # Reset game state
        self.game_active = True
        self.game_time_remaining = self.config_data.get("game_time_seconds", 600)

        # Reset scores
        for team in self.teams.values():
            team.score = 0
        self.update_scoreboard()

        # Clear flag carriers
        self.players_with_flag.clear()
        self.player_flag_team.clear()

        # Place all flags at bases
        for team_name in self.teams.keys():
            self.place_flag_at_base(team_name)

        # Start game timer (runs every second - period=20 ticks = 1 second)
        self.game_timer_task = self.server.scheduler.run_task(
            self, self.game_tick, delay=0, period=20
        )

        # Start health monitor (runs every 2 seconds - period=40 ticks = 2 seconds)
        self.health_monitor_task = self.server.scheduler.run_task(
            self, self.monitor_player_health, delay=0, period=40
        )

        # Broadcast start
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}╔═══════════════════════════════╗{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}║  CAPTURE THE FLAG - START!   ║{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}╚═══════════════════════════════╝{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.YELLOW}Stand in your flag area to join a team!{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.AQUA}Break enemy banners to capture their flag!{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.GREEN}First to {self.config_data['points_to_win']} captures wins!{ColorFormat.RESET}"
        )

        # Show scoreboard to all players
        for player in self.server.online_players:
            self.show_scoreboard_to_player(player)

        return True

    def stop_game(self):
        """Stop the current game"""
        if not self.game_active:
            return

        self.game_active = False

        # Cancel tasks
        if self.game_timer_task:
            self.game_timer_task.cancel()
            self.game_timer_task = None

        if self.health_monitor_task:
            self.health_monitor_task.cancel()
            self.health_monitor_task = None

        # Remove flags from players
        for player_uuid in self.players_with_flag.copy():
            player = self.server.get_player(player_uuid)
            if player:
                self.remove_flag_from_player(player)

        self.players_with_flag.clear()
        self.player_flag_team.clear()

        # Clear team memberships
        for team in self.teams.values():
            team.members.clear()
        self.player_teams.clear()

        # Remove flags from world
        for team_name in self.teams.keys():
            self.remove_flag_from_base(team_name)

        # Remove only the CTF objective from the scoreboard, preserving others
        if self.score_objective:
            try:
                self.score_objective.unregister()
            except Exception as e:
                self.logger.warning(f"Failed to unregister CTF objective: {e}")
            self.score_objective = None

        self.server.broadcast_message(
            f"{ColorFormat.YELLOW}Game stopped!{ColorFormat.RESET}"
        )

    def end_game(self, winning_team: str):
        """End the game with a winner"""
        winner_team = self.teams.get(winning_team)
        if not winner_team:
            self.stop_game()
            return

        # Announce winner
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}╔═══════════════════════════════╗{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}║    {winner_team.color_format}{winning_team.upper()} TEAM WINS!{ColorFormat.GOLD}      ║{ColorFormat.RESET}"
        )
        self.server.broadcast_message(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}╚═══════════════════════════════╝{ColorFormat.RESET}"
        )

        # Show final scores
        self.server.broadcast_message(f"{ColorFormat.AQUA}Final Scores:{ColorFormat.RESET}")
        for team_name, team in self.teams.items():
            self.server.broadcast_message(
                f"  {team.color_format}{team_name.upper()}: {team.score} {ColorFormat.RESET}"
            )

        # Stop game after delay
        self.server.scheduler.run_task(self, self.stop_game, delay=100)

    def game_tick(self):
        """Called every second during game"""
        if not self.game_active:
            return

        # Only decrement timer if not unlimited (-1)
        if self.game_time_remaining > 0:
            self.game_time_remaining -= 1

            # Time warnings
            if self.game_time_remaining in [300, 60, 30, 10, 5, 4, 3, 2, 1]:
                if self.game_time_remaining >= 60:
                    minutes = self.game_time_remaining // 60
                    time_str = f"{minutes} minute{'s' if minutes != 1 else ''}"
                else:
                    time_str = f"{self.game_time_remaining} second{'s' if self.game_time_remaining != 1 else ''}"

                self.server.broadcast_message(
                    f"{ColorFormat.YELLOW}⏰ {time_str} remaining!{ColorFormat.RESET}"
                )

        # Time's up (only if not unlimited)
        if self.game_time_remaining == 0:
            # Find winner by score
            max_score = -1
            winning_team = None
            tie = False

            for team_name, team in self.teams.items():
                if team.score > max_score:
                    max_score = team.score
                    winning_team = team_name
                    tie = False
                elif team.score == max_score and max_score > 0:
                    tie = True

            if tie or winning_team is None:
                self.server.broadcast_message(
                    f"{ColorFormat.GOLD}Time's up! Game ended in a tie!{ColorFormat.RESET}"
                )
                self.stop_game()
            else:
                self.end_game(winning_team)

    def monitor_player_health(self):
        """Monitor player health for auto-respawn mechanic"""
        if not self.game_active:
            return

        low_health_threshold = self.config_data.get("low_health_threshold", 6)

        for player in self.server.online_players:
            player_uuid = str(player.unique_id)

            # Check if player is in a team
            if player_uuid not in self.player_teams:
                continue

            # Check health
            if player.health <= low_health_threshold and player.health > 0:
                # Low health - trigger respawn
                self.respawn_player(player, "low health")

    def respawn_player(self, player, reason: str):
        """Respawn a player at their team's spawn"""
        player_uuid = str(player.unique_id)
        team_name = self.player_teams.get(player_uuid)

        if not team_name or team_name not in self.teams:
            return

        team = self.teams[team_name]

        # Drop flag if carrying
        if player_uuid in self.players_with_flag:
            self.drop_flag(player)

        # Restore health
        player.health = player.max_health

        # Teleport to spawn
        if team.spawn_location:
            player.teleport(team.spawn_location)
            player.send_message(
                f"{ColorFormat.YELLOW}Respawned due to {reason}!{ColorFormat.RESET}"
            )

    # ==================== Team Management ====================

    def assign_player_to_team(self, player, team_name: str):
        """Assign a player to a team"""
        player_uuid = str(player.unique_id)

        # Remove from old team
        old_team = self.player_teams.get(player_uuid)
        if old_team and old_team in self.teams:
            self.teams[old_team].members.discard(player_uuid)

        # Add to new team
        if team_name in self.teams:
            team = self.teams[team_name]
            team.members.add(player_uuid)
            self.player_teams[player_uuid] = team_name

            # Update player display
            player.name_tag = f"{team.color_format}[{team_name.upper()}] {player.name}{ColorFormat.RESET}"

            # Send confirmation
            player.send_message(
                f"{team.color_format}You joined the {team_name.upper()} team!{ColorFormat.RESET}"
            )

            # Broadcast
            self.server.broadcast_message(
                f"{ColorFormat.GRAY}{player.name} joined {team.color_format}{team_name.upper()} team{ColorFormat.RESET}"
            )

            # Teleport to spawn if game active
            if self.game_active and team.spawn_location:
                player.teleport(team.spawn_location)

    def remove_player_from_team(self, player):
        """Remove a player from their team"""
        player_uuid = str(player.unique_id)
        team_name = self.player_teams.get(player_uuid)

        if team_name and team_name in self.teams:
            self.teams[team_name].members.discard(player_uuid)
            del self.player_teams[player_uuid]

            # Drop flag if carrying
            if player_uuid in self.players_with_flag:
                self.drop_flag(player)

            # Reset name tag
            player.name_tag = player.name

            player.send_message(f"{ColorFormat.YELLOW}You left your team.{ColorFormat.RESET}")

    def get_player_team(self, player) -> Optional[str]:
        """Get the team name for a player"""
        return self.player_teams.get(str(player.unique_id))

    # ==================== Flag Mechanics ====================

    def give_flag_to_player(self, player, flag_team_name: str):
        """Give enemy flag to player"""
        player_uuid = str(player.unique_id)
        player_team = self.get_player_team(player)

        self.logger.info(f"[DEBUG] give_flag_to_player called for {player.name}, flag team: {flag_team_name}")

        # Can't pick up own team's flag
        if player_team == flag_team_name:
            self.logger.info(f"[DEBUG] Can't pick up own flag")
            return False

        # Already carrying a flag
        if player_uuid in self.players_with_flag:
            self.logger.info(f"[DEBUG] Already carrying a flag")
            return False

        # Create flag item
        flag_item = self.create_flag_item(flag_team_name)
        if not flag_item:
            self.logger.info(f"[DEBUG] Failed to create flag item")
            return False

        # Force flag into first hotbar slot (slot 0) to make it visible
        # First, save what's in slot 0 if anything
        existing_item = player.inventory.get_item(0)

        # Set flag in slot 0
        player.inventory.set_item(0, flag_item)

        # If there was an item in slot 0, try to add it back to inventory
        if existing_item and existing_item.type != "minecraft:air":
            player.inventory.add_item(existing_item)

        # Mark player as flag carrier
        self.players_with_flag.add(player_uuid)
        self.player_flag_team[player_uuid] = flag_team_name

        self.logger.info(f"[DEBUG] Player {player.name} now carrying {flag_team_name} flag")
        self.logger.info(f"[DEBUG] players_with_flag: {self.players_with_flag}")
        self.logger.info(f"[DEBUG] player_flag_team: {self.player_flag_team}")

        # Remove from base
        self.remove_flag_from_base(flag_team_name)

        # Announce
        team_color = self.teams[flag_team_name].color_format
        player_color = self.teams[player_team].color_format if player_team else ColorFormat.WHITE

        self.server.broadcast_message(
            f"{ColorFormat.YELLOW}⚑ {player_color}{player.name}{ColorFormat.YELLOW} picked up the {team_color}{flag_team_name.upper()} FLAG{ColorFormat.YELLOW}!{ColorFormat.RESET}"
        )

        player.send_popup(
            f"{ColorFormat.GOLD}{ColorFormat.BOLD}FLAG CAPTURED!{ColorFormat.RESET}"
        )

        player.send_message(
            f"{ColorFormat.GOLD}The flag is in your first hotbar slot. You cannot drop it!{ColorFormat.RESET}"
        )

        return True

    def remove_flag_from_player(self, player):
        """Remove flag item from player inventory"""
        player_uuid = str(player.unique_id)
        flag_team = self.player_flag_team.get(player_uuid)

        if not flag_team:
            return

        # Find and remove flag item from inventory
        try:
            team = self.teams[flag_team]
            for slot in range(player.inventory.size):
                item = player.inventory.get_item(slot)
                if item and self.is_flag_item(item, flag_team):
                    player.inventory.set_item(slot, None)
                    break
        except Exception as e:
            self.logger.error(f"Failed to remove flag from inventory: {e}")

    def drop_flag(self, player):
        """Handle player dropping a flag"""
        player_uuid = str(player.unique_id)

        if player_uuid not in self.players_with_flag:
            return

        flag_team_name = self.player_flag_team.get(player_uuid)

        # Remove flag from player
        self.remove_flag_from_player(player)

        # Remove flag tracking
        self.players_with_flag.discard(player_uuid)
        if player_uuid in self.player_flag_team:
            del self.player_flag_team[player_uuid]

        # Return flag to base after delay
        if flag_team_name:
            self.server.scheduler.run_task(
                self,
                lambda: self.return_flag_to_base(flag_team_name),
                delay=100  # 5 seconds
            )

            # Announce
            team_color = self.teams[flag_team_name].color_format
            self.server.broadcast_message(
                f"{ColorFormat.RED}⚑ {player.name} dropped the {team_color}{flag_team_name.upper()} FLAG{ColorFormat.RED}! It will return in 5 seconds...{ColorFormat.RESET}"
            )

    def return_flag_to_base(self, team_name: str):
        """Return a flag to its base"""
        team = self.teams.get(team_name)
        if team and not team.flag_at_base:
            self.place_flag_at_base(team_name)
            self.server.broadcast_message(
                f"{team.color_format}⚑ The {team_name.upper()} FLAG has been returned!{ColorFormat.RESET}"
            )

    def capture_flag(self, player):
        """Handle flag capture scoring"""
        player_uuid = str(player.unique_id)
        player_team = self.get_player_team(player)

        self.logger.info(f"[DEBUG] capture_flag called for {player.name}")
        self.logger.info(f"[DEBUG] Player team: {player_team}, Has flag: {player_uuid in self.players_with_flag}")

        if not player_team or player_uuid not in self.players_with_flag:
            self.logger.info(f"[DEBUG] Capture failed - no team or no flag")
            return

        flag_team = self.player_flag_team.get(player_uuid)
        self.logger.info(f"[DEBUG] Flag team: {flag_team}")
        if not flag_team:
            self.logger.info(f"[DEBUG] Capture failed - no flag team")
            return

        # Award point
        if player_team in self.teams:
            self.teams[player_team].score += 1
            self.update_scoreboard()

            # Remove flag from player
            self.remove_flag_from_player(player)
            self.players_with_flag.discard(player_uuid)
            del self.player_flag_team[player_uuid]

            # Return enemy flag to their base
            self.place_flag_at_base(flag_team)

            # Announce
            player_color = self.teams[player_team].color_format
            flag_color = self.teams[flag_team].color_format

            self.server.broadcast_message(
                f"{ColorFormat.GOLD}{ColorFormat.BOLD}╔═════════════════════════╗{ColorFormat.RESET}"
            )
            self.server.broadcast_message(
                f"{ColorFormat.GOLD}{ColorFormat.BOLD}║  {player_color}{player.name} SCORED!{ColorFormat.GOLD}  ║{ColorFormat.RESET}"
            )
            self.server.broadcast_message(
                f"{ColorFormat.GOLD}{ColorFormat.BOLD}╚═════════════════════════╝{ColorFormat.RESET}"
            )
            self.server.broadcast_message(
                f"{player_color}{player_team.upper()}: {self.teams[player_team].score}{ColorFormat.RESET}"
            )

            # Check for win condition
            if self.teams[player_team].score >= self.config_data.get("points_to_win", 3):
                self.end_game(player_team)

    # ==================== Event Handlers ====================

    @event_handler
    def on_player_join(self, event: PlayerJoinEvent):
        """Handle player joining server"""
        player = event.player

        # Show scoreboard if game active
        if self.game_active:
            self.show_scoreboard_to_player(player)
            player.send_message(
                f"{ColorFormat.AQUA}A CTF game is in progress! Stand in a flag area to join a team.{ColorFormat.RESET}"
            )

    @event_handler
    def on_player_quit(self, event: PlayerQuitEvent):
        """Handle player leaving server"""
        player = event.player
        player_uuid = str(player.unique_id)

        # Drop flag if carrying
        if player_uuid in self.players_with_flag:
            self.drop_flag(player)

        # Remove from team
        team_name = self.player_teams.get(player_uuid)
        if team_name and team_name in self.teams:
            self.teams[team_name].members.discard(player_uuid)
            del self.player_teams[player_uuid]

    @event_handler
    def on_player_death(self, event: PlayerDeathEvent):
        """Handle player death"""
        player = event.player

        # Drop flag
        if str(player.unique_id) in self.players_with_flag:
            self.drop_flag(player)

    @event_handler
    def on_player_respawn(self, event: PlayerRespawnEvent):
        """Handle player respawn"""
        if not self.game_active:
            return

        player = event.player
        team_name = self.get_player_team(player)

        if team_name and team_name in self.teams:
            team = self.teams[team_name]
            if team.spawn_location:
                # Schedule teleport after respawn
                self.server.scheduler.run_task(
                    self,
                    lambda: player.teleport(team.spawn_location),
                    delay=5
                )

    @event_handler
    def on_player_move(self, event: PlayerMoveEvent):
        """Handle player movement for area detection"""
        if not self.game_active:
            return

        player = event.player
        player_uuid = str(player.unique_id)
        to_location = event.to_location
        player_team = self.get_player_team(player)

        # Check for team assignment in flag areas
        if not player_team:
            for team_name, team in self.teams.items():
                if team.flag_area and team.flag_area.contains(to_location):
                    self.assign_player_to_team(player, team_name)
                    break
            return

        # Check for flag capture at own flag area
        if player_uuid in self.players_with_flag:
            team = self.teams[player_team]
            self.logger.info(f"[DEBUG] Player {player.name} carrying flag, checking capture...")
            self.logger.info(f"[DEBUG] Player team: {player_team}, Has flag area: {team.flag_area is not None}")
            if team.flag_area:
                contains = team.flag_area.contains(to_location)
                self.logger.info(f"[DEBUG] In flag area: {contains}")
                if contains:
                    self.logger.info(f"[DEBUG] Calling capture_flag for {player.name}")
                    self.capture_flag(player)

    @event_handler
    def on_block_break(self, event: BlockBreakEvent):
        """Handle block breaking to detect flag pickup"""
        if not self.game_active:
            return

        player = event.player
        block = event.block
        player_team = self.get_player_team(player)

        if not player_team:
            return

        # Check if breaking a wool block (our flag markers)
        block_type = block.type.lower()
        if "wool" not in block_type:
            return

        # Check which team's flag this is by checking location
        for team_name, team in self.teams.items():
            if team.flag_stand_location:
                block_loc = block.location
                stand_loc = team.flag_stand_location

                # Check if locations match (with some tolerance)
                if (abs(block_loc.x - stand_loc.x) < 1 and
                        abs(block_loc.y - stand_loc.y) < 1 and
                        abs(block_loc.z - stand_loc.z) < 1 and
                        block_loc.dimension.name == stand_loc.dimension.name):

                    # This is a flag wool block!
                    # Also verify it's the right color
                    expected_wool = f"{team.banner_color}_wool"
                    if expected_wool in block_type:
                        if team_name != player_team:
                            # Enemy flag - pick it up
                            event.is_cancelled = True  # Prevent normal break
                            self.give_flag_to_player(player, team_name)
                        else:
                            # Own team's flag - can't take
                            event.is_cancelled = True
                            player.send_message(
                                f"{ColorFormat.RED}You can't take your own team's flag!{ColorFormat.RESET}"
                            )
                        return

    @event_handler
    def on_player_drop_item(self, event: PlayerDropItemEvent):
        """Prevent dropping flag items"""
        if not self.game_active:
            return

        player = event.player
        player_uuid = str(player.unique_id)

        # Check if dropping a flag
        if player_uuid in self.players_with_flag:
            flag_team = self.player_flag_team.get(player_uuid)
            if flag_team:
                item = event.item
                if self.is_flag_item(item, flag_team):
                    # Cancel the drop
                    event.is_cancelled = True
                    player.send_message(
                        f"{ColorFormat.RED}You cannot drop the flag! You must capture it or be eliminated!{ColorFormat.RESET}"
                    )

    @event_handler
    def on_damage(self, event: ActorDamageEvent):
        """Handle damage events"""
        from endstone import Player

        if not isinstance(event.actor, Player):
            return

        player = event.actor
        player_uuid = str(player.unique_id)

        # Reduce damage for flag carriers
        if player_uuid in self.players_with_flag:
            event.damage = event.damage * 0.75  # 25% damage reduction

    @event_handler
    def on_player_interact(self, event: PlayerInteractEvent):
        """Handle player interactions for carved pumpkin detection"""
        if not self.game_active:
            return

        player = event.player

        # Check if player put on carved pumpkin helmet
        try:
            helmet = player.inventory.helmet
            if helmet and "carved_pumpkin" in str(helmet.type).lower():
                # Respawn player
                self.respawn_player(player, "carved pumpkin placed")
        except:
            pass

    @event_handler
    def on_block_place(self, event: BlockPlaceEvent):
        """Prevent placing blocks in protected areas during game"""
        if not self.game_active:
            return

        player = event.player
        block_location = event.block.location

        # Check if in any flag area
        for team in self.teams.values():
            if team.flag_area and team.flag_area.contains(block_location):
                event.is_cancelled = True
                player.send_message(
                    f"{ColorFormat.RED}You cannot build in flag areas!{ColorFormat.RESET}"
                )
                return

    # ==================== Form GUI System ====================

    def cmd_ctf_menu(self, sender: CommandSender, command, args):
        """Handle /ctf command - open main menu"""
        if not isinstance(sender, Player):
            sender.send_error_message("Only players can use the CTF GUI!")
            return False

        self.show_main_menu(sender)
        return True

    def show_main_menu(self, player: Player):
        """Show the main CTF configuration menu"""
        form = ActionForm(
            title=f"{ColorFormat.GOLD}{ColorFormat.BOLD}⚑ CTF Configuration{ColorFormat.RESET}",
            content=f"{ColorFormat.YELLOW}Configure your Capture the Flag game{ColorFormat.RESET}\n\n"
                    f"{ColorFormat.WHITE}Game Status: {ColorFormat.GREEN if self.game_active else ColorFormat.RED}"
                    f"{'ACTIVE' if self.game_active else 'INACTIVE'}{ColorFormat.RESET}"
        )

        form.add_button(
            f"{ColorFormat.AQUA}📝 Setup Team{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Configure team areas & spawns{ColorFormat.RESET}",
            on_click=lambda p: self.show_team_selection_menu(p)
        )

        form.add_button(
            f"{ColorFormat.GREEN}▶ Start Game{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Begin CTF match{ColorFormat.RESET}",
            on_click=lambda p: self.form_start_game(p)
        )

        form.add_button(
            f"{ColorFormat.RED}⏹ Stop Game{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}End current match{ColorFormat.RESET}",
            on_click=lambda p: self.form_stop_game(p)
        )

        form.add_button(
            f"{ColorFormat.LIGHT_PURPLE}⚙ Game Settings{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Points, time, rules{ColorFormat.RESET}",
            on_click=lambda p: self.show_game_settings_form(p)
        )

        form.add_button(
            f"{ColorFormat.YELLOW}📊 View Status{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Check configuration{ColorFormat.RESET}",
            on_click=lambda p: self.show_status_form(p)
        )

        player.send_form(form)

    def show_team_selection_menu(self, player: Player):
        """Show menu to select which team to configure"""
        form = ActionForm(
            title=f"{ColorFormat.GOLD}Select Team to Configure{ColorFormat.RESET}",
            content=f"{ColorFormat.YELLOW}Choose a team to set up{ColorFormat.RESET}"
        )

        for team_name, team in self.teams.items():
            # Check configuration status
            has_flag_area = "✓" if team.flag_area else "✗"
            has_spawn = "✓" if team.spawn_location else "✗"
            has_flag_stand = "✓" if team.flag_stand_location else "✗"

            status = f"Area:{has_flag_area} Spawn:{has_spawn} Stand:{has_flag_stand}"

            form.add_button(
                f"{team.color_format}{team_name.upper()} TEAM{ColorFormat.RESET}\n"
                f"{ColorFormat.GRAY}{status}{ColorFormat.RESET}",
                on_click=lambda p, t=team_name: self.show_team_setup_menu(p, t)
            )

        form.add_button(
            f"{ColorFormat.GRAY}« Back{ColorFormat.RESET}",
            on_click=lambda p: self.show_main_menu(p)
        )

        player.send_form(form)

    def show_team_setup_menu(self, player: Player, team_name: str):
        """Show setup options for a specific team"""
        team = self.teams.get(team_name)
        if not team:
            player.send_message(f"{ColorFormat.RED}Team not found!{ColorFormat.RESET}")
            return

        form = ActionForm(
            title=f"{team.color_format}{team_name.upper()} Team Setup{ColorFormat.RESET}",
            content=f"{ColorFormat.YELLOW}Configure {team_name} team settings{ColorFormat.RESET}\n\n"
                    f"{ColorFormat.WHITE}Flag Area: {ColorFormat.GREEN if team.flag_area else ColorFormat.RED}"
                    f"{'✓ Set' if team.flag_area else '✗ Not Set'}{ColorFormat.RESET}\n"
                    f"{ColorFormat.WHITE}Spawn Point: {ColorFormat.GREEN if team.spawn_location else ColorFormat.RED}"
                    f"{'✓ Set' if team.spawn_location else '✗ Not Set'}{ColorFormat.RESET}\n"
                    f"{ColorFormat.WHITE}Flag Stand: {ColorFormat.GREEN if team.flag_stand_location else ColorFormat.RED}"
                    f"{'✓ Set' if team.flag_stand_location else '✗ Not Set'}{ColorFormat.RESET}"
        )

        form.add_button(
            f"{ColorFormat.AQUA}📍 Set Flag Area{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Define capture zone{ColorFormat.RESET}",
            on_click=lambda p: self.show_flag_area_form(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.GREEN}🏠 Set Spawn Point{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Use current location{ColorFormat.RESET}",
            on_click=lambda p: self.form_set_spawn(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.GOLD}🏴 Set Flag Stand{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Use current location{ColorFormat.RESET}",
            on_click=lambda p: self.form_set_flag_stand(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.LIGHT_PURPLE}⚡ Quick Setup{ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Set everything at once{ColorFormat.RESET}",
            on_click=lambda p: self.show_quick_setup_form(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.GRAY}« Back{ColorFormat.RESET}",
            on_click=lambda p: self.show_team_selection_menu(p)
        )

        player.send_form(form)

    def show_flag_area_form(self, player: Player, team_name: str):
        """Show form to input flag area coordinates"""
        team = self.teams.get(team_name)
        if not team:
            return

        # Get current location for defaults
        loc = player.location

        form = ModalForm(
            title=f"{team.color_format}{team_name.upper()} Flag Area{ColorFormat.RESET}",
            controls=[
                Label(f"{ColorFormat.YELLOW}Enter the two corner coordinates of the flag area\n"
                      f"{ColorFormat.GRAY}Your current position: {int(loc.x)}, {int(loc.y)}, {int(loc.z)}{ColorFormat.RESET}"),
                Label(f"{ColorFormat.WHITE}First Corner:{ColorFormat.RESET}"),
                TextInput("X coordinate", "", str(int(loc.x))),
                TextInput("Y coordinate", "", str(int(loc.y))),
                TextInput("Z coordinate", "", str(int(loc.z))),
                Label(f"{ColorFormat.WHITE}Second Corner:{ColorFormat.RESET}"),
                TextInput("X coordinate", "", str(int(loc.x) + 10)),
                TextInput("Y coordinate", "", str(int(loc.y) + 6)),
                TextInput("Z coordinate", "", str(int(loc.z) + 10))
            ],
            on_submit=lambda p, data: self.handle_flag_area_submit(p, team_name, data),
            on_close=lambda p: self.show_team_setup_menu(p, team_name)
        )

        player.send_form(form)

    def handle_flag_area_submit(self, player: Player, team_name: str, data):
        """Handle flag area form submission"""
        try:
            # Parse JSON string to list
            if isinstance(data, str):
                data = json.loads(data)

            # Filter out null values (from Labels)
            values = [v for v in data if v is not None]

            # Now we have only the input control values: [x1, y1, z1, x2, y2, z2]
            x1 = float(values[0])
            y1 = float(values[1])
            z1 = float(values[2])
            x2 = float(values[3])
            y2 = float(values[4])
            z2 = float(values[5])

            dimension_name = player.dimension.name
            area = Area(dimension_name, x1, y1, z1, x2, y2, z2)
            self.teams[team_name].flag_area = area
            self.save_config()

            player.send_message(
                f"{ColorFormat.GREEN}✓ Flag area set for {team_name} team!{ColorFormat.RESET}"
            )

            # Return to team setup menu
            self.show_team_setup_menu(player, team_name)

        except (ValueError, IndexError) as e:
            player.send_message(f"{ColorFormat.RED}Invalid coordinates! Please try again. Error: {e}{ColorFormat.RESET}")
            self.show_flag_area_form(player, team_name)

    def form_set_spawn(self, player: Player, team_name: str):
        """Set spawn point to player's current location"""
        team = self.teams.get(team_name)
        if not team:
            return

        team.spawn_location = player.location
        self.save_config()

        player.send_message(
            f"{ColorFormat.GREEN}✓ Spawn point set for {team_name} team at your current location!{ColorFormat.RESET}"
        )

        # Show confirmation and return to menu
        def on_submit(p, button_index):
            if button_index == 1:  # Button 2 (Back to Menu)
                self.show_team_setup_menu(p, team_name)

        form = MessageForm(
            title=f"{ColorFormat.GREEN}Success!{ColorFormat.RESET}",
            content=f"{ColorFormat.WHITE}Spawn point set for {team.color_format}{team_name.upper()}{ColorFormat.WHITE} team!\n\n"
                    f"Location: {int(player.location.x)}, {int(player.location.y)}, {int(player.location.z)}{ColorFormat.RESET}",
            button1="OK",
            button2="Back to Menu",
            on_submit=on_submit
        )

        player.send_form(form)

    def form_set_flag_stand(self, player: Player, team_name: str):
        """Set flag stand to player's current location"""
        team = self.teams.get(team_name)
        if not team:
            return

        team.flag_stand_location = player.location
        self.save_config()

        player.send_message(
            f"{ColorFormat.GREEN}✓ Flag stand set for {team_name} team at your current location!{ColorFormat.RESET}"
        )

        # Show confirmation
        def on_submit(p, button_index):
            if button_index == 1:  # Button 2 (Back to Menu)
                self.show_team_setup_menu(p, team_name)

        form = MessageForm(
            title=f"{ColorFormat.GREEN}Success!{ColorFormat.RESET}",
            content=f"{ColorFormat.WHITE}Flag stand set for {team.color_format}{team_name.upper()}{ColorFormat.WHITE} team!\n\n"
                    f"The {team.banner_color} banner will spawn here during games.\n"
                    f"Location: {int(player.location.x)}, {int(player.location.y)}, {int(player.location.z)}{ColorFormat.RESET}",
            button1="OK",
            button2="Back to Menu",
            on_submit=on_submit
        )

        player.send_form(form)

    def show_quick_setup_form(self, player: Player, team_name: str):
        """Show setup method selection"""
        team = self.teams.get(team_name)
        if not team:
            return

        form = ActionForm(
            title=f"{team.color_format}Quick Setup: {team_name.upper()}{ColorFormat.RESET}",
            content=f"{ColorFormat.YELLOW}Choose setup method:{ColorFormat.RESET}"
        )

        form.add_button(
            f"{ColorFormat.GREEN}📍 Auto Setup (Current Location){ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Based on where you're standing{ColorFormat.RESET}",
            on_click=lambda p: self.show_auto_setup_form(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.AQUA}✏ Manual Setup (Enter Coords){ColorFormat.RESET}\n"
            f"{ColorFormat.GRAY}Type all coordinates manually{ColorFormat.RESET}",
            on_click=lambda p: self.show_manual_setup_form(p, team_name)
        )

        form.add_button(
            f"{ColorFormat.GRAY}« Back{ColorFormat.RESET}",
            on_click=lambda p: self.show_team_setup_menu(p, team_name)
        )

        player.send_form(form)

    def show_auto_setup_form(self, player: Player, team_name: str):
        """Auto setup form - set everything based on current location"""
        team = self.teams.get(team_name)
        if not team:
            return

        loc = player.location

        form = ModalForm(
            title=f"{team.color_format}Auto Setup: {team_name.upper()}{ColorFormat.RESET}",
            controls=[
                Label(f"{ColorFormat.YELLOW}Set up the entire team based on your current location\n"
                      f"{ColorFormat.GRAY}Current: {int(loc.x)}, {int(loc.y)}, {int(loc.z)}{ColorFormat.RESET}"),
                Label(f"{ColorFormat.WHITE}This will set:{ColorFormat.RESET}\n"
                      f"  • Flag area (adjustable radius around you)\n"
                      f"  • Spawn point (your location)\n"
                      f"  • Flag stand (your location)"),
                Slider("Flag area radius (blocks)", 5.0, 20.0, 1.0, 10.0)
            ],
            on_submit=lambda p, data: self.handle_auto_setup(p, team_name, data),
            on_close=lambda p: self.show_quick_setup_form(p, team_name)
        )

        player.send_form(form)

    def show_manual_setup_form(self, player: Player, team_name: str):
        """Manual setup form - enter all coordinates at once"""
        team = self.teams.get(team_name)
        if not team:
            return

        loc = player.location

        form = ModalForm(
            title=f"{team.color_format}Manual Setup: {team_name.upper()}{ColorFormat.RESET}",
            controls=[
                Label(f"{ColorFormat.YELLOW}Enter all coordinates to set up the entire team\n"
                      f"{ColorFormat.GRAY}Your current location: {int(loc.x)}, {int(loc.y)}, {int(loc.z)}{ColorFormat.RESET}"),
                # Flag Area Section
                Label(f"\n{ColorFormat.GOLD}━━━ FLAG CAPTURE AREA ━━━{ColorFormat.RESET}"),
                Label(f"{ColorFormat.WHITE}Corner 1:{ColorFormat.RESET}"),
                TextInput("X", "", str(int(loc.x) - 5)),
                TextInput("Y", "", str(int(loc.y))),
                TextInput("Z", "", str(int(loc.z) - 5)),
                Label(f"{ColorFormat.WHITE}Corner 2:{ColorFormat.RESET}"),
                TextInput("X", "", str(int(loc.x) + 5)),
                TextInput("Y", "", str(int(loc.y) + 6)),
                TextInput("Z", "", str(int(loc.z) + 5)),
                # Spawn Point Section
                Label(f"\n{ColorFormat.GOLD}━━━ TEAM SPAWN POINT ━━━{ColorFormat.RESET}"),
                TextInput("X", "", str(int(loc.x))),
                TextInput("Y", "", str(int(loc.y))),
                TextInput("Z", "", str(int(loc.z))),
                # Flag Stand Section
                Label(f"\n{ColorFormat.GOLD}━━━ FLAG STAND (Banner Location) ━━━{ColorFormat.RESET}"),
                TextInput("X", "", str(int(loc.x))),
                TextInput("Y", "", str(int(loc.y) + 1)),
                TextInput("Z", "", str(int(loc.z)))
            ],
            on_submit=lambda p, data: self.handle_manual_setup(p, team_name, data),
            on_close=lambda p: self.show_quick_setup_form(p, team_name)
        )

        player.send_form(form)

    def handle_manual_setup(self, player: Player, team_name: str, data):
        """Handle manual setup form submission with all coordinates"""
        team = self.teams.get(team_name)
        if not team:
            return

        try:
            # Parse JSON string to list
            if isinstance(data, str):
                data = json.loads(data)

            # Filter out null values (from Labels)
            values = [v for v in data if v is not None]

            # Now we have only the input control values: [12 TextInput values]
            # Flag area corner 1
            flag_x1 = float(values[0])
            flag_y1 = float(values[1])
            flag_z1 = float(values[2])
            # Flag area corner 2
            flag_x2 = float(values[3])
            flag_y2 = float(values[4])
            flag_z2 = float(values[5])

            # Spawn point
            spawn_x = float(values[6])
            spawn_y = float(values[7])
            spawn_z = float(values[8])

            # Flag stand
            stand_x = float(values[9])
            stand_y = float(values[10])
            stand_z = float(values[11])

            dimension = player.dimension

            # Set flag area
            area = Area(
                dimension.name,
                flag_x1, flag_y1, flag_z1,
                flag_x2, flag_y2, flag_z2
            )
            team.flag_area = area

            # Set spawn location
            team.spawn_location = Location(
                dimension,
                spawn_x, spawn_y, spawn_z,
                player.location.pitch, player.location.yaw
            )

            # Set flag stand location
            team.flag_stand_location = Location(
                dimension,
                stand_x, stand_y, stand_z
            )

            self.save_config()

            player.send_message(
                f"{ColorFormat.GREEN}✓ Complete setup saved for {team_name} team!{ColorFormat.RESET}"
            )

            # Show success message with summary
            def on_submit(p, button_index):
                if button_index == 0:  # Button 1 (Setup Another Team)
                    self.show_team_selection_menu(p)
                else:  # Button 2 (Back to Main Menu)
                    self.show_main_menu(p)

            form = MessageForm(
                title=f"{ColorFormat.GREEN}✓ Setup Complete!{ColorFormat.RESET}",
                content=f"{team.color_format}{team_name.upper()} TEAM{ColorFormat.WHITE} is fully configured!\n\n"
                        f"{ColorFormat.GOLD}Flag Area:{ColorFormat.RESET}\n"
                        f"  ({int(flag_x1)}, {int(flag_y1)}, {int(flag_z1)}) to\n"
                        f"  ({int(flag_x2)}, {int(flag_y2)}, {int(flag_z2)})\n\n"
                        f"{ColorFormat.GOLD}Spawn Point:{ColorFormat.RESET}\n"
                        f"  {int(spawn_x)}, {int(spawn_y)}, {int(spawn_z)}\n\n"
                        f"{ColorFormat.GOLD}Flag Stand:{ColorFormat.RESET}\n"
                        f"  {int(stand_x)}, {int(stand_y)}, {int(stand_z)}\n\n"
                        f"{ColorFormat.GREEN}The {team.banner_color} banner will spawn at the flag stand!{ColorFormat.RESET}",
                button1="Setup Another Team",
                button2="Back to Main Menu",
                on_submit=on_submit
            )

            player.send_form(form)

        except (ValueError, IndexError) as e:
            player.send_message(f"{ColorFormat.RED}Setup failed! Please try again. Error: {e}{ColorFormat.RESET}")
            self.show_manual_setup_form(player, team_name)



    def handle_auto_setup(self, player: Player, team_name: str, data):
        """Handle auto setup form submission"""
        team = self.teams.get(team_name)
        if not team:
            return

        try:
            # Parse JSON string to list
            if isinstance(data, str):
                data = json.loads(data)

            # Filter out null values (from Labels)
            values = [v for v in data if v is not None]

            # Now we have only the input control values: [slider_value]
            radius = float(values[0])  # First (and only) input control

            loc = player.location

            # Set flag area
            area = Area(
                loc.dimension.name,
                loc.x - radius, loc.y - 3, loc.z - radius,
                loc.x + radius, loc.y + 3, loc.z + radius
            )
            team.flag_area = area

            # Set spawn
            team.spawn_location = loc

            # Set flag stand
            team.flag_stand_location = loc

            self.save_config()

            player.send_message(
                f"{ColorFormat.GREEN}✓ Auto setup complete for {team_name} team!{ColorFormat.RESET}"
            )

            # Show success message
            def on_submit(p, button_index):
                if button_index == 0:  # Button 1 (Setup Another Team)
                    self.show_team_selection_menu(p)
                else:  # Button 2 (Back to Main Menu)
                    self.show_main_menu(p)

            form = MessageForm(
                title=f"{ColorFormat.GREEN}Auto Setup Complete!{ColorFormat.RESET}",
                content=f"{team.color_format}{team_name.upper()} TEAM{ColorFormat.WHITE} is ready!\n\n"
                        f"✓ Flag area set ({int(radius * 2)}x6x{int(radius * 2)})\n"
                        f"✓ Spawn point set\n"
                        f"✓ Flag stand set\n\n"
                        f"Location: {int(loc.x)}, {int(loc.y)}, {int(loc.z)}{ColorFormat.RESET}",
                button1="Setup Another Team",
                button2="Back to Main Menu",
                on_submit=on_submit
            )

            player.send_form(form)

        except (ValueError, IndexError) as e:
            player.send_message(f"{ColorFormat.RED}Setup failed! Please try again. Error: {e}{ColorFormat.RESET}")
            self.show_auto_setup_form(player, team_name)

    def show_game_settings_form(self, player: Player):
        """Show form to configure game settings"""
        # Get current game time, convert -1 (unlimited) to 0 for display
        game_time_seconds = self.config_data.get("game_time_seconds", 600)
        game_time_minutes = 0.0 if game_time_seconds == -1 else float(game_time_seconds / 60)

        form = ModalForm(
            title=f"{ColorFormat.GOLD}⚙ Game Settings{ColorFormat.RESET}",
            controls=[
                Label(f"{ColorFormat.YELLOW}Configure game rules and settings{ColorFormat.RESET}"),
                Slider(
                    "Points to Win",
                    1.0, 10.0, 1.0,
                    float(self.config_data.get("points_to_win", 3))
                ),
                Slider(
                    "Game Time (minutes, 0 = unlimited)",
                    0.0, 60.0, 1.0,
                    game_time_minutes
                ),
                Slider(
                    "Low Health Threshold (hearts)",
                    1.0, 10.0, 0.5,
                    float(self.config_data.get("low_health_threshold", 6) / 2)
                )
            ],
            on_submit=lambda p, data: self.handle_game_settings_submit(p, data),
            on_close=lambda p: self.show_main_menu(p)
        )

        player.send_form(form)

    def handle_game_settings_submit(self, player: Player, data):
        """Handle game settings form submission"""
        try:
            # Parse JSON string to list
            if isinstance(data, str):
                data = json.loads(data)

            # Filter out null values (from Labels)
            values = [v for v in data if v is not None]

            # Now we have only the input control values: [slider1, slider2, slider3]
            points = int(values[0])  # First slider
            time_minutes = int(values[1])  # Second slider
            health_hearts = float(values[2])  # Third slider

            self.config_data["points_to_win"] = points
            # 0 minutes = unlimited time (represented as -1 internally)
            self.config_data["game_time_seconds"] = -1 if time_minutes == 0 else time_minutes * 60
            self.config_data["low_health_threshold"] = int(health_hearts * 2)

            self.save_config()

            player.send_message(
                f"{ColorFormat.GREEN}✓ Game settings updated!{ColorFormat.RESET}"
            )

            # Show confirmation
            def on_submit(p, button_index):
                if button_index == 1:  # Button 2 (Back to Menu)
                    self.show_main_menu(p)

            time_display = "Unlimited" if time_minutes == 0 else f"{time_minutes} minutes"

            form = MessageForm(
                title=f"{ColorFormat.GREEN}Settings Saved!{ColorFormat.RESET}",
                content=f"{ColorFormat.WHITE}Game settings updated:\n\n"
                        f"Points to Win: {points}\n"
                        f"Game Time: {time_display}\n"
                        f"Low Health: {health_hearts} hearts{ColorFormat.RESET}",
                button1="OK",
                button2="Back to Menu",
                on_submit=on_submit
            )

            player.send_form(form)

        except (ValueError, IndexError) as e:
            player.send_message(f"{ColorFormat.RED}Invalid settings! Please try again. Error: {e}{ColorFormat.RESET}")
            self.show_game_settings_form(player)

    def show_status_form(self, player: Player):
        """Show current configuration status"""
        content = f"{ColorFormat.YELLOW}Current Configuration:{ColorFormat.RESET}\n\n"

        # Game settings
        content += f"{ColorFormat.GOLD}Game Settings:{ColorFormat.RESET}\n"
        content += f"  Points to Win: {self.config_data.get('points_to_win', 3)}\n"
        game_time = self.config_data.get('game_time_seconds', 600)
        time_display = "Unlimited" if game_time == -1 else f"{game_time // 60} minutes"
        content += f"  Game Time: {time_display}\n"
        content += f"  Low Health: {self.config_data.get('low_health_threshold', 6) // 2} hearts\n\n"

        # Team status
        for team_name, team in self.teams.items():
            content += f"{team.color_format}{team_name.upper()} TEAM:{ColorFormat.RESET}\n"
            content += f"  Flag Area: {ColorFormat.GREEN if team.flag_area else ColorFormat.RED}"
            content += f"{'✓ Set' if team.flag_area else '✗ Not Set'}{ColorFormat.RESET}\n"
            content += f"  Spawn: {ColorFormat.GREEN if team.spawn_location else ColorFormat.RED}"
            content += f"{'✓ Set' if team.spawn_location else '✗ Not Set'}{ColorFormat.RESET}\n"
            content += f"  Flag Stand: {ColorFormat.GREEN if team.flag_stand_location else ColorFormat.RED}"
            content += f"{'✓ Set' if team.flag_stand_location else '✗ Not Set'}{ColorFormat.RESET}\n"

            if self.game_active:
                content += f"  Score: {team.score}\n"
                content += f"  Flag Status: {'🏠 At Base' if team.flag_at_base else '🏴 Captured'}\n"

            content += "\n"

        # Game status
        if self.game_active:
            content += f"{ColorFormat.GREEN}Game Active{ColorFormat.RESET}\n"
            if self.game_time_remaining == -1:
                content += f"Time Remaining: Unlimited\n"
            else:
                minutes = self.game_time_remaining // 60
                seconds = self.game_time_remaining % 60
                content += f"Time Remaining: {minutes}:{seconds:02d}\n"
        else:
            content += f"{ColorFormat.RED}Game Inactive{ColorFormat.RESET}\n"

        form = ActionForm(
            title=f"{ColorFormat.YELLOW}📊 Status{ColorFormat.RESET}",
            content=content
        )

        form.add_button(
            f"{ColorFormat.GRAY}« Back to Menu{ColorFormat.RESET}",
            on_click=lambda p: self.show_main_menu(p)
        )

        player.send_form(form)

    def form_start_game(self, player: Player):
        """Start game with confirmation"""
        # Check if all teams are configured
        all_ready = True
        missing = []

        for team_name, team in self.teams.items():
            if not team.flag_area or not team.spawn_location or not team.flag_stand_location:
                all_ready = False
                missing.append(team_name)

        if not all_ready:
            def on_submit_missing(p, button_index):
                if button_index == 0:  # Button 1 (Setup Teams)
                    self.show_team_selection_menu(p)
                else:  # Button 2 (Cancel)
                    self.show_main_menu(p)

            form = MessageForm(
                title=f"{ColorFormat.RED}Cannot Start Game{ColorFormat.RESET}",
                content=f"{ColorFormat.WHITE}Some teams are not fully configured!\n\n"
                        f"Missing configuration for: {', '.join(missing)}\n\n"
                        f"Please complete team setup before starting.{ColorFormat.RESET}",
                button1="Setup Teams",
                button2="Cancel",
                on_submit=on_submit_missing
            )
            player.send_form(form)
            return

        if self.game_active:
            player.send_message(f"{ColorFormat.RED}Game is already active!{ColorFormat.RESET}")
            self.show_main_menu(player)
            return

        # Confirmation
        def on_submit_start(p, button_index):
            if button_index == 0:  # Button 1 (Start Game)
                self.confirm_start_game(p)
            else:  # Button 2 (Cancel)
                self.show_main_menu(p)

        game_time = self.config_data.get('game_time_seconds', 600)
        time_display = "Unlimited" if game_time == -1 else f"{game_time // 60} minutes"

        form = MessageForm(
            title=f"{ColorFormat.GREEN}Start Game?{ColorFormat.RESET}",
            content=f"{ColorFormat.WHITE}Ready to start CTF game!\n\n"
                    f"Points to Win: {self.config_data.get('points_to_win', 3)}\n"
                    f"Game Time: {time_display}\n\n"
                    f"All teams are configured and ready.{ColorFormat.RESET}",
            button1="Start Game",
            button2="Cancel",
            on_submit=on_submit_start
        )

        player.send_form(form)

    def confirm_start_game(self, player: Player):
        """Actually start the game"""
        if self.start_game():
            player.send_message(f"{ColorFormat.GREEN}✓ Game started!{ColorFormat.RESET}")
        else:
            player.send_message(f"{ColorFormat.RED}Failed to start game!{ColorFormat.RESET}")

    def form_stop_game(self, player: Player):
        """Stop game with confirmation"""
        if not self.game_active:
            player.send_message(f"{ColorFormat.YELLOW}No game is currently active.{ColorFormat.RESET}")
            self.show_main_menu(player)
            return

        def on_submit(p, button_index):
            if button_index == 0:  # Button 1 (Stop Game)
                self.confirm_stop_game(p)
            else:  # Button 2 (Cancel)
                self.show_main_menu(p)

        form = MessageForm(
            title=f"{ColorFormat.RED}Stop Game?{ColorFormat.RESET}",
            content=f"{ColorFormat.WHITE}Are you sure you want to stop the current game?\n\n"
                    f"Current scores will be lost.{ColorFormat.RESET}",
            button1="Stop Game",
            button2="Cancel",
            on_submit=on_submit
        )

        player.send_form(form)

    def confirm_stop_game(self, player: Player):
        """Actually stop the game"""
        self.stop_game()
        player.send_message(f"{ColorFormat.YELLOW}Game stopped.{ColorFormat.RESET}")

    # ==================== Commands ====================

    def cmd_start_game(self, sender: CommandSender, command, args):
        """Handle /ctfstart command"""
        if self.start_game():
            sender.send_message(
                f"{ColorFormat.GREEN}CTF game started successfully!{ColorFormat.RESET}"
            )
            return True
        else:
            sender.send_error_message(
                "Failed to start game. Make sure all teams have flag areas, spawn points, and flag stands set!"
            )
            return False

    def cmd_stop_game(self, sender: CommandSender, command, args):
        """Handle /ctfstop command"""
        if not self.game_active:
            sender.send_error_message("No game is currently active!")
            return False

        self.stop_game()
        sender.send_message(f"{ColorFormat.YELLOW}Game stopped.{ColorFormat.RESET}")
        return True

    def cmd_set_flag_area(self, sender: CommandSender, command, args):
        """Handle /ctfsetflag command"""
        if len(args) < 7:
            sender.send_message(
                f"{ColorFormat.RED}Usage: /ctfsetflag <team> <x1> <y1> <z1> <x2> <y2> <z2>{ColorFormat.RESET}"
            )
            return False

        team_name = args[0].lower()
        if team_name not in self.teams:
            sender.send_error_message(f"Unknown team: {team_name}")
            return False

        try:
            x1, y1, z1 = float(args[1]), float(args[2]), float(args[3])
            x2, y2, z2 = float(args[4]), float(args[5]), float(args[6])

            # Get dimension from sender if player
            if isinstance(sender, Player):
                dimension_name = sender.dimension.name
            else:
                dimension_name = self.server.level.dimensions[0].name

            # Create area
            area = Area(dimension_name, x1, y1, z1, x2, y2, z2)
            self.teams[team_name].flag_area = area

            # Save config
            self.save_config()

            sender.send_message(
                f"{ColorFormat.GREEN}Flag area set for {team_name} team!{ColorFormat.RESET}"
            )
            return True
        except ValueError:
            sender.send_error_message("Invalid coordinates!")
            return False

    def cmd_set_spawn(self, sender: CommandSender, command, args):
        """Handle /ctfsetspawn command"""
        from endstone import Player

        if not isinstance(sender, Player):
            sender.send_error_message("Only players can set spawn points!")
            return False

        if len(args) < 1:
            sender.send_message(f"{ColorFormat.RED}Usage: /ctfsetspawn <team>{ColorFormat.RESET}")
            return False

        team_name = args[0].lower()
        if team_name not in self.teams:
            sender.send_error_message(f"Unknown team: {team_name}")
            return False

        # Set spawn to player's current location
        player = sender
        self.teams[team_name].spawn_location = player.location

        # Save config
        self.save_config()

        sender.send_message(
            f"{ColorFormat.GREEN}Spawn point set for {team_name} team!{ColorFormat.RESET}"
        )
        return True

    def cmd_set_flag_stand(self, sender: CommandSender, command, args):
        """Handle /ctfsetflagstand command"""
        from endstone import Player

        if not isinstance(sender, Player):
            sender.send_error_message("Only players can set flag stands!")
            return False

        if len(args) < 1:
            sender.send_message(f"{ColorFormat.RED}Usage: /ctfsetflagstand <team>{ColorFormat.RESET}")
            return False

        team_name = args[0].lower()
        if team_name not in self.teams:
            sender.send_error_message(f"Unknown team: {team_name}")
            return False

        # Set flag stand to player's current location
        player = sender
        self.teams[team_name].flag_stand_location = player.location

        # Save config
        self.save_config()

        sender.send_message(
            f"{ColorFormat.GREEN}Flag stand location set for {team_name} team!{ColorFormat.RESET}"
        )
        sender.send_message(
            f"{ColorFormat.YELLOW}The {team_name} banner will spawn here during games!{ColorFormat.RESET}"
        )
        return True

    def cmd_show_stats(self, sender: CommandSender, command, args):
        """Handle /ctfstats command"""
        sender.send_message(f"{ColorFormat.AQUA}═══ CTF Statistics ═══{ColorFormat.RESET}")

        if not self.game_active:
            sender.send_message(f"{ColorFormat.YELLOW}No game is currently active.{ColorFormat.RESET}")
        else:
            if self.game_time_remaining == -1:
                sender.send_message(f"{ColorFormat.WHITE}Time Remaining: Unlimited{ColorFormat.RESET}")
            else:
                minutes = self.game_time_remaining // 60
                seconds = self.game_time_remaining % 60
                sender.send_message(f"{ColorFormat.WHITE}Time Remaining: {minutes}:{seconds:02d}{ColorFormat.RESET}")

        sender.send_message(f"{ColorFormat.WHITE}Scores:{ColorFormat.RESET}")
        for team_name, team in self.teams.items():
            flag_status = "🏠 At Base" if team.flag_at_base else "🏴 Captured!"
            sender.send_message(
                f"  {team.color_format}{team_name.upper()}: {team.score}/{self.config_data['points_to_win']} {flag_status}{ColorFormat.RESET}"
            )

        return True

    def cmd_leave_team(self, sender: CommandSender, command, args):
        """Handle /ctfleaveteam command"""
        from endstone import Player

        if not isinstance(sender, Player):
            sender.send_error_message("Only players can leave teams!")
            return False

        player = sender
        if str(player.unique_id) not in self.player_teams:
            sender.send_message(f"{ColorFormat.YELLOW}You are not on a team.{ColorFormat.RESET}")
            return False

        self.remove_player_from_team(player)
        return True
