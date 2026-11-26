"""Turn common authored math notation into provider-independent VI/EN narration."""
import re


MATH_SPEECH_VERSION = "math-speech-v2"
_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾ⁿⁱ"
_SUP_TRANSLATION = str.maketrans(_SUPERSCRIPTS, "0123456789+-()ni")
_TOKEN = (
    r"\\(?:dfrac|tfrac|frac|sqrt|times|cdot|div|pm|leq|geq|neq|le|ge|ne|pi|theta|alpha|beta|infty)(?![A-Za-z])"
    rf"|(?<![A-Za-z])[A-Za-z]+(?=[{_SUPERSCRIPTS}^]|<sup>)"
    r"|(?<![A-Za-z])(?:mm|cm|km|mg|kg|ms|[A-Za-z])(?![A-Za-z])"
    r"|\d+(?:[.,]\d+)?|[αβθπ∞]"
    rf"|[{_SUPERSCRIPTS}]+|<=|>=|!=|[+−\-*/×·÷=<>≤≥≠±√^%(){{}}\[\]]"
)
_TOKENS = re.compile(_TOKEN)
_FORMULAS = re.compile(rf"(?:{_TOKEN})(?:[ \t]*(?:{_TOKEN}))*")
_FUNCTIONS = frozenset("fghFGH")
_MARKER = re.compile(
    rf"[{_SUPERSCRIPTS}^+−*/×·÷=<>≤≥≠±√%]|\\[a-z]+"
    r"|(?<=\w)\s*-\s*(?=\w)|(?<!\w)-\s*\d|\b[fghFGH]\s*\("
)
_PROTECTED = re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b\d{1,4}([/-])\d{1,2}\1\d{1,4}\b")

_OPERATORS = {
    "+": ("plus", "cộng"), "-": ("minus", "trừ"), "−": ("minus", "trừ"),
    "*": ("times", "nhân"), "×": ("times", "nhân"), "·": ("times", "nhân"),
    "/": ("over", "trên"), "÷": ("divided by", "chia cho"),
    "=": ("equals", "bằng"), "<": ("less than", "nhỏ hơn"),
    ">": ("greater than", "lớn hơn"), "≤": ("less than or equal to", "nhỏ hơn hoặc bằng"),
    "≥": ("greater than or equal to", "lớn hơn hoặc bằng"),
    "≠": ("not equal to", "không bằng"), "±": ("plus or minus", "cộng trừ"),
    "%": ("percent", "phần trăm"),
}
_ALIASES = {
    "<=": "≤", ">=": "≥", "!=": "≠", r"\times": "×", r"\cdot": "·",
    r"\div": "÷", r"\pm": "±", r"\le": "≤", r"\leq": "≤",
    r"\ge": "≥", r"\geq": "≥", r"\ne": "≠", r"\neq": "≠",
    r"\pi": "π", r"\theta": "θ", r"\alpha": "α", r"\beta": "β", r"\infty": "∞",
}
_NAMES = {"π": ("pi", "pi"), "θ": ("theta", "theta"),
          "α": ("alpha", "alpha"), "β": ("beta", "beta"), "∞": ("infinity", "vô cực")}


class _Reader:
    def __init__(self, text, english):
        self.tokens = [_ALIASES.get(token, token) for token in _TOKENS.findall(text)]
        self.index = 0
        self.language = 0 if english else 1

    def word(self, english, vietnamese):
        return (english, vietnamese)[self.language]

    def peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def pop(self):
        token = self.peek()
        if token is None:
            raise ValueError("Missing math operand")
        self.index += 1
        return token

    def expression(self, closing=None, depth=0):
        if depth > 32:
            raise ValueError("Math nesting too deep")
        words = []
        operand = False
        while self.peek() is not None and self.peek() != closing:
            token = self.peek()
            if token in ("-", "−", "+") and not operand:
                words.append(self.atom(depth + 1))
                operand = True
            elif token in _OPERATORS:
                self.pop()
                if not operand or (token != "%" and self.peek() in (None, closing)):
                    raise ValueError("Missing math operand")
                words.append(_OPERATORS[token][self.language])
                operand = token == "%"
            else:
                words.append(self.atom(depth + 1))
                operand = True
        if closing:
            if self.pop() != closing:
                raise ValueError("Unbalanced math group")
        if not words:
            raise ValueError("Empty math expression")
        return " ".join(words)

    def argument(self, depth):
        if self.peek() == "{":
            self.pop()
            return self.expression("}", depth + 1)
        return self.atom(depth + 1, powers=False)

    def atom(self, depth, powers=True):
        if depth > 32:
            raise ValueError("Math nesting too deep")
        token = self.pop()
        function = False
        if token in ("(", "[", "{"):
            content = self.expression({"(": ")", "[": "]", "{": "}"}[token], depth + 1)
            result = (self.word("open parenthesis", "mở ngoặc") + " " + content
                      + " " + self.word("close parenthesis", "đóng ngoặc"))
        elif token in (r"\frac", r"\dfrac", r"\tfrac"):
            numerator = self.argument(depth)
            denominator = self.argument(depth)
            result = (self.word("fraction", "phân số") + " " + numerator + " "
                      + self.word("over", "trên") + " " + denominator + " "
                      + self.word("end fraction", "hết phân số"))
        elif token in (r"\sqrt", "√"):
            degree = None
            if self.peek() == "[":
                self.pop()
                degree = self.expression("]", depth + 1)
            root = (self.word("square root of", "căn bậc hai của") if degree is None else
                    self.word("cube root of", "căn bậc ba của") if degree == "3" else
                    self.word(f"root of degree {degree} of", f"căn bậc {degree} của"))
            result = root + " " + self.argument(depth) + " " + self.word("end root", "hết căn")
        elif token in ("-", "−", "+"):
            result = self.word("negative", "âm") if token != "+" else self.word("positive", "dương")
            result += " " + self.atom(depth + 1, powers=False)
        elif token in _OPERATORS or token in ("^", ")", "]", "}") or token[0] in _SUPERSCRIPTS:
            raise ValueError("Unexpected math token")
        else:
            result = _NAMES[token][self.language] if token in _NAMES else token
            if token in _FUNCTIONS and self.peek() == "(":
                function = True
                self.pop()
                start = self.index
                argument = self.expression(")", depth + 1)
                argument_tokens = self.tokens[start:self.index - 1]
                simple = (len(argument_tokens) == 1 or
                          (len(argument_tokens) == 2 and argument_tokens[0] in ("-", "−", "+")))
                if not simple:
                    argument = (self.word("open parenthesis", "mở ngoặc") + " " + argument
                                + " " + self.word("close parenthesis", "đóng ngoặc"))
                result += " " + self.word("of", "của") + " " + argument
        if powers and self.peek() is not None:
            token = self.peek()
            if token == "^" or token[0] in _SUPERSCRIPTS:
                if function:
                    result = (self.word("open parenthesis", "mở ngoặc") + " " + result
                              + " " + self.word("close parenthesis", "đóng ngoặc"))
                self.pop()
                start = self.index
                exponent = (self.argument(depth) if token == "^" else
                            _Reader(token.translate(_SUP_TRANSLATION), self.language == 0).expression())
                if exponent == "2":
                    result += " " + self.word("squared", "bình phương")
                elif exponent == "3":
                    result += " " + self.word("cubed", "lập phương")
                else:
                    # Keep compound exponents distinct from operations on the
                    # whole power: x^(n+1) must differ from x^n + 1.
                    if (token == "^" and self.tokens[start] == "{"
                            and any(t in _OPERATORS for t in self.tokens[start:self.index])):
                        exponent = (self.word("open parenthesis", "mở ngoặc") + " " + exponent
                                    + " " + self.word("close parenthesis", "đóng ngoặc"))
                    result += " " + self.word("to the power of", "mũ") + " " + exponent
        return result


def math_to_speech(text, language="vi"):
    """Convert math only; leave surrounding copy and protected URLs/dates intact."""
    english = str(language).lower().startswith("en")

    def convert(match):
        formula = match.group()
        if not _MARKER.search(formula):
            return formula
        try:
            return _Reader(formula, english).expression()
        except (ValueError, RecursionError):
            # Incomplete author input must not prevent preview/export.
            return formula

    def portion(value):
        value = re.sub(r"<sup>\s*([^<>]+?)\s*</sup>", r"^{\1}", value, flags=re.I)
        # Strip explicit TeX math delimiters, not currency prefixes.
        def unwrap(match):
            formula = next(group for group in match.groups() if group is not None)
            return formula if _FORMULAS.fullmatch(formula.strip()) else match.group()

        value = re.sub(r"\$\$(.+?)\$\$|\$(.+?)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]",
                       unwrap, value, flags=re.S)
        return _FORMULAS.sub(convert, value)

    result = []
    start = 0
    for match in _PROTECTED.finditer(text):
        result.extend((portion(text[start:match.start()]), match.group()))
        start = match.end()
    result.append(portion(text[start:]))
    return "".join(result)
