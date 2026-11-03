
import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import type { DocumentType } from "../../types/documents";

const MAX_FILE_SIZE = 10 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png"];

const ALLOWED_TYPES = [
    "application/pdf",
    "image/jpeg",
    "image/png",
];

export default function DocumentUpload() {
    const fileInputRef = useRef<HTMLInputElement>(null);

    const [file, setFile] = useState<File | null>(null);
    const [documentType, setDocumentType] =
        useState<DocumentType>("INVOICE");
    const [error, setError] = useState("");
    const [isDragging, setIsDragging] = useState(false);
    const [submitted, setSubmitted] = useState(false);

    function validateFile(selected: File): string | null {
        const extension = selected.name
            .toLowerCase()
            .slice(selected.name.lastIndexOf("."));

        if (
            !ALLOWED_EXTENSIONS.includes(extension) ||
            !ALLOWED_TYPES.includes(selected.type)
        ) {
            return "Only PDF, JPG, JPEG, and PNG files are supported.";
        }

        if (selected.size === 0) {
            return "The selected file is empty.";
        }

        if (selected.size > MAX_FILE_SIZE) {
            return "File size must not exceed 10 MB.";
        }

        return null;
    }

    function handleFile(selected?: File) {
        setSubmitted(false);

        if (!selected) return;

        const validationError = validateFile(selected);

        if (validationError) {
            setFile(null);
            setError(validationError);
            return;
        }

        setFile(selected);
        setError("");
    }

    function handleChange(event: ChangeEvent<HTMLInputElement>) {
        handleFile(event.target.files?.[0]);
        event.target.value = "";
    }

    function handleDrop(event: DragEvent<HTMLDivElement>) {
        event.preventDefault();
        setIsDragging(false);
        handleFile(event.dataTransfer.files[0]);
    }

    function handleSubmit() {
        if (!file) {
            setError("Please select a document first.");
            return;
        }

        setSubmitted(true);
        setError("");
    }

    return (
        <section className="aries-panel">
            <div className="aries-panel-header">
                <div>
                    <span className="aries-eyebrow">
                        DOCUMENT UPLOAD
                    </span>
                    <h3>Select a document</h3>
                    <p>
                        Choose an invoice or purchase order to prepare
                        for processing.
                    </p>
                </div>
            </div>

            <div style={{ display: "grid", gap: 20 }}>
                <label>
                    <strong>Document type</strong>
                    <select
                        value={documentType}
                        onChange={(event) => {
                            setDocumentType(
                                event.target.value as DocumentType
                            );
                            setSubmitted(false);
                        }}
                        style={{
                            display: "block",
                            marginTop: 8,
                            padding: 12,
                            width: "100%",
                            borderRadius: 10,
                            border: "1px solid #d5dce5",
                            background: "#fff",
                            color: "#243247",
                        }}
                    >
                        <option value="INVOICE">Invoice</option>
                        <option value="PO">Purchase Order</option>
                    </select>
                </label>

                <div
                    onDragOver={(event) => {
                        event.preventDefault();
                        setIsDragging(true);
                    }}
                    onDragLeave={() => setIsDragging(false)}
                    onDrop={handleDrop}
                    style={{
                        border: `2px dashed ${isDragging ? "#3a82cc" : "#cbd5e1"
                            }`,
                        borderRadius: 16,
                        background: isDragging ? "#eff6ff" : "#f8fafc",
                        padding: 36,
                        textAlign: "center",
                    }}
                >
                    <input
                        ref={fileInputRef}
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png"
                        onChange={handleChange}
                        style={{ display: "none" }}
                        aria-label="Choose document"
                    />

                    <p style={{ fontWeight: 600 }}>
                        Drag and drop your document here
                    </p>
                    <p>or select a file from your computer</p>

                    <button
                        type="button"
                        className="aries-btn aries-btn--primary"
                        onClick={() => fileInputRef.current?.click()}
                    >
                        Browse files
                    </button>

                    <p style={{ marginTop: 14, fontSize: 13 }}>
                        PDF, JPG, JPEG, PNG · Maximum 10 MB
                    </p>
                </div>

                {file && (
                    <div role="status">
                        <strong>Selected file:</strong> {file.name}
                        <p>
                            Size: {(file.size / 1024 / 1024).toFixed(2)} MB
                        </p>
                        <button
                            type="button"
                            onClick={() => {
                                setFile(null);
                                setSubmitted(false);
                            }}
                        >
                            Remove file
                        </button>
                    </div>
                )}

                {error && (
                    <p role="alert" style={{ color: "#b42318" }}>
                        {error}
                    </p>
                )}

                <button
                    type="button"
                    className="aries-btn aries-btn--primary"
                    onClick={handleSubmit}
                    disabled={!file}
                >
                    Prepare document
                </button>

                {submitted && file && (
                    <div role="status">
                        <strong>Document ready for integration.</strong>
                        <p>
                            {file.name} ({documentType}) passed local
                            validation. No file has been uploaded to the
                            server yet.
                        </p>
                    </div>
                )}
            </div>
        </section>
    );
}
