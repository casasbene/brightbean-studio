"""Source references must not require an internally published PlatformPost."""

from types import SimpleNamespace

import pytest

from apps.inbox.post_context import source_post_reference


def message(extra=None, related=None):
    return SimpleNamespace(
        extra=extra,
        related_post_id=1 if related else None,
        related_post=related,
        social_account_id="account-a",
        workspace_id="workspace-a",
    )


@pytest.mark.parametrize(
    "extra,expected",
    [
        ({"post_id": "native-1", "stored_post_id": "stored-1"}, "native-1"),
        ({"stored_post_id": "stored-1"}, "stored-1"),
        ({"post_id": 123}, "123"),
        ({"post_id": {}, "stored_post_id": "stored-1"}, "stored-1"),
        ({"post_id": True}, ""),
        ({"post_id": ["not-an-id"]}, ""),
        ({"post_id": "   "}, ""),
        (None, ""),
        (["malformed"], ""),
    ],
)
def test_native_id_normalization(extra, expected):
    assert source_post_reference(message(extra))[0] == expected


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.instagram.com/reel/example/", "https://www.instagram.com/reel/example/"),
        (" https://www.instagram.com/p/example/ ", "https://www.instagram.com/p/example/"),
        ("javascript:alert(1)", ""),
        ("data:text/html,not-a-permalink", ""),
        ("//example.com/path", ""),
        ("https://user:password@example.com/path", ""),
        ("https://[invalid", ""),
        (None, ""),
        ({"url": "https://example.com"}, ""),
    ],
)
def test_only_public_http_links_are_exposed(url, expected):
    assert source_post_reference(message({"post_permalink_url": url}))[1] == expected


def test_internal_reference_fallback():
    related = SimpleNamespace(
        social_account_id="account-a",
        post=SimpleNamespace(workspace_id="workspace-a"),
        platform_post_id="linked-native",
    )
    assert source_post_reference(message({}, related)) == ("linked-native", "")


@pytest.mark.parametrize(
    "account,workspace",
    [
        ("account-b", "workspace-a"),
        ("account-a", "workspace-b"),
        ("account-b", "workspace-b"),
    ],
)
def test_cross_account_or_workspace_internal_link_is_not_disclosed(account, workspace):
    related = SimpleNamespace(
        social_account_id=account,
        post=SimpleNamespace(workspace_id=workspace),
        platform_post_id="foreign-private-reference",
    )
    assert source_post_reference(message({}, related)) == ("", "")


def test_provider_metadata_does_not_dereference_internal_link():
    class MetadataOnlyMessage:
        extra = {"post_id": "external-native", "post_permalink_url": "https://www.instagram.com/p/example/"}

        @property
        def related_post_id(self):
            raise AssertionError("Provider metadata should not load internal post data")

    assert source_post_reference(MetadataOnlyMessage()) == ("external-native", "https://www.instagram.com/p/example/")
