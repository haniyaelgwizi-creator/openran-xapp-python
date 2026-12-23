import os
import random
from math import floor

from xapp.config import CONGESTION_THRESHOLD, INTERVAL_SECONDS, MIN_USERS
from xapp.kpi import KPI


def safe_capacity(capacity, threshold=CONGESTION_THRESHOLD):
    """Largest integer occupancy at or below the congestion threshold."""
    return floor(capacity * threshold / 100)


def generer_trafic(utilisateurs, capacite, rng, pic=False):
    """Generate external arrivals/departures from current occupancy, not a CSV."""
    arrivees = rng.randint(3, 8)
    if utilisateurs > 30:
        departs = rng.randint(8, 14)
    else:
        departs = rng.randint(2, 5)

    # Never disconnect the five resident UEs. Admission is capped by capacity.
    departs = min(departs, max(0, utilisateurs - MIN_USERS))
    if pic:
        # A synthetic flash crowd brings this randomly selected cell near capacity.
        # The number of requested arrivals depends on current occupancy.
        cible = rng.randint(safe_capacity(capacite) + 1, capacite)
        arrivees = max(arrivees, cible - (utilisateurs - departs))

    return max(MIN_USERS, min(capacite, utilisateurs + arrivees - departs))


class NetworkSimulator:
    """Generate traffic every five seconds while preserving actual handovers."""

    def __init__(self, seed=None):
        configured_seed = os.environ.get("TRAFFIC_SEED")
        self.rng = random.Random(seed if seed is not None else (int(configured_seed) if configured_seed else None))
        self.step = 0
        # Fixed, diverse initial state to demonstrate a first handover immediately.
        self.cells = [KPI(f"cell-{i}", users, 50)
                      for i, users in enumerate((26, 10, 38, 48), 1)]
        self.traffic_delta = {cell.cell_id: 0 for cell in self.cells}

    @property
    def time_s(self):
        return self.step * INTERVAL_SECONDS

    def advance(self):
        self.step += 1
        # One random hotspot with a 15% chance on ordinary ticks, and at least
        # one hotspot every three ticks (15 s) for a visible demonstration.
        hotspot = (
            self.rng.choice(self.cells)
            if self.step % 3 == 0 or self.rng.random() < 0.15
            else None
        )
        for cell in self.cells:
            previous = cell.users
            cell.users = generer_trafic(previous, cell.capacity, self.rng, pic=cell is hotspot)
            self.traffic_delta[cell.cell_id] = cell.users - previous
        return self.cells

    def get_kpis(self):
        return self.cells

    def handover(self, source, target, users):
        if (
            isinstance(users, int)
            and users > 0
            and source in self.cells
            and target in self.cells
            and source is not target
            and source.get_load() > CONGESTION_THRESHOLD
            and source.users - users >= MIN_USERS
            and target.users + users <= safe_capacity(target.capacity)
        ):
            source.users -= users
            target.users += users
            return True
        return False
