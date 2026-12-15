import { Heading } from "@/components/ui/heading";
import { Input } from "@/components/ui/input";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { ScrollView } from "react-native";

import { LAYOUT } from "@/constants/theme";
import { maskBirthDate, NIK_LENGTH } from "@/lib/verification";
import {
  descriptionClass,
  fieldsClass,
  flexClass,
  headingClass,
  introClass,
  previewClass,
} from "./styles";

/**
 * Step two: the details printed on the card just photographed.
 *
 * The photograph stays on screen above the fields, so they are typed against the
 * card they came from instead of from memory. The screen owns the values and the
 * validation; this component only renders them, which is what lets the same
 * validation decide whether the footer's submit button is enabled.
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
}) {
  return (
    <ScrollView
      className={flexClass}
      contentContainerClassName={LAYOUT.scrollContent}
      showsVerticalScrollIndicator={false}
      keyboardShouldPersistTaps="handled"
    >
      <VStack className={introClass}>
        <Heading size="xl" bold className={`${headingClass} tracking-tight`}>
          Confirm your details
        </Heading>
        <Text size="sm" className={descriptionClass}>
          Type them exactly as printed on the e-KTP you just photographed.
        </Text>
      </VStack>

      {uri ? (
        <StyledImage
          source={{ uri }}
          className={previewClass}
          contentFit="contain"
        />
      ) : null}

      <VStack className={fieldsClass}>
        <Input
          label="Full name on the e-KTP"
          placeholder="Nama lengkap sesuai KTP"
          autoCapitalize="words"
          value={legalName}
          onChangeText={onLegalNameChange}
          error={nameError}
        />
        <Input
          label="Nomor e-KTP"
          placeholder="16 digit"
          keyboardType="number-pad"
          inputMode="numeric"
          maxLength={NIK_LENGTH}
          value={idNumber}
          onChangeText={(text) =>
            onIdNumberChange(text.replace(/\D/g, "").slice(0, NIK_LENGTH))
          }
          error={numberError}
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
        />
      </VStack>
    </ScrollView>
  );
}
