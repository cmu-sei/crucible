"""Pronunciations (videos/_shared/pronunciations.yaml): what the table rewrites the written
forms to, and (media) what Kokoro's phonemizer, misaki, makes of the spoken forms.

The misaki test runs misaki's English G2P (as Kokoro's KPipeline sets it up for American
English: no transformer, eSpeak fallback when it is installed) in the Kokoro venv, so it is
skipped where that venv is missing (ci/test.sh). The expected phonemes below were checked with
misaki 0.9.4; stress marks are ignored.
"""

import json
import re
import subprocess

import pytest

from demo_videos.shared import load_pronunciations
from demo_videos.text import PronunciationTable
from demo_videos.tts import kokoro

from .conftest import REPO

#: written -> (spoken form in the table, misaki phonemes of the spoken form, stress stripped)
REVISION_3 = {
    # one word, stress on "em" (vm-pronunciation): "vee em" was two stressed words, vˈi ˈɛm
    "VM": ("[VM](/vˌiˈɛm/)", "viɛm"),
    "VMs": ("[VMs](/vˌiˈɛmz/)", "viɛmz"),
    "VM's": ("[VM's](/vˌiˈɛmz/)", "viɛmz"),
    "HMI": ("H M I", "Aʧ ɛm I"),
    "HMIs": ("H M eyes", "Aʧ ɛm Iz"),
    # TOE-poh MOH-joh: two words, primary stress on TOE and MOH (the respelling
    # "Toe-poe-mo-joe" stressed all four syllables: tˈOpˈOmˈOʤˈO)
    "TopoMojo": ("[TopoMojo](/tˈOpOmˌOʤO/)", "tOpOmOʤO"),
    "TopoMojo's": ("[TopoMojo's](/tˈOpOmˌOʤOz/)", "tOpOmOʤOz"),
    "NPCs": ("N P Cees", "ɛn pi siz"),
    "SOC": ("sock", "sɑk"),
}

G2P_SCRIPT = r"""
import json, sys
from misaki import en
try:
    from misaki import espeak
    fallback = espeak.EspeakFallback(british=False)
except Exception:
    fallback = None
g2p = en.G2P(trf=False, british=False, fallback=fallback, unk="")
print(json.dumps({s: g2p(s)[0] for s in json.loads(sys.argv[1])}))
"""


def table() -> PronunciationTable:
    entries, issues = load_pronunciations(REPO / "videos/_shared/pronunciations.yaml")
    assert issues == []
    return PronunciationTable(entries)


def strip_stress(phonemes: str) -> str:
    return phonemes.replace("ˈ", "").replace("ˌ", "").strip(" .")


@pytest.mark.parametrize("written", sorted(REVISION_3))
def test_revision_3_spoken_forms(written):
    spoken, _ = REVISION_3[written]
    assert table().apply(written) == spoken


def test_rewrites_in_a_sentence():
    t = table()
    assert t.apply("Each VM, two VMs, one HMI and the HMIs in TopoMojo.") == (
        "Each [VM](/vˌiˈɛm/), two [VMs](/vˌiˈɛmz/), one H M I and the H M eyes in [TopoMojo](/tˈOpOmˌOʤO/).")
    assert t.apply("The VM's console and the Player VM list.") == (
        "The [VM's](/vˌiˈɛmz/) console and the Player [VM](/vˌiˈɛm/) list.")
    # longer written forms still win, and possessives keep their 's
    assert t.apply("BF-HMI-01 and TopoMojo's workspaces") == (
        "B F H M I zero one and [TopoMojo's](/tˈOpOmˌOʤOz/) workspaces")


#: the vm-pronunciation test sentences -> misaki phonemes (stress kept: one primary stress per
#: VM, on "em", and no space between the syllables)
VM_SENTENCES = {
    "Each team gets its own VMs.": "vˌiˈɛmz",
    "Open the VM console.": "vˌiˈɛm",
    "The VM list shows every VM.": "vˌiˈɛm",
}


def test_vm_is_one_word():
    """VM/VMs/VM's are inline phonemes with no space or second primary stress, so Kokoro
    says one word ("TV"-like) instead of "vee" and "em" as two stressed words."""
    t = table()
    for written in ("VM", "VMs", "VM's"):
        spoken = t.apply(written)
        m = re.fullmatch(r"\[(.+)\]\(/(.+)/\)", spoken)
        assert m and m.group(1) == written, spoken
        ps = m.group(2)
        assert " " not in ps and ps.count("ˈ") == 1 and ps.index("ˈ") > ps.index("i"), ps


def test_topomojo_is_one_word_stressed_on_toe_then_moh():
    """TopoMojo is TOE-poh-moh-joh: inline phonemes, one word, a primary stress on the first
    syllable (tˈO) and a secondary on the third (mˌO), the other syllables unstressed, long o's
    throughout (misaki's O), and no respelling. Stressing every syllable sounds choppy."""
    t = table()
    for written, tail in (("TopoMojo", ""), ("TopoMojo's", "z")):
        m = re.fullmatch(r"\[(.+)\]\(/(.+)/\)", t.apply(written))
        assert m and m.group(1) == written, t.apply(written)
        ps = m.group(2)
        assert " " not in ps, ps
        assert ps.count("ˈ") == 1 and ps.index("ˈ") == 1, ps        # primary on TOE
        assert ps.count("ˌ") == 1 and ps[ps.index("ˌ") - 1] == "m", ps  # secondary on MOH
        assert strip_stress(ps) == "tOpOmOʤO" + tail, ps
    assert t.apply("TopoMojo's gamespaces") == "[TopoMojo's](/tˈOpOmˌOʤOz/) game spaces"


@pytest.mark.media
def test_misaki_vm_sentences():
    py = kokoro.venv_dir() / "bin" / "python"
    if not py.is_file():
        pytest.skip(f"no Kokoro venv at {kokoro.venv_dir()}")
    t = table()
    spoken = [t.apply(s) for s in VM_SENTENCES]
    out = subprocess.run([str(py), "-I", "-c", G2P_SCRIPT, json.dumps(spoken)],
                         capture_output=True, text=True, check=True, timeout=300)
    got = json.loads(out.stdout.strip().splitlines()[-1])
    for (written, want), s in zip(VM_SENTENCES.items(), spoken):
        ps = got[s]
        assert want in ps, f"{written} -> {ps!r}"
        assert "vˈi ˈɛm" not in ps and "vi ɛm" not in strip_stress(ps), f"{written} -> {ps!r}"


@pytest.mark.media
def test_misaki_phonemes():
    py = kokoro.venv_dir() / "bin" / "python"
    if not py.is_file():
        pytest.skip(f"no Kokoro venv at {kokoro.venv_dir()}")
    spoken = [s for s, _ in REVISION_3.values()]
    out = subprocess.run([str(py), "-I", "-c", G2P_SCRIPT, json.dumps(spoken)],
                         capture_output=True, text=True, check=True, timeout=300)
    got = json.loads(out.stdout.strip().splitlines()[-1])
    for written, (s, want) in REVISION_3.items():
        assert strip_stress(got[s]) == want, f"{written} -> {s!r} -> {got[s]!r}"
