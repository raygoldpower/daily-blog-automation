"""블로그2(insaplayer) 기존 글 이미지·출처 소급 복구.

GitHub Actions(blog2_automation.yml) 안에서 실행되어, 저장소에 올려 둔
`backfill2_request.json`(글별 원문 기사 이미지·언론사·캡션)을 읽고
Blogger API v3로 이미지가 없는 기존 글의 본문만 PATCH로 보완합니다.
이미 이미지(<img>)가 들어 있는 글은 건드리지 않으므로 여러 번 실행해도 안전합니다.
"""

import html
import json
import os
import re
import time

import requests

BLOG_ID = "8468892944117983817"
API = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID
DEFAULT_REQUEST = "backfill2_request.json"


def get_access_token():
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
            "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
            "refresh_token": os.environ.get("GOOGLE_REFRESH_TOKEN", ""),
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    if response.status_code != 200:
        raise Exception("토큰 발급 실패: " + response.text[:300])
    return response.json()["access_token"]


def api_headers(token):
    return {"Authorization": "Bearer " + token, "Content-Type": "application/json"}


def list_live_posts(token):
    posts = []
    page_token = None
    while True:
        params = {"maxResults": 500, "status": "live", "fields": "items(id,url),nextPageToken"}
        if page_token:
            params["pageToken"] = page_token
        response = requests.get(API + "/posts", headers=api_headers(token), params=params, timeout=30)
        if response.status_code != 200:
            raise Exception("글 목록 실패: " + response.text[:300])
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return posts


def get_post(token, post_id):
    response = requests.get(API + "/posts/" + post_id, headers=api_headers(token),
                            params={"fields": "id,url,title,content"}, timeout=30)
    if response.status_code != 200:
        raise Exception("글 조회 실패: " + response.text[:300])
    return response.json()


def patch_post(token, post_id, content):
    response = requests.patch(API + "/posts/" + post_id, headers=api_headers(token),
                              json={"content": content}, timeout=60)
    if response.status_code != 200:
        raise Exception("글 수정 실패(HTTP " + str(response.status_code) + "): " + response.text[:300])
    return response.json()


def make_figure(item, publisher, article_url, title):
    image_url = item.get("url", "")
    caption = item.get("caption", "")
    credit = item.get("credit", "") or publisher or "원문 기사"
    figure = '<figure style="margin:28px 0;text-align:center;">'
    figure += '<img src="' + html.escape(image_url, quote=True) + '" alt="' + \
        html.escape((caption or title)[:80], quote=True) + '" loading="lazy" ' \
        'style="max-width:100%;height:auto;border-radius:8px;"/>'
    figure += '<figcaption style="font-size:12px;color:#888;line-height:1.7;margin-top:8px;">'
    figure += "사진 출처: " + html.escape(credit)
    if article_url:
        figure += ' (<a href="' + html.escape(article_url, quote=True) + \
            '" target="_blank" rel="noopener nofollow" style="color:#888;">원문 기사 보기</a>)'
    if caption:
        figure += "<br/>" + html.escape(caption)
    figure += "</figcaption></figure>\n"
    return figure


def make_source_block(publisher, article_url):
    block = '<div style="font-size:12px;color:#888;line-height:1.8;margin-top:40px;' \
            'border-top:1px solid #eee;padding-top:14px;">'
    if article_url:
        link_text = (publisher + " 원문 기사") if publisher else "원문 기사"
        block += '<p style="margin:0 0 8px;">참고 기사 출처: <a href="' + html.escape(article_url, quote=True) + \
            '" target="_blank" rel="noopener nofollow" style="color:#888;">' + html.escape(link_text) + "</a></p>"
    block += '<p style="margin:0 0 8px;">이 글은 위 기사가 전하는 내용을 보도·인용해 정보를 전달할 목적으로 ' \
             "작성되었습니다. 인용된 사진과 기사의 저작권은 해당 언론사와 원작자에게 있습니다.</p>"
    block += '<p style="margin:0;">사진 사용에 문제가 있다고 판단되시면 댓글로 알려 주시면 확인 후 즉시 ' \
             "삭제하거나 교체하겠습니다.</p></div>"
    return block


def inject_images(content, items, publisher, article_url, title):
    """기존 본문을 유지한 채 이미지·출처를 끼워 넣습니다."""
    # 예전 형식의 출처 줄은 새 안내 블록으로 교체
    content = re.sub(r'<p[^>]*>\s*참고 기사 출처:.*?</p>\s*', "", content, flags=re.DOTALL)

    figures = [make_figure(item, publisher, article_url, title) for item in items[:2]]
    first_end = content.find("</p>")
    last_start = content.rfind("<p")

    if first_end == -1 or last_start == -1 or last_start <= first_end:
        body = (figures[0] if figures else "") + content
        if len(figures) > 1:
            body += figures[1]
    elif len(figures) == 1:
        body = content[:first_end + 4] + "\n" + figures[0] + content[first_end + 4:]
    else:
        body = content[:first_end + 4] + "\n" + figures[0] + content[first_end + 4:last_start] \
            + "\n" + figures[1] + "\n" + content[last_start:]

    marker = "<!-- source-url: " + article_url.replace("--", "-") + " -->\n" if article_url else ""
    if marker and marker not in body:
        body = marker + body
    return body + "\n" + make_source_block(publisher, article_url)


def run_backfill(request_path=DEFAULT_REQUEST):
    print("=" * 50)
    print("[소급 복구] 기존 글 이미지·출처 보완 시작")
    print("=" * 50)
    if not os.path.exists(request_path):
        print("[소급 복구] 요청 파일 없음 → 건너뜀: " + request_path)
        return

    with open(request_path, encoding="utf-8") as handle:
        request_data = json.load(handle)
    targets = request_data.get("posts", [])
    print("[소급 복구] 대상 " + str(len(targets)) + "건")

    token = get_access_token()
    posts = list_live_posts(token)
    by_url = {}
    for post in posts:
        by_url[post.get("url", "").split("?")[0].rstrip("/")] = post["id"]
    print("[소급 복구] 블로그 글 " + str(len(posts)) + "건 확인")

    done, skipped, failed, missing = 0, 0, [], []
    for index, item in enumerate(targets, 1):
        post_url = item.get("post_url", "").split("?")[0].rstrip("/")
        post_id = by_url.get(post_url)
        if not post_id:
            missing.append(post_url)
            print("[" + str(index) + "/" + str(len(targets)) + "] 글 없음: " + post_url)
            continue
        try:
            post = get_post(token, post_id)
            if "<img" in (post.get("content") or "").lower():
                skipped += 1
                print("[" + str(index) + "/" + str(len(targets)) + "] 이미 이미지 있음 → 건너뜀")
                continue
            new_content = inject_images(
                post.get("content", ""),
                item.get("images", []),
                item.get("publisher", ""),
                item.get("article_url", ""),
                post.get("title", "") or item.get("title", ""),
            )
            patch_post(token, post_id, new_content)
            done += 1
            print("[" + str(index) + "/" + str(len(targets)) + "] 복구 완료: " + (post.get("title") or "")[:40])
            time.sleep(0.3)
        except Exception as exc:
            failed.append((post_url, str(exc)))
            print("[" + str(index) + "/" + str(len(targets)) + "] 실패: " + str(exc)[:200])

    print("=" * 50)
    print("[소급 복구] 완료 " + str(done) + " / 건너뜀 " + str(skipped) +
          " / 실패 " + str(len(failed)) + " / 글 없음 " + str(len(missing)))
    for url, err in failed:
        print("[소급 복구] 실패 상세:", url, err[:150])


if __name__ == "__main__":
    run_backfill()
