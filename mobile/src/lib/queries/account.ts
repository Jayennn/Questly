import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type { PublicProfile, User } from "../types";
import { queryKeys } from "./keys";

/**
 * The account behind the session, and the one field it may change.
 *
 * `useMe` is separate from `useGamification` because the two answer different
 * questions: this row's `level` is a cached column, while the gamification read is
 * arithmetic over the caller's quests. Showing the cached one beside a badge
 * derived from the other would let the two disagree.
 */

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => request<User>("/users/me/"),
    // The session provider seeds this on sign-in, and nothing else in the app
    // changes it, so a refetch on every mount would be waste — except while an
    // identity review is pending, where an admin approves it out-of-band.
    staleTime: 60_000,
    refetchInterval: (query) =>
      query.state.data?.verification_status === "pending_review" ? 5000 : false,
  });
}

/**
 * Another user's public profile, trust metrics, completed work history, and
 * Quest Giver reviews (`GET /users/<id>/`).
 */
export function usePublicProfile(userId: string | null | undefined) {
  return useQuery({
    queryKey: queryKeys.publicProfile(userId ?? ""),
    queryFn: () => request<PublicProfile>(`/users/${userId}/`),
    enabled: Boolean(userId),
    staleTime: 30_000,
  });
}

/**
 * What `PATCH /users/me/` accepts: the public half of a profile.
 *
 * Email and phone number are login/contact identifiers and the server refuses
 * them; the legal name comes from a review and the photo has its own endpoint.
 */
export interface ProfileUpdate {
  username?: string;
  bio?: string;
  social_media?: string;
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (changes: ProfileUpdate) =>
      request<User>("/users/me/", { method: "PATCH", body: changes }),
    onSuccess: (user) => {
      // The response is the updated profile, so it can replace the cache entry
      // directly instead of triggering a second read.
      queryClient.setQueryData(queryKeys.me, user);
    },
  });
}

/** A picked image, in the shape both a device and a browser can send. */
export interface AvatarUpload {
  uri: string;
  name: string;
  type: string;
  /** Web hands over a real `File`; a device has only a URI. */
  file?: File;
}

/**
 * Replace the avatar (`POST /users/me/avatar/`).
 *
 * Multipart, like the KTP submission: the body is bytes, and base64 in JSON
 * would inflate it by a third. The response is the whole profile, so the cache
 * is replaced rather than invalidated.
 */
export function useUploadAvatar() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (image: AvatarUpload) => {
      const form = new FormData();
      if (image.file) {
        form.append("file", image.file);
      } else {
        form.append("file", {
          uri: image.uri,
          name: image.name,
          type: image.type,
        } as unknown as Blob);
      }

      return request<User>("/users/me/avatar/", {
        method: "POST",
        body: form,
      });
    },
    onSuccess: (user) => {
      queryClient.setQueryData(queryKeys.me, user);
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
    },
  });
}

/** Remove the avatar (`DELETE /users/me/avatar/`). A no-op when there is none. */
export function useDeleteAvatar() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<User>("/users/me/avatar/", { method: "DELETE" }),
    onSuccess: (user) => {
      queryClient.setQueryData(queryKeys.me, user);
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
    },
  });
}

/**
 * Close the account (`DELETE /users/me/`).
 *
 * The password is the body's only field: a stolen session must not be able to
 * end the account, and this is the one action logging back in cannot undo.
 * Deactivation, not deletion — the server keeps the row for the history it owns.
 */
export function useDeactivateAccount() {
  return useMutation({
    mutationFn: (password: string) =>
      request<{ account_status: string }>("/users/me/", {
        method: "DELETE",
        body: { password },
      }),
  });
}
