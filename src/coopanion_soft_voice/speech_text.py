"""Bounded natural clauses for repeatedly conditioning a fixed reference voice."""
import re
from .languages import CJK_LANGUAGES, SPEECH_PIECE_LIMIT_WORDS, SPEECH_PIECE_TARGET_WORDS

_SENTENCE = re.compile(r'(?<=[。！？!?；;])')
_CLAUSE = re.compile(r'[，,：:。！？!?；;]|——|…{2,}')
# A sentence end in space-delimited writing is terminal punctuation followed by
# optional closing quotes/brackets and whitespace. Both lookbehinds are fixed width.
_WORD_SENTENCE = re.compile(r'(?<=[.!?…])\s+|(?<=[.!?…]["\'”’»)\]])\s+')
_WORD_SPACE = re.compile(r'\s+')
_WORD_CLAUSE = re.compile(r'[,;:，；：、—…]+')


def complete_native_piece(text, language='Chinese'):
    """Terminate independently conditioned clauses without changing spoken words.

    A dangling comma on a mixed-language clause can make the fixed-reference
    model continue generating after its text is exhausted. Completed sentences
    (including the approved short sample) remain byte-for-byte unchanged.
    The Chinese path is unchanged; other languages use their full stop.
    """
    chinese = language == 'Chinese'
    # Limit this remediation to the reproduced mixed-language failure. Keep
    # established Chinese-only phrase boundaries and their PCM unchanged.
    if chinese and not re.search(r'[A-Za-z]', text):
        return text
    value = text.rstrip()
    if not value:
        return value
    mark = '。' if chinese else '.'
    closing = '，,：:；;'
    stop = '。！？!?.…—'
    # A Latin sentence may end with a closing quote or bracket: judge the
    # punctuation inside it and append after the closing marks.
    core = value.rstrip('"\')]}」』”’»')
    end = core[-1] if core else value[-1]
    if end in closing:
        if core:
            return core[:-1] + mark + value[len(core):]
        return value[:-1] + mark
    if end not in stop:
        return value + mark
    return value


def split_speech_text(text, max_chars=60, target_chars=None):
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError('max_chars must be a positive integer')
    target = max_chars if target_chars is None else target_chars
    if type(target) is not int or not 1 <= target <= max_chars:
        raise ValueError('target_chars must be within the piece limit')
    pieces = []
    current = ''
    for sentence in _SENTENCE.split(text):
        if len(current) + len(sentence) > max_chars and current:
            pieces.append(current)
            current = ''
        while len(sentence) > max_chars:
            # Keep punctuation with its clause. Avoid cutting after a very short
            # opener if a useful boundary is available further into the sentence.
            boundaries = [m.end() for m in _CLAUSE.finditer(sentence[:max_chars])
                          if m.end() >= min(12, target)]
            cut = min(boundaries, key=lambda n: (abs(n-target), -n)) if boundaries else max_chars
            pieces.append(sentence[:cut])
            sentence = sentence[cut:]
        current += sentence
    if current:
        pieces.append(current)
    return [piece for piece in pieces if piece.strip()]


def split_words_text(text, max_chars=60, target_chars=None):
    """Split space-delimited writing at sentence, clause and word boundaries.

    Never cuts inside a word. Whitespace is normalised to single spaces, so the
    spoken words are exactly the original text's words in the same order.
    """
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError('max_chars must be a positive integer')
    target = max_chars if target_chars is None else target_chars
    if type(target) is not int or not 1 <= target <= max_chars:
        raise ValueError('target_chars must be within the piece limit')
    normalized = _WORD_SPACE.sub(' ', text).strip()
    if not normalized:
        return []
    pieces = []
    current = ''
    for sentence in _WORD_SENTENCE.split(normalized):
        sentence = sentence.strip()
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            pieces.append(current)
            current = ''
        while len(sentence) > max_chars:
            window = sentence[:max_chars]
            floor = min(12, target)
            punct = [m.end() for m in _WORD_CLAUSE.finditer(window) if m.end() >= floor]
            spaces = [m.start() for m in _WORD_SPACE.finditer(window) if m.start() >= floor]
            if punct:
                cut = min(punct, key=lambda n: (abs(n - target), -n))
            elif spaces:
                cut = min(spaces, key=lambda n: (abs(n - target), -n))
            else:
                cut = max_chars
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            current = (current + ' ' + sentence).strip() if current else sentence
    if current:
        pieces.append(current)
    return [piece for piece in pieces if piece.strip()]


def model_speech_pieces(model, text):
    language = getattr(model, 'language', 'Chinese')
    if not isinstance(language, str) or not language:
        language = 'Chinese'
    if language in CJK_LANGUAGES:
        return split_speech_text(text, getattr(model, 'speech_piece_limit', 60),
                                 getattr(model, 'speech_piece_target', None))
    return split_words_text(text, SPEECH_PIECE_LIMIT_WORDS, SPEECH_PIECE_TARGET_WORDS)
