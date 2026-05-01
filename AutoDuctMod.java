package autoduct;

import arc.*;
import arc.graphics.*;
import arc.graphics.g2d.*;
import arc.input.*;
import arc.math.*;
import arc.scene.ui.*;
import arc.scene.ui.layout.*;
import arc.struct.*;
import arc.util.*;
import mindustry.*;
import mindustry.content.*;
import mindustry.game.*;
import mindustry.gen.*;
import mindustry.graphics.*;
import mindustry.input.*;
import mindustry.mod.*;
import mindustry.type.*;
import mindustry.ui.*;
import mindustry.world.*;
import mindustry.world.blocks.distribution.*;
import mindustry.world.blocks.production.*;
import mindustry.world.blocks.storage.*;
import mindustry.world.meta.*;
import mindustry.world.modules.*;

import java.io.*;
import java.net.*;
import java.nio.*;
import java.nio.charset.*;
import java.util.*;
import java.util.concurrent.*;

/**
 * AutoDuct Mod - Body/Sensor Module
 * Mindustry Android Build 157.4
 * 
 * Architecture: Mod (Body) <-> ADB TCP <-> Brain (PC)
 * Protocol: JSON over TCP with 4-byte little-endian length header
 */
public class AutoDuctMod extends Mod {

    // TCP Client to Brain
    private Socket brainSocket;
    private OutputStream brainOut;
    private InputStream brainIn;
    private Thread receiveThread;
    private boolean connected = false;
    private final String BRAIN_HOST = "localhost";
    private final int BRAIN_PORT = 7777;

    // Mod State
    private float activeRadius = 25f;
    private final Object lock = new Object();

    // UI Overlay
    private Table overlayTable;
    private TextButton btnDistance, btnScan, btnAnalysis, btnRun;
    private Label statusLabel;

    // Render Data
    private Seq<LabelData> renderLabels = new Seq<>();
    private Seq<GhostData> renderGhosts = new Seq<>();
    private Seq<NotificationData> notifications = new Seq<>();

    // Selection State
    private String selectedSource = null;
    private String selectedDest = null;
    private boolean isBuilding = false;
    private boolean waitingForPan = false;
    private int targetPanX, targetPanY;

    // Building ID counter
    private int buildingCounter = 0;
    private ObjectMap<Building, String> buildingIds = new ObjectMap<>();

    // Command Queue
    private Seq<Command> commandQueue = new Seq<>();

    @Override
    public void init() {
        Log.info("[AutoDuct] Mod initializing...");

        // Setup TCP connection to Brain
        setupConnection();

        // Setup UI Overlay
        setupUI();

        // Setup render hooks
        setupRenderHooks();

        // Setup input hooks
        setupInputHooks();

        // Start data streaming
        Timer.schedule(() -> {
            if (connected && Vars.player != null) {
                sendGameData();
            }
        }, 0, 1f / 60f); // 60 FPS

        // Process commands from Brain
        Timer.schedule(() -> {
            processCommands();
        }, 0, 1f / 30f); // 30 FPS command processing

        Log.info("[AutoDuct] Mod initialized successfully");
    }

    // ============================================================================
    // TCP CONNECTION
    // ============================================================================

    private void setupConnection() {
        Thread connectThread = new Thread(() -> {
            while (true) {
                try {
                    if (!connected) {
                        Log.info("[AutoDuct] Connecting to Brain at " + BRAIN_HOST + ":" + BRAIN_PORT);
                        brainSocket = new Socket(BRAIN_HOST, BRAIN_PORT);
                        brainOut = brainSocket.getOutputStream();
                        brainIn = brainSocket.getInputStream();
                        connected = true;
                        Log.info("[AutoDuct] Connected to Brain");

                        // Start receive thread
                        startReceiveThread();
                    }
                } catch (Exception e) {
                    Log.err("[AutoDuct] Connection failed: " + e.getMessage());
                    connected = false;
                    try {
                        Thread.sleep(2000);
                    } catch (InterruptedException ignored) {}
                }
            }
        });
        connectThread.setDaemon(true);
        connectThread.start();
    }

    private void startReceiveThread() {
        if (receiveThread != null && receiveThread.isAlive()) {
            receiveThread.interrupt();
        }

        receiveThread = new Thread(() -> {
            byte[] headerBuffer = new byte[4];

            while (connected && brainSocket != null && !brainSocket.isClosed()) {
                try {
                    // Read 4-byte length header
                    int read = brainIn.read(headerBuffer);
                    if (read < 4) {
                        if (read == -1) {
                            throw new IOException("Connection closed");
                        }
                        continue;
                    }

                    int length = ByteBuffer.wrap(headerBuffer).order(ByteOrder.LITTLE_ENDIAN).getInt();
                    if (length > 65536) {
                        Log.warn("[AutoDuct] Packet too large: " + length);
                        continue;
                    }

                    // Read payload
                    byte[] payload = new byte[length];
                    int totalRead = 0;
                    while (totalRead < length) {
                        int r = brainIn.read(payload, totalRead, length - totalRead);
                        if (r == -1) throw new IOException("Connection closed");
                        totalRead += r;
                    }

                    // Parse command
                    String json = new String(payload, StandardCharsets.UTF_8);
                    Command cmd = parseCommand(json);

                    synchronized (lock) {
                        commandQueue.add(cmd);
                    }

                } catch (Exception e) {
                    Log.err("[AutoDuct] Receive error: " + e.getMessage());
                    connected = false;
                    break;
                }
            }
        });
        receiveThread.setDaemon(true);
        receiveThread.start();
    }

    private void sendGameData() {
        try {
            String json = buildGameDataJson();
            byte[] payload = json.getBytes(StandardCharsets.UTF_8);
            byte[] header = ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(payload.length).array();

            synchronized (brainOut) {
                brainOut.write(header);
                brainOut.write(payload);
                brainOut.flush();
            }
        } catch (Exception e) {
            Log.err("[AutoDuct] Send error: " + e.getMessage());
            connected = false;
        }
    }

    // ============================================================================
    // DATA BUILDER
    // ============================================================================

    private String buildGameDataJson() {
        StringBuilder sb = new StringBuilder();

        Player player = Vars.player;
        if (player == null || player.unit() == null) return "{}";

        Unit unit = player.unit();
        int playerTileX = World.toTile(unit.x);
        int playerTileY = World.toTile(unit.y);

        // Header
        sb.append("{");
        sb.append(""header":{");
        sb.append(""timestamp":").append(Time.millis()).append(",");
        sb.append(""packet_id":").append(Time.time).append(",");
        sb.append(""radius_active":").append(activeRadius).append(",");
        sb.append(""player_center_tile_x":").append(playerTileX).append(",");
        sb.append(""player_center_tile_y":").append(playerTileY).append(",");
        sb.append(""player_world_x":").append(unit.x).append(",");
        sb.append(""player_world_y":").append(unit.y);
        sb.append("},");

        // Player State
        sb.append(""player":{");
        sb.append(""unit_type":"").append(unit.type.name).append("",");
        sb.append(""world_x":").append(unit.x).append(",");
        sb.append(""world_y":").append(unit.y).append(",");
        sb.append(""tile_x":").append(playerTileX).append(",");
        sb.append(""tile_y":").append(playerTileY).append(",");
        sb.append(""facing_rotation":").append((int)(unit.rotation / 90f) % 4).append(",");
        sb.append(""build_range":").append(unit.type.buildRange / 8f).append(","); // Convert to tiles
        sb.append(""is_flying":").append(unit.isFlying()).append(",");
        sb.append(""is_mining":").append(unit.mining()).append(",");
        sb.append(""is_building":").append(!unit.plans.isEmpty()).append(",");
        sb.append(""is_boosting":").append(unit.boosting).append(",");
        sb.append(""health":").append(unit.health).append(",");
        sb.append(""max_health":").append(unit.maxHealth).append(",");
        sb.append(""shield":").append(unit.shield).append(",");
        sb.append(""team_id":").append(player.team().id).append(",");

        // Selected block
        String selectedBlock = "none";
        if (!unit.plans.isEmpty()) {
            selectedBlock = unit.plans.first().block.name;
        }
        sb.append(""selected_block":"").append(selectedBlock).append("",");

        // Inventory
        sb.append(""inventory_items":[");
        if (unit.item() != null) {
            sb.append("{"item_name":"").append(unit.item().name).append("","amount":").append(unit.stack.amount).append("}");
        }
        sb.append("]");
        sb.append("},");

        // Tiles, Buildings, Ducts, Obstacles within radius
        Seq<TileData> tiles = new Seq<>();
        Seq<BuildingData> buildings = new Seq<>();
        Seq<DuctData> ducts = new Seq<>();
        Seq<ObstacleData> obstacles = new Seq<>();

        // Reset building IDs if needed
        if (buildingCounter == 0) {
            buildingIds.clear();
        }

        // Iterate tiles within radius
        int radiusTiles = (int)activeRadius;
        for (int dx = -radiusTiles; dx <= radiusTiles; dx++) {
            for (int dy = -radiusTiles; dy <= radiusTiles; dy++) {
                int tx = playerTileX + dx;
                int ty = playerTileY + dy;

                // Check distance
                if (Math.sqrt(dx*dx + dy*dy) > activeRadius) continue;

                Tile tile = Vars.world.tile(tx, ty);
                if (tile == null) continue;

                // Add tile data
                tiles.add(new TileData(tile));

                // Add building data if exists
                if (tile.build != null) {
                    Building b = tile.build;

                    // Assign ID if new
                    if (!buildingIds.containsKey(b)) {
                        buildingIds.put(b, String.valueOf((char)('A' + buildingCounter)));
                        buildingCounter++;
                    }

                    String bid = buildingIds.get(b);
                    buildings.add(new BuildingData(b, bid));

                    // Add duct data
                    if (b.block instanceof Duct || b.block instanceof DuctRouter || b.block instanceof ItemBridge) {
                        ducts.add(new DuctData(b, bid));
                    }
                }

                // Add obstacle data
                if (isObstacle(tile)) {
                    obstacles.add(new ObstacleData(tile));
                }
            }
        }

        // Serialize tiles
        sb.append(""tiles":[");
        for (int i = 0; i < tiles.size; i++) {
            if (i > 0) sb.append(",");
            sb.append(tiles.get(i).toJson());
        }
        sb.append("],");

        // Serialize buildings
        sb.append(""buildings":[");
        for (int i = 0; i < buildings.size; i++) {
            if (i > 0) sb.append(",");
            sb.append(buildings.get(i).toJson());
        }
        sb.append("],");

        // Serialize ducts
        sb.append(""ducts":[");
        for (int i = 0; i < ducts.size; i++) {
            if (i > 0) sb.append(",");
            sb.append(ducts.get(i).toJson());
        }
        sb.append("],");

        // Serialize obstacles
        sb.append(""obstacles":[");
        for (int i = 0; i < obstacles.size; i++) {
            if (i > 0) sb.append(",");
            sb.append(obstacles.get(i).toJson());
        }
        sb.append("],");

        // Global State
        sb.append(""global":{");
        sb.append(""team_resources":[");
        TeamData teamData = Vars.state.teams.get(player.team());
        if (teamData != null) {
            boolean first = true;
            for (Item item : Vars.content.items()) {
                int amount = teamData.items.get(item);
                if (amount > 0) {
                    if (!first) sb.append(",");
                    sb.append("{"item_name":"").append(item.name).append("","total_amount":").append(amount).append(","capacity":").append(teamData.itemCapacity).append("}");
                    first = false;
                }
            }
        }
        sb.append("],");

        sb.append(""team_cores":[");
        if (teamData != null) {
            boolean first = true;
            for (Building core : teamData.cores) {
                if (!first) sb.append(",");
                sb.append("{"tile_x":").append(core.tileX()).append(","tile_y":").append(core.tileY()).append(","block_name":"").append(core.block.name).append(""}");
                first = false;
            }
        }
        sb.append("],");

        sb.append(""wave_number":").append(Vars.state.wave).append(",");
        sb.append(""game_time":").append(Vars.state.tick / 60f).append(",");
        sb.append(""paused":").append(Vars.state.isPaused()).append(",");
        sb.append(""rules":{");
        sb.append(""infinite_resources":").append(Vars.state.rules.infiniteResources).append(",");
        sb.append(""wave_timer":").append(Vars.state.rules.waveTimer).append(",");
        sb.append(""unit_build_speed":").append(Vars.state.rules.unitBuildSpeed);
        sb.append("}");
        sb.append("},");

        // UI Events
        sb.append(""ui_events":{");
        sb.append(""button_pressed":null,"); // Would need proper input tracking
        sb.append(""tap_coordinates":null,");
        sb.append(""tapped_building_id":null,");
        sb.append(""active_menu":"").append(getActiveMenu()).append("",");
        sb.append(""build_queue":[");
        // Build queue
        for (int i = 0; i < unit.plans.size; i++) {
            if (i > 0) sb.append(",");
            BuildPlan plan = unit.plans.get(i);
            sb.append("{"tile_x":").append(plan.x).append(","tile_y":").append(plan.y).append(","block_name":"").append(plan.block.name).append("","progress":").append(plan.progress).append("}");
        }
        sb.append("],");
        sb.append(""notifications":[]"); // Would need to track game notifications
        sb.append("}");

        sb.append("}");

        return sb.toString();
    }

    // ============================================================================
    // DATA CLASSES
    // ============================================================================

    static class TileData {
        Tile tile;

        TileData(Tile tile) {
            this.tile = tile;
        }

        String toJson() {
            return "{" +
                ""tile_x":" + tile.x + "," +
                ""tile_y":" + tile.y + "," +
                ""packed_pos":" + tile.pos() + "," +
                ""floor_name":"" + tile.floor().name + ""," +
                ""floor_id":" + tile.floorID() + "," +
                ""overlay_name":" + (tile.overlay() != null ? """ + tile.overlay().name + """ : "null") + "," +
                ""overlay_id":" + (tile.overlay() != null ? tile.overlay().id : 0) + "," +
                ""block_name":"" + tile.block().name + ""," +
                ""block_id":" + tile.blockID() + "," +
                ""block_solid":" + tile.block().solid + "," +
                ""block_rotate":" + tile.block().rotate + "," +
                ""block_size":" + tile.block().size + "," +
                ""block_team":" + (tile.build != null ? tile.build.team.id : -1) + "," +
                ""block_data":" + tile.data + "," +
                ""is_buildable":" + (!tile.block().isAir() && tile.floor().placeableOn) +
                "}";
        }
    }

    static class BuildingData {
        Building building;
        String id;

        BuildingData(Building b, String id) {
            this.building = b;
            this.id = id;
        }

        String toJson() {
            StringBuilder items = new StringBuilder("[");
            if (building.items != null) {
                boolean first = true;
                for (Item item : Vars.content.items()) {
                    int amount = building.items.get(item);
                    if (amount > 0) {
                        if (!first) items.append(",");
                        items.append("{"item_name":"").append(item.name).append("","amount":").append(amount).append("}");
                        first = false;
                    }
                }
            }
            items.append("]");

            StringBuilder liquids = new StringBuilder("[");
            if (building.liquids != null) {
                boolean first = true;
                for (Liquid liquid : Vars.content.liquids()) {
                    float amount = building.liquids.get(liquid);
                    if (amount > 0.01f) {
                        if (!first) liquids.append(",");
                        liquids.append("{"liquid_name":"").append(liquid.name).append("","amount":").append(amount).append("}");
                        first = false;
                    }
                }
            }
            liquids.append("]");

            // Determine input/output directions and items
            int inputDirs = 0, outputDirs = 0;
            Seq<String> accepted = new Seq<>();
            Seq<String> outputs = new Seq<>();

            if (building.block instanceof CoreBlock) {
                inputDirs = 15; // All directions
                accepted.add("all");
            } else if (building.block instanceof GenericCrafter) {
                GenericCrafter crafter = (GenericCrafter) building.block;
                if (crafter.consumes != null && crafter.consumes.item != null) {
                    for (ItemStack stack : crafter.consumes.item.items) {
                        accepted.add(stack.item.name);
                    }
                }
                if (crafter.outputItem != null) {
                    outputs.add(crafter.outputItem.item.name);
                }
                // Default directions based on rotation
                inputDirs = 1 << ((building.rotation + 2) % 4); // Opposite of output
                outputDirs = 1 << building.rotation;
            } else if (building.block instanceof Drill) {
                outputs.addAll(getDrillOutputs((Drill) building.block));
                outputDirs = 1 << building.rotation;
            }

            return "{" +
                ""id":"" + id + ""," +
                ""tile_x":" + building.tileX() + "," +
                ""tile_y":" + building.tileY() + "," +
                ""world_x":" + building.x + "," +
                ""world_y":" + building.y + "," +
                ""block_name":"" + building.block.name + ""," +
                ""block_localized":"" + building.block.localizedName + ""," +
                ""rotation":" + building.rotation + "," +
                ""team_id":" + building.team.id + "," +
                ""health":" + building.health + "," +
                ""max_health":" + building.maxHealth + "," +
                ""efficiency":" + building.efficiency + "," +
                ""enabled":" + building.enabled + "," +
                ""sleeping":" + building.sleeping + "," +
                ""dead":" + building.dead + "," +
                ""has_items":" + building.block.hasItems + "," +
                ""has_liquids":" + building.block.hasLiquids + "," +
                ""has_power":" + building.block.hasPower + "," +
                ""items":" + items.toString() + "," +
                ""liquids":" + liquids.toString() + "," +
                ""power_status":" + (building.power != null ? building.power.status : 0) + "," +
                ""config":" + (building.config() != null ? """ + building.config() + """ : "null") + "," +
                ""proximity_ids":[]," + // Simplified
                ""is_core":" + (building.block instanceof CoreBlock) + "," +
                ""is_factory":" + (building.block instanceof GenericCrafter) + "," +
                ""is_drill":" + (building.block instanceof Drill) + "," +
                ""is_duct":" + (building.block instanceof Duct || building.block instanceof DuctRouter) + "," +
                ""is_storage":" + (building.block instanceof StorageBlock) + "," +
                ""is_turret":" + (building.block instanceof Turret) + "," +
                ""input_directions":" + inputDirs + "," +
                ""output_directions":" + outputDirs + "," +
                ""accepted_items":[" + accepted.toString(",", s -> """ + s + """) + "]," +
                ""output_items":[" + outputs.toString(",", s -> """ + s + """) + "]," +
                ""is_jammed":" + isJammed(building) + "," +
                ""duct_item_flowing":" + (getDuctItem(building) != null ? """ + getDuctItem(building) + """ : "null") +
                "}";
        }
    }

    static class DuctData {
        Building building;
        String id;

        DuctData(Building b, String id) {
            this.building = b;
            this.id = id;
        }

        String toJson() {
            Seq<Building> proximity = building.proximity;
            StringBuilder connected = new StringBuilder("[");
            boolean first = true;
            for (Building p : proximity) {
                if (p.block instanceof Duct || p.block instanceof DuctRouter) {
                    if (!first) connected.append(",");
                    connected.append("{"x":").append(p.tileX()).append(","y":").append(p.tileY()).append("}");
                    first = false;
                }
            }
            connected.append("]");

            boolean isBridge = building.block instanceof ItemBridge;
            int linkX = -1, linkY = -1;
            if (isBridge && building instanceof ItemBridge.ItemBridgeBuild) {
                ItemBridge.ItemBridgeBuild bridge = (ItemBridge.ItemBridgeBuild) building;
                if (bridge.link != -1) {
                    Tile linkTile = Vars.world.tile(bridge.link);
                    if (linkTile != null) {
                        linkX = linkTile.x;
                        linkY = linkTile.y;
                    }
                }
            }

            return "{" +
                ""tile_x":" + building.tileX() + "," +
                ""tile_y":" + building.tileY() + "," +
                ""duct_type":"" + building.block.name + ""," +
                ""rotation":" + building.rotation + "," +
                ""connected_to":" + connected.toString() + "," +
                ""item_moving":" + (getDuctItem(building) != null ? """ + getDuctItem(building) + """ : "null") + "," +
                ""is_bridge_endpoint":" + isBridge + "," +
                ""bridge_linked_x":" + (linkX != -1 ? linkX : "null") + "," +
                ""bridge_linked_y":" + (linkY != -1 ? linkY : "null") +
                "}";
        }
    }

    static class ObstacleData {
        Tile tile;

        ObstacleData(Tile tile) {
            this.tile = tile;
        }

        String toJson() {
            String type = "wall";
            if (tile.floor().isDeep()) type = "deep-water";
            else if (tile.floor().name.contains("slag")) type = "slag";
            else if (tile.block().name.contains("cliff")) type = "cliff";

            return "{" +
                ""tile_x":" + tile.x + "," +
                ""tile_y":" + tile.y + "," +
                ""type":"" + type + ""," +
                ""blocks_ground":" + (tile.block().solid || tile.floor().isDeep()) + "," +
                ""blocks_air":" + tile.block().blockAir + "," +
                ""is_destructible":" + tile.block().breakable + "," +
                ""height":" + (tile.floor().cliffHeight != null ? tile.floor().cliffHeight : 0) +
                "}";
        }
    }

    // ============================================================================
    // HELPER METHODS
    // ============================================================================

    private boolean isObstacle(Tile tile) {
        return tile.block().solid || tile.floor().isDeep() || tile.floor().name.contains("slag");
    }

    private boolean isJammed(Building building) {
        if (!(building.block instanceof Duct)) return false;
        // Simplified - would need actual item flow tracking
        return false;
    }

    private String getDuctItem(Building building) {
        if (building.items != null && building.items.total() > 0) {
            for (Item item : Vars.content.items()) {
                if (building.items.get(item) > 0) {
                    return item.name;
                }
            }
        }
        return null;
    }

    private Seq<String> getDrillOutputs(Drill drill) {
        Seq<String> outputs = new Seq<>();
        // Simplified - actual implementation would check drill.ore
        outputs.add("beryllium"); // Default for Erekir
        return outputs;
    }

    private String getActiveMenu() {
        if (Vars.ui.editor != null && Vars.ui.editor.isShown()) return "editor";
        if (Vars.ui.paused) return "pause";
        if (Vars.ui.database != null && Vars.ui.database.isShown()) return "core";
        return "none";
    }

    // ============================================================================
    // COMMAND PARSING & EXECUTION
    // ============================================================================

    private Command parseCommand(String json) {
        // Simplified JSON parsing - in production use proper JSON library
        Command cmd = new Command();
        cmd.rawJson = json;

        if (json.contains(""type":"render_label"")) cmd.type = "render_label";
        else if (json.contains(""type":"render_ghost"")) cmd.type = "render_ghost";
        else if (json.contains(""type":"clear_ghost"")) cmd.type = "clear_ghost";
        else if (json.contains(""type":"clear_labels"")) cmd.type = "clear_labels";
        else if (json.contains(""type":"show_notification"")) cmd.type = "show_notification";
        else if (json.contains(""type":"set_button_state"")) cmd.type = "set_button_state";
        else if (json.contains(""type":"build_at"")) cmd.type = "build_at";
        else if (json.contains(""type":"pan_camera"")) cmd.type = "pan_camera";
        else if (json.contains(""type":"abort_all"")) cmd.type = "abort_all";
        else if (json.contains(""type":"welcome"")) cmd.type = "welcome";

        return cmd;
    }

    private void processCommands() {
        Seq<Command> toProcess = new Seq<>();

        synchronized (lock) {
            toProcess.addAll(commandQueue);
            commandQueue.clear();
        }

        for (Command cmd : toProcess) {
            executeCommand(cmd);
        }
    }

    private void executeCommand(Command cmd) {
        switch (cmd.type) {
            case "render_label":
                renderLabels.clear();
                // Parse and add labels
                break;

            case "render_ghost":
                renderGhosts.clear();
                // Parse and add ghost blocks
                break;

            case "clear_ghost":
                renderGhosts.clear();
                break;

            case "clear_labels":
                renderLabels.clear();
                break;

            case "show_notification":
                // Extract text and show
                String text = extractString(cmd.rawJson, ""text":"", """);
                String color = extractString(cmd.rawJson, ""color":"", """);
                notifications.add(new NotificationData(text, color, Time.time));
                break;

            case "set_button_state":
                updateButtonStates(cmd.rawJson);
                break;

            case "build_at":
                executeBuild(cmd.rawJson);
                break;

            case "pan_camera":
                executePanCamera(cmd.rawJson);
                break;

            case "abort_all":
                resetAll();
                break;

            case "welcome":
                Log.info("[AutoDuct] Brain welcomed us");
                break;
        }
    }

    private void executeBuild(String json) {
        // Parse build coordinates and place duct
        int tx = extractInt(json, ""tile_x":");
        int ty = extractInt(json, ""tile_y":");
        int rotation = extractInt(json, ""rotation":");
        String block = extractString(json, ""block":"", """);

        // Create build plan
        Block toPlace = Vars.content.block(block);
        if (toPlace == null) toPlace = Blocks.duct;

        BuildPlan plan = new BuildPlan(tx, ty, rotation, toPlace);
        Vars.player.unit().addBuild(plan);
    }

    private void executePanCamera(String json) {
        int tx = extractInt(json, ""target_tile_x":");
        int ty = extractInt(json, ""target_tile_y":");

        targetPanX = tx;
        targetPanY = ty;
        waitingForPan = true;

        // Pan camera by moving player target
        float worldX = tx * 8f;
        float worldY = ty * 8f;
        Core.camera.position.set(worldX, worldY);
    }

    private void updateButtonStates(String json) {
        // Parse button states and update UI
        // Simplified - would update button colors/visibility
    }

    private void resetAll() {
        renderLabels.clear();
        renderGhosts.clear();
        notifications.clear();
        selectedSource = null;
        selectedDest = null;
        isBuilding = false;
        waitingForPan = false;
        buildingCounter = 0;
        buildingIds.clear();
    }

    // ============================================================================
    // UI SETUP
    // ============================================================================

    private void setupUI() {
        // Add overlay to HUD
        Vars.ui.hudGroup.fill(t -> {
            t.top().right();
            t.margin(10);

            // Button container
            Table buttonTable = new Table();

            // Distance button
            btnDistance = new TextButton("D", Styles.logict);
            btnDistance.clicked(() -> {
                activeRadius = (activeRadius >= 50) ? 10 : activeRadius + 5;
                sendButtonEvent("D");
            });
            buttonTable.add(btnDistance).size(50, 50).pad(2);

            // Scan button
            btnScan = new TextButton("S", Styles.logict);
            btnScan.clicked(() -> {
                buildingCounter = 0;
                buildingIds.clear();
                sendButtonEvent("S");
            });
            buttonTable.add(btnScan).size(50, 50).pad(2);

            // Analysis button
            btnAnalysis = new TextButton("A", Styles.logict);
            btnAnalysis.clicked(() -> {
                sendButtonEvent("A");
            });
            buttonTable.add(btnAnalysis).size(50, 50).pad(2);

            // Run button
            btnRun = new TextButton("R", Styles.logict);
            btnRun.clicked(() -> {
                if (isBuilding) {
                    sendButtonEvent("STOP");
                    isBuilding = false;
                } else {
                    sendButtonEvent("R");
                    isBuilding = true;
                }
            });
            buttonTable.add(btnRun).size(50, 50).pad(2);

            t.add(buttonTable);
        });

        // Add status label
        Vars.ui.hudGroup.fill(t -> {
            t.bottom().left();
            t.margin(10);
            statusLabel = new Label("AutoDuct: Ready");
            statusLabel.setColor(Color.cyan);
            t.add(statusLabel);
        });
    }

    // ============================================================================
    // RENDER HOOKS
    // ============================================================================

    private void setupRenderHooks() {
        // Draw labels and ghost blocks
        Events.run(EventType.Trigger.draw, () -> {
            // Draw labels
            for (LabelData label : renderLabels) {
                drawLabel(label);
            }

            // Draw ghost blocks
            for (GhostData ghost : renderGhosts) {
                drawGhost(ghost);
            }

            // Draw notifications
            drawNotifications();
        });
    }

    private void drawLabel(LabelData label) {
        if (Vars.player == null) return;

        float worldX = label.tileX * 8f;
        float worldY = label.tileY * 8f;

        // Only draw if on screen
        if (!Core.camera.bounds(Tmp.r1).contains(worldX, worldY)) return;

        // Draw text
        float screenX = Core.camera.project(worldX, worldY).x;
        float screenY = Core.camera.project(worldX, worldY).y;

        Draw.color(Color.valueOf(label.color));
        Fonts.outline.draw(label.text, screenX, screenY + 20, Align.center);
        Draw.color();
    }

    private void drawGhost(GhostData ghost) {
        if (Vars.player == null) return;

        float worldX = ghost.tileX * 8f;
        float worldY = ghost.tileY * 8f;

        // Draw semi-transparent duct preview
        Draw.color(Color.cyan, 0.3f);
        Fill.square(worldX, worldY, 4f);
        Draw.color();
    }

    private void drawNotifications() {
        float y = Core.graphics.getHeight() - 100;

        for (NotificationData notif : notifications) {
            if (Time.time - notif.time > 3000) continue; // 3 second duration

            Draw.color(Color.valueOf(notif.color));
            Fonts.outline.draw(notif.text, Core.graphics.getWidth() / 2f, y, Align.center);
            y -= 25;
        }

        Draw.color();
    }

    // ============================================================================
    // INPUT HOOKS
    // ============================================================================

    private void setupInputHooks() {
        // Tap to select buildings
        Events.run(EventType.Trigger.update, () -> {
            if (Core.input.isTouched() && !Core.scene.hasMouse()) {
                // Convert screen to world to tile
                Vec2 worldPos = Core.camera.unproject(Core.input.mouseX(), Core.input.mouseY());
                int tileX = World.toTile(worldPos.x);
                int tileY = World.toTile(worldPos.y);

                Tile tile = Vars.world.tile(tileX, tileY);
                if (tile != null && tile.build != null) {
                    String bid = buildingIds.get(tile.build);
                    if (bid != null) {
                        handleBuildingTap(bid);
                    }
                }
            }
        });
    }

    private void handleBuildingTap(String buildingId) {
        if (selectedSource == null) {
            selectedSource = buildingId;
            statusLabel.setText("Source: " + buildingId + " (tap destination)");
        } else if (selectedDest == null && !buildingId.equals(selectedSource)) {
            selectedDest = buildingId;
            statusLabel.setText("Route: " + selectedSource + " → " + selectedDest);

            // Send selection to brain
            sendSelectionEvent(selectedSource, selectedDest);
        }
    }

    // ============================================================================
    // EVENT SENDERS
    // ============================================================================

    private void sendButtonEvent(String button) {
        if (!connected) return;

        String json = "{"ui_events":{"button_pressed":"" + button + ""}}";
        sendRawJson(json);
    }

    private void sendSelectionEvent(String source, String dest) {
        if (!connected) return;

        String json = "{"ui_events":{"selected_source":"" + source + "","selected_dest":"" + dest + ""}}";
        sendRawJson(json);
    }

    private void sendRawJson(String json) {
        try {
            byte[] payload = json.getBytes(StandardCharsets.UTF_8);
            byte[] header = ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(payload.length).array();

            synchronized (brainOut) {
                brainOut.write(header);
                brainOut.write(payload);
                brainOut.flush();
            }
        } catch (Exception e) {
            Log.err("[AutoDuct] Failed to send event: " + e.getMessage());
        }
    }

    // ============================================================================
    // STRING PARSING HELPERS
    // ============================================================================

    private String extractString(String json, String key, String end) {
        int start = json.indexOf(key);
        if (start == -1) return "";
        start += key.length();
        int e = json.indexOf(end, start);
        if (e == -1) return "";
        return json.substring(start, e);
    }

    private int extractInt(String json, String key) {
        int start = json.indexOf(key);
        if (start == -1) return 0;
        start += key.length();
        int end = json.indexOf(",", start);
        if (end == -1) end = json.indexOf("}", start);
        if (end == -1) return 0;
        try {
            return Integer.parseInt(json.substring(start, end).trim());
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    // ============================================================================
    // DATA CLASSES FOR RENDER
    // ============================================================================

    static class LabelData {
        String id, text, color;
        int tileX, tileY;

        LabelData(String id, int x, int y, String text, String color) {
            this.id = id; this.tileX = x; this.tileY = y; this.text = text; this.color = color;
        }
    }

    static class GhostData {
        int tileX, tileY, rotation;
        String block;

        GhostData(int x, int y, int rot, String block) {
            this.tileX = x; this.tileY = y; this.rotation = rot; this.block = block;
        }
    }

    static class NotificationData {
        String text, color;
        float time;

        NotificationData(String text, String color, float time) {
            this.text = text; this.color = color; this.time = time;
        }
    }

    static class Command {
        String type = "";
        String rawJson = "";
    }
}
