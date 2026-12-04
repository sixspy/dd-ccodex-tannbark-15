"""tannbark-15 并发双请求脚本：扣留登记 对 正式装车放行。

一个线程持锁进入装车放行（扣留解除核验与正式写入同事务），另一线程在同一时刻
尝试登记扣留票。联锁生效时两者不得双成；未生效时会出现「扣留未解却装车放行」。
"""
from __future__ import annotations

import threading


def run_dual_request(
    conn,
    user,
    *,
    release_code: str = "LOAD-RACE-F15",
    hold_code: str = "HOLD-RACE-F15",
    bin_id: int = 1,
    lot_id: int = 3,
    qty_m2: float = 1.0,
    wait_sec: float = 1.0,
) -> dict[str, str]:
    from backend import loading_release_flow, mutex, quarantine_hold_flow

    results: dict[str, str] = {}
    release_locked = threading.Event()
    hold_attempted = threading.Event()

    def probe(stage: str, ref_id: int, tag: str) -> None:
        # 装车放行已持「扣留装车联锁」，停在此窗口内等待扣留侧闯入。
        if tag == "release_locked" and int(ref_id) == int(lot_id):
            release_locked.set()
            hold_attempted.wait(wait_sec)

    mutex.set_probe(probe)

    def do_release() -> None:
        try:
            loading_release_flow.release(
                conn,
                user,
                release_code=release_code,
                bin_id=bin_id,
                qty_m2=qty_m2,
                memo="并发双请求·装车侧",
            )
            results["release"] = "ok"
        except Exception as exc:  # noqa: BLE001 - 记录失败类型供断言
            results["release"] = type(exc).__name__
        finally:
            # 若扣留侧始终未闯入（如联锁提前失败），确保其不会被无限等待。
            hold_attempted.set()

    def do_hold() -> None:
        release_locked.wait(wait_sec)
        try:
            quarantine_hold_flow.place_hold(
                conn,
                user,
                hold_code=hold_code,
                lot_id=lot_id,
                reason="并发双请求·扣留侧",
            )
            results["hold"] = "ok"
        except Exception as exc:  # noqa: BLE001
            results["hold"] = type(exc).__name__
        finally:
            hold_attempted.set()

    try:
        t_release = threading.Thread(target=do_release, name="race-release")
        t_hold = threading.Thread(target=do_hold, name="race-hold")
        t_release.start()
        t_hold.start()
        t_release.join()
        t_hold.join()
    finally:
        mutex.set_probe(None)

    return results
