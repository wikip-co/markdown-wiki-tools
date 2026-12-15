from markdown_wiki_tools.refs import normalize_doi


def test_page_number_is_removed_only_for_oup_urls():
    doi = "10.1093/ced/llaf388"
    assert normalize_doi("https://academic.oup.com/ced/advance-article/doi/" + doi + "/8238406") == doi
    assert normalize_doi(doi + "/8238406") == doi + "/8238406"
