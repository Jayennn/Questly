import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { Ionicons } from "@expo/vector-icons";
import { ScrollView } from "react-native";

import { colors, LAYOUT } from "@/constants/theme";
import { maskBirthDate, NIK_LENGTH } from "@/lib/verification";
import {
  descriptionClass,
  fieldsClass,
  flexClass,
  headingClass,
  introClass,
  previewClass,
} from "./styles";

const AUTO_FILLED = "Terisi otomatis dari e-KTP — ubah jika ada yang meleset.";

/**
 * Step two: confirm the details printed on the card just photographed.
 *
 * The photograph stays on screen above the fields, so each value is checked
 * against the card it came from. A field still holding exactly what the OCR read
 * says so under it; once edited, the note disappears, because the value is now
 * the user's. The screen owns the values and the validation; this only draws.
 */
export function DetailsStep({
  uri,
  legalName,
  idNumber,
  birthDate,
  nameError,
  numberError,
  birthDateError,
  onLegalNameChange,
  onIdNumberChange,
  onBirthDateChange,
  ocrValues,
}: {
  uri?: string;
  legalName: string;
  idNumber: string;
  birthDate: string;
  nameError?: string;
  numberError?: string;
  birthDateError?: string;
  onLegalNameChange: (value: string) => void;
  onIdNumberChange: (value: string) => void;
  onBirthDateChange: (value: string) => void;
  /** What the OCR read pre-filled, per field; null where it read nothing. */
  ocrValues?: {
    idNumber: string | null;
    legalName: string | null;
    birthDate: string | null;
  };
}) {
  const fromOcr = (value: string, read: string | null | undefined) =>
    read != null && value.length > 0 && value === read;
  const anyFromOcr =
    fromOcr(legalName, ocrValues?.legalName) ||
    fromOcr(idNumber, ocrValues?.idNumber) ||
    fromOcr(birthDate, ocrValues?.birthDate);

  return (
    <ScrollView
      className={flexClass}
      contentContainerClassName={LAYOUT.scrollContent}
      showsVerticalScrollIndicator={false}
      keyboardShouldPersistTaps="handled"
    >
      <VStack className={introClass}>
        <Heading size="xl" bold className={`${headingClass} tracking-tight`}>
          Konfirmasi Data e-KTP
        </Heading>
        <Text size="sm" className={descriptionClass}>
          Pastikan data sama persis dengan yang tertera pada kartu di bawah.
        </Text>
      </VStack>

      {uri ? (
        <StyledImage
          source={{ uri }}
          className={previewClass}
          contentFit="cover"
        />
      ) : null}

      {anyFromOcr ? (
        <HStack className="items-start gap-2 rounded-xl border border-primary/20 bg-accent px-4 py-3">
          <Ionicons name="sparkles-outline" size={18} color={colors.primary} />
          <Text size="sm" className="flex-1 text-primary">
            Data e-KTP terisi otomatis — periksa kembali sebelum mengirim.
          </Text>
        </HStack>
      ) : null}

      <VStack className={fieldsClass}>
        <Input
          label="NIK (16 digit)"
          placeholder="Contoh: 6471051405970001"
          keyboardType="number-pad"
          inputMode="numeric"
          maxLength={NIK_LENGTH}
          value={idNumber}
          onChangeText={(text) =>
            onIdNumberChange(text.replace(/\D/g, "").slice(0, NIK_LENGTH))
          }
          error={numberError}
          helperText={
            fromOcr(idNumber, ocrValues?.idNumber)
              ? AUTO_FILLED
              : `${idNumber.length}/${NIK_LENGTH} digit`
          }
        />
        <Input
          label="Nama Lengkap Sesuai KTP"
          placeholder="Nama lengkap sesuai e-KTP"
          autoCapitalize="characters"
          value={legalName}
          onChangeText={onLegalNameChange}
          error={nameError}
          helperText={
            fromOcr(legalName, ocrValues?.legalName) ? AUTO_FILLED : undefined
          }
        />
        <Input
          label="Tanggal Lahir"
          placeholder="DD / MM / YYYY"
          keyboardType="number-pad"
          inputMode="numeric"
          maxLength={10}
          value={birthDate}
          onChangeText={(text) => onBirthDateChange(maskBirthDate(text))}
          error={birthDateError}
          helperText={
            fromOcr(birthDate, ocrValues?.birthDate) ? AUTO_FILLED : undefined
          }
        />
      </VStack>
    </ScrollView>
  );
}
