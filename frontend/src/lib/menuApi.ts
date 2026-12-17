export type MenuCategory = "lauk" | "gorengan" | "minuman" | "lainnya" | "paket";

export interface MenuItem {
  id: number;
  name: string;
  category: MenuCategory;
  price: number;
  is_active: boolean;
  sort_order: number;
  image?: string | null;
}

// Kunci harus sama dengan Category di backend (apps/menu/models.py)
export const CATEGORY_OPTIONS: { value: MenuCategory; label: string }[] = [
  { value: "paket", label: "Paket" },
  { value: "lauk", label: "Lauk" },
  { value: "gorengan", label: "Gorengan" },
  { value: "minuman", label: "Minuman" },
  { value: "lainnya", label: "Lainnya" },
];

export const categoryLabel = (value: MenuCategory) => CATEGORY_OPTIONS.find((c) => c.value === value)?.label ?? value;
