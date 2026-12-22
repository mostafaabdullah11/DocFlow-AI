import { useUiText } from "../context/LanguageContext";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentUpload from "../components/documents/DocumentUpload";

export default function UploadPage() {
  const uiText = useUiText();

    return (
        <AriesWorkspace
            active="upload"
            title={uiText("Upload Document")}
            description="Add an invoice or purchase order to your workspace."
        >
            <DocumentUpload />
        </AriesWorkspace>
    );
}
