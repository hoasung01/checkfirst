"""CheckFirst command line.

Commands:
  python -m checkfirst ping
      Verify CoinGecko API access.
  python -m checkfirst check <solana-token-address>
      Print the verdict and every reason as JSON.
  python -m checkfirst serve [--port 8000]
      Run the web UI on http://127.0.0.1:8000/.

The CoinGecko key comes from COINGECKO_API_KEY in the environment or in
a .env file at the project root. On this machine the helper transport can
be used instead: CHECKFIRST_TRANSPORT=helper.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checkfirst.checker import check_token
from checkfirst.coingecko import CoinGeckoClient, CoinGeckoError
from checkfirst.server import serve


def load_dotenv(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(root, ".env"))
    parser = argparse.ArgumentParser(prog="checkfirst")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ping", help="verify CoinGecko API access")
    check_parser = sub.add_parser(
        "check", help="check one Solana token address"
    )
    check_parser.add_argument("address")
    serve_parser = sub.add_parser("serve", help="run the web UI")
    serve_parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "ping":
        print(json.dumps(CoinGeckoClient().ping(), indent=2))
        return 0
    if args.command == "check":
        result = check_token(args.address)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if "error" not in result else 1
    if args.command == "serve":
        return serve(args.port)
    return 2


if __name__ == "__main__":
    sys.exit(main())
