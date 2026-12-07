export type Role = "super_admin" | "petugas_kantin" | "tablet";

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: Role;
}

export interface AppSetting {
  key: string;
  type: "int" | "bool";
  label: string;
  description: string;
  value: number | boolean;
}

export const ROLE_LABEL: Record<Role, string> = {
  super_admin: "Super Admin",
  petugas_kantin: "Petugas Kantin",
  tablet: "Tablet",
};

// Halaman awal setiap role setelah login
export const homePath = (role: Role) => (role === "tablet" ? "/tablet" : role === "petugas_kantin" ? "/kasir" : "/");
