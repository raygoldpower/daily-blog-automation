"""이미 발행된 블로그 1번 글의 옛 자사몰 주소를 대표 도메인으로 바꾼다.

2026-12-15 점검에서 12-13·12-14 에 발행한 두 편이 아직
`reviewrotalk001.cafe24.com` 링크를 달고 있었다(코드는 `umsports.kr` 로 고쳤지만
이미 나간 글은 그대로였다). 두 주소는 같은 카페24 몰의 별칭 도메인이라
상품번호는 그대로 두고 호스트만 바꾼다.

기본은 확인만 하고, `--apply` 를 주면 실제로 고친다.
`FIX_STORE_LINKS_APPLY=true` 환경변수도 같은 뜻이다.

    python fix_store_links.py            # 무엇이 바뀔지 출력만
    python fix_store_links.py --apply    # 실제 반영
"""

import json
import os
import re
import sys

import requests

BLOG_ID = "4393162034375416055"
OLD_HOST = "reviewrotalk001.cafe24.com"
NEW_HOST = "umsports.kr"
RECENT_POSTS = 60

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")


def apply_requested(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    env = (os.environ.get("FIX_STORE_LINKS_APPLY") or "").strip().lower()
    return ("--apply" in argv) or env in ("1", "true", "yes", "y")


def get_access_token():
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": GOOGLE_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    if response.status_code != 200:
        raise RuntimeError("토큰 발급 실패: " + response.text[:200])
    return response.json()["access_token"]


def list_recent_posts(access_token, count=RECENT_POSTS):
    posts = []
    page_token = None
    while len(posts) < count:
        params = {
            "maxResults": min(50, count - len(posts)),
            "status": "live",
            "fields": "items(id,title,url,content),nextPageToken",
        }
        if page_token:
            params["pageToken"] = page_token
        response = requests.get(
            "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts",
            headers={"Authorization": "Bearer " + access_token},
            params=params,
            timeout=30,
        )
        if response.status_code != 200:
            raise RuntimeError("글 목록 조회 실패: HTTP " + str(response.status_code)
                               + " " + response.text[:200])
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return posts


def old_links_in(content):
    """본문에서 옛 주소 링크를 모두 찾는다."""
    return re.findall(r"https?://" + re.escape(OLD_HOST) + r"[^\s\"'<)]*", content or "")


def replace_host(content):
    return (content or "").replace(OLD_HOST, NEW_HOST)


def patch_post_content(access_token, post_id, content):
    response = requests.patch(
        "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts/" + str(post_id),
        headers={"Authorization": "Bearer " + access_token,
                 "Content-Type": "application/json"},
        json={"content": content},
        timeout=30,
    )
    return response


def main(argv=None):
    apply_now = apply_requested(argv)
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
        print("[오류] Google OAuth 환경변수(GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN)가 없습니다")
        return 2
    access_token = get_access_token()
    posts = list_recent_posts(access_token)
    print("[조회] 최근 글 " + str(len(posts)) + "편 확인")

    targets = []
    for post in posts:
        links = old_links_in(post.get("content", ""))
        if links:
            targets.append((post, links))

    if not targets:
        print("[결과] 옛 주소(" + OLD_HOST + ")를 쓰는 글이 없습니다")
        return 0

    print("[대상] " + str(len(targets)) + "편")
    changed = 0
    failed = 0
    for post, links in targets:
        print("\n- " + (post.get("title") or "")[:70])
        print("  " + (post.get("url") or ""))
        for link in links:
            print("  옛 링크: " + link)
            print("  새 링크: " + link.replace(OLD_HOST, NEW_HOST))
        new_content = replace_host(post.get("content", ""))
        if not apply_now:
            continue
        response = patch_post_content(access_token, post.get("id"), new_content)
        if response.status_code == 200:
            changed += 1
            print("  [반영] 완료")
        else:
            failed += 1
            print("  [실패] HTTP " + str(response.status_code) + " " + response.text[:160])

    if apply_now:
        print("\n[결과] 반영 " + str(changed) + "편 / 실패 " + str(failed) + "편")
    else:
        print("\n[결과] 확인만 했습니다 (실제로 고치려면 --apply)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
