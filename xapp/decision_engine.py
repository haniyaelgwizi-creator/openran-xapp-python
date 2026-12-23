from dataclasses import dataclass

from xapp.config import MAX_TRANSFER, MIN_USERS
from xapp.kpi import KPI
from xapp.metrics_analyzer import MetricsAnalyzer
from xapp.network_simulator import safe_capacity


@dataclass(frozen=True)
class Handover:
    source: str
    target: str
    users: int


class DecisionEngine:
    def __init__(self):
        self.analyzer = MetricsAnalyzer()

    def decide(self, kpi: KPI):
        return "HANDOVER" if self.analyzer.is_congested(kpi) else "NO_ACTION"

    def plan(self, cells):
        """Plan real transfers on a copy; do not mutate the measured state."""
        shadow = [KPI(cell.cell_id, cell.users, cell.capacity) for cell in cells]
        result = []
        for source in sorted(shadow, key=lambda c: (-c.get_load(), c.cell_id)):
            while self.analyzer.is_congested(source):
                candidates = [
                    (target, safe_capacity(target.capacity, self.analyzer.threshold) - target.users)
                    for target in shadow if target is not source
                ]
                candidates = [(target, room) for target, room in candidates if room > 0]
                selected = min(
                    candidates, key=lambda item: (item[0].get_load(), -item[1], item[0].cell_id),
                    default=None,
                )
                if selected is None:
                    break
                target, room = selected
                count = min(MAX_TRANSFER, room, source.users - MIN_USERS)
                if count <= 0:
                    break
                result.append(Handover(source.cell_id, target.cell_id, count))
                source.users -= count
                target.users += count
        return result
