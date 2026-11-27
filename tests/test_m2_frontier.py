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
