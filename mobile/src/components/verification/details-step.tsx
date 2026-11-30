import { Input } from "@/components/ui/input";
import { Image } from "expo-image";
import { ScrollView, Text, View } from "react-native";

import { maskBirthDate, NIK_LENGTH } from "@/lib/verification";
import { styles } from "./styles";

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
      style={styles.flex}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
      keyboardShouldPersistTaps="handled"
    >
      <View style={styles.intro}>
        <Text style={styles.heading}>Confirm your details</Text>
        <Text style={styles.description}>
          Type them exactly as printed on the e-KTP you just photographed.
        </Text>
      </View>

      {uri ? (
        <Image source={{ uri }} style={styles.preview} contentFit="contain" />
      ) : null}

      <View style={styles.fields}>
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
      </View>
    </ScrollView>
  );
}
