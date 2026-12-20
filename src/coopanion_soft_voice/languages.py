"""Target speech languages of the pinned native Qwen3-TTS engine (ABI v5).

The native library is driven by its own language names (`qt_synthesize`'s
`Params.lang`). The list below is the set verified by real synthesis on the
deployed 0.5.8 runtime: the same fixed reference voice reads all of them.
The native engine rejects anything else (e.g. 'Cantonese' is not a known name).
"""

DEFAULT_LANGUAGE = 'Chinese'

# (world/config value == native name, label shown to the user)
SPEECH_LANGUAGES = (
    ('Chinese', '中文'),
    ('English', 'English'),
    ('Japanese', '日本語'),
    ('Korean', '한국어'),
    ('German', 'Deutsch'),
    ('French', 'Français'),
    ('Spanish', 'Español'),
    ('Italian', 'Italiano'),
    ('Russian', 'Русский'),
    ('Portuguese', 'Português'),
)
NATIVE_LANGUAGES = tuple(name for name, _label in SPEECH_LANGUAGES)

# CJK languages are written without spaces and keep the established character
# budgets (32 chars per piece, 24 target). Space-delimited languages use word
# boundaries and a longer character budget for an equivalent spoken length.
CJK_LANGUAGES = ('Chinese', 'Japanese')
SPEECH_PIECE_LIMIT_WORDS = 60
SPEECH_PIECE_TARGET_WORDS = 40


def normalize_language(value):
    """Return the native name for a config value; anything unknown is rejected."""
    if value is None or value == '':
        return DEFAULT_LANGUAGE
    text = str(value).strip()
    lowered = text.lower()
    for name, label in SPEECH_LANGUAGES:
        if lowered in (name.lower(), label.lower()):
            return name
    raise ValueError('Unsupported speech language: ' + text)
