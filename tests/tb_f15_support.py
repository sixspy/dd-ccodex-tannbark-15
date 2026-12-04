"""tannbark-15 夹具「扣留未解却装车」与测试支撑。"""
from __future__ import annotations

import tempfile
from pathlib import Path

from backend import identity, store

# 事故指纹：辰班检疫扣留未解却装车放行。
# 夹具锚点：生皮批次 3（LOT-24-0915）→ 入池单 2 → 鞣制场次 1 → 库位 1 / 库位 3。
INCIDENT_LOT_ID = 3
INCIDENT_BIN_ID = 1


def fresh_db():
    """建一份空库并导入现行种子，返回（连接，工段长用户）。"""
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    conn = store.bootstrap(store.connect(Path(f.name)))
    token = identity.login(conn, "tanner", "bark-demo")["token"]
    user = identity.require(conn, token)
    return conn, user


def seed_incident(conn, user, *, hold_code: str = "HOLD-F15-INCIDENT"):
    """夹具「扣留未解却装车」：给事故批次挂一张未销号的扣留票。"""
    from backend import quarantine_hold_flow

    return quarantine_hold_flow.place_hold(
        conn,
        user,
        hold_code=hold_code,
        lot_id=INCIDENT_LOT_ID,
        reason="辰班检疫扣留未解",
    )


def count(conn, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
