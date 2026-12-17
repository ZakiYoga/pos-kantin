export interface ScanEmployee {
  id: number;
  nip: string;
  name: string;
  position_name: string;
  shift_name: string;
  is_box_shift: boolean;
  
}

export type TransactionStatus = "draft" | "menunggu_ttd" | "selesai" | "batal";

export interface TransactionDetail {
  id: number;
  kind: "allowance" | "tambahan" | "non_karyawan";
  business_date: string;
  status: TransactionStatus;
  shift_name: string;
  total: number;
  allowance_used: number;
  kekurangan: number;
  allowance: number; // jatah gabungan semua pemilik kartu
  tablet_shown: boolean;
  created_at: string;
  petugas_name: string;
  void_reason: string;
  items: { id: number; menu: number; name: string; price: number; qty: number; subtotal: number }[];
  participants: { id: number; employee_id: number; nip: string; name: string; allowance_used: number; signed: boolean }[];
}

export interface ScanResult {
  kind: "allowance" | "tambahan";
  created: boolean;
  employee: ScanEmployee;
  transaction: TransactionDetail;
}

export interface Queue {
  drafts: TransactionDetail[];
  waiting: TransactionDetail[];
  shown: TransactionDetail | null;
  waiting_people: number;
}

// Pratinjau di layar; hasil resmi tetap dihitung server (apps/transactions/services.py: calculate)
export function calculate(total: number, allowance: number) {
  return {
    used: Math.min(total, allowance),
    shortfall: Math.max(total - allowance, 0),
    forfeited: Math.max(allowance - total, 0),
  };
}