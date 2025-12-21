import pytest

import regex as re

from cmd_shell import util

test_data = [
    ("*.txt", {}, r".*\.txt"),
    ("*txt", {"greedy":False}, r".*?txt"),
    ("[!z]", {}, r"[^z]"),
]

@pytest.mark.parametrize(
    "pattern,kwds,re_str", test_data
)
def test_pattern_translation(pattern, kwds, re_str):

    re_pattern_str = util.pattern_to_re(pattern, **kwds)

    assert re_pattern_str == re_str

test_data = [
    # greedy stuff
    ("*.txt", {"match_end":True}, "hello.txt", "hello.txt"),
    (
        ".*.json",
        {"match_end":True, "from_end":True, "greedy":False},
        "part.yo.dred.json",
        ".dred.json",
    ),
    (".*.json", {"match_end":True, "greedy":True}, "part.yo.dred.json", ".yo.dred.json"),
    ("*dred", {"match_start":True, "greedy":False}, "yo-dred_ze-dred", "yo-dred"),
    # ?
    ("yo?", {"match_end":True}, "dred.you", "you"),
    ("j?l", {}, "hjklm", "jkl"),
    # [groups]
    ("[_.]json", {}, "hello_json.dred", "_json"),
    ("[!_]json", {}, "hello_json-jsonyoyo", "-json"),
]

@pytest.mark.parametrize(
    "pattern,kwds,input_str,expected_match",
    test_data
)
def test_pattern_match(pattern, kwds, input_str, expected_match):

    re_pattern_str = util.pattern_to_re(pattern, **kwds)

    match = re.search(re_pattern_str, input_str)
    assert match is not None

    matched_string = match.group(0)

    print(re_pattern_str)
    assert matched_string == expected_match

test_data = [
    # trimming from the end are the hardest ones
    ("file.txt.tpl", ".*", False, "r", "file.txt"),
    ("file.txt.tpl", ".*", True, "r", "file"),
    # and from the start
    ("dred/maluco/yoyo", "*/", True, "l", "yoyo"),
    ("dred/maluco/yoyo", "*/", False, "l", "maluco/yoyo"),
    # weird cases
    ("hello", "dred", False, "l", "hello"),
]

@pytest.mark.parametrize(
    "value,pattern,max,which,expected",
    test_data
)
def test_trim(value: str, pattern: str, max: bool, which: str, expected: str):

    trimmer = getattr(util, f"trim_{which}")

    result = trimmer(value, pattern, max=max)

    assert result == expected


