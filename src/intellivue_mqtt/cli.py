"""Command line entry point and long-running service loop."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from dataclasses import replace

from intellipy.client import AssociationError

from intellivue_mqtt.bridge import Bridge
from intellivue_mqtt.config import Config, load_config
from intellivue_mqtt.mqtt import MqttPublisher
from intellivue_mqtt.source import MonitorSource

log = logging.getLogger("intellivue_mqtt")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="intellivue-mqtt",
        description="Bridge a Philips IntelliVue monitor to MQTT for Home Assistant.",
    )
    parser.add_argument("--config", help="path to a TOML config file")
    parser.add_argument("--mqtt-host", help="MQTT broker host")
    parser.add_argument("--mqtt-port", type=int)
    parser.add_argument("--mqtt-username")
    parser.add_argument("--mqtt-password")
    parser.add_argument("--discovery-prefix")
    parser.add_argument("--bind-host")
    parser.add_argument("--bind-port", type=int)
    parser.add_argument("--monitor-host")
    parser.add_argument("--monitor-port", type=int)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--duration", type=float, help="run for N seconds (default: forever)")
    parser.add_argument("--log-level", default=None, help="debug|info|warning|error")
    return parser


def _apply_cli_overrides(cfg: Config, args: argparse.Namespace) -> Config:
    mqtt = cfg.mqtt
    monitor = cfg.monitor
    if args.mqtt_host is not None:
        mqtt = replace(mqtt, host=args.mqtt_host)
    if args.mqtt_port is not None:
        mqtt = replace(mqtt, port=args.mqtt_port)
    if args.mqtt_username is not None:
        mqtt = replace(mqtt, username=args.mqtt_username)
    if args.mqtt_password is not None:
        mqtt = replace(mqtt, password=args.mqtt_password)
    if args.discovery_prefix is not None:
        mqtt = replace(mqtt, discovery_prefix=args.discovery_prefix)
    if args.bind_host is not None:
        monitor = replace(monitor, bind_host=args.bind_host)
    if args.bind_port is not None:
        monitor = replace(monitor, bind_port=args.bind_port)
    if args.monitor_host is not None:
        monitor = replace(monitor, host=args.monitor_host)
    if args.monitor_port is not None:
        monitor = replace(monitor, port=args.monitor_port)
    if args.timeout is not None:
        monitor = replace(monitor, timeout=args.timeout)
    return Config(mqtt=mqtt, monitor=monitor)


def serve(cfg: Config, duration: float | None) -> int:
    """Run the bridge, reconnecting to the monitor if the association drops."""
    publisher = MqttPublisher(
        cfg.mqtt.host,
        cfg.mqtt.port,
        username=cfg.mqtt.username,
        password=cfg.mqtt.password,
        discovery_prefix=cfg.mqtt.discovery_prefix,
        availability_topic=cfg.mqtt.availability_topic,
    )
    publisher.connect()

    bridge = Bridge(publisher, availability_topic=cfg.mqtt.availability_topic)

    while True:
        try:
            with MonitorSource(
                "udp",
                port_address=cfg.monitor.bind_host,
                port_number=cfg.monitor.bind_port,
                timeout=cfg.monitor.timeout,
            ) as source:
                if cfg.monitor.host:
                    source.associate_direct(cfg.monitor.host, cfg.monitor.port)
                else:
                    source.associate()
                log.info(
                    "monitor associated (%s); keep-alive timeout %.0f s",
                    (source.monitor or {}).get("model") or "unknown",
                    source.keep_alive_time,
                )
                bridge.run(source, duration=duration)
        except KeyboardInterrupt:
            log.info("interrupted")
            break
        except AssociationError as err:
            # The monitor refused or never answered the association handshake.
            # This is a normal, self-healing transient (e.g. the monitor still
            # holds a session from an unclean shutdown), so report it as a
            # single friendly line rather than an error with a traceback.
            log.warning("could not associate with the monitor: %s", err)
        except Exception:
            log.exception("monitor stream failed")
        if duration is not None:
            break
        log.info("reconnecting to monitor in %.1f s", cfg.monitor.reconnect_delay)
        time.sleep(cfg.monitor.reconnect_delay)

    publisher.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    log_level = args.log_level or os.environ.get("INTELLIVUE_LOG_LEVEL") or "INFO"
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    cfg = _apply_cli_overrides(load_config(args.config), args)
    if not cfg.mqtt.host:
        print(
            "error: an MQTT broker host is required "
            "(--mqtt-host, [mqtt].host in a --config file, or INTELLIVUE_MQTT_HOST)",
            file=sys.stderr,
        )
        return 2

    return serve(cfg, args.duration)
