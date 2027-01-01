"""3단 무릎보호대(115) 편1 쇼츠 — 인스타 릴스·페북 릴스·스레드 3채널 일회용 게시 (2027-01-02).

make_short.py 의 검증된 게시 함수(IG resumable / FB video_reels / Threads)를 그대로 재사용한다.
캡션은 브리프에 승인된 문장을 한 글자도 바꾸지 않는다.
한 채널이 실패해도 나머지 채널은 끝까지 진행하고, 각 결과를 JSON 으로 남긴다.

    python3 scripts/oneoff_knee115_3ch.py --video downloads/umsports_knee_115_ep01_uploadfit.mp4
    python3 scripts/oneoff_knee115_3ch.py --video ... --only instagram --ig-method auto --ig-attempts 4
"""

import argparse
import hashlib
import json
import os
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import make_short as ms  # noqa: E402

# 승인 캡션 (브리프 원문 그대로 — 수정 금지)
CAPTION = (
    "운동할 때 무릎이 먼저 불안하신가요?\n"
    "유엠스포츠 3단 무릎보호대(115) 실사용 포인트!\n"
    "\n"
    "프로필 링크에서 자세히 볼 수 있어요.\n"
    "#유엠스포츠 #무릎보호대 #풋살 #러닝 #헬스 #운동용품"
)
EXPECTED_IG_USERNAME = "umsportskorea"
EXPECTED_THREADS_USERNAME = "umsportskorea"
EXPECTED_FB_PAGE_NAME = "UM Sports"


def _get(url, params, timeout=60):
    response = requests.get(url, params=params, timeout=timeout)
    try:
        body = response.json()
    except ValueError:
        body = {"raw": (response.text or "")[:300]}
    return response.status_code, body


def _json(data):
    return json.dumps(data, ensure_ascii=False)


def _ig_readback(media_id, token, caption, out):
    status, detail = _get(
        ms.GRAPH_BASE + "/%s" % media_id,
        {"fields": "id,media_type,media_product_type,permalink,caption,username,timestamp,shortcode",
         "access_token": token})
    out["readback_http"] = status
    if status < 400:
        out["readback"] = detail
        out["permalink"] = detail.get("permalink")
        out["caption_exact"] = detail.get("caption") == caption
    else:
        out["readback_error"] = _json(detail)[:400]
    return out


def _ig_create_container_via_url(user_id, token, video_url, caption):
    payload = ms._post_graph(
        ms.GRAPH_BASE + "/%s/media" % user_id,
        {"media_type": "REELS", "video_url": video_url, "caption": caption,
         "share_to_feed": "true", "thumb_offset": str(ms.IG_THUMB_OFFSET_MS),
         "access_token": token})
    container_id = payload.get("id")
    if not container_id:
        raise RuntimeError("컨테이너 id를 받지 못했습니다: " + _json(payload)[:200])
    return str(container_id)


def publish_instagram(video, caption, method="resumable", attempts=3, first_wait=5,
                      max_wait=15, video_url="", poll_attempts=40, poll_seconds=6):
    user_id = (os.environ.get("IG_UMSPORTS_USER_ID") or "").strip()
    token = (os.environ.get("IG_UMSPORTS_ACCESS_TOKEN") or "").strip()
    out = {"channel": "instagram_reels", "account_id": user_id, "method": method}
    if not (user_id and token):
        out["error"] = "IG_UMSPORTS_USER_ID / IG_UMSPORTS_ACCESS_TOKEN 없음"
        return out
    status, me = _get(ms.GRAPH_BASE + "/%s" % user_id,
                      {"fields": "id,username", "access_token": token})
    out["account_http"] = status
    if status >= 400:
        out["error"] = "account check HTTP %s %s" % (status, _json(me)[:300])
        return out
    out["account_username"] = me.get("username")
    if str(me.get("username") or "").lower() != EXPECTED_IG_USERNAME:
        out["error"] = "account mismatch: expected %s, got %s" % (
            EXPECTED_IG_USERNAME, me.get("username"))
        return out

    errors = []

    def finish(container_id, how):
        try:
            ms.wait_reel_container(container_id, token, attempts=poll_attempts,
                                   seconds=poll_seconds)
            media_id = ms.publish_reel(container_id, user_id, token)
        except Exception as exc:  # noqa: BLE001
            errors.append("%s: %s" % (how, str(exc)[:400]))
            print("[Reels] %s 게시 실패: %s" % (how, str(exc)[:400]))
            return False
        out["media_id"] = media_id
        out["published_via"] = how
        print("[Reels] media id=" + media_id)
        _ig_readback(media_id, token, caption, out)
        return True

    if method in ("resumable", "auto"):
        ms.IG_RETRY_ATTEMPTS = max(1, int(attempts))
        ms.IG_RETRY_FIRST_WAIT = int(first_wait)
        ms.IG_RETRY_MAX_WAIT = int(max_wait)
        try:
            media_id = ms.upload_reel(video, caption, ig_user_id=user_id, token=token)
            out["media_id"] = media_id
            out["published_via"] = "resumable"
            _ig_readback(media_id, token, caption, out)
            return out
        except Exception as exc:  # noqa: BLE001
            errors.append("resumable: %s" % str(exc)[:400])
            print("[Reels] resumable 경로 실패: " + str(exc)[:400])

    if method in ("video-url", "auto"):
        if not video_url:
            errors.append("video-url: 공개 영상 URL 없음")
        else:
            print("[Reels] video_url 방식으로 시도: " + video_url)
            try:
                container_id = _ig_create_container_via_url(user_id, token, video_url, caption)
                print("[Reels] (video_url) 컨테이너 " + container_id)
                out["video_url_container_id"] = container_id
                if finish(container_id, "video-url"):
                    return out
            except Exception as exc:  # noqa: BLE001
                errors.append("video-url: %s" % str(exc)[:400])
                print("[Reels] video_url 컨테이너 실패: " + str(exc)[:400])

    out["error"] = " | ".join(errors)[:900] if errors else "no method succeeded"
    return out


def publish_facebook(video, caption):
    page_id = (os.environ.get("FB_UMSPORTS_PAGE_ID") or "").strip()
    token = ((os.environ.get("FB_UMSPORTS_ACCESS_TOKEN")
              or os.environ.get("IG_UMSPORTS_ACCESS_TOKEN")) or "").strip()
    out = {"channel": "facebook_reels", "page_id": page_id}
    if not token:
        out["error"] = "FB_UMSPORTS_ACCESS_TOKEN / IG_UMSPORTS_ACCESS_TOKEN 없음"
        return out
    if page_id:
        status, page = _get(ms.GRAPH_BASE + "/%s" % page_id,
                            {"fields": "id,name", "access_token": token})
        out["page_http"] = status
        if status < 400:
            out["page_name"] = page.get("name")
            out["page_name_matches"] = (str(page.get("name") or "").strip().lower()
                                        == EXPECTED_FB_PAGE_NAME.lower())
    try:
        video_id = ms.upload_facebook_reel(video, caption, page_id=page_id or None, token=token)
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:500]
        return out
    out["video_id"] = video_id
    out["permalink"] = "https://www.facebook.com/reel/" + video_id
    read_token = ""
    if page_id:
        try:
            read_token = ms.facebook_page_access_token(page_id, token) or ""
        except Exception:  # noqa: BLE001
            read_token = ""
    read_token = read_token or token
    last = None
    for fields in ("id,description,permalink_url,created_time",
                   "id,description,permalink_url",
                   "id,description"):
        status, detail = _get(ms.GRAPH_BASE + "/%s" % video_id,
                              {"fields": fields, "access_token": read_token})
        last = (status, detail)
        if status < 400:
            break
    status, detail = last
    out["readback_http"] = status
    if status < 400:
        out["readback"] = detail
        if detail.get("permalink_url"):
            out["permalink"] = "https://www.facebook.com" + detail["permalink_url"] \
                if detail["permalink_url"].startswith("/") else detail["permalink_url"]
        out["caption_exact"] = detail.get("description") == caption
    else:
        out["readback_error"] = _json(detail)[:400]
    return out


def publish_threads(video, caption):
    token = (os.environ.get("THREADS_ACCESS_TOKEN") or "").strip()
    user_id = (os.environ.get("THREADS_USER_ID") or "").strip() or "me"
    out = {"channel": "threads", "user_id": user_id}
    if not token:
        out["error"] = "THREADS_ACCESS_TOKEN 없음"
        return out
    status, me = _get(ms.THREADS_GRAPH_BASE + "/me",
                      {"fields": "id,username", "access_token": token})
    out["account_http"] = status
    if status >= 400:
        out["error"] = "account check HTTP %s %s" % (status, _json(me)[:300])
        return out
    out["account_username"] = me.get("username")
    if str(me.get("username") or "").lower() != EXPECTED_THREADS_USERNAME:
        out["error"] = "account mismatch: expected %s, got %s" % (
            EXPECTED_THREADS_USERNAME, me.get("username"))
        return out
    try:
        thread_id = ms.upload_threads_video(video, caption, user_id=user_id, token=token)
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:500]
        return out
    out["thread_id"] = thread_id
    status, detail = _get(ms.THREADS_GRAPH_BASE + "/%s" % thread_id,
                          {"fields": "id,permalink,text,media_type,username,timestamp",
                           "access_token": token})
    out["readback_http"] = status
    if status < 400:
        out["readback"] = detail
        out["permalink"] = detail.get("permalink")
        out["caption_exact"] = detail.get("text") == caption
    else:
        out["readback_error"] = _json(detail)[:400]
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--only", default="instagram,facebook,threads")
    parser.add_argument("--ig-method", default="resumable",
                        choices=["resumable", "video-url", "auto"])
    parser.add_argument("--ig-attempts", type=int, default=3)
    parser.add_argument("--ig-first-wait", type=int, default=5)
    parser.add_argument("--ig-max-wait", type=int, default=15)
    parser.add_argument("--ig-poll-attempts", type=int, default=40)
    parser.add_argument("--ig-poll-seconds", type=int, default=6)
    parser.add_argument("--video-url", default="")
    args = parser.parse_args()
    video = args.video
    only = [x.strip() for x in args.only.split(",") if x.strip()]

    print("[Check] caption chars=%d sha256=%s" % (
        len(CAPTION), hashlib.sha256(CAPTION.encode("utf-8")).hexdigest()))
    print("[Check] caption=" + _json(CAPTION))
    print("[Check] only=" + ",".join(only) + " ig_method=" + args.ig_method
          + " ig_attempts=%d" % args.ig_attempts)
    if not os.path.exists(video):
        print("[Check] 영상 파일이 없습니다: " + video)
        return 2
    with open(video, "rb") as handle:
        data = handle.read()
    print("[Check] video %s bytes=%d md5=%s" % (
        video, len(data), hashlib.md5(data).hexdigest()))

    results = {}
    if "instagram" in only:
        print("[Upload] === Instagram Reels ===")
        results["instagram_reels"] = publish_instagram(
            video, CAPTION, method=args.ig_method, attempts=args.ig_attempts,
            first_wait=args.ig_first_wait, max_wait=args.ig_max_wait,
            video_url=args.video_url, poll_attempts=args.ig_poll_attempts,
            poll_seconds=args.ig_poll_seconds)
        print("[Upload] instagram " + _json(results["instagram_reels"]))
    if "facebook" in only:
        print("[Upload] === Facebook Reels ===")
        results["facebook_reels"] = publish_facebook(video, CAPTION)
        print("[Upload] facebook " + _json(results["facebook_reels"]))
    if "threads" in only:
        print("[Upload] === Threads ===")
        results["threads"] = publish_threads(video, CAPTION)
        print("[Upload] threads " + _json(results["threads"]))

    print("[Result] " + _json(results))
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        lines = ["## knee115 3채널 게시 결과 (only=%s)" % ",".join(only), ""]
        for name, value in results.items():
            if value.get("error"):
                lines.append("- %s: 실패 — %s" % (name, value["error"]))
            else:
                lines.append("- %s: %s" % (name, value.get("permalink") or value.get("media_id")
                                           or value.get("video_id") or value.get("thread_id")))
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    failed = [name for name, value in results.items() if value.get("error")]
    if failed:
        print("[Result] 실패한 채널: " + ", ".join(failed))
        return 1
    print("[Result] 요청 채널 모두 게시 성공")
    return 0


if __name__ == "__main__":
    sys.exit(main())
