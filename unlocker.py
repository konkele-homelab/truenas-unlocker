#!/usr/bin/env python3

import os
import sys
import json
import signal
import time
import ssl
import stat
from websocket import create_connection, WebSocketTimeoutException

#########################################
# ENV VARIABLES
#########################################

HOST = os.getenv("TN_HOST")
USERNAME = os.getenv("TN_USERNAME")
PASSWORD = os.getenv("TN_PASSWORD")
API_KEY = os.getenv("TN_API_KEY")

DATASET = os.getenv("TN_DATASET")

PASSPHRASE = os.getenv("TN_PASSPHRASE")
PASSPHRASE_FILE = os.getenv("TN_PASSPHRASE_FILE")

VERIFY_SSL = os.getenv("TN_VERIFY_SSL", "true").lower() == "true"
DEBUG_ENABLED = os.getenv("TN_DEBUG", "false").lower() == "true"

def load_keepalive():
    value = os.getenv("TN_KEEPALIVE", "3600")

    try:
        value = int(value)
    except ValueError:
        raise Exception(
            "TN_KEEPALIVE must be an integer"
        )

    if value < 0:
        raise Exception(
            "TN_KEEPALIVE cannot be negative"
        )

    return value


KEEPALIVE = load_keepalive()

#########################################
# LOGGING HELPERS
#########################################

def info(msg):
    print(msg, flush=True)

def debug(msg):
    if DEBUG_ENABLED:
        print(f"[DEBUG] {msg}", flush=True)

def sanitize(value):
    if isinstance(value, dict):
        return {
            k: "***REDACTED***"
            if any(
                secret in k.lower()
                for secret in ("passphrase", "password", "token", "secret")
            )
            else sanitize(v)
            for k, v in value.items()
        }

    if isinstance(value, list):
        return [sanitize(v) for v in value]

    return value

#########################################
# PASSPHRASE LOADING
#########################################

def load_passphrase():
    """
    Load dataset passphrase from secret file or environment.

    TN_PASSPHRASE_FILE takes precedence over TN_PASSPHRASE.
    """

    if PASSPHRASE_FILE:
        try:
            file_stat = os.stat(PASSPHRASE_FILE)
            mode = file_stat.st_mode

            if mode & (stat.S_IRWXG | stat.S_IRWXO):
                debug(
                    f"Warning: passphrase file {PASSPHRASE_FILE} "
                    "permissions allow group or other access"
                )

            with open(PASSPHRASE_FILE, "r", encoding="utf-8") as f:
                value = f.read()

            value = value.rstrip("\r\n")

            if not value:
                raise Exception(
                    f"Passphrase file {PASSPHRASE_FILE} is empty"
                )

            return value

        except Exception as e:
            raise Exception(
                f"Unable to read passphrase file {PASSPHRASE_FILE}: {e}"
            )

    if PASSPHRASE:
        return PASSPHRASE.rstrip("\r\n")

    return None


PASSPHRASE = load_passphrase()

#########################################
# VALIDATION
#########################################

if not HOST or not DATASET:
    info("[!] TN_HOST and TN_DATASET are required")
    sys.exit(1)

if not API_KEY and (not USERNAME or not PASSWORD):
    info("[!] Provide TN_API_KEY or TN_USERNAME/TN_PASSWORD")
    sys.exit(1)

if API_KEY and (USERNAME or PASSWORD):
    debug("TN_API_KEY supplied; username/password ignored")

#########################################
# GLOBAL STATE
#########################################

ws = None
msg_id = 1
relock_required = False

#########################################
# CONNECTION HELPERS
#########################################

def connect():
    global ws
    global msg_id

    disconnect()

    debug("Opening websocket")
    msg_id = 1
    sslopt = None

    if not VERIFY_SSL:
        sslopt = {
            "cert_reqs": ssl.CERT_NONE
        }

    try:
        ws = create_connection(
            f"wss://{HOST}/api/current",
            sslopt=sslopt,
            timeout=5
        )

        if API_KEY:
            ws_call(
                "auth.login_with_api_key",
                [API_KEY]
            )
        else:
            ws_call(
                "auth.login",
                [USERNAME, PASSWORD]
            )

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

    debug(f"WS SEND → {method} {sanitize(params)}")
    ws.send(json.dumps(payload))

    current_id = msg_id
    msg_id += 1

    start = time.time()

    while True:
        remaining = timeout - (time.time() - start)

        if remaining <= 0:
            raise Exception(
                f"Timeout waiting for response to {method}"
            )

        try:
            ws.settimeout(min(remaining, 5))

            raw = ws.recv()
            resp = json.loads(raw)

        except WebSocketTimeoutException:
            continue

        except json.JSONDecodeError:
            debug("Ignoring invalid JSON response")
            continue

        except Exception as e:
            raise Exception(
                f"Websocket failure during {method}: {e}"
            )

        if "id" not in resp:
            continue

        if resp["id"] == current_id:
            if "error" in resp:
                raise Exception(resp["error"])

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
    debug(json.dumps(sanitize(job.get("result")), indent=2))

    if job.get("state") != "SUCCESS":
        raise Exception(
            f"Job failed: "
            f"{job.get('error') or job.get('state')}"
        )

    return job

#########################################
# CLEANUP
#########################################

def cleanup(signum=None, frame=None):
    global relock_required

    lock_failed = False

    if getattr(cleanup, "ran", False):
        info("[!] Cleanup already running")
        return
    cleanup.ran = True

    if signum is not None:
        info("\n[*] Shutdown signal received")
    else:
        info("[*] Shutdown initiated")

    if relock_required:
        info("[*] Reconnecting to TrueNAS...")

        try:
            connect()
        except Exception as e:
            info(f"[!] Failed to reconnect: {e}")
            lock_failed = True

        if not lock_failed:
            try:
                info("[*] Relocking dataset...")

                try:
                    run_job(
                        "pool.dataset.lock",
                        [
                            DATASET,
                            {
                                "force_umount": False
                            }
                        ]
                    )

                except Exception as e:
                    if "already locked" not in str(e).lower():
                        raise

                ds = ws_call("pool.dataset.get_instance", [DATASET])

                if ds.get("locked") is False:
                    raise Exception("Dataset still reports unlocked")

                info("[+] Dataset locked")

            except Exception as e:
                info(f"[!] Failed to relock: {e}")
                lock_failed = True

    try:
        disconnect()
    finally:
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

    debug(
        f"Dataset info: "
        f"{json.dumps(sanitize(ds), indent=2)}"
    )

    if not ds.get("locked"):
        info("[+] Dataset already unlocked")
        relock_required = True
        disconnect()

    else:
        if not PASSPHRASE:
            raise Exception(
                "A dataset passphrase is required via "
                "TN_PASSPHRASE or TN_PASSPHRASE_FILE"
            )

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
        if ds.get("locked") is not False:
            raise Exception("Dataset still locked after unlock")

        relock_required = True
        unlock_options["datasets"][0]["passphrase"] = None
        unlock_options = None
        PASSPHRASE = None
        job = None
        result = None
        failed = None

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

    try:
        cleanup()
    finally:
        sys.exit(1)