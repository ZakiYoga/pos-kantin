import { Button, Center, Stack, Text, Title } from "@mantine/core";
import { useAuth } from "../lib/auth";

// Placeholder: layar tanda tangan dibangun di Tahap 6
export function TabletPlaceholder() {
  const { logout } = useAuth();
  return (
    <Center mih="100vh" p="md">
      <Stack align="center" gap="sm">
        <Title order={2}>Tablet tanda tangan</Title>
        <Text c="dimmed">Layar ini belum tersedia.</Text>
        <Button variant="default" onClick={logout}>
          Keluar
        </Button>
      </Stack>
    </Center>
  );
}
