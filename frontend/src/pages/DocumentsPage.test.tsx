
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import {
    cleanup,
    render,
    screen,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import "@testing-library/jest-dom/vitest";

import DocumentsPage from "./DocumentsPage";

// Isolate the Documents page from authentication and sidebar.
vi.mock("../components/layout/AriesWorkspace", () => ({
    default: ({
        title,
        children,
        action,
    }: {
        title: string;
        children: ReactNode;
        action?: ReactNode;
    }) => (
        <main>
            <h1>{title}</h1>
            {action}
            {children}
        </main>
    ),
}));

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

function renderPage() {
    const user = userEvent.setup();

    render(
        <MemoryRouter>
            <DocumentsPage />
        </MemoryRouter>
    );

    return user;
}

function documentRows() {
    const table = screen.getByRole("table", {
        name: "Documents table",
    });

    return within(table).getAllByRole("row").slice(1);
}

describe("DocumentsPage", () => {
    it("displays five documents on the first page", () => {
        renderPage();

        expect(
            screen.getByRole("heading", { name: "Documents" })
        ).toBeInTheDocument();

        expect(documentRows()).toHaveLength(5);

        expect(
            screen.getByText("Showing 1–5 of 12 documents")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Page 1 of 3")
        ).toBeInTheDocument();
    });

    it("identifies the records as demo data", () => {
        renderPage();

        expect(
            screen.getByText("Demo data")
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /No documents are retrieved from the server/
            )
        ).toBeInTheDocument();
    });

    it("searches by filename", async () => {
        const user = renderPage();

        await user.type(
            screen.getByRole("textbox", {
                name: "Search documents",
            }),
            "equipment_order"
        );

        expect(documentRows()).toHaveLength(1);

        expect(
            screen.getByText("equipment_order.pdf")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Showing 1–1 of 1 documents")
        ).toBeInTheDocument();
    });

    it("filters invoices", async () => {
        const user = renderPage();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document type",
            }),
            "INVOICE"
        );

        expect(
            screen.getByText("Showing 1–5 of 6 documents")
        ).toBeInTheDocument();

        expect(documentRows()).toHaveLength(5);
    });

    it("filters purchase orders", async () => {
        const user = renderPage();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document type",
            }),
            "PO"
        );

        expect(
            screen.getByText("Showing 1–5 of 6 documents")
        ).toBeInTheDocument();

        expect(
            screen.getByText("purchase_order_1024.pdf")
        ).toBeInTheDocument();
    });

    it("filters by status", async () => {
        const user = renderPage();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document status",
            }),
            "APPROVED"
        );

        expect(documentRows()).toHaveLength(3);

        expect(
            screen.getByText("Showing 1–3 of 3 documents")
        ).toBeInTheDocument();
    });

    it("combines search, type and status", async () => {
        const user = renderPage();

        await user.type(
            screen.getByRole("textbox", {
                name: "Search documents",
            }),
            "purchase_order"
        );

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document type",
            }),
            "PO"
        );

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document status",
            }),
            "APPROVED"
        );

        expect(documentRows()).toHaveLength(1);

        expect(
            screen.getByText("purchase_order_1024.pdf")
        ).toBeInTheDocument();
    });

    it("navigates through pagination", async () => {
        const user = renderPage();

        const next = screen.getByRole("button", {
            name: "Next",
        });

        const previous = screen.getByRole("button", {
            name: "Previous",
        });

        expect(previous).toBeDisabled();

        await user.click(next);

        expect(
            screen.getByText("Page 2 of 3")
        ).toBeInTheDocument();

        expect(
            screen.getByText("purchase_order_draft.pdf")
        ).toBeInTheDocument();

        await user.click(next);

        expect(
            screen.getByText("Page 3 of 3")
        ).toBeInTheDocument();

        expect(documentRows()).toHaveLength(2);
        expect(next).toBeDisabled();

        await user.click(previous);

        expect(
            screen.getByText("Page 2 of 3")
        ).toBeInTheDocument();
    });

    it("resets pagination when a filter changes", async () => {
        const user = renderPage();

        await user.click(
            screen.getByRole("button", { name: "Next" })
        );

        await user.type(
            screen.getByRole("textbox", {
                name: "Search documents",
            }),
            "equipment_order"
        );

        expect(
            screen.getByText("Page 1 of 1")
        ).toBeInTheDocument();
    });

    it("resets all filters", async () => {
        const user = renderPage();

        await user.type(
            screen.getByRole("textbox", {
                name: "Search documents",
            }),
            "invoice"
        );

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Filter by document type",
            }),
            "INVOICE"
        );

        await user.click(
            screen.getByRole("button", { name: "Reset" })
        );

        expect(
            screen.getByRole("textbox", {
                name: "Search documents",
            })
        ).toHaveValue("");

        expect(
            screen.getByRole("combobox", {
                name: "Filter by document type",
            })
        ).toHaveValue("ALL");

        expect(
            screen.getByText("Showing 1–5 of 12 documents")
        ).toBeInTheDocument();
    });

    it("displays an empty state when nothing matches", async () => {
        const user = renderPage();

        await user.type(
            screen.getByRole("textbox", {
                name: "Search documents",
            }),
            "nonexistent_xyz"
        );

        expect(
            screen.getByRole("status")
        ).toHaveTextContent(
            "No documents match your filters."
        );

        expect(
            screen.getByText("Showing 0–0 of 0 documents")
        ).toBeInTheDocument();
    });

    it("links to the upload page", () => {
        renderPage();

        expect(
            screen.getByRole("link", {
                name: "Upload Document",
            })
        ).toHaveAttribute("href", "/upload");
    });
});
