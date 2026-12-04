"""装车放行服务（tannbark-15）。

取舍段（正确性口径写死于此）
--------------------------
主链路「检疫扣留未解禁装车放行」。本班择定**单一写路径：甲**。

甲路径：
  扣留解除核验 + 正式装车写入 + 校验，**同一事务、同一临界区**完成；
  核验或校验失败，正式区（`loading_releases`）**不增行**。
乙路径（影子装车匣、齐套原子迁入）**不采用**；禁止两路并用，本服务不建影子区，
也不存在「升正」前的草稿装车栏。

独核句：扣留票未销号，装车闸必须同步禁放。

可断言落库边界：
  - `loading_releases` 只在 `write_path='甲'` 且状态「正式装车」下落行；
  - 每次正式落行都带 `hold_check` 指纹（扣留票据回读结果），失败则无行；
  - 联锁实体为 `mutex_locks(kind='hold_ship', ref_id=lot_id)`，争用方互斥，
    装车侧与扣留侧不得双成（争用面「扣留装车联锁」）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend import identity, mutex, policy, quarantine_hold_flow

INTERLOCK_KIND = "hold_ship"
FORMAL_STATUS = "正式装车"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _lot_for_bin(conn: sqlite3.Connection, bin_id: int) -> int | None:
    row = conn.execute(
        """
        SELECT l.id AS lot_id
        FROM leather_bins bin
        JOIN tan_batches tb ON tb.id = bin.batch_id
        JOIN pool_entries p ON p.id = tb.pool_id
        JOIN hide_lots l ON l.id = p.lot_id
        WHERE bin.id=?
        """,
        (bin_id,),
    ).fetchone()
    return int(row["lot_id"]) if row else None


def page_feed(conn: sqlite3.Connection) -> list[dict]:
    """装车页数据：可放状态由后端按扣留票据实时导出（页面无静态「可放」）。"""
    bins = conn.execute("SELECT * FROM leather_bins ORDER BY bin_code").fetchall()
    out: list[dict] = []
    for b in bins:
        lot_id = _lot_for_bin(conn, int(b["id"]))
        if lot_id is None:
            st = {"hold_status": "无扣留票", "hold_code": "", "hold_id": None, "hold_reason": ""}
        else:
            st = quarantine_hold_flow.hold_status_for_lot(conn, lot_id)
        if policy.HOLD_MUST_CLEAR_FOR_LOADING and st["hold_status"] == "未销号":
            gate, releasable = "禁放", False
        else:
            gate, releasable = "可放", True
        out.append(
            {
                "bin_id": int(b["id"]),
                "bin_code": b["bin_code"],
                "lot_id": lot_id,
                "used_m2": float(b["used_m2"]),
                "gate_status": gate,
                "releasable": releasable,
                **st,
            }
        )
    return out


def release(
    conn: sqlite3.Connection,
    user: dict,
    *,
    release_code: str,
    bin_id: int,
    qty_m2: float,
    memo: str = "",
) -> dict:
    release_code = policy.require_text(release_code, "装车单号")
    qty_m2 = policy.require_positive(qty_m2, "装车面积")

    if conn.execute(
        "SELECT id FROM loading_releases WHERE release_code=?", (release_code,)
    ).fetchone():
        raise policy.RuleError("装车单号重复")

    bin_row = conn.execute("SELECT * FROM leather_bins WHERE id=?", (bin_id,)).fetchone()
    if not bin_row:
        raise policy.RuleError("库位不存在")
    lot_id = _lot_for_bin(conn, bin_id)
    if lot_id is None:
        raise policy.RuleError("库位无关联批次，不能正式装车")
    if float(bin_row["used_m2"]) < qty_m2 - 0.0001:
        raise policy.RuleError("库位在库面积不足装车")

    holder = f"{user['username']}:load"
    mutex.acquire(conn, INTERLOCK_KIND, lot_id, holder, probe_tag="release_locked")
    try:
        # 甲路径：核验、写入与校验同事务；核验失败即拒写，正式区不增行。
        hold = quarantine_hold_flow.open_hold(conn, lot_id)
        if policy.HOLD_MUST_CLEAR_FOR_LOADING and hold:
            raise policy.RuleError(
                f"扣留票未销号（{hold['hold_code']}），装车闸禁放"
            )
        st = quarantine_hold_flow.hold_status_for_lot(conn, lot_id)
        conn.execute(
            """
            INSERT INTO loading_releases
            (release_code, bin_id, lot_id, qty_m2, status, write_path, hold_check,
             operator, created_at, memo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                release_code,
                bin_id,
                lot_id,
                qty_m2,
                FORMAL_STATUS,
                policy.LOADING_WRITE_PATH,
                st["hold_status"],
                user["display_name"],
                _now(),
                memo or "",
            ),
        )
        # 同事务校验：正式行必须为甲路径正式装车。
        written = conn.execute(
            "SELECT * FROM loading_releases WHERE release_code=?", (release_code,)
        ).fetchone()
        if (
            written["status"] != FORMAL_STATUS
            or written["write_path"] != policy.LOADING_WRITE_PATH
        ):
            conn.rollback()
            raise policy.RuleError("正式装车写入校验失败，已回滚")
        conn.commit()
        identity.audit(conn, user["username"], "正式装车", release_code)
    except Exception:
        conn.rollback()
        raise
    finally:
        mutex.release(conn, INTERLOCK_KIND, lot_id, holder)

    return dict(
        conn.execute(
            "SELECT * FROM loading_releases WHERE release_code=?", (release_code,)
        ).fetchone()
    )


def list_releases(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT r.*, b.bin_code, l.lot_code
        FROM loading_releases r
        JOIN leather_bins b ON b.id = r.bin_id
        JOIN hide_lots l ON l.id = r.lot_id
        ORDER BY r.id DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def outbound_feed(conn: sqlite3.Connection) -> list[dict]:
    """出库页：只出正式装车行（不暴露影子/草稿）。"""
    return [
        r
        for r in list_releases(conn)
        if r["status"] == FORMAL_STATUS and r["write_path"] == policy.LOADING_WRITE_PATH
    ]
