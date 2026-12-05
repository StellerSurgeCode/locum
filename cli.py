"""One desktop tool call. DeepSeek Harness uses this entry."""

from __future__ import annotations

import json
import sys

import desktop


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"text": "缺少工具名。"}, ensure_ascii=False))
        return 2
    name = sys.argv[1]
    raw = sys.argv[2] if len(sys.argv) > 2 else "{}"
    try:
        args = json.loads(raw)
    except json.JSONDecodeError:
        print(json.dumps({"text": "参数不是 JSON。"}, ensure_ascii=False))
        return 2
    result = desktop.dispatch(name, args if isinstance(args, dict) else {})
    text = str(result.get("text") or "")
    payload = {"text": text}
    if result.get("image_b64"):
        payload["image_b64"] = result["image_b64"]
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
