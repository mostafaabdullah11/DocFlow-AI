
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

import pytest

from openpyxl import Workbook, load_workbook

from app.services.export_service import safe_cell
from app.services.session_service import InMemorySessionService


def test_refresh_keeps_original_expiry():

    service = InMemorySessionService(
        timedelta(days=7)
    )

    token, original = service.issue(
        uuid4(),
        uuid4(),
    )

    for _ in range(3):

        token, rotated = service.rotate(token)

        assert rotated.expires_at == original.expires_at


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "  +1",
        "-1",
        "@SUM(A1)",
        "\tplain",
    ],
)
def test_export_neutralizes_formulas(value):

    assert safe_cell(value).startswith("'")


@pytest.mark.parametrize(
    "value",
    [
        "bad\x00text",
        "bad\x0btext",
        "bad\ufffetext",
        "bad\ud800text",
    ],
)
def test_export_handles_invalid_xml_characters(value):

    workbook = Workbook()

    workbook.active.append([
        safe_cell(value)
    ])

    output = BytesIO()

    workbook.save(output)
    workbook.close()

    output.seek(0)

    loaded = load_workbook(output)

    assert loaded.active["A1"].value == "bad\ufffdtext"

    loaded.close()


def test_export_preserves_normal_unicode():

    assert (
        safe_cell("فاتورة — Invoice 123")
        == "فاتورة — Invoice 123"
    )


@pytest.mark.parametrize(
    "prefix",
    ["", "/api"],
)
def test_auth_cookies_work_through_api_prefix(prefix):

    from fastapi import FastAPI, Request, Response
    from fastapi.testclient import TestClient
    from app.core.observability import ObservabilityMiddleware

    app = FastAPI()

    app.add_middleware(
        ObservabilityMiddleware,
        max_body_bytes=1024,
    )

    @app.post(f"{prefix}/auth/login")
    def login(response: Response):

        for name in (
            "docflow_refresh",
            "docflow_trusted_device",
        ):

            response.set_cookie(
                name,
                "test-token",
                path="/auth",
                max_age=600,
                secure=True,
                httponly=True,
                samesite="strict",
            )

        return {"ok": True}

    @app.post(f"{prefix}/auth/refresh")
    def refresh(request: Request):

        return {
            "refresh": request.cookies.get(
                "docflow_refresh"
            ),
            "trusted": request.cookies.get(
                "docflow_trusted_device"
            ),
        }

    @app.post(f"{prefix}/auth/logout")
    def logout(response: Response):

        for name in (
            "docflow_refresh",
            "docflow_trusted_device",
        ):

            response.delete_cookie(
                name,
                path="/auth",
                secure=True,
                httponly=True,
                samesite="strict",
            )

        return {"ok": True}

    with TestClient(
        app,
        base_url="https://testserver",
    ) as client:

        client.cookies.set(
            "docflow_refresh",
            "old-token",
            domain="testserver.local",
            path="/auth",
        )

        client.cookies.set(
            "docflow_refresh",
            "old-token",
            domain="testserver.local",
            path="/api/auth",
        )

        response = client.post(
            f"{prefix}/auth/login"
        )

        assert response.status_code == 200

        for value in response.headers.get_list("set-cookie"):

            assert "HttpOnly" in value
            assert "Secure" in value
            assert "SameSite=strict" in value

        assert client.post(
            f"{prefix}/auth/refresh"
        ).json() == {
            "refresh": "test-token",
            "trusted": "test-token",
        }

        assert (
            client.cookies.get("docflow_refresh")
            == "test-token"
        )

        assert client.post(
            f"{prefix}/auth/logout"
        ).status_code == 200

        assert client.post(
            f"{prefix}/auth/refresh"
        ).json() == {
            "refresh": None,
            "trusted": None,
        }


def test_cookie_policy_leaves_unrelated_cookie_unchanged():

    from app.core.observability import normalize_auth_cookie_paths

    headers = [
        (
            b"set-cookie",
            b"other=abc; Path=/auth; HttpOnly",
        )
    ]

    assert normalize_auth_cookie_paths(headers) == headers
