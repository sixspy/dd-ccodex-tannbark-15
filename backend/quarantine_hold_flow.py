"""检疫扣留服务（tannbark-15）。

取舍段
------
本班只认一条链路「检疫扣留未解禁装车放行」，独核句：
**扣留票未销号，装车闸必须同步禁放。**

扣留侧只维护扣留票据的生命周期（登记 / 销号）；它不写正式装车区。
扣留票的「未销号」状态是装车放行服务唯一的禁放依据：
装车放行服务在正式写入前、同一事务内回读本服务的票据，见未销号即拒写。
因此本服务与装车放行服务互为联锁：一处绿灯不算收口，须分服务各自救绿。

争用面「扣留装车联锁」复用 `mutex` 的 hold_ship 实体锁：
登记扣留与正式装车在同一批次上互斥，二者不得双成。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend import identity, mutex, policy

HOLD_OPEN = "未销号"
HOLD_CLEARED = "已销号"
INTERLOCK_KIND = "hold_ship"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def open_hold(conn: sqlite3.Connection, lot_id: int) -> sqlite3.Row | None:
    """批次当前未销号的扣留票（唯一禁放依据）。"""
    return conn.execute(
        "SELECT * FROM quarantine_holds WHERE lot_id=? AND status=? ORDER BY id DESC LIMIT 1",
        (lot_id, HOLD_OPEN),
    ).fetchone()


def hold_status_for_lot(conn: sqlite3.Connection, lot_id: int) -> dict:
    row = open_hold(conn, lot_id)
    if row:
        return {
            "hold_status": "未销号",
            "hold_code": row["hold_code"],
            "hold_id": int(row["id"]),
            "hold_reason": row["reason"],
        }
    last = conn.execute(
        "SELECT * FROM quarantine_holds WHERE lot_id=? ORDER BY id DESC LIMIT 1",
        (lot_id,),
    ).fetchone()
    if last:
        return {
            "hold_status": "已销号",
            "hold_code": last["hold_code"],
            "hold_id": int(last["id"]),
            "hold_reason": last["reason"],
        }
    return {"hold_status": "无扣留票", "hold_code": "", "hold_id": None, "hold_reason": ""}


def place_hold(
    conn: sqlite3.Connection,
    user: dict,
    *,
    hold_code: str,
    lot_id: int,
    reason: str = "",
) -> dict:
    hold_code = policy.require_text(hold_code, "扣留单号")
    lot = conn.execute("SELECT * FROM hide_lots WHERE id=?", (lot_id,)).fetchone()
    if not lot:
        raise policy.RuleError("生皮批次不存在")
    if conn.execute(
        "SELECT id FROM quarantine_holds WHERE hold_code=?", (hold_code,)
    ).fetchone():
        raise policy.RuleError("扣留单号重复")

    holder = f"{user['username']}:hold"
    mutex.acquire(conn, INTERLOCK_KIND, lot_id, holder, probe_tag="hold_locked")
    try:
        if open_hold(conn, lot_id):
            raise policy.RuleError("该批次已有未销号扣留票")
        conn.execute(
            """
            INSERT INTO quarantine_holds
            (hold_code, lot_id, reason, status, placed_by, placed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (hold_code, lot_id, reason or "", HOLD_OPEN, user["display_name"], _now()),
        )
        conn.commit()
        identity.audit(conn, user["username"], "检疫扣留", hold_code)
    finally:
        mutex.release(conn, INTERLOCK_KIND, lot_id, holder)
    return dict(
        conn.execute(
            "SELECT * FROM quarantine_holds WHERE hold_code=?", (hold_code,)
        ).fetchone()
    )


def release_hold(
    conn: sqlite3.Connection,
    user: dict,
    *,
    hold_id: int,
    memo: str = "",
) -> dict:
    row = conn.execute("SELECT * FROM quarantine_holds WHERE id=?", (hold_id,)).fetchone()
    if not row:
        raise policy.RuleError("扣留票不存在")
    if row["status"] == HOLD_CLEARED:
        return dict(row)
    lot_id = int(row["lot_id"])
    holder = f"{user['username']}:hold"
    mutex.acquire(conn, INTERLOCK_KIND, lot_id, holder, probe_tag="hold_locked")
    try:
        conn.execute(
            """
            UPDATE quarantine_holds
            SET status=?, released_by=?, released_at=?, release_memo=?
            WHERE id=?
            """,
            (HOLD_CLEARED, user["display_name"], _now(), memo or "", hold_id),
        )
        conn.commit()
        identity.audit(conn, user["username"], "扣留销号", row["hold_code"])
    finally:
        mutex.release(conn, INTERLOCK_KIND, lot_id, holder)
    return dict(conn.execute("SELECT * FROM quarantine_holds WHERE id=?", (hold_id,)).fetchone())


def list_holds(conn: sqlite3.Connection, status: str | None = None) -> list[dict]:
    if status:
        rows = conn.execute(
            """
            SELECT h.*, l.lot_code
            FROM quarantine_holds h
            JOIN hide_lots l ON l.id = h.lot_id
            WHERE h.status=?
            ORDER BY h.id DESC
            """,
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT h.*, l.lot_code
            FROM quarantine_holds h
            JOIN hide_lots l ON l.id = h.lot_id
            ORDER BY h.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def quarantine_feed(conn: sqlite3.Connection) -> list[dict]:
    """检疫页：逐批次展示扣留票据状态（不代替装车页通读）。"""
    lots = conn.execute("SELECT * FROM hide_lots ORDER BY id").fetchall()
    out = []
    for lot in lots:
        st = hold_status_for_lot(conn, int(lot["id"]))
        out.append(
            {
                "lot_id": int(lot["id"]),
                "lot_code": lot["lot_code"],
                "lot_status": lot["status"],
                **st,
            }
        )
    return out
