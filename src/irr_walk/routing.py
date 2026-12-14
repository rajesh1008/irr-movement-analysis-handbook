"""Two-level alert routing: local investigations survive a flat or suppressed group headline.

Rule (synthetic teaching policy): a local investigation opens when |local signed delta| >= local
trigger. The group bridge is a single object; every local case references it. A group alert is
'raised' when |group delta| >= group trigger, else 'below_trigger'; an analyst may set it to
'suppressed'. Neither state may close, merge or hide a local case.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, Union

Num = Union[int, str, Decimal]


def route_movements(group_id: str, local_moves: Dict[str, Num], local_trigger: Num,
                    group_trigger: Num, suppress_group_alert: bool = False) -> dict:
    moves = {k: Decimal(str(v)) for k, v in sorted(local_moves.items())}
    lt, gt = Decimal(str(local_trigger)), Decimal(str(group_trigger))
    group_delta = sum(moves.values(), Decimal(0))
    bridge_id = f"GB-{group_id}"
    status = "raised" if abs(group_delta) >= gt else "below_trigger"
    if suppress_group_alert:
        status = "suppressed"
    cases = [{"case_id": f"LI-{group_id}-{e}", "entity_id": e, "signed_delta": d,
              "trigger": lt, "group_bridge_ref": bridge_id, "status": "open"}
             for e, d in moves.items() if abs(d) >= lt]
    state = {"group_bridge": {"bridge_id": bridge_id, "signed_delta": group_delta,
                              "lines": moves, "alert_status": status},
             "local_investigations": cases}
    assert sum(state["group_bridge"]["lines"].values(), Decimal(0)) == group_delta
    assert all(c["group_bridge_ref"] == bridge_id for c in cases)
    return state
