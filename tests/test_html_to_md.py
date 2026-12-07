"""Unit tests for HTML-to-Markdown problem statement conversion."""

from src.html_to_md import html_to_markdown


def test_converts_basic_problem_markup() -> None:
    raw_html = """
    <p>Given an array of integers <code>nums</code> and an integer <em>target</em>, return <strong>indices</strong>.</p>
    <pre>Input: nums = [2,7,11,15], target = 9
Output: [0,1]</pre>
    <ul>
      <li>2 &lt;= nums.length &lt;= 10<sup>4</sup></li>
      <li>See <a href="https://leetcode.com/problems/two-sum/">Two Sum</a></li>
    </ul>
    """
    md = html_to_markdown(raw_html)
    assert "Given an array of integers `nums` and an integer *target*, return **indices**." in md
    assert "```\nInput: nums = [2,7,11,15], target = 9\nOutput: [0,1]\n```" in md
    assert "- 2 <= nums.length <= 10^4" in md
    assert "- See [Two Sum](https://leetcode.com/problems/two-sum/)" in md


def test_handles_empty_html() -> None:
    assert html_to_markdown("") == ""
