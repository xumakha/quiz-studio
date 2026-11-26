"""Offline checks for bilingual math narration and the shared TTS/cache path."""
import asyncio
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from engine import Renderer, Settings
from math_speech import math_to_speech


class MathSpeechTests(unittest.TestCase):
    def test_function_question_reads_like_spoken_math(self):
        question = "If f(x) = 2x² - 3x + 1, what is f(-2)?"
        self.assertEqual(math_to_speech(question, "en"),
                         "If f of x equals 2 x squared minus 3 x plus 1, what is f of negative 2?")
        self.assertEqual(math_to_speech("Nếu f(x) = 2x² - 3x + 1, f(-2) bằng bao nhiêu?", "vi"),
                         "Nếu f của x bằng 2 x bình phương trừ 3 x cộng 1, f của âm 2 bằng bao nhiêu?")
        for language, expected in (("en", "f of x"), ("vi", "f của x")):
            self.assertEqual(math_to_speech("f(x)", language), expected)
        self.assertEqual(math_to_speech("f(-2)", "en"), "f of negative 2")
        self.assertEqual(math_to_speech("g(3)", "en"), "g of 3")
        self.assertEqual(math_to_speech("f(x + 1)", "en"),
                         "f of open parenthesis x plus 1 close parenthesis")
        self.assertEqual(math_to_speech("f(x)²", "en"),
                         "open parenthesis f of x close parenthesis squared")
        # Grouped products must retain their scope and must not become functions.
        self.assertEqual(math_to_speech("2(x + 1)²", "en"),
                         "2 open parenthesis x plus 1 close parenthesis squared")

    def test_powers_in_supported_author_formats(self):
        for text in ("x²", "x^2", "x^{2}", "x<sup>2</sup>", r"$x^{2}$", r"\(x^2\)"):
            with self.subTest(text=text):
                self.assertEqual(math_to_speech(text, "en"), "x squared")
                self.assertEqual(math_to_speech(text, "vi"), "x bình phương")
        for text in ("x³", "x^3", "x^{3}"):
            self.assertEqual(math_to_speech(text, "en"), "x cubed")
            self.assertEqual(math_to_speech(text, "vi"), "x lập phương")
        self.assertEqual(math_to_speech("x¹⁰ + y⁻²", "en"),
                         "x to the power of 10 plus y to the power of negative 2")
        self.assertEqual(math_to_speech("x^{n+1}", "vi"), "x mũ mở ngoặc n cộng 1 đóng ngoặc")
        self.assertEqual(math_to_speech("x^n + 1", "vi"), "x mũ n cộng 1")
        self.assertEqual(math_to_speech("12 ft²", "en"), "12 ft squared")
        self.assertEqual(math_to_speech("x^-2", "en"), "x to the power of negative 2")

    def test_equations_fractions_roots_and_comparisons(self):
        cases = [
            ("x² + y² = z²", "x squared plus y squared equals z squared",
             "x bình phương cộng y bình phương bằng z bình phương"),
            ("3 × 4 ÷ 2 − 1 = 5", "3 times 4 divided by 2 minus 1 equals 5",
             "3 nhân 4 chia cho 2 trừ 1 bằng 5"),
            ("1/2 ≤ x < 3", "1 over 2 less than or equal to x less than 3",
             "1 trên 2 nhỏ hơn hoặc bằng x nhỏ hơn 3"),
            (r"\frac{x^{2}+1}{\sqrt{9}}",
             "fraction x squared plus 1 over square root of 9 end root end fraction",
             "phân số x bình phương cộng 1 trên căn bậc hai của 9 hết căn hết phân số"),
            (r"\sqrt[3]{8}", "cube root of 8 end root", "căn bậc ba của 8 hết căn"),
            ("(x + 1)²", "open parenthesis x plus 1 close parenthesis squared",
             "mở ngoặc x cộng 1 đóng ngoặc bình phương"),
            ("25%", "25 percent", "25 phần trăm"),
        ]
        for text, english, vietnamese in cases:
            with self.subTest(text=text):
                self.assertEqual(math_to_speech(text, "en"), english)
                self.assertEqual(math_to_speech(text, "vi"), vietnamese)

    def test_surrounding_prose_pacing_urls_dates_and_incomplete_input(self):
        unchanged = [
            "Read / write — compare - choose | review; finish: next → done",
            "Use a well-known rule at https://example.com/x^2?a=1 on 19/11/2026.",
            "Email a+b@example.com. Meet at 12:30 on 2026-11-19.",
            "Điền : ", "Hello world!", "x^{", "x^{}", "x +", "√", "_ _ ___",
            "Pay $5 and $10 for the two books.",
        ]
        for text in unchanged:
            for language in ("vi", "en"):
                with self.subTest(text=text, language=language):
                    self.assertEqual(math_to_speech(text, language), text)
        self.assertEqual(math_to_speech("Find x². Then use y³!", "en"),
                         "Find x squared. Then use y cubed!")

    def test_language_matches_voice_tags_templates_and_studio_roles(self):
        cases = [
            (Settings(template="exam"), "If f(x) = 2x² - 3x + 1, what is f(-2)?",
             ["If f of x equals 2 x squared minus 3 x plus 1, what is f of negative 2?"], False),
            (Settings(), "x² [en]y³[/en]", ["x bình phương ", "y cubed"], False),
            (Settings(voice="google:vi", english_voice="google:en"), "x² [en]y³[/en]",
             ["x bình phương ", "y cubed"], False),
            (Settings(voice="local:adam"), "x²", ["x bình phương"], False),
            (Settings(voice="en-US-GuyNeural"), "x²", ["x squared"], False),
            (Settings(template="exam"), r"\frac{1}{2} + x²", ["fraction 1 over 2 end fraction plus x squared"], False),
            (Settings(template="tech"), "x²", ["x squared"], False),
            (Settings(voice_studio={"enabled": True, "main_language": "vi"}),
             "x² [en]y³[/en]", ["x bình phương ", "y cubed"], True),
            (Settings(voice_studio={"enabled": True, "main_language": "en"}),
             "x²", ["x squared"], True),
            (Settings(voice="voicestudio:dialogue_a", voice_studio={"enabled": True, "main_language": "vi"}),
             "x²", ["x squared"], True),
        ]
        for settings, text, expected, studio in cases:
            with self.subTest(settings=settings, text=text), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                renderer = Renderer(settings)

                async def audio(text, voice, path):
                    path.write_bytes(b"audio")

                with patch("preferences.BackgroundStore", return_value=SimpleNamespace(directory=root)), \
                     patch.object(renderer, "_synthesize_speech", new=AsyncMock(side_effect=audio)) as provider, \
                     patch.object(renderer, "_voice_studio_part", new=AsyncMock(side_effect=audio)) as local, \
                     patch.object(renderer, "run", side_effect=lambda args: Path(args[-1]).write_bytes(b"audio")):
                    asyncio.run(renderer.speech(text, root / "preview.wav", root))
                    # The same narration is reused by export without another TTS request.
                    asyncio.run(renderer.speech(text, root / "export.wav", root))
                    active, unused = (local, provider) if studio else (provider, local)
                    self.assertEqual([call.args[0] for call in active.call_args_list], expected)
                    unused.assert_not_called()
                    self.assertEqual((root / "preview.wav").read_bytes(), (root / "export.wav").read_bytes())

    def test_new_math_version_bypasses_previous_cached_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            renderer = Renderer(Settings())
            with patch("preferences.BackgroundStore", return_value=SimpleNamespace(directory=root)), \
                 patch.object(renderer, "_synthesize_speech", new=AsyncMock()) as provider, \
                 patch.object(renderer, "run", side_effect=lambda args: Path(args[-1]).write_bytes(b"audio")):
                with patch("math_speech.MATH_SPEECH_VERSION", "previous-version"):
                    asyncio.run(renderer.speech("x²", root / "old.wav", root))
                asyncio.run(renderer.speech("x²", root / "new.wav", root))
                self.assertEqual(provider.await_count, 2)
                self.assertEqual(len(list((root / "tts-cache").glob("*.wav"))), 2)


if __name__ == "__main__":
    unittest.main()
