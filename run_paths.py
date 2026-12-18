"""Keep the outputs of a reconstruction together, including CLI and UI runs."""
from datetime import datetime
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / "outputs"


def new_run():
    folder = OUTPUTS / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder.mkdir(parents=True)
    return folder


def current_run(create=False):
    if os.environ.get("ROOMSCALE_RUN"):
        return Path(os.environ["ROOMSCALE_RUN"]).resolve()
    if create:
        return new_run()
    return max((p.parent for p in OUTPUTS.glob("*/point_cloud.ply")),
               default=OUTPUTS / "no_reconstruction")


def owner(folder):
    folder = Path(folder).resolve()
    for parent in (folder, *folder.parents):
        if (parent / "prediction.npz").is_file() and (parent / "point_cloud.ply").is_file():
            return parent
    return None
