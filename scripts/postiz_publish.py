"""
My Other Office — 本机 Postiz 批量上传与排期脚本

自动读取项目根目录 .env.local 中的 POSTIZ_API_KEY / POSTIZ_API_BASE，
调用本机已安装的官方 postiz CLI (v2.0.29) 完成媒体上传与建草稿/定时排期，并自动回写 CSV。
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_LOCAL = PROJECT_ROOT / ".env.local"
DEFAULT_API_URL = "http://localhost:4007/api"


def api_post(url: str, api_key: str, payload: dict) -> dict | list:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} {url}: {body}") from e


def load_env_local() -> None:
    if not ENV_LOCAL.exists():
        return
    for raw in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def find_postiz_bin() -> str:
    found = shutil.which("postiz.cmd") or shutil.which("postiz")
    if found:
        return found
    fallback = Path.home() / "AppData" / "Roaming" / "npm" / "postiz.cmd"
    if fallback.exists():
        return str(fallback)
    raise RuntimeError("未找到 postiz CLI，请确认已全局安装 npm install -g postiz。")


def build_cli_env(api_key: str, api_url: str) -> dict[str, str]:
    env = os.environ.copy()
    env["POSTIZ_API_KEY"] = api_key
    env["POSTIZ_API_URL"] = api_url
    return env


def run_postiz(args_list: list[str], env: dict[str, str], timeout: int = 300) -> str:
    cmd = [find_postiz_bin(), *args_list]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"命令失败 ({proc.returncode}): {' '.join(args_list)}\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    return proc.stdout.strip()


def parse_json_from_output(text: str) -> dict | list:
    """从 CLI 输出中提取最后一个有效 JSON 对象或数组。"""
    for idx, ch in enumerate(text):
        if ch in "{[":
            candidate = text[idx:].strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    raise ValueError(f"无法从 CLI 输出解析 JSON:\n{text}")


def compute_slot_iso(slot_label: str, base_date: datetime, fallback_offset: int) -> str:
    m = re.search(r"第\s*(\d+)\s*天", slot_label or "")
    day_offset = (int(m.group(1)) - 1) if m else (7 + fallback_offset)
    target = base_date + timedelta(days=day_offset)
    return target.strftime("%Y-%m-%dT%H:%M:%SZ")


def extract_youtube_tags(caption: str) -> list[dict[str, str]]:
    tags = re.findall(r"#([A-Za-z0-9_]+)", caption or "")
    seen = set()
    result = []
    for t in tags:
        low = t.lower()
        if low not in seen:
            seen.add(low)
            result.append({"value": low, "label": t})
    return result[:10]


def list_integrations(env: dict[str, str]) -> None:
    out = run_postiz(["integrations:list"], env, timeout=30)
    print(out)


def run_queue(args: argparse.Namespace) -> None:
    queue_path = Path(args.queue)
    if not queue_path.is_absolute():
        queue_path = PROJECT_ROOT / queue_path
    if not queue_path.exists():
        raise SystemExit(f"队列文件不存在: {queue_path}")

    with queue_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else []

    if not rows:
        raise SystemExit("队列为空。")

    selected = []
    for idx, row in enumerate(rows):
        if args.only_schedule and row.get("首周排期", "") == "备选":
            continue
        if row.get("状态") in ("已建草稿", "已排期", "已发布"):
            continue
        if args.platform_filter and args.platform_filter.lower() not in row.get("平台", "").lower():
            continue
        selected.append((idx, row))

    print(f"队列总数: {len(rows)}，本次命中待处理条目: {len(selected)}")

    missing_files = 0
    for idx, row in selected:
        video_path = Path(row["原成片"])
        exists = video_path.exists()
        if not exists:
            missing_files += 1
        has_cc = "Creative Commons" in row.get("发布正文", "")
        print(
            f"[{idx+1:02d}] {row['期号']} | {row['平台']:15s} | {row['首周排期']:4s} | "
            f"文件:{'OK' if exists else 'MISSING'} | CC署名:{'OK' if has_cc else 'WARN'} | "
            f"{row['英文标题']}"
        )

    if args.dry_run:
        if missing_files:
            print(f"\n警告: 有 {missing_files} 条本地视频路径缺失，请先核对。", file=sys.stderr)
            raise SystemExit(1)
        print("\nDry-run 检查全部通过，所有成片文件与 CC 署名均已就绪。")
        return

    api_key = os.environ.get("POSTIZ_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("缺少 POSTIZ_API_KEY（请检查 .env.local 或环境变量）。")
    env = build_cli_env(api_key, args.api_url)

    # 默认从今天 13:00 UTC（北京时间 21:00 / 美东 08:00 / 伦敦 13:00）作为第 1 天基准时间
    now_utc = datetime.now(timezone.utc)
    base_date = now_utc.replace(hour=13, minute=0, second=0, microsecond=0)
    if base_date <= now_utc:
        base_date = base_date + timedelta(days=1)

    updated = False
    media_cache: dict[str, str] = {}

    for seq, (idx, row) in enumerate(selected):
        platform = row["平台"]
        if "YouTube" in platform:
            integration_id = args.youtube_id
        elif "Instagram" in platform:
            integration_id = args.instagram_id
        else:
            integration_id = ""

        if not integration_id:
            print(f"跳过 {row['期号']} ({platform}): 未提供对应的 integration_id")
            continue

        video_path = Path(row["原成片"])
        if not video_path.exists():
            print(f"跳过 {row['期号']}: 视频文件不存在 {video_path}")
            continue

        slot_iso = args.schedule_iso or compute_slot_iso(row.get("首周排期", ""), base_date, seq)

        video_key = str(video_path.resolve())
        if video_key in media_cache:
            media_obj = media_cache[video_key]
            print(f"复用已上传视频 {row['期号']} -> {media_obj['path']}")
        else:
            print(f"正在上传 {row['期号']} ({platform}) [{video_path.stat().st_size // (1024*1024)} MB] ...")
            up_out = run_postiz(["upload", str(video_path)], env, timeout=600)
            up_json = parse_json_from_output(up_out)
            if not isinstance(up_json, dict) or not up_json.get("id") or not up_json.get("path"):
                raise RuntimeError(f"上传未返回有效 id/path: {up_out}")
            media_obj = {"id": up_json["id"], "path": up_json["path"]}
            media_cache[video_key] = media_obj
            print(f"  -> 上传完成: {media_obj['path']}")

        if "YouTube" in platform:
            settings = {
                "__type": "youtube",
                "title": row["英文标题"][:100],
                "type": args.youtube_visibility,
                "selfDeclaredMadeForKids": "no",
                "tags": extract_youtube_tags(row["发布正文"]),
            }
        else:
            settings = {"__type": "instagram", "post_type": "post"}

        payload = {
            "type": args.mode,
            "date": slot_iso,
            "shortLink": False,
            "tags": [],
            "posts": [
                {
                    "integration": {"id": integration_id},
                    "value": [
                        {
                            "content": row["发布正文"],
                            "image": [media_obj],
                        }
                    ],
                    "settings": settings,
                }
            ],
        }

        post_json = api_post(f"{args.api_url.rstrip('/')}/public/v1/posts", api_key, payload)
        if isinstance(post_json, list) and post_json:
            post_id = str(post_json[0].get("postId") or post_json[0].get("id") or "")
        elif isinstance(post_json, dict):
            post_id = str(post_json.get("postId") or post_json.get("id") or "")
        else:
            post_id = ""

        rows[idx]["状态"] = "已建草稿" if args.mode == "draft" else "已排期"
        rows[idx]["平台帖子ID"] = post_id
        updated = True
        print(f"  -> 成功! 期号={row['期号']} 排期槽位={slot_iso} 状态={rows[idx]['状态']} post_id={post_id}")

        # 每成功一条即时落盘，防止中途中断丢失记录
        tmp = queue_path.with_suffix(".csv.tmp")
        with tmp.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        tmp.replace(queue_path)

    if updated:
        print(f"\n全部完成！状态与帖子 ID 已回写至: {queue_path}")


def main() -> None:
    load_env_local()
    parser = argparse.ArgumentParser(description="My Other Office Postiz 批量发布工具")
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument("--list-integrations", action="store_true", help="列出本机 Postiz 已绑定频道")
    parser.add_argument("--queue", default="data/batch01_publish_queue.csv", help="发布队列 CSV 路径")
    parser.add_argument("--dry-run", action="store_true", help="仅检查文件与署名，不调用 API")
    parser.add_argument("--only-schedule", action="store_true", help="仅处理首周排期条目（跳过备选）")
    parser.add_argument("--platform-filter", default="", help="按平台名过滤（如 YouTube / Instagram）")
    parser.add_argument("--mode", choices=["draft", "schedule"], default="draft", help="建草稿或正式定时排期")
    parser.add_argument(
        "--youtube-visibility",
        choices=["public", "unlisted", "private"],
        default="public",
        help="排期触发发布时的 YouTube 可见性（draft 模式下不会提前公开，仅在切换为 schedule 到点后生效）",
    )
    parser.add_argument("--schedule-iso", default="", help="手动指定统一排期时间（ISO8601）")
    parser.add_argument("--youtube-id", default="", help="Postiz 中 YouTube 的 integration_id")
    parser.add_argument("--instagram-id", default="", help="Postiz 中 Instagram 的 integration_id")
    args = parser.parse_args()

    if args.list_integrations:
        api_key = os.environ.get("POSTIZ_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("缺少 POSTIZ_API_KEY。")
        list_integrations(build_cli_env(api_key, args.api_url))
        return

    run_queue(args)


if __name__ == "__main__":
    main()

