from itertools import combinations

from prometheus_client import Counter, Gauge

CELL_USERS = Gauge("cell_users", "Utilisateurs actuels", ["cell_id"])
CELL_LOAD = Gauge("cell_load_percent", "Charge actuelle (%)", ["cell_id"])
CELL_CONGESTED = Gauge("cell_congested", "Congestion actuelle", ["cell_id"])

CELL_USERS_BEFORE = Gauge("cell_users_before", "Utilisateurs avant décision", ["cell_id"])
CELL_LOAD_BEFORE = Gauge(
    "cell_load_before_percent", "Charge avant décision (%)", ["cell_id"]
)
CELL_CONGESTED_BEFORE = Gauge(
    "cell_congested_before", "Congestion avant décision", ["cell_id"]
)
CELL_CAPACITY = Gauge("cell_capacity", "Capacité en utilisateurs", ["cell_id"])
CELL_IN = Gauge("cell_handover_in_users", "UE transférés vers la cellule au dernier pas", ["cell_id"])
CELL_OUT = Gauge("cell_handover_out_users", "UE transférés depuis la cellule au dernier pas", ["cell_id"])
CELL_DELTA = Gauge("cell_traffic_delta_users", "Variation externe nette du trafic réellement admis", ["cell_id"])
HANDOVER_TOTAL = Counter("handover_total", "Nombre de transferts réussis")
HANDOVER_USERS_TOTAL = Counter("handover_users_total", "Utilisateurs transférés au total")
SIMULATION_STEP = Gauge("simulation_step", "Nombre de pas de simulation depuis le démarrage")
SIMULATION_TIME = Gauge("simulation_time_seconds", "Temps écoulé de simulation")
# Former metric name kept as an alias for existing custom queries.
SIMULATION_TIME_COMPAT = Gauge("simulation_replay_time_seconds", "Temps écoulé (ancien nom)")
LAST_UPDATE = Gauge("xapp_last_update_timestamp_seconds", "Date Unix du dernier calcul complet")

# The last successful handover remains visible across later simulation steps.
# Labels identify the actual source and destination, not a pre-recorded event.
LAST_HANDOVER_USERS = Gauge(
    "last_handover_users", "UE du dernier transfert réussi", ["source_cell", "target_cell"]
)
LAST_HANDOVER_TIME = Gauge("last_handover_time_seconds", "Date du dernier transfert réussi")
LAST_HANDOVER_SOURCE_BEFORE = Gauge(
    "last_handover_source_before_percent", "Source avant le dernier transfert (%)"
)
LAST_HANDOVER_SOURCE_AFTER = Gauge(
    "last_handover_source_after_percent", "Source après le dernier transfert (%)"
)
LAST_HANDOVER_TARGET_BEFORE = Gauge(
    "last_handover_target_before_percent", "Cible avant le dernier transfert (%)"
)
LAST_HANDOVER_TARGET_AFTER = Gauge(
    "last_handover_target_after_percent", "Cible après le dernier transfert (%)"
)

TRANSFER_ACTIVE = Gauge("handover_active", "Transfert en cours", ["source_cell", "target_cell"])

# Stable symmetric links for the native Grafana Canvas. Positive values mean
# the lower numbered cell sent UEs; negative values mean the reverse.
CANVAS_LINK_USERS = Gauge(
    "handover_canvas_flow_users", "Dernier transfert signé par liaison",
    ["cell_a", "cell_b"],
)
CANVAS_LINK_TIME = Gauge(
    "handover_canvas_flow_timestamp_seconds", "Horodatage du dernier transfert par liaison",
    ["cell_a", "cell_b"],
)


def init_canvas_links():
    for a, b in combinations((f"cell-{i}" for i in range(1, 5)), 2):
        CANVAS_LINK_USERS.labels(a, b).set(0)
        CANVAS_LINK_TIME.labels(a, b).set(0)


def record_canvas_handover(source, target, users, timestamp):
    a, b = sorted((source, target))
    CANVAS_LINK_USERS.labels(a, b).set(users if source == a else -users)
    CANVAS_LINK_TIME.labels(a, b).set(timestamp)


init_canvas_links()
