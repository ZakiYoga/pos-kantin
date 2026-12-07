import { Text } from "@mantine/core";
import { useElementSize } from "@mantine/hooks";
import type { RefObject } from "react";
import SignatureCanvas from "react-signature-canvas";

interface Props {
  padRef: RefObject<SignatureCanvas | null>;
  hasInk: boolean;
  onBegin: () => void;
  height?: number;
}

// Kanvas mengikuti lebar kontainer.
export function SignaturePad({
  padRef,
  hasInk,
  onBegin,
  height = 280,
}: Props) {
  const { ref, width } = useElementSize();

  return (
    <div
      ref={ref}
      style={{
        position: "relative",
        height,
        background: "#fff",
        border: "2px solid var(--mantine-color-gray-5)",
        borderRadius: 4,
      }}
    >
      {!hasInk && (
        <Text
          c="dimmed"
          size="xl"
          ta="center"
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            pointerEvents: "none",
          }}
        >
          Tanda tangan di sini
        </Text>
      )}

      {width > 0 && (
        <SignatureCanvas
          ref={padRef}
          penColor="#111111"
          minWidth={1.5}
          maxWidth={3.5}
          onBegin={onBegin}
          canvasProps={{
            width: width - 4,
            height: height - 4,
            style: { display: "block" },
          }}
        />
      )}
    </div>
  );
}