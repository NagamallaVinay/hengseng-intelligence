import json
from pathlib import Path
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[2]


def load_stocks():
    config = json.loads((ROOT / "config/stocks.json").read_text(encoding="utf-8"))
    return {
        stock["ticker"]: {
            **stock,
            "exchange": exchange,
            "timezone": market["timezone"],
            "currency": market["currency"],
        }
        for exchange, market in config["exchanges"].items()
        for stock in market["stocks"]
    }


def write_csv(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            frame.to_csv(handle, index=False)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
