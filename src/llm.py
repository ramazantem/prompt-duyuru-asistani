"""LLM istemcisi.

OpenAI Python kütüphanesi kullanılır. Gemini, OpenAI uyumlu bir uç nokta
sunduğu için yalnızca `base_url` değiştirilerek Gemini'ye bağlanılır. Aynı kod,
`.env` dosyası değiştirilerek OpenAI, Groq veya yerel Ollama ile de çalışır.

Özellikler:
- Disk önbelleği: aynı istek tekrar gönderilmez (test tekrarlanabilir olur, kota harcanmaz)
- Hız sınırı: ücretsiz katmandaki dakika başına istek limitine uyulur
- Yeniden deneme: 429 / 5xx hatalarında artan bekleme ile tekrar dener
- JSON modu: desteklenmezse otomatik olarak normal moda düşer
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-3.8-flash"


@dataclass
class LLMResponse:
    text: str
    latency: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False


@dataclass
class LLMClient:
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None
    temperature: float = 0.2
    rpm: float | None = None              # dakika başına en fazla istek
    use_cache: bool = True
    cache_dir: str = field(default_factory=lambda: os.path.join(ROOT, ".cache"))
    _last_call: float = 0.0
    calls: int = 0
    _json_mode_supported: bool = True

    def __post_init__(self):
        from openai import OpenAI  # geç import: testlerde gerekmez

        self.api_key = self.api_key or os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY")
        self.model = self.model or os.getenv("LLM_MODEL", DEFAULT_MODEL)
        self.base_url = self.base_url or os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL)
        if self.rpm is None:
            self.rpm = float(os.getenv("LLM_RPM", "5"))
        if not self.api_key:
            raise ValueError("API anahtarı bulunamadı. .env dosyasına GEMINI_API_KEY=... ekleyin.")
        self._client = OpenAI(api_key=self.api_key, base_url=self.base_url, max_retries=0,
                              timeout=120)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    def _cache_path(self, payload: dict) -> str:
        key = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False)
                             .encode("utf-8")).hexdigest()[:32]
        return os.path.join(self.cache_dir, f"{key}.json")

    def _throttle(self):
        if not self.rpm:
            return
        gap = 60.0 / self.rpm
        wait = self._last_call + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.time()

    def chat(self, messages: list[dict], json_mode: bool = False,
             temperature: float | None = None) -> LLMResponse:
        temperature = self.temperature if temperature is None else temperature
        if os.getenv("LLM_TEMPERATURE"):  # isteğe bağlı: tüm çağrılar için sabit sıcaklık
            temperature = float(os.getenv("LLM_TEMPERATURE"))
        self.calls += 1
        payload = {"model": self.model, "messages": messages, "json": json_mode,
                   "temperature": temperature}
        path = self._cache_path(payload)
        if self.use_cache and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            return LLMResponse(d["text"], d["latency"], d["in"], d["out"], cached=True)

        kwargs = dict(model=self.model, messages=messages, temperature=temperature)
        if json_mode and self._json_mode_supported:
            kwargs["response_format"] = {"type": "json_object"}

        from openai import APIConnectionError, APIStatusError, BadRequestError, RateLimitError

        delay = 15.0
        for attempt in range(6):
            self._throttle()
            t0 = time.time()
            try:
                resp = self._client.chat.completions.create(**kwargs)
                break
            except BadRequestError as e:
                # Bazı sağlayıcılar response_format desteklemez -> onsuz tekrar dene
                if "response_format" in kwargs:
                    kwargs.pop("response_format")
                    self._json_mode_supported = False
                    continue
                raise RuntimeError(f"LLM isteği reddedildi: {e}") from e
            except RateLimitError as e:
                if attempt == 5:
                    raise RuntimeError("Hız/kota limiti aşıldı. Biraz bekleyip tekrar deneyin. "
                                       f"Ayrıntı: {e}") from e
                m = re.search(r"retry in ([\d.]+)s", str(e))
                time.sleep(float(m.group(1)) + 1 if m else delay)
                delay *= 1.6
            except (APIConnectionError, APIStatusError) as e:
                status = getattr(e, "status_code", None)
                if status in (401, 403):
                    raise RuntimeError("API anahtarı geçersiz veya yetkisiz.") from e
                if status == 404:
                    raise RuntimeError(f"Model bulunamadı: '{self.model}'. .env içindeki "
                                       "LLM_MODEL değerini kontrol edin.") from e
                if attempt == 5:
                    raise RuntimeError(f"LLM bağlantı hatası: {e}") from e
                time.sleep(delay)
                delay *= 1.6

        latency = time.time() - t0
        text = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        r = LLMResponse(text=text, latency=round(latency, 2),
                        input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                        output_tokens=getattr(usage, "completion_tokens", 0) or 0)
        if self.use_cache and text:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"text": r.text, "latency": r.latency, "in": r.input_tokens,
                           "out": r.output_tokens}, f, ensure_ascii=False)
        return r


def parse_json(text: str):
    """Model çıktısındaki JSON'u ayıklar (```json bloklarını ve çevre metni temizler)."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.MULTILINE).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        a, b = t.find(open_c), t.rfind(close_c)
        if a != -1 and b > a:
            try:
                return json.loads(t[a:b + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("Geçerli JSON bulunamadı")
