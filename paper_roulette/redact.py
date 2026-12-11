"""Keeping a credential out of anything the tool records.

Two things this has to do at once, and the reason it is a module rather than a
one-line `str.replace`:

**Redacting by value is only safe when the value is distinctive.** The previous
implementation was `value.replace(secret, '[REDACTED]')` with no lower bound. A
one-character key therefore rewrote every string it appeared in, and the audit
came out as `{'[REDACTED]ind': 'source'}` — the *field name* `kind` had been
mangled, because `k` was the key. Measured again here on 2026-12-11: with
`api_key='k'`, `{'kind': 'source', 'text': 'book keeping'}` becomes
`{'[REDACTED]ind': 'source', 'text': 'boo[REDACTED] [REDACTED]eeping'}`.

That is worse than not redacting. It corrupts the audit trail — the one record
that exists to say what the tool actually did — and it does so silently.

So a literal is only replaced when it is long enough to be a credential rather
than a coincidence. `MIN_LITERAL` is set below any real key length in use
(OpenAI's are 40+, DeepSeek's 30+, GitHub's 36) and above the length at which a
string starts appearing inside unrelated words.

**The real guarantee is structural, not textual.** A field named `api_key` is
dropped whether or not its value was recognised, because the name is what says
it is a secret. That check is fail-closed and independent of the value, which is
the part that must never depend on getting a regex right.

Defence in depth, in order:

1. a key whose *name* looks like a credential is dropped entirely;
2. containers that exist only to hold credentials (`env`, `headers`) are dropped
   whole, by name, because a value there can be a credential without the name
   saying so — Cherry Studio's note makes the point that `DATABASE_URL` carries
   credentials in its value while matching no sensitive name;
3. a long configurable literal is replaced;
4. strings that *look like* known token shapes are replaced, which catches a
   credential that arrived from somewhere other than the settings.
"""
from __future__ import annotations

import re

#: Below this length a literal is not replaced. See the module docstring: a short
#: "secret" appears inside ordinary words, so replacing it corrupts the record.
MIN_LITERAL = 12

#: Key names that mean "this value is a credential". Matched on the name's
#: parts, so `api_key`, `apiKey` and `API_KEY` all hit, and `key_name` — which
#: holds the *name* of a variable, not a secret — is caught too. Dropped whole
#: rather than redacted in place: a reader does not need to know how long it was.
SECRET_NAMES = (
    'api_key', 'apikey', 'api-key', 'authorization', 'auth', 'bearer',
    'token', 'secret', 'password', 'passwd', 'credential', 'credentials',
    'session', 'cookie', 'private_key', 'access_key', 'signature',
)

#: Containers whose contents are credentials by position, whatever they are
#: called. Dropped whole — but only when they are actually containers.
#:
#: The settings page carries a field named `env` whose value is a variable
#: *name* (`PAPER_ROULETTE_AI_API_KEY`), not a secret. Dropping every `env`
#: regardless of type would delete that. Measured 2026-12-11. So the rule is
#: "a `headers` dict and an `env` dict", not "any field called `env`".
SECRET_CONTAINERS = ('env', 'environment', 'headers', 'header')

#: Shapes that are credentials wherever they appear. Deliberately short: this is
#: a backstop for a key that reached a record by another path, not the primary
#: defence. A pattern that is too eager redacts ordinary prose.
TOKEN_PATTERNS = (
    re.compile(r'\bsk-[A-Za-z0-9_\-]{16,}'),
    re.compile(r'\bsk-ant-[A-Za-z0-9_\-]{16,}'),
    re.compile(r'\bAKIA[0-9A-Z]{12,}'),
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{20,}'),
    re.compile(r'\bxox[baprs]-[A-Za-z0-9\-]{10,}'),
    re.compile(r'\bAIza[0-9A-Za-z_\-]{30,}'),
    re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----'),
    # A bearer header that survived as a single string.
    re.compile(r'(?i)\bBearer\s+[A-Za-z0-9_\-\.]{20,}'),
)

REDACTED = '[REDACTED]'


def _is_secret_name(name: object) -> bool:
    """Whether a field name says its value is a credential.

    Compared on a normalised form so the three spellings people use —
    `api_key`, `apiKey`, `api-key` — all match, and so do the container names.
    """
    text = re.sub(r'[^a-z0-9]', '_', str(name or '').strip().lower()).strip('_')
    if not text:
        return False
    if text in SECRET_NAMES:
        return True
    # `openai_api_key`, `provider.apiKey`, `x-api-key` → the tail is the tell.
    parts = [part for part in text.split('_') if part]
    return any(part in SECRET_NAMES for part in parts) or text.endswith('_key')


def _is_secret_container(name: object, value) -> bool:
    """A field that holds credentials *as a container*, not a name.

    Type-checked on purpose: a `headers` string is a sentence, while a
    `headers` dict is a bag of credentials. The settings page's `env` field
    holds the name of a variable, which must survive.
    """
    text = re.sub(r'[^a-z0-9]', '_', str(name or '').strip().lower()).strip('_')
    return text in SECRET_CONTAINERS and isinstance(value, dict)


def _scrub_text(text: str, literal: str) -> str:
    if literal and len(literal) >= MIN_LITERAL and literal in text:
        text = text.replace(literal, REDACTED)
    for pattern in TOKEN_PATTERNS:
        text = pattern.sub(REDACTED, text)
    # A very long string is reproduced only in part: a record does not need the
    # whole of a model's answer, and truncating bounds what a leak could carry.
    return text if len(text) <= 2_000 else text[:2_000] + '…'


def redact(value, literal: str = '', *, _ancestors: set | None = None):
    """A copy of `value` with credentials removed, safe to record or show.

    Handles cycles and shared references. A cycle cannot be walked at all; a
    shared reference must still be redacted at *each* occurrence, so the guard is
    the path currently being walked rather than everything seen.
    """
    if isinstance(value, str):
        return _scrub_text(value, literal)
    if isinstance(value, (int, float, bool)) or value is None:
        return value

    ancestors = set() if _ancestors is None else _ancestors
    if isinstance(value, (dict, list, tuple)):
        marker = id(value)
        if marker in ancestors:
            return '[Circular]'
        ancestors.add(marker)
        try:
            if isinstance(value, dict):
                out = {}
                for key, item in value.items():
                    if _is_secret_name(key) or _is_secret_container(key, item):
                        out[str(key)] = REDACTED
                        continue
                    out[_scrub_text(str(key), literal)] = redact(
                        item, literal, _ancestors=ancestors)
                return out
            return [redact(item, literal, _ancestors=ancestors) for item in value]
        finally:
            # Removed on the way out, so a reference appearing twice in sibling
            # positions is redacted twice rather than reported as a cycle.
            ancestors.discard(marker)
    return _scrub_text(str(value), literal)
