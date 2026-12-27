/** Centralized public links shared by the Website landing page and Offline Download Hub. */

export const REPO_URL =
  import.meta.env.VITE_REPO_URL?.trim() || "https://github.com/mukundkhandelwal463/Law_AI";

export const DESKTOP_RELEASES_URL =
  import.meta.env.VITE_DESKTOP_RELEASES_URL?.trim() || `${REPO_URL}/releases/latest`;

/** Public Google Drive mirror for bharatlaw-v2-q4_k_m.gguf (override via VITE_MODEL_DOWNLOAD_URL). */
export const MODEL_DOWNLOAD_URL =
  import.meta.env.VITE_MODEL_DOWNLOAD_URL?.trim() ||
  "https://drive.google.com/file/d/1kGzI9WpOLfa5HPNBdRYFU-4FPorJ5osC/view?usp=sharing";

export const OLLAMA_WINDOWS_URL = "https://ollama.com/download/windows";
export const OLLAMA_LIBRARY_URL = "https://ollama.com/library/qwen2.5";
