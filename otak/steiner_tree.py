"""
Steiner Tree KMB Algorithm - The Architect
Membuat topologi jaringan global sebelum A* melakukan eksekusi.
"""
import numpy as np
from collections import defaultdict
import math


class SteinerTreeKMB:
    """
    KMB (Kou-Markkowsky-Berman) Approximation Algorithm.
    Output: Segmen jalur + Steiner Points (junction points)
    """

    def __init__(self, grid=None):
        self.grid = grid
        self.w = grid.shape[0] if grid is not None else 0
        self.h = grid.shape[1] if grid is not None else 0

    def compute(self, terminals):
        """
        Utama: Hitung Steiner Tree dari terminal nodes.
        Args:
            terminals: List of (x, y) tuples
        Returns:
            dict: {
                'edges': [(p1, p2), ...],
                'steiner_points': [(x, y), ...],
                'all_nodes': set of all nodes (terminals + steiner)
            }
        """
        if len(terminals) < 2:
            return {'edges': [], 'steiner_points': [], 'all_nodes': set(terminals)}

        print(f"[Steiner] Computing for {len(terminals)} terminals...")

        # Step 1: Full Graph - hitung distance antar semua terminal
        full_graph = self._build_full_graph(terminals)

        # Step 2: MST dari complete graph
        mst_edges = self._prim_mst(full_graph, terminals)

        # Step 3: Find Steiner points (metric closure)
        steiner_points = self._find_steiner_points(mst_edges, terminals)

        # Step 4: Build final edges
        all_nodes = list(terminals) + steiner_points
        final_edges = self._connect_all_nodes(all_nodes, steiner_points)

        # Step 5: PRUNE - Hapus non-terminal nodes dengan degree <= 1
        pruned_edges = self._prune_tree(final_edges, terminals)

        print(f"[Steiner] Found {len(steiner_points)} Steiner points, {len(pruned_edges)} edges (pruned)")

        all_nodes_pruned = set()
        for p1, p2 in pruned_edges:
            all_nodes_pruned.add(p1)
            all_nodes_pruned.add(p2)

        return {
            'edges': pruned_edges,
            'steiner_points': steiner_points,
            'all_nodes': all_nodes_pruned,
            'terminals': terminals
        }

    def _build_full_graph(self, terminals):
        """Build complete graph dengan distance costs."""
        n = len(terminals)
        graph = {}

        for i in range(n):
            for j in range(i + 1, n):
                dist = self._distance(terminals[i], terminals[j])
                graph[(i, j)] = dist

        return graph

    def _distance(self, p1, p2):
        """Euclidean distance dengan grid awareness."""
        if self.grid is not None:
            x1, y1 = p1
            x2, y2 = p2
            # Manhattan distance sebagai proxy
            return abs(x1 - x2) + abs(y1 - y2)
        return math.sqrt((p1[0] - p2[0])**2 + (p1[1] - p2[1])**2)

    def _prim_mst(self, graph, terminals):
        """Prim's Algorithm untuk MST dari complete graph."""
        n = len(terminals)
        if n == 0:
            return []

        in_mst = [False] * n
        min_edge = [float('inf')] * n
        parent = [-1] * n

        min_edge[0] = 0

        edges = []

        for _ in range(n):
            u = min(range(n), key=lambda i: min_edge[i] if not in_mst[i] else float('inf'))
            in_mst[u] = True

            if parent[u] != -1:
                edges.append((terminals[parent[u]], terminals[u]))

            for v in range(n):
                if not in_mst[v]:
                    dist = graph.get((min(u, v), max(u, v)), float('inf'))
                    if dist < min_edge[v]:
                        min_edge[v] = dist
                        parent[v] = u

        return edges

    def _find_steiner_points(self, mst_edges, terminals):
        """Find potential Steiner points dari MST topology."""
        steiner_points = []

        if not mst_edges:
            return steiner_points

        # Build adjacency dari MST
        adj = defaultdict(list)
        for p1, p2 in mst_edges:
            adj[p1].append(p2)
            adj[p2].append(p1)

        # Find junction points (degree > 2)
        for node in adj:
            if len(adj[node]) > 2:
                # Calculate centroid dari neighbors
                neighbors = adj[node]
                cx = sum(n[0] for n in neighbors) // len(neighbors)
                cy = sum(n[1] for n in neighbors) // len(neighbors)

                # Check if valid position
                if self.grid is not None:
                    if 0 <= cx < self.w and 0 <= cy < self.h:
                        if self.grid[cx, cy] == 0:  # Empty
                            steiner_points.append((cx, cy))

        # Also add midpoints untuk long edges
        for p1, p2 in mst_edges:
            dist = self._distance(p1, p2)
            if dist > 5:  # Long edge
                mx = (p1[0] + p2[0]) // 2
                my = (p1[1] + p2[1]) // 2
                if self.grid is not None:
                    if 0 <= mx < self.w and 0 <= my < self.h:
                        if self.grid[mx, my] == 0 and (mx, my) not in steiner_points:
                            steiner_points.append((mx, my))

        return steiner_points

    def _prune_tree(self, edges, terminals):
        """
        Prune non-terminal nodes dengan degree <= 1 secara iteratif.
        Ini memastikan 'Kuli' (A*) menerima denah yang sudah dipangkas bersih.
        """
        if not edges:
            return edges

        terminals_set = set(terminals)
        adj = defaultdict(list)
        for p1, p2 in edges:
            adj[p1].append(p2)
            adj[p2].append(p1)

        pruned_edges = list(edges)
        changed = True

        iteration = 0
        while changed:
            changed = False
            iteration += 1
            print(f"[PruneTree] Iterasi {iteration}, edges={len(pruned_edges)}")

            adj = defaultdict(list)
            for p1, p2 in pruned_edges:
                adj[p1].append(p2)
                adj[p2].append(p1)

            nodes_to_remove = []
            for node in adj:
                if node in terminals_set:
                    continue

                degree = len(adj[node])
                if degree <= 1:
                    nodes_to_remove.append(node)

            if nodes_to_remove:
                nodes_set = set(nodes_to_remove)
                new_edges = []
                for p1, p2 in pruned_edges:
                    if p1 not in nodes_set and p2 not in nodes_set:
                        new_edges.append((p1, p2))

                if len(new_edges) < len(pruned_edges):
                    pruned_edges = new_edges
                    changed = True
                    print(f"[PruneTree]  Dihapus {len(nodes_to_remove)} nodes, sisa {len(pruned_edges)} edges")

        print(f"[PruneTree] Selesai: {len(pruned_edges)} edges setelah {iteration} iterasi")
        return pruned_edges

    def _connect_all_nodes(self, all_nodes, steiner_points):
        """Connect semua nodes (terminals + steiner) dengan MST."""
        if len(all_nodes) < 2:
            return []

        # Build complete graph
        graph = {}
        n = len(all_nodes)
        for i in range(n):
            for j in range(i + 1, n):
                graph[(i, j)] = self._distance(all_nodes[i], all_nodes[j])

        # MST
        in_mst = [False] * n
        min_edge = [float('inf')] * n
        parent = [-1] * n
        min_edge[0] = 0

        edges = []

        for _ in range(n):
            u = min(range(n), key=lambda i: min_edge[i] if not in_mst[i] else float('inf'))
            in_mst[u] = True

            if parent[u] != -1:
                edges.append((all_nodes[parent[u]], all_nodes[u]))

            for v in range(n):
                if not in_mst[v]:
                    dist = graph.get((min(u, v), max(u, v)), float('inf'))
                    if dist < min_edge[v]:
                        min_edge[v] = dist
                        parent[v] = u

        return edges


def demo():
    """Demo sederhana."""
    # Mock grid
    grid = np.zeros((50, 50), dtype=np.int8)

    terminals = [
        (10, 10), (30, 10), (10, 30), (30, 30), (20, 20)
    ]

    steiner = SteinerTreeKMB(grid)
    result = steiner.compute(terminals)

    print(f"Terminals: {len(terminals)}")
    print(f"Steiner Points: {len(result['steiner_points'])}")
    print(f"Edges: {len(result['edges'])}")
    print(f"Steiner Points: {result['steiner_points']}")
    print(f"Edges: {result['edges']}")


if __name__ == "__main__":
    demo()