import numpy as np

from lbc.streaming import Streamer, Word

SR = 16000


def speech(sec):
    return np.full(int(sec * SR), 0.1, np.float32)


def silence(sec):
    return np.zeros(int(sec * SR), np.float32)


def feed(s, audio):
    events = []
    for i in range(0, len(audio), SR // 10):
        events += s.push(audio[i:i + SR // 10])
    return events


def words(texts):
    return [Word(" " + t, i * 0.3, i * 0.3 + 0.25) for i, t in enumerate(texts)]


def make_streamer(hyps, detect, pair=("en", "ko"), fixed=None):
    calls = []

    def transcribe(audio, language, prompt):
        calls.append(language)
        return words(hyps[min(len(calls), len(hyps)) - 1]) if hyps else []

    s = Streamer(transcribe, lambda a: detect, pair, fixed=fixed)
    s.calls = calls
    return s


def test_local_agreement_commits_common_prefix_then_final_on_silence():
    hyps = [["Hello", "word"], ["Hello", "world", "how"], ["Hello", "world", "how", "are", "you"]]
    s = make_streamer(hyps, {"en": 0.9, "ko": 0.1})
    ev = feed(s, speech(3.0)) + feed(s, silence(1.0))
    assert [e.final for e in ev].count(True) == 1 and ev[-1].final
    assert ev[-1].text == "Hello world how are you" and ev[-1].language == "en"
    assert all(e.utt_id == 0 for e in ev)
    more = feed(s, speech(1.0)) + feed(s, silence(1.0))
    assert more[-1].utt_id == 1 and more[-1].final


def test_silence_only_never_calls_transcribe():
    s = make_streamer([["x"]], {"en": 1.0})
    assert feed(s, silence(5.0)) == [] and s.calls == []


def test_third_language_maps_to_pair():
    s = make_streamer([["안녕"]], {"ja": 0.7, "ko": 0.2, "en": 0.1})
    assert feed(s, speech(2.0))[-1].language == "ko"


def test_fixed_language_skips_detection():
    s = Streamer(lambda a, l, p: words(["hi"]), lambda a: 1 / 0, ("en", "ko"), fixed="ko")
    assert feed(s, speech(1.0))[-1].language == "ko"


def test_buffer_trim_keeps_committed_text():
    holder = {}

    def transcribe(audio, language, prompt):
        # word k spans k*0.5 .. k*0.5+0.4 s of the whole utterance; return those inside the buffer
        off, end = holder["s"].trimmed, holder["s"].trimmed + len(audio) / SR - 0.5
        return [Word(f" w{k}", k * 0.5 - off, k * 0.5 + 0.4 - off)
                for k in range(int(end / 0.5) + 1) if off <= k * 0.5 <= end]

    s = holder["s"] = Streamer(transcribe, lambda a: {"en": 1.0}, ("en", "ko"))
    ev = feed(s, speech(20.0))
    assert s.trimmed > 0
    ev += feed(s, silence(1.0))
    final = ev[-1].text.split()
    assert final[0] == "w0" and len(set(final)) == len(final) and final == sorted(final, key=lambda w: int(w[1:]))


def test_backlog_skips_stale_steps():
    s = make_streamer([["a"]], {"en": 1.0})
    for i in range(30):  # 3 s arriving at once: only the last push may recognize
        s.push(speech(0.1), recognize=(i == 29))
    assert len(s.calls) == 1
