#!/usr/bin/env python3
"""
AutoDuct Brain (Otak) - PC Side Controller
Mindustry Auto Duct System - Android Build 157.4

Architecture: Mod (Body/Sensor) <-> ADB TCP <-> Brain (PC/Processor)
Protocol: JSON over TCP with 4-byte little-endian length header
"""

import asyncio
import json
import struct
import heapq
import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set
from enum import Enum, auto
from collections import defaultdict


# ============================================================================
# CONFIGURATION
# ============================================================================

HOST = "0.0.0.0"
PORT = 7777
BUFFER_SIZE = 65536

# A* Pathfinding Costs
BASE_MOVE_COST = 1.0
TURN_COST = 2.0
WALL_HUG_BONUS = 0.5  # Heuristic bonus for paths near walls
BRIDGE_COST = 5.0     # Cost to place a duct bridge


# ============================================================================
# ENUMS & DATA CLASSES
# ============================================================================

class SystemState(Enum):
    IDLE = auto()
    DISTANCE_SET = auto()
    SCANNED = auto()
    SELECTED = auto()
    ANALYZED = auto()
    BUILDING = auto()
    COMPLETE = auto()


@dataclass
class TileData:
    x: int
    y: int
    packed_pos: int
    floor_name: str
    floor_id: int
    overlay_name: Optional[str]
    overlay_id: int
    block_name: str
    block_id: int
    block_solid: bool
    block_rotate: bool
    block_size: int
    block_team: int
    is_buildable: bool


@dataclass
class BuildingData:
    id: str
    tile_x: int
    tile_y: int
    world_x: float
    world_y: float
    block_name: str
    block_localized: str
    rotation: int
    team_id: int
    health: float
    max_health: float
    efficiency: float
    enabled: bool
    has_items: bool
    has_liquids: bool
    has_power: bool
    items: List[Dict]
    liquids: List[Dict]
    power_status: float
    is_core: bool
    is_factory: bool
    is_drill: bool
    is_duct: bool
    is_storage: bool
    is_turret: bool
    input_directions: int
    output_directions: int
    accepted_items: List[str]
    output_items: List[str]
    is_jammed: bool
    duct_item_flowing: Optional[str]


@dataclass
class DuctData:
    tile_x: int
    tile_y: int
    duct_type: str
    rotation: int
    connected_to: List[Dict]
    item_moving: Optional[str]
    is_bridge_endpoint: bool
    bridge_linked_x: Optional[int]
    bridge_linked_y: Optional[int]


@dataclass
class ObstacleData:
    tile_x: int
    tile_y: int
    type: str
    blocks_ground: bool
    blocks_air: bool
    is_destructible: bool
    height: int


@dataclass
class PlayerState:
    unit_type: str
    world_x: float
    world_y: float
    tile_x: int
    tile_y: int
    facing_rotation: int
    build_range: float
    is_flying: bool
    is_mining: bool
    is_building: bool
    is_boosting: bool
    health: float
    max_health: float
    shield: float
    team_id: int
    selected_block: str
    inventory_items: List[Dict]


@dataclass
class GamePacket:
    timestamp: int
    packet_id: int
    radius_active: float
    player_center_tile_x: int
    player_center_tile_y: int
    player: PlayerState
    tiles: List[TileData]
    buildings: List[BuildingData]
    ducts: List[DuctData]
    obstacles: List[ObstacleData]
    global_resources: List[Dict]
    team_cores: List[Dict]


@dataclass
class PathNode:
    x: int
    y: int
    rotation: int  # 0=N, 1=E, 2=S, 3=W
    g_cost: float = 0.0
    h_cost: float = 0.0
    parent: Optional["PathNode"] = None

    @property
    def f_cost(self) -> float:
        return self.g_cost + self.h_cost

    def __lt__(self, other: "PathNode") -> bool:
        return self.f_cost < other.f_cost


# ============================================================================
# WORLD MODEL
# ============================================================================

class WorldModel:
    """In-memory representation of the game world within radius."""

    def __init__(self):
        self.tiles: Dict[Tuple[int, int], TileData] = {}
        self.buildings: Dict[str, BuildingData] = {}
        self.buildings_by_pos: Dict[Tuple[int, int], BuildingData] = {}
        self.ducts: Dict[Tuple[int, int], DuctData] = {}
        self.obstacles: Dict[Tuple[int, int], ObstacleData] = {}
        self.player: Optional[PlayerState] = None
        self.radius: float = 0.0
        self.last_update: int = 0

    def update(self, packet: GamePacket):
        """Update world model with new packet data."""
        self.radius = packet.radius_active
        self.player = packet.player
        self.last_update = packet.timestamp

        # Clear old data within radius (incremental update)
        center = (packet.player_center_tile_x, packet.player_center_tile_y)
        to_remove = [
            pos for pos in self.tiles
            if self._distance(pos, center) > self.radius
        ]
        for pos in to_remove:
            self.tiles.pop(pos, None)
            self.buildings_by_pos.pop(pos, None)
            self.ducts.pop(pos, None)
            self.obstacles.pop(pos, None)

        # Update tiles
        for tile in packet.tiles:
            pos = (tile.x, tile.y)
            self.tiles[pos] = tile

        # Update buildings
        self.buildings.clear()
        self.buildings_by_pos.clear()
        for b in packet.buildings:
            self.buildings[b.id] = b
            self.buildings_by_pos[(b.tile_x, b.tile_y)] = b

        # Update ducts
        for d in packet.ducts:
            self.ducts[(d.tile_x, d.tile_y)] = d

        # Update obstacles
        for o in packet.obstacles:
            self.obstacles[(o.tile_x, o.tile_y)] = o

    def _distance(self, pos1: Tuple[int, int], pos2: Tuple[int, int]) -> float:
        return math.sqrt((pos1[0] - pos2[0])**2 + (pos1[1] - pos2[1])**2)

    def get_building_at(self, x: int, y: int) -> Optional[BuildingData]:
        return self.buildings_by_pos.get((x, y))

    def get_tile_at(self, x: int, y: int) -> Optional[TileData]:
        return self.tiles.get((x, y))

    def is_walkable(self, x: int, y: int) -> bool:
        """Check if tile is walkable (not solid obstacle)."""
        tile = self.get_tile_at(x, y)
        if not tile:
            return False
        if tile.block_solid and tile.block_name not in ["air", "duct", "duct-router", "duct-bridge"]:
            return False
        obs = self.obstacles.get((x, y))
        if obs and obs.blocks_ground:
            return False
        return True

    def is_buildable(self, x: int, y: int) -> bool:
        """Check if tile can have a duct placed on it."""
        tile = self.get_tile_at(x, y)
        if not tile:
            return False
        return tile.is_buildable or tile.block_name == "air"

    def get_nearest_wall(self, x: int, y: int) -> float:
        """Get distance to nearest wall/obstacle for wall-hugging heuristic."""
        min_dist = float("inf")
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                check_pos = (x + dx, y + dy)
                if check_pos in self.obstacles or (self.tiles.get(check_pos) and self.tiles[check_pos].block_solid):
                    dist = abs(dx) + abs(dy)
                    if dist < min_dist:
                        min_dist = dist
        return min_dist if min_dist != float("inf") else 5.0


# ============================================================================
# A* PATHFINDING ENGINE
# ============================================================================

class AStarPathfinder:
    """A* pathfinding with Turn Cost and Wall-Hugging Heuristic."""

    def __init__(self, world: WorldModel):
        self.world = world

    def find_path(
        self,
        start: Tuple[int, int],
        goal: Tuple[int, int],
        source_rotation: int = 0,
        use_turn_cost: bool = True,
        use_wall_hug: bool = True,
        auto_bridge: bool = True
    ) -> Optional[List[PathNode]]:
        """
        Find optimal duct path from start to goal.

        Args:
            start: (tile_x, tile_y) of source building
            goal: (tile_x, tile_y) of destination building
            source_rotation: initial rotation (0=N, 1=E, 2=S, 3=W)
        """
        if not self.world.is_buildable(goal[0], goal[1]):
            return None

        open_set: List[PathNode] = []
        closed_set: Set[Tuple[int, int, int]] = set()

        start_node = PathNode(start[0], start[1], source_rotation)
        start_node.g_cost = 0
        start_node.h_cost = self._heuristic(start[0], start[1], goal[0], goal[1], use_wall_hug)
        heapq.heappush(open_set, start_node)

        while open_set:
            current = heapq.heappop(open_set)
            current_key = (current.x, current.y, current.rotation)

            if current_key in closed_set:
                continue
            closed_set.add(current_key)

            # Check if reached goal
            if (current.x, current.y) == goal:
                return self._reconstruct_path(current)

            # Explore neighbors
            neighbors = self._get_neighbors(current, auto_bridge)

            for neighbor in neighbors:
                neighbor_key = (neighbor.x, neighbor.y, neighbor.rotation)
                if neighbor_key in closed_set:
                    continue

                # Calculate costs
                move_cost = self._calculate_move_cost(current, neighbor, use_turn_cost)
                tentative_g = current.g_cost + move_cost

                # Check if this path is better
                if tentative_g < neighbor.g_cost or neighbor.g_cost == 0:
                    neighbor.g_cost = tentative_g
                    neighbor.h_cost = self._heuristic(
                        neighbor.x, neighbor.y, goal[0], goal[1], use_wall_hug
                    )
                    neighbor.parent = current
                    heapq.heappush(open_set, neighbor)

        return None  # No path found

    def _heuristic(self, x: int, y: int, goal_x: int, goal_y: int, use_wall_hug: bool) -> float:
        """Calculate heuristic with optional wall-hugging bonus."""
        # Manhattan distance
        h = abs(x - goal_x) + abs(y - goal_y)

        if use_wall_hug:
            # Bonus for being near walls (encourages wall-hugging paths)
            wall_dist = self.world.get_nearest_wall(x, y)
            if wall_dist <= 1:
                h *= WALL_HUG_BONUS  # Reduce cost for wall-adjacent tiles

        return h

    def _get_neighbors(self, node: PathNode, auto_bridge: bool) -> List[PathNode]:
        """Get valid neighbor tiles."""
        neighbors = []
        directions = [(0, -1, 0), (1, 0, 1), (0, 1, 2), (-1, 0, 3)]  # N, E, S, W

        for dx, dy, rot in directions:
            nx, ny = node.x + dx, node.y + dy

            # Check if buildable
            if self.world.is_buildable(nx, ny):
                neighbors.append(PathNode(nx, ny, rot))

            # Check for bridge possibility (gap/cliff)
            elif auto_bridge:
                # Check if we can bridge over (2 tiles gap)
                bx, by = node.x + dx * 2, node.y + dy * 2
                if self.world.is_buildable(bx, by):
                    # Bridge node - will be handled as special case
                    bridge_node = PathNode(bx, by, rot)
                    bridge_node.is_bridge = True  # Mark for special handling
                    neighbors.append(bridge_node)

        return neighbors

    def _calculate_move_cost(self, current: PathNode, neighbor: PathNode, use_turn_cost: bool) -> float:
        """Calculate movement cost including turn penalty."""
        cost = BASE_MOVE_COST

        if use_turn_cost and current.rotation != neighbor.rotation:
            cost += TURN_COST

        # Bridge penalty
        if hasattr(neighbor, "is_bridge") and neighbor.is_bridge:
            cost += BRIDGE_COST

        return cost

    def _reconstruct_path(self, node: PathNode) -> List[PathNode]:
        """Reconstruct path from goal to start."""
        path = []
        current: Optional[PathNode] = node
        while current:
            path.append(current)
            current = current.parent
        return path[::-1]  # Reverse to get start -> goal

    def calculate_cost(self, path: List[PathNode]) -> Dict[str, int]:
        """Calculate resource cost for the path."""
        duct_count = len(path)
        bridge_count = sum(1 for node in path if hasattr(node, "is_bridge") and node.is_bridge)

        # Duct cost: 1 beryllium per duct (adjust based on actual game costs)
        return {
            "beryllium": duct_count,
            "total_ducts": duct_count,
            "total_bridges": bridge_count
        }


# ============================================================================
# VALIDATION ENGINE
# ============================================================================

class ValidationEngine:
    """Validates user selections and build conditions."""

    def __init__(self, world: WorldModel):
        self.world = world

    def check_compatibility(self, source_id: str, dest_id: str) -> Tuple[bool, str]:
        """
        Check if source output matches destination input.

        Returns:
            (is_valid, message)
        """
        source = self.world.buildings.get(source_id)
        dest = self.world.buildings.get(dest_id)

        if not source or not dest:
            return False, "Building not found"

        # Get source outputs
        source_outputs = set(source.output_items)

        # Get destination inputs
        dest_inputs = set(dest.accepted_items)

        # Check if source outputs are accepted by destination
        if "all" in dest_inputs:
            return True, "Compatible"

        compatible = bool(source_outputs & dest_inputs)

        if not compatible:
            source_items = ", ".join(source.output_items) if source.output_items else "None"
            dest_items = ", ".join(dest.accepted_items) if dest.accepted_items else "None"
            return False, f"Target Mismatch: {source.block_localized} ({source_items}) → {dest.block_localized} (only accepts {dest_items})"

        return True, "Compatible"

    def check_resources(self, cost: Dict[str, int]) -> Tuple[bool, str]:
        """Check if team has enough resources."""
        for resource in self.world.global_resources:
            item_name = resource["item_name"]
            available = resource["total_amount"]
            needed = cost.get(item_name, 0)

            if needed > available:
                return False, f"Insufficient {item_name}: need {needed}, have {available}"

        return True, "Resources sufficient"

    def check_path_clear(self, path: List[PathNode]) -> Tuple[bool, str]:
        """Check if path is still clear (no new buildings blocking)."""
        for node in path:
            if not self.world.is_buildable(node.x, node.y):
                tile = self.world.get_tile_at(node.x, node.y)
                if tile and tile.block_name != "air":
                    return False, f"Path blocked at ({node.x}, {node.y}) by {tile.block_name}"

        return True, "Path clear"


# ============================================================================
# SEQUENCE CONTROLLER (STATE MACHINE)
# ============================================================================

class SequenceController:
    """Manages the locked sequence of operations."""

    def __init__(self):
        self.state = SystemState.IDLE
        self.selected_source: Optional[str] = None
        self.selected_dest: Optional[str] = None
        self.current_path: Optional[List[PathNode]] = None
        self.build_queue: List[PathNode] = []
        self.build_index: int = 0

    def can_set_distance(self) -> bool:
        return self.state in [SystemState.IDLE]

    def can_scan(self) -> bool:
        return self.state in [SystemState.IDLE, SystemState.DISTANCE_SET]

    def can_select(self) -> bool:
        return self.state == SystemState.SCANNED

    def can_analyze(self) -> bool:
        return self.state == SystemState.SELECTED and self.selected_source and self.selected_dest

    def can_run(self) -> bool:
        return self.state == SystemState.ANALYZED and self.current_path is not None

    def can_stop(self) -> bool:
        return self.state == SystemState.BUILDING

    def set_distance(self):
        if self.can_set_distance():
            self.state = SystemState.DISTANCE_SET
            return True
        return False

    def set_scanned(self):
        if self.can_scan():
            self.state = SystemState.SCANNED
            return True
        return False

    def set_selected(self, source_id: str, dest_id: str):
        if self.can_select():
            self.selected_source = source_id
            self.selected_dest = dest_id
            self.state = SystemState.SELECTED
            return True
        return False

    def set_analyzed(self, path: List[PathNode]):
        if self.can_analyze():
            self.current_path = path
            self.state = SystemState.ANALYZED
            return True
        return False

    def set_building(self):
        if self.can_run():
            self.build_queue = self.current_path.copy()
            self.build_index = 0
            self.state = SystemState.BUILDING
            return True
        return False

    def set_complete(self):
        if self.state == SystemState.BUILDING:
            self.state = SystemState.COMPLETE
            return True
        return False

    def reset(self):
        self.state = SystemState.IDLE
        self.selected_source = None
        self.selected_dest = None
        self.current_path = None
        self.build_queue = []
        self.build_index = 0

    def get_next_build_block(self) -> Optional[PathNode]:
        if self.state == SystemState.BUILDING and self.build_index < len(self.build_queue):
            block = self.build_queue[self.build_index]
            self.build_index += 1
            return block
        return None

    def is_build_complete(self) -> bool:
        return self.build_index >= len(self.build_queue)


# ============================================================================
# COMMAND GENERATOR
# ============================================================================

class CommandGenerator:
    """Generates commands to send back to the Mod."""

    @staticmethod
    def render_labels(buildings: List[BuildingData]) -> Dict:
        labels = []
        colors = {"core": "#00FF00", "factory": "#FFFF00", "drill": "#00FFFF", "duct": "#888888"}

        for b in buildings:
            color = "#FFFFFF"
            if b.is_core:
                color = colors["core"]
            elif b.is_factory:
                color = colors["factory"]
            elif b.is_drill:
                color = colors["drill"]

            labels.append({
                "id": b.id,
                "tile_x": b.tile_x,
                "tile_y": b.tile_y,
                "text": b.id,
                "color": color
            })

        return {"type": "render_label", "labels": labels}

    @staticmethod
    def render_ghost(path: List[PathNode], cost: Dict[str, int]) -> Dict:
        ghost_path = []
        for node in path:
            block = "duct"
            if hasattr(node, "is_bridge") and node.is_bridge:
                block = "duct-bridge"

            ghost_path.append({
                "tile_x": node.x,
                "tile_y": node.y,
                "rotation": node.rotation,
                "block": block
            })

        return {
            "type": "render_ghost",
            "path": ghost_path,
            "total_cost": [{"item_name": k, "amount": v} for k, v in cost.items() if k != "total_ducts" and k != "total_bridges"]
        }

    @staticmethod
    def build_at(tile_x: int, tile_y: int, rotation: int, block: str = "duct") -> Dict:
        return {
            "type": "build_at",
            "tile_x": tile_x,
            "tile_y": tile_y,
            "block": block,
            "rotation": rotation
        }

    @staticmethod
    def pan_camera(target_tile_x: int, target_tile_y: int, speed: str = "normal") -> Dict:
        return {
            "type": "pan_camera",
            "target_tile_x": target_tile_x,
            "target_tile_y": target_tile_y,
            "speed": speed
        }

    @staticmethod
    def show_notification(text: str, color: str = "#FFFFFF", duration: int = 3000) -> Dict:
        return {
            "type": "show_notification",
            "text": text,
            "color": color,
            "duration": duration
        }

    @staticmethod
    def set_button_state(button: str, state: str) -> Dict:
        return {
            "type": "set_button_state",
            "button": button,
            "state": state  # "active", "locked", "stop"
        }

    @staticmethod
    def clear_ghost() -> Dict:
        return {"type": "clear_ghost"}

    @staticmethod
    def clear_labels() -> Dict:
        return {"type": "clear_labels"}

    @staticmethod
    def abort_all() -> Dict:
        return {"type": "abort_all"}


# ============================================================================
# BRAIN CORE
# ============================================================================

class AutoDuctBrain:
    """Main brain controller - processes data and makes decisions."""

    def __init__(self):
        self.world = WorldModel()
        self.pathfinder = AStarPathfinder(self.world)
        self.validator = ValidationEngine(self.world)
        self.sequence = SequenceController()
        self.cmd_gen = CommandGenerator()
        self.connected = False
        self.writer: Optional[asyncio.StreamWriter] = None

    async def start_server(self, host: str = HOST, port: int = PORT):
        """Start TCP server to receive data from Mod."""
        server = await asyncio.start_server(self._handle_client, host, port)
        print(f"🧠 Otak berjalan di {host}:{port}")
        print(f"📱 Tunggu koneksi dari Mod Mindustry via ADB...")
        async with server:
            await server.serve_forever()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """Handle incoming connection from Mod."""
        self.connected = True
        self.writer = writer
        addr = writer.get_extra_info("peername")
        print(f"✅ Mod terhubung dari {addr}")

        # Send welcome
        await self._send_command({"type": "welcome", "status": "ready"})

        try:
            while True:
                # Read 4-byte length header
                header = await reader.read(4)
                if not header:
                    break

                length = struct.unpack("<I", header)[0]
                if length > BUFFER_SIZE:
                    print(f"⚠️ Paket terlalu besar: {length} bytes")
                    continue

                # Read payload
                payload = await reader.read(length)
                if not payload:
                    break

                # Parse and process
                try:
                    data = json.loads(payload.decode("utf-8"))
                    packet = self._parse_packet(data)
                    self.world.update(packet)

                    commands = self._process(packet)
                    for cmd in commands:
                        await self._send_command(cmd)

                except json.JSONDecodeError as e:
                    print(f"❌ JSON error: {e}")
                except Exception as e:
                    print(f"❌ Processing error: {e}")

        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"❌ Connection error: {e}")
        finally:
            self.connected = False
            self.writer = None
            writer.close()
            await writer.wait_closed()
            print("🔌 Mod terputus")

    def _parse_packet(self, data: Dict) -> GamePacket:
        """Parse JSON data into GamePacket."""
        header = data["header"]
        player_data = data["player"]

        player = PlayerState(
            unit_type=player_data["unit_type"],
            world_x=player_data["world_x"],
            world_y=player_data["world_y"],
            tile_x=player_data["tile_x"],
            tile_y=player_data["tile_y"],
            facing_rotation=player_data["facing_rotation"],
            build_range=player_data["build_range"],
            is_flying=player_data["is_flying"],
            is_mining=player_data["is_mining"],
            is_building=player_data["is_building"],
            is_boosting=player_data["is_boosting"],
            health=player_data["health"],
            max_health=player_data["max_health"],
            shield=player_data["shield"],
            team_id=player_data["team_id"],
            selected_block=player_data["selected_block"],
            inventory_items=player_data["inventory_items"]
        )

        tiles = [TileData(**t) for t in data.get("tiles", [])]
        buildings = [BuildingData(**b) for b in data.get("buildings", [])]
        ducts = [DuctData(**d) for d in data.get("ducts", [])]
        obstacles = [ObstacleData(**o) for o in data.get("obstacles", [])]

        return GamePacket(
            timestamp=header["timestamp"],
            packet_id=header["packet_id"],
            radius_active=header["radius_active"],
            player_center_tile_x=header["player_center_tile_x"],
            player_center_tile_y=header["player_center_tile_y"],
            player=player,
            tiles=tiles,
            buildings=buildings,
            ducts=ducts,
            obstacles=obstacles,
            global_resources=data.get("global", {}).get("team_resources", []),
            team_cores=data.get("global", {}).get("team_cores", [])
        )

    def _process(self, packet: GamePacket) -> List[Dict]:
        """Process packet and generate commands."""
        commands = []
        ui_events = packet.player  # Simplified - in real implementation, parse ui_events separately

        # Handle button presses (would come from ui_events in real implementation)
        # This is simplified - actual implementation needs proper event parsing

        state = self.sequence.state

        if state == SystemState.IDLE:
            # Waiting for Distance button
            commands.append(self.cmd_gen.set_button_state("D", "active"))
            commands.append(self.cmd_gen.set_button_state("S", "locked"))
            commands.append(self.cmd_gen.set_button_state("A", "locked"))
            commands.append(self.cmd_gen.set_button_state("R", "locked"))

        elif state == SystemState.DISTANCE_SET:
            # Distance set, ready to scan
            commands.append(self.cmd_gen.set_button_state("D", "active"))
            commands.append(self.cmd_gen.set_button_state("S", "active"))
            commands.append(self.cmd_gen.set_button_state("A", "locked"))
            commands.append(self.cmd_gen.set_button_state("R", "locked"))

        elif state == SystemState.SCANNED:
            # Scan complete, show labels
            if not hasattr(self, "_labels_shown"):
                commands.append(self.cmd_gen.render_labels(list(self.world.buildings.values())))
                self._labels_shown = True

            commands.append(self.cmd_gen.set_button_state("D", "active"))
            commands.append(self.cmd_gen.set_button_state("S", "active"))
            commands.append(self.cmd_gen.set_button_state("A", "locked"))
            commands.append(self.cmd_gen.set_button_state("R", "locked"))

            # Show instruction
            commands.append(self.cmd_gen.show_notification(
                "Tap building A (source) then B (destination)", "#00FFFF"
            ))

        elif state == SystemState.SELECTED:
            # Both source and destination selected
            commands.append(self.cmd_gen.set_button_state("D", "locked"))
            commands.append(self.cmd_gen.set_button_state("S", "locked"))
            commands.append(self.cmd_gen.set_button_state("A", "active"))
            commands.append(self.cmd_gen.set_button_state("R", "locked"))

        elif state == SystemState.ANALYZED:
            # Analysis complete, show ghost + cost
            commands.append(self.cmd_gen.set_button_state("D", "locked"))
            commands.append(self.cmd_gen.set_button_state("S", "locked"))
            commands.append(self.cmd_gen.set_button_state("A", "active"))
            commands.append(self.cmd_gen.set_button_state("R", "active"))

            # Show cost notification
            if self.sequence.current_path:
                cost = self.pathfinder.calculate_cost(self.sequence.current_path)
                commands.append(self.cmd_gen.show_notification(
                    f"Butuh {cost["beryllium"]} Beryllium - Tap R to build", "#00FF00"
                ))

        elif state == SystemState.BUILDING:
            # Building in progress
            commands.append(self.cmd_gen.set_button_state("D", "locked"))
            commands.append(self.cmd_gen.set_button_state("S", "locked"))
            commands.append(self.cmd_gen.set_button_state("A", "locked"))
            commands.append(self.cmd_gen.set_button_state("R", "stop"))

            # Get next block to build
            next_block = self.sequence.get_next_build_block()
            if next_block:
                # Check if in range
                player = self.world.player
                if player:
                    dist = math.sqrt(
                        (next_block.x - player.tile_x)**2 +
                        (next_block.y - player.tile_y)**2
                    )

                    if dist > player.build_range:
                        # Out of range - pan camera
                        commands.append(self.cmd_gen.pan_camera(
                            next_block.x, next_block.y
                        ))
                    else:
                        # In range - build
                        block_type = "duct"
                        if hasattr(next_block, "is_bridge") and next_block.is_bridge:
                            block_type = "duct-bridge"

                        commands.append(self.cmd_gen.build_at(
                            next_block.x, next_block.y, next_block.rotation, block_type
                        ))
            else:
                # Build complete
                self.sequence.set_complete()
                commands.append(self.cmd_gen.show_notification(
                    "Build complete!", "#00FF00", 5000
                ))
                commands.append(self.cmd_gen.clear_ghost())
                commands.append(self.cmd_gen.clear_labels())

        elif state == SystemState.COMPLETE:
            # Reset to idle
            commands.append(self.cmd_gen.set_button_state("D", "active"))
            commands.append(self.cmd_gen.set_button_state("S", "locked"))
            commands.append(self.cmd_gen.set_button_state("A", "locked"))
            commands.append(self.cmd_gen.set_button_state("R", "locked"))

            # Auto reset after delay
            # In real implementation, wait for user to press D again

        return commands

    async def _send_command(self, command: Dict):
        """Send command to Mod via TCP."""
        if self.writer and self.connected:
            payload = json.dumps(command).encode("utf-8")
            header = struct.pack("<I", len(payload))
            self.writer.write(header + payload)
            await self.writer.drain()

    # Public API for external control (e.g., from Telegram or CLI)

    def set_distance(self, radius: float) -> bool:
        """Set scan radius."""
        if self.sequence.set_distance():
            print(f"📏 Radius set to {radius}")
            return True
        return False

    def trigger_scan(self) -> bool:
        """Trigger scan."""
        if self.sequence.set_scanned():
            print("🔍 Scan triggered")
            self._labels_shown = False
            return True
        return False

    def select_buildings(self, source_id: str, dest_id: str) -> Tuple[bool, str]:
        """Select source and destination buildings."""
        if not self.sequence.can_select():
            return False, "Cannot select in current state"

        # Validate compatibility
        valid, msg = self.validator.check_compatibility(source_id, dest_id)
        if not valid:
            return False, msg

        if self.sequence.set_selected(source_id, dest_id):
            print(f"✅ Selected: {source_id} → {dest_id}")
            return True, "Selected successfully"
        return False, "Failed to set selection"

    def trigger_analysis(self) -> Tuple[bool, str]:
        """Run A* analysis."""
        if not self.sequence.can_analyze():
            return False, "Cannot analyze in current state"

        source = self.world.buildings.get(self.sequence.selected_source)
        dest = self.world.buildings.get(self.sequence.selected_dest)

        if not source or not dest:
            return False, "Source or destination not found"

        # Find path
        path = self.pathfinder.find_path(
            (source.tile_x, source.tile_y),
            (dest.tile_x, dest.tile_y),
            source.rotation
        )

        if not path:
            return False, "No path found between buildings"

        # Check resources
        cost = self.pathfinder.calculate_cost(path)
        has_resources, msg = self.validator.check_resources(cost)
        if not has_resources:
            return False, msg

        # Set analyzed
        if self.sequence.set_analyzed(path):
            print(f"📊 Analysis complete: {len(path)} tiles, {cost["beryllium"]} Beryllium")
            return True, f"Path: {len(path)} tiles, Cost: {cost["beryllium"]} Beryllium"
        return False, "Failed to set analyzed state"

    def trigger_build(self) -> Tuple[bool, str]:
        """Start building."""
        if not self.sequence.can_run():
            return False, "Cannot build in current state"

        # Final check
        valid, msg = self.validator.check_path_clear(self.sequence.current_path)
        if not valid:
            return False, msg

        if self.sequence.set_building():
            print("🏗️ Build started")
            return True, "Build started"
        return False, "Failed to start build"

    def stop_build(self) -> bool:
        """Stop building and reset."""
        self.sequence.reset()
        print("🛑 Build stopped, reset to IDLE")
        return True


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

async def main():
    brain = AutoDuctBrain()
    await brain.start_server()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Otak dihentikan")
