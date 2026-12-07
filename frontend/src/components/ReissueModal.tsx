import { Alert, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { downloadCardsPdf, fieldErrorOf, type BarcodeEmployee } from "../lib/barcodeApi";

interface Props {
  employee: BarcodeEmployee | null;
  layout: string;
  onClose: () => void;
}

// Terbitkan kode baru: aksi tidak bisa dibatalkan, jadi butuh konfirmasi + alasan wajib
export function ReissueModal({ employee, layout, onClose }: Props) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    setReason("");
    setError(null);
    setDone(false);
  }, [employee]);

  const reissue = useMutation({
    mutationFn: (id: number) => api.post(`/barcodes/${id}/reissue/`, { reason: reason.trim() }),
    onSuccess: () => {
      setDone(true);
      queryClient.invalidateQueries({ queryKey: ["barcodes"] });
      queryClient.invalidateQueries({ queryKey: ["barcode-svg"] });
    },
    onError: (err) => setError(fieldErrorOf(err, "reason") ?? errorMessage(err)),
  });

  const download = useMutation({
    mutationFn: (id: number) => downloadCardsPdf([id], layout),
    onError: (err: Error) => notifications.show({ color: "red", title: "Gagal mengunduh", message: err.message }),
  });

  const submit = () => {
    if (!employee) return;
    if (!reason.trim()) return setError("Alasan wajib diisi.");
    setError(null);
    reissue.mutate(employee.id);
  };

  return (
    <Modal opened={employee !== null} onClose={onClose} title="Terbitkan kode baru" centered>
      {employee && !done && (
        <Stack gap="md">
          <Text>
            Kartu lama <b>{employee.name}</b> tidak akan bisa dipakai lagi setelah kode baru diterbitkan. Kartu baru perlu dicetak.
          </Text>
          <TextInput
            label="Alasan"
            placeholder="Contoh: kartu hilang"
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            error={error}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Batal
            </Button>
            <Button color="red" loading={reissue.isPending} onClick={submit}>
              Terbitkan kode baru
            </Button>
          </Group>
        </Stack>
      )}
      {employee && done && (
        <Stack gap="md">
          <Alert color="green" variant="light">
            Kode baru untuk {employee.name} sudah terbit. Kartu lama tidak berlaku lagi.
          </Alert>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Selesai
            </Button>
            <Button loading={download.isPending} onClick={() => download.mutate(employee.id)}>
              Unduh kartu baru
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
