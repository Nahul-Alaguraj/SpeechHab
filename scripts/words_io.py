"""Read and write data/words.json in its readable layout: one word or pair per line."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "words.json"
ONE_PER_LINE = {"words", "pairs", "patterns", "chart", "shows"}


def load() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def save(data: dict) -> None:
    def j(x):
        return json.dumps(x, ensure_ascii=False)

    blocks = []
    for lang, cfg in data["languages"].items():
        parts = []
        for key, value in cfg.items():
            if key in ONE_PER_LINE:
                parts.append(f'      "{key}": [\n' + ",\n".join("        " + j(v) for v in value) + "\n      ]")
            elif key == "ui":
                parts.append(f'      "{key}": {{\n' + ",\n".join(f"        {j(k)}: {j(v)}" for k, v in value.items())
                             + "\n      }")
            else:
                parts.append(f'      "{key}": {j(value)}')
        blocks.append(f'    "{lang}": {{\n' + ",\n".join(parts) + "\n    }")
    text = '{\n  "languages": {\n' + ",\n".join(blocks) + "\n  }\n}\n"
    assert json.loads(text) == data
    PATH.write_text(text, encoding="utf-8", newline="\n")
