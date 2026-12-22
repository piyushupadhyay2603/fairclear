"""Turn `provider:model`, as in `openai:gpt-5.5`, into a judge.

Each provider is a LangChain package, installed with its fairclear extra, for
example `pip install "fairclear[openai]"`. Credentials come from the provider's
usual environment variable, such as OPENAI_API_KEY; fairclear never stores them.
"""

import importlib
import re
from dataclasses import dataclass, field

from fairclear.judge import LangChainJudge


@dataclass(frozen=True)
class Provider:
    module: str
    chat_model: str
    package: str
    # What to check when setup or a call fails, such as the key's variable.
    check: str
    settings: dict = field(default_factory=dict)


PROVIDERS = {
    "anthropic": Provider(
        "langchain_anthropic",
        "ChatAnthropic",
        "langchain-anthropic",
        "ANTHROPIC_API_KEY",
        # Its default is the model's maximum, too long for a request without streaming.
        {"max_tokens": 16000},
    ),
    "google": Provider(
        "langchain_google_genai",
        "ChatGoogleGenerativeAI",
        "langchain-google-genai",
        "GOOGLE_API_KEY",
    ),
    "groq": Provider("langchain_groq", "ChatGroq", "langchain-groq", "GROQ_API_KEY"),
    "mistral": Provider(
        "langchain_mistralai", "ChatMistralAI", "langchain-mistralai", "MISTRAL_API_KEY"
    ),
    "ollama": Provider(
        "langchain_ollama",
        "ChatOllama",
        "langchain-ollama",
        "that Ollama is running at OLLAMA_HOST or http://localhost:11434",
    ),
    "openai": Provider("langchain_openai", "ChatOpenAI", "langchain-openai", "OPENAI_API_KEY"),
}

# Every repeat below is bounded, so redact() stays fast on long error text.
_TOKEN = r"[A-Za-z0-9._~+/=-]"
_START = r"(?<![A-Za-z0-9])"
_SECRETS = [
    # Keys with a known prefix: OpenAI and Anthropic (sk-) and Groq (gsk_) need a digit,
    # so words like "sk-learn-compatible" are left alone. Google keys (AIza) are always
    # 39 characters.
    re.compile(_START + r"(?:sk-|gsk_)(?=[A-Za-z0-9_-]{0,200}\d)[A-Za-z0-9_-]{16,200}"),
    re.compile(_START + r"AIza[A-Za-z0-9_-]{35}"),
    # A value after a label: "Bearer ...", "api_key": "...", ?key=..., token=...
    # It needs a digit, or 20 or more characters, so "bearer bonds" is left alone.
    re.compile(
        r"(?i)(\b(?:bearer|basic)\s+"
        r"|\b(?:x-goog-|x-)?(?:api[-_]?key|token|access[-_]?token|password|secret)"
        r"[\"']?\s*[:=]\s*[\"']?"
        r"|[?&]key=)"
        rf"(?={_TOKEN}{{0,200}}\d|{_TOKEN}{{20}}){_TOKEN}{{8,200}}"
    ),
    # Keys with no prefix, such as Mistral's: 32 or more letters and digits, with a
    # digit and a letter after f, so hex ids (commits, digests, request ids) stay.
    re.compile(
        _START
        + r"(?=[A-Za-z0-9]{0,200}\d)(?=[A-Za-z0-9]{0,200}[g-zG-Z])[A-Za-z0-9]{32,200}"
        + r"(?![A-Za-z0-9])"
    ),
]


class ProviderError(ValueError):
    """The `provider:model` text is wrong, or the provider can't be set up."""


def redact(text: str) -> str:
    """Hide anything that looks like an API key, in case an error message quotes one."""
    for pattern in _SECRETS:
        text = pattern.sub(lambda m: (m.group(1) if m.groups() else "") + "[hidden]", text)
    return text


def check_hint(spec: str) -> str:
    """What to check when `provider:model` fails, or "" if the text isn't valid."""
    try:
        name, _ = parse_llm(spec)
    except ProviderError:
        return ""
    return f"check {PROVIDERS[name].check}, and the model name"


def parse_llm(spec: str) -> tuple[str, str]:
    """Split `provider:model`. Only the first colon counts, as in `ollama:llama3.2:3b`."""
    provider, _, model = spec.strip().partition(":")
    provider, model = provider.strip().lower(), model.strip()
    if not provider or not model:
        raise ProviderError(f"use provider:model, for example openai:gpt-5.5, not {spec!r}")
    if provider not in PROVIDERS:
        raise ProviderError(f"unknown provider {provider!r}; use one of: {', '.join(PROVIDERS)}")
    return provider, model


def make_judge(spec: str) -> LangChainJudge:
    """A judge for `provider:model`, using the provider's own structured output."""
    name, model = parse_llm(spec)
    provider = PROVIDERS[name]
    try:
        module = importlib.import_module(provider.module)
    except ImportError:
        raise ProviderError(
            f'{name} needs {provider.package}: pip install "fairclear[{name}]"'
        ) from None
    try:
        chat_model = getattr(module, provider.chat_model)(model=model, **provider.settings)
        return LangChainJudge(chat_model, method="json_schema")
    except Exception as error:
        raise ProviderError(
            f"can't set up {name} ({check_hint(spec)}): "
            f"{type(error).__name__}: {redact(str(error))}"
        ) from None
