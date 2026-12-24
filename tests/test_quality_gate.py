import quality_gate, refresh_queue
def test_no_image_plain_url_dup():
    p = quality_gate.check_final_html("<p>https://x.com</p>", "제목", ["제목"])
    assert len(p) == 3
def test_ok():
    assert quality_gate.check_final_html('<img src="a"><a href="https://x.com">x</a>', "새제목", ["옛제목"]) == []
def test_queue_skips_pass():
    q = refresh_queue.build({"a": {"verdict": "PASS"}, "b": {"verdict": "NEUTRAL"}})
    assert [x["url"] for x in q] == ["b"]
