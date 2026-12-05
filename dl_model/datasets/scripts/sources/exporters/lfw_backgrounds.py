"""Export LFW parquet images to JPEG backgrounds for compositing.

Run:
    python DevTools/export_backgrounds.py
"""

import argparse
import io

from pathlib import Path

import duckdb
from PIL import Image

from dl_model.datasets.scripts.paths import RAW_ROOT


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--parquet", type=Path, default=RAW_ROOT / "backgrounds" / "lfw.parquet")
    parser.add_argument("--output", type=Path, default=RAW_ROOT / "backgrounds" / "lfw_images")
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)

    connection = duckdb.connect()
    cursor = connection.execute(f"select image from read_parquet('{args.parquet}')")

    index = 0

    while True:
        batch = cursor.fetchmany(128)
        if not batch:
            break
        for (value,) in batch:
            image = Image.open(io.BytesIO(value["bytes"])).convert("RGB")
            image.save(args.output / f"{index:05d}.jpg", quality=92)
            index += 1

    print(f"exported {index} backgrounds to {args.output}")


if __name__ == "__main__":
    main()
