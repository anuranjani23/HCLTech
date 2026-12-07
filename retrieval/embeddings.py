from functools import lru_cache
from threading import Lock


@lru_cache(maxsize=4)
def _model(name, cache):
    import torch
    from huggingface_hub import try_to_load_from_cache
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(min(4, torch.get_num_threads()))
    cached = all(
        isinstance(try_to_load_from_cache(name, asset, cache_dir=cache), str)
        for asset in ("model.safetensors", "modules.json", "tokenizer.json")
    )
    return SentenceTransformer(
        name, cache_folder=str(cache), device="cpu", local_files_only=cached
    )


_load_lock = Lock()


class E5:
    def __init__(self, config):
        self.config = config

    def encode(self, texts, *, query=False):
        with _load_lock:
            model = _model(self.config.model_name, self.config.model_cache)
        prefix = "query: " if query else "passage: "
        return model.encode(
            [prefix + text for text in texts],
            batch_size=self.config.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
