"""Matcher 单元测试。"""

from src.agent_tools.matcher import _keyword_score, _pattern_score


def test_keyword_score():
    query = "帮我查一下这个工程项目的概算执行情况，看看有没有超概算的风险"
    keywords = "超概算,概算,概算调整,投资失控,造价异常"
    score = _keyword_score(query, keywords)
    assert score >= 2, f"期望至少命中2个，实际{score}"


def test_pattern_score():
    query = "发票号码 12345678"
    patterns = [r"\d{8}"]
    score = _pattern_score(query, patterns)
    assert score == 2


if __name__ == "__main__":
    test_keyword_score()
    test_pattern_score()
    print("matcher 测试通过")
