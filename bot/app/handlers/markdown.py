"""
Converts standard Markdown (as produced by LLMs) to Telegram MarkdownV2.

Telegram MarkdownV2 rules:
  - All characters outside of special markdown constructs must have these
    escaped with a leading backslash:
    _ * [ ] ( ) ~ ` > # + - = | { } . !
  - Inside **bold**, *italic*, `code`, ```code block```, [text](url) —
    only the delimiter characters themselves are interpreted; everything
    else still needs escaping per Telegram's spec.

Strategy: parse the markdown into segments (code blocks, inline code,
bold, italic, links, plain text), escape each segment correctly for its
context, and reassemble.
"""
import re

# Characters that must be escaped in plain text and in most contexts
_ESCAPE_RE = re.compile(r'([_*\[\]()~`>#+\-=|{}.!\\])')


def _escape(text: str) -> str:
    """Escape all MarkdownV2 special characters in plain text."""
    return _ESCAPE_RE.sub(r'\\\1', text)


def md_to_tgv2(text: str) -> str:
    """
    Convert LLM markdown output to Telegram MarkdownV2.

    Handles:
      - ```lang\\ncode\\n``` fenced code blocks
      - `inline code`
      - **bold** and __bold__
      - *italic* and _italic_
      - [link text](url)
      - Plain text (escaped)
    """
    result: list[str] = []
    pos = 0
    length = len(text)

    while pos < length:
        # ── Fenced code block ─────────────────────────────────────────────
        m = re.match(r'```(\w*)\n?(.*?)```', text[pos:], re.DOTALL)
        if m:
            lang = m.group(1)  # noqa: F841 — ignored, Telegram doesn't support lang hints
            code = m.group(2)
            # Inside code blocks only ` and \ need escaping
            escaped_code = code.replace('\\', '\\\\').replace('`', '\\`')
            result.append(f'```\n{escaped_code}\n```')
            pos += m.end()
            continue

        # ── Inline code ───────────────────────────────────────────────────
        m = re.match(r'`([^`\n]+)`', text[pos:])
        if m:
            code = m.group(1).replace('\\', '\\\\').replace('`', '\\`')
            result.append(f'`{code}`')
            pos += m.end()
            continue

        # ── Bold **text** or __text__ ─────────────────────────────────────
        m = re.match(r'\*\*(.+?)\*\*|__(.+?)__', text[pos:], re.DOTALL)
        if m:
            inner = m.group(1) or m.group(2)
            result.append(f'*{_escape(inner)}*')
            pos += m.end()
            continue

        # ── Italic *text* or _text_ (not preceded by another * or _) ─────
        m = re.match(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)|(?<!_)_(?!_)(.+?)(?<!_)_(?!_)', text[pos:], re.DOTALL)
        if m:
            inner = m.group(1) or m.group(2)
            result.append(f'_{_escape(inner)}_')
            pos += m.end()
            continue

        # ── Markdown link [text](url) ─────────────────────────────────────
        m = re.match(r'\[([^\]]+)\]\(([^)]+)\)', text[pos:])
        if m:
            link_text = _escape(m.group(1))
            url = m.group(2).replace(')', '\\)')
            result.append(f'[{link_text}]({url})')
            pos += m.end()
            continue

        # ── Heading # ## ### → bold line ─────────────────────────────────
        m = re.match(r'^#{1,6}\s+(.+)$', text[pos:], re.MULTILINE)
        if m and text[pos] == '#':
            result.append(f'*{_escape(m.group(1))}*')
            pos += m.end()
            continue

        # ── Bullet list item - or * at start of line ──────────────────────
        m = re.match(r'^[ \t]*[-*]\s+(.+)$', text[pos:], re.MULTILINE)
        if m and text[pos:pos+1] in ('-', '*', ' ', '\t'):
            result.append(f'• {_escape(m.group(1))}')
            pos += m.end()
            continue

        # ── Plain character — escape and advance ──────────────────────────
        ch = text[pos]
        result.append(_escape(ch))
        pos += 1

    return ''.join(result)
