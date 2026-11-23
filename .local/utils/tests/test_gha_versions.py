from scripts.gha_versions import newer, process, version

SHA_OLD, SHA_V4, SHA_V5, SHA_V5_FULL, SHA_MAIN = (c * 40 for c in "abcde")
REFS = {
    "v4": SHA_V4,
    "v4.1.0": SHA_OLD,
    "v5": SHA_V5,
    "v5.0.1": SHA_V5_FULL,
    "main": SHA_MAIN,
}

WORKFLOW = f"""jobs:
  build:
    steps:
      - uses: actions/checkout@v4
      - uses: "actions/checkout@v4.1.0"
      - uses: actions/checkout@{SHA_OLD} # v4.1.0 keep this note
      - uses: actions/checkout@main
      - uses: ./local-action
      - uses: org/repo/sub/path@v5  # already latest
      - uses: actions/checkout@{SHA_MAIN} # main
"""


def test_version_and_newer() -> None:
    assert version("v4.1.0") == (4, 1, 0)
    assert version("main") is None
    assert newer("v4", REFS) == "v5"
    assert newer("v4.1.0", REFS) == "v5.0.1"
    assert newer("v5", REFS) is None
    assert newer("v5.0", REFS) is None  # v5.0.1 is within v5.0
    assert newer("v4.1", REFS) == "v5.0.1"  # no v5.0 tag, so use the full one


def test_check_reports_without_changes() -> None:
    remotes = {"actions/checkout": REFS, "org/repo": REFS}
    text, report, changes, outdated = process(
        WORKFLOW, remotes, update=False, pin=False
    )
    assert text == WORKFLOW
    assert changes == []
    assert outdated == 3
    assert report == [
        "4: actions/checkout@v4  outdated -> v5",
        "5: actions/checkout@v4.1.0  outdated -> v5.0.1",
        "6: actions/checkout@v4.1.0  outdated -> v5.0.1",
        "7: actions/checkout@main  not a version tag",
        "9: org/repo/sub/path@v5  up to date",
        "10: actions/checkout@main  not a version tag",
    ]


def test_update() -> None:
    remotes = {"actions/checkout": REFS, "org/repo": REFS}
    text, _, changes, _ = process(WORKFLOW, remotes, update=True, pin=False)
    assert "- uses: actions/checkout@v5\n" in text
    assert '- uses: "actions/checkout@v5.0.1"\n' in text
    assert f"- uses: actions/checkout@{SHA_V5_FULL} # v5.0.1 keep this note\n" in text
    assert "- uses: actions/checkout@main\n" in text
    assert "- uses: org/repo/sub/path@v5  # already latest\n" in text
    assert changes == [
        "4: actions/checkout  v4 -> v5",
        "5: actions/checkout  v4.1.0 -> v5.0.1",
        f"6: actions/checkout  {SHA_OLD[:12]} # v4.1.0 -> {SHA_V5_FULL[:12]} # v5.0.1",
    ]


def test_pin() -> None:
    remotes = {"actions/checkout": REFS, "org/repo": REFS}
    text, _, _, _ = process(WORKFLOW, remotes, update=False, pin=True)
    assert f"- uses: actions/checkout@{SHA_V4} # v4\n" in text
    assert f'- uses: "actions/checkout@{SHA_OLD}" # v4.1.0\n' in text
    assert f"- uses: actions/checkout@{SHA_OLD} # v4.1.0 keep this note\n" in text
    assert f"- uses: actions/checkout@{SHA_MAIN} # main\n" in text
    assert "- uses: ./local-action\n" in text
    assert f"- uses: org/repo/sub/path@{SHA_V5} # v5 # already latest\n" in text
    assert f"- uses: actions/checkout@{SHA_MAIN} # main\n" in text  # pinned: left alone
