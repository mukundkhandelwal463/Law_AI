/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_REPO_URL?: string;
  readonly VITE_DESKTOP_RELEASES_URL?: string;
  readonly VITE_MODEL_DOWNLOAD_URL?: string;
  readonly VITE_MODEL_V1_URL?: string;
  readonly VITE_MODEL_V2_URL?: string;
  readonly VITE_MODEL_V3_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
