import re
import unittest

from coopanion_soft_voice.languages import (NATIVE_LANGUAGES, normalize_language, SPEECH_LANGUAGES,
                                            SPEECH_PIECE_LIMIT_WORDS, SPEECH_PIECE_TARGET_WORDS)
from coopanion_soft_voice.speech_text import (complete_native_piece, model_speech_pieces,
                                              split_speech_text, split_words_text)


class LanguagesTests(unittest.TestCase):
    def test_supported_languages_are_the_verified_native_names(self):
        self.assertEqual(NATIVE_LANGUAGES, ('Chinese', 'English', 'Japanese', 'Korean', 'German',
                                            'French', 'Spanish', 'Italian', 'Russian', 'Portuguese'))
        self.assertEqual(len(set(NATIVE_LANGUAGES)), len(SPEECH_LANGUAGES))

    def test_normalize_accepts_native_name_label_and_code_and_rejects_unknown(self):
        self.assertEqual(normalize_language(None), 'Chinese')
        self.assertEqual(normalize_language(''), 'Chinese')
        self.assertEqual(normalize_language('English'), 'English')
        self.assertEqual(normalize_language('english'), 'English')
        self.assertEqual(normalize_language('日本語'), 'Japanese')
        self.assertEqual(normalize_language('한국어'), 'Korean')
        for bad in ('Cantonese', 'Klingon', 'zh', 42):
            with self.assertRaises(ValueError): normalize_language(bad)

    def test_english_full_stop_instead_of_chinese_stop(self):
        self.assertEqual(complete_native_piece('Hello there,', 'English'), 'Hello there.')
        self.assertEqual(complete_native_piece('Hello there', 'English'), 'Hello there.')
        self.assertEqual(complete_native_piece('Hello there!', 'English'), 'Hello there!')
        self.assertEqual(complete_native_piece('He said "hello,"', 'English'), 'He said "hello."')
        self.assertEqual(complete_native_piece('Hello there,', 'Korean'), 'Hello there.')
        # The Chinese path is untouched.
        self.assertEqual(complete_native_piece('Core 使用系统代理'), 'Core 使用系统代理。')
        self.assertEqual(complete_native_piece('没有标点的分段'), '没有标点的分段')


class WordSplitterTests(unittest.TestCase):
    TEXT = ('I am here with you, and I will stay as long as you need me. Take your time, there is no rush at all. '
            'When you are ready, we can read a book or just sit quietly together for a while. ')

    def test_never_cuts_inside_a_word_and_respects_the_limit(self):
        pieces = split_words_text(self.TEXT, 60, 40)
        self.assertGreater(len(pieces), 1)
        self.assertLessEqual(max(len(p) for p in pieces), 60)
        self.assertEqual(re.sub(r'\s+', ' ', ' '.join(pieces)).strip(), re.sub(r'\s+', ' ', self.TEXT).strip())
        words = re.sub(r'\s+', ' ', self.TEXT).strip().split(' ')
        vocab = set(re.findall(r"[A-Za-z]+", self.TEXT))
        for piece in pieces:
            for token in re.findall(r"[A-Za-z]+", piece):
                self.assertIn(token, vocab, 'a word was split in half: ' + token)
        self.assertEqual(' '.join(words), ' '.join(pieces))

    def test_sentence_boundaries_are_preferred(self):
        pieces = split_words_text('Hello there. How are you today? I am fine.', 60, 40)
        self.assertEqual(pieces, ['Hello there. How are you today? I am fine.'])

    def test_long_sentence_without_punctuation_still_bounded(self):
        pieces = split_words_text('word ' * 40, 40, 30)
        self.assertTrue(all(len(p) <= 40 for p in pieces))
        self.assertEqual(' '.join(pieces).split(), ['word'] * 40)

    def test_context_requested_through_model_language(self):
        class Model:
            language = 'English'
            speech_piece_limit = 32
            speech_piece_target = 24
        pieces = model_speech_pieces(Model(), self.TEXT)
        self.assertTrue(all(len(p) <= SPEECH_PIECE_LIMIT_WORDS for p in pieces))
        self.assertEqual(' '.join(pieces).split(), self.TEXT.split())
        # A Chinese model keeps the established splitter and budgets unchanged.
        Model.language = 'Chinese'
        chinese = '我在这里陪你呀，慢慢来，不着急。'
        self.assertEqual(model_speech_pieces(Model(), chinese), split_speech_text(chinese, 32, 24))

    def test_invalid_limits_are_rejected(self):
        for limit, target in [(0, None), (32, 33), (32, 0), (True, None)]:
            with self.assertRaises(ValueError): split_words_text('hello', limit, target)


if __name__ == '__main__':
    unittest.main()
