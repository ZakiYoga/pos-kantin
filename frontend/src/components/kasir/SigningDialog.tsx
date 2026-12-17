import { Button, Modal } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "../../lib/api";
import type { TransactionDetail } from "../../lib/kasirApi";
import type { QueueItem } from "../../lib/tabletApi";
import { SignatureForm } from "../tablet/SignatureForm";

interface Props {
  tx: TransactionDetail;
  opened: boolean;
  onClose: () => void; // "Kembali ke kasir": transaksi tetap menunggu tanda tangan
}

// Mode satu tablet: karyawan menandatangani di tablet kasir yang sama, bergantian jika dua barcode.
export function SigningDialog({ tx, opened, onClose }: Props) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const next = tx.participants.find((p) => !p.signed);
  const person: QueueItem | null = next
    ? {
        id: next.id,
        transaction_id: tx.id,
        name: next.name,
        nip: next.nip,
        shared_with: tx.participants.filter((p) => p.id !== next.id).map((p) => p.name),
        items: tx.items,
        total: tx.total,
        allowance_used: tx.allowance_used, allowance: tx.allowance,
        kekurangan: tx.kekurangan,
      }
    : null;

  const sign = useMutation({
    mutationFn: async (v: { id: number; signature: string }) => api.post(`/tablet/participants/${v.id}/sign/`, { signature: v.signature }),
    onSuccess: () => {
      setError(null);
      notifications.show({ color: "green", message: "Tanda tangan tersimpan. Terima kasih." });
      // Status terbaru menentukan: karyawan berikutnya, atau selesai (dialog tertutup dan kasir kembali tampil)
      queryClient.invalidateQueries({ queryKey: ["transaction", tx.id] });
    },
    onError: (err) => {
      setError(errorMessage(err));
      queryClient.invalidateQueries({ queryKey: ["transaction", tx.id] });
    },
  });

  return (
    <Modal opened={opened && person !== null} onClose={onClose} fullScreen withCloseButton={false} closeOnEscape={false} closeOnClickOutside={false} padding="xl">
      {person && (
        <SignatureForm
          person={person}
          submitting={sign.isPending}
          error={error}
          onSubmit={(signature) => {
            setError(null);
            sign.mutate({ id: person.id, signature });
          }}
          footer={
            <Button variant="subtle" color="gray" onClick={onClose}>
              Kembali ke kasir
            </Button>
          }
        />
      )}
    </Modal>
  );
}
