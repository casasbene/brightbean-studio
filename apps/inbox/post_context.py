"""Public source-post references for inbox consumers; no provider calls or raw payloads."""

from urllib.parse import urlsplit


def source_post_reference(message) -> tuple[str, str]:
    """Return the platform ID and permalink even for posts published outside Studio.

    related_post is an optional internal association, not proof that the upstream
    post is unknown. Provider comment payloads already retain its public reference.
    """
    extra = message.extra if isinstance(message.extra, dict) else {}
    source_id = ""
    for key in ("post_id", "stored_post_id"):
        value = extra.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip():
            source_id = str(value).strip()
            break

    if not source_id and message.related_post_id:
        related = message.related_post
        # Fail closed on a stale/mislinked FK; never reveal another account's post.
        if related.social_account_id == message.social_account_id and related.post.workspace_id == message.workspace_id:
            source_id = related.platform_post_id or ""

    source_url = extra.get("post_permalink_url")
    if not isinstance(source_url, str):
        return source_id, ""
    source_url = source_url.strip()
    try:
        parsed = urlsplit(source_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            return source_id, ""
    except ValueError:
        return source_id, ""
    return source_id, source_url
