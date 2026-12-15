import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import { router } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Platform } from "react-native";

import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  SectionHeader,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { SuccessBanner } from "@/components/success-banner";
import { Box } from "@/components/ui/box";
import { Button, type ButtonStatus } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Input } from "@/components/ui/input";
import { StyledImage } from "@/components/ui/interop";
import { MotionModal } from "@/components/ui/motion-modal";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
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
  const [saveStatus, setSaveStatus] = useState<ButtonStatus>("idle");
  const saveTimer = useRef<number | undefined>(undefined);
  // 0 closed, 1 the warning, 2 the password prompt.
  const [deleteStep, setDeleteStep] = useState<0 | 1 | 2>(0);
  const [password, setPassword] = useState("");

  useEffect(() => () => clearTimeout(saveTimer.current), []);

  const back = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/(tabs)/profile");
    }
  };

  const openEditor = (field: EditableField) => {
    clearTimeout(saveTimer.current);
    saveTimer.current = undefined;
    setSaveStatus("idle");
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
    setSaveStatus("loading");
    update.mutate(
      { [field]: value },
      {
        onSuccess: () => {
          setSaveStatus("success");
          saveTimer.current = setTimeout(() => {
            setEditing(null);
            setSaveStatus("idle");
            setSaved(`${FIELD_RULES[field].label} saved`);
          }, 520);
        },
        onError: () => {
          setSaveStatus("idle");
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
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock variant="loading" label="Loading your profile…" />
      </Screen>
    );
  }

  if (me.error || !user) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <VStack className="flex-1 items-center justify-center gap-4 px-5">
          <StatusBlock
            variant="error"
            inline
            title="Could not load your profile"
            error={me.error ?? new Error("Your profile could not be loaded.")}
            onRetry={() => void me.refetch()}
          />
          <Box className="w-full max-w-60">
            <Button text="Back" variant="outline" onPress={back} />
          </Box>
        </VStack>
      </Screen>
    );
  }

  const legalName = user.full_name?.toUpperCase() ?? null;
  const submission = verification.data;

  return (
    <Screen
      edges={["top", "bottom"]}
      header={
        <AppHeader
          title="My Profile"
          onBack={back}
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
      }
    >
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
                <ActivityIndicator size="small" color={colors.background} />
              ) : (
                <Ionicons name="pencil" size={14} color={colors.background} />
              )}
            </Pressable>
          </Box>

          {uploadAvatar.error ? (
            <Box className="w-full">
              <SubmitError message={describeError(uploadAvatar.error)} />
            </Box>
          ) : null}
          {deleteAvatar.error ? (
            <Box className="w-full">
              <SubmitError message={describeError(deleteAvatar.error)} />
            </Box>
          ) : null}
        </Box>

        <SurfaceCard padded={false} className="px-4">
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
        </SurfaceCard>

        <SectionHeader
          title="Private Information"
          right={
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
          }
        />

        <SurfaceCard padded={false} className="px-4">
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
        </SurfaceCard>

        <SectionHeader
          title="Identity Verification"
          right={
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
          }
        />

        <SurfaceCard padded={false} className="px-4">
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
        </SurfaceCard>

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

      {/* Field editor */}
      <MotionModal
        visible={editing !== null}
        onRequestClose={() => {
          clearTimeout(saveTimer.current);
          saveTimer.current = undefined;
          setSaveStatus("idle");
          setEditing(null);
        }}
        contentClassName={LAYOUT.modal}
      >
        <Heading size="lg" bold className="tracking-tight text-foreground">
          {editing ? FIELD_RULES[editing].label : ""}
        </Heading>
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
              <SubmitError message={describeError(update.error)} />
            ) : null}
        <Button
          text="Save"
          status={saveStatus}
          successText="Saved"
          onPress={saveField}
          disabled={
            Boolean(draftError) ||
            update.isPending ||
            saveStatus !== "idle"
          }
        />
        <Pressable
          className="items-center py-2"
          onPress={() => {
            clearTimeout(saveTimer.current);
            saveTimer.current = undefined;
            setSaveStatus("idle");
            setEditing(null);
          }}
          accessibilityRole="button"
          accessibilityLabel="Cancel"
        >
          <Text className="text-[13px] font-medium text-muted-foreground">
            Cancel
          </Text>
        </Pressable>
      </MotionModal>

      {/* Avatar source picker */}
      <MotionModal
        visible={avatarOpen}
        onRequestClose={() => setAvatarOpen(false)}
        contentClassName={LAYOUT.modal}
      >
        <Heading size="lg" bold className="tracking-tight text-foreground">
          Profile photo
        </Heading>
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
      </MotionModal>

      {/* Privacy explanation */}
      <MotionModal
        visible={privacyOpen}
        onRequestClose={() => setPrivacyOpen(false)}
        contentClassName={LAYOUT.modal}
      >
        <Heading size="lg" bold className="tracking-tight text-foreground">
          Private information
        </Heading>
            <Text className="text-[13px] leading-[19px] text-muted-foreground">
              Your legal name, phone number and email are only shown to you. The
              legal name comes from your approved identity verification and is
              the name a payout must match, so it cannot be edited here.
            </Text>
        <Button text="Got it" onPress={() => setPrivacyOpen(false)} />
      </MotionModal>

      {/* Identity explanation */}
      <MotionModal
        visible={identityInfoOpen}
        onRequestClose={() => setIdentityInfoOpen(false)}
        contentClassName={LAYOUT.modal}
      >
        <Heading size="lg" bold className="tracking-tight text-foreground">
          Identity verification
        </Heading>
            <Text className="text-[13px] leading-[19px] text-muted-foreground">
              Your identity number is stored masked and is never shown in full.
              Only a reviewer can open the document you submitted, and only while
              they hold it for review.
            </Text>
        <Button text="Got it" onPress={() => setIdentityInfoOpen(false)} />
      </MotionModal>

      {/* Delete account: warning, then password */}
      <MotionModal
        visible={deleteStep > 0}
        onRequestClose={() => {
          setDeleteStep(0);
          setPassword("");
        }}
        contentClassName={LAYOUT.modal}
      >
        {deleteStep === 1 ? (
              <>
                <Heading size="lg" bold className="tracking-tight text-foreground">
                  Delete your account?
                </Heading>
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
                <Heading size="lg" bold className="tracking-tight text-foreground">
                  Confirm your password
                </Heading>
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
                  <SubmitError message={describeError(deactivate.error)} />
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
      </MotionModal>
    </Screen>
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
