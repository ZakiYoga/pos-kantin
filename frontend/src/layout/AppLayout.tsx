import { AppShell, Burger, Button, Group, NavLink, Stack, Text, Title } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { IconLogout, IconUserCircle } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { NAV_ITEMS } from "../lib/nav";
import { ROLE_LABEL } from "../lib/types";
import { useIdleLogout } from "../lib/useIdleLogout";

export function AppLayout() {
  const { user, logout } = useAuth();
  const [opened, { toggle, close }] = useDisclosure();
  const [desktopOpened, { toggle: toggleDesktop, open: openDesktop, close: closeDesktop }] = useDisclosure(true);
  const location = useLocation();
  const navigate = useNavigate();

  // Batas diam sebelum keluar otomatis diatur super_admin di Pengaturan (0 = nonaktif)
  const config = useQuery({
    queryKey: ["kasir", "config"],
    queryFn: async () => (await api.get<{ single_tablet_mode: boolean; auto_logout_minutes: number }>("/transactions/config/")).data,
    staleTime: 5 * 60_000,
  });
  const onIdle = useCallback(() => {
    notifications.show({ color: "yellow", message: "Anda keluar otomatis karena tidak ada aktivitas. Silakan masuk lagi." });
    logout();
  }, [logout]);
  useIdleLogout(config.data?.auto_logout_minutes ?? 0, onIdle);

  // Layar kasir memakai seluruh lebar (tablet landscape); menu samping bisa dibuka lewat tombol di header
  useEffect(() => {
    if (location.pathname === "/kasir") closeDesktop();
    else openDesktop();
  }, [location.pathname, closeDesktop, openDesktop]);

  if (!user) return null;
  const items = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: "sm", collapsed: { mobile: !opened, desktop: !desktopOpened } }}
      padding="lg"
    >
      <AppShell.Header>
        <Group h="100%" px="md">
          <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Buka menu" />
          <Burger opened={desktopOpened} onClick={toggleDesktop} visibleFrom="sm" size="sm" aria-label="Buka atau tutup menu" />
          <Title order={4}>POS Kantin</Title>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="md">
        <Stack gap={4} style={{ flex: 1, overflowY: "auto" }}>
          {items.map((item) => (
            <NavLink
              key={item.path}
              label={item.label}
              leftSection={<item.icon size={20} stroke={1.5} />}
              active={location.pathname === item.path}
              onClick={() => {
                navigate(item.path);
                close();
              }}
            />
          ))}
        </Stack>
        <Stack gap="xs" pt="md" style={{ borderTop: "1px solid var(--mantine-color-gray-3)" }}>
          <NavLink
            label={user.full_name}
            description={ROLE_LABEL[user.role]}
            leftSection={<IconUserCircle size={24} stroke={1.5} />}
            active={location.pathname === "/akun"}
            onClick={() => {
              navigate("/akun");
              close();
            }}
          />
          <Button variant="default" leftSection={<IconLogout size={18} stroke={1.5} />} onClick={logout}>
            Keluar
          </Button>
        </Stack>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
