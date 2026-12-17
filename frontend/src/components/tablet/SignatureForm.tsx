import { Alert, Button, Divider, Group, Paper, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type SignatureCanvas from "react-signature-canvas";
import { rupiah } from "../../lib/format";
import type { QueueItem } from "../../lib/tabletApi";
import { SignaturePad } from "./SignaturePad";

interface Props {
  person: QueueItem; // data satu pemilik barcode yang akan menandatangani
  queueCount?: number; // jumlah yang masih mengantre setelah ini
  submitting: boolean;
  error: string | null;
  onSubmit: (signatureDataUrl: string) => void;
  footer?: ReactNode;
}

// Dipakai bersama oleh layar /tablet dan dialog mode satu tablet di kasir
export function SignatureForm({ person, queueCount = 0, submitting, error, onSubmit, footer }: Props) {
  const padRef = useRef<SignatureCanvas>(null);
  const [hasInk, setHasInk] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    setHasInk(false);
    setLocalError(null);
  }, [person.id]);

  const clear = () => {
    padRef.current?.clear();
    setHasInk(false);
    setLocalError(null);
  };

  const confirm = () => {
    if (!hasInk || !padRef.current || padRef.current.isEmpty()) {
      setLocalError("Tanda tangan masih kosong. Silakan tanda tangan terlebih dahulu.");
      return;
    }
    setLocalError(null);
    onSubmit(padRef.current.getCanvas().toDataURL("image/png"));
    // Kanvas dikosongkan saat giliran berganti (key pada SignaturePad)
  };

  const shown = localError ?? error;

  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
      <Stack gap="md">
        <div>
          <Title order={1} fz={38} lh={1.15}>
            {person.name}
          </Title>
          <Text size="xl" c="dimmed">
            NIP {person.nip}
          </Text>
          {queueCount > 0 && <Text c="dimmed">{queueCount} karyawan lagi mengantre</Text>}
        </div>
        <Paper withBorder p="md">
          <Stack gap="xs">
            {person.items.length === 0 ? (
              <Text size="lg">Hanya nasi dan sayur</Text>
            ) : (
              person.items.map((i) => (
                <Group key={i.id} justify="space-between" wrap="nowrap">
                  <Text size="lg">
                    {i.name} × {i.qty}
                  </Text>
                  <Text size="lg">{rupiah(i.subtotal)}</Text>
                </Group>
              ))
            )}
            <Divider my={4} />
            <Group justify="space-between">
              <Text size="lg">Total</Text>
              <Text size="lg" fw={700}>
                {rupiah(person.total)}
              </Text>
            </Group>
            <Group justify="space-between">
              <Text size="lg">{person.shared_with.length > 0 ? "Kuota gabungan dipakai" : "Kuota dipakai"}</Text>
              <Text size="lg" fw={700}>
                {rupiah(person.allowance_used)}
              </Text>
            </Group>
            <Group justify="space-between" align="baseline">
              <Text size="xl" fw={600}>
                Bayar tunai
              </Text>
              <Text fz={34} fw={700}>
                {rupiah(person.kekurangan)}
              </Text>
            </Group>
          </Stack>
        </Paper>
      </Stack>

      <Stack gap="md">
        {person.shared_with.length > 0 && (
          <Alert color="brand" variant="light">
            <Text size="lg">Saya mengizinkan barcode saya digunakan bersama {person.shared_with.join(" dan ")}.</Text>
          </Alert>
        )}
        <SignaturePad key={person.id} padRef={padRef} hasInk={hasInk} onBegin={() => setHasInk(true)} />
        {shown && (
          <Text c="red.7" fw={600} size="lg">
            {shown}
          </Text>
        )}
        <Group grow>
          <Button size="xl" h={64} variant="default" onClick={clear} disabled={submitting}>
            Hapus
          </Button>
          <Button size="xl" h={64} onClick={confirm} loading={submitting}>
            Konfirmasi
          </Button>
        </Group>
        {footer}
      </Stack>
    </SimpleGrid>
  );
}
