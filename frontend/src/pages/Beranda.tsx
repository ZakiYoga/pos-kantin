import { Alert, Button, Center, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { rupiah } from "../lib/format";

interface Today {
  business_date: string;
  employees_in_scope: number;
  took: number;
  pending: number;
  not_yet: number;
  transactions: number;
  total_allowance_used: number;
  total_kekurangan: number;
}

function Stat({ label, value, note, big }: { label: string; value: string; note?: string; big?: boolean }) {
  return (
    <Paper withBorder p="lg">
      <Text c="dimmed">{label}</Text>
      <Text fz={big ? 40 : 34} fw={700} lh={1.2}>
        {value}
      </Text>
      {note && (
        <Text size="sm" c="dimmed">
          {note}
        </Text>
      )}
    </Paper>
  );
}

export function Beranda() {
  const navigate = useNavigate();
  const { data, isLoading, isError, error, refetch, dataUpdatedAt } = useQuery({
    queryKey: ["dashboard", "today"],
    queryFn: async () => (await api.get<Today>("/dashboard/today/")).data,
    refetchInterval: 15_000,
  });

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Beranda</Title>
          <Text c="dimmed">
            {new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
          </Text>
        </div>
        <Button onClick={() => navigate("/kasir")}>Buka kasir</Button>
      </Group>

      {isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : isError || !data ? (
        <Alert color="red" title="Ringkasan hari ini tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(error)}</Text>
            <Button variant="default" onClick={() => refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : (
        <>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <Stat label="Sudah ambil" value={String(data.took)} note={`dari ${data.employees_in_scope} karyawan`} />
            <Stat label="Menunggu tanda tangan" value={String(data.pending)} />
            <Stat label="Belum ambil" value={String(data.not_yet)} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <Stat label="Kekurangan tunai hari ini" value={rupiah(data.total_kekurangan)} big />
            <Stat label="Kuota terpakai" value={rupiah(data.total_allowance_used)} />
            <Stat label="Transaksi selesai" value={String(data.transactions)} />
          </SimpleGrid>
          <Text size="sm" c="dimmed">
            Diperbarui otomatis tiap 15 detik. Terakhir {new Date(dataUpdatedAt).toLocaleTimeString("id-ID")}.
          </Text>
        </>
      )}
    </Stack>
  );
}
