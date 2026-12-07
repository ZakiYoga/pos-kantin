import { Alert, Button, Center, Group, Loader, Modal, Paper, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { api, errorMessage } from "../lib/api";
import type { BarcodeEmployee } from "../lib/barcodeApi";

interface Props {
  employee: BarcodeEmployee | null;
  onClose: () => void;
}

export function BarcodePreviewModal({ employee, onClose }: Props) {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["barcode-svg", employee?.id],
    queryFn: async () => (await api.get<string>(`/barcodes/${employee!.id}/svg/`, { responseType: "text" })).data,
    enabled: employee !== null,
    gcTime: 0,
  });

  return (
    <Modal opened={employee !== null} onClose={onClose} title="Pratinjau barcode" centered>
      {employee && (
        <Stack gap="md">
          <Paper withBorder p="md">
            <Text fw={600} size="lg">
              {employee.name}
            </Text>
            <Text size="sm" mb="md">
              NIK {employee.nik}
            </Text>
            {isLoading && (
              <Center py="lg">
                <Loader />
              </Center>
            )}
            {isError && (
              <Alert color="red" variant="light">
                {errorMessage(error)}
              </Alert>
            )}
            {data && (
              <img
                alt={`Barcode ${employee.name}`}
                src={`data:image/svg+xml;utf8,${encodeURIComponent(data)}`}
                style={{ width: "100%", display: "block" }}
              />
            )}
          </Paper>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Tutup
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
