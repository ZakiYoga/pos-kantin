import { createTheme, type MantineColorsTuple } from "@mantine/core";

// Satu warna aksen (biru). Indeks 5 = warna utama #1C4D8D, indeks 4 = #4988C4 (fokus).
const brand: MantineColorsTuple = [
  "#eef4fb",
  "#d9e6f4",
  "#b3cde9",
  "#86add8",
  "#4988c4",
  "#1c4d8d",
  "#174080",
  "#123468",
  "#0d2750",
  "#091b38",
];

// Ukuran "lg" Mantine (50px) dipakai sebagai default agar area sentuh >= 44px di tablet.
export const theme = createTheme({
  primaryColor: "brand",
  primaryShade: 5,
  colors: { brand },
  fontFamily: "'Inter Variable', system-ui, -apple-system, 'Segoe UI', sans-serif",
  headings: { fontFamily: "'Inter Variable', system-ui, -apple-system, 'Segoe UI', sans-serif", fontWeight: "600" },
  defaultRadius: "sm",
  radius: { xs: "2px", sm: "4px", md: "4px", lg: "4px", xl: "4px" },
  shadows: { xs: "none", sm: "none", md: "none", lg: "none", xl: "none" },
  components: {
    Button: { defaultProps: { size: "lg" } },
    TextInput: { defaultProps: { size: "lg" } },
    PasswordInput: { defaultProps: { size: "lg" } },
    NumberInput: { defaultProps: { size: "lg" } },
    NavLink: { styles: { root: { minHeight: 44 } } },
  },
});
