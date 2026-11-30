import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type {
  VerificationSubmission,
  VerificationSubmit,
  VerificationView,
} from "../types";
import { queryKeys } from "./keys";

/**
 * The caller's own identity request: reading its state, and submitting one.
 *
 * A decision is made by an administrator in another process, which is why the
 * read refetches on focus rather than trusting a cached standing.
 */

/**
 * The latest verification request, or `null` when none was ever sent.
 *
 * `null` is a real answer here, not an empty object: the endpoint returns it for
 * an account with no submission, and the screen's "Not started" state is exactly
 * that absence.
 */
export function useVerification() {
  return useQuery({
    queryKey: queryKeys.verification,
    queryFn: () => request<VerificationView | null>("/users/me/verification/"),
    // A decision is made by an administrator in another process, so a fresh read
    // on focus is what tells the user their standing changed.
    staleTime: 15_000,
  });
}

/**
 * Send an identity document for review.
 *
 * Multipart because the document is bytes: base64 in a JSON body would inflate it
 * by a third and hold the whole image in memory as a string. The server re-encodes
 * the image, so the declared content type is a hint rather than the thing it
 * trusts.
 */
export function useSubmitVerification() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ legal_name, id_number, birth_date, document }: VerificationSubmit) => {
      const form = new FormData();
      form.append("document_type", "ktp");
      form.append("legal_name", legal_name);
      form.append("id_number", id_number);
      form.append("birth_date", birth_date);
      // Web hands over a real `File`; a device has only a URI, which React
      // Native's FormData understands and the browser's does not.
      if (document.file) {
        form.append("file", document.file);
      } else {
        form.append("file", {
          uri: document.uri,
          name: document.name,
          type: document.type,
        } as unknown as Blob);
      }

      return request<VerificationSubmission>("/users/me/verification/", {
        method: "POST",
        body: form,
      });
    },
    onSuccess: () => {
      // The account's standing moved to `pending_review`, so both the submission
      // and the user row are stale.
      void queryClient.invalidateQueries({ queryKey: queryKeys.verification });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}
