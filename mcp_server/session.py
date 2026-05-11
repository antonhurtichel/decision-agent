import pyagrum as gum


class IDSession:
    def __init__(self):
        self.net: gum.InfluenceDiagram = gum.InfluenceDiagram()
        self.node_ids: dict[str, int] = {}

    def get_id(self, name: str) -> int:
        if name not in self.node_ids:
            raise KeyError(f"Node '{name}' not found")
        return self.node_ids[name]

    def reset(self):
        self.net = gum.InfluenceDiagram()
        self.node_ids = {}

    def graph_state(self) -> dict:
        # 1. Nodos y caché de información
        nodes = []
        node_info = {}

        for node_id in self.net.nodes():
            var = self.net.variable(node_id)
            name = var.name()

            if self.net.isChanceNode(node_id):
                node_type = "chance"
            elif self.net.isDecisionNode(node_id):
                node_type = "decision"
            elif self.net.isUtilityNode(node_id):
                node_type = "utility"
            else:
                node_type = "unknown"

            states = [var.label(i) for i in range(var.domainSize())] if node_type != "utility" else None

            nodes.append({"name": name, "type": node_type, "states": states})

            node_info[name] = {"id": node_id, "type": node_type, "var": var}

        # 2. Arcos
        arcs = [{"from": self.net.variable(p).name(), "to": self.net.variable(c).name()} for p, c in self.net.arcs()]

        # 3. CPTs (chance nodes)
        cpts = {}
        for name, info in node_info.items():
            if info["type"] != "chance":
                continue

            pot = self.net.cpt(info["id"])
            # En pyAgrum, la variable del nodo suele ser la última en el potencial de su CPT
            child_var = info["var"]
            # Obtenemos los nombres de las variables que son padres (las demás en el potencial)
            parents_names = [pot.variable(i).name() for i in range(pot.nbrDim()) if pot.variable(i).name() != name]

            entries = []
            # Iteramos usando Instantiation
            inst = gum.Instantiation(pot)
            inst.setFirst()

            while not inst.end():
                parents_assignment = []
                for p_name in parents_names:
                    # Accedemos al valor actual de la variable p_name en la instanciación
                    v_id = inst.val(p_name)
                    # Buscamos la variable en la red para obtener el label
                    p_label = self.net.variable(p_name).label(v_id)
                    parents_assignment.append([p_name, p_label])

                # Probabilidades para cada estado del nodo hijo
                probabilities = {}
                for i in range(child_var.domainSize()):
                    inst.chgVal(child_var, i)
                    probabilities[child_var.label(i)] = float(pot.get(inst))

                entries.append({"parents_assignment": parents_assignment, "probabilities": probabilities})

                # Avanzamos la instanciación saltando los estados del hijo para no repetir filas
                inst.incNotVar(child_var)

            cpts[name] = entries

        # 4. Utilities
        utilities = {}
        for name, info in node_info.items():
            if info["type"] != "utility":
                continue

            pot = self.net.utility(info["id"])
            vars_in_pot = [pot.variable(i).name() for i in range(pot.nbrDim())]

            entries = []
            inst = gum.Instantiation(pot)
            inst.setFirst()

            while not inst.end():
                assignment = []
                for v_name in vars_in_pot:
                    v_id = inst.val(v_name)
                    label = self.net.variable(v_name).label(v_id)
                    assignment.append([v_name, label])

                entries.append({"assignment": assignment, "value": float(pot.get(inst))})
                inst.inc()

            utilities[name] = entries

        return {"nodes": nodes, "arcs": arcs, "cpts": cpts, "utilities": utilities}


session = IDSession()
