import { Alert, Button, FileInput, Group, Modal, ScrollArea, Stack, Table, Text } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { downloadFile, fieldErrors } from "../lib/apiHelpers";
import type { ImportResult } from "../lib/employeeTypes";

export function ImportModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (opened) {
      setFile(null);
      setResult(null);
      setError(null);
    }
  }, [opened]);

  const upload = useMutation({
    mutationFn: async (f: File) => {
      const form = new FormData();
      form.append("file", f);
      return (await api.post<ImportResult>("/employees/import/", form)).data;
    },
    onSuccess: (data) => {
      setResult(data);
      queryClient.invalidateQueries({ queryKey: ["employees"] });
      queryClient.invalidateQueries({ queryKey: ["positions"] });
    },
    onError: (err) => setError(fieldErrors(err).file ?? errorMessage(err)),
  });

  const template = useMutation({
    mutationFn: () => downloadFile("/employees/import-template/", "template-karyawan.xlsx"),
    onError: (err) => notifications.show({ color: "red", title: "Gagal mengunduh template", message: errorMessage(err) }),
  });

  return (
    <Modal opened={opened} onClose={onClose} title="Import karyawan dari Excel" size="lg" centered>
      {!result ? (
        <Stack gap="md">
          <Text c="dimmed">
            Kolom: NIK, Nama, Jabatan, Shift, Departemen. NIK yang sudah terdaftar akan diperbarui.
          </Text>
          <Group>
            <Button variant="default" size="md" onClick={() => template.mutate()} loading={template.isPending}>
              Unduh template
            </Button>
          </Group>
          {error && (
            <Alert color="red" variant="light">
              {error}
            </Alert>
          )}
          <FileInput
            size="lg"
            label="File Excel (.xlsx)"
            placeholder="Pilih file"
            accept=".xlsx"
            value={file}
            onChange={(f) => {
              setFile(f);
              setError(null);
            }}
            clearable
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Batal
            </Button>
            <Button disabled={!file} loading={upload.isPending} onClick={() => file && upload.mutate(file)}>
              Import
            </Button>
          </Group>
        </Stack>
      ) : (
        <Stack gap="md">
          <div>
            <Text fw={600} size="lg">
              {result.created} baru, {result.updated} diperbarui, {result.failed} gagal
            </Text>
            <Text c="dimmed">
              Dari {result.total} baris data.
              {result.new_positions > 0 && ` ${result.new_positions} jabatan baru dibuat.`}
            </Text>
          </div>
          {result.failed > 0 && (
            <ScrollArea.Autosize mah={260}>
              <Table stickyHeader>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th w={70}>Baris</Table.Th>
                    <Table.Th w={130}>NIK</Table.Th>
                    <Table.Th>Alasan</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {result.errors.map((e) => (
                    <Table.Tr key={e.row}>
                      <Table.Td>{e.row}</Table.Td>
                      <Table.Td>{e.nik || "-"}</Table.Td>
                      <Table.Td>{e.message}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea.Autosize>
          )}
          <Group justify="flex-end">
            <Button onClick={onClose}>Selesai</Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
