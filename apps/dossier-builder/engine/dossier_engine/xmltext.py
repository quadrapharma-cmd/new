"""Text that XML can hold (Word files, eCTD XML): the characters XML 1.0 forbids removed — a Word file's footnote mark (\\x02) that
comes through in its PDF's text, a NUL from a damaged PDF, a lone surrogate. Tab, line feed and carriage return stay. python-docx
(lxml) refuses the others with «All strings must be XML compatible», which stopped a whole report for one character."""
import re

_BAD = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]')


def xml_safe(s):
    """s without the characters XML cannot hold; anything that is not a string as it is."""
    return _BAD.sub('', s) if isinstance(s, str) else s
