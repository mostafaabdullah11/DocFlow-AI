import { useUiText } from "../context/LanguageContext";
import AriesWorkspace from "../components/layout/AriesWorkspace";

import LiveDocumentUpload from "../components/documents/LiveDocumentUpload";


export default function LiveUploadPage() {
  const uiText = useUiText();


  return (
    <AriesWorkspace
      active="upload"
      title={uiText("Upload Document")}
      description="Add an invoice or purchase order to your workspace."
    >
      <LiveDocumentUpload />
    </AriesWorkspace>
  );
}