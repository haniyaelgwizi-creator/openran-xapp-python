from xapp.network_simulator import NetworkSimulator


class RICInterface:
    def __init__(self, seed=None):
        self.simulator = NetworkSimulator(seed=seed)

    def receive_kpis(self):
        return self.simulator.get_kpis()

    def advance(self):
        return self.simulator.advance()

    def send_decision(self, source, target, users):
        print(f"Demande de HANDOVER : {source.cell_id} -> {target.cell_id} ({users} UE)")
        result = self.simulator.handover(source, target, users)
        print("Handover réussi" if result else "Handover refusé")
        return result
