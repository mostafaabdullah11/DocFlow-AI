
from contextlib import contextmanager, nullcontext

from fastapi import HTTPException
from sqlalchemy import text

from app.core.permissions import check_permission

from app.repositories.processing_jobs_repository import tenant

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.repositories.postgres_workspace_repository import (
    document_row,
    full_document,
    lock_company,
)

from app.services.workflow_integration import (
    active_actor,
    approve_in_transaction,
    audit_document,
    document_state,
    notify_approval,
    run_automatic_analysis,
)


class BoundSessionFactory:
    """
    Allow an existing repository operation to run inside
    an already-open transaction without committing early.
    """

    def __init__(self, session):

        self.session = session

    def begin(self):

        return nullcontext(self.session)

    def __call__(self):

        return nullcontext(self.session)


class ReleaseWorkflow(PostgresWorkflow):

    @contextmanager
    def transaction(self, company):

        with self.sessions().begin() as session:

            session.execute(
                text("SET LOCAL ROLE docflow_app")
            )

            tenant(session, company)

            lock_company(
                session,
                company,
            )

            yield session

    @staticmethod
    def repository(session):

        return PostgresWorkflow(
            BoundSessionFactory(session)
        )

    @staticmethod
    def ensure_available(
        session,
        company,
        document_id,
    ):

        doc = document_state(
            session,
            company,
            document_id,
        )

        if doc["archived_at"] is not None:

            raise HTTPException(
                409,
                "Archived documents are read-only.",
            )

        return doc

    @staticmethod
    def current(
        session,
        company,
        document_id,
    ):

        return full_document(
            session,
            document_row(
                session,
                company,
                document_id,
            ),
        )

    def begin_processing(
        self,
        company,
        user,
        document_id,
        *,
        retry=False,
        durable=False,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "documents:edit",
            )

            before = self.ensure_available(
                session,
                company,
                document_id,
            )

            revision = self.repository(
                session
            ).begin_processing(
                company,
                user,
                document_id,
                retry=retry,
                durable=True,
            )

            if revision != before["updated_at"]:

                audit_document(
                    session,
                    before,
                    actor,
                    (
                        "document.reprocess"
                        if retry
                        else "document.process"
                    ),
                    {
                        "status_from": before["status"],
                        "status_to": "PROCESSING",
                    },
                )

            return revision

    def finish_processing(
        self,
        company,
        document_id,
        revision,
        output,
        *,
        transaction=None,
    ):

        context = (
            nullcontext(transaction)
            if transaction is not None
            else self.transaction(company)
        )

        with context as session:

            tenant(
                session,
                company,
            )

            lock_company(
                session,
                company,
            )

            self.ensure_available(
                session,
                company,
                document_id,
            )

            saved = self.repository(
                session
            ).finish_processing(
                company,
                document_id,
                revision,
                output,
                transaction=session,
            )

            if not saved:

                return False

            if output.outcome != "FAILED":

                run_automatic_analysis(
                    session,
                    company,
                    document_id,
                )

            return True

    def save(
        self,
        company,
        user,
        document_id,
        request,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "documents:edit",
            )

            before = self.ensure_available(
                session,
                company,
                document_id,
            )

            self.repository(session).save(
                company,
                user,
                document_id,
                request,
            )

            if before["status"] == "REJECTED":

                session.execute(
                    text("""
                        UPDATE documents
                        SET rejected_by = NULL,
                            rejected_at = NULL,
                            rejection_reason = NULL
                        WHERE company_id = :company
                          AND id = :document
                    """),
                    {
                        "company": company,
                        "document": document_id,
                    },
                )

            analysis_ready = run_automatic_analysis(
                session,
                company,
                document_id,
                user,
            )

            after = document_state(
                session,
                company,
                document_id,
            )

            audit_document(
                session,
                after,
                actor,
                "document.edit",
                {
                    "field_names": sorted(
                        request.data.model_fields_set
                    ),
                    "status_from": before["status"],
                    "status_to": after["status"],
                    "financial_changes": {
                        label: {
                            "old": before[key],
                            "new": after[key],
                        }
                        for label, key in (
                            ("total_amount", "amount"),
                            ("subtotal", "subtotal"),
                            ("tax_amount", "tax_amount"),
                            ("discount_amount", "discount_amount"),
                        )
                        if before[key] != after[key]
                    },
                    "analysis_ready": analysis_ready,
                },
            )

            return self.current(
                session,
                company,
                document_id,
            )

    def review(
        self,
        company,
        user,
        document_id,
        revision,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "documents:review",
            )

            before = self.ensure_available(
                session,
                company,
                document_id,
            )

            self.repository(session).review(
                company,
                user,
                document_id,
                revision,
            )

            analysis_ready = run_automatic_analysis(
                session,
                company,
                document_id,
                user,
            )

            after = document_state(
                session,
                company,
                document_id,
            )

            audit_document(
                session,
                after,
                actor,
                "document.review",
                {
                    "status_from": before["status"],
                    "status_to": after["status"],
                    "analysis_ready": analysis_ready,
                },
            )

            if analysis_ready:

                notify_approval(
                    session,
                    after,
                    "N3",
                    "Document awaiting approval",
                    "A reviewed document is ready for approval.",
                )

            return self.current(
                session,
                company,
                document_id,
            )

    def approve(
        self,
        company,
        user,
        document_id,
        revision,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "documents:approve",
            )

            self.ensure_available(
                session,
                company,
                document_id,
            )

            return approve_in_transaction(
                session,
                company,
                user,
                document_id,
                revision,
            )

    def match(
        self,
        company,
        user,
        request,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "matches:manage",
            )

            invoice = self.ensure_available(
                session,
                company,
                request.invoice_document_id,
            )

            self.ensure_available(
                session,
                company,
                request.po_document_id,
            )

            result = self.repository(
                session
            ).match(
                company,
                user,
                request,
            )

            audit_document(
                session,
                invoice,
                actor,
                "match.create",
                {
                    "po_document_id": str(
                        request.po_document_id
                    ),
                },
            )

            return result

    def remove_match(
        self,
        company,
        user,
        document_id,
        match_id,
        revision,
    ):

        with self.transaction(company) as session:

            actor = active_actor(
                session,
                company,
                user,
            )

            check_permission(
                actor.role,
                "matches:manage",
            )

            document = self.ensure_available(
                session,
                company,
                document_id,
            )

            result = self.repository(
                session
            ).remove_match(
                company,
                user,
                document_id,
                match_id,
                revision,
            )

            audit_document(
                session,
                document,
                actor,
                "match.delete",
                {
                    "match_id": str(match_id),
                },
            )

            return result


def get_release_workflow():

    return ReleaseWorkflow()
