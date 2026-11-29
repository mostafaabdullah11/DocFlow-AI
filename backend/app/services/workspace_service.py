from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from threading import RLock
from uuid import UUID, uuid4

from fastapi import HTTPException
from PIL import Image, ImageDraw

from app.schemas.documents import ExtractionResult

from app.schemas.workspace import (
    DashboardCounts,
    WorkspaceDocument,
    WorkspaceList,
)

from app.services.duplicate_service import (
    detect_duplicates,
    document_number,
    normalize,
)

from app.services.validation_service import (
    get_extracted_data,
    validate_document,
)


MAX_MEMORY = 128 * 1024 * 1024

MAX_DOCUMENTS = 200


def now():
    return datetime.now(timezone.utc)


def business_date(document):

    data = get_extracted_data(document)

    return (
        getattr(data, "invoice_date", None)
        or getattr(data, "order_date", None)
    )


@dataclass
class Entry:

    document: WorkspaceDocument

    content: bytes

    digest: str


class MemoryWorkspace:

    def __init__(self):

        self.entries: dict[UUID, Entry] = {}

        self.acks: dict[UUID, tuple] = {}

        self.resolutions: dict[UUID, tuple] = {}

        self.lock = RLock()

    def _company(self, company):

        return [
            entry
            for entry in self.entries.values()
            if entry.document.company_id == company
        ]

    def _entry(self, company, doc_id):

        entry = self.entries.get(doc_id)

        if (
            entry is None
            or entry.document.company_id != company
        ):

            raise HTTPException(
                404,
                "Document not found.",
            )

        return entry

    def _check_capacity(
        self,
        additional_documents,
        additional_bytes,
    ):

        used = sum(
            len(entry.content)
            for entry in self.entries.values()
        )

        if (
            len(self.entries)
            + additional_documents
            > MAX_DOCUMENTS
            or used + additional_bytes > MAX_MEMORY
        ):

            raise HTTPException(
                507,
                "Temporary workspace storage is full.",
            )

    def add(
        self,
        company,
        user,
        kind,
        name,
        mime,
        content,
        *,
        page_count=1,
        extraction=None,
        status="UPLOADED",
        fixture=False,
    ):

        with self.lock:

            self._check_capacity(
                1,
                len(content),
            )

            if (
                extraction
                and extraction.document_type.value != kind
            ):

                raise ValueError(
                    "Extraction document type mismatch."
                )

            stamp = now()

            document = WorkspaceDocument(
                document_id=uuid4(),
                company_id=company,
                uploaded_by=user,
                document_type=kind,
                file_name=name,
                content_type=mime,
                file_size=len(content),
                page_count=page_count,
                created_at=stamp,
                updated_at=stamp,
                extraction=extraction,
                status=status,
                is_fixture=fixture,
            )

            self.entries[document.document_id] = Entry(
                document=document,
                content=content,
                digest=sha256(content).hexdigest(),
            )

            return document.model_copy(
                deep=True
            )

    def get(self, company, doc_id):

        with self.lock:

            return self._entry(
                company,
                doc_id,
            ).document.model_copy(deep=True)

    def original(self, company, doc_id):

        with self.lock:

            entry = self._entry(
                company,
                doc_id,
            )

            return (
                entry.document.model_copy(deep=True),
                entry.content,
            )

    # Internal integration point.
    # The AI integration developer can call this later.
    # No public extraction or approval endpoint is exposed.

    def attach_extraction(
        self,
        company,
        doc_id,
        extraction: ExtractionResult,
    ):

        with self.lock:

            entry = self._entry(
                company,
                doc_id,
            )

            if entry.document.status in (
                "APPROVED",
                "DUPLICATE",
            ):

                raise HTTPException(
                    409,
                    "Document is locked.",
                )

            if (
                extraction.document_type.value
                != entry.document.document_type
            ):

                raise HTTPException(
                    422,
                    "Extraction type does not match.",
                )

            entry.document = entry.document.model_copy(
                update={
                    "extraction": extraction.model_copy(
                        deep=True
                    ),
                    "updated_at": now(),
                    "status": (
                        "FAILED"
                        if extraction.outcome.value == "FAILED"
                        else "PENDING_REVIEW"
                    ),
                }
            )

            return entry.document.model_copy(
                deep=True
            )

    def _issues(self, document):

        result = validate_document(
            document
        )

        for issue in result:

            saved = self.acks.get(
                issue.id
            )

            if saved is not None:

                (
                    issue.note,
                    issue.acknowledged_by,
                    issue.acknowledged_at,
                ) = saved

                issue.acknowledged = True

        return result

    def _flags(self, company):

        result = detect_duplicates(
            self._company(company)
        )

        for flag in result:

            saved = self.resolutions.get(
                flag.id
            )

            if saved is not None:

                (
                    flag.resolution,
                    flag.note,
                    flag.resolved_by,
                    flag.resolved_at,
                ) = saved

        return result

    def checks(self, company, doc_id):

        with self.lock:

            document = self._entry(
                company,
                doc_id,
            ).document

            issues = self._issues(document)

            duplicates = [
                flag
                for flag in self._flags(company)
                if flag.document_id == doc_id
            ]

            return issues, duplicates

    def acknowledge(
        self,
        company,
        user,
        issue_id,
        note,
    ):

        with self.lock:

            for entry in self._company(company):

                for issue in self._issues(
                    entry.document
                ):

                    if issue.id != issue_id:
                        continue

                    if entry.document.status in (
                        "APPROVED",
                        "DUPLICATE",
                    ):

                        raise HTTPException(
                            409,
                            "Document is locked.",
                        )

                    if not issue.acknowledged:

                        if (
                            issue.severity == "ERROR"
                            and not note.strip()
                        ):

                            raise HTTPException(
                                422,
                                "A note is required for an error.",
                            )

                        self.acks[issue_id] = (
                            note.strip(),
                            user,
                            now(),
                        )

                    return next(
                        updated
                        for updated in self._issues(
                            entry.document
                        )
                        if updated.id == issue_id
                    )

            raise HTTPException(
                404,
                "Issue not found.",
            )

    def resolve(
        self,
        company,
        user,
        flag_id,
        resolution,
        note,
    ):

        with self.lock:

            flag = next(
                (
                    item
                    for item in self._flags(company)
                    if item.id == flag_id
                ),
                None,
            )

            if flag is None:

                raise HTTPException(
                    404,
                    "Duplicate flag not found.",
                )

            if flag.resolution != "UNRESOLVED":

                raise HTTPException(
                    409,
                    "Flag has already been resolved.",
                )

            entry = self._entry(
                company,
                flag.document_id,
            )

            if (
                entry.document.status == "APPROVED"
                and resolution == "CONFIRMED"
            ):

                raise HTTPException(
                    409,
                    "An approved document cannot be changed.",
                )

            if not note.strip():

                raise HTTPException(
                    422,
                    "A resolution note is required.",
                )

            self.resolutions[flag_id] = (
                resolution,
                note.strip(),
                user,
                now(),
            )

            if resolution == "CONFIRMED":

                entry.document = entry.document.model_copy(
                    update={
                        "status": "DUPLICATE",
                        "updated_at": now(),
                    }
                )

            return next(
                updated
                for updated in self._flags(company)
                if updated.id == flag_id
            )

    @staticmethod
    def _processed(document):

        return (
            document.extraction is not None
            and document.extraction.outcome.value
            in ("SUCCESS", "PARTIAL")
        )

    def _bucket_ids(self, company, bucket):

        documents = [
            entry.document
            for entry in self._company(company)
        ]

        if bucket == "processed":

            return {
                document.document_id
                for document in documents
                if self._processed(document)
            }

        if bucket == "review":

            return {
                document.document_id
                for document in documents
                if document.status in (
                    "PENDING_REVIEW",
                    "REVIEW_REQUIRED",
                )
            }

        if bucket == "duplicates":

            return {
                flag.document_id
                for flag in self._flags(company)
                if flag.resolution == "UNRESOLVED"
            }

        if bucket == "warnings":

            return {
                document.document_id
                for document in documents
                if any(
                    not issue.acknowledged
                    for issue in self._issues(document)
                )
            }

        return {
            document.document_id
            for document in documents
        }

    def list(
        self,
        company,
        page=1,
        page_size=5,
        search="",
        kind=None,
        status=None,
        start=None,
        end=None,
        bucket=None,
    ):

        with self.lock:

            ids = self._bucket_ids(
                company,
                bucket,
            )

            query = normalize(search)

            documents = []

            for entry in self._company(company):

                document = entry.document

                if document.document_id not in ids:
                    continue

                if kind and document.document_type != kind:
                    continue

                if status and document.status != status:
                    continue

                if start and document.created_at.date() < start:
                    continue

                if end and document.created_at.date() > end:
                    continue

                data = get_extracted_data(document)

                haystack = normalize(
                    " ".join(
                        [
                            document.file_name,
                            document_number(document),
                            getattr(
                                data,
                                "supplier_name",
                                None,
                            ) or "",
                        ]
                    )
                )

                if query not in haystack:
                    continue

                documents.append(document)

            documents.sort(
                key=lambda document: (
                    document.created_at,
                    document.document_id,
                ),
                reverse=True,
            )

            offset = (
                page - 1
            ) * page_size

            return WorkspaceList(
                items=[
                    document.model_copy(deep=True)
                    for document in documents[
                        offset:offset + page_size
                    ]
                ],
                total=len(documents),
                page=page,
                page_size=page_size,
            )

    def dashboard(self, company):

        with self.lock:

            documents = [
                entry.document
                for entry in self._company(company)
            ]

            return DashboardCounts(
                uploaded=len(documents),
                processed=len(
                    self._bucket_ids(
                        company,
                        "processed",
                    )
                ),
                awaiting_review=len(
                    self._bucket_ids(
                        company,
                        "review",
                    )
                ),
                approved=sum(
                    document.status == "APPROVED"
                    for document in documents
                ),
                potential_duplicates=len(
                    self._bucket_ids(
                        company,
                        "duplicates",
                    )
                ),
                with_warnings=len(
                    self._bucket_ids(
                        company,
                        "warnings",
                    )
                ),
            )

    def export_documents(
        self,
        company,
        request,
    ):

        with self.lock:

            documents = []

            for entry in self._company(company):

                document = entry.document

                data = get_extracted_data(document)

                day = business_date(document)

                if (
                    document.status != "APPROVED"
                    or data is None
                ):
                    continue

                if (
                    request.document_type
                    and document.document_type
                    != request.document_type
                ):
                    continue

                if normalize(
                    request.supplier
                ) not in normalize(data.supplier_name):
                    continue

                if request.date_from and (
                    not day
                    or day < request.date_from
                ):
                    continue

                if request.date_to and (
                    not day
                    or day > request.date_to
                ):
                    continue

                documents.append(
                    document.model_copy(deep=True)
                )

            return documents

    def seed(self, company, user):

        with self.lock:

            if any(
                entry.document.is_fixture
                for entry in self._company(company)
            ):
                return 0

            today = now().date().isoformat()

            samples = [
                (
                    "approved-invoice.png",
                    "INV-100",
                    "Demo Supplier A",
                    "110",
                    "APPROVED",
                    0.99,
                ),
                (
                    "review-invoice.png",
                    "INV-200",
                    "Demo Supplier B",
                    "110",
                    "PENDING_REVIEW",
                    0.95,
                ),
                (
                    "duplicate-invoice.png",
                    "INV-200",
                    "Demo Supplier B",
                    "125",
                    "PENDING_REVIEW",
                    0.65,
                ),
            ]

            prepared = []

            for (
                name,
                number,
                supplier,
                total,
                status,
                confidence,
            ) in samples:

                image = Image.new(
                    "RGB",
                    (800, 500),
                    "white",
                )

                try:

                    draw = ImageDraw.Draw(image)

                    draw.text(
                        (35, 35),
                        (
                            f"DEMO ONLY\n"
                            f"{name}\n"
                            f"{supplier}\n"
                            f"{number}\n"
                            f"Total: {total} EGP"
                        ),
                        fill="black",
                        spacing=20,
                    )

                    stream = BytesIO()

                    image.save(
                        stream,
                        format="PNG",
                    )

                finally:
                    image.close()

                extraction = ExtractionResult.model_validate(
                    {
                        "document_type": "INVOICE",
                        "outcome": "SUCCESS",
                        "method": "MOCK",
                        "invoice": {
                            "invoice_number": number,
                            "supplier_name": supplier,
                            "invoice_date": today,
                            "currency": "EGP",
                            "line_items": [
                                {
                                    "description": "Demo item",
                                    "quantity": "2",
                                    "unit_price": "50",
                                    "line_total": "100",
                                }
                            ],
                            "subtotal": "100",
                            "tax_amount": "10",
                            "discount_amount": "0",
                            "total_amount": total,
                        },
                        "confidences": [
                            {
                                "field": "total_amount",
                                "score": confidence,
                            }
                        ],
                    }
                )

                prepared.append(
                    (
                        name,
                        stream.getvalue(),
                        extraction,
                        status,
                    )
                )

            self._check_capacity(
                len(prepared),
                sum(
                    len(item[1])
                    for item in prepared
                ),
            )

            for (
                name,
                content,
                extraction,
                status,
            ) in prepared:

                self.add(
                    company,
                    user,
                    "INVOICE",
                    name,
                    "image/png",
                    content,
                    extraction=extraction,
                    status=status,
                    fixture=True,
                )

            return len(prepared)


workspace = MemoryWorkspace()