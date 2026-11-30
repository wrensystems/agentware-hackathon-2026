"""Citation matching tolerates trivial URL variants (found in a live run: fetched apex, cited www)."""
from habitat.responsibilities.vault_steward.verify import _norm_url


def test_the_same_page_is_the_same_citation():
    fetched = _norm_url("https://iana.org/assignments/special-use-domain-names")
    for cited in ("https://www.iana.org/assignments/special-use-domain-names",
                  "http://iana.org/assignments/special-use-domain-names/",
                  "https://IANA.org/assignments/special-use-domain-names#section"):
        assert _norm_url(cited) == fetched


def test_a_different_page_is_not():
    assert _norm_url("https://iana.org/assignments/other") != _norm_url("https://iana.org/assignments/special-use-domain-names")
    assert _norm_url("https://example.org/a?x=1") != _norm_url("https://example.org/a?x=2")
