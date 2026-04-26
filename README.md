# TrueNAS Dataset Unlocker (Docker + WebSocket API)

This project provides a lightweight containerized utility to unlock and relock encrypted datasets on TrueNAS SCALE using the WebSocket API. It is designed for remote execution, automation workflows, and ephemeral unlock sessions.

It connects directly to the TrueNAS middleware API over WebSocket and performs:

* Authentication (API key or username/password)
* Dataset unlock via job-aware API calls
* Automatic verification of unlock state
* Optional timed keepalive session
* Safe relock on shutdown (SIGINT/SIGTERM)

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

1. Connects to:

   ```
   wss://<TN_HOST>/api/current
   ```

2. Authenticates using:

   * API key OR
   * Username/password

3. Queries dataset state

4. If locked:

   * Sends unlock request
   * Waits for middleware job completion
   * Verifies dataset is unlocked

5. Keeps container alive for configured duration

6. On shutdown (Ctrl+C or SIGTERM):

   * Relocks dataset
   * Closes WebSocket connection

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
* Safe relock on shutdown

---

# Compatibility

Designed for:

* TrueNAS SCALE 25.10.x
* WebSocket API `/api/current`
* ZFS native encryption datasets
