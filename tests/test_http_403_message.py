"""A 403 on one file must not send the model to re-authorize.

Live (2026-11-30/12-02): Slides returned 403 "The caller does not have permission" on one deck while
the same token had just written to it. The error text told the model to call start_google_auth, so
it showed the person a consent link and said "writing needs re-authorization", which was wrong.
Only a 401 or a 403 that names a missing scope should suggest signing in again.
"""

import httplib2
import pytest
from googleapiclient.errors import HttpError

from core.utils import handle_http_errors


def _error(status, body):
    return HttpError(httplib2.Response({"status": status}), body.encode())


async def _message(error):
    @handle_http_errors("batch_update_presentation", service_type="slides")
    async def tool(user_google_email="demo@example.com"):
        raise error

    with pytest.raises(Exception) as caught:
        await tool(user_google_email="demo@example.com")
    return str(caught.value)


@pytest.mark.asyncio
async def test_403_on_a_file_does_not_offer_reauthorization():
    msg = await _message(
        _error(
            403,
            '{"error": {"code": 403, "message": "The caller does not have permission", '
            '"status": "PERMISSION_DENIED"}}',
        )
    )
    assert "do NOT call start_google_auth" in msg
    assert "re-authenticate" not in msg
    assert "The caller does not have permission" in msg  # what failed stays visible


@pytest.mark.asyncio
async def test_403_insufficient_file_permissions_is_also_a_file_problem():
    msg = await _message(
        _error(
            403,
            '{"error": {"errors": [{"reason": "insufficientFilePermissions"}], "code": 403, '
            '"message": "The user does not have sufficient permissions for this file."}}',
        )
    )
    assert "do NOT call start_google_auth" in msg


@pytest.mark.asyncio
async def test_403_missing_scope_still_suggests_signing_in_again():
    msg = await _message(
        _error(
            403,
            '{"error": {"errors": [{"reason": "insufficientPermissions"}], "code": 403, '
            '"message": "Request had insufficient authentication scopes."}}',
        )
    )
    assert "re-authenticate" in msg and "start_google_auth" in msg
    assert "do NOT" not in msg


@pytest.mark.asyncio
async def test_401_still_suggests_signing_in_again():
    msg = await _message(
        _error(401, '{"error": {"code": 401, "message": "Invalid Credentials"}}')
    )
    assert "re-authenticate" in msg


@pytest.mark.asyncio
async def test_400_is_unchanged():
    msg = await _message(
        _error(400, '{"error": {"code": 400, "message": "Unknown name"}}')
    )
    assert "re-authenticate" not in msg and "start_google_auth" not in msg


@pytest.mark.asyncio
async def test_403_rate_limit_says_wait_not_edit_access():
    msg = await _message(
        _error(
            403,
            '{"error": {"errors": [{"reason": "rateLimitExceeded"}], "code": 403, '
            '"message": "Rate Limit Exceeded"}}',
        )
    )
    assert "limiting requests" in msg and "do NOT call start_google_auth" in msg
    assert "view-only" not in msg


@pytest.mark.asyncio
async def test_access_not_configured_keeps_its_own_message():
    msg = await _message(
        _error(
            403,
            '{"error": {"errors": [{"reason": "accessNotConfigured"}], "code": 403, '
            '"message": "Google Slides API has not been used in project 123"}}',
        )
    )
    assert "do NOT call start_google_auth" not in msg
    assert "re-authenticate" not in msg
