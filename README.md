# TrueNAS Dataset Unlocker (Docker + WebSocket API)

A lightweight containerized utility for unlocking and relocking encrypted TrueNAS datasets using the TrueNAS middleware WebSocket API.

The tool is designed for automation workflows where a dataset must be temporarily available and automatically secured again after a defined period.

The application performs:

- TrueNAS WebSocket API authentication
- Dataset lock-state detection
- Encrypted dataset unlock
- Middleware job monitoring
- Unlock verification
- Configurable unlock lifetime
- Automatic dataset relock on shutdown
- SIGINT/SIGTERM handling
- Secret-file support
- Docker execution

---

# Project Structure

```
├── Dockerfile
├── LICENSE
├── README.md
└── unlocker.py
```

---

# Features

- Supports TrueNAS SCALE 25.10.x
- Uses `/api/current` WebSocket middleware API
- API key authentication support
- Username/password authentication support
- Dataset passphrase through environment variable or secret file
- Middleware job-aware unlock handling
- Timeout-safe WebSocket communication
- Dataset state verification after unlock
- Dataset state verification after relock
- Automatic cleanup on:
  - normal exit
  - keepalive expiration
  - SIGINT (`Ctrl+C`)
  - SIGTERM (Docker stop)
- Optional debug logging with secret redaction
- Docker-ready

---

# Requirements

- TrueNAS SCALE system
- Encrypted ZFS dataset
- API access enabled
- Valid TrueNAS credentials or API key
- Docker or compatible container runtime

---

# Environment Variables

| Variable              | Description                                      | Required              |
|-----------------------|--------------------------------------------------|-----------------------|
| `TN_HOST`             | TrueNAS hostname or IP address                   | Yes                   |
| `TN_API_KEY`          | TrueNAS API key                                  | Optional              |
| `TN_USERNAME`         | TrueNAS username                                 | Required if no API key|
| `TN_PASSWORD`         | TrueNAS password                                 | Required if no API key|
| `TN_DATASET`          | Dataset name (example: `tank/private`)           | Yes                   |
| `TN_PASSPHRASE`       | Dataset encryption passphrase                    | Optional              |
| `TN_PASSPHRASE_FILE`  | File containing dataset passphrase               | Optional              |
| `TN_KEEPALIVE`        | Time in seconds to keep dataset unlocked         | No (default: `3600`)  |
| `TN_VERIFY_SSL`       | Verify TLS certificates (`true`/`false`)         | No (default: `true`)  |
| `TN_DEBUG`            | Enable debug logging (`true`/`false`)            | No (default: `false`) |

---

# Authentication

The application supports two authentication methods.

## API Key

Recommended.

If `TN_API_KEY` is provided, username/password values are ignored.

Example:

```bash
-e TN_API_KEY="your-api-key"
```

---

## Username / Password

Example:

```bash
-e TN_USERNAME="admin"
-e TN_PASSWORD="password"
```

---

# Dataset Passphrase

The dataset encryption passphrase can be supplied in two ways.

## Environment Variable

Example:

```bash
-e TN_PASSPHRASE="dataset-passphrase"
```

---

## Secret File

A mounted secret file is preferred for production deployments.

Example:

```bash
-e TN_PASSPHRASE_FILE=/run/secrets/dataset-passphrase
-v ./dataset-passphrase:/run/secrets/dataset-passphrase:ro
```

If both are provided:

```
TN_PASSPHRASE_FILE
```

takes precedence over:

```
TN_PASSPHRASE
```

---

# Keepalive Behavior

`TN_KEEPALIVE` controls how long the dataset remains unlocked.

## Timed Unlock

Default:

```bash
TN_KEEPALIVE=3600
```

The dataset remains unlocked for one hour, then the application relocks it.

---

## Indefinite Unlock

Set:

```bash
TN_KEEPALIVE=0
```

The container continues running until stopped.

Example:

```bash
-e TN_KEEPALIVE=0
```

Stopping the container triggers dataset relocking.

---

# How It Works

The workflow is:

1. Connect to TrueNAS WebSocket API.
2. Authenticate.
3. Query dataset state.
4. If the dataset is locked:
   - Submit unlock request.
   - Wait for middleware job completion.
   - Verify unlock success.
5. Disconnect from WebSocket.
6. Hold dataset unlocked.
7. When shutdown occurs:
   - Reconnect to TrueNAS.
   - Authenticate again.
   - Submit dataset lock request.
   - Verify locked state.
   - Exit.

---

# Docker Build

Build the image:

```bash
docker build -t truenas-unlocker .
```

---

# Docker Examples

## API Key Authentication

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

## Username / Password Authentication

```bash
docker run --rm \
  -e TN_HOST=192.168.1.10 \
  -e TN_USERNAME="admin" \
  -e TN_PASSWORD="password" \
  -e TN_DATASET="tank/private" \
  -e TN_PASSPHRASE="your-passphrase" \
  -e TN_KEEPALIVE=600 \
  truenas-unlocker
```

---

## Using Docker Secret File

```bash
docker run --rm \
  -e TN_HOST=192.168.1.10 \
  -e TN_API_KEY="your-api-key" \
  -e TN_DATASET="tank/private" \
  -e TN_PASSPHRASE_FILE=/run/secrets/passphrase \
  -v ./passphrase:/run/secrets/passphrase:ro \
  -e TN_KEEPALIVE=600 \
  truenas-unlocker
```

---

# Debug Logging

Enable:

```bash
-e TN_DEBUG=true
```

Debug output includes:

- WebSocket operations
- Dataset state
- Job progress

Sensitive values are automatically redacted:

- passwords
- API tokens
- passphrases
- secrets

---

# Security Considerations

Recommended practices:

- Use API keys instead of passwords
- Use `TN_PASSPHRASE_FILE` instead of environment variables
- Mount secret files read-only
- Keep TLS verification enabled
- Restrict TrueNAS API permissions
- Avoid enabling debug logging in production

The application:

- Does not write secrets to disk
- Does not persist credentials
- Clears passphrase references after unlock
- Does not store dataset state

---

# TLS Verification

TLS verification is enabled by default.

Default:

```bash
TN_VERIFY_SSL=true
```

For environments using self-signed certificates:

```bash
TN_VERIFY_SSL=false
```

Disabling verification should only be used on trusted networks.

---

# Shutdown Behavior

The application attempts to relock the dataset when:

- keepalive expires
- `Ctrl+C` is pressed
- Docker sends SIGTERM
- the process exits normally

The shutdown sequence:

1. Reconnect to TrueNAS.
2. Authenticate.
3. Lock dataset.
4. Verify dataset reports locked.
5. Exit.

If relocking fails, the application exits with a non-zero status.

---

# Exit Codes

| Code | Meaning |
|---|---|
| `0` | Dataset relock completed successfully |
| `1` | Error occurred or relock failed |

---

# Compatibility

Designed for:

- TrueNAS SCALE 25.10.x
- WebSocket middleware API `/api/current`
- ZFS encrypted datasets
