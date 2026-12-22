
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from PIL import Image, PngImagePlugin

from app.api import profile_avatar as avatars
from app.core.exceptions import register_exception_handlers


def image_bytes(fmt="PNG", size=(32, 24), **kwargs):

    output = BytesIO()

    with Image.new("RGB", size, "red") as image:
        image.save(output, format=fmt, **kwargs)

    return output.getvalue()


@pytest.mark.parametrize(
    "fmt,mime",
    [
        ("PNG", "image/png"),
        ("JPEG", "image/jpeg"),
        ("WEBP", "image/webp"),
    ],
    ids=["png", "jpeg", "webp"],
)
def test_image_normalization(fmt, mime):

    data = avatars.normalize_image(
        image_bytes(fmt, (800, 400)),
        mime,
    )

    with Image.open(BytesIO(data)) as image:
        assert image.format == "PNG"
        assert image.size == (512, 256)
        assert image.n_frames == 1


def test_metadata_removed():

    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("private", "not retained")

    data = avatars.normalize_image(
        image_bytes(pnginfo=metadata),
        "image/png",
    )

    with Image.open(BytesIO(data)) as image:
        assert "private" not in image.info


@pytest.mark.parametrize(
    "data,mime,status",
    [
        (b"", "image/png", 422),
        (b"<svg></svg>", "image/svg+xml", 415),
        (b"not an image", "image/png", 422),
    ],
    ids=[
        "empty_image",
        "unsupported_svg",
        "invalid_image",
    ],
)
def test_invalid_images(data, mime, status):

    with pytest.raises(HTTPException) as exc:
        avatars.normalize_image(data, mime)

    assert exc.value.status_code == status


def test_oversized_image_rejected():

    data = b"x" * (avatars.MAX_BYTES + 1)

    with pytest.raises(HTTPException) as exc:
        avatars.normalize_image(data, "image/png")

    assert exc.value.status_code == 413


def test_mismatched_media_type():

    with pytest.raises(HTTPException) as exc:
        avatars.normalize_image(
            image_bytes("JPEG"),
            "image/png",
        )

    assert exc.value.status_code == 415


def test_excessive_dimensions():

    with pytest.raises(HTTPException) as exc:
        avatars.normalize_image(
            image_bytes(size=(2001, 2000)),
            "image/png",
        )

    assert exc.value.status_code == 413


def test_animated_image_rejected():

    output = BytesIO()

    with Image.new("RGB", (16, 16), "red") as first:
        with Image.new("RGB", (16, 16), "blue") as second:

            first.save(
                output,
                format="PNG",
                save_all=True,
                append_images=[second],
                duration=100,
            )

    with pytest.raises(HTTPException) as exc:
        avatars.normalize_image(
            output.getvalue(),
            "image/png",
        )

    assert exc.value.status_code == 422


def test_memory_mode_unavailable(monkeypatch):

    monkeypatch.setattr(
        avatars,
        "get_settings",
        lambda: SimpleNamespace(
            AUTH_STORAGE="memory",
        ),
    )

    with pytest.raises(HTTPException) as exc:
        with avatars.avatar_scope("token"):
            pytest.fail("Unexpected database access")

    assert exc.value.status_code == 503


@pytest.fixture
def api(monkeypatch):

    session = MagicMock()

    params = {
        "company": uuid4(),
        "user": uuid4(),
    }

    @contextmanager
    def scope(token):

        assert token == "test-token"

        yield session, params

    monkeypatch.setattr(
        avatars,
        "avatar_scope",
        scope,
    )

    app = FastAPI()

    register_exception_handlers(app)

    app.include_router(
        avatars.router,
        prefix="/users",
    )

    with TestClient(app) as client:
        yield client, session, params


@pytest.mark.parametrize(
    "method",
    ["GET", "POST", "DELETE"],
    ids=["get", "upload", "delete"],
)
def test_bearer_required(api, method):

    client, session, _ = api

    kwargs = (
        {
            "files": {
                "file": (
                    "a.png",
                    image_bytes(),
                    "image/png",
                )
            }
        }
        if method == "POST"
        else {}
    )

    response = client.request(
        method,
        "/users/me/avatar",
        **kwargs,
    )

    assert response.status_code == 401

    session.execute.assert_not_called()


def test_upload_uses_authenticated_scope(api):

    client, session, params = api

    response = client.post(
        "/users/me/avatar",
        headers={
            "Authorization": "Bearer test-token",
        },
        files={
            "file": (
                "a.png",
                image_bytes(),
                "image/png",
            )
        },
    )

    assert response.status_code == 204
    assert response.content == b""

    assert (
        response.headers["cache-control"]
        == "private, no-store"
    )

    statement, values = session.execute.call_args.args

    assert (
        "ON CONFLICT (company_id, user_id)"
        in str(statement)
    )

    assert {
        key: values[key]
        for key in params
    } == params

    assert values["image"].startswith(b"\x89PNG")


def test_get_and_delete_use_authenticated_scope(api):

    client, session, params = api

    headers = {
        "Authorization": "Bearer test-token",
    }

    data = image_bytes()

    session.execute.return_value.scalar_one_or_none.return_value = data

    response = client.get(
        "/users/me/avatar",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.content == data

    assert (
        response.headers["content-type"]
        == "image/png"
    )

    assert (
        response.headers["x-content-type-options"]
        == "nosniff"
    )

    assert session.execute.call_args.args[1] == params

    session.execute.return_value.scalar_one_or_none.return_value = None

    assert client.get(
        "/users/me/avatar",
        headers=headers,
    ).status_code == 404

    assert client.delete(
        "/users/me/avatar",
        headers=headers,
    ).status_code == 204

    assert client.delete(
        "/users/me/avatar",
        headers=headers,
    ).status_code == 204

    statement, values = session.execute.call_args.args

    assert "DELETE FROM user_avatars" in str(statement)
    assert values == params
