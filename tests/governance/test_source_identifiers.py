"""Identifier-shaped tokens copied from a source are kept out of web egress (self-authored examples only)."""
from habitat.governance.egress import carries_identifier, identifier_tokens


def test_reference_codes_and_long_numbers_are_identifier_shaped():
    text = "Booking ref K8VD2M, order ZX-4417-Q9B, account 44102291, ticket T-100145, licence AB12-CD34."
    found = identifier_tokens(text)
    assert {"k8vd2m", "zx-4417-q9b", "44102291", "t-100145", "ab12-cd34"} <= found


def test_ordinary_terms_with_digits_are_not():
    text = ("COVID-19 and GPT-4 on BM25 with recall@10, published 2026-11-30 at 06:15:00, DOI 10.5555/abc.0001, "
            "arXiv 2611.04417, Python 3.11, ISO-8601, 80gsm A4 paper, 24.5p/kWh, room CR-01, 412 notebooks, H2O.")
    assert identifier_tokens(text) == set()


def test_a_query_carrying_a_source_identifier_is_detected_case_insensitively():
    ids = sorted(identifier_tokens("Your reference is K8VD2M."))
    assert carries_identifier("what is k8vd2m", ids)
    assert not carries_identifier("sparse retrieval for handwritten field notes", ids)
