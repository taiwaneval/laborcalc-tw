"""以 private salt 重生每個封存的 private 題集，比對 repo 裡的 sealed manifest。

  TAIWANEVAL_PRIVATE_SALT=... python3 tools/verify_private.py <release>

gold/releases/<release>/sealed/<family>.manifest.json 是 private 題集封存時的 manifest 原樣副本：記題目檔的
items_sha256、對照的 public manifest sha256 與 public_overlap，不含 salt 與題目。本工具以它記的 n、as_of 與
generator_version 把題集重生到暫存目錄，manifest 要逐 byte 相同（所以題目也相同）；本機有
gold/releases/<release>/private/<family>.jsonl 時，也比對它的 sha256。

salt 公開後任何人都能跑；在那之前只有持有 salt 的人能跑。不印出 salt 或題目。全部一致時 exit 0，否則 exit 1。
"""
from __future__ import annotations

import argparse
import contextlib
import io
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from paths import RELEASES  # noqa: E402


def _generate():
    s = importlib.util.spec_from_file_location("gen_verify_private", ROOT / "gold/generate.py")
    gen = importlib.util.module_from_spec(s); s.loader.exec_module(gen); return gen


def verify(release: str, sealed_dir: Path | None = None, private_dir: Path | None = None,
           public_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """回傳 (通過的 family, 失敗說明)。沒有 salt 或沒有任何 sealed manifest 也算失敗。"""
    sealed_dir = Path(sealed_dir) if sealed_dir else RELEASES / release / "sealed"
    private_dir = Path(private_dir) if private_dir else RELEASES / release / "private"
    if not os.environ.get("TAIWANEVAL_PRIVATE_SALT"):
        return [], ["沒有環境變數 TAIWANEVAL_PRIVATE_SALT"]
    sealed = sorted(sealed_dir.glob("*.manifest.json"))
    if not sealed:
        return [], [f"{sealed_dir} 沒有任何封存的 manifest"]
    gen, ok, bad = _generate(), [], []
    for mf in sealed:
        fid = mf.name.removesuffix(".manifest.json")
        m = json.loads(mf.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            try:
                with contextlib.redirect_stdout(io.StringIO()):          # generate 會印題數與暫存路徑
                    gen.generate(fid, release, "private", m["n"] + m.get("rejected", 0), out_dir=Path(tmp), as_of=m["as_of"],
                                 pin_generator_version=m["generator_version"], public_dir=public_dir)
            except SystemExit as e:
                bad.append(f"{fid}：重生失敗：{e}")
                continue
            if (Path(tmp) / f"{fid}.manifest.json").read_bytes() != mf.read_bytes():
                bad.append(f"{fid}：重生的 manifest 與封存的不同（salt 不對，或產生器、family、public 題集改過）")
                continue
        local = private_dir / f"{fid}.jsonl"
        if local.exists() and hashlib.sha256(local.read_bytes()).hexdigest() != m["items_sha256"]:
            bad.append(f"{fid}：本機 {local} 的 sha256 與封存的 items_sha256 不同")
            continue
        ok.append(fid)
    return ok, bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("release")
    a = ap.parse_args()
    ok, bad = verify(a.release)
    for fid in ok:
        print(f"OK    {fid}")
    for b in bad:
        print(f"FAIL  {b}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
