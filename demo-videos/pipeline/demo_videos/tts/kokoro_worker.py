"""Kokoro worker: synthesizes sentences on CPU (or a CUDA GPU) and answers over JSON lines.

Run by `demo_videos.tts.kokoro.KokoroEngine` with the Kokoro venv's python (kokoro 0.9.4,
misaki[en] 0.9.4, CPU torch, en_core_web_sm), and by `kokoro_server.py` on a GPU node
(`--device cuda`, CUDA torch). It imports nothing from the `demo_videos`
package except `prosody.py`, loaded by path, so the venvs stay independent.

Protocol: after loading, it writes `{"ready": true, ...}`. Then for each request line

    {"voice": "am_puck", "speed": 1.25, "sentences": ["spoken", ...],
     "options": {<enabled prosody options>}, "out_dir": "/tmp/..."}

it writes `out_dir/s<i>.wav` (s16le mono 24 kHz, no post chain) per sentence and answers

    {"ok": true, "sentences": [{"wav": ..., "samples": n, "speech_start_s": a,
     "speech_end_s": b, "phonemes": "..."}], "skipped_options": [], "synth_s": t}

The sentence files are contiguous slices of the synthesized audio (lead-ins removed), so
concatenating them gives the beat. Anything printed by libraries goes to stderr.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
import traceback
import wave
from pathlib import Path

MODEL_FILE = "kokoro-v1_0.pth"


def _load_prosody():
    spec = importlib.util.spec_from_file_location("_wt_prosody", Path(__file__).with_name("prosody.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up
    spec.loader.exec_module(mod)
    return mod


P = _load_prosody()


def ensure_file(model_dir: Path, repo: str, revision: str, filename: str) -> Path:
    path = model_dir / filename
    if not path.exists():
        from huggingface_hub import hf_hub_download

        print(f"kokoro worker: downloading {repo}@{revision[:12]} {filename}", file=sys.stderr)
        hf_hub_download(repo_id=repo, filename=filename, revision=revision, local_dir=str(model_dir))
    return path


class Worker:
    def __init__(self, model_dir: Path, repo: str, revision: str, lang: str, threads: int, device: str = "cpu"):
        import torch
        from kokoro import KModel, KPipeline

        self.torch = torch
        self.device = torch.device(device)
        torch.set_num_threads(max(1, threads))
        self.model_dir, self.repo, self.revision = model_dir, repo, revision
        cfg = ensure_file(model_dir, repo, revision, "config.json")
        pth = ensure_file(model_dir, repo, revision, MODEL_FILE)
        self.model = KModel(repo_id=repo, config=str(cfg), model=str(pth)).eval().to(self.device)
        self.vocab = self.model.vocab
        self.g2p = KPipeline(lang_code=lang, repo_id=repo, model=False).g2p
        self.voices: dict = {}

    def voice(self, name: str):
        if name not in self.voices:
            path = ensure_file(self.model_dir, self.repo, self.revision, f"voices/{name}.pt")
            self.voices[name] = self.torch.load(str(path), weights_only=True)
        return self.voices[name]

    def phonemize(self, text: str) -> str:
        ps, _ = self.g2p(text)
        return "".join(c for c in (ps or "") if c in self.vocab).strip()

    # The body of KModel.forward_with_tokens (kokoro 0.9.4), with hooks on the predicted
    # durations and F0. Every tensor is made on self.device (the same code on CPU).
    def run_model(self, ps: str, ref_s, speed: float, opts: dict, sentence_ends: list[int],
                  onset_tokens: list[tuple[int, int]]):
        """Returns (audio, durations). `onset_tokens`: `[first, end)` token spans of the
        sentences whose onset pitch is damped."""
        torch, m, dev = self.torch, self.model, self.device
        ids = [self.vocab[c] for c in ps]
        if len(ids) + 2 > m.context_length:
            raise ValueError(f"{len(ids)} phonemes is over the model's context")
        input_ids = torch.LongTensor([[0, *ids, 0]]).to(dev)
        ref_s = ref_s.to(dev)
        with torch.no_grad():
            input_lengths = torch.full((1,), input_ids.shape[-1], dtype=torch.long, device=dev)
            text_mask = torch.arange(input_lengths.max(), device=dev).unsqueeze(0).expand(1, -1).type_as(input_lengths)
            text_mask = torch.gt(text_mask + 1, input_lengths.unsqueeze(1))
            bert_dur = m.bert(input_ids, attention_mask=(~text_mask).int())
            d_en = m.bert_encoder(bert_dur).transpose(-1, -2)
            s = ref_s[:, 128:]
            d = m.predictor.text_encoder(d_en, s, input_lengths, text_mask)
            x, _ = m.predictor.lstm(d)
            duration = torch.sigmoid(m.predictor.duration_proj(x)).sum(axis=-1) / speed
            durs = torch.round(duration).clamp(min=1).long().squeeze().tolist()
            if isinstance(durs, int):
                durs = [durs]
            comma = opts.get("comma_ms")
            stretch = opts.get("phrase_stretch")
            pause = opts.get("sentence_pause_ms")
            durs = P.adjust_durations(
                durs, ps,
                comma_frames=P.ms_to_frames(comma["value"]) if comma else 0,
                stretch=float(stretch["value"]) if stretch else 1.0,
                sentence_ends=sentence_ends,
                sentence_frames=P.ms_to_frames(pause["value"]) if pause else 0,
            )
            pred_dur = torch.LongTensor(durs).to(dev)
            indices = torch.repeat_interleave(torch.arange(input_ids.shape[1], device=dev), pred_dur)
            aln = torch.zeros((input_ids.shape[1], indices.shape[0]), device=dev)
            aln[indices, torch.arange(indices.shape[0], device=dev)] = 1
            aln = aln.unsqueeze(0)
            en = d.transpose(-1, -2) @ aln
            f0, n = m.predictor.F0Ntrain(en, s)
            onset = opts.get("onset_pitch")
            if onset and onset_tokens:
                vals = f0[0].tolist()
                per_frame = len(vals) / max(1, sum(durs))
                window = round(float(onset.get("window_s", 0.72)) * P.FRAMES_PER_S * per_frame)
                starts = P.frame_starts(durs) + [sum(durs)]
                for ta, tb in onset_tokens:
                    a, b = starts[ta], starts[min(tb, len(starts) - 1)]
                    vals = P.damp_onset(vals, round(a * per_frame), round(b * per_frame),
                                        float(onset["value"]), window)
                f0 = torch.tensor([vals], dtype=f0.dtype, device=dev)
            t_en = m.text_encoder(input_ids, input_lengths, text_mask)
            asr = t_en @ aln
            audio = m.decoder(asr, f0, n, ref_s[:, :128]).squeeze()
        return audio.cpu().numpy(), durs

    def synth(self, req: dict) -> dict:
        import numpy as np

        t0 = time.monotonic()
        opts = req.get("options") or {}
        speed = float(req.get("speed", 1.0))
        pack = self.voice(req["voice"])
        sentences = [self.phonemize(t) for t in req["sentences"]]
        passage = opts.get("passage")
        limit = min(int(passage["max_phonemes"]) if passage else 510, self.model.context_length - 2)
        lead_in = self.phonemize(opts["lead_in"].get("phrase", "Okay.")) if opts.get("lead_in") else ""
        lead_words = int(opts["lead_words"].get("count", 3)) if opts.get("lead_words") else 0
        # keep room for a lead in front of a sentence's first piece (3 words < 12 phonemes each)
        reserve = max(len(lead_in), 12 * lead_words) + 1 if (lead_in or lead_words) else 0
        pieces = P.make_pieces(sentences, max(50, limit - reserve))
        chunks = P.plan_chunks(pieces, max_phonemes=limit, passage=bool(passage),
                               lead_in=lead_in, lead_words=lead_words)
        style = opts.get("style_len")
        hop = 120  # 5 ms energy hops
        segs: list[list] = [[] for _ in sentences]
        for chunk in chunks:
            parts = chunk.parts()
            ps = chunk.phonemes()
            spans = P.part_spans(parts)
            off = 1 if chunk.lead else 0
            piece_spans = spans[off:]
            ends = chunk.pause_ends()
            row = (int(style["value"]) if style else len(ps)) - 1
            ref_s = pack[max(0, min(row, len(pack) - 1))]
            onset_tokens = [(piece_spans[k][0] + 1, piece_spans[k][1] + 1)
                            for k, pc in enumerate(chunk.pieces) if pc.first and pc.ps]
            audio, durs = self.run_model(ps, ref_s, speed, opts, ends, onset_tokens)
            starts = P.frame_starts(durs)
            energy = [float(np.sqrt(np.mean(audio[i:i + 2 * hop] ** 2) + 1e-12))
                      for i in range(0, max(1, len(audio) - hop), hop)]
            # Cut between consecutive parts at the quietest point of the pause: from the
            # final punctuation token of part k-1 (or the space after it, when it ends in a
            # phoneme) up to the first tokens of part k. Char i is token i + 1.
            cuts = [0]
            for k in range(1, len(parts)):
                a_tok = spans[k - 1][1]  # the last char of part k-1
                if parts[k - 1][-1:] not in tuple(P.SENTENCE_PUNCT + P.PHRASE_PUNCT):
                    a_tok += 1
                b_tok = spans[k][0] + 1  # the first char of part k
                # The window ends at part k's first token and starts at most PRE_FRAMES
                # before it (prosody.py). The earliest near-quietest valley wins: a stop's
                # closure after a short first word can be quieter than the pause.
                lo = max(starts[a_tok], starts[b_tok] - P.PRE_FRAMES) * P.FRAME_SAMPLES // hop
                hi = (min(starts[b_tok] + P.LAG_FRAMES, sum(durs))) * P.FRAME_SAMPLES // hop
                hi = max(lo + 1, hi)
                cuts.append(P.quietest(energy, lo, hi, tol_db=P.CUT_TOL_DB) * hop + hop)  # centre of the 10 ms window
            cuts.append(len(audio))
            for k, pc in enumerate(chunk.pieces):
                a, b = cuts[k + off], cuts[k + off + 1]
                segs[pc.sentence].append(audio[a:b])
        out_dir = Path(req["out_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        result = []
        for i, parts in enumerate(segs):
            audio = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
            energy = [float(np.sqrt(np.mean(audio[j:j + 2 * hop] ** 2) + 1e-12))
                      for j in range(0, max(1, len(audio) - hop), hop)]
            start, end = P.speech_bounds(energy, hop / P.SAMPLE_RATE)
            end = min(end, len(audio) / P.SAMPLE_RATE)
            path = out_dir / f"s{i}.wav"
            pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(P.SAMPLE_RATE)
                w.writeframes(pcm.tobytes())
            result.append({"wav": str(path), "samples": int(len(pcm)), "speech_start_s": start,
                           "speech_end_s": end, "phonemes": sentences[i]})
        return {"ok": True, "sentences": result, "skipped_options": [],
                "chunks": len(chunks), "synth_s": time.monotonic() - t0}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--repo", default="hexgrad/Kokoro-82M")
    ap.add_argument("--revision", required=True)
    ap.add_argument("--lang", default="a")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--device", default="cpu", help="torch device: cpu (default) or cuda")
    args = ap.parse_args(argv)
    out = os.fdopen(os.dup(1), "w", buffering=1, encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    try:
        import kokoro
        import misaki
        import torch

        w = Worker(Path(args.model_dir), args.repo, args.revision, args.lang, args.threads, args.device)
        out.write(json.dumps({"ready": True, "kokoro": kokoro.__version__,
                              "misaki": getattr(misaki, "__version__", "?"), "torch": torch.__version__}) + "\n")
    except Exception as e:  # noqa: BLE001
        out.write(json.dumps({"ready": False, "error": f"{e}\n{traceback.format_exc()}"}) + "\n")
        return 1
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            resp = w.synth(json.loads(line))
        except Exception as e:  # noqa: BLE001
            resp = {"ok": False, "error": f"{e}\n{traceback.format_exc()}"}
        out.write(json.dumps(resp) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
