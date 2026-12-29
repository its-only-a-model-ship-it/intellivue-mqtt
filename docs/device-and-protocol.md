# The device and its protocol

Notes from reverse-engineering the **Philips M3046A** (IntelliVue M2/M3/M4
compact portable monitor, ~2002, Agilent-era firmware, app SW Release D.12.00).

## Getting the monitor an IP address

- The M3046A speaks **classic BOOTP (RFC 951), not DHCP** — its request carries
  no DHCP options. Most DHCP servers (including UniFi) ignore it, so it never
  gets an address by default.
- **Fix:** add a **"Fixed IP Address" reservation** for the monitor's MAC in the
  DHCP server (UniFi's dnsmasq answers BOOTP when a reservation matches). This
  was verified to work.
- The "LAN ist nicht unterstützt" message is just the monitor complaining it has
  no IP; it does **not** mean the LAN feature is absent.

## Data export protocol

- Transport: **UDP**. Monitors broadcast a *Connect Indication* on **UDP 24005**;
  data flows on **UDP 24105** (default).
- The wire format is the **Philips IntelliVue Data Export** protocol, an
  ISO/IEEE 11073-based, request/response protocol layered over UDP.
- Flow: *association → MDS create → extended poll → periodic poll results*.
  Numerics and alarms arrive about once a second (measured on the M3046A,
  although it negotiates a slow minimum poll period); waveforms can be hundreds
  of Hz. This bridge only forwards numerics and alarms.
- LAN data export is disabled while the monitor is joined to a Philips
  Information Center / central station.

## M3046A-specific quirks handled by this project

- **Labels**: the monitor does not emit `NOM_ATTR_ID_LABEL`. The physiological
  identity of each value is in the `SCADAType` field of the `NuObsValue`
  (e.g. `NOM_ECG_CARD_BEAT_RATE` → heart rate). `intellivue_mqtt.labels` maps
  these to friendly names; unknown codes fall back to a slug.
- **Enumeration**: `enumerate()` returns 0 signals for the same reason — the
  label metadata is absent, not the data.
- **Clock**: the monitor's RTC can be stuck at 1997 (dead battery). Timestamps
  are taken on the bridge side, so this is irrelevant.
- **Association abort on reconnect**: the monitor holds an association until it
  times out, so it answers the first `AssociationRequest` after an unclean
  shutdown (the bridge being killed, or a network blip) with `AssociationAbort`.
  This is transient — the following attempt succeeds — so the bridge logs it as
  a warning, not an error.
- **No liveness signal**: a powered-off monitor just stops answering; it sends
  nothing. The bridge therefore watches for silence: if no packet arrives for
  the negotiated association timeout (~130 s, since the monitor reports a slow
  poll period), it treats the monitor as gone and re-associates, so powering
  the monitor off and back on is picked up without a restart.
