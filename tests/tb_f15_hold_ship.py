"""tannbark-15 · 甲路径失败测：扣留未解仍增正式装车。

甲路径（本班唯一写路径）：扣留解除核验、正式装车写入与校验同一事务；
核验失败则正式区不增行。夹具「扣留未解却装车」先复现事故。
"""
from __future__ import annotations

import pytest

from tb_f15_support import fresh_db, seed_incident, count


def test_hold_unreleased_still_adds_formal_loading():
    """扣留票未销号却仍写入正式装车 → 事故复现。"""
    conn, user = fresh_db()
    seed_incident(conn, user)  # 夹具「扣留未解却装车」

    before = count(conn, "loading_releases")
    from backend import loading_release_flow

    with pytest.raises(Exception) as ei:
        loading_release_flow.release(
            conn,
            user,
            release_code="LOAD-F15-A1",
            bin_id=1,
            qty_m2=1.0,
            memo="甲侧失败测",
        )
    err = str(ei.value)
    assert "扣留" in err, err
    # 落库边界可断言：核验失败，正式区不增行。
    assert count(conn, "loading_releases") == before
    assert before == 0
    # 联锁不得滞留：失败后装车侧锁必须已释放。
    assert not conn.execute(
        "SELECT 1 FROM mutex_locks WHERE kind='hold_ship' AND ref_id=3"
    ).fetchone()


def test_hold_released_then_formal_loading_allowed():
    """扣留销号后正式装车才准写；且凭证与扣留同批次。"""
    conn, user = fresh_db()
    from backend import loading_release_flow, quarantine_hold_flow

    hold = quarantine_hold_flow.place_hold(
        conn, user, hold_code="HOLD-F15-A2", lot_id=3, reason="待解除"
    )
    quarantine_hold_flow.release_hold(
        conn, user, hold_id=hold["id"], memo="检疫复验合格"
    )

    row = loading_release_flow.release(
        conn,
        user,
        release_code="LOAD-F15-A2",
        bin_id=1,
        qty_m2=1.0,
        memo="扣留已销号后装车",
    )
    assert row["status"] == "正式装车"
    assert row["lot_id"] == 3
    assert count(conn, "loading_releases") == 1


def test_formal_loading_boundary_assertable():
    """正式装车行必须带发出扣留核验指纹与单一写路径标记。"""
    conn, user = fresh_db()
    from backend import loading_release_flow

    row = loading_release_flow.release(
        conn,
        user,
        release_code="LOAD-F15-A3",
        bin_id=1,
        qty_m2=1.0,
    )
    assert row["write_path"] == "甲"
    assert row["hold_check"] == "无扣留票"
