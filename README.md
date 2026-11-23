# My Other Office — AI Multi-Platform Travel Video Automation

> Open-source local-first pipeline powering **My Other Office** (`@MyOtherOffice`): turn raw 4K horizontal & vertical travel footage into stabilized, localized English YouTube / Shorts / Reels / TikTok / X posts with self-hosted [Postiz](https://github.com/gitroomhq/postiz-app).

🎬 **Watch the films on YouTube**: https://www.youtube.com/@MyOtherOffice  
🐦 **Follow the build-in-public journey on X**: https://x.com/MyOtherOfficeTV  
📩 **Business & collaborations**: `maochongmao06@gmail.com`

---

## Why I Built This

I work with AI while traveling the world (Chapter 1: Tibet). Sitting on **260+ finished clips and 1,300+ raw 4K drone files**, manually cataloging orientations, checking Creative Commons music attribution, writing non-clickbait English copy, and scheduling across platforms took hours every week.

So I built a lightweight, local-first Python + FFmpeg + Docker workflow:

1. **Auto Footage Inventory (`scripts/refresh_inventory.py`)** — Scans nested footage folders with `ffprobe` to classify 9:16 vs 16:9 clips, dimensions, and duration into CSV.
2. **Restrained Nomad Copywriting Prompt (`prompts/copywriting_prompt.md`)** — Turns travel field notes into calm, poetic English for remote workers and digital nomads (zero hype or generic clickbait).
3. **One-Command Postiz Scheduling (`scripts/postiz_publish.py`)** — Validates local video paths and CC BY 4.0 music attribution, uploads via `postiz` CLI, creates drafts or scheduled posts via Postiz Public API, and writes returned post IDs back to CSV.

---

## Quick Start

```bash
# 1. Copy environment template and add your local Postiz API key
cp .env.example .env.local

# 2. Scan your local video folder
python scripts/refresh_inventory.py

# 3. Dry-run verify video paths & CC BY music attribution
python scripts/postiz_publish.py --queue data/sample_publish_queue.csv --dry-run

# 4. Push drafts to self-hosted Postiz (http://localhost:4007)
python scripts/postiz_publish.py --queue data/sample_publish_queue.csv --mode draft --youtube-id YOUR_INTEGRATION_ID
```

---

## My Nomad & AI Tech Stack

* **Social Media Scheduling**: Self-hosted Postiz (Docker + CLI)
* **Video Stabilization & GPU Encoding**: FFmpeg (`vidstabdetect` / `vidstabtransform` + NVIDIA NVENC) + OpenCV jitter scoring
* **Nomad Essentials & AI Tools**: *(Coming soon — curated list of the tools I actually pay for on the road)*

---

## Follow the Journey

* **YouTube (`@MyOtherOffice`)**: https://www.youtube.com/@MyOtherOffice
* If this repo saves you hours on your own creator workflow, give it a ⭐!

## License

MIT License
