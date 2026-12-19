import io, re, sys, tokenize, pathlib

AR = re.compile(r'[\u0600-\u06FF]')

def parse_fstring(body: str, base: int = 0):
    """يرجّع (template, kwargs) من جسم f-string."""
    out = []
    kwargs = []
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch == '{':
            if i + 1 < n and body[i+1] == '{':
                out.append('{')
                i += 2
                continue
            depth = 1
            j = i + 1
            while j < n and depth:
                if body[j] == '{':
                    depth += 1
                elif body[j] == '}':
                    depth -= 1
                j += 1
            expr = body[i+1:j-1]
            out.append('{' + '__ARG__' + str(base + len(kwargs)) + '}')
            kwargs.append(expr.strip())
            i = j
            continue
        if ch == '}':
            if i + 1 < n and body[i+1] == '}':
                out.append('}')
                i += 2
                continue
            out.append('}')
            i += 1
            continue
        out.append(ch)
        i += 1
    return ''.join(out), kwargs

def build_arg(idx, expr):
    """يحوّل تعبير f-string لوسيط tf: (اسم، قيمة)."""
    spec = None
    conv = None
    # {x:.2f} أو {x!r}
    m = re.match(r'^(.*?)(![rsa])?(:.*)?$', expr, re.S)
    base, conv, spec = m.group(1), m.group(2), m.group(3)
    base = base.strip()
    name = 'v%d' % idx
    if conv and spec:
        value = 'format(%s, %r)%s' % (base, spec[1:], '')
        if conv == '!r':
            value = 'repr(%s)' % base
    elif spec:
        value = 'format(%s, %r)' % (base, spec[1:])
    elif conv == '!r':
        value = 'repr(%s)' % base
    elif conv == '!s':
        value = 'str(%s)' % base
    else:
        value = base
    return name, value

def transform(src: str) -> tuple[str, int]:
    tokens = list(tokenize.generate_tokens(io.StringIO(src).readline))
    lines = src.splitlines(keepends=True)
    # نجمّع التوكنز النصية المتجاورة (implicit concatenation)
    groups = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == tokenize.STRING and AR.search(tok.string):
            start = tok.start
            end = tok.end
            parts = [tok.string]
            j = i + 1
            while j < len(tokens):
                nxt = tokens[j]
                if nxt.type in (tokenize.NL, tokenize.COMMENT):
                    j += 1
                    continue
                if nxt.type == tokenize.STRING and nxt.start[0] == end[0] + 1 or (nxt.type == tokenize.STRING and nxt.start[0] == end[0]):
                    parts.append(nxt.string)
                    end = nxt.end
                    j += 1
                    continue
                break
            groups.append((start, end, parts))
            i = j
            continue
        i += 1
    if not groups:
        return src, 0

    # نطبّق من الآخر للأول عشان المواضع متتغيّرش
    text = src
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def pos(row, col):
        return offsets[row - 1] + col

    count = 0
    for start, end, parts in reversed(groups):
        line_start = text.rfind('\n', 0, pos(*start)) + 1
        line_end = text.find('\n', pos(*end))
        whole_line = text[line_start: line_end if line_end != -1 else len(text)]
        stripped = whole_line.strip()
        if stripped.startswith('logger.') or stripped.startswith('logging.') or stripped.startswith('log.'):
            continue
        if stripped.startswith('#'):
            continue
        # docstrings: السطر كله نص لوحده، واللي قبله بينتهي بنقطتين أو بداية الملف
        if stripped == whole_line.strip() and stripped[:1] in ('"', "'"):
            before = text[:line_start].rstrip()
            if (not before) or before.endswith(':') or before.endswith('"""') or before.endswith("'''"):
                continue
        template = ''
        kwargs = []
        has_f = False
        for part in parts:
            prefix = ''
            body = part
            while body and body[0] in 'fFrRbBuU':
                prefix += body[0]
                body = body[1:]
            if 'f' in prefix.lower():
                has_f = True
                inner, kws = parse_fstring(body[1:-1], len(kwargs))
                template += inner
                for offset, expr in enumerate(kws):
                    index = len(kwargs) + offset
                    name, value = build_arg(index, expr)
                    template = template.replace('__ARG__' + str(index), name)
                    kwargs.append((name, value))
            else:
                template += body[1:-1]
        if 'f' not in ''.join(p for p in parts).lower() and not has_f:
            call = 't(%r)' % template
        else:
            args = ', '.join('%s=%s' % (n, v) for n, v in kwargs)
            call = 'tf(%r%s)' % (template, (', ' + args) if args else '')
        a, b = pos(*start), pos(*end)
        text = text[:a] + call + text[b:]
        count += 1
    return text, count

if __name__ == '__main__':
    path = pathlib.Path(sys.argv[1])
    src = path.read_text()
    out, n = transform(src)
    path.write_text(out)
    print(path, 'replaced', n)
