/** Centralized public links shared by the Website landing page and Offline Download Hub. */

export const REPO_URL =
  import.meta.env.VITE_REPO_URL?.trim() || "https://github.com/mukundkhandelwal463/Law_AI";

export const DESKTOP_RELEASES_URL =
  import.meta.env.VITE_DESKTOP_RELEASES_URL?.trim() || `${REPO_URL}/releases/latest`;

/** Set VITE_MODEL_DOWNLOAD_URL at build time once a public GGUF host URL is published. */
export const MODEL_DOWNLOAD_URL = import.meta.env.VITE_MODEL_DOWNLOAD_URL?.trim() || "";

export const OLLAMA_WINDOWS_URL = "https://ollama.com/download/windows";
export const OLLAMA_LIBRARY_URL = "https://ollama.com/library/qwen2.5";
