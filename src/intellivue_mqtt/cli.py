"""Command line entry point and long-running service loop."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from dataclasses import replace
from types import FrameType

from intellivue_mqtt.config import Config, load_config, validate
from intellivue_mqtt.names import languages
from intellivue_mqtt.service import serve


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
    parser.add_argument("--mqtt-tls", action="store_true", default=None, help="encrypt with TLS")
    parser.add_argument("--mqtt-ca-cert", help="CA certificate (PEM) which signed the broker's")
    parser.add_argument("--discovery-prefix")
    parser.add_argument("--bind-host")
    parser.add_argument("--bind-port", type=int)
    parser.add_argument("--monitor-name", help="name of the device in Home Assistant")
    parser.add_argument(
        "--monitor-host", action="append", help="monitor to connect to; repeat it for several"
    )
    parser.add_argument("--monitor-port", type=int)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--language", help=f"of the sensor names: {', '.join(languages())}")
    parser.add_argument("--names-file", help="TOML file with your own sensor names")
    parser.add_argument("--duration", type=float, help="run for N seconds (default: forever)")
    parser.add_argument("--log-level", default=None, help="debug|info|warning|error")
    return parser


def _apply_cli_overrides(cfg: Config, args: argparse.Namespace) -> Config:
    mqtt = cfg.mqtt
    if args.mqtt_host is not None:
        mqtt = replace(mqtt, host=args.mqtt_host)
    if args.mqtt_port is not None:
        mqtt = replace(mqtt, port=args.mqtt_port)
    if args.mqtt_username is not None:
        mqtt = replace(mqtt, username=args.mqtt_username)
    if args.mqtt_password is not None:
        mqtt = replace(mqtt, password=args.mqtt_password)
    if args.mqtt_tls is not None:
        mqtt = replace(mqtt, tls=args.mqtt_tls)
    if args.mqtt_ca_cert is not None:
        mqtt = replace(mqtt, ca_cert=args.mqtt_ca_cert)
    if args.discovery_prefix is not None:
        mqtt = replace(mqtt, discovery_prefix=args.discovery_prefix)
    monitors = cfg.monitors
    if args.monitor_host is not None:
        monitors = tuple(replace(monitors[0], host=host, name=None) for host in args.monitor_host)
    for option, setting in (
        ("bind_host", "bind_host"),
        ("bind_port", "bind_port"),
        ("monitor_name", "name"),
        ("monitor_port", "port"),
        ("timeout", "timeout"),
    ):
        if (value := getattr(args, option)) is not None:
            monitors = tuple(replace(monitor, **{setting: value}) for monitor in monitors)
    names = cfg.names
    if args.language is not None:
        names = replace(names, language=args.language)
    if args.names_file is not None:
        names = replace(names, file=args.names_file)
    return replace(cfg, mqtt=mqtt, monitors=monitors, names=names)


def _terminate(signum: int, frame: FrameType | None) -> None:
    """Shut down on SIGTERM as on Ctrl-C.

    Needed in a container, where the bridge is PID 1: the kernel drops signals
    to PID 1 which it has no handler for.
    """
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    log_level = args.log_level or os.environ.get("INTELLIVUE_LOG_LEVEL") or "INFO"
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s",
    )

    try:
        cfg = _apply_cli_overrides(load_config(args.config), args)
        validate(cfg)
    except (OSError, ValueError) as err:
        print(f"error: invalid configuration: {err}", file=sys.stderr)
        return 2
    if not cfg.mqtt.host:
        print(
            "error: an MQTT broker host is required "
            "(--mqtt-host, [mqtt].host in a --config file, or INTELLIVUE_MQTT_HOST)",
            file=sys.stderr,
        )
        return 2

    signal.signal(signal.SIGTERM, _terminate)
    return serve(cfg, args.duration)
