import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Platform,
  ScrollView,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { ScreenHeader } from "@/components/screen-header";
import { SuccessBanner } from "@/components/success-banner";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { VERIFICATION_LABELS, formatDate } from "@/lib/format";
import { maskEmail, maskPhone } from "@/lib/mask";
import {
  useDeactivateAccount,
  useDeleteAvatar,
  useMe,
  useUpdateProfile,
  useUploadAvatar,
  useVerification,
} from "@/lib/queries";
import { useSession } from "@/lib/session-provider";

type EditableField = "username" | "bio" | "social_media";

const FIELD_RULES: Record<
  EditableField,
  { label: string; placeholder: string; maxLength: number; multiline?: boolean }
> = {
  username: {
    label: "Username",
    placeholder: "Your display name",
    maxLength: 150,
  },
  bio: {
    label: "Bio",
    placeholder: "A sentence about what you do",
    maxLength: 160,
    multiline: true,
  },
  social_media: {
    label: "Social Media Account",
    placeholder: "@handle or a profile link",
    maxLength: 100,
  },
};

/**
 * The caller's own profile, with the fields they may change.
 *
 * Two zones, and the split is the point: the top half is public and editable
 * (display name, bio, one social handle, photo), the bottom half is what the
 * platform knows and will not let a client rewrite (legal name, phone, email,
 * identity). The eye toggle masks the private zone; it defaults to masked
 * because the common case for opening this screen is a person holding it in
 * public.
 *
 * Nothing here decides authorization. The server refuses a taken username, a
 * phone change, and a deactivation with work still running; the screen only
 * avoids offering what would be refused.
 */
export default function MyProfileScreen() {
  const { signOut } = useSession();
  const me = useMe();
  const verification = useVerification();
  const update = useUpdateProfile();
  const uploadAvatar = useUploadAvatar();
  const deleteAvatar = useDeleteAvatar();
  const deactivate = useDeactivateAccount();

  const user = me.data;
  const [masked, setMasked] = useState(true);
  const [saved, setSaved] = useState<string | null>(null);
  const [privacyOpen, setPrivacyOpen] = useState(false);
  const [identityInfoOpen, setIdentityInfoOpen] = useState(false);
  const [avatarOpen, setAvatarOpen] = useState(false);
  const [editing, setEditing] = useState<EditableField | null>(null);
  const [draft, setDraft] = useState("");
  // 0 closed, 1 the warning, 2 the password prompt.
  const [deleteStep, setDeleteStep] = useState<0 | 1 | 2>(0);
  const [password, setPassword] = useState("");

  const back = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/(tabs)/profile");
    }
  };

  const openEditor = (field: EditableField) => {
    setDraft(user?.[field] ?? "");
    setEditing(field);
  };

  const draftError = (() => {
    if (!editing) {
      return null;
    }
    const value = draft.trim();
    if (editing === "username") {
      if (value.length < 2) {
        return "Username must be at least 2 characters.";
      }
      if (value.length > 150) {
        return "Username must be at most 150 characters.";
      }
    }
    if (editing === "bio" && value.length > 160) {
      return "Bio must be at most 160 characters.";
    }
    if (editing === "social_media" && value.length > 100) {
      return "This must be at most 100 characters.";
    }
    return null;
  })();

  const saveField = () => {
    if (!editing || draftError) {
      return;
    }
    const field = editing;
    const value = draft.trim();
    update.mutate(
      { [field]: value },
      {
        onSuccess: () => {
          setEditing(null);
          setSaved(`${FIELD_RULES[field].label} saved`);
        },
      },
    );
  };

  const pickImage = async (source: "camera" | "library") => {
    const options: ImagePicker.ImagePickerOptions = {
      mediaTypes: ["images"],
      allowsEditing: true,
      aspect: [1, 1],
      quality: 0.8,
    };

    if (source === "camera") {
      const permission = await ImagePicker.requestCameraPermissionsAsync();
      if (!permission.granted) {
        return;
      }
      const result = await ImagePicker.launchCameraAsync(options);
      acceptImage(result);
      return;
    }

    const result = await ImagePicker.launchImageLibraryAsync(options);
    acceptImage(result);
  };

  const acceptImage = (result: ImagePicker.ImagePickerResult) => {
    if (result.canceled || !result.assets[0]) {
      return;
    }
    const asset = result.assets[0];
    setAvatarOpen(false);
    uploadAvatar.mutate(
      {
        uri: asset.uri,
        name: asset.fileName ?? "avatar.jpg",
        type: asset.mimeType ?? "image/jpeg",
        file: asset.file,
      },
      { onSuccess: () => setSaved("Photo updated") },
    );
  };

  const removePhoto = () => {
    setAvatarOpen(false);
    deleteAvatar.mutate(undefined, {
      onSuccess: () => setSaved("Photo removed"),
    });
  };

  const closeAccount = async () => {
    deactivate.mutate(password, {
      onSuccess: async () => {
        setDeleteStep(0);
        setPassword("");
        // The server already refuses the token, so the local session is all
        // that is left to clear.
        await signOut();
        router.replace("/welcome");
      },
    });
  };

  if (me.isPending) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <Box className="flex-1 items-center justify-center gap-3 p-6">
          <ActivityIndicator color={colors.primary} />
        </Box>
      </SafeAreaView>
    );
  }

  if (me.error || !user) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <Box className="flex-1 items-center justify-center gap-3 p-6">
          <Ionicons
            name="cloud-offline-outline"
            size={32}
            color={colors.textTertiary}
          />
          <Text className="text-base font-semibold text-foreground">
            Could not load your profile
          </Text>
          <Text className="text-center text-[13px] leading-[19px] text-muted-foreground">
            {me.error ? describeError(me.error) : "Try again in a moment."}
          </Text>
          <Button text="Try again" variant="outline" onPress={() => void me.refetch()} />
          <Button text="Back" variant="outline" onPress={back} />
        </Box>
      </SafeAreaView>
    );
  }

  const legalName = user.full_name?.toUpperCase() ?? null;
  const submission = verification.data;

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <ScrollView
        contentContainerClassName="gap-4 px-5 pb-10"
        showsVerticalScrollIndicator={false}
      >
        <ScreenHeader
          title="My Profile"
          onClose={back}
          right={
            <Pressable
              onPress={() => setMasked((current) => !current)}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel={
                masked ? "Show private information" : "Hide private information"
              }
            >
              <Ionicons
                name={masked ? "eye-off-outline" : "eye-outline"}
                size={22}
                color={colors.textPrimary}
              />
            </Pressable>
          }
        />

        {saved ? (
          <SuccessBanner message={saved} onDismiss={() => setSaved(null)} />
        ) : null}

        <Box className="items-center gap-2 py-1">
          <Box className="h-28 w-28">
            {user.photo_url ? (
              <StyledImage
                source={{ uri: user.photo_url }}
                className="h-28 w-28 rounded-full bg-muted"
                contentFit="cover"
                transition={150}
                accessibilityLabel="Your profile photo"
              />
            ) : (
              <Box className="h-28 w-28 items-center justify-center rounded-full border-2 border-primary bg-accent">
                <Text className="text-[42px] font-semibold text-primary">
                  {user.username.slice(0, 1).toUpperCase()}
                </Text>
              </Box>
            )}

            <Pressable
              className="absolute right-0 bottom-0 h-8 w-8 items-center justify-center rounded-full border-[3px] border-background bg-primary"
              onPress={() => setAvatarOpen(true)}
              disabled={uploadAvatar.isPending}
              accessibilityRole="button"
              accessibilityLabel="Change profile photo"
            >
              {uploadAvatar.isPending ? (
                <ActivityIndicator size="small" color="white" />
              ) : (
                <Ionicons name="pencil" size={14} color="white" />
              )}
            </Pressable>
          </Box>

          {uploadAvatar.error ? (
            <Text className="text-xs text-destructive">
              {describeError(uploadAvatar.error)}
            </Text>
          ) : null}
          {deleteAvatar.error ? (
            <Text className="text-xs text-destructive">
              {describeError(deleteAvatar.error)}
            </Text>
          ) : null}
        </Box>

        <Box className="rounded-2xl bg-muted px-4">
          <EditableRow
            label="Username"
            value={user.username}
            onPress={() => openEditor("username")}
          />
          <Box className="h-px bg-border" />
          <EditableRow
            label="Bio"
            value={user.bio}
            onPress={() => openEditor("bio")}
          />
          <Box className="h-px bg-border" />
          <EditableRow
            label="Social Media Account"
            value={user.social_media}
            onPress={() => openEditor("social_media")}
          />
        </Box>

        <Box className="mt-1 flex-row items-center gap-1.5">
          <Text className="text-[13px] font-semibold text-muted-foreground">
            Private Information
          </Text>
          <Pressable
            onPress={() => setPrivacyOpen(true)}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="How private information is protected"
          >
            <Ionicons
              name="information-circle-outline"
              size={16}
              color={colors.textTertiary}
            />
          </Pressable>
        </Box>

        <Box className="rounded-2xl bg-muted px-4">
          <ReadOnlyRow
            label="Full Name"
            value={legalName ?? "Not on file"}
            muted={legalName === null}
          />
          <Box className="h-px bg-border" />
          <ReadOnlyRow
            label="Phone Number"
            value={masked ? maskPhone(user.phone_number) : user.phone_number}
          />
          <Box className="h-px bg-border" />
          <ReadOnlyRow
            label="Email Address"
            value={masked ? maskEmail(user.email) : user.email}
          />
        </Box>

        <Box className="mt-1 flex-row items-center gap-1.5">
          <Text className="text-[13px] font-semibold text-muted-foreground">
            Identity Verification
          </Text>
          <Pressable
            onPress={() => setIdentityInfoOpen(true)}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="What identity verification stores"
          >
            <Ionicons
              name="information-circle-outline"
              size={16}
              color={colors.textTertiary}
            />
          </Pressable>
        </Box>

        <Box className="rounded-2xl bg-muted px-4">
          <ReadOnlyRow
            label="Status"
            value={VERIFICATION_LABELS[user.verification_status]}
            success={user.verification_status === "verified"}
          />
          {submission ? (
            <>
              <Box className="h-px bg-border" />
              <ReadOnlyRow
                label="Identity Number"
                value={submission.id_number}
              />
              <Box className="h-px bg-border" />
              <ReadOnlyRow
                label="Verified On"
                value={
                  submission.reviewed_at
                    ? formatDate(submission.reviewed_at)
                    // A seeded account is verified without a review row, so
                    // there is no date to print. "In review" would claim a
                    // decision is pending when the account is already verified.
                    : "Not recorded"
                }
              />
            </>
          ) : null}
          <Box className="h-px bg-border" />
          <Pressable
            className="flex-row items-center justify-between py-3.5"
            onPress={() => router.push("/verification")}
            accessibilityRole="button"
            accessibilityLabel="Manage identity verification"
          >
            <Text className="text-sm font-medium text-primary">
              {user.verification_status === "verified"
                ? "View verification"
                : "Manage verification"}
            </Text>
            <Ionicons
              name="chevron-forward"
              size={16}
              color={colors.primary}
            />
          </Pressable>
        </Box>

        <Pressable
          className="mt-2 items-center py-3"
          onPress={() => setDeleteStep(1)}
          accessibilityRole="button"
          accessibilityLabel="Delete account"
        >
          <Text className="text-sm font-semibold text-destructive">
            Delete Account
          </Text>
        </Pressable>
        <Text className="-mt-2 text-center text-[11px] leading-4 text-tertiary-foreground">
          Closing your account ends access to it. Quests, payouts and the identity
          record are kept, because the platform is required to keep them.
        </Text>
      </ScrollView>

      {/* Field editor */}
      <Modal
        visible={editing !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setEditing(null)}
      >
        <Box className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <Box className="w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5">
            <Text className="text-[17px] font-semibold text-foreground">
              {editing ? FIELD_RULES[editing].label : ""}
            </Text>
            <Input
              value={draft}
              onChangeText={setDraft}
              placeholder={editing ? FIELD_RULES[editing].placeholder : ""}
              maxLength={editing ? FIELD_RULES[editing].maxLength : undefined}
              multiline={editing ? FIELD_RULES[editing].multiline : false}
              autoFocus
              error={draftError ?? undefined}
              helperText={
                editing
                  ? `${draft.trim().length}/${FIELD_RULES[editing].maxLength}`
                  : undefined
              }
              inputContainerStyle={
                editing && FIELD_RULES[editing].multiline
                  ? { height: 96, alignItems: "flex-start", paddingVertical: 12 }
                  : undefined
              }
              style={
                editing && FIELD_RULES[editing].multiline
                  ? { height: "100%", textAlignVertical: "top" }
                  : undefined
              }
            />
            {update.error ? (
              <Text className="text-xs text-destructive">
                {describeError(update.error)}
              </Text>
            ) : null}
            <Button
              text={update.isPending ? "Saving…" : "Save"}
              onPress={saveField}
              disabled={Boolean(draftError) || update.isPending}
            />
            <Pressable
              className="items-center py-2"
              onPress={() => setEditing(null)}
              accessibilityRole="button"
              accessibilityLabel="Cancel"
            >
              <Text className="text-[13px] font-medium text-muted-foreground">
                Cancel
              </Text>
            </Pressable>
          </Box>
        </Box>
      </Modal>

      {/* Avatar source picker */}
      <Modal
        visible={avatarOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setAvatarOpen(false)}
      >
        <Box className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <Box className="w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5">
            <Text className="text-[17px] font-semibold text-foreground">
              Profile photo
            </Text>
            {Platform.OS !== "web" ? (
              <Button
                text="Take a photo"
                variant="outline"
                onPress={() => void pickImage("camera")}
              />
            ) : null}
            <Button
              text="Choose from library"
              variant="outline"
              onPress={() => void pickImage("library")}
            />
            {user.photo_url ? (
              <Button
                text="Remove photo"
                variant="outline"
                textStyle={{ color: colors.error }}
                onPress={removePhoto}
              />
            ) : null}
            <Pressable
              className="items-center py-2"
              onPress={() => setAvatarOpen(false)}
              accessibilityRole="button"
              accessibilityLabel="Cancel"
            >
              <Text className="text-[13px] font-medium text-muted-foreground">
                Cancel
              </Text>
            </Pressable>
          </Box>
        </Box>
      </Modal>

      {/* Privacy explanation */}
      <Modal
        visible={privacyOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setPrivacyOpen(false)}
      >
        <Box className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <Box className="w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5">
            <Text className="text-[17px] font-semibold text-foreground">
              Private information
            </Text>
            <Text className="text-[13px] leading-[19px] text-muted-foreground">
              Your legal name, phone number and email are only shown to you. The
              legal name comes from your approved identity verification and is
              the name a payout must match, so it cannot be edited here.
            </Text>
            <Button text="Got it" onPress={() => setPrivacyOpen(false)} />
          </Box>
        </Box>
      </Modal>

      {/* Identity explanation */}
      <Modal
        visible={identityInfoOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setIdentityInfoOpen(false)}
      >
        <Box className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <Box className="w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5">
            <Text className="text-[17px] font-semibold text-foreground">
              Identity verification
            </Text>
            <Text className="text-[13px] leading-[19px] text-muted-foreground">
              Your identity number is stored masked and is never shown in full.
              Only a reviewer can open the document you submitted, and only while
              they hold it for review.
            </Text>
            <Button text="Got it" onPress={() => setIdentityInfoOpen(false)} />
          </Box>
        </Box>
      </Modal>

      {/* Delete account: warning, then password */}
      <Modal
        visible={deleteStep > 0}
        transparent
        animationType="fade"
        onRequestClose={() => {
          setDeleteStep(0);
          setPassword("");
        }}
      >
        <Box className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <Box className="w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5">
            {deleteStep === 1 ? (
              <>
                <Text className="text-[17px] font-semibold text-foreground">
                  Delete your account?
                </Text>
                <Text className="text-[13px] leading-[19px] text-muted-foreground">
                  You will be signed out and will not be able to sign in again.
                  Your quests, wallet history and identity record are kept — the
                  platform cannot delete them while they are referenced.
                </Text>
                <Button text="Continue" onPress={() => setDeleteStep(2)} />
                <Pressable
                  className="items-center py-2"
                  onPress={() => setDeleteStep(0)}
                  accessibilityRole="button"
                  accessibilityLabel="Keep my account"
                >
                  <Text className="text-[13px] font-medium text-muted-foreground">
                    Keep my account
                  </Text>
                </Pressable>
              </>
            ) : (
              <>
                <Text className="text-[17px] font-semibold text-foreground">
                  Confirm your password
                </Text>
                <Text className="text-[13px] leading-[19px] text-muted-foreground">
                  Enter your password to close the account. This cannot be undone
                  by signing in again.
                </Text>
                <Input
                  value={password}
                  onChangeText={setPassword}
                  placeholder="Password"
                  secureTextEntry
                  autoFocus
                />
                {deactivate.error ? (
                  <Text className="text-xs text-destructive">
                    {describeError(deactivate.error)}
                  </Text>
                ) : null}
                <Button
                  text={deactivate.isPending ? "Closing…" : "Delete my account"}
                  onPress={() => void closeAccount()}
                  disabled={password.length === 0 || deactivate.isPending}
                />
                <Pressable
                  className="items-center py-2"
                  onPress={() => {
                    setDeleteStep(0);
                    setPassword("");
                  }}
                  accessibilityRole="button"
                  accessibilityLabel="Cancel"
                >
                  <Text className="text-[13px] font-medium text-muted-foreground">
                    Cancel
                  </Text>
                </Pressable>
              </>
            )}
          </Box>
        </Box>
      </Modal>
    </SafeAreaView>
  );
}

function EditableRow({
  label,
  value,
  onPress,
}: {
  label: string;
  value: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      className="flex-row items-center gap-3 py-3.5"
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`Edit ${label}`}
    >
      <Box className="flex-1 gap-1">
        <Text className="text-[11px] tracking-[0.2px] text-tertiary-foreground">
          {label}
        </Text>
        {value ? (
          <Text className="text-[15px] leading-5 text-foreground" numberOfLines={2}>
            {value}
          </Text>
        ) : (
          <Text className="text-[15px] font-semibold text-primary">Add Now</Text>
        )}
      </Box>
      <Ionicons name="pencil-outline" size={16} color={colors.textTertiary} />
    </Pressable>
  );
}

function ReadOnlyRow({
  label,
  value,
  muted = false,
  success = false,
}: {
  label: string;
  value: string;
  muted?: boolean;
  success?: boolean;
}) {
  return (
    <Box className="flex-row items-center gap-3 py-3.5">
      <Box className="flex-1 gap-1">
        <Text className="text-[11px] tracking-[0.2px] text-tertiary-foreground">
          {label}
        </Text>
        <Text
          className={`text-[15px] leading-5 ${
            success
              ? "text-success"
              : muted
                ? "text-muted-foreground"
                : "text-foreground"
          }`}
          numberOfLines={2}
        >
          {value}
        </Text>
      </Box>
    </Box>
  );
}
