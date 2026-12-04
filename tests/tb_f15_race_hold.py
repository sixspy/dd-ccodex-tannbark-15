"""tannbark-15 · 争用失败测：扣留装车联锁双成须红。

争用面「扣留装车联锁」：装车侧持联锁做核验与正式写入时，扣留侧不得同时登记成功；
双成即红。
"""
from __future__ import annotations

from race_tb_f15_hold import run_dual_request
from tb_f15_support import fresh_db, count


def test_hold_loading_interlock_double_success_is_red():
    conn, user = fresh_db()
    results = run_dual_request(
        conn,
        user,
        release_code="LOAD-F15-RACE",
        hold_code="HOLD-F15-RACE",
        bin_id=1,
        lot_id=3,
        qty_m2=1.0,
    )
    # 联锁未生效时两路同时成功 → 事故指纹「扣留未解却装车放行」。
    assert not (results.get("release") == "ok" and results.get("hold") == "ok"), results
    # 成功与落库边界必须互斥可断言。
    release_ok = results.get("release") == "ok"
    hold_ok = results.get("hold") == "ok"
    assert release_ok or hold_ok, results
    assert count(conn, "loading_releases") == (1 if release_ok else 0)
    assert count(conn, "quarantine_holds") == (1 if hold_ok else 0)
    # 争用结束后不得残留联锁。
    assert not conn.execute(
        "SELECT 1 FROM mutex_locks WHERE kind='hold_ship' AND ref_id=3"
    ).fetchone()
