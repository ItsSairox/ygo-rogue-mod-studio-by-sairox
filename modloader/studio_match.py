"""Finds a patch anchor in game source whatever its formatting (Studio 0.8, game 0.2.67).

Game 0.2.67 formats every file (Prettier 3 for JavaScript, black -l 88 for Python). The Studio's anchors were written
against the compact source of earlier versions. A match first tries the exact text; otherwise both texts are compared
in a normal form that leaves out what a formatter changes: whitespace, quote characters, parentheses, semicolons and
trailing commas. The changed part of a patch (what `new` adds or replaces in `old`) is then placed at the matching spot
of the formatted source, and in Python its lines get the indentation of the formatted code.
"""
import math
import re

DROPPED = set('()";\'')
QUOTES = set('"\'')
MODULE_PATH = re.compile(r'(?:\.\.?/)+(?:[\w-]+/)*(?=[\w-]+\.js\b)')
ARROW = re.compile(r'\(\s*([A-Za-z_$][\w$]*)\s*\)\s*=>')


def normalize(text):
    """(normal form, raw index of each of its characters)."""
    out, index = [], []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace() or ch in DROPPED:
            i += 1
            continue
        if ch == '.' and i and text[i - 1] in QUOTES:  # an import path: only the file name counts (0.2.67 folders)
            path = MODULE_PATH.match(text, i)
            if path:
                i = path.end()
                continue
        if ch == ',':
            j = i + 1
            while j < n and (text[j].isspace() or text[j] in QUOTES):
                j += 1
            if j < n and text[j] in ')]}':  # trailing comma
                i += 1
                continue
        out.append(ch.lower() if ch in 'ABCDEFX' and _in_hex(text, i) else ch)
        index.append(i)
        i += 1
    return ''.join(out), index


def _in_hex(text, i):
    j = i
    while j > 0 and (text[j - 1].isalnum()):
        j -= 1
    return text[j:j + 2].lower() == '0x' and j + 2 <= i


def find(source, old):
    """(start, end) of `old` in `source`, exact or in normal form; None if absent."""
    k = source.find(old)
    if k >= 0:
        return k, k + len(old)
    ns, si = normalize(source)
    no, _ = normalize(old)
    if not no:
        return None
    k = ns.find(no)
    if k < 0:
        return None
    return si[k], si[k + len(no) - 1] + 1


def contains(source, old):
    return find(source, old) is not None




def _word(ch):
    return ch.isalnum() or ch in '_$'


def _lead(line):
    return len(line) - len(line.lstrip(' '))


def _reindent(source, old, new, p, q, m_start, left, right, insert):
    """Python: the inserted lines get the formatted source's indentation. A line's depth relative to the anchor's first
    line is kept; one level of the patch (1 space in the compact sources before 0.2.67) becomes one level of the source.
    Returns (left, right, insert)."""
    ref_old = _lead(old.split('\n', 1)[0])
    ref_line = source.rfind('\n', 0, m_start) + 1
    ref_src = _lead(source[ref_line:])
    if ref_old and ref_src and ref_src % ref_old == 0:
        factor = ref_src // ref_old
    else:
        leads = [_lead(l) for t in (old, new) for l in t.split('\n') if l.strip()]
        factor = 1 if all(w % 4 == 0 for w in leads) else 4

    def col(c):
        return max(0, ref_src + (c - ref_old) * factor)

    first_full = last_full = False
    own = None
    ls_l = source.rfind('\n', 0, left) + 1
    pre = old[old.rfind('\n', 0, p) + 1:p]
    if source[ls_l:left].strip(' ') == '' and pre.strip(' ') == '':
        insert, left, first_full = pre + insert, ls_l, True
    ls_r = source.rfind('\n', 0, right) + 1
    code_r = ls_r + _lead(source[ls_r:])
    if left <= ls_r and right <= code_r and source[code_r:code_r + 1] not in ('', '\n'):
        j = q
        while j < len(old) and old[j] == ' ':
            j += 1
        insert += old[q:j]
        right, last_full = max(right, code_r), True
        if j == len(old) or old[j] == '\n':  # the anchor has no code there: the source's own indentation
            own = code_r - ls_r
    lines = insert.split('\n')
    last = len(lines) - 1
    for n, line in enumerate(lines):
        if n == 0 and not first_full:
            continue
        if not line.strip():
            lines[n] = (' ' * (col(len(line)) if own is None else own)) if n == last and last_full else ''
            continue
        lines[n] = ' ' * col(_lead(line)) + line.lstrip(' ')
    return left, right, '\n'.join(lines)


def _indent_unit(*texts):
    widths = [len(l) - len(l.lstrip(' ')) for t in texts for l in t.split('\n')[1:] if l.strip()]
    widths = [w for w in widths if w]
    if not widths:
        return 1
    g = 0
    for w in widths:
        g = math.gcd(g, w)
    return g or 1


def _boundary(source, sidx, old, oidx, pos, side):
    """Where raw position `pos` of `old` falls in `source`. sidx/oidx: raw indexes of the normal-form characters of the
    match in source and of old. side 'left': after the kept character before pos; 'right': before the kept one after."""
    before = [m for m, r in enumerate(oidx) if r < pos]
    if side == 'left':
        if not before:
            return sidx[0] - (oidx[0] - pos) if pos <= oidx[0] else sidx[0]
        m = before[-1]
        seg = old[oidx[m] + 1:pos]
        f = sidx[m] + 1
        need = [c for c in seg if c in DROPPED]
        while need and f < len(source):
            ch = source[f]
            if ch.isspace():
                f += 1
            elif ch == need[0] or (ch in QUOTES and need[0] in QUOTES):
                need.pop(0)
                f += 1
            elif ch == ',':
                f += 1
            else:
                break
        if seg[-1:] in (' ', '\t') and '\n' not in seg:  # keep the source's space between two words
            while f < len(source) and source[f] in ' \t':
                f += 1
        if '\n' in seg:
            tail = seg[seg.rfind('\n') + 1:]
            if tail.strip(' \t') == '':
                if tail:  # at the start of a line's code: after the formatted line's indentation
                    while f < len(source) and source[f].isspace():
                        f += 1
                else:  # at the start of a line, before its indentation
                    while f < len(source) and source[f] in ' \t':
                        f += 1
                    if f < len(source) and source[f] == '\n':
                        f += 1
        return f
    after = [m for m, r in enumerate(oidx) if r >= pos]
    if not after:
        return _boundary(source, sidx, old, oidx, pos, 'left')
    m = after[0]
    seg = old[pos:oidx[m]]
    f = sidx[m]
    need = [c for c in seg if c in DROPPED]
    while need and f > 0:
        ch = source[f - 1]
        if ch.isspace():
            f -= 1
        elif ch == need[-1] or (ch in QUOTES and need[-1] in QUOTES):
            need.pop()
            f -= 1
        else:
            break
    if seg[:1] in (' ', '\t') and '\n' not in seg:  # keep the source's space between two words
        while f > 0 and source[f - 1] in ' \t':
            f -= 1
    return f


def apply(source, old, new, python=False):
    """`source` with `new` in place of `old`, or None when `old` is not found."""
    done = _apply(source, old, new, python)
    return done and done[0]


def apply_all(source, old, new, python=False):
    """`source` with `new` in place of every `old` (none found: unchanged)."""
    start = 0
    while True:
        done = _apply(source, old, new, python, start)
        if not done:
            return source
        source, start = done


def _apply(source, old, new, python=False, start=0):
    """(changed source, raw index after the change), or None when `old` is not found at or after `start`."""
    k = source.find(old, start)
    if k >= 0 and not (python and new.count('\n') != old.count('\n') and k and source[k - 1] != '\n' and old[:1] != '\n'):
        return source[:k] + new + source[k + len(old):], k + len(new)
    ns, si = normalize(source)
    no, oi = normalize(old)
    if not no:
        return None
    first = next((n for n, r in enumerate(si) if r >= start), len(ns))
    m = ns.find(no, first)
    if m < 0:
        return None
    sidx = si[m:m + len(no)]
    p = 0
    while p < len(old) and p < len(new) and old[p] == new[p]:
        p += 1
    s = 0
    while s < len(old) - p and s < len(new) - p and old[-1 - s] == new[-1 - s]:
        s += 1
    # A change never starts or ends inside a word: "RENDER=4" -> "RENDER=104" replaces the whole number.
    while p > 0 and _word(old[p - 1]) and ((p < len(old) and _word(old[p])) or (p < len(new) and _word(new[p]))):
        p -= 1
    while s > 0 and _word(old[-s]) and ((s < len(old) and _word(old[-s - 1])) or (s < len(new) and _word(new[-s - 1]))):
        s -= 1
    # Quotes are not compared, so a kept source part never ends inside a string literal: the new text brings its own
    # quotes (the source may use the other kind, game 0.2.67 Prettier).
    def odd(part):
        return any(part.count(qc) % 2 for qc in QUOTES)
    while p > 0 and (odd(old[:p]) or old[p - 1] in QUOTES):
        p -= 1
    while s > 0 and (odd(old[len(old) - s:]) or old[-s] in QUOTES):
        s -= 1
    q = len(old) - s
    insert = new[p:len(new) - s]
    left = _boundary(source, sidx, old, oi, p, 'left')
    right = left if q == p else max(left, _boundary(source, sidx, old, oi, q, 'right'))
    if python and '\n' in insert:
        left, right, insert = _reindent(source, old, new, p, q, si[m], left, right, insert)
    end = si[m + len(no) - 1] + 1
    return source[:left] + insert + source[right:], max(left + len(insert), end + len(insert) - (right - left))
