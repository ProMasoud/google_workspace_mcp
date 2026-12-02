"""The requests add_slide sends are valid against Google's own Slides v1 schema.

The live failures (400) were requests with fields or enum values the API does not have
("CENTERED_TITLE" as a layout, lowercase "body", "cellMerge" on insertText). This checks the
builder's output for varied inputs against the Slides discovery document that ships with
google-api-python-client (no network), so a wrong field name or enum value fails here.
"""

import json
import re

import pytest
from googleapiclient.discovery_cache import get_static_doc

from gslides import slides_tools

SCHEMAS = json.loads(get_static_doc("slides", "v1"))["schemas"]
OBJECT_ID = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9_\-:]{4,49}$")


def _check(schema_name, value, path="$"):
    schema = SCHEMAS[schema_name]
    assert isinstance(value, dict), f"{path} must be an object"
    for key, sub in value.items():
        assert key in schema["properties"], f"{path}.{key} is not a {schema_name} field"
        prop = schema["properties"][key]
        if "$ref" in prop:
            _check(prop["$ref"], sub, f"{path}.{key}")
        elif prop.get("type") == "array" and "$ref" in prop.get("items", {}):
            for i, item in enumerate(sub):
                _check(prop["items"]["$ref"], item, f"{path}.{key}[{i}]")
        elif "enum" in prop:
            assert sub in prop["enum"], f"{path}.{key}={sub!r} is not a valid value"
        elif prop.get("type") == "integer":
            assert isinstance(sub, int) and sub >= 0
        elif prop.get("type") == "string":
            assert isinstance(sub, str) and sub


INPUTS = [
    ([{"title": "Next steps"}], None),
    ([{"title": "Next steps", "body": "Design, hosting, ads"}], None),
    ([{"title": "Q3 results", "body": "Revenue up 12%\nCosts flat"}], 0),
    ([{"title": "برنامهٔ هفتهٔ آینده", "body": "طراحی، میزبانی، تبلیغات"}], 3),
    ([{"title": "x" * 400, "body": "y" * 5000}], None),
    ([{"title": "Emoji 🚀 slide", "body": "- a\n- b\n- c"}], 1),
    ([{"title": "T", "body": ""}], 2),
    ([{"title": "One"}, {"title": "Two", "body": "b"}, {"title": "Three"}], None),
    ([{"title": "Quote \"marks\" and 'apostrophes'", "body": "tab\tsep"}], 5),
    ([{"title": "Last", "body": "end"}], 10),
]


@pytest.mark.parametrize("slides,index", INPUTS)
def test_every_request_is_valid_against_the_slides_schema(slides, index):
    requests = slides_tools._slide_requests(
        slides, id_prefix="aize_ab12cd34_", insertion_index=index
    )
    names = {"createSlide": "CreateSlideRequest", "insertText": "InsertTextRequest"}
    ids = set()
    for i, request in enumerate(requests):
        ((kind, body),) = request.items()
        assert kind in names, f"request {i} is a {kind}, which add_slide does not use"
        _check(names[kind], body, f"$[{i}].{kind}")
        if kind == "createSlide":
            assert OBJECT_ID.match(body["objectId"])
            for mapping in body["placeholderIdMappings"]:
                assert OBJECT_ID.match(mapping["objectId"])
                ids.add(mapping["objectId"])
        else:
            # text lands in a placeholder the same batch created
            assert body["objectId"] in ids
