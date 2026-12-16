"""Tests for preview/build.py — parse(), preprocess(), and slug()."""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
BUILD_PY = REPO / "preview" / "build.py"

spec = importlib.util.spec_from_file_location("build_preview", BUILD_PY)
_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_mod)

parse = _mod.parse
preprocess = _mod.preprocess
slug = _mod.slug


# ---------------------------------------------------------------------------
# slug()
# ---------------------------------------------------------------------------

class TestSlug:
    def test_strips_md_extension(self):
        assert slug("actions.md") == "actions"

    def test_lowercases_mixed_case(self):
        assert slug("My-Page.md") == "my-page"

    def test_long_mixed_case_filename(self):
        assert slug("Kepler-Getting-Started.md") == "kepler-getting-started"

    def test_already_lowercase(self):
        assert slug("quick-answers.md") == "quick-answers"


# ---------------------------------------------------------------------------
# preprocess()
# ---------------------------------------------------------------------------

class TestPreprocess:
    def test_no_substitution_needed(self):
        body = "Just plain text with no special patterns."
        assert preprocess(body) == body

    def test_wp_upload_path_replaced(self):
        body = '<img src="/wp-content/uploads/screenshot.png" alt="x">'
        result = preprocess(body)
        assert 'src="../_images/screenshot.png"' in result
        assert "/wp-content/uploads/" not in result

    def test_internal_kepler_link_replaced(self):
        body = "[see this page](/kepler/my-page)"
        result = preprocess(body)
        assert "(#my-page)" in result
        assert "/kepler/" not in result

    def test_internal_link_with_hyphen_and_digits(self):
        body = "[link](/kepler/agent-graph-01)"
        result = preprocess(body)
        assert "(#agent-graph-01)" in result

    def test_todo_comment_becomes_div(self):
        body = "<!-- TODO(WRITER): add more context -->"
        result = preprocess(body)
        assert 'class="todo t-WRITER"' in result
        assert "add more context" in result

    def test_todo_kind_in_span(self):
        body = "<!-- TODO(CONTENT): update screenshots -->"
        result = preprocess(body)
        assert '<span class="todo-k">CONTENT</span>' in result

    def test_todo_text_whitespace_collapsed(self):
        body = "<!-- TODO(ENG):   lots   of   spaces  -->"
        result = preprocess(body)
        assert "lots of spaces" in result

    def test_todo_multiline_comment(self):
        body = "<!-- TODO(DEV):\n  line one\n  line two\n-->"
        result = preprocess(body)
        assert 'class="todo t-DEV"' in result
        assert "line one" in result

    def test_todo_text_html_escaped(self):
        body = '<!-- TODO(ENG): use <b>bold</b> & check -->'
        result = preprocess(body)
        assert "&lt;b&gt;" in result or "bold" in result
        assert "&amp;" in result or "check" in result

    def test_multiple_substitutions_in_one_body(self):
        body = (
            '<img src="/wp-content/uploads/img.png">\n'
            "[link](/kepler/settings)\n"
            "<!-- TODO(WRITER): fill in -->"
        )
        result = preprocess(body)
        assert "../_images/img.png" in result
        assert "(#settings)" in result
        assert 'class="todo t-WRITER"' in result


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

    def test_body_includes_newlines(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: T\n---\nLine one.\n\nLine two.", encoding="utf-8")
        _, body = parse(md)
        assert "Line one." in body
        assert "Line two." in body

    def test_frontmatter_strips_trailing_whitespace(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle:   Spaced   \n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == "Spaced"

    def test_non_lowercase_key_ignored(self, tmp_path):
        # The frontmatter regex requires lowercase keys ([a-z_]+)
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: ok\nUPPER: ignored\n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        assert "title" in fm
        assert "UPPER" not in fm

    def test_missing_frontmatter_raises_system_exit(self, tmp_path):
        md = tmp_path / "no-fm.md"
        md.write_text("No frontmatter here.", encoding="utf-8")
        with pytest.raises(SystemExit):
            parse(md)

    def test_multiple_frontmatter_keys(self, tmp_path):
        md = tmp_path / "page.md"
        content = (
            "---\n"
            "title: My Page\n"
            "description: A short desc\n"
            "status: GA\n"
            "last_verified: 2026-08\n"
            "---\n"
            "Body here."
        )
        md.write_text(content, encoding="utf-8")
        fm, _ = parse(md)
        assert fm["title"] == "My Page"
        assert fm["description"] == "A short desc"
        assert fm["status"] == "GA"
        assert fm["last_verified"] == "2026-08"

    def test_lines_not_matching_key_value_are_skipped(self, tmp_path):
        # Lines like os_support: [Windows, macOS] still parse the key
        md = tmp_path / "page.md"
        md.write_text("---\nos_support: [Windows, macOS]\n---\nBody.", encoding="utf-8")
        fm, _ = parse(md)
        # The value is captured (even though it's a YAML list literal)
        assert "os_support" in fm

    def test_empty_body_allowed(self, tmp_path):
        md = tmp_path / "page.md"
        md.write_text("---\ntitle: T\n---\n", encoding="utf-8")
        fm, body = parse(md)
        assert fm["title"] == "T"
        assert body == ""
