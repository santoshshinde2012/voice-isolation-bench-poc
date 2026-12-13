"""Command line entry point: ``vibench {prepare,run,enterprise,report,all,info,pick,app}``."""

from __future__ import annotations

import argparse
import json
import logging
import platform
import random
import sys
from pathlib import Path

import numpy as np

from vibench import __version__
from vibench.config import BenchConfig, load_config
from vibench.datasets.user_folder import InputError

log = logging.getLogger("vibench")


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        torch.use_deterministic_algorithms(True, warn_only=True)
    except ImportError:  # torch is optional for report-only use
        pass


def _run_info(cfg: BenchConfig) -> dict[str, object]:
    from importlib.metadata import PackageNotFoundError, version

    pkgs = {}
    for name in (
        "faster-whisper",
        "ctranslate2",
        "torch",
        "deepfilternet",
        "pyrnnoise",
        "noisereduce",
        "silero-vad",
        "speechmos",
        "jiwer",
        "pystoi",
    ):
        try:
            pkgs[name] = version(name)
        except PackageNotFoundError:
            pkgs[name] = "missing"
    return {
        "vibench": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "packages": pkgs,
        "config": json.loads(cfg.model_dump_json()),
    }


def cmd_prepare(cfg: BenchConfig) -> None:
    from vibench.factory import build_datasets, load_plugins

    load_plugins()
    for ds in build_datasets(cfg):
        log.info("preparing", extra={"dataset": ds.name})
        ds.prepare()


def cmd_run(cfg: BenchConfig) -> None:
    from vibench.factory import build_components, load_plugins
    from vibench.pipeline import BenchmarkRunner

    load_plugins()
    out = cfg.paths.output_dir / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "run_info.json").write_text(json.dumps(_run_info(cfg), indent=1, default=str))
    runner = BenchmarkRunner(cfg, build_components(cfg))
    runner.run_main()
    if cfg.order_test.enabled:
        runner.run_order_test()
    if cfg.streaming_check.enabled:
        runner.run_streaming_check()
    if cfg.near_silence.enabled:
        runner.run_near_silence()


def cmd_enterprise(cfg: BenchConfig) -> None:
    """Network probe, 8 kHz narrowband check and failover drill (no paid API time)."""
    from vibench.enterprise_checks import run_enterprise_checks

    for path in run_enterprise_checks(cfg):
        log.info("enterprise check written", extra={"path": str(path)})


def cmd_report(cfg: BenchConfig) -> None:
    from vibench.report.build import build_report

    build_report(cfg)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vibench", description=__doc__)
    parser.add_argument(
        "command", choices=["prepare", "run", "enterprise", "report", "all", "info", "pick", "app"]
    )
    parser.add_argument("--config", type=Path, default=Path("configs/default.yaml"))
    parser.add_argument("--log-level", default="INFO")
    pick = parser.add_argument_group("pick and app")
    pick.add_argument("--input", type=Path, help="pick: folder of recordings")
    pick.add_argument("--budget-ms", type=float, default=None, help="pick: latency budget")
    pick.add_argument(
        "--scenario", default="any", choices=["any", "phone", "call_center", "open_office"]
    )
    pick.add_argument("--transcripts", type=Path, help="pick: JSON of file name -> transcript")
    pick.add_argument(
        "--telephony-check",
        action="store_true",
        help="pick: also run every option on a simulated 8 kHz G.711 phone channel",
    )
    pick.add_argument(
        "--monthly-hours",
        type=float,
        default=None,
        help="pick: audio hours per month for the cost and scale estimate",
    )
    pick.add_argument(
        "--export-config",
        type=Path,
        default=None,
        help="pick: write the recommended pipeline config (.yaml, .json or .py)",
    )
    pick.add_argument(
        "--compliance",
        nargs="*",
        default=[],
        choices=["hipaa", "pci_dss", "gdpr_eu_residency", "zero_egress", "soc2"],
        help="pick: enterprise compliance requirements for the deployment gate",
    )
    pick.add_argument(
        "--network",
        default="",
        help="pick: network profile for cloud APIs (us_hosted, india_to_us, measured)",
    )
    pick.add_argument("--host", default=None, help="app: bind address (default from config)")
    pick.add_argument("--port", type=int, default=None, help="app: port (default from config)")
    args = parser.parse_args(argv)
    if args.command == "pick" and args.input is None:
        parser.print_usage(sys.stderr)
        print("vibench pick: error: --input DIR is required", file=sys.stderr)
        return 2

    from vibench.logging_setup import configure_logging

    configure_logging(args.log_level)
    from vibench.envfile import load_default_env

    load_default_env()
    try:
        cfg = load_config(args.config)
        seed_everything(cfg.seed)
        if args.command == "info":
            print(json.dumps(_run_info(cfg), indent=1, default=str))
        if args.command in ("prepare", "all"):
            cmd_prepare(cfg)
        if args.command in ("run", "all"):
            cmd_run(cfg)
        if args.command in ("enterprise", "all"):
            cmd_enterprise(cfg)
        if args.command in ("report", "all"):
            cmd_report(cfg)
        if args.command in ("pick", "app"):
            from vibench.picker import cli as picker_cli

            service = picker_cli.make_service(cfg)
            if args.command == "pick":
                return picker_cli.cmd_pick(
                    service,
                    args.input,
                    args.budget_ms,
                    args.scenario,
                    args.transcripts,
                    telephony_check=args.telephony_check,
                    monthly_hours=args.monthly_hours,
                    export_config=args.export_config,
                    compliance=args.compliance,
                    network=args.network,
                )
            from vibench.app.web.server import serve

            serve(service, args.host or cfg.picker.app_host, args.port or cfg.picker.app_port)
            return 0
    except InputError as exc:
        print(f"vibench {args.command}: error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        log.warning("interrupted; rerun the same command to resume")
        return 130
    except Exception:
        log.exception("command failed", extra={"command": args.command})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
