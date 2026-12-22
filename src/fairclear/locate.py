"""Find where a finding's words sit in the original text, as line numbers.

Findings quote normalised text: curly quotes made straight, invisible characters
removed, and runs of spaces and wrapped lines joined. So words are matched back
against the original in a folded form that undoes all of that, keeping a map from
each folded character to where it came from. Matches are whole words, so "crypto"
isn't found inside "cryptography".
"""

from fairclear.detectors import _LOOKALIKES


def _fold(text: str) -> tuple[str, list[int]]:
    """Lower case, look-alikes replaced, invisible characters dropped and every run of
    whitespace (line breaks included) made one space. positions[i] is where folded[i]
    came from in text."""
    chars: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(text):
        for piece in char.translate(_LOOKALIKES).casefold():
            if piece.isspace():
                if not chars or chars[-1] == " ":
                    continue
                piece = " "
            chars.append(piece)
            positions.append(index)
    if chars and chars[-1] == " ":
        chars.pop()
        positions.pop()
    return "".join(chars), positions


def _starts(wanted: str, folded: str, whole_words: bool = True) -> list[int]:
    """Where wanted appears in folded: as whole words (or anywhere, if it never does),
    or with whole_words=False simply anywhere."""
    anywhere = []
    whole = []
    start = folded.find(wanted)
    while start != -1:
        end = start + len(wanted)
        anywhere.append(start)
        clean_start = not (wanted[0].isalnum() and start > 0 and folded[start - 1].isalnum())
        clean_end = not (wanted[-1].isalnum() and end < len(folded) and folded[end].isalnum())
        if clean_start and clean_end:
            whole.append(start)
        start = folded.find(wanted, start + 1)
    return (whole or anywhere) if whole_words else anywhere


def occurrence(words: str, text: str, start: int) -> int:
    """Which occurrence of the words, counting from 0, is the one at text[start:]: the
    number of times they appear anywhere before it, whole words or not, because a
    check's own match needn't be whole words. locate(words, text, nth,
    whole_words=False) finds it again, also in a less normalised copy of the text."""
    wanted, _ = _fold(words)
    if not wanted:
        return 0
    folded, _ = _fold(text)
    before = len(_fold(text[:start])[0])
    return sum(1 for found in _starts(wanted, folded, whole_words=False) if found < before)


def _line_of(text: str, index: int) -> int:
    """The 1-based line that text[index] is on. "\\r\\n", "\\n" and "\\r" all end a line."""
    before = text[:index]
    return before.count("\n") + before.count("\r") - before.count("\r\n") + 1


def locate(
    words: str | None, text: str, nth: int = 0, whole_words: bool = True
) -> tuple[int, int] | None:
    """The first and last line of the nth occurrence (from 0) of the words in the text,
    or None when they can't be found. Occurrences are whole words unless the words never
    appear that way, or whole_words is False. Falls back to the last occurrence when
    there are fewer than nth + 1."""
    if not words:
        return None
    wanted, _ = _fold(words)
    if not wanted:
        return None
    folded, positions = _fold(text)
    starts = _starts(wanted, folded, whole_words)
    if not starts:
        return None
    start = starts[min(nth, len(starts) - 1)]
    end = start + len(wanted) - 1
    return _line_of(text, positions[start]), _line_of(text, positions[end])
