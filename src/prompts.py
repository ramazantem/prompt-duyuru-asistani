"""Prompt şablonlarını `prompts/` klasöründen yükler ve doldurur.

Promptlar koddan ayrı tutulur. Böylece:
- Hangi promptun kullanıldığı repoda açıkça görülür,
- Prompt değiştirmek için kod değiştirmek gerekmez,
- Sürümler (v1, v2, v3) yan yana karşılaştırılabilir.

Şablonlarda değişkenler {{degisken}} biçimindedir. (JSON örneklerindeki tek
süslü parantezlerle karışmaması için çift parantez kullanılır.)
"""
import json
import os
import re

PROMPT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "prompts")


def load(name: str) -> str:
    with open(os.path.join(PROMPT_DIR, name), encoding="utf-8") as f:
        return f.read().strip()


def render(name: str, **values) -> str:
    text = load(name)

    def repl(m):
        key = m.group(1)
        if key not in values:
            raise KeyError(f"'{name}' şablonu için '{key}' değeri verilmedi")
        return str(values[key])

    return re.sub(r"\{\{(\w+)\}\}", repl, text)


def fewshot_examples() -> list[dict]:
    with open(os.path.join(PROMPT_DIR, "extraction_fewshot.json"), encoding="utf-8") as f:
        return json.load(f)


def list_prompts() -> list[str]:
    return sorted(f for f in os.listdir(PROMPT_DIR) if f.endswith((".md", ".json")))
