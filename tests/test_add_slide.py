"""add_slide adds one titled slide to an existing deck with requests the Slides API accepts.

Models asked to "add a slide with a title and text to this deck" wrote raw
batch_update_presentation requests with invented shapes (placeholder mappings without a layout,
"CENTERED_TITLE", lowercase "body", "cellMerge" in insertText) and Google answered 400. add_slide
takes title/body and builds the same requests create_presentation uses, with ids that cannot
collide with the deck's existing objects.
"""

import inspect
from unittest.mock import MagicMock

import pytest

from core.utils import UserInputError
from gslides import slides_tools


def _undecorated(tool):
    return inspect.unwrap(getattr(tool, "fn", tool))


def _service(reply_id="aize_new_0"):
    service = MagicMock()
    service.presentations().batchUpdate().execute.return_value = {
        "replies": [{"createSlide": {"objectId": reply_id}}, {}, {}]
    }
    return service


def _sent(service):
    return service.presentations().batchUpdate.call_args.kwargs["body"]["requests"]


async def _add(service, **kw):
    args = dict(
        service=service,
        user_google_email="demo@example.com",
        presentation_id="deck1",
        title="Next steps",
        body="Design, hosting, ads",
    )
    args.update(kw)
    return await _undecorated(slides_tools.add_slide)(**args)


@pytest.mark.asyncio
async def test_title_and_body_go_into_placeholders_the_same_request_names():
    service = _service()
    result = await _add(service)

    requests = _sent(service)
    assert [next(iter(r)) for r in requests] == [
        "createSlide",
        "insertText",
        "insertText",
    ]
    create = requests[0]["createSlide"]
    assert create["slideLayoutReference"] == {"predefinedLayout": "TITLE_AND_BODY"}
    assert "insertionIndex" not in create  # appended at the end
    title_map, body_map = create["placeholderIdMappings"]
    assert title_map["layoutPlaceholder"] == {"type": "TITLE", "index": 0}
    assert body_map["layoutPlaceholder"] == {"type": "BODY", "index": 0}
    assert requests[1]["insertText"] == {
        "objectId": title_map["objectId"],
        "text": "Next steps",
    }
    assert requests[2]["insertText"] == {
        "objectId": body_map["objectId"],
        "text": "Design, hosting, ads",
    }
    assert "Slide Added Successfully" in result
    assert "aize_new_0" in result
    assert "https://docs.google.com/presentation/d/deck1/edit" in result


@pytest.mark.asyncio
async def test_without_body_the_layout_is_title_only_and_has_no_body_request():
    service = _service()
    await _add(service, body="")
    requests = _sent(service)
    assert requests[0]["createSlide"]["slideLayoutReference"] == {
        "predefinedLayout": "TITLE_ONLY"
    }
    assert [next(iter(r)) for r in requests] == ["createSlide", "insertText"]


@pytest.mark.asyncio
async def test_two_calls_use_different_object_ids():
    first, second = _service(), _service()
    await _add(first)
    await _add(second)
    assert (
        _sent(first)[0]["createSlide"]["objectId"]
        != _sent(second)[0]["createSlide"]["objectId"]
    )


@pytest.mark.asyncio
async def test_position_is_one_based_and_becomes_the_insertion_index():
    service = _service()
    await _add(service, position=2)
    assert _sent(service)[0]["createSlide"]["insertionIndex"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("position", [0, -1, "2"])
async def test_a_bad_position_is_refused_before_any_call(position):
    service = _service()
    with pytest.raises(UserInputError):
        await _add(service, position=position)
    service.presentations().batchUpdate().execute.assert_not_called()


@pytest.mark.asyncio
async def test_an_empty_title_is_refused_before_any_call():
    service = _service()
    with pytest.raises(UserInputError):
        await _add(service, title="  ")
    service.presentations().batchUpdate().execute.assert_not_called()


def test_batch_update_points_the_model_at_the_easy_tools():
    doc = inspect.getdoc(_undecorated(slides_tools.batch_update_presentation))
    assert "add_slide" in doc and "create_presentation" in doc
