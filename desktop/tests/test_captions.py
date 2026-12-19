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


def test_apply_returns_only_changed_rows():
    st = CaptionState()
    en = BY_CODE["en"]
    st.apply(0, "One. Two", False, en)
    changed = st.apply(0, "One. Two three", False, en)
    assert [r.id for r in changed] == [(0, 1)]
