"""Tests for scripts/build-llms.py — parse(), clean(), body_of(), write()."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO = Path(__file__).resolve().parent.parent
BUILD_LLMS_PY = REPO / "scripts" / "build-llms.py"

spec = importlib.util.spec_from_file_location("build_llms", BUILD_LLMS_PY)
_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_mod)

parse = _mod.parse
clean = _mod.clean
body_of = _mod.body_of
write = _mod.write


# ---------------------------------------------------------------------------
# parse()
# ---------------------------------------------------------------------------

class TestParse:
    def test_returns_frontmatter_dict_and_body(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: Hello\nstatus: GA\n---\nBody text.", encoding="utf-8")
        fm, body = parse(md)
        assert fm["title"] == "Hello"
        assert fm["status"] == "GA"
        assert body == "Body text."

    def test_double_quoted_value_stripped(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text(
            '---\ndescription: "A description: with colon"\n---\nBody.',
            encoding="utf-8",
        )
        fm, _ = parse(md)
        assert fm["description"] == "A description: with colon"

    def test_single_quoted_value_stripped(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text(
            "---\ntitle: 'Single quoted'\n---\nBody.",
            encoding="utf-8",
        )
        fm, _ = parse(md)
        assert fm["title"] == "Single quoted"

    def test_unquoted_value_unchanged(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: Plain value\n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == "Plain value"

    def test_mismatched_quotes_not_stripped(self, tmp_path):
        # Starts with " but ends with ' — should NOT be stripped
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: \"mismatch'\n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == "\"mismatch'"

    def test_single_char_value_not_stripped(self, tmp_path):
        # len(val) > 1 guard: a one-char value like '"' should not be stripped
        md = tmp_path / "page.md"
        md.write_text('---\ntitle: "\n---\nBody.', encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == '"'

    def test_missing_frontmatter_exits(self, tmp_path):
        md = tmp_path / "no-fm.md"
        md.write_text("No frontmatter here.", encoding="utf-8")
        with pytest.raises(SystemExit):
            parse(md)

    def test_non_lowercase_key_ignored(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: ok\nUPPER: ignored\n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert "title" in fm
        assert "UPPER" not in fm

    def test_frontmatter_strips_trailing_whitespace(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle:   Spaced   \n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == "Spaced"

    def test_multiple_full_fields_parsed(self, tmp_path):
        md = tmp_path / "page.md"
        content = (
            "---\n"
            "title: T\n"
            "product: Kepler\n"
            "feature: Core\n"
            "content_type: how-to\n"
            "audience: developer\n"
            "plan_required: all\n"
            "status: GA\n"
            "last_verified: 2026-08\n"
            "llms_include: true\n"
            "---\n"
            "Body."
        )
        md.write_text(content, encoding="utf-8")
        fm, body = parse(md)
        assert fm["product"] == "Kepler"
        assert fm["llms_include"] == "true"
        assert body == "Body."


# ---------------------------------------------------------------------------
# clean()
# ---------------------------------------------------------------------------

class TestClean:
    def test_removes_html_comment(self):
        body = "Before\n<!-- a comment -->\nAfter"
        result = clean(body)
        assert "a comment" not in result
        assert "Before" in result
        assert "After" in result

    def test_removes_multiline_html_comment(self):
        body = "Start\n<!-- multi\nline\ncomment -->\nEnd"
        result = clean(body)
        assert "multi" not in result
        assert "Start" in result
        assert "End" in result

    def test_removes_figure_tag(self):
        body = "Text\n<figure>caption here</figure>\nMore text"
        result = clean(body)
        assert "caption here" not in result
        assert "Text" in result
        assert "More text" in result

    def test_removes_figure_with_attributes(self):
        body = 'Text\n<figure style="text-align:center"><img></figure>\nEnd'
        result = clean(body)
        assert "<figure" not in result
        assert "Text" in result
        assert "End" in result

    def test_removes_figure_multiline(self):
        body = (
            "Intro\n"
            "<figure>\n"
            "  <img src='x.png'>\n"
            "  <figcaption>Caption</figcaption>\n"
            "</figure>\n"
            "Outro"
        )
        result = clean(body)
        assert "Caption" not in result
        assert "Intro" in result
        assert "Outro" in result

    def test_removes_kbd_at_start_of_body(self):
        body = "<kbd>Last updated: November 2026</kbd>\n\nContent here."
        result = clean(body)
        assert "<kbd>" not in result
        assert "Content here." in result

    def test_kbd_not_at_start_is_preserved(self):
        # The ^<kbd> pattern has no re.MULTILINE flag, so only matches at string start
        body = "Some intro text.\n<kbd>Not at start</kbd>\nMore."
        result = clean(body)
        assert "<kbd>Not at start</kbd>" in result

    def test_collapses_triple_newlines(self):
        body = "Para one.\n\n\n\nPara two."
        result = clean(body)
        assert "\n\n\n" not in result
        assert "Para one." in result
        assert "Para two." in result

    def test_strips_surrounding_whitespace(self):
        body = "  \n\nContent.\n\n  "
        result = clean(body)
        assert result == "Content."

    def test_plain_body_unchanged_except_strip(self):
        body = "Simple paragraph.\n\nAnother paragraph."
        result = clean(body)
        assert result == body

    def test_removes_comment_trailing_newline(self):
        body = "<!-- drop me -->\nKeep this."
        result = clean(body)
        assert result == "Keep this."


# ---------------------------------------------------------------------------
# body_of()
# ---------------------------------------------------------------------------

class TestBodyOf:
    def test_extracts_body_from_frontmatter(self):
        text = "---\ntitle: T\n---\nBody content."
        assert body_of(text) == "Body content."

    def test_text_without_frontmatter_returned_as_is(self):
        text = "No frontmatter here."
        assert body_of(text) == text

    def test_crlf_normalized_before_match(self):
        text = "---\r\ntitle: T\r\n---\r\nBody content."
        result = body_of(text)
        assert result == "Body content."

    def test_multiline_body_fully_captured(self):
        text = "---\ntitle: T\n---\nLine 1.\n\nLine 2.\n"
        result = body_of(text)
        assert "Line 1." in result
        assert "Line 2." in result

    def test_empty_body(self):
        text = "---\ntitle: T\n---\n"
        assert body_of(text) == ""

    def test_body_with_its_own_dashes(self):
        # Body that contains --- should still be captured fully
        text = "---\ntitle: T\n---\nContent with --- dashes ---."
        result = body_of(text)
        assert "Content with --- dashes ---." in result


# ---------------------------------------------------------------------------
# write()
# ---------------------------------------------------------------------------

class TestWrite:
    def test_file_created_with_content(self, tmp_path):
        out = tmp_path / "output.txt"
        write(out, "hello world")
        assert out.read_text(encoding="utf-8") == "hello world"

    def test_lf_line_endings_on_all_platforms(self, tmp_path):
        out = tmp_path / "output.txt"
        write(out, "line one\nline two\n")
        raw = out.read_bytes()
        assert b"\r\n" not in raw
        assert b"\n" in raw

    def test_overwrites_existing_file(self, tmp_path):
        out = tmp_path / "output.txt"
        out.write_text("old content", encoding="utf-8")
        write(out, "new content")
        assert out.read_text(encoding="utf-8") == "new content"

    def test_empty_string_creates_empty_file(self, tmp_path):
        out = tmp_path / "output.txt"
        write(out, "")
        assert out.read_bytes() == b""

    def test_unicode_content_preserved(self, tmp_path):
        out = tmp_path / "output.txt"
        write(out, "café — naïve")
        assert out.read_text(encoding="utf-8") == "café — naïve"
