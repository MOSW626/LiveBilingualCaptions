from lbc.captions import CaptionState, Segment, segment
from lbc.languages import BY_CODE


def test_split_and_stability():
    a = segment("Hello there. How are", False, 80)
    assert [(s.text, s.complete) for s in a] == [("Hello there.", True), ("How are", False)]
    b = segment("Hello there. How are you?", True, 80)
    assert b[0] == a[0] and b[1] == Segment("How are you?", True)


def test_cap_cuts_without_spaces():
    segs = segment("가" * 90, False, 40)
    assert [len(s.text) for s in segs] == [40, 40, 10] and segs[0].complete and not segs[-1].complete


def test_cap_prefers_word_boundary():
    segs = segment("aaaa bbbb cccc", False, 12)
    assert [s.text for s in segs] == ["aaaa bbbb", "cccc"]


def test_rows_keep_order_and_trim():
    st = CaptionState(max_rows=3)
    ko = BY_CODE["ko"]
    st.apply(1, "첫 문장입니다. 둘째", False, ko)
    st.apply(1, "첫 문장입니다. 둘째 문장입니다.", True, ko)
    st.apply(2, "셋째. 넷째.", True, ko)
    assert [r.original for r in st.rows] == ["둘째 문장입니다.", "셋째.", "넷째."]
    assert [r.id for r in st.rows] == [(1, 1), (2, 0), (2, 1)]
    assert st.set_translation((1, 0), "x") is False
    assert st.set_translation((2, 0), "third") is True and st.rows[1].translation == "third"
    assert st.set_translation((2, 0), "late", source="older text") is False
    assert st.rows[1].translation == "third" and st.rows[1].translation_of == "셋째."


def test_apply_returns_only_changed_rows():
    st = CaptionState()
    en = BY_CODE["en"]
    st.apply(0, "One. Two", False, en)
    changed = st.apply(0, "One. Two three", False, en)
    assert [r.id for r in changed] == [(0, 1)]


def test_evicted_rows_reported_once_and_never_come_back():
    gone = []
    st = CaptionState(max_rows=2, on_evict=gone.append)
    en = BY_CODE["en"]
    st.apply(0, "One. Two. Three", False, en)
    st.apply(0, "One. Two. Three. Four.", True, en)  # re-segments the whole utterance
    assert [r.original for r in gone] == ["One.", "Two."]
    assert [r.original for r in st.rows] == ["Three.", "Four."]
    st.clear()
    assert [r.original for r in gone] == ["One.", "Two.", "Three.", "Four."]


def test_log_writes_lines_and_survives_bad_directory(tmp_path):
    from datetime import datetime

    from lbc.captions import CaptionLog, Row

    log = CaptionLog(tmp_path / "logs", now=lambda: datetime(2026, 12, 24, 9, 5, 7))
    log.append(Row((0, 0), "Hello.", True, "안녕하세요.", at=datetime(2026, 12, 24, 9, 5, 1)))
    log.append(Row((0, 1), "Bye.", True, at=datetime(2026, 12, 24, 9, 5, 3)))
    text = (tmp_path / "logs" / "2026-12-24 09-05-07.txt").read_text(encoding="utf-8")
    assert text == "[09:05:01] Hello.\n           안녕하세요.\n[09:05:03] Bye.\n"
    blocker = tmp_path / "file"
    blocker.write_text("x")
    CaptionLog(blocker / "sub").append(Row((0, 0), "x", True))  # must not raise
