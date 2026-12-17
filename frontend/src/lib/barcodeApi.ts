import axios from "axios";
import { api, errorMessage } from "./api";

export interface BarcodeEmployee {
  id: number;
  nip: string;
  name: string;
  position_name: string;
  shift_name: string;
  has_barcode: boolean;
  issued_at: string | null;
  department: string;
}

// Kunci harus sama dengan LAYOUTS di backend (apps/barcodes/rendering.py)
export const LAYOUT_OPTIONS = [
  { value: "card", label: "Kartu 85,6 × 54 mm" },
  { value: "label_60x30", label: "Label 60 × 30 mm" },
  { value: "label_50x25", label: "Label 50 × 25 mm" },
];

export const MAX_PRINT = 500;

function firstMessage(data: unknown): string | null {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.length ? firstMessage(data[0]) : null;
  if (data && typeof data === "object") {
    const record = data as Record<string, unknown>;
    if (record.detail) return firstMessage(record.detail);
    for (const value of Object.values(record)) {
      const msg = firstMessage(value);
      if (msg) return msg;
    }
  }
  return null;
}

// Error dari request berformat blob dibaca dulu sebagai JSON agar pesan server tampil
export async function pdfErrorMessage(error: unknown): Promise<string> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const msg = firstMessage(JSON.parse(await error.response.data.text()));
      if (msg) return msg;
    } catch {
      /* abaikan, pakai pesan umum */
    }
  }
  return errorMessage(error);
}

export async function downloadCardsPdf(employeeIds: number[], layout: string) {
  try {
    const res = await api.post<Blob>("/barcodes/pdf/", { employee_ids: employeeIds, layout }, { responseType: "blob" });
    const href = URL.createObjectURL(res.data);
    const link = document.createElement("a");
    link.href = href;
    link.download = "kartu-barcode.pdf";
    link.click();
    URL.revokeObjectURL(href);
  } catch (err) {
    throw new Error(await pdfErrorMessage(err));
  }
}

// Ambil pesan error satu field dari respons validasi DRF (400)
export function fieldErrorOf(error: unknown, field: string): string | null {
  if (axios.isAxiosError(error) && error.response?.status === 400) {
    const value = (error.response.data as Record<string, unknown> | undefined)?.[field];
    if (Array.isArray(value) && value.length) return String(value[0]);
    if (typeof value === "string") return value;
  }
  return null;
}
