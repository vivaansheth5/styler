#!/usr/bin/env python3
"""Start the Styler web app.

    python run.py                 # http://127.0.0.1:8000
    python run.py --port 8080 --open
"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from styler.config import Settings  # noqa: E402
from styler.indexing import IndexNotReady  # noqa: E402
from styler.pipeline import Styler  # noqa: E402
from styler.server import create_app  # noqa: E402


def free_port(host: str, wanted: int) -> int:
    """`wanted`, or the next port that is not already taken by another program."""
    for port in range(wanted, wanted + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if probe.connect_ex((host, port)) != 0:
                return port
    return wanted


def main() -> int:
    settings = Settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=settings.host)
    ap.add_argument("--port", type=int, default=settings.port)
    ap.add_argument("--open", action="store_true", help="open the page in your browser")
    args = ap.parse_args()

    try:
        styler = Styler(settings)
    except IndexNotReady as exc:
        print(f"\nStyler is not ready: {exc}\n")
        return 3        # the launcher rebuilds the index and starts again
    except FileNotFoundError as exc:
        print(f"\nStyler is not ready: {exc}\n")
        return 1

    eng = styler.engine()
    port = free_port(args.host, args.port)
    if port != args.port:
        print(f"\nPort {args.port} is in use by another program, so Styler is using {port}.")
    url = f"http://{args.host}:{port}"
    print(f"\nStyler is ready: {eng['products']:,} products")
    print(f"  embeddings    {eng['embedder']['name']}")
    print(f"  vector store  {eng['store']['label']}")
    print(f"  answers       {eng['generator']['label']}")
    if eng["generator"]["kind"] != "gemini" and eng.get("public"):
        print("                (no Gemini key: add a secret named GEMINI_API_KEY in the host's settings)")
    elif eng["generator"]["kind"] != "gemini":
        print("                (no Gemini key yet: click \"Add Gemini key\" on the page)")
    elif eng["generator"].get("pending"):
        print("                (checking which Gemini model answers for this key; the page shows it in a few seconds)")
    print(f"\nOpen {url}   (Ctrl+C to stop)\n")
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()   # once the server is listening

    app = create_app(styler, settings)
    # keep the terminal quiet: no per-request lines, no development-server banner
    import logging
    from flask import cli

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    cli.show_server_banner = lambda *a, **k: None
    try:
        from waitress import serve  # a sturdier server, used when it is installed

        serve(app, host=args.host, port=port, threads=8)
    except ImportError:
        app.run(host=args.host, port=port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
