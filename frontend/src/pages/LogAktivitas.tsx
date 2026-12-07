import "@mantine/dates/styles.css";
import "dayjs/locale/id";

import { Alert, Button, Center, Code, Group, Loader, Modal, Pagination, Select, Stack, Table, Text, Title } from "@mantine/core";
import { DatePickerInput, DatesProvider, type DatesRangeValue } from "@mantine/dates";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { useState } from "react";
import { api, errorMessage } from "../lib/api";
import type { Paginated } from "../lib/employeeTypes";

const PAGE_SIZE = 25;

interface Entry {
  id: number;
  created_at: string;
  user_name: string;
  action: string;
  action_label: string;
  summary: string;
  object_type: string;
  object_id: string;
  detail: Record<string, unknown>;
}

export function LogAktivitas() {
  const [action, setAction] = useState<string | null>(null);
  const [range, setRange] = useState<DatesRangeValue>([null, null]);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Entry | null>(null);

  const actions = useQuery({
    queryKey: ["audit", "actions"],
    queryFn: async () => (await api.get<{ value: string; label: string }[]>("/audit/actions/")).data,
    staleTime: Infinity,
  });

  const [from, to] = range;
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["audit", { action, from, to, page }],
    queryFn: async () =>
      (
        await api.get<Paginated<Entry>>("/audit/", {
          params: {
            action: action || undefined,
            date_from: from ? dayjs(from).format("YYYY-MM-DD") : undefined,
            date_to: to ? dayjs(to).format("YYYY-MM-DD") : undefined,
            page,
          },
        })
      ).data,
    placeholderData: keepPreviousData,
  });

  const count = data?.count ?? 0;
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  const filtered = Boolean(action || from || to);

  return (
    <DatesProvider settings={{ locale: "id", firstDayOfWeek: 1 }}>
      <Stack gap="lg">
        <Title order={2}>Log aktivitas</Title>
        <Group align="flex-end">
          <Select
            size="md"
            w={240}
            label="Aksi"
            placeholder="Semua aksi"
            data={(actions.data ?? []).map((a) => ({ value: a.value, label: a.label }))}
            value={action}
            onChange={(v) => {
              setAction(v);
              setPage(1);
            }}
            clearable
          />
          <DatePickerInput
            size="md"
            w={280}
            type="range"
            label="Tanggal"
            placeholder="Semua tanggal"
            valueFormat="DD MMM YYYY"
            value={range}
            onChange={(v) => {
              setRange(v);
              setPage(1);
            }}
            clearable
          />
        </Group>

        {isLoading ? (
          <Center py="xl">
            <Loader />
          </Center>
        ) : isError && !data ? (
          <Alert color="red" title="Log aktivitas tidak dapat dimuat">
            <Stack gap="sm" align="flex-start">
              <Text>{errorMessage(error)}</Text>
              <Button variant="default" onClick={() => refetch()}>
                Coba lagi
              </Button>
            </Stack>
          </Alert>
        ) : count === 0 ? (
          <Text c="dimmed" py="xl" ta="center">
            {filtered ? "Tidak ada aktivitas yang cocok." : "Belum ada aktivitas tercatat."}
          </Text>
        ) : (
          <>
            <Table.ScrollContainer minWidth={760}>
              <Table verticalSpacing="sm" highlightOnHover>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Waktu</Table.Th>
                    <Table.Th>Pengguna</Table.Th>
                    <Table.Th>Aksi</Table.Th>
                    <Table.Th>Keterangan</Table.Th>
                    <Table.Th />
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data?.results.map((e) => (
                    <Table.Tr key={e.id}>
                      <Table.Td>{dayjs(e.created_at).format("DD/MM/YYYY HH:mm")}</Table.Td>
                      <Table.Td>{e.user_name}</Table.Td>
                      <Table.Td fw={500}>{e.action_label}</Table.Td>
                      <Table.Td>{e.summary || "-"}</Table.Td>
                      <Table.Td>
                        <Group justify="flex-end">
                          <Button size="sm" variant="subtle" onClick={() => setSelected(e)}>
                            Detail
                          </Button>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
            <Group justify="space-between">
              <Text c="dimmed" size="sm">
                {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, count)} dari {count} aktivitas
              </Text>
              {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
            </Group>
          </>
        )}

        <Modal opened={selected !== null} onClose={() => setSelected(null)} title={selected?.action_label} centered>
          {selected && (
            <Stack gap="sm">
              <Text size="sm" c="dimmed">
                {dayjs(selected.created_at).format("DD/MM/YYYY HH:mm:ss")} oleh {selected.user_name}
                {selected.object_type ? ` · ${selected.object_type} #${selected.object_id}` : ""}
              </Text>
              <Code block>{JSON.stringify(selected.detail, null, 2)}</Code>
              <Group justify="flex-end">
                <Button variant="default" onClick={() => setSelected(null)}>
                  Tutup
                </Button>
              </Group>
            </Stack>
          )}
        </Modal>
      </Stack>
    </DatesProvider>
  );
}
