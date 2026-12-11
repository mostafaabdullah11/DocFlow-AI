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

declare module "virtual:docflow-gui" {
  export const showcaseMarkup: string;
  export const logoLight: string;

  export const logoDark: string;

  export const navigationIcons: Readonly<
    Record<string, string>
  >;
}