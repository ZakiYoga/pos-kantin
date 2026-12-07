// Format rupiah untuk tampilan, mis. 8500 -> "Rp 8.500"
export const rupiah = (amount: number) => `Rp ${amount.toLocaleString("id-ID")}`;
