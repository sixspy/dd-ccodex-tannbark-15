"""tannbark-15 · 乙侧失败测：装车页把扣留刷成可放假绿。

装车页的可放状态必须由后端按当前扣留票据实时导出；页面不得自带静态「可放」，
否则扣留未销号时会把该库位刷成假绿。
"""
from __future__ import annotations

from pathlib import Path

from tb_f15_support import fresh_db, seed_incident


def _row(feed: list[dict], bin_id: int) -> dict:
    for r in feed:
        if r["bin_id"] == bin_id:
            return r
    raise AssertionError(f"装车页缺少库位 {bin_id}")


def test_loading_page_greens_held_lot():
    """扣留未销号时装车页仍显示「可放」→ 假绿事故。"""
    conn, user = fresh_db()
    from backend import loading_release_flow

    before = _row(loading_release_flow.page_feed(conn), 1)
    assert before["gate_status"] == "可放"
    assert before["releasable"] is True

    seed_incident(conn, user)  # 扣留票未销号

    after = _row(loading_release_flow.page_feed(conn), 1)
    assert after["gate_status"] == "禁放", after
    assert after["releasable"] is False
    assert after["hold_status"] == "未销号"
    assert after["hold_code"]


def test_loading_page_has_no_static_green():
    """装车页源码不得硬编码「可放」，须读 gate_status。"""
    js = Path("frontend/js/views/loading.js").read_text(encoding="utf-8")
    assert "gate_status" in js
    assert '"可放"' not in js and "'可放'" not in js and "`可放`" not in js
    assert "releasable" in js


def test_outbound_page_only_lists_formal_loading():
    """出库页只见正式装车行，不得把影子/草稿放出。"""
    conn, user = fresh_db()
    from backend import loading_release_flow

    loading_release_flow.release(
        conn, user, release_code="LOAD-F15-B1", bin_id=1, qty_m2=1.0
    )
    feed = loading_release_flow.outbound_feed(conn)
    assert len(feed) == 1
    assert feed[0]["status"] == "正式装车"
    assert feed[0]["write_path"] == "甲"
