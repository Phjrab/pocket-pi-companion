"""Separate Usagi's displayed meaning from spoken vocalizations.

No translation or fabricated fallback: malformed replies fail before TTS.
Other characters retain the existing full-text speech path.
"""
import re


# Restrict shape only. The model still generates the complete meaning.
USAGI_REPLY_GRAMMAR = r"""
root ::= calls " (" first tail* ")"
calls ::= call (separator call){0,3} punctuation?
call ::= "야하" | "우라"
separator ::= " " | ", " | "! " | "? " | "… "
punctuation ::= "!" | "?" | "." | "…"
first ::= [^()（）\x00-\x20\x7F-\x9F\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000]
tail ::= first | " "
""".strip()


def speech_text(character, reply):
    if character != 'usagi':
        return reply
    if not isinstance(reply, str):
        raise ValueError('Usagi reply must be text')
    # One pair only; reject trailing text, nesting and mixed/full-width brackets.
    match = re.fullmatch(r'\s*([^()（）]+?)\s*\(([^()（）]+)\)\s*', reply)
    if not match or not match[2].strip():
        raise ValueError('Usagi needs vocalizations followed by one parenthesized meaning')
    vocal = match[1].strip()
    # Allow the configured short calls, not arbitrary prose outside parentheses.
    residue = re.sub(r'야하|우라', '', vocal)
    if not vocal or len(vocal) > 48 or re.sub(r'[\s!?,.~…！？、。·-]', '', residue):
        raise ValueError('Usagi vocalization prefix is invalid')
    if not re.search(r'야하|우라', vocal):
        raise ValueError('Usagi vocalization prefix is empty')
    return vocal
