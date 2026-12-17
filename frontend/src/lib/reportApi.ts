import { api } from "./api";
import { pdfErrorMessage } from "./barcodeApi";

export type ReportKind = "allowance" | "ringkasan" | "detail";
export type PeriodKind = "daily" | "weekly" | "monthly";
export type Output = "pdf" | "xlsx";

export interface ReportFilters {
  period: PeriodKind;
  date: string; // YYYY-MM-DD
  shift: string | null;
  employee: string | null;
  position: string | null;
  source?: string | null;
}

interface Head {
  period: { kind: PeriodKind; start: string; end: string; label: string };
  shift: string | null;
}

export interface AllowancePreview extends Head {
  total_rows: number;
  total_allowance_used: number;
  rows: { no: number; date: string; nip: string; name: string; shift: string; allowance_used: number; signed: boolean }[];
}

export interface DetailPreview extends Head {
  total_rows: number;
  totals: { total: number; allowance_used: number; kekurangan: number; n: number };
  status_counts: Record<string, number>;
  rows: {
    date: string;
    time: string;
    participants: { nip: string; name: string; position: string }[];
    items: { name: string; qty: number; price: number }[];
    total: number;
    allowance_used: number;
    kekurangan: number;
    kind_label: string;
    petugas: string;
    status: "draft" | "menunggu_ttd" | "selesai" | "batal";
    status_label: string;
  }[];
}

export interface SummaryPreview extends Head {
  days: number;
  transactions: number;
  employees_in_scope: number;
  took: number;
  not_took: number;
  total_allowance_used: number;
  total_kekurangan: number;
  top_menu: { name: string; qty: number; value: number }[];
  total_beli_karyawan: number;
  total_beli_tamu: number;
  total_setoran: number;
}

export const PREVIEW_ROWS = 20;

export function toParams(kind: ReportKind, f: ReportFilters, output: "json" | Output = "json") {
  return {
    period: f.period,
    date: f.date,
    shift: f.shift || undefined,
    ...(kind === "detail" ? { employee: f.employee || undefined, position: f.position || undefined, source: f.source || undefined } : {}),
    output,
  };
}

export const shortDate = (iso: string) => iso.split("-").reverse().join("/");

export async function downloadReport(kind: ReportKind, f: ReportFilters, output: Output) {
  try {
    const res = await api.get<Blob>(`/reports/${kind}/`, { params: toParams(kind, f, output), responseType: "blob" });
    const match = /filename="([^"]+)"/.exec(String(res.headers["content-disposition"] ?? ""));
    const link = document.createElement("a");
    const href = URL.createObjectURL(res.data);
    link.href = href;
    link.download = match?.[1] ?? `laporan-${kind}.${output}`;
    link.click();
    URL.revokeObjectURL(href);
  } catch (err) {
    throw new Error(await pdfErrorMessage(err));
  }
}
