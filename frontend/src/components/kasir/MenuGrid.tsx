import { ActionIcon, Center, Group, Image, Paper, SegmentedControl, Stack, Text, UnstyledButton } from "@mantine/core";
import { IconMinus, IconPlus } from "@tabler/icons-react";
import { useState } from "react";
import { rupiah } from "../../lib/format";
import { CATEGORY_OPTIONS, type MenuItem } from "../../lib/menuApi";

interface Props {
  items: MenuItem[];
  quantities: Record<number, number>;
  onChange: (id: number, qty: number) => void;
  disabled: boolean;
}

const MAX_QTY = 99;

export function MenuGrid({ items, quantities, onChange, disabled }: Props) {
  const [category, setCategory] = useState("all");
  const categories = CATEGORY_OPTIONS.filter((c) => items.some((i) => i.category === c.value));
  const visible = category === "all" ? items : items.filter((i) => i.category === category);

  return (
    <Stack gap="md" style={{ minHeight: 0, flex: 1 }}>
      {categories.length > 1 && (
        <SegmentedControl
          size="lg"
          fullWidth
          value={category}
          onChange={setCategory}
          data={[{ value: "all", label: "Semua" }, ...categories]}
        />
      )}
      <div style={{ overflowY: "auto", flex: 1, paddingBottom: 8 }}>
        {visible.length === 0 ? (
          <Center py="xl">
            <Text c="dimmed">Tidak ada menu di kategori ini.</Text>
          </Center>
        ) : (
          <div style={{ display: "grid", gap: 14, gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))" }}>
            {visible.map((item) => {
              const qty = quantities[item.id] ?? 0;
              return (
                <Paper key={item.id} withBorder p="sm" bg={qty > 0 ? "brand.0" : undefined} style={qty > 0 ? { borderColor: "var(--mantine-color-brand-5)" } : undefined}>
                  <Stack gap="xs">
                    <UnstyledButton
                      disabled={disabled || qty >= MAX_QTY}
                      onClick={() => onChange(item.id, qty + 1)}
                      style={{ minHeight: 64, width: "100%", textAlign: "left" }}
                      aria-label={`Tambah ${item.name}`}
                    >
                      {item.image && <Image src={item.image} alt="" h={110} fit="cover" radius="sm" mb="xs" />}
                      <Text fw={600} size="lg" lh={1.25}>
                        {item.name}
                      </Text>
                      <Text c="dimmed">{rupiah(item.price)}</Text>
                    </UnstyledButton>
                    <Group justify="space-between" wrap="nowrap">
                      <ActionIcon size={32} variant="default" disabled={disabled || qty === 0} onClick={() => onChange(item.id, qty - 1)} aria-label={`Kurangi ${item.name}`}>
                        <IconMinus size={16} />
                      </ActionIcon>
                      <Text fw={700} size="xl" w={36} ta="center">
                        {qty}
                      </Text>
                      <ActionIcon size={32} disabled={disabled || qty >= MAX_QTY} onClick={() => onChange(item.id, qty + 1)} aria-label={`Tambah ${item.name}`}>
                        <IconPlus size={16} />
                      </ActionIcon>
                    </Group>
                  </Stack>
                </Paper>
              );
            })}
          </div>
        )}
      </div>
    </Stack >
  );
}
