import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth, RoleGuard } from "./components/RouteGuards";
import { AppLayout } from "./layout/AppLayout";
import { Barcode } from "./pages/Barcode";
import { Beranda } from "./pages/Beranda";
import { Jabatan } from "./pages/Jabatan";
import { Karyawan } from "./pages/Karyawan";
import { Kasir } from "./pages/Kasir";
import { Laporan } from "./pages/Laporan";
import { LogAktivitas } from "./pages/LogAktivitas";
import { Login } from "./pages/Login";
import { Menu } from "./pages/Menu";
import { Pengaturan } from "./pages/Pengaturan";
import { Riwayat } from "./pages/Riwayat";
import { Tablet } from "./pages/Tablet";
import { Akun } from "./pages/Akun";

const adminOnly = (page: ReactElement) => <RoleGuard roles={["super_admin"]}>{page}</RoleGuard>;

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route element={<RoleGuard roles={["super_admin", "petugas_kantin"]} />}>
          <Route element={<AppLayout />}>
            <Route index element={<Beranda />} />
            <Route path="kasir" element={<Kasir />} />
            <Route path="riwayat" element={<Riwayat />} />
            <Route path="menu" element={<Menu />} />
            <Route path="laporan" element={<Laporan />} />
            <Route path="karyawan" element={adminOnly(<Karyawan />)} />
            <Route path="jabatan" element={adminOnly(<Jabatan />)} />
            <Route path="barcode" element={adminOnly(<Barcode />)} />
            <Route path="log-aktivitas" element={adminOnly(<LogAktivitas />)} />
            <Route path="pengaturan" element={adminOnly(<Pengaturan />)} />
            <Route path="/akun" element={<Akun />} />
          </Route>
        </Route>
        <Route
          path="tablet"
          element={
            <RoleGuard roles={["tablet"]}>
              <Tablet />
            </RoleGuard>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
