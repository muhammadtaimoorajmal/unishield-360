"""SigLIP text tokenizer (SentencePiece Unigram), in pure Python.

Only needed to encode prompts that are not in the built-in embedding bank, for
example a custom uniform description. It reads the ``tokenizer.json`` published
with the model and reproduces its encoding for plain-text prompts, so the backend
needs no tokenizer library.

Encoding follows the file's pipeline: Unicode NFKC normalisation, runs of spaces
collapsed, ``▁`` (U+2581) marking word starts, the most probable segmentation under
the Unigram model (Viterbi), then ``</s>``; ids are padded with ``</s>`` to the
model's fixed length of 64 (as SigLIP was trained). Prompts are lower-cased and
stripped of punctuation first, like SigLIP's own text pre-processing.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

SPACE_MARK = "▁"
MAX_TOKENS = 64
_PUNCTUATION = re.compile(r"[^\w\s'-]", re.UNICODE)


def canonical_prompt(text: str) -> str:
    """The form in which prompts are encoded and looked up in the embedding bank."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = _PUNCTUATION.sub(" ", text)
    return " ".join(text.split())


class UnigramTokenizer:
    def __init__(self, vocab: list[tuple[str, float]], unk_id: int, eos_id: int) -> None:
        self.pieces: dict[str, tuple[int, float]] = {
            piece: (index, score) for index, (piece, score) in enumerate(vocab)
        }
        self.unk_id = unk_id
        self.eos_id = eos_id
        self.max_piece = max(len(piece) for piece, _ in vocab)
        self.unk_score = min(score for _, score in vocab) - 10.0

    @classmethod
    def from_file(cls, path: Path | str) -> UnigramTokenizer:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        model = data["model"]
        if model.get("type") != "Unigram":
            raise ValueError(f"expected a Unigram tokenizer, got {model.get('type')!r}")
        vocab = [(str(piece), float(score)) for piece, score in model["vocab"]]
        eos_id = next(
            (t["id"] for t in data.get("added_tokens", []) if t["content"] == "</s>"),
            1,
        )
        return cls(vocab, int(model.get("unk_id", 2)), int(eos_id))

    def _segment(self, text: str) -> list[int]:
        """Most probable segmentation of ``text`` into vocabulary pieces (Viterbi)."""
        n = len(text)
        best = [float("-inf")] * (n + 1)
        back: list[tuple[int, int]] = [(0, self.unk_id)] * (n + 1)
        best[0] = 0.0
        for end in range(1, n + 1):
            for start in range(max(0, end - self.max_piece), end):
                if best[start] == float("-inf"):
                    continue
                entry = self.pieces.get(text[start:end])
                if entry is not None:
                    score = best[start] + entry[1]
                    if score > best[end]:
                        best[end], back[end] = score, (start, entry[0])
            if best[end] == float("-inf"):  # unknown character
                best[end], back[end] = best[end - 1] + self.unk_score, (end - 1, self.unk_id)
        ids: list[int] = []
        position = n
        while position > 0:
            start, piece_id = back[position]
            ids.append(piece_id)
            position = start
        ids.reverse()
        # Consecutive unknown characters collapse into one unknown token.
        return [i for k, i in enumerate(ids) if not (i == self.unk_id and k and ids[k - 1] == i)]

    def encode(self, text: str) -> list[int]:
        """Token ids of ``text`` followed by ``</s>`` (not padded)."""
        words = canonical_prompt(text)
        ids = self._segment(SPACE_MARK + words.replace(" ", SPACE_MARK)) if words else []
        return [*ids[: MAX_TOKENS - 1], self.eos_id]

    def encode_padded(self, text: str, length: int = MAX_TOKENS) -> list[int]:
        ids = self.encode(text)[:length]
        return ids + [self.eos_id] * (length - len(ids))
