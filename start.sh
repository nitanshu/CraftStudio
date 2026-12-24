#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8090
