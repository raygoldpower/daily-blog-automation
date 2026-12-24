"""성과 하락·미색인 글 갱신 큐: 색인 상태 파일에서 오래된 미색인 글부터 정렬."""
import json, os
from datetime import datetime, timezone

STATUS = os.environ.get("INDEX_STATUS", "assets/index_status.json")
OUT = os.environ.get("REFRESH_QUEUE", "assets/refresh_queue.json")

def build(status):
    items = []
    for url, info in (status or {}).items():
        if info.get("verdict") == "PASS":
            continue
        items.append({"url": url, "verdict": info.get("verdict",""),
                      "coverage": info.get("coverage",""),
                      "last_checked": info.get("last_checked",""),
                      "attempts": info.get("attempts",0),
                      "action": "제목·도입부 갱신 후 색인 재요청"})
    items.sort(key=lambda x: (x["attempts"], x["last_checked"]))
    return items

def main():
    try:
        status = json.load(open(STATUS, encoding="utf-8"))
    except Exception:
        status = {}
    queue = build(status)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    json.dump({"generated_at": datetime.now(timezone.utc).isoformat(),
               "count": len(queue), "queue": queue},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[RefreshQueue] 갱신 후보 {len(queue)}개 -> {OUT}")

if __name__ == "__main__":
    main()
