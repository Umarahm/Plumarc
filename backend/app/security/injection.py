"""ProtectAI's DeBERTa prompt-injection classifier, run locally with ONNX.

Apache 2.0. English only, and its model card says it does not detect jailbreaks;
the rules in guard.py cover part of that.
"""

import numpy as np

from app.embeddings import CACHE

REPOSITORY = "protectai/deberta-v3-base-prompt-injection-v2"
# About 740 MB, downloaded on first use.
FILES = ("onnx/model.onnx", "onnx/tokenizer.json")
WINDOW, OVERLAP = 512, 64


class DebertaClassifier:
    def __init__(self) -> None:
        import onnxruntime
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        model, tokenizer = (hf_hub_download(REPOSITORY, f, cache_dir=CACHE) for f in FILES)
        self._tokenizer = Tokenizer.from_file(tokenizer)
        # Long text is scanned in overlapping windows, never silently cut.
        self._tokenizer.enable_truncation(max_length=WINDOW, stride=OVERLAP)
        self._session = onnxruntime.InferenceSession(model, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}

    def score(self, text: str) -> float:
        """Probability of an injection, for the worst window."""
        first = self._tokenizer.encode(text)
        worst = 0.0
        for window in [first, *first.overflowing]:
            values = {"input_ids": window.ids, "attention_mask": window.attention_mask}
            if "token_type_ids" in self._inputs:
                values["token_type_ids"] = window.type_ids
            feed = {name: np.array([value], dtype=np.int64) for name, value in values.items()}
            logits = self._session.run(None, feed)[0][0]
            exponent = np.exp(logits - logits.max())
            worst = max(worst, float(exponent[1] / exponent.sum()))
        return worst
