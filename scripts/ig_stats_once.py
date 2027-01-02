"""Read-only: pull recent @umsportskorea IG media + insights via Graph API (one-off, 2027-01-02).

Only reads. Prints JSON between markers; never prints tokens.
"""

import json
import os
import time

import requests

IG = os.environ["IG_UMSPORTS_USER_ID"]
TOKEN = os.environ["IG_UMSPORTS_ACCESS_TOKEN"]
BASE = "https://graph.facebook.com/v23.0"


def get(path, params):
    p = dict(params)
    p["access_token"] = TOKEN
    try:
        r = requests.get(BASE + path, params=p, timeout=60)
    except Exception as exc:  # noqa: BLE001
        return 0, {"exception": type(exc).__name__}
    try:
        body = r.json()
    except ValueError:
        body = {"raw": (r.text or "")[:200]}
    return r.status_code, body


out = {}
status, acct = get("/" + IG, {"fields": "id,username,followers_count,media_count"})
out["account"] = {"http": status, "body": acct if status < 400 else json.dumps(acct, ensure_ascii=False)[:400]}

METRIC_SETS = [
    "views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time,ig_reels_video_view_total_time",
    "plays,reach,likes,comments,shares,saved",
    "reach,saved,shares",
    "impressions,reach,saved",
]


def insights(mid):
    errs = []
    for ms in METRIC_SETS:
        s, b = get("/%s/insights" % mid, {"metric": ms})
        if s < 400 and isinstance(b, dict) and "data" in b:
            return {"metric": ms, "http": s, "data": b.get("data")}, errs
        errs.append({"metric": ms, "http": s, "err": json.dumps(b, ensure_ascii=False)[:300]})
    return None, errs


status, media = get(
    "/" + IG + "/media",
    {
        "fields": "id,caption,media_type,media_product_type,permalink,shortcode,timestamp,like_count,comments_count,thumbnail_url",
        "limit": "30",
    },
)
out["media_http"] = status
items = media.get("data", []) if isinstance(media, dict) else []
out["media_count_returned"] = len(items)
out["media"] = []
for m in items:
    rec = dict(m)
    ins, errs = insights(m["id"])
    rec["insights"] = ins
    rec["insights_errors"] = errs
    out["media"].append(rec)
    time.sleep(0.4)

print("=== IG_STATS_JSON_BEGIN ===")
print(json.dumps(out, ensure_ascii=False))
print("=== IG_STATS_JSON_END ===")
