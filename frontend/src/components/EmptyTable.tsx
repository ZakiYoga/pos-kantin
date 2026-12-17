import { Table, Text } from "@mantine/core";

type EmptyTableProps = {
  headers: string[];
  message?: string;
  height?: number | string;
  minWidth?: number;
};

export function EmptyTable({
  headers,
  message = "Tidak ada data.",
  height = 320,
  minWidth = 560,
}: EmptyTableProps) {
  return (
    <Table.ScrollContainer minWidth={minWidth}>
      <Table verticalSpacing="xs" withTableBorder>
        <Table.Thead>
          <Table.Tr>
            {headers.map((h) => (
              <Table.Th key={h}>{h}</Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          <Table.Tr>
            <Table.Td colSpan={headers.length} h={height} ta="center">
              <Text c="dimmed">{message}</Text>
            </Table.Td>
          </Table.Tr>
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}