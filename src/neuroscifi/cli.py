"""The `nsf` command. Sub-commands live in the modules listed in COMMAND_MODULES."""
import argparse
from importlib import import_module
import sys

COMMAND_MODULES = [
    "neuroscifi.pocket.cli",
    "neuroscifi.lab.cli",
    "neuroscifi.files_cli",
    "neuroscifi.instance.cli",
    "neuroscifi.console.cli",
    "neuroscifi.acceptance.cli",
    "neuroscifi.webcortex.cli",
    "neuroscifi.webcortex.evolution",
    "neuroscifi.inference.cli",
    "neuroscifi.voice.cli",
    "neuroscifi.resources.cli",
    "neuroscifi.setup_cli",
    "neuroscifi.stack.cli",
    "neuroscifi.start_cli",
    "neuroscifi.check_cli",
    "neuroscifi.uninstall_cli",
    "neuroscifi.artifacts.inspect_cli",
    "neuroscifi.artifacts.cli",
    "neuroscifi.artifacts.forms_cli",
    "neuroscifi.mcs.cli",
    "neuroscifi.sleep.cli",
    "neuroscifi.rest.cli",
    "neuroscifi.growth.cli",
    "neuroscifi.learning.cli",
    "neuroscifi.nervous.cli",
    "neuroscifi.machine.cli",
    "neuroscifi.dialogue.cli",
    "neuroscifi.learned_cli",
]


class _Version(argparse.Action):
    """--version: "nsf 1.1.6 (commit <40 hex>)", or "(unknown commit)" (setup_record.app_identity), looked up only
    when asked."""

    def __init__(self, option_strings, dest=argparse.SUPPRESS, default=argparse.SUPPRESS, help=None):
        super().__init__(option_strings, dest=dest, default=default, nargs=0, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        from . import setup_record
        app = setup_record.app_identity()
        commit = f"commit {app['commit']}" if app["commit"] else "unknown commit"
        print(f"nsf {app['version']} ({commit})")
        parser.exit()


def build_parser():
    parser = argparse.ArgumentParser(prog="nsf", description="NeuroSciFi command line.")
    parser.add_argument("--version", action=_Version, help="show the version and the installed commit, and exit")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name in COMMAND_MODULES:
        try:
            module = import_module(name)
        except ModuleNotFoundError as error:
            if error.name == name or name.startswith(error.name + "."):
                continue
            raise
        module.register(sub)
    return parser


def main(argv=None):
    parser = build_parser()
    args, args.extra = parser.parse_known_args(argv)
    if args.extra and not getattr(args, "passthrough", False):
        parser.error("unrecognized arguments: " + " ".join(args.extra))
    from .rest import observe
    observe.command(sys.argv[1:] if argv is None else argv, getattr(args, "db", None))     # O1
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
