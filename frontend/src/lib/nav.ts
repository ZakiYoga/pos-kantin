import {
  IconBarcode,
  IconBriefcase,
  IconCashRegister,
  IconHistory,
  IconHome,
  IconListDetails,
  IconReport,
  IconSettings,
  IconToolsKitchen2,
  IconUsers,
} from "@tabler/icons-react";
import type { Role } from "./types";

// Menu sidebar per role
export const NAV_ITEMS: { label: string; path: string; icon: typeof IconHome; roles: Role[] }[] = [
  { label: "Beranda", path: "/", icon: IconHome, roles: ["super_admin", "petugas_kantin"] },
  { label: "Kasir", path: "/kasir", icon: IconCashRegister, roles: ["super_admin", "petugas_kantin"] },
  { label: "Riwayat", path: "/riwayat", icon: IconHistory, roles: ["super_admin", "petugas_kantin"] },
  { label: "Menu", path: "/menu", icon: IconToolsKitchen2, roles: ["super_admin", "petugas_kantin"] },
  { label: "Karyawan", path: "/karyawan", icon: IconUsers, roles: ["super_admin"] },
  { label: "Jabatan", path: "/jabatan", icon: IconBriefcase, roles: ["super_admin"] },
  { label: "Barcode", path: "/barcode", icon: IconBarcode, roles: ["super_admin"] },
  { label: "Laporan", path: "/laporan", icon: IconReport, roles: ["super_admin", "petugas_kantin"] },
  { label: "Log aktivitas", path: "/log-aktivitas", icon: IconListDetails, roles: ["super_admin"] },
  { label: "Pengaturan", path: "/pengaturan", icon: IconSettings, roles: ["super_admin"] },
];
