export interface Shift {
  id: number;
  name: string;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

export interface Position {
  id: number;
  name: string;
  is_active: boolean;
}

export interface Employee {
  id: number;
  nik: string;
  name: string;
  department: string;
  position: number;
  position_name: string;
  shift: number;
  shift_name: string;
  is_active: boolean;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ImportResult {
  total: number;
  created: number;
  updated: number;
  failed: number;
  new_positions: number;
  errors: { row: number; nik: string; message: string }[];
}
