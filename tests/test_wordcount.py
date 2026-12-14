from pathlib import Path

from wordcount import method_a, method_b

BT3 = "\x60" * 3
SAMPLE = "\n".join([
    "---", "title: x y z", "---", "# Title", "", "Alpha beta gamma.", "",
    BT3 + "python", "code here words", BT3, "", "~~~", "more code", "~~~", "",
    "| a | b |", "|---|---|", "| c | d |", "", "*Figure 1.1: caption words here*", "",
    "> **Prompt:** ignore these prompt words", "> and these", "",
    "<!-- wc:exclude-start -->", "production note words", "<!-- wc:exclude-end -->", "",
    "<!-- a comment -->", "", "## Questions", "", "What is it really?", "", "### Sub question", "", "hidden too", "",
    "## Next part", "", "Delta epsilon.", "",
    "One two three four five six seven eight.", "", "One two three four five six seven eight.", "",
    "[Previous](a.md) | [Next](b.md)", "",
])


def test_both_methods_exclude_non_narrative():
    a, stats = method_a(SAMPLE)
    b = method_b(SAMPLE)
    assert a == 3 + 2 + 8
    assert b == 13
    assert stats["code_blocks"] == 2 and stats["repeated_paragraphs"] == 1


def test_inline_code_and_links():
    text = "We call " + "\x60" + "verify_bridge()" + "\x60" + " in the [starter](http://x.y/z) now."
    assert method_a(text)[0] == method_b(text) == 6


def test_whole_examination_files_contribute_zero(tmp_path):
    """Whole examination files must contribute zero to both counters even with intro text outside markers,
    a renamed filename, or a deliberate copy of an answer."""
    exam_text = "\n".join([
        "# Part 2 examination: rebuild a small case from its raw inputs",
        "",
        "Introductory text sitting outside exclusion markers should still contribute zero words.",
        "",
        "<!-- wc:exclude-start part2-examination -->",
        "## Questions: learner packet",
        "Task text here.",
        "<!-- wc:exclude-end part2-examination -->",
        "",
        "Deliberate copy of an answer pasted after the exclusion marker: the deposit value is minus five hundred thousand.",
    ])
    renamed = tmp_path / "renamed_assessment_check.md"
    renamed.write_text(exam_text, encoding="utf-8")
    assert method_a(exam_text, path=renamed)[0] == 0
    assert method_b(exam_text, path=renamed) == 0

    yaml_exam = "\n".join([
        "---",
        "title: Independent check",
        "kind: examination",
        "---",
        "# Independent check",
        "",
        "Unmarked answer text copied into a renamed file.",
    ])
    renamed2 = tmp_path / "copied_check.md"
    renamed2.write_text(yaml_exam, encoding="utf-8")
    assert method_a(yaml_exam, path=renamed2)[0] == 0
    assert method_b(yaml_exam, path=renamed2) == 0

    # Verify real manuscript examination files count zero
    root = Path(__file__).resolve().parents[1]
    if (root / "manuscript").exists():
        for p in sorted((root / "manuscript").rglob("*examination*.md")):
            txt = p.read_text(encoding="utf-8")
            assert method_a(txt, path=p)[0] == 0, p
            assert method_b(txt, path=p) == 0, p
