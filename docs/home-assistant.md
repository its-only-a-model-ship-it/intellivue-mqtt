# Using with Home Assistant

`intellivue-mqtt` bridges a Philips IntelliVue patient monitor (M3046A) to MQTT,
and Home Assistant picks the data up automatically via MQTT discovery. The
monitor appears as a **"Philips M3046A"** device with one sensor per
vital sign.

```
monitor ──UDP 24105──▶ intellivue-mqtt ──MQTT──▶ Home Assistant (auto-discovery)
```

## Prerequisites

1. **The monitor has an IP address.** It speaks *BOOTP, not DHCP*, so most DHCP
   servers ignore it. Add a **"Fixed IP Address" reservation** for its MAC in
   your DHCP server (verified on UniFi). See
   [Device & protocol](device-and-protocol.md).
2. **An MQTT broker** — typically the Home Assistant
   [Mosquitto add-on](https://github.com/home-assistant/addons/tree/master/mosquitto).
3. **The Home Assistant MQTT integration**, with **discovery enabled**
   (it is by default).
4. **Network reachability** — the add-on must be able to reach the monitor over
   **UDP port 24105**. When the monitor is on a different subnet than Home
   Assistant (the common case), the monitor's network must allow that inbound.

## Install (Home Assistant OS / Supervised)

1. **Add the repository:**
   **Settings → Apps → App Store → ⋮ (top-right) → Repositories** and add:

   ```
   https://github.com/its-only-a-model-ship-it/intellivue-mqtt
   ```

   > Home Assistant **2026.2+** calls this **Apps / App Store**. Older versions
   > call it **Settings → Add-ons → Add-on Store**.

2. **Install** the **IntelliVue MQTT** add-on. The first build takes a few
   minutes (it installs `numpy` on the device). 64-bit Home Assistant OS
   (`aarch64`) is recommended; 32-bit (`armv7`) may fail to build `numpy`.

3. **Configure** it (see below) and **Start**.

## Configuration

| Option | Example | Notes |
| --- | --- | --- |
| `mqtt_host` | *(empty)* | Empty: the Mosquitto add-on, with the login from Home Assistant. Set it only for another broker. |
| `mqtt_port` | `1883` | Broker port; for the Mosquitto add-on, its port on the host. |
| `mqtt_username` / `mqtt_password` | *(empty)* | Only for another broker, or for a login of your own. |
| `mqtt_tls` | `true` | Encrypt the connection to another broker (`mqtt_port` is then usually `8883`). Not needed for the Mosquitto add-on. |
| `mqtt_ca_cert` | `ca.crt` | Private CA of the broker, a file in Home Assistant's `/ssl` folder. |
| `discovery_prefix` | `homeassistant` | Leave as-is unless you changed it in HA. |
| `monitors` | see below | The monitors: `host` (IP address), and optionally `name` (of the device in Home Assistant; default: `Philips M3046A` with its tag or its label, or, among several monitors, the end of its MAC address) and `port` (default `24105`). Empty: discover one monitor via UDP broadcast, which only works on its own subnet. |
| `tags` | see [Configuration](configuration.md#tags) | Your tags for the monitors: `mac` and `tag`. |
| `language` | `de` | Language of the sensor names: `en` or `de`. |
| `names_file` | `names.toml` | Your own sensor names or another language, see [Configuration](configuration.md#names). |
| `log_level` | `info` | `debug` for verbose logs. |

### For the Mosquitto add-on specifically

Nothing to configure: with `mqtt_host` empty (or `localhost`) and no
`mqtt_username`, the add-on asks the Supervisor for Mosquitto's login and
connects to `localhost`. It uses the host's port because it runs with host
networking; if you changed that port in the Mosquitto add-on, set `mqtt_port`.
A login you enter yourself takes precedence, and the one from Home Assistant is
never sent to another broker.

## Verify it's working

1. In the add-on **Log** tab, a healthy start prints:

   ```
   MQTT broker and login from the Supervisor: localhost:1883
   connected to MQTT broker localhost:1883
   monitor associated (M3046); keep-alive timeout 130 s
   ```

2. In **Settings → Devices & Services → MQTT**, a **"Philips M3046A"** device
   appears with its sensors.

3. The **Logbook/Entities** show live values. `temperature` should read a real
   value (~22 °C); the others stay `unknown` until the relevant sensor is
   connected (ECG leads, SpO₂ clip, NBP cuff).

## Sensors

| Entity | Meaning | Unit |
| --- | --- | --- |
| `heart_rate_<n>` | Heart Rate (ECG) | bpm |
| `respiration_rate_<n>` | Respiration Rate | rpm |
| `temperature_<n>` | Temperature | °C |
| `nbp_systolic_<n>` / `nbp_diastolic_<n>` / `nbp_mean_<n>` | Non-invasive blood pressure (NBP) | mmHg |
| `spo2_<n>` | SpO₂ saturation | % |
| `pulse_rate_<n>` | Pulse Rate | bpm |
| `patient_alarms` | All active patient alarms, or `no alarms`; `suspended` / `inhibited` while the monitor withholds them. `(latched)`: the cause is gone, but the alarm wasn't silenced at the monitor yet | |
| `technical_alarms` | All active technical alarms, INOPs (e.g. leads off), or `no alarms` | |
| `alarm_state` | `on`, `suspended` (key SUSPEND: patient alarms aren't shown, technical alarms are), `inhibited`, `silenced` (key SILENCE/RESET) or `latched` | |

Any other signal the monitor reports appears under its own entity (unknown
`SCADAType` codes are slugged automatically).
The entity ID of every reading ends with the monitor's object number, shown as
`<n>` above, e.g. `temperature_33562`. The monitor doesn't send names like
"T1"; the number tells sensors of the same type apart. The displayed name has it
only if there are several: "Temperature" becomes "Temperature 33562" when a second
temperature appears. A sensor
without a valid reading (e.g. a lead that came off) shows **unknown**. The
device shows **unavailable** when the add-on stops or the monitor's connection
is lost; a monitor which is switched off is noticed after about 130 s.

Entity IDs are made of the model, the last six digits of the monitor's MAC
address and the names above, e.g.
`sensor.philips_m3046a_0d348a_temperature_33562`. They don't change with the
language (`language`), your own names (`names_file`) or the `name` of the device.

### More than one monitor

List them all; each becomes a device of its own:

```yaml
monitors:
  - host: 192.168.60.20
    name: Bed 1
  - host: 192.168.60.21
    name: Bed 2
```

They are independent: if one is switched off, only its sensors become
unavailable. Several monitors need their addresses, since discovery finds only
one. The log shows the monitor's name (or address) in brackets.

### Attributes

All sensors have `monitor`, your tag for the monitor, and `bed_label`, the label
entered at the monitor (read when the bridge connects), if there are any.

Readings have the attributes `status` (`valid`, or why there is no valid value,
e.g. `unavailable`, `invalid`, `questionable`, `demo data`), `measuring`,
`in_alarm`, `alarm_off`, `object_number` and `source` (the protocol's code). They
also record long-term statistics.

`patient_alarms` and `technical_alarms` have `count` and `alarms`, a list with
`text`, `source`, `code`, `priority` (`low`, `medium`, `high`) and `state`
(`active`, `latched`, `silenced`, …) of each alarm. Unlike the text, `source`,
`code` and `priority` don't depend on the monitor's language, so use them in
automations:

```yaml
{{ (state_attr('sensor.philips_m3046a_0d348a_patient_alarms', 'alarms') or [])
   | selectattr('source', 'eq', 'NOM_TEMP') | list | count > 0 }}
```

Over MQTT the attributes are JSON on `<topic of the sensor>/attributes`.

## Dashboard

[`dashboard.yaml.jinja`](dashboard.yaml.jinja) makes a dashboard for one monitor:
its alarms, and the current values and last 6 hours of every reading, grouped by
vital sign. It needs no custom cards. It is a template because the entity IDs of
the readings end with object numbers, which it looks up in your Home Assistant.

1. Open **Developer tools → Template**, replace the content of the editor with
   the file, and set `monitor` near the top to the start of your monitor's entity
   IDs, e.g. `sensor.philips_m3046a_0d348a`.
2. Copy the result.
3. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, open
   it, then **Edit (pencil) → ⋮ → Raw configuration editor**: replace everything
   with the result and save.

Do it again if the monitor gets a sensor it didn't have before: the result lists
the readings which Home Assistant knew at that time.

## Troubleshooting

| Log message | Cause | Fix |
| --- | --- | --- |
| `no MQTT service from the Supervisor` | Mosquitto add-on missing or not running | Install or start it, then restart this add-on. |
| `MQTT broker … unreachable` | Mosquitto not running, or wrong `mqtt_host` / `mqtt_port` | Check Mosquitto is running and its port on the host. |
| `… unreachable (… certificate verify failed …)` | The broker's certificate isn't trusted, or is for another host name | Set `mqtt_ca_cert`, and use the name in the certificate as `mqtt_host`. |
| `MQTT broker … refused the connection` | Wrong login | Clear `mqtt_username` and `mqtt_password` to use the one from Home Assistant, or correct them. |
| `could not associate with the monitor` / `monitor connection failed` | Can't reach the monitor | Ensure its address is in `monitors` and the HA→monitor path allows **UDP 24105**. |
| Sensors stay `unknown` | No patient/sensors attached | Expected — attach leads, an SpO₂ clip, or a cuff. |
| Add-on fails to build | 32-bit OS | Use 64-bit Home Assistant OS (`aarch64`). |
| Device doesn't appear | MQTT discovery off | Enable discovery in the MQTT integration. |

## Other ways to run (not Home Assistant OS)

- **Home Assistant Container / Core** — run it as a Docker container
  (`docker-compose.yml`) or a systemd service. See
  [Deployment](deployment.md).
- If the bridge runs **on the monitor's subnet**, leave `monitors` empty
  (broadcast discovery works there) and point `mqtt_host` at the broker.

> This project is a research/automation tool — **not** a medical device. Do not
> use it for clinical decision-making.
