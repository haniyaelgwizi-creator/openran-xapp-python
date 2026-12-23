import logging
import time
from threading import Thread

from werkzeug.serving import make_server

from xapp import metrics as m
from xapp.config import ANIMATION_WINDOW_SECONDS, INTERVAL_SECONDS
from xapp.decision_engine import DecisionEngine
from xapp.http_api import create_api
from xapp.ric_interface import RICInterface
from xapp.state import StateStore


def main(ric=None, engine=None, state=None, animate=False, sleep=time.sleep):
    """Run one 5-second tick. Apply traffic once and animate actual handovers."""
    ric = ric or RICInterface()
    engine = engine or DecisionEngine()
    cells = ric.receive_kpis()
    sim = ric.simulator
    by_id = {cell.cell_id: cell for cell in cells}
    before = {cell.cell_id: cell.users for cell in cells}
    incoming = dict.fromkeys(before, 0)
    outgoing = dict.fromkeys(before, 0)
    threshold = engine.analyzer.threshold
    print(f"\nT={sim.time_s}s | pas {sim.step}")

    for cell in cells:
        cid = cell.cell_id
        load = cell.get_load()
        m.CELL_USERS_BEFORE.labels(cid).set(cell.users)
        m.CELL_LOAD_BEFORE.labels(cid).set(load)
        m.CELL_CONGESTED_BEFORE.labels(cid).set(int(load > threshold))
        m.CELL_CAPACITY.labels(cid).set(cell.capacity)
        m.CELL_DELTA.labels(cid).set(sim.traffic_delta[cid])

    def publish(transfer=None):
        m.TRANSFER_ACTIVE.clear()
        if transfer is not None:
            m.TRANSFER_ACTIVE.labels(transfer.source, transfer.target).set(1)
        for cell in cells:
            cid = cell.cell_id
            m.CELL_USERS.labels(cid).set(cell.users)
            m.CELL_LOAD.labels(cid).set(cell.get_load())
            m.CELL_CONGESTED.labels(cid).set(int(engine.analyzer.is_congested(cell)))
            m.CELL_IN.labels(cid).set(incoming[cid])
            m.CELL_OUT.labels(cid).set(outgoing[cid])
        m.SIMULATION_STEP.set(sim.step)
        m.SIMULATION_TIME.set(sim.time_s)
        m.SIMULATION_TIME_COMPAT.set(sim.time_s)
        m.LAST_UPDATE.set(time.time())
        if state is not None:
            state.publish({
                "elapsed_s": sim.step * INTERVAL_SECONDS,
                "step": sim.step, "threshold": threshold,
                "cells": [{"cell_id": cell.cell_id, "users": cell.users,
                           "capacity": cell.capacity, "load": round(cell.get_load(), 2)}
                          for cell in cells],
                "total_users": sum(cell.users for cell in cells),
                "transfer": {"source": transfer.source, "target": transfer.target,
                             "users": transfer.users} if transfer else None,
            })

    plan = engine.plan(cells)
    if not plan:
        publish()
    for transfer in plan:
        source, target = by_id[transfer.source], by_id[transfer.target]
        print(f"{source.cell_id} : {source.get_load():.1f}% -> HANDOVER")
        source_before, target_before = source.get_load(), target.get_load()
        publish(transfer)
        if animate:
            # The whole set of actions takes at most 2.5s, even with several
            # transfers. The next traffic update still occurs after 5s.
            sleep(ANIMATION_WINDOW_SECONDS / len(plan))
        if not ric.send_decision(source, target, transfer.users):
            raise RuntimeError("Un transfert planifié a été refusé.")
        outgoing[source.cell_id] += transfer.users
        incoming[target.cell_id] += transfer.users
        m.HANDOVER_TOTAL.inc()
        m.HANDOVER_USERS_TOTAL.inc(transfer.users)
        m.LAST_HANDOVER_USERS.clear()
        m.LAST_HANDOVER_USERS.labels(source.cell_id, target.cell_id).set(transfer.users)
        m.LAST_HANDOVER_SOURCE_BEFORE.set(source_before)
        m.LAST_HANDOVER_SOURCE_AFTER.set(source.get_load())
        m.LAST_HANDOVER_TARGET_BEFORE.set(target_before)
        m.LAST_HANDOVER_TARGET_AFTER.set(target.get_load())
        timestamp = time.time()
        m.LAST_HANDOVER_TIME.set(timestamp)
        m.record_canvas_handover(source.cell_id, target.cell_id, transfer.users, timestamp)
        print(f"{source.cell_id}: {source_before:.0f}% -> {source.get_load():.0f}% ; "
              f"{target.cell_id}: {target_before:.0f}% -> {target.get_load():.0f}%")

    if plan:
        publish()
    for cell in cells:
        print(f"{cell.cell_id} : {cell.get_load():.1f} % ({cell.users} UE)")
    assert sum(before.values()) == sum(cell.users for cell in cells), "Conservation des UE"
    return [{"cell_id": cell.cell_id, "before_users": before[cell.cell_id],
             "after_users": cell.users, "incoming": incoming[cell.cell_id],
             "outgoing": outgoing[cell.cell_id]} for cell in cells]


def run_forever():
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    ric = RICInterface()
    engine = DecisionEngine()
    state = StateStore()
    server = make_server("0.0.0.0", 8000, create_api(state), threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    print("API : http://localhost:8000/api/state | Métriques : /metrics")
    deadline = time.monotonic()
    try:
        while True:
            main(ric, engine, state, animate=True)
            deadline += INTERVAL_SECONDS
            time.sleep(max(0, deadline - time.monotonic()))
            ric.advance()
    finally:
        server.shutdown()


if __name__ == "__main__":
    try:
        run_forever()
    except KeyboardInterrupt:
        print("\nSimulation arrêtée.")
