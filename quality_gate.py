"""발행 전 품질 게이트: 이미지·클릭 링크·제목 중복·평문 URL 검사."""
import re

PLAIN_URL = re.compile(r'(?<!href=")(?<!href=\')https?://[^\s<"]+')

def check_final_html(html, title="", existing_titles=None):
    problems = []
    if "<img" not in (html or ""):
        problems.append("이미지가 없습니다")
    # href 밖 평문 URL (클릭 불가 링크)
    stripped = re.sub(r'href="[^"]*"', '', html or "")
    stripped = re.sub(r'<img[^>]*>', '', stripped)
    if PLAIN_URL.search(stripped):
        problems.append("클릭할 수 없는 평문 URL이 있습니다")
    norm = re.sub(r"\s+", "", title or "")
    for t in existing_titles or []:
        if norm and norm == re.sub(r"\s+", "", t or ""):
            problems.append("제목이 기존 글과 중복됩니다: " + title)
            break
    return problems
