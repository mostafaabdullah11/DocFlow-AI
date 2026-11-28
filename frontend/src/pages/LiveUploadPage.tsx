import AriesWorkspace from "../components/layout/AriesWorkspace";

import LiveDocumentUpload from "../components/documents/LiveDocumentUpload";


export default function LiveUploadPage() {

  return (
    <AriesWorkspace
      active="upload"
      title="Upload Document"
      description="Add an invoice or purchase order to your workspace."
    >
      <LiveDocumentUpload />
    </AriesWorkspace>
  );
}