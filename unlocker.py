#!/usr/bin/env python3

import os
import sys
import json
import signal
import time
import ssl
from websocket import create_connection

#########################################
# ENV VARIABLES
#########################################

HOST = os.getenv("TN_HOST")
USERNAME = os.getenv("TN_USERNAME")
PASSWORD = os.getenv("TN_PASSWORD")
API_KEY = os.getenv("TN_API_KEY")

DATASET = os.getenv("TN_DATASET")
PASSPHRASE = os.getenv("TN_PASSPHRASE")

KEEPALIVE = int(os.getenv("TN_KEEPALIVE", "3600"))
VERIFY_SSL = os.getenv("TN_VERIFY_SSL", "true").lower() == "true"
DEBUG_ENABLED = os.getenv("TN_DEBUG", "false").lower() == "true"

if PASSPHRASE is not None:
    PASSPHRASE = PASSPHRASE.rstrip("\r\n")

#########################################
# LOGGING HELPERS
#########################################

def info(msg):
    print(msg, flush=True)

def debug(msg):
    if DEBUG_ENABLED:
        print(f"[DEBUG] {msg}", flush=True)

#########################################
# VALIDATION
#########################################

if not HOST or not DATASET:
    info("[!] TN_HOST and TN_DATASET are required")
    sys.exit(1)

if not API_KEY and (not USERNAME or not PASSWORD):
    info("[!] Provide TN_API_KEY or TN_USERNAME/TN_PASSWORD")
    sys.exit(1)

#########################################
# GLOBAL STATE
#########################################

ws = None
msg_id = 1
unlocked = False

#########################################
# CONNECTION HELPERS
#########################################

def connect():
    global ws

    debug("Opening websocket")

    sslopt = None
    if not VERIFY_SSL:
        sslopt = {"cert_reqs": ssl.CERT_NONE}

    try:
        ws = create_connection(
            f"wss://{HOST}/api/current",
            sslopt=sslopt
        )

        if API_KEY:
            ws_call("auth.login_with_api_key", [API_KEY])
        else:
            ws_call("auth.login", [USERNAME, PASSWORD])

        debug("Authenticated")

    except Exception:
        disconnect()
        raise

def disconnect():
    global ws

    if ws:
        try:
            ws.close()
        except Exception:
            pass
        ws = None

#########################################
# WS HELPERS
#########################################

def ws_call(method, params, timeout=30):
    global msg_id

    if ws is None:
        raise Exception("Not connected to TrueNAS")

    payload = {
        "jsonrpc": "2.0",
        "id": msg_id,
        "method": method,
        "params": params
    }

    debug(f"WS SEND → {method} {params}")
    ws.send(json.dumps(payload))

    current_id = msg_id
    msg_id += 1
    start = time.time()

    while True:
        if time.time() - start > timeout:
            raise Exception(f"Timeout waiting for response to {method}")

        resp = json.loads(ws.recv())

        if "id" not in resp:
            continue

        if resp["id"] == current_id:
            if "error" in resp:
                raise Exception(resp["error"])
            debug(f"WS RECV ← {method} result={resp.get('result')}")
            return resp.get("result")

#########################################
# JOB HELPERS
#########################################

def get_job(job_id):
    jobs = ws_call("core.get_jobs", [[["id", "=", job_id]]])
    return jobs[0] if jobs else None

def wait_for_job(job_id, timeout=300):
    start = time.time()
    debug(f"Waiting for job {job_id}")

    while True:
        if time.time() - start > timeout:
            raise Exception(f"Timed out waiting for job {job_id}")

        job = get_job(job_id)
        if not job:
            raise Exception(f"Job {job_id} not found")

        state = job.get("state")
        debug(f"Job {job_id} state={state}")

        if state in ("SUCCESS", "FAILED", "ABORTED"):
            return job

        time.sleep(1)

def run_job(method, params):
    result = ws_call(method, params)

    if not isinstance(result, int):
        return {"state": "SUCCESS", "result": result}

    job = wait_for_job(result)

    debug("Job result payload:")
    debug(json.dumps(job.get("result"), indent=2))

    if job["state"] != "SUCCESS":
        raise Exception(f"Job failed: {job}")

    return job

#########################################
# CLEANUP
#########################################

def cleanup(signum=None, frame=None):
    global unlocked

    lock_failed = False

    if getattr(cleanup, "ran", False):
        return
    cleanup.ran = True

    if signum is not None:
        info("\n[*] Shutdown signal received")
    else:
        info("[*] Shutdown initiated")

    if unlocked:
        info("[*] Reconnecting to TrueNAS...")

        try:
            connect()
        except Exception as e:
            info(f"[!] Failed to reconnect: {e}")
            lock_failed = True

        if not lock_failed:
            try:
                info("[*] Relocking dataset...")

                run_job(
                    "pool.dataset.lock",
                    [DATASET, {"force_umount": False}]
                )

                ds = ws_call("pool.dataset.get_instance", [DATASET])

                if not ds.get("locked"):
                    raise Exception("Dataset still reports unlocked")

                info("[+] Dataset locked")

            except Exception as e:
                info(f"[!] Failed to relock: {e}")
                lock_failed = True

    disconnect()
    sys.exit(1 if lock_failed else 0)

signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

#########################################
# MAIN
#########################################

try:
    info("[*] Connecting to TrueNAS...")
    connect()
    info("[+] Authenticated")

    ds = ws_call("pool.dataset.get_instance", [DATASET])

    debug(f"Dataset info: {json.dumps(ds, indent=2)}")

    if not ds.get("locked"):
        info("[+] Dataset already unlocked")
        unlocked = True
        disconnect()

    else:
        if not PASSPHRASE:
            raise Exception("TN_PASSPHRASE is required")

        info(f"[*] Unlocking dataset: {DATASET}")

        unlock_options = {
            "key_file": False,
            "recursive": False,
            "force": True,
            "datasets": [{
                "name": DATASET,
                "passphrase": PASSPHRASE
            }]
        }

        job = run_job("pool.dataset.unlock", [DATASET, unlock_options])

        result = job.get("result", {})
        failed = result.get("failed") or {}

        if failed:
            raise Exception(f"Unlock failed: {failed}")

        ds = ws_call("pool.dataset.get_instance", [DATASET])
        if ds.get("locked"):
            raise Exception("Dataset still locked after unlock")

        unlocked = True
        info("[+] Dataset unlocked")
        disconnect()

    if KEEPALIVE == 0:
        info("[*] Running indefinitely (Ctrl+C to relock)")
        while True:
            time.sleep(60)
    else:
        info(f"[*] Holding for {KEEPALIVE} seconds...")
        start = time.time()
        while True:
            time.sleep(5)
            if time.time() - start > KEEPALIVE:
                info("[*] Keepalive expired")
                cleanup()

except Exception as e:
    info(f"[!] Error: {e}")
    cleanup()