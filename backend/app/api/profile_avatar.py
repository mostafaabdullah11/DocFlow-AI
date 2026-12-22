"""Authenticated, tenant-scoped profile image storage."""

from contextlib import contextmanager
from io import BytesIO
from typing import Annotated

from fastapi import (
    APIRouter,
    File,
    HTTPException,
    Response,
    UploadFile,
)

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import text

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep


router = APIRouter(
    prefix="/me/avatar",
    tags=["Account Management"],
)

MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 4_000_000
MAX_SIDE = 512

FORMATS = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}

PRIVATE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
}


def normalize_image(
    data: bytes,
    content_type: str | None,
) -> bytes:

    if len(data) > MAX_BYTES:
        raise HTTPException(
            413,
            "Avatar exceeds 2 MiB.",
        )

    expected = FORMATS.get(content_type or "")

    if expected is None:
        raise HTTPException(
            415,
            "Use JPEG, PNG or WebP.",
        )

    try:

        with Image.open(
            BytesIO(data),
            formats=list(FORMATS.values()),
        ) as source:

            if source.format != expected:
                raise HTTPException(
                    415,
                    "Image does not match its media type.",
                )

            if source.width * source.height > MAX_PIXELS:
                raise HTTPException(
                    413,
                    "Avatar exceeds 4 megapixels.",
                )

            if getattr(source, "n_frames", 1) != 1:
                raise HTTPException(
                    422,
                    "Animated avatars are not supported.",
                )

            source.load()

            with ImageOps.exif_transpose(source) as oriented:

                oriented.thumbnail(
                    (MAX_SIDE, MAX_SIDE),
                    Image.Resampling.LANCZOS,
                )

                with oriented.convert("RGBA") as pixels:

                    with Image.new("RGBA", pixels.size) as clean:

                        clean.paste(pixels)

                        output = BytesIO()

                        clean.save(
                            output,
                            format="PNG",
                        )

                        result = output.getvalue()

    except Image.DecompressionBombError:

        raise HTTPException(
            413,
            "Avatar dimensions are too large.",
        ) from None

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        EOFError,
        OverflowError,
    ):

        raise HTTPException(
            422,
            "Invalid or damaged image.",
        ) from None

    if len(result) > MAX_BYTES:

        raise HTTPException(
            413,
            "Processed avatar exceeds 2 MiB.",
        )

    return result


@contextmanager
def avatar_scope(token: str):

    settings = get_settings()

    if (
        settings.AUTH_STORAGE != "postgres"
        or not settings.AUTH_EMAIL_VERIFICATION_REQUIRED
    ):

        raise HTTPException(
            503,
            "Profile avatars require staged PostgreSQL authentication.",
        )

    from app.core.security import decode_access_token
    from app.services import persistent_auth as live, step_up

    claims = decode_access_token(token)

    with live.transaction(claims.company_id) as session:

        user = step_up.active_user(
            session,
            claims,
            live,
        )

        yield session, {
            "company": user["company_id"],
            "user": user["id"],
        }


@router.get(
    "",
    response_class=Response,
    responses={
        200: {
            "content": {
                "image/png": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    }
                }
            }
        }
    },
)
def get_avatar(token: BearerTokenDep):

    with avatar_scope(token) as (session, params):

        image = session.execute(
            text("""
                SELECT image_data
                FROM user_avatars

                WHERE company_id=:company
                  AND user_id=:user
            """),
            params,
        ).scalar_one_or_none()

        if image is None:

            raise HTTPException(
                404,
                "Profile avatar not found.",
            )

        data = bytes(image)

    return Response(
        data,
        media_type="image/png",
        headers=PRIVATE_HEADERS,
    )


@router.post(
    "",
    status_code=204,
    response_class=Response,
)
def upload_avatar(
    token: BearerTokenDep,
    file: Annotated[UploadFile, File()],
):

    with avatar_scope(token) as (session, params):

        data = normalize_image(
            file.file.read(MAX_BYTES + 1),
            file.content_type,
        )

        session.execute(
            text("""
                INSERT INTO user_avatars (
                    company_id,
                    user_id,
                    image_data
                )

                VALUES (
                    :company,
                    :user,
                    :image
                )

                ON CONFLICT (company_id, user_id)

                DO UPDATE SET
                    image_data=EXCLUDED.image_data,
                    updated_at=clock_timestamp()
            """),
            {
                **params,
                "image": data,
            },
        )

    return Response(
        status_code=204,
        headers=PRIVATE_HEADERS,
    )


@router.delete(
    "",
    status_code=204,
    response_class=Response,
)
def delete_avatar(token: BearerTokenDep):

    with avatar_scope(token) as (session, params):

        session.execute(
            text("""
                DELETE FROM user_avatars

                WHERE company_id=:company
                  AND user_id=:user
            """),
            params,
        )

    return Response(
        status_code=204,
        headers=PRIVATE_HEADERS,
    )