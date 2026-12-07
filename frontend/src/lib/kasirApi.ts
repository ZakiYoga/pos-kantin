export interface ScanEmployee {
  id: number;
  nik: string;
  name: string;
  position_name: string;
  shift_name: string;
}

export interface ScanResult {
  employee: ScanEmployee;
  allowance: number;
}

// Karyawan yang sudah dipindai di kasir (kode disimpan di memori sampai transaksi dikirim)
export interface ScannedPerson extends ScanResult {
  code: string;
}

export type TransactionStatus = "draft" | "menunggu_ttd" | "selesai" | "batal";

export interface TransactionDetail {
  id: number;
  business_date: string;
  status: TransactionStatus;
  shift_name: string;
  total: number;
  jatah_dipakai: number;
  kekurangan: number;
  created_at: string;
  petugas_name: string;
  void_reason: string;
  items: { id: number; name: string; price: number; qty: number; subtotal: number }[];
  participants: { id: number; employee_id: number; nik: string; name: string; jatah_dipakai: number; signed: boolean }[];
}

// Pratinjau di layar; hasil resmi tetap dihitung server (apps/transactions/services.py: calculate)
export function calculate(total: number, allowance: number) {
  return {
    used: Math.min(total, allowance),
    shortfall: Math.max(total - allowance, 0),
    forfeited: Math.max(allowance - total, 0),
  };
}
