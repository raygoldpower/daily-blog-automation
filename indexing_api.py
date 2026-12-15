"""Google Indexing API 로 새 글 주소를 알린다(블로그 1·2 공용).

2026-12-15 점검: 블로그 1번은 발행 직후 Indexing API 를 부르는데 블로그 2번은
한 번도 부르지 않았다. 두 블로그가 같은 서비스 계정(GOOGLE_SERVICE_ACCOUNT_JSON)을
쓰므로 호출 코드를 이 모듈 하나로 모아 함께 쓴다.

서비스 계정 키 환경변수가 없으면 아무 것도 하지 않고 조용히 돌아간다.
응답 코드는 그대로 로그에 남겨 색인 요청이 실제로 접수됐는지 확인한다.
"""

import base64
import json
import os
import time

import requests


def request_google_indexing(post_url, tag=""):
    """발행한 글 주소를 Indexing API 에 URL_UPDATED 로 알린다."""
    service_account_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not service_account_json:
        print("[Indexing] GOOGLE_SERVICE_ACCOUNT_JSON not set - skipping")
        return None
    if not post_url:
        return None
    try:
        sa_info = json.loads(service_account_json)
        now = int(time.time())
        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "RS256", "typ": "JWT"}).encode()
        ).rstrip(b"=").decode()
        payload_data = {
            "iss": sa_info["client_email"],
            "scope": "https://www.googleapis.com/auth/indexing",
            "aud": "https://oauth2.googleapis.com/token",
            "exp": now + 3600,
            "iat": now,
        }
        payload_b64 = base64.urlsafe_b64encode(
            json.dumps(payload_data).encode()
        ).rstrip(b"=").decode()
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding

        private_key = serialization.load_pem_private_key(
            sa_info["private_key"].encode(), password=None
        )
        sign_input = (header + "." + payload_b64).encode()
        signature = private_key.sign(sign_input, padding.PKCS1v15(), hashes.SHA256())
        jwt_token = (header + "." + payload_b64 + "."
                     + base64.urlsafe_b64encode(signature).rstrip(b"=").decode())
        token_response = requests.post(
            "https://oauth2.googleapis.com/token",
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                  "assertion": jwt_token},
            timeout=10,
        )
        if token_response.status_code != 200:
            print("[Indexing] Token request failed: " + token_response.text[:200])
            return None
        access_token = token_response.json().get("access_token", "")
        index_response = requests.post(
            "https://indexing.googleapis.com/v3/urlNotifications:publish",
            headers={"Authorization": "Bearer " + access_token,
                     "Content-Type": "application/json"},
            json={"url": post_url, "type": "URL_UPDATED"},
            timeout=10,
        )
        if index_response.status_code == 200:
            print("[Indexing] Request sent successfully! ✅ " + post_url + (" " + tag if tag else ""))
        else:
            print("[Indexing] Request failed (" + str(index_response.status_code) + "): "
                  + index_response.text[:200])
        return index_response.status_code
    except Exception as e:
        print("[Indexing error] " + str(e))
        return None
