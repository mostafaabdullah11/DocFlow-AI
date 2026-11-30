
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentUpload from "../components/documents/DocumentUpload";

export default function UploadPage() {
    return (
        <AriesWorkspace
            active="upload"
            title="Upload Document"
            description="Add an invoice or purchase order to your workspace."
        >
            <DocumentUpload />
        </AriesWorkspace>
    );
}
