"""Prosody helpers that the Kokoro worker uses (pure Python)."""

from demo_videos.tts import prosody as P


def test_split_long_prefers_phrase_punct():
    ps = "aaaa bbbb, cccc dddd eeee"
    assert P.split_long(ps, 14) == ["aaaa bbbb,", "cccc dddd eeee"]
    assert all(len(p) <= 8 for p in P.split_long("aa bb cc dd ee ff gg", 8))
    assert P.split_long("short", 510) == ["short"]


def pieces(*ps):
    return P.make_pieces(list(ps), 510)


def test_plan_chunks_passage_and_leads():
    chunks = P.plan_chunks(pieces("one two.", "three four five six."), max_phonemes=510,
                           passage=True, lead_in="okay.", lead_words=3)
    assert len(chunks) == 1
    assert chunks[0].lead == "okay."
    assert chunks[0].phonemes() == "okay. one two. three four five six."


def test_plan_chunks_without_passage_uses_previous_words():
    chunks = P.plan_chunks(pieces("one two three four.", "five six."), passage=False,
                           lead_in="okay.", lead_words=3)
    assert [c.lead for c in chunks] == ["okay.", "two three four."]
    chunks = P.plan_chunks(pieces("one two three four.", "five six."), passage=False,
                           lead_in="okay.", lead_words=0)
    assert [c.lead for c in chunks] == ["okay.", "okay."]
    chunks = P.plan_chunks(pieces("a.", "b."), passage=False)
    assert [c.lead for c in chunks] == ["", ""]


def test_plan_chunks_respects_limit():
    sents = ["x" * 200 + ".", "y" * 200 + ".", "z" * 200 + "."]
    chunks = P.plan_chunks(P.make_pieces(sents, 510), max_phonemes=510, passage=True,
                           lead_in="okay.", lead_words=3)
    assert all(len(c.phonemes()) <= 510 for c in chunks)
    assert [[p.sentence for p in c.pieces] for c in chunks] == [[0, 1], [2]]


def test_long_sentence_pieces_have_no_lead_mid_sentence():
    long = " ".join(["word"] * 150) + "."
    ps = P.make_pieces([long], 100 - len("okay.") - 1)  # room for the lead
    assert len(ps) > 1 and ps[0].first and ps[-1].last
    chunks = P.plan_chunks(ps, max_phonemes=100, passage=True, lead_in="okay.", lead_words=3)
    assert chunks[0].lead == "okay." and all(c.lead == "" for c in chunks[1:])
    assert all(len(c.phonemes()) <= 100 for c in chunks)


def test_part_spans():
    assert P.part_spans(["ab", "cde", "f"]) == [(0, 2), (3, 6), (7, 8)]


def test_adjust_durations():
    ps = "ab cd, ef."
    durs = [1] + [4] * len(ps) + [1]
    out = P.adjust_durations(durs, ps, comma_frames=5, stretch=1.5, sentence_ends=[len(ps) - 1],
                             sentence_frames=3)
    tok = {i: i + 1 for i in range(len(ps))}
    assert out[tok[3]] == 6 and out[tok[4]] == 6  # "cd" stretched
    assert out[tok[0]] == 4 and out[tok[7]] == 4  # other words untouched
    assert out[tok[5]] == 4 + 5  # the comma
    assert out[-1] == 1 + 3  # pause after the last sentence goes on the final pad token
    assert P.adjust_durations(durs, ps) == durs


def test_ms_to_frames():
    assert P.ms_to_frames(120) == 5  # 40 frames/s
    assert P.ms_to_frames(0) == 0


def test_damp_onset():
    f0 = [0.0, 100.0, 200.0, 300.0, 100.0, 100.0, 100.0, 300.0]
    out = P.damp_onset(f0, 0, len(f0), 0.5, window=4)
    med = P.median([v for v in f0 if v > 10])  # 100
    assert out[0] == 0.0  # unvoiced untouched
    assert out[2] == med + (200 - med) * 0.5
    assert out[3] < 300 and out[7] == 300  # outside the window: untouched
    assert all(o <= v for o, v in zip(out, f0))


def test_quietest_and_speech_bounds():
    energy = [0.5, 0.4, 0.01, 0.001, 0.02, 0.6]
    assert P.quietest(energy, 0, 6, smooth=1) == 3
    assert P.quietest(energy, 4, 6, smooth=1) == 4
    start, end = P.speech_bounds([0.0001, 0.2, 0.3, 0.0001], 0.005)
    assert (start, end) == (0.005, 0.015)


def test_quietest_prefers_the_pause_to_a_later_closure():
    # "Okay. | The captain": the pause after "Okay." (-45.5 dB) comes before "the", and the
    # closure of the k after it is a little quieter (-47.3 dB). Cutting at the closure sent
    # "the" off with the lead; the earliest valley within CUT_TOL_DB keeps it.
    db = [-31, -40, -45.5, -40, -20, -17, -19, -40, -47.3, -40, -15]
    energy = [10 ** (d / 20) for d in db]
    assert P.quietest(energy, 0, len(db), smooth=1) == 8
    assert P.quietest(energy, 0, len(db), smooth=1, tol_db=P.CUT_TOL_DB) == 2
    # a valley that is not close to the quietest point does not win
    db[2] = -30
    energy = [10 ** (d / 20) for d in db]
    assert P.quietest(energy, 0, len(db), smooth=1, tol_db=P.CUT_TOL_DB) == 8


def test_pause_ends_are_sentence_ends_not_the_lead():
    chunk = P.Chunk("okay.", [P.Piece(0, "ðə tˈim.", True, True), P.Piece(1, "ɡˈO.", True, True)])
    ps = chunk.phonemes()
    assert [ps[i] for i in chunk.pause_ends()] == [".", "."]
    assert len("okay.") - 1 not in chunk.pause_ends()
    # a split sentence's first piece gets none
    chunk = P.Chunk("tˈu θɹˈi,", [P.Piece(0, "fˈɔɹ fˈIv", True, False)])
    assert chunk.pause_ends() == []


def test_option_tags():
    assert P.option_tag("passage", {"enabled": True, "max_phonemes": 510}) == "passage(510)"
    assert P.option_tag("lead_in", {"phrase": "Okay."}) == "lead_in(Okay.)"
    assert P.option_tag("onset_pitch", {"value": 0.35, "window_s": 0.72}) == "onset_pitch(0.35,0.72)"
    assert P.option_tag("comma_ms", {"value": 120}) == "comma_ms(120)"
