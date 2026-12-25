import type { ApiError } from "./api";

/**
 * What a screen says when the backend refuses.
 *
 * The backend's `message` is English — API-STANDARD §2 requires it, and it is
 * written for whoever reads a log. A screen that renders it shows English to an
 * Indonesian user, which is why the app localises from `code` and never from
 * `message`.
 *
 * The map is deliberately partial. Every code a screen can actually receive is
 * here; anything else falls back to a sentence that is true regardless of the
 * cause, rather than leaking English or inventing a specific claim.
 */
const MESSAGES: Record<string, string> = {
  // Sessions
  INVALID_CREDENTIALS: "Email atau kata sandi salah.",
  EMAIL_NOT_VERIFIED:
    "Email kamu belum diverifikasi. Masukkan kode OTP yang sudah dikirim.",
  OTP_INVALID: "Kode OTP salah. Periksa lagi kodenya.",
  OTP_EXPIRED: "Kode OTP sudah kedaluwarsa. Minta kode baru.",
  OTP_COOLDOWN: "Tunggu sebentar sebelum meminta kode baru.",
  AUTHENTICATION_REQUIRED: "Sesi kamu sudah berakhir. Silakan masuk lagi.",
  REFRESH_TOKEN_REQUIRED: "Sesi kamu sudah berakhir. Silakan masuk lagi.",
  REFRESH_TOKEN_INVALID: "Sesi kamu sudah berakhir. Silakan masuk lagi.",
  REFRESH_TOKEN_REVOKED: "Sesi kamu sudah berakhir. Silakan masuk lagi.",
  REFRESH_TOKEN_WRONG_USER: "Sesi kamu sudah berakhir. Silakan masuk lagi.",
  ACCOUNT_SUSPENDED: "Akun kamu sedang ditangguhkan. Hubungi dukungan.",
  ACCOUNT_BANNED: "Akun kamu diblokir permanen.",
  ACCOUNT_DEACTIVATED: "Akun ini sudah dinonaktifkan.",
  ACCOUNT_HAS_ACTIVE_QUESTS:
    "Masih ada misi yang berjalan. Selesaikan atau batalkan dulu sebelum menutup akun.",
  ACCOUNT_HAS_PENDING_WITHDRAWAL:
    "Masih ada penarikan yang sedang diproses. Tunggu sampai selesai.",

  // Profile
  USERNAME_TAKEN: "Nama pengguna ini sudah dipakai. Coba yang lain.",
  PROFILE_NOT_PUBLIC: "Profil ini tidak tersedia.",

  // Identity
  IDENTITY_VERIFICATION_REQUIRED:
    "Kamu harus terverifikasi dulu. Ajukan verifikasi lewat profil.",
  IDENTITY_NOT_ON_FILE:
    "Akun kamu terverifikasi, tapi tidak ada identitas tersimpan untuk dicocokkan.",
  VERIFICATION_ALREADY_PENDING: "Pengajuan verifikasi kamu masih menunggu tinjauan.",
  ACCOUNT_ALREADY_VERIFIED: "Akun kamu sudah terverifikasi.",
  DOCUMENT_TOO_LARGE: "Berkas terlalu besar. Unggah gambar yang lebih kecil.",
  DOCUMENT_TOO_SMALL:
    "Gambar terlalu kecil. Unggah foto dengan resolusi lebih tinggi.",
  DOCUMENT_FORMAT_UNSUPPORTED: "Format harus JPEG, PNG, atau WebP.",
  DOCUMENT_UNREADABLE: "Berkas tidak bisa dibaca sebagai gambar.",
  DOCUMENT_UNPROCESSABLE: "Gambar terlalu besar untuk diproses.",
  STORAGE_UNAVAILABLE:
    "Penyimpanan berkas sedang tidak tersedia. Coba lagi sebentar.",

  // Bank accounts
  BANK_UNSUPPORTED: "Bank ini belum didukung.",
  BANK_ACCOUNT_REQUIRED: "Pilih rekening tujuan dulu.",
  BANK_ACCOUNT_NOT_FOUND: "Rekening itu tidak ada di daftar kamu.",
  BANK_ACCOUNT_NUMBER_INVALID: "Nomor rekening harus 6–20 digit angka.",
  BANK_ACCOUNT_HOLDER_INVALID: "Nama pemilik rekening wajib diisi.",
  BANK_ACCOUNT_HOLDER_MISMATCH:
    "Nama pemilik rekening harus sama dengan identitas yang sudah diverifikasi.",
  BANK_ACCOUNT_ALREADY_SAVED: "Rekening ini sudah tersimpan.",

  CHAT_NOT_AVAILABLE: "Percakapan ini sudah tidak tersedia.",
  CONTENT_PROHIBITED: "Pesan tidak dapat dikirim. Periksa isi pesan atau foto.",
  FILE_TOO_LARGE: "Ukuran foto maksimal 5 MB.",
  UNSUPPORTED_FILE_TYPE: "Pilih foto JPEG, PNG, atau WebP yang bisa dibuka.",
  DEPENDENCY_UNAVAILABLE: "Pemeriksaan pesan sedang tidak tersedia.",
  POLL_CURSOR_TOO_OLD: "Muat ulang untuk melihat pesan terbaru.",

  // Quests and their evidence. These are the refusals the quest sheet can
  // actually receive: applying, uploading proof, completing, confirming.
  QUEST_NOT_FOUND: "Misi ini tidak ditemukan.",
  QUEST_NOT_IN_PROGRESS: "Misi ini tidak sedang dikerjakan.",
  QUEST_NOT_AWAITING_CONFIRMATION:
    "Misi ini sudah tidak menunggu konfirmasi. Muat ulang untuk melihat status terbarunya.",
  QUEST_LEVEL_REQUIREMENT_NOT_MET: "Level kamu belum cukup untuk misi ini.",
  QUEST_NOT_AWAITING_START: "Misi ini belum bisa dimulai.",
  // Applicant decisions (E-27/E-28/E-29). The quest giver's approve/reject
  // actions can hit all of these; each says what actually happened.
  APPLICANT_LIST_FORBIDDEN: "Kamu bukan pemilik misi ini.",
  QUEST_NOT_AWAITING_DECISION:
    "Misi ini sudah tidak menunggu keputusan. Muat ulang untuk melihat status terbarunya.",
  APPLICATION_NOT_FOUND: "Lamaran itu tidak ditemukan.",
  APPLICATION_NOT_DECIDABLE: "Lamaran ini sudah diputuskan sebelumnya.",
  APPLICANT_ACCOUNT_INACTIVE:
    "Akun pelamar ini sedang ditangguhkan atau diblokir. Pilih pelamar lain.",
  APPLICANT_NOT_VERIFIED:
    "Pelamar ini sudah tidak terverifikasi. Pilih pelamar lain.",
  START_WINDOW_CLOSED:
    "Batas waktu untuk memulai misi ini sudah lewat. Misi akan dibuka kembali untuk pelaksana lain.",
  EVIDENCE_INVALID: "Berkas bukti tidak valid.",
  EVIDENCE_NOT_FOUND: "Foto bukti itu tidak ditemukan.",
  EVIDENCE_FORBIDDEN: "Kamu bukan peserta misi ini.",
  EVIDENCE_LIMIT_REACHED: "Batas jumlah foto untuk misi ini sudah tercapai.",
  EVIDENCE_REQUIRED:
    "Unggah minimal satu foto hasil kerja sebelum menandai selesai.",

  // Ratings (E-37). The three refusals the quest sheet can receive: a bad score
  // or an overlong review, a second submission, and a window that ran out.
  RATING_INVALID:
    "Penilaian tidak valid. Pilih 1–5 bintang, ulasan maksimal 500 karakter.",
  RATING_ALREADY_EXISTS: "Kamu sudah menilai misi ini. Penilaian tidak bisa diubah.",
  RATING_WINDOW_CLOSED: "Waktu penilaian misi ini sudah berakhir.",
  QUEST_NOT_RATEABLE: "Misi ini belum bisa dinilai. Penilaian dibuka setelah pembayaran.",
  QUEST_NO_ASSIGNED_ADVENTURER:
    "Misi ini tidak punya pelaksana untuk dinilai.",

  // Money
  INSUFFICIENT_BALANCE: "Saldo kamu tidak mencukupi.",
  TIP_ALREADY_SENT: "Tip untuk quest ini sudah terkirim.",
  IDEMPOTENCY_KEY_REUSED: "Tip sudah diproses dengan rincian berbeda.",
  QUEST_NOT_TIPPABLE: "Quest ini belum selesai.",
  AMOUNT_INVALID: "Nominal tidak valid.",
  AMOUNT_NOT_WHOLE: "Nominal harus rupiah bulat.",
  AMOUNT_MUST_BE_POSITIVE: "Nominal harus lebih dari nol.",
  TOP_UP_BELOW_MINIMUM: "Nominal isi saldo di bawah batas minimum.",
  TOP_UP_ABOVE_MAXIMUM: "Nominal isi saldo melebihi batas maksimum.",
  TOP_UP_NOT_FOUND: "Transaksi isi saldo itu tidak ditemukan.",
  TOP_UP_NOT_PAYABLE: "Transaksi isi saldo ini sudah tidak bisa dibayar.",
  WITHDRAWAL_BELOW_MINIMUM: "Nominal penarikan di bawah batas minimum.",
  WITHDRAWAL_ABOVE_MAXIMUM: "Nominal penarikan melebihi batas maksimum.",
  WITHDRAWAL_NOT_FOUND: "Penarikan itu tidak ditemukan.",
  WITHDRAWAL_NOT_IN_FLIGHT: "Penarikan ini sudah selesai.",
  PAYOUT_REQUEST_FAILED:
    "Penarikan gagal diminta ke bank. Tidak ada dana yang dipotong.",

  // The gateway. A user cannot fix these, so they say "try later", not "fix this".
  PAYMENT_GATEWAY_NOT_CONFIGURED:
    "Pembayaran sedang tidak tersedia. Coba lagi nanti.",
  PAYMENT_GATEWAY_REJECTED: "Pembayaran ditolak penyedia. Coba lagi nanti.",
  PAYMENT_GATEWAY_UNREACHABLE:
    "Penyedia pembayaran tidak bisa dihubungi. Coba lagi nanti.",
  PAYMENT_GATEWAY_INVALID_RESPONSE:
    "Penyedia pembayaran memberi jawaban yang tidak dikenali. Coba lagi nanti.",
  SIMULATION_DISABLED: "Mode simulasi tidak tersedia di sini.",

  // Quest cancellation & assignment withdrawal (E-25 / E-30)
  QUEST_NOT_CANCELLABLE:
    "Quest ini tidak bisa dibatalkan langsung karena sudah ada Adventurer yang diterima.",
  APPLICATION_NOT_CANCELLABLE:
    "Penugasan ini tidak bisa dibatalkan pada status quest saat ini.",
  QUEST_DEADLINE_PASSED: "Batas waktu quest sudah lewat.",
  REAPPLY_AFTER_WITHDRAW_PROHIBITED:
    "Kamu tidak dapat melamar kembali pada quest yang pernah kamu batalkan setelah diterima.",
  REAPPLY_LIMIT_REACHED:
    "Batas daftar ulang (maksimal 1 kali) untuk quest ini sudah tercapai.",
  QUEST_REASSIGN_NOT_ALLOWED:
    "Ganti pelamar hanya dapat dilakukan sebelum pekerjaan dimulai atau bukti diunggah.",
  QUEST_REASSIGN_LIMIT_REACHED:
    "Kesempatan ganti pelamar (maksimal 1 kali per quest) sudah digunakan.",
  QUEST_REASSIGN_GRACE_EXPIRED:
    "Masa tenggang 15 menit untuk mengganti pelamar telah berakhir.",
  ACTIVE_QUEST_LIMIT_REACHED:
    "Kuota quest aktif penuh (maksimal 3 quest bersamaan). Selesaikan salah satu quest aktif terlebih dahulu.",
  REVISION_LIMIT_REACHED:
    "Batas permintaan revisi (maksimal 2 kali per quest) sudah tercapai. Silakan setujui & rilis dana.",
  IDENTITY_NUMBER_ALREADY_USED:
    "NIK e-KTP ini sudah terdaftar pada akun lain dan tidak dapat digunakan kembali.",
  BANK_ACCOUNT_IN_USE:
    "Nomor rekening bank ini sudah terdaftar pada akun pengguna lain.",
  BANK_ACCOUNT_HAS_PENDING_WITHDRAWAL:
    "Rekening tidak dapat dihapus karena masih ada penarikan dana yang sedang diproses.",
  ASSIGNEE_NOT_SUSPENDED:
    "Pelaksana quest saat ini tidak dalam status ditangguhkan.",
  EVIDENCE_ALREADY_SUBMITTED:
    "Bukti pekerjaan sudah diunggah oleh pelaksana sehingga harus diputuskan oleh moderator.",

  // Moderation reports (E-41)
  REPORT_ALREADY_OPEN:
    "Kamu sudah melaporkan quest ini dan laporannya masih ditinjau admin.",
  REPORT_INVALID: "Alasan laporan harus 10–1000 karakter dan kategori valid.",
  REPORT_TARGET_NOT_FOUND: "Quest yang dilaporkan tidak ditemukan.",

  // Request shape — the field is named in `details`, so this stays generic.
  VALIDATION_ERROR: "Ada isian yang belum benar. Periksa lagi.",
  INVALID_QUERY_PARAMETERS: "Permintaan tidak valid.",
  PAGE_OUT_OF_RANGE: "Halaman itu sudah lewat dari daftar.",

  // Transport
  PERMISSION_DENIED: "Kamu tidak punya akses ke ini.",
  RESOURCE_NOT_FOUND: "Yang kamu cari tidak ditemukan.",
  RATE_LIMITED: "Terlalu banyak percobaan. Tunggu sebentar.",

  // Cursor listings (E-47). A cursor is opaque to the client, so neither of
  // these is something a user can fix — but they mean different things: one says
  // start the list again, the other that this cursor belongs to another view.
  INVALID_CURSOR: "Daftar ini sudah kedaluwarsa. Muat ulang untuk melihat yang terbaru.",
  CURSOR_FILTER_MISMATCH: "Daftar ini milik tampilan lain. Muat ulang dulu.",
  INTERNAL_ERROR: "Terjadi kesalahan di server. Coba lagi.",
};

/**
 * The sentence to show for a refusal.
 *
 * Branches on `code` only. The backend's `message` is never rendered: it is
 * English, and it is allowed to change with a wording edit without the API
 * version changing.
 */
export function describeApiError(error: ApiError): string {
  const mapped = MESSAGES[error.code ?? ""];
  if (mapped) {
    return mapped;
  }
  // A code this build does not know is a client older than the server. Say
  // something true without guessing at the cause.
  return "Permintaan tidak bisa diproses. Coba lagi.";
}
