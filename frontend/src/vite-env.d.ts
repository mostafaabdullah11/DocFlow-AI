/// <reference types="vite/client" />

interface ImportMetaEnv {

  readonly VITE_API_BASE_URL?: string;

  readonly VITE_DOCUMENTS_MODE?:
    | "demo"
    | "local"
    | "live";

}

interface ImportMeta {

  readonly env: ImportMetaEnv;

}