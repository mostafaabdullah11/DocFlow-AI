
import { afterEach, describe, expect, it, vi } from "vitest";
import {
    cleanup,
    fireEvent,
    render,
    screen,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";

import DocumentUpload from "./DocumentUpload";

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

function makeFile(
    name: string,
    type: string,
    size = 1024
): File {
    return new File([new Uint8Array(size)], name, {
        type,
    });
}

describe("DocumentUpload", () => {
    it("renders the upload form with invoice selected", () => {
        render(<DocumentUpload />);

        expect(
            screen.getByText("Select a document")
        ).toBeInTheDocument();

        expect(screen.getByRole("combobox")).toHaveValue(
            "INVOICE"
        );

        expect(
            screen.getByRole("button", {
                name: "Prepare document",
            })
        ).toBeDisabled();
    });

    it("accepts a valid PDF and prepares it locally", async () => {
        const user = userEvent.setup();
        render(<DocumentUpload />);

        const file = makeFile(
            "invoice.pdf",
            "application/pdf"
        );

        await user.upload(
            screen.getByLabelText("Choose document"),
            file
        );

        expect(
            screen.getByText("invoice.pdf")
        ).toBeInTheDocument();

        await user.click(
            screen.getByRole("button", {
                name: "Prepare document",
            })
        );

        expect(
            screen.getByText(
                "Document ready for integration."
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /No file has been uploaded to the server yet/
            )
        ).toBeInTheDocument();
    });

    it("accepts PNG and JPEG files", async () => {
        const user = userEvent.setup();
        render(<DocumentUpload />);

        const input = screen.getByLabelText(
            "Choose document"
        );

        await user.upload(
            input,
            makeFile("image.png", "image/png")
        );

        expect(
            screen.getByText("image.png")
        ).toBeInTheDocument();

        await user.upload(
            input,
            makeFile("photo.jpg", "image/jpeg")
        );

        expect(
            screen.getByText("photo.jpg")
        ).toBeInTheDocument();
    });

    it("rejects unsupported file types", () => {
        render(<DocumentUpload />);

        fireEvent.change(
            screen.getByLabelText("Choose document"),
            {
                target: {
                    files: [
                        makeFile(
                            "data.json",
                            "application/json"
                        ),
                    ],
                },
            }
        );

        expect(
            screen.getByRole("alert")
        ).toHaveTextContent(
            "Only PDF, JPG, JPEG, and PNG files are supported."
        );

        expect(
            screen.getByRole("button", {
                name: "Prepare document",
            })
        ).toBeDisabled();
    });

    it("rejects files larger than 10 MB", () => {
        render(<DocumentUpload />);

        const largeFile = makeFile(
            "large.pdf",
            "application/pdf"
        );

        Object.defineProperty(largeFile, "size", {
            value: 10 * 1024 * 1024 + 1,
        });

        fireEvent.change(
            screen.getByLabelText("Choose document"),
            {
                target: {
                    files: [largeFile],
                },
            }
        );

        expect(
            screen.getByRole("alert")
        ).toHaveTextContent(
            "File size must not exceed 10 MB."
        );
    });

    it("rejects empty files", () => {
        render(<DocumentUpload />);

        fireEvent.change(
            screen.getByLabelText("Choose document"),
            {
                target: {
                    files: [
                        makeFile(
                            "empty.pdf",
                            "application/pdf",
                            0
                        ),
                    ],
                },
            }
        );

        expect(
            screen.getByRole("alert")
        ).toHaveTextContent(
            "The selected file is empty."
        );
    });

    it("supports drag and drop", () => {
        render(<DocumentUpload />);

        const dropZone = screen.getByText(
            "Drag and drop your document here"
        ).parentElement!;

        fireEvent.dragOver(dropZone);

        fireEvent.drop(dropZone, {
            dataTransfer: {
                files: [
                    makeFile(
                        "dropped.pdf",
                        "application/pdf"
                    ),
                ],
            },
        });

        expect(
            screen.getByText("dropped.pdf")
        ).toBeInTheDocument();
    });

    it("removes a selected file", async () => {
        const user = userEvent.setup();
        render(<DocumentUpload />);

        await user.upload(
            screen.getByLabelText("Choose document"),
            makeFile(
                "invoice.pdf",
                "application/pdf"
            )
        );

        await user.click(
            screen.getByRole("button", {
                name: "Remove file",
            })
        );

        expect(
            screen.queryByText("invoice.pdf")
        ).not.toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Prepare document",
            })
        ).toBeDisabled();
    });

    it("supports purchase orders", async () => {
        const user = userEvent.setup();
        render(<DocumentUpload />);

        await user.selectOptions(
            screen.getByRole("combobox"),
            "PO"
        );

        await user.upload(
            screen.getByLabelText("Choose document"),
            makeFile(
                "order.pdf",
                "application/pdf"
            )
        );

        await user.click(
            screen.getByRole("button", {
                name: "Prepare document",
            })
        );

        expect(
            screen.getByText(
                /order.pdf \(PO\) passed local/
            )
        ).toBeInTheDocument();
    });
});
