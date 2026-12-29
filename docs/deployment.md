# Deployment

Run `intellivue-mqtt` as a long-running service. It reconnects to the monitor
automatically if the association drops, and paho-mqtt reconnects to the broker
in the background.

## Home Assistant OS (add-on)

For Home Assistant OS / Supervised, install it as an **add-on** from the `addon/`
directory:

1. Push this repository to GitHub and tag a release (`v0.1.5`) — the add-on
   Dockerfile installs the bridge from that git URL.
2. In Home Assistant: **Settings → Apps → App Store → ⋮ → Repositories** (in
   2026.2+; older versions call it *Settings → Add-ons → Add-on Store*), add
   your repository URL, then install **IntelliVue MQTT**.
3. Configure `monitor_host` (the monitor's IP — required when the monitor is on
   a different subnet than Home Assistant). The Mosquitto add-on's address and
   login come from Home Assistant; set `mqtt_host` only for another broker.
4. Start the add-on; the "Philips M3046A" device and its sensors appear in HA.

The add-on uses host networking (`host_network: true`) to reach the monitor over
UDP. See `addon/DOCS.md` for the full option reference.

## systemd

1. Install the package into a venv owned by a dedicated user:

   ```console
   sudo mkdir -p /opt/intellivue-mqtt /etc/intellivue-mqtt
   sudo python3 -m venv /opt/intellivue-mqtt/.venv
   sudo /opt/intellivue-mqtt/.venv/bin/pip install .
   sudo useradd --system --home /opt/intellivue-mqtt --shell /usr/sbin/nologin intellivue
   sudo chown -R intellivue:intellivue /opt/intellivue-mqtt
   # holds the broker's password: readable by root and the service only
   sudo install -m 640 -g intellivue deploy/intellivue-mqtt.toml /etc/intellivue-mqtt/config.toml
   ```

2. Install and enable the unit:

   ```console
   sudo cp deploy/intellivue-mqtt.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now intellivue-mqtt
   ```

3. Watch logs:

   ```console
   sudo journalctl -u intellivue-mqtt -f
   ```

## Docker

```console
docker build -t intellivue-mqtt .
docker run -d --name intellivue-mqtt --network host \
  -e INTELLIVUE_MQTT_HOST=192.168.30.10 \
  intellivue-mqtt
```

Or with `docker compose` (edit `docker-compose.yml` first):

```console
docker compose up -d
```

The container uses **host networking** so it can receive the monitor's UDP
discovery broadcast and data directly. Set `INTELLIVUE_MONITOR_HOST` when the
monitor is on a different subnet than the container (direct-connect mode).

## Where to run it

The bridge can run anywhere that can reach **both** the monitor and the MQTT
broker:

- On the **monitor's subnet** (test network) — broadcast discovery works; the
  host needs a route to the MQTT broker.
- On the **HA subnet** — use `monitor.host` (direct-connect) to reach the
  monitor over UDP 24105; the monitor's subnet needs to allow that inbound.
