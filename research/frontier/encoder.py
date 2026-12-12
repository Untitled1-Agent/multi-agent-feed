"""CPU-only BGE small English embedding. All assets are supplied explicitly."""

import hashlib
from pathlib import Path
from threading import Lock

import numpy as np
from tokenizers import Tokenizer
import onnxruntime as rt


def normalize(values):
    lengths = np.linalg.norm(values, axis=1, keepdims=True)
    return values / np.maximum(lengths, np.finfo(np.float32).tiny)


class Encoder:
    def __init__(self, model_dir, threads=2):
        paths = {
            'tokenizer.json': 'd241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66',
            'onnx/model.onnx': '828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35',
        }
        root = Path(model_dir)
        for filename, digest in paths.items():
            with (root / filename).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"Unexpected BGE model file: {filename}")
        self.tokenizer = Tokenizer.from_file(str(root / 'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.lock = Lock()
        rt.disable_telemetry_events()
        options = rt.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.model = rt.InferenceSession(str(root / 'onnx/model.onnx'), options,
                                         providers=['CPUExecutionProvider'])

    def encode(self, texts, batch_size=32):
        """Return normalized CLS rows, preserving the original order."""
        texts = list(texts)
        output = np.empty((len(texts), 384), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for offset in range(0, len(order), batch_size):
            indices = order[offset:offset+batch_size]
            with self.lock:
                encoded = self.tokenizer.encode_batch([texts[i] for i in indices])
                inputs = {key: np.asarray([getattr(e, attr) for e in encoded], dtype=np.int64)
                          for key, attr in [('input_ids','ids'), ('attention_mask','attention_mask'),
                                            ('token_type_ids','type_ids')]}
                hidden = self.model.run(['last_hidden_state'], inputs)[0]
                output[indices] = normalize(hidden[:,0,:])
        if not np.all(np.isfinite(output)):
            raise ValueError("Nonfinite BGE features")
        return output
