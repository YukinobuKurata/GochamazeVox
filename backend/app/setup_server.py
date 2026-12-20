"""Explicit opt-in for one local production setup session."""

import argparse
from pathlib import Path

import uvicorn

from app.main import create_app
from app.services.setup_files import Profile, local


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--inbox", type=Path)
    parser.add_argument("--asset", nargs=2, action="append", default=[], metavar=("ID", "WAV"))
    parser.add_argument("--normal", nargs=3, metavar=("SOURCE", "PYTHON", "MODEL"))
    args = parser.parse_args()
    if not local(args.data).is_dir():
        parser.error("existing data directory required")
    if args.inbox and (
        args.inbox.is_relative_to(args.data) or args.data.is_relative_to(args.inbox)
    ):
        parser.error("use separate data and WAV directories")
    if not 1 <= args.port <= 65535:
        parser.error("explicit port required")
    files = {key: Path(value) for key, value in args.asset}
    if len(files) != len(args.asset):
        parser.error("duplicate asset ID")
    engine = (
        dict(zip(("itts_v5_dir", "itts_v5_python", "model_normal_path"), args.normal, strict=True))
        if args.normal
        else {}
    )
    profile = Profile(args.inbox, files, engine)
    uvicorn.run(create_app(args.data, setup_profile=profile), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
