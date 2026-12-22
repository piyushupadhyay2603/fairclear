import json
import sys
import types

import pytest
from typer.testing import CliRunner

import fairclear.cli
from fairclear import Concern, JudgeError, Judgement, LangChainJudge
from fairclear.cli import app
from fairclear.providers import (
    PROVIDERS,
    Provider,
    ProviderError,
    check_hint,
    make_judge,
    parse_llm,
    redact,
)

PROMO = "GUARANTEED approval for everyone!\nRepresentative 29.9% APR (variable)."
FAKE_KEY = "sk-proj-" + "a1B2c3D4" * 5


# provider:model


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("openai:gpt-5.5", ("openai", "gpt-5.5")),
        ("anthropic:claude-opus-5-5", ("anthropic", "claude-opus-5-5")),
        ("ollama:llama3.2:3b", ("ollama", "llama3.2:3b")),  # only the first colon splits
        ("  OpenAI : gpt-5.5 ", ("openai", "gpt-5.5")),
    ],
)
def test_parse_llm(spec, expected):
    assert parse_llm(spec) == expected


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("gpt-5.5", "provider:model"),
        ("openai:", "provider:model"),
        (":gpt-5.5", "provider:model"),
        ("", "provider:model"),
        ("chatgpt:gpt-5.5", "unknown provider 'chatgpt'"),
    ],
)
def test_parse_llm_rejects_bad_input(spec, message):
    with pytest.raises(ProviderError, match=message):
        parse_llm(spec)


def test_every_provider_has_an_install_extra():
    import tomllib
    from pathlib import Path

    pyproject = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    extras = pyproject["project"]["optional-dependencies"]
    for name, provider in PROVIDERS.items():
        packages = " ".join(extras[name])
        assert provider.package in packages
        assert "langchain-core" in packages


# Setting up real provider classes, offline


def spy_structured_output(monkeypatch, cls):
    calls = []
    original = cls.with_structured_output

    def spy(self, schema, **kwargs):
        calls.append(kwargs)
        return original(self, schema, **kwargs)

    monkeypatch.setattr(cls, "with_structured_output", spy)
    return calls


def test_openai_uses_its_own_structured_output(monkeypatch):
    from langchain_openai import ChatOpenAI

    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    calls = spy_structured_output(monkeypatch, ChatOpenAI)
    judge = make_judge("openai:gpt-5.5")
    assert isinstance(judge, LangChainJudge)
    assert calls == [{"include_raw": True, "method": "json_schema"}]


def test_anthropic_uses_json_schema_and_a_sensible_output_limit(monkeypatch):
    from langchain_anthropic import ChatAnthropic

    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    calls = spy_structured_output(monkeypatch, ChatAnthropic)
    made = []
    original_init = ChatAnthropic.__init__

    def record(self, **kwargs):
        original_init(self, **kwargs)
        made.append(self)

    monkeypatch.setattr(ChatAnthropic, "__init__", record)
    make_judge("anthropic:claude-opus-5-5")
    assert calls == [{"include_raw": True, "method": "json_schema"}]
    assert (made[0].model, made[0].max_tokens) == ("claude-opus-5-5", 16000)


def test_a_missing_provider_package_says_what_to_install(monkeypatch):
    monkeypatch.setitem(
        PROVIDERS, "openai", Provider("fairclear_no_such_module", "X", "langchain-openai", "K")
    )
    with pytest.raises(ProviderError, match=r'pip install "fairclear\[openai\]"'):
        make_judge("openai:gpt-5.5")


def fake_provider(monkeypatch, name, chat_class, check="GROQ_API_KEY"):
    module = types.ModuleType("fairclear_fake_provider")
    module.Chat = chat_class
    monkeypatch.setitem(sys.modules, "fairclear_fake_provider", module)
    monkeypatch.setitem(PROVIDERS, name, Provider("fairclear_fake_provider", "Chat", "x", check))


def test_a_setup_error_from_structured_output_is_a_provider_error(monkeypatch):
    class NoStructuredOutput:
        def __init__(self, **kwargs):
            pass

        def with_structured_output(self, schema, **kwargs):
            raise NotImplementedError("no structured output")

    fake_provider(monkeypatch, "groq", NoStructuredOutput)
    with pytest.raises(ProviderError, match="can't set up groq .*no structured output"):
        make_judge("groq:some-model")


@pytest.mark.parametrize(
    ("name", "check"),
    [
        ("anthropic", "ANTHROPIC_API_KEY"),
        ("mistral", "MISTRAL_API_KEY"),
        ("ollama", "OLLAMA_HOST"),
        ("openai", "OPENAI_API_KEY"),
    ],
)
def test_check_hint_says_what_to_check(name, check):
    assert check in check_hint(f"{name}:some-model")
    assert check_hint("nonsense") == ""


def test_a_setup_error_names_the_credentials_and_hides_keys(monkeypatch):
    module = types.ModuleType("fairclear_fake_provider")

    class Broken:
        def __init__(self, **kwargs):
            raise ValueError(f"bad key {FAKE_KEY}")

    module.Broken = Broken
    monkeypatch.setitem(sys.modules, "fairclear_fake_provider", module)
    monkeypatch.setitem(
        PROVIDERS, "groq", Provider("fairclear_fake_provider", "Broken", "x", "GROQ_API_KEY")
    )
    with pytest.raises(ProviderError) as caught:
        make_judge("groq:some-model")
    assert "GROQ_API_KEY" in str(caught.value)
    assert FAKE_KEY not in str(caught.value)
    assert "[hidden]" in str(caught.value)


# Built at run time so secret scanners do not mistake it for a real key.
MISTRAL_STYLE = "aB3dE5" * 5 + "Zz"


@pytest.mark.parametrize(
    "text",
    [
        f"error: {FAKE_KEY} was rejected",
        "Incorrect API key provided: sk-ant-api03-" + "x1" * 15 + ".",
        "gsk_" + "Z9" * 15,
        "https://example.com/v1?key=AIza" + "b" * 35,
        "AIza" + "b" * 35,
        # Keys with no prefix, as Mistral's are.
        f"Invalid key {MISTRAL_STYLE}",
        f'{{"api_key": "{MISTRAL_STYLE}"}}',
        # Labelled values.
        "Authorization: Bearer abc123def456ghi",
        "x-api-key: 0123456789abcdefXYZ",
        '{"api_key":"short9chars"}',
        "https://host/models?alt=json&key=k3y-v4lue-here",
        # Letters only, but long, after a label.
        "api_key: AbCdEfGhIjKlMnOpQrStUvWxYz",
        # Other schemes, and a key right after an underscore.
        "Authorization: Basic dXNlcjpwYXNzd29yZDEyMw==",
        "token=abc123def456ghi789",
        "OPENAI_API_KEY_sk-abcdefghijklmnop123456",
    ],
)
def test_redact_hides_api_keys(text):
    hidden = redact(text)
    assert "[hidden]" in hidden
    for secret in (FAKE_KEY, MISTRAL_STYLE, "x1x1x1", "Z9Z9Z9", "bbbbbb", "abc123", "0123456789"):
        assert secret not in hidden
    for secret in ("short9chars", "k3y-v4lue", "AbCdEfGh", "dXNlcjpw", "abc123def", "abcdefghijkl"):
        assert secret not in hidden


@pytest.mark.parametrize("text", ["api_key=" * 20000, "sk-" * 30000, "a1" * 100000, "key=" * 30000])
def test_redact_is_fast_on_long_input(text):
    import time

    started = time.perf_counter()
    redact(text)
    assert time.perf_counter() - started < 1


def test_redact_keeps_the_label():
    assert redact("Authorization: Bearer abc123def456ghi") == "Authorization: Bearer [hidden]"
    assert redact('"api_key": "abc123def456"') == '"api_key": "[hidden]"'


@pytest.mark.parametrize(
    "text",
    [
        "risk-adjusted returns",
        "ask-me-anything",
        "sk-short",
        "skill-based-assessment-of-vulnerable-customers",
        "skyscraper-construction-finance-company",
        "bearer securities and bearer bonds",
        "api_key: missing",
        "1 validation error for ChatGoogleGenerativeAI",
        "request_id: req_011CiH32TMs6jwEdqrnXz8sb",
        "Error code: 404 - model 'gpt-5.5' not found",
        "supercalifragilisticexpialidocious-and-more",
        "sk-learn-compatible-tooling-library",
        "commit 0123456789abcdef0123456789abcdef01234567",
        "sha256:" + "0123456789abcdef" * 4,
        "id 550e8400e29b41d4a716446655440000",
        "Authorization: Basic auth is not supported",
        "token: expired",
    ],
)
def test_redact_leaves_ordinary_text(text):
    assert redact(text) == text


# The --llm option


class FakeJudge:
    def __init__(self, result=None, error=None):
        self.result = result or Judgement()
        self.error = error

    def judge(self, text, rules):
        if self.error:
            raise self.error
        return self.result


def invoke(tmp_path, *args):
    path = tmp_path / "promo.txt"
    path.write_text(PROMO, encoding="utf-8")
    return CliRunner().invoke(app, ["check", str(path), "--regime", "credit", *args])


def use_judge(monkeypatch, judge):
    seen = []

    def fake_make_judge(spec):
        seen.append(spec)
        return judge

    monkeypatch.setattr(fairclear.cli, "make_judge", fake_make_judge)
    return seen


def test_llm_option_runs_the_judge(tmp_path, monkeypatch):
    concern = Concern(
        rule_id="fair-clear-not-misleading", quote="GUARANTEED approval", explanation="Too sure."
    )
    seen = use_judge(monkeypatch, FakeJudge(Judgement(concerns=[concern])))
    result = invoke(tmp_path, "--llm", "openai:gpt-5.5")
    assert seen == ["openai:gpt-5.5"]
    assert "[LLM] Overall impression is fair, clear and not misleading" in result.stdout
    assert "Checked by an LLM:" in result.stdout
    assert "Not checked yet" not in result.stdout


def test_without_llm_option_no_judge_is_made(tmp_path, monkeypatch):
    seen = use_judge(monkeypatch, FakeJudge())
    result = invoke(tmp_path)
    assert seen == []
    assert "Not checked yet (needs an LLM)" in result.stdout


@pytest.mark.parametrize("spec", ["gpt-5.5", "chatgpt:gpt-5.5", "openai:"])
def test_bad_llm_option_is_an_error_before_reading_input(spec):
    result = CliRunner().invoke(
        app, ["check", "/no/such/file.txt", "--regime", "credit", "--llm", spec]
    )
    assert result.exit_code == fairclear.cli.EXIT_ERROR
    assert "fairclear: --llm:" in result.stderr
    assert "can't read" not in result.stderr


@pytest.mark.parametrize("json_flag", [[], ["--json"]])
def test_when_the_llm_fails_the_automatic_checks_are_still_shown(tmp_path, monkeypatch, json_flag):
    use_judge(monkeypatch, FakeJudge(error=JudgeError(f"the LLM call failed: 401 {FAKE_KEY}")))
    result = invoke(tmp_path, "--llm", "openai:gpt-5.5", *json_flag)
    assert result.exit_code == fairclear.cli.EXIT_ERROR
    assert "the LLM check failed, so only the automatic checks ran" in result.stderr
    assert FAKE_KEY not in result.stderr + result.stdout
    if json_flag:
        report = json.loads(result.stdout)
        assert report["findings"]
        assert report["judged"] == []
        assert "fair-clear-not-misleading" in report["skipped"]
    else:
        assert "[breach]" in result.stdout or "[warning]" in result.stdout


def test_a_multi_line_setup_error_is_printed_on_one_line(tmp_path, monkeypatch):
    class Broken:
        def __init__(self, **kwargs):
            raise ValueError("bad\x1b[31m red\nfake [breach] line")

    fake_provider(monkeypatch, "groq", Broken)
    result = invoke(tmp_path, "--llm", "groq:some-model")
    assert result.exit_code == fairclear.cli.EXIT_ERROR
    lines = result.stderr.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("fairclear: --llm: can't set up groq")
    assert "\x1b" not in result.stderr


def test_a_failed_call_says_what_to_check(tmp_path, monkeypatch):
    use_judge(monkeypatch, FakeJudge(error=JudgeError("the LLM call failed: 401")))
    result = invoke(tmp_path, "--llm", "anthropic:claude-opus-5-5")
    assert "check ANTHROPIC_API_KEY, and the model name" in result.stderr


def test_a_bad_answer_does_not_blame_the_key(tmp_path, monkeypatch):
    use_judge(monkeypatch, FakeJudge(error=JudgeError("the LLM did not return a usable answer: x")))
    result = invoke(tmp_path, "--llm", "anthropic:claude-opus-5-5")
    assert "usable answer" in result.stderr
    assert "ANTHROPIC_API_KEY" not in result.stderr


@pytest.mark.parametrize("spec", [FAKE_KEY, f"{FAKE_KEY}:model"])
def test_a_key_pasted_into_llm_is_hidden(spec):
    result = CliRunner().invoke(app, ["check", "-", "--regime", "credit", "--llm", spec])
    assert result.exit_code == fairclear.cli.EXIT_ERROR
    assert FAKE_KEY not in result.stderr
    assert "[hidden]" in result.stderr


def test_an_empty_setup_error_still_says_what_went_wrong(monkeypatch):
    class Silent:
        def __init__(self, **kwargs):
            pass

        def with_structured_output(self, schema, **kwargs):
            raise NotImplementedError()

    fake_provider(monkeypatch, "groq", Silent)
    with pytest.raises(ProviderError, match=r"NotImplementedError: $"):
        make_judge("groq:some-model")
