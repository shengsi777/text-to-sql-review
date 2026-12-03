"""One Chat Completions request, with explicit model and output budget."""
import json
import os
import re
import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from time import monotonic

URLS = {"openai": "https://api.openai.com/v1/chat/completions",
        "deepseek": "https://api.deepseek.com/chat/completions"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Model:
    def __init__(self, provider, model):
        self.provider = provider
        self.model = model
        variable = provider.upper() + "_API_KEY"
        self.key = os.environ.get(variable)
        if not self.key and provider == "deepseek":
            local_key = Path(__file__).with_name(".env.deepseek")
            if local_key.is_file():
                self.key = local_key.read_text(encoding="utf-8-sig").strip()
        if not self.key and sys.stdin is not None and sys.stdin.isatty():
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                try:
                    self.key = getpass(f"{variable} (hidden): ").strip()
                except (GetPassWarning, EOFError):
                    raise ValueError(f"Set {variable} locally before live mode") from None
        if not self.key:
            raise ValueError(f"Set {variable} locally before live mode")

    def __call__(self, messages):
        payload = {"model": self.model, "messages": messages}
        if self.provider == "deepseek":
            payload.update(max_tokens=1024, thinking={"type": "disabled"})
        else:
            payload["max_completion_tokens"] = 1024
        request = Request(URLS[self.provider], data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json",
                                   "Authorization": "Bearer " + self.key})
        start = monotonic()
        trace = {"messages": messages, "settings": {k: v for k, v in payload.items() if k != "messages"}}
        try:
            with build_opener(NoRedirect()).open(request, timeout=90) as response:
                data = json.load(response)
            trace.update(model_returned=data.get("model"), usage=data.get("usage"),
                         response_id=data.get("id"))
            choice = data["choices"][0]
            raw = choice["message"]["content"]
            trace.update(raw=raw, finish_reason=choice.get("finish_reason"))
            if not isinstance(raw, str) or not raw.strip() or choice.get("finish_reason") != "stop":
                raise ValueError("Incomplete or empty SQL response")
            match = re.fullmatch(r"```(?:sql|sqlite)?\s*(.*?)\s*```", raw.strip(), re.I | re.S)
            trace["sql"] = (match[1] if match else raw).strip()
        except HTTPError as exc:
            trace["error"] = f"HTTP {exc.code}"
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            trace["error"] = str(exc)[:300]
        trace["seconds"] = monotonic() - start
        return trace
