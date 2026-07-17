# TrueNAS Dataset Unlocker (Docker + WebSocket API)

This project provides a lightweight containerized utility to unlock and relock encrypted datasets on TrueNAS SCALE using the WebSocket API. It is designed for remote execution, automation workflows, and ephemeral unlock sessions.

It connects directly to the TrueNAS middleware API over WebSocket and performs:

* Authentication (API key or username/password)
* Dataset unlock via job-aware API calls
* Automatic verification of unlock state
* Optional timed keepalive session
* Safe relock on shutdown, timer expiration, or SIGINT/SIGTERM

---

# Features

* Works with TrueNAS SCALE 25.10.x WebSocket API
* Supports API key or username/password authentication
* Deterministic job handling (no silent hangs)
* Dataset state verification after unlock
* Safe cleanup + automatic relock on exit
* Optional debug logging
* Docker-ready execution

---

# Environment Variables

| Variable      | Description                               | Required            |
| ------------- | ----------------------------------------- | ------------------- |
| TN_HOST       | TrueNAS hostname or IP                    | Yes                 |
| TN_USERNAME   | TrueNAS username                          | If no API key       |
| TN_PASSWORD   | TrueNAS password                          | If no API key       |
| TN_API_KEY    | TrueNAS API key                           | If no credentials   |
| TN_DATASET    | Dataset to unlock (e.g. tank/data)        | Yes                 |
| TN_PASSPHRASE | Dataset passphrase                        | Yes                 |
| TN_KEEPALIVE  | Seconds to keep unlocked (0 = indefinite) | No (default: 3600)  |
| TN_VERIFY_SSL | Enable SSL verification (true/false)      | No (default: true)  |
| TN_DEBUG      | Enable debug logging (true/false)         | No (default: false) |

---

# How It Works

1. Connects to the TrueNAS WebSocket API.

2. Authenticates.

3. Determines whether the dataset is locked.

4. If locked:

   * Unlocks the dataset.
   * Waits for the middleware job to complete.
   * Verifies the dataset is unlocked.

5. Disconnects from the WebSocket API while the dataset remains unlocked.

6. Waits for the configured keepalive period.

7. Reconnects to TrueNAS.

8. Authenticates again.

9. Locks the dataset.

10. Verifies the dataset is locked before exiting.

---

# Docker Build

```bash
docker build -t truenas-unlocker .
```

---

# Docker Run Example

### Using API Key

```bash
docker run --rm \
  -e TN_HOST=192.168.1.10 \
  -e TN_API_KEY="your-api-key" \
  -e TN_DATASET="tank/private" \
  -e TN_PASSPHRASE="your-passphrase" \
  -e TN_KEEPALIVE=600 \
  truenas-unlocker
```

---

### Using Username/Password

```bash
docker run --rm \
  -e TN_HOST=192.168.1.10 \
  -e TN_USERNAME=admin \
  -e TN_PASSWORD=yourpassword \
  -e TN_DATASET="tank/private" \
  -e TN_PASSPHRASE="your-passphrase" \
  -e TN_KEEPALIVE=600 \
  truenas-unlocker
```

---

# Indefinite Unlock Mode

To keep the dataset unlocked until manually stopped:

```bash
docker run --rm \
  -e TN_HOST=192.168.1.10 \
  -e TN_API_KEY="your-api-key" \
  -e TN_DATASET="tank/private" \
  -e TN_PASSPHRASE="your-passphrase" \
  -e TN_KEEPALIVE=0 \
  truenas-unlocker
```

Stop with:

```
Ctrl+C
```

This will safely relock the dataset.

---

# Security Notes

* Passphrase is stored only in container memory (env var)
* No persistence on disk
* SSL verification enabled by default
* API key authentication recommended

---

# Behavior Guarantees

* No hidden blocking calls
* No silent job failures
* Explicit dataset state verification
* Automatic relock on normal shutdown, SIGINT, or SIGTERM
* Fresh reconnection before relocking (avoids stale WebSocket sessions)
* Explicit verification after both unlock and relock operations
* Non-zero exit status if relocking fails

---

# Shutdown Behavior

When the program exits—whether because the keepalive timer expires, the container receives SIGTERM, or the user presses Ctrl+C—it will attempt to lock the configured dataset before exiting.

This behavior is intentional and applies even if the dataset was already unlocked when the program started.

The shutdown sequence is:

1. Reconnect to the TrueNAS WebSocket API.
2. Authenticate.
3. Lock the dataset.
4. Verify the dataset reports a locked state.
5. Exit with an appropriate status code.

---

# Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Dataset successfully locked before exit |
| 1 | Failed to reconnect or relock the dataset |

---

# Compatibility

Designed for:

* TrueNAS SCALE 25.10.x
* WebSocket API `/api/current`
* ZFS native encryption datasets
