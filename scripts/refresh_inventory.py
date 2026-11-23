from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import json
import subprocess

SOURCE_ROOT = Path.home() / "Desktop" / "跟着光去远方_三平台日更"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_CSV = PROJECT_ROOT / "data" / "inventory.csv"


def inspect_video(path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(path),
    ]
    info = json.loads(subprocess.check_output(cmd))
    stream = info["streams"][0]
    width = int(stream["width"])
    height = int(stream["height"])
    orientation = "竖屏" if height > width else ("横屏" if width > height else "方形")
    return {
        "批次": path.relative_to(SOURCE_ROOT).parts[0],
        "期号": path.name.split("_")[0],
        "来源栏目": path.relative_to(SOURCE_ROOT).parts[1],
        "宽": width,
        "高": height,
        "秒": round(float(info["format"]["duration"]), 2),
        "画幅": orientation,
        "原成片": str(path),
    }


def refresh() -> None:
    if not SOURCE_ROOT.exists():
        raise SystemExit(f"片源目录不存在: {SOURCE_ROOT}")
    paths = sorted(SOURCE_ROOT.glob("20??-??-??/*/*/*.mp4"))
    if not paths:
        raise SystemExit(f"未在 {SOURCE_ROOT} 找到任何 .mp4 成片。")

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(inspect_video, paths))

    tmp = OUT_CSV.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(OUT_CSV)

    vertical = sum(1 for r in rows if r["画幅"] == "竖屏")
    horizontal = sum(1 for r in rows if r["画幅"] == "横屏")
    print(f"已刷新库存: 共 {len(rows)} 条（竖屏 {vertical} / 横屏 {horizontal}）-> {OUT_CSV}")


if __name__ == "__main__":
    refresh()
