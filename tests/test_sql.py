import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

import sql_oracle_check as chk
from irr_walk import run_workflow

DATA = Path(__file__).resolve().parents[1] / "data" / "opening_case"


def test_reconciliation_oracle_including_failing_variant():
    rows = {r["walk_id"]: r for r in chk.reconcile(chk.build())}
    assert set(rows) == set(chk.EXPECTED)
    for wid, (status, resid) in chk.EXPECTED.items():
        assert rows[wid]["check_status"] == status
        assert rows[wid]["computed_residual_k"] == resid


def test_sql_agrees_with_python():
    rows = {r["walk_id"]: r for r in chk.reconcile(chk.build(False))}
    for wid, fname in (("W-20261209-DRB-CLOSED", "walk_closed.json"), ("W-20261209-DRB-OPEN", "walk_open.json")):
        walk = run_workflow(DATA / fname)["walk"]
        assert Decimal(rows[wid]["computed_residual_k"]) == walk.residual * 1000


def test_parameterised_single_walk():
    rows = chk.reconcile(chk.build(False), "W-20261209-DRB-CLOSED")
    assert len(rows) == 1 and rows[0]["check_status"] == "PASS_CLOSED"


def test_driver_row_view_is_the_brief_record():
    con = chk.build(False)
    cur = con.execute("SELECT * FROM driver_row WHERE walk_id = ? ORDER BY driver_order", ("W-20261209-DRB-OPEN",))
    assert [c[0] for c in cur.description] == chk.BRIEF_RECORD
    rows = cur.fetchall()
    assert [(r[8], r[9], r[10]) for r in rows] == [("POSITION", -5000, "explained"), ("CURVE", 2000, "explained"),
                                                   ("UNEXPLAINED", -400, "open")]


def test_reissue_supersedes_original():
    con = chk.build(False)
    assert con.execute("SELECT supersedes FROM run WHERE run_id='RUN-20261209-OFF-R2'").fetchone()[0] == "RUN-20261209-OFF"
    assert con.execute("SELECT status FROM run WHERE run_id='RUN-20261209-OFF'").fetchone()[0] == "superseded"


@pytest.mark.parametrize("stmt", [
    "INSERT INTO walk_step VALUES ('W-20261209-DRB-OPEN',1,'POSITION',1,'mn_1dp','explained','CF-20261209-01',NULL)",
    "INSERT INTO walk_step VALUES ('W-20261209-DRB-OPEN',9,'CURVE',1,'mn_1dp','explained','CF-20261209-02',NULL)",
    "INSERT INTO walk_step VALUES ('W-20261209-DRB-OPEN',9,'X',1,'mn_1dp','maybe',NULL,NULL)",
    "INSERT INTO walk_step VALUES ('W-20261209-DRB-OPEN',9,'UNEXPLAINED',1,'mn_1dp','explained',NULL,NULL)",
    "INSERT INTO walk_step VALUES ('W-NOPE',1,'POSITION',1,'mn_1dp','explained','CF-20261209-01',NULL)",
    "INSERT INTO run_result VALUES ('RUN-20261208-OFF','ENT-DRB','XTSX','SCN-PAR-UP-200','EARN_SENS_12M',1)",
    "INSERT INTO run VALUES ('R-X','official','2026-12-09','2026-12-09T00:00','BASIS-CBS-12M','e','a','draft',NULL,'x')",
])
def test_constraints_reject_bad_rows(stmt):
    con = chk.build(False)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(stmt)
