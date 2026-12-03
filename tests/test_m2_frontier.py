import pytest
from tld import utils
from yarl import URL

from evidence_atlas.frontier import SeedScope


def test_missing_local_public_suffix_data_never_triggers_a_download(monkeypatch):
    def missing_snapshot(*args, **kwargs):
        raise FileNotFoundError("Fixture removed the offline suffix snapshot")

    def reject_upstream_update(*args, **kwargs):
        pytest.fail("Missing local PSL data triggered an upstream update")

    monkeypatch.setattr(utils, "tld_names", {})
    monkeypatch.setattr(utils, "codecs_open", missing_snapshot)
    monkeypatch.setattr(
        utils.BaseTLDSourceParser, "update_tld_names", reject_upstream_update
    )

    seed = URL("https://wetlands-psl-test.example.co.uk/seed")
    sibling = URL("https://other-psl-test.example.co.uk/reading")
    scope = SeedScope([seed], "same-domain")

    assert scope.admits(seed)
    assert not scope.admits(sibling)


def test_h2_seeds_only_scope_admits_only_seed_origins() -> None:
    seed = URL("https://www.atlas-fixture.co.uk/research")
    scope = SeedScope([seed], "seeds-only")

    assert scope.admits(seed)
    assert scope.admits(URL("https://www.atlas-fixture.co.uk/other"))
    assert not scope.admits(URL("https://cdn.atlas-fixture.co.uk/research"))
    assert not scope.admits(URL("https://atlas-fixture.co.uk/research"))
    assert not scope.admits(URL("https://www.atlas-fixture.co.uk:8443/research"))


def test_h2_seeds_only_admits_the_https_upgrade_of_an_http_seed() -> None:
    scope = SeedScope([URL("http://www.atlas-fixture.co.uk/research")], "seeds-only")

    assert scope.admits(URL("https://www.atlas-fixture.co.uk/research"))
    assert not scope.admits(URL("https://cdn.atlas-fixture.co.uk/research"))


def test_same_domain_scope_still_admits_sibling_subdomains() -> None:
    scope = SeedScope([URL("https://www.atlas-fixture.co.uk/research")], "same-domain")

    assert scope.admits(URL("https://cdn.atlas-fixture.co.uk/research"))


def test_a7_same_origin_admits_the_https_upgrade_of_an_http_seed() -> None:
    scope = SeedScope([URL("http://www.atlas-fixture.co.uk/research")], "same-origin")

    assert scope.admits(URL("https://www.atlas-fixture.co.uk/research"))
    assert not scope.admits(URL("https://www.atlas-fixture.co.uk:8443/research"))
    assert not scope.admits(URL("https://cdn.atlas-fixture.co.uk/research"))


@pytest.mark.parametrize("mode", ["same-origin", "seeds-only"])
def test_review_only_a_port_80_http_seed_upgrades_to_https(mode) -> None:
    custom = SeedScope([URL("http://h.test:8080/research")], mode)
    default = SeedScope([URL("http://h.test/research")], mode)

    assert not custom.admits(URL("https://h.test/research"))
    assert custom.admits(URL("http://h.test:8080/other"))
    assert default.admits(URL("https://h.test/research"))


def test_loading_the_suffix_list_hides_the_codecs_open_deprecation(monkeypatch):
    # tld 0.13.2 loads its bundled list with codecs.open, which Python 3.14 deprecates.
    # Under -W error that warning made every registrable-domain lookup fail.
    import warnings

    import tld.utils

    from evidence_atlas import frontier

    real_open = tld.utils.codecs_open

    def deprecated_open(*args, **kwargs):
        warnings.warn(
            "codecs.open() is deprecated. Use open() instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return real_open(*args, **kwargs)

    monkeypatch.setattr(tld.utils, "codecs_open", deprecated_open)
    monkeypatch.setattr(tld.utils, "tld_names", {})
    frontier._registrable.cache_clear()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert frontier._registrable("www.example.co.uk") == "example.co.uk"
    frontier._registrable.cache_clear()
