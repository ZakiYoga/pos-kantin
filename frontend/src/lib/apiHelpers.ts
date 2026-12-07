import axios from "axios";
import { api } from "./api";

// Error validasi DRF (400) -> { namaField: "pesan pertama" }
export function fieldErrors(error: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (axios.isAxiosError(error) && error.response?.status === 400 && typeof error.response.data === "object") {
    for (const [key, value] of Object.entries(error.response.data as Record<string, unknown>)) {
      out[key] = Array.isArray(value) ? String(value[0]) : String(value);
    }
  }
  return out;
}

// Unduh file dari endpoint yang butuh token (tidak bisa lewat link biasa)
export async function downloadFile(url: string, filename: string) {
  const res = await api.get<Blob>(url, { responseType: "blob" });
  const href = URL.createObjectURL(res.data);
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(href);
}
