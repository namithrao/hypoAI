"""
Causal Structure Module - Build and manipulate causal DAGs.

Features:
- Convert literature relationships into directed acyclic graph (DAG)
- Validate acyclicity
- Topological sort for generation order
- Simple causal structure for MVP (correlations + role-based ordering)
"""

import logging
from typing import List, Dict, Set, Optional, Tuple
import networkx as nx

from ..models.synthesis_models import CausalEdge, CausalDAG
from ..models.literature_models import (
    Variable,
    Relationship,
    VariableRole,
    RelationshipType,
)

logger = logging.getLogger(__name__)


class CausalStructureBuilder:
    """
    Build causal DAG from literature relationships.

    For MVP:
    - Simple topological ordering based on variable roles
    - Confounders → Predictors → Mediators → Outcomes
    - Relationships map to directed edges

    Future:
    - Full Structural Causal Models (SCMs)
    - Interventional distributions
    - Counterfactual reasoning
    """

    # Role hierarchy for topological ordering (earlier roles come first)
    ROLE_HIERARCHY = {
        VariableRole.CONFOUNDER: 0,
        VariableRole.MODERATOR: 1,
        VariableRole.PREDICTOR: 2,
        VariableRole.MEDIATOR: 3,
        VariableRole.OUTCOME: 4,
    }

    def __init__(self):
        """Initialize causal structure builder."""
        self.graph: Optional[nx.DiGraph] = None

    def build_from_literature(
        self,
        variables: List[Variable],
        relationships: List[Relationship]
    ) -> CausalDAG:
        """
        Build causal DAG from literature variables and relationships.

        Args:
            variables: List of variables with roles
            relationships: List of relationships between variables

        Returns:
            CausalDAG object with nodes, edges, topological order
        """
        logger.info("Building causal DAG from literature...")

        # Create directed graph
        G = nx.DiGraph()

        # Add nodes with role metadata
        node_roles = {}
        for var in variables:
            G.add_node(var.name)
            node_roles[var.name] = var.role

        logger.info(f"Added {len(G.nodes)} nodes")

        # Add edges from relationships
        edges_added = []
        for rel in relationships:
            # Determine edge direction based on relationship type and variable roles
            source, target = self._determine_edge_direction(
                rel.var1,
                rel.var2,
                rel.type,
                node_roles
            )

            if source and target:
                # Add edge
                G.add_edge(source, target)

                # Create CausalEdge object
                edge = CausalEdge(
                    source=source,
                    target=target,
                    strength=rel.strength.value if rel.strength else "unknown",
                    effect_size=rel.effect_size.value if rel.effect_size else None,
                    citation=rel.citations[0] if rel.citations else None
                )
                edges_added.append(edge)

                logger.debug(f"Added edge: {source} → {target}")

        logger.info(f"Added {len(edges_added)} edges")

        # Check for cycles
        if not nx.is_directed_acyclic_graph(G):
            logger.warning("Graph contains cycles, attempting to break cycles...")
            G = self._break_cycles(G, node_roles)

            if not nx.is_directed_acyclic_graph(G):
                raise ValueError("Could not create acyclic graph from relationships")

        # Topological sort
        try:
            topo_order = list(nx.topological_sort(G))
        except nx.NetworkXError as e:
            logger.error(f"Topological sort failed: {e}")
            # Fallback: order by role hierarchy
            topo_order = self._fallback_topological_order(list(G.nodes), node_roles)

        logger.info(f"Topological order: {' → '.join(topo_order)}")

        # Store graph
        self.graph = G

        # Create CausalDAG object
        causal_dag = CausalDAG(
            nodes=list(G.nodes),
            edges=edges_added,
            topological_order=topo_order,
            is_acyclic=True
        )

        return causal_dag

    def _determine_edge_direction(
        self,
        var1: str,
        var2: str,
        rel_type: RelationshipType,
        node_roles: Dict[str, VariableRole]
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Determine edge direction based on relationship type and variable roles.

        Args:
            var1: First variable name
            var2: Second variable name
            rel_type: Relationship type
            node_roles: Dict mapping variable name → role

        Returns:
            (source, target) tuple, or (None, None) if direction cannot be determined
        """
        role1 = node_roles.get(var1)
        role2 = node_roles.get(var2)

        # If either variable not found, skip
        if role1 is None or role2 is None:
            logger.warning(f"Cannot determine edge direction for {var1}-{var2}: missing role info")
            return (None, None)

        # For causal relationships, direction is explicit
        if rel_type in [RelationshipType.CAUSATION, RelationshipType.MEDIATION]:
            # Causation: use role hierarchy to determine direction
            rank1 = self.ROLE_HIERARCHY.get(role1, 999)
            rank2 = self.ROLE_HIERARCHY.get(role2, 999)

            if rank1 < rank2:
                return (var1, var2)
            elif rank2 < rank1:
                return (var2, var1)
            else:
                # Same role level, choose arbitrarily
                logger.warning(f"Same role level for {var1}-{var2}, choosing arbitrary direction")
                return (var1, var2)

        # For correlations, use role hierarchy
        elif rel_type == RelationshipType.CORRELATION:
            rank1 = self.ROLE_HIERARCHY.get(role1, 999)
            rank2 = self.ROLE_HIERARCHY.get(role2, 999)

            if rank1 < rank2:
                return (var1, var2)
            elif rank2 < rank1:
                return (var2, var1)
            else:
                # Correlation between same role level: no directed edge
                logger.debug(f"Correlation between same role level ({var1}, {var2}), skipping directed edge")
                return (None, None)

        # For confounding: confounder → both variables
        elif rel_type == RelationshipType.CONFOUNDING:
            if role1 == VariableRole.CONFOUNDER:
                return (var1, var2)
            elif role2 == VariableRole.CONFOUNDER:
                return (var2, var1)
            else:
                logger.warning(f"Confounding relationship but neither is confounder: {var1}-{var2}")
                return (None, None)

        # For interactions/moderation: moderator → outcome
        elif rel_type == RelationshipType.INTERACTION:
            if role1 == VariableRole.MODERATOR:
                return (var1, var2)
            elif role2 == VariableRole.MODERATOR:
                return (var2, var1)
            else:
                # Use role hierarchy
                rank1 = self.ROLE_HIERARCHY.get(role1, 999)
                rank2 = self.ROLE_HIERARCHY.get(role2, 999)
                return (var1, var2) if rank1 < rank2 else (var2, var1)

        else:
            logger.warning(f"Unknown relationship type: {rel_type}")
            return (None, None)

    def _break_cycles(
        self,
        G: nx.DiGraph,
        node_roles: Dict[str, VariableRole]
    ) -> nx.DiGraph:
        """
        Break cycles in graph by removing edges that violate role hierarchy.

        Args:
            G: NetworkX DiGraph with cycles
            node_roles: Dict mapping variable name → role

        Returns:
            DAG with cycles broken
        """
        # Find all cycles
        cycles = list(nx.simple_cycles(G))
        logger.warning(f"Found {len(cycles)} cycles in graph")

        G_copy = G.copy()

        # For each cycle, remove the edge that most violates role hierarchy
        for cycle in cycles:
            if len(cycle) < 2:
                continue

            # Find edge in cycle that goes from higher role to lower role
            worst_edge = None
            worst_violation = -999

            for i in range(len(cycle)):
                source = cycle[i]
                target = cycle[(i + 1) % len(cycle)]

                if not G_copy.has_edge(source, target):
                    continue

                source_rank = self.ROLE_HIERARCHY.get(node_roles.get(source), 999)
                target_rank = self.ROLE_HIERARCHY.get(node_roles.get(target), 999)

                # Violation: edge goes backwards (from later role to earlier role)
                violation = source_rank - target_rank

                if violation > worst_violation:
                    worst_violation = violation
                    worst_edge = (source, target)

            # Remove worst edge
            if worst_edge:
                G_copy.remove_edge(*worst_edge)
                logger.info(f"Removed edge {worst_edge[0]} → {worst_edge[1]} to break cycle")

        return G_copy

    def _fallback_topological_order(
        self,
        nodes: List[str],
        node_roles: Dict[str, VariableRole]
    ) -> List[str]:
        """
        Fallback topological ordering based solely on role hierarchy.

        Args:
            nodes: List of variable names
            node_roles: Dict mapping variable name → role

        Returns:
            List of nodes in topological order
        """
        logger.info("Using fallback role-based topological ordering")

        # Sort nodes by role hierarchy
        def role_rank(node: str) -> int:
            role = node_roles.get(node)
            return self.ROLE_HIERARCHY.get(role, 999)

        sorted_nodes = sorted(nodes, key=role_rank)
        return sorted_nodes

    def build_simple_dag(
        self,
        variable_names: List[str],
        variable_roles: Dict[str, VariableRole],
        correlations: Optional[List[Tuple[str, str]]] = None
    ) -> CausalDAG:
        """
        Build simple DAG based only on variable roles (no explicit relationships).

        Args:
            variable_names: List of variable names
            variable_roles: Dict mapping variable name → role
            correlations: Optional list of (var1, var2) correlation pairs

        Returns:
            CausalDAG with role-based structure
        """
        logger.info("Building simple role-based DAG...")

        # Create directed graph
        G = nx.DiGraph()

        # Add nodes
        for var_name in variable_names:
            G.add_node(var_name)

        # Add edges based on role hierarchy
        edges = []

        # For each pair of variables, add edge if source has earlier role than target
        for i, var1 in enumerate(variable_names):
            role1 = variable_roles.get(var1)
            rank1 = self.ROLE_HIERARCHY.get(role1, 999)

            for var2 in variable_names[i+1:]:
                role2 = variable_roles.get(var2)
                rank2 = self.ROLE_HIERARCHY.get(role2, 999)

                # Add edge from earlier role to later role
                if rank1 < rank2:
                    G.add_edge(var1, var2)
                    edges.append(CausalEdge(source=var1, target=var2))
                elif rank2 < rank1:
                    G.add_edge(var2, var1)
                    edges.append(CausalEdge(source=var2, target=var1))
                # Same rank: no edge (independent at same level)

        # Topological sort
        topo_order = self._fallback_topological_order(variable_names, variable_roles)

        logger.info(f"Built simple DAG: {len(G.nodes)} nodes, {len(edges)} edges")

        self.graph = G

        return CausalDAG(
            nodes=variable_names,
            edges=edges,
            topological_order=topo_order,
            is_acyclic=True
        )

    def get_parents(self, node: str) -> List[str]:
        """
        Get parent nodes (predecessors) of a given node.

        Args:
            node: Node name

        Returns:
            List of parent node names
        """
        if self.graph is None:
            raise ValueError("Graph not built yet")

        return list(self.graph.predecessors(node))

    def get_children(self, node: str) -> List[str]:
        """
        Get child nodes (successors) of a given node.

        Args:
            node: Node name

        Returns:
            List of child node names
        """
        if self.graph is None:
            raise ValueError("Graph not built yet")

        return list(self.graph.successors(node))

    def get_ancestors(self, node: str) -> Set[str]:
        """
        Get all ancestor nodes (transitive predecessors).

        Args:
            node: Node name

        Returns:
            Set of ancestor node names
        """
        if self.graph is None:
            raise ValueError("Graph not built yet")

        return nx.ancestors(self.graph, node)

    def export_graphviz(self, output_path: str):
        """
        Export DAG to Graphviz DOT format for visualization.

        Args:
            output_path: Path to save DOT file
        """
        if self.graph is None:
            raise ValueError("Graph not built yet")

        from networkx.drawing.nx_pydot import write_dot
        write_dot(self.graph, output_path)
        logger.info(f"Exported DAG to {output_path}")
