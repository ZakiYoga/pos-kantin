export interface QueueItem {
  id: number; // id partisipan (pemilik barcode) yang akan menandatangani
  transaction_id: number;
  name: string;
  nip: string;
  shared_with: string[]; // pemilik barcode lain pada transaksi yang sama
  items: { id: number; name: string; price: number; qty: number; subtotal: number }[];
  total: number;
  allowance_used: number;
  kekurangan: number;
  allowance: number;
}

export const POLL_MS = 1500;
