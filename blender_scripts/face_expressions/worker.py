# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import sys, json

sys.dont_write_bytecode = True
worker_dir = Path(__file__).resolve().parent
repo_root = worker_dir.parents[1]
sys.path.insert(0, str(repo_root))
sys.path.insert(0, str(worker_dir))
from scene import load_asset, capture

mode, input_path, job_path, folder = sys.argv[sys.argv.index("--") + 1 :]
job = json.loads(Path(job_path).read_text(encoding="utf-8-sig"))
w = Path(folder)
load_asset(Path(input_path))
if mode == "prepare":
    capture(job["options"], job["profile"], w)
elif mode == "install":
    from install import install

    install(job, w)
elif mode in ("verify", "baseline"):
    from verify import verify

    verify(job, w, baseline=(mode == "baseline"))
