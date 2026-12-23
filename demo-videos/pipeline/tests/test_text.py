"""Sentence splitter and the pronunciation table."""

import pytest

from demo_videos.shared import Pronunciation, load_pronunciations
from demo_videos.text import PronunciationTable, normalize, split_sentences

from .conftest import REPO


@pytest.mark.parametrize("text, expected", [
    ("", []),
    ("One sentence", ["One sentence"]),
    ("First one. Second one.", ["First one.", "Second one."]),
    ("Is it? Yes! Then go.", ["Is it?", "Yes!", "Then go."]),
    ("Dr. Patel opens CITE. It loads.", ["Dr. Patel opens CITE.", "It loads."]),
    ("Use a tool, e.g. Caster. Then plan.", ["Use a tool, e.g. Caster.", "Then plan."]),
    ("Caster vs. Alloy is a choice.", ["Caster vs. Alloy is a choice."]),
    ("It runs approx. three minutes.", ["It runs approx. three minutes."]),
    ("Speed is 1.25 here. Next.", ["Speed is 1.25 here.", "Next."]),
    ("See cmu-sei.github.io for docs. Done.", ["See cmu-sei.github.io for docs.", "Done."]),
    ("Ask J. Smith first. Then U.S. Steel staff.", ["Ask J. Smith first.", "Then U.S. Steel staff."]),
    ("Files, logs, etc. Then the next step.", ["Files, logs, etc.", "Then the next step."]),
    ('He said "stop." Then it stopped.', ['He said "stop."', "Then it stopped."]),
    ("Wait... Then continue.", ["Wait...", "Then continue."]),
    ("No. 5 is the host. The next line.", ["No. 5 is the host.", "The next line."]),
    ("Line one.\n  Line   two.", ["Line one.", "Line two."]),
    ("The mill (BF-HMI-01.) Stops.", ["The mill (BF-HMI-01.)", "Stops."]),
])
def test_split_sentences(text, expected):
    assert split_sentences(text) == expected


def test_split_keeps_every_word():
    text = ("The page is a shift log for the fictional Brightwater Steel Works. It lists the\n"
            "morning's entries, newest at the bottom.")
    assert " ".join(split_sentences(text)) == normalize(text)


def table(**kw):
    return PronunciationTable(Pronunciation(k.replace("_", "-"), v) for k, v in kw.items())


def test_longest_match_first():
    t = table(HMI="H M I", HSM_HMI_02="H S M H M I zero two")
    assert t.apply("HSM-HMI-02 and HMI") == "H S M H M I zero two and H M I"


def test_word_boundaries_and_case():
    t = table(OT="O T", CITE="sight")
    assert t.apply("OT, NOT, OTs, ot, (OT).") == "O T, NOT, OTs, ot, (O T)."
    assert t.apply("CITE's scores") == "sight's scores"
    assert t.apply("CITEX") == "CITEX"


def test_single_pass():
    t = table(A="B C", B="nope")
    assert t.apply("A B") == "B C nope"


def test_inline_phonemes_left_alone():
    t = table(Kubernetes="[Kubernetes](/kˌubəɹnˈɛtiz/)", CITE="sight")
    assert t.apply("Kubernetes and CITE") == "[Kubernetes](/kˌubəɹnˈɛtiz/) and sight"
    # already-marked-up text is not rewritten again
    assert t.apply("[CITE](/sˈIt/) and CITE") == "[CITE](/sˈIt/) and sight"


def test_real_table():
    entries, issues = load_pronunciations(REPO / "videos/_shared/pronunciations.yaml")
    assert issues == []
    t = PronunciationTable(entries)
    assert t.apply("The MSEL feeds CITE and GHOSTS.") == "The measle feeds sight and ghosts."
    assert t.apply("MSELs on BF-HMI-01") == "measles on B F H M I zero one"
    assert t.apply("the Monongahela") == "the [Monongahela](/mənˌɑŋɡəhˈilə/)"
    assert t.apply("Terraform in Caster") == "Terra form in Caster"
    # SOC is said "sock" (the humans' call), possessive included; SOCs isn't in the table
    assert t.apply("but not to the SOC.") == "but not to the sock."
    assert t.apply("the SOC's analysts") == "the sock's analysts"
    assert t.apply("SOC, Plant OT and Incident Command") == "sock, Plant O T and Incident Command"


def test_narration_uses_only_table_forms_of_soc():
    """No narration spells SOC out or uses a form the table doesn't match ("SOCs", "S.O.C.")."""
    import re

    import yaml

    for vy in (REPO / "videos").glob("*/video.yaml"):
        v = yaml.safe_load(vy.read_text())
        for sc in v["scenes"]:
            for b in sc["beats"]:
                text = b.get("text") or ""
                assert not re.search(r"\bS\.?\s+O\.?\s+C\b|\bS\.O\.C\b|\bSOCs\b", text), (vy, sc["id"], b["id"], text)


def test_digest_stable_and_sensitive():
    a = table(CITE="sight", MSEL="measle")
    b = PronunciationTable([Pronunciation("MSEL", "measle"), Pronunciation("CITE", "sight")])
    assert a.digest() == b.digest()
    assert a.digest() != table(CITE="site", MSEL="measle").digest()
    assert len(a.digest()) == 64
