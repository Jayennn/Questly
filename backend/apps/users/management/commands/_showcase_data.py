"""Deterministic showcase dataset for ``seed_showcase``.

All accounts, quests, applications, ratings, and reports are defined here so
``seed_showcase`` stays focused on orchestration and domain-service calls.
Coordinates are spread across Balikpapan, East Kalimantan.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from apps.moderation.models import ReportCategory
from apps.quests.enums import QuestCategory
from apps.users.enums import VerificationStatus

DEFAULT_PRIMARY_EMAIL = "demo@questly.app"
DEFAULT_ADMIN_EMAIL = "admin@questly.app"
DEFAULT_PASSWORD = "Password123!"

SHOWCASE_TOPUP_PREFIX = "showcase_topup_"
SHOWCASE_WITHDRAWAL_PREFIX = "showcase_wd_"
SHOWCASE_BANK_PREFIX = "9900"


@dataclass(frozen=True)
class UserSpec:
    slug: str
    username: str
    email: str
    legal_name: str
    phone_number: str
    bio: str
    social_media: str
    verification_status: str
    avatar_rgb: tuple[int, int, int]
    birth_date: date
    rejection_reason: str = ""


PRIMARY_USER_SPEC = UserSpec(
    slug="primary",
    username="rizky_pratama",
    email=DEFAULT_PRIMARY_EMAIL,
    legal_name="Rizky Pratama Putra",
    phone_number="+6281399000100",
    bio=(
        "Freelancer & warga Balikpapan. Siap bantu urusan harian atau cari bantuan "
        "cepat."
    ),
    social_media="@rizkypratama.bpn",
    verification_status=VerificationStatus.VERIFIED,
    avatar_rgb=(5, 109, 255),
    birth_date=date(1997, 5, 14),
)

SUPPORTING_USERS: tuple[UserSpec, ...] = (
    # --- 9 verified supporting users ---
    UserSpec(
        slug="rina",
        username="rina_putri",
        email="rina.showcase@questly.app",
        legal_name="Rina Putri Maharani",
        phone_number="+6281399000101",
        bio=(
            "Kurir lokal & asisten belanja area Balikpapan Tengah. Cepat dan "
            "komunikatif."
        ),
        social_media="@rinaputri.bpn",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(16, 185, 129),
        birth_date=date(1998, 3, 22),
    ),
    UserSpec(
        slug="dimas",
        username="dimas_nugroho",
        email="dimas.showcase@questly.app",
        legal_name="Dimas Nugroho Saputra",
        phone_number="+6281399000102",
        bio=(
            "Mahasiswa teknik & tutor matematika/fisika. Siap bantu IT ringan dan les "
            "privat."
        ),
        social_media="@dimasnugroho",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(99, 102, 241),
        birth_date=date(2000, 8, 9),
    ),
    UserSpec(
        slug="sari",
        username="sari_wulandari",
        email="sari.showcase@questly.app",
        legal_name="Sari Wulandari",
        phone_number="+6281399000103",
        bio=(
            "Pemilik usaha katering di Klandasan. Sering butuh bantuan kirim & belanja "
            "bahan."
        ),
        social_media="@sariwulandari.id",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(245, 158, 11),
        birth_date=date(1993, 11, 4),
    ),
    UserSpec(
        slug="fajar",
        username="fajar_hidayat",
        email="fajar.showcase@questly.app",
        legal_name="Fajar Hidayatullah",
        phone_number="+6281399000104",
        bio=(
            "Driver motor berpengalaman di Balikpapan. Antar dokumen dan barang aman "
            "sampai tujuan."
        ),
        social_media="@fajarhidayat.bpn",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(239, 68, 68),
        birth_date=date(1995, 1, 19),
    ),
    UserSpec(
        slug="nadia",
        username="nadia_kusuma",
        email="nadia.showcase@questly.app",
        legal_name="Nadia Kusuma Wardhani",
        phone_number="+6281399000105",
        bio=(
            "Event organizer lokal. Teliti, tepat waktu, dan biasa mengurus logistik "
            "acara."
        ),
        social_media="@nadiakusuma",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(236, 72, 153),
        birth_date=date(1996, 7, 28),
    ),
    UserSpec(
        slug="hendra",
        username="hendra_wijaya",
        email="hendra.showcase@questly.app",
        legal_name="Hendra Wijaya Kusuma",
        phone_number="+6281399000106",
        bio=(
            "Teknisi jaringan & komputer rumahan. Siap pasang router, printer, dan "
            "CCTV."
        ),
        social_media="@hendratech.bpn",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(20, 184, 166),
        birth_date=date(1992, 9, 15),
    ),
    UserSpec(
        slug="putri",
        username="putri_amelia",
        email="putri.showcase@questly.app",
        legal_name="Putri Amelia Rahma",
        phone_number="+6281399000107",
        bio="Suka beberes rumah & bantu antre administrasi. Ramah dan bisa diandalkan.",
        social_media="@putriamelia.r",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(168, 85, 247),
        birth_date=date(1999, 4, 11),
    ),
    UserSpec(
        slug="bagas",
        username="bagas_setiawan",
        email="bagas.showcase@questly.app",
        legal_name="Bagas Setiawan",
        phone_number="+6281399000108",
        bio="Siap bantu angkut barang ringan, pindahan kos, dan kirim paket cepat.",
        social_media="@bagassetiawan98",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(249, 115, 22),
        birth_date=date(1998, 12, 3),
    ),
    UserSpec(
        slug="citra",
        username="citra_dewi",
        email="citra.showcase@questly.app",
        legal_name="Citra Dewi Anggraini",
        phone_number="+6281399000109",
        bio="Admin kantor & freelance personal shopper di area Sepinggan dan BSB.",
        social_media="@citradewi.bpn",
        verification_status=VerificationStatus.VERIFIED,
        avatar_rgb=(14, 165, 233),
        birth_date=date(1994, 6, 25),
    ),
    # --- 3 pending KYC users (populates Web Admin Verifications queue) ---
    UserSpec(
        slug="wahyu",
        username="wahyu_ramadhan",
        email="wahyu.showcase@questly.app",
        legal_name="Wahyu Ramadhan",
        phone_number="+6281399000110",
        bio=(
            "Baru bergabung di Questly, menunggu verifikasi e-KTP untuk mulai ambil "
            "quest."
        ),
        social_media="@wahyuramadhan",
        verification_status=VerificationStatus.PENDING_REVIEW,
        avatar_rgb=(100, 116, 139),
        birth_date=date(1999, 2, 17),
    ),
    UserSpec(
        slug="dewi",
        username="dewi_kartika",
        email="dewi.showcase@questly.app",
        legal_name="Dewi Kartika Sari",
        phone_number="+6281399000111",
        bio=(
            "Ibu rumah tangga area Balikpapan Selatan, siap bantu jasa titip & "
            "kebersihan."
        ),
        social_media="@dewikartika.bpn",
        verification_status=VerificationStatus.PENDING_REVIEW,
        avatar_rgb=(217, 70, 239),
        birth_date=date(1991, 10, 8),
    ),
    UserSpec(
        slug="arif",
        username="arif_budiman",
        email="arif.showcase@questly.app",
        legal_name="Arif Budiman Santoso",
        phone_number="+6281399000112",
        bio="Teknisi AC & elektronik ringan area Karang Rejo.",
        social_media="@arifbudiman.id",
        verification_status=VerificationStatus.PENDING_REVIEW,
        avatar_rgb=(34, 197, 94),
        birth_date=date(1996, 5, 30),
    ),
    # --- 1 rejected KYC user (adds status diversity in Admin Users directory) ---
    UserSpec(
        slug="eko",
        username="eko_prasetyo",
        email="eko.showcase@questly.app",
        legal_name="Eko Prasetyo Utomo",
        phone_number="+6281399000113",
        bio="Warga Balikpapan Utara.",
        social_media="",
        verification_status=VerificationStatus.REJECTED,
        avatar_rgb=(120, 113, 108),
        birth_date=date(1997, 8, 12),
        rejection_reason=(
            "Foto e-KTP buram pada bagian NIK. Silakan unggah ulang di tempat terang."
        ),
    ),
)

SUPPORTING_EMAILS: tuple[str, ...] = tuple(u.email for u in SUPPORTING_USERS)


@dataclass(frozen=True)
class ApplicantSpec:
    user_slug: str
    message: str


@dataclass(frozen=True)
class OpenQuestSpec:
    slug: str
    giver_slug: str  # "primary" or supporting user slug
    title: str
    description: str
    category: str
    payment_amount: int
    latitude: Decimal
    longitude: Decimal
    start_in_hours: int
    expire_in_hours: int
    applicants: tuple[ApplicantSpec, ...] = ()
    minimum_level: int = 1


# 4 open/applied quests posted by the primary user, each with 4-5 rich applicants
PRIMARY_OPEN_QUESTS: tuple[OpenQuestSpec, ...] = (
    OpenQuestSpec(
        slug="primary_open_semayang",
        giver_slug="primary",
        title="Antar Dokumen Kontrak ke Kantor Pelabuhan Semayang",
        description=(
            "Perlu bantuan mengantar map dokumen kontrak bersegel dari area Sudirman "
            "ke loket administrasi Pelabuhan Semayang. Mohon foto tanda terima "
            "setelah diserahkan."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=75_000,
        latitude=Decimal("-1.274900"),
        longitude=Decimal("116.811200"),
        start_in_hours=18,
        expire_in_hours=72,
        applicants=(
            ApplicantSpec(
                "fajar",
                "Halo kak, saya sedang di sekitar Klandasan dan bisa berangkat "
                "dalam 15 menit. Motor siap dengan box anti hujan, estimasi "
                "selesai 45 menit.",
            ),
            ApplicantSpec(
                "rina",
                "Siap bantu antar dokumennya kak! Saya biasa antar berkas ke area "
                "Semayang, pasti langsung saya kirim foto tanda terima begitu "
                "selesai.",
            ),
            ApplicantSpec(
                "bagas",
                "Saya posisi dekat Pasar Baru, estimasi 30-45 menit sampai "
                "Semayang. Dokumen dijamin rapi dan aman.",
            ),
            ApplicantSpec(
                "citra",
                "Bisa langsung meluncur kak, kebetulan hari ini jadwal kosong "
                "sampai sore. Estimasi selesai 1 jam.",
            ),
            ApplicantSpec(
                "dimas",
                "Halo, saya bisa bantu ambil dan antar dokumennya hari ini. "
                "Estimasi perjalanan PP sekitar 50 menit.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="primary_open_bsb",
        giver_slug="primary",
        title="Bantu Belanja Perlengkapan Event di Balikpapan Superblock",
        description=(
            "Tolong belikan 3 pak kertas foto A4, 2 kotak spidol papan tulis, dan "
            "4 roll lakban"
            "bening di toko alat tulis BSB. Struk belanja akan diganti terpisah "
            "saat serah terima."
        ),
        category=QuestCategory.BUY_ON_BEHALF,
        payment_amount=120_000,
        latitude=Decimal("-1.273800"),
        longitude=Decimal("116.857600"),
        start_in_hours=24,
        expire_in_hours=96,
        applicants=(
            ApplicantSpec(
                "nadia",
                "Saya sering belanja kebutuhan event di BSB, tahu persis toko ATK "
                "yang stoknya lengkap. Estimasi selesai 1,5 jam.",
            ),
            ApplicantSpec(
                "citra",
                "Halo kak, saya tinggal 5 menit dari BSB. Bisa bantu pilihkan "
                "barang yang paling sesuai dan kirim foto struk real-time.",
            ),
            ApplicantSpec(
                "sari",
                "Siap bantu belanja kak, saya ada kendaraan roda empat jadi aman "
                "kalau ada tambahan barang. Estimasi 1 jam.",
            ),
            ApplicantSpec(
                "rina",
                "Saya siap meluncur ke BSB kak! Nanti setiap barang saya "
                "konfirmasi dulu sebelum dibayar di kasir.",
            ),
            ApplicantSpec(
                "putri",
                "Halo kak, saya bisa bantu belanjakan perlengkapan eventnya hari "
                "ini. Estimasi selesai sekitar 90 menit.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="primary_open_samsat",
        giver_slug="primary",
        title="Antre Perpanjangan STNK Tahunan di Samsat Balikpapan",
        description=(
            "Butuh bantuan antre nomor loket perpanjangan STNK tahunan di Samsat "
            "Jend. Sudirman"
            "mulai pagi hari agar saya bisa langsung datang saat giliran hampir "
            "dipanggil."
        ),
        category=QuestCategory.QUEUE_OR_WAIT,
        payment_amount=90_000,
        latitude=Decimal("-1.272400"),
        longitude=Decimal("116.842100"),
        start_in_hours=30,
        expire_in_hours=120,
        applicants=(
            ApplicantSpec(
                "putri",
                "Saya biasa bantu antre di Samsat Sudirman dari jam 07.30 WITA. "
                "Bisa update nomor antrean tiap 15 menit.",
            ),
            ApplicantSpec(
                "bagas",
                "Siap standby pagi di Samsat kak. Estimasi tunggu 1-2 jam sesuai "
                "kepadatan loket.",
            ),
            ApplicantSpec(
                "fajar",
                "Posisi saya dekat Sudirman, bisa langsung datang pagi-pagi ambil "
                "nomor antrean pertama.",
            ),
            ApplicantSpec(
                "hendra",
                "Halo kak, besok pagi saya luang dan bisa bantu antrekan di Samsat "
                "sampai giliran kakak tiba.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="primary_open_router",
        giver_slug="primary",
        title="Bantu Setup Router Wi-Fi & Printer Kantor di Damai",
        description=(
            "Baru ganti router dual-band dan printer wireless untuk ruang kerja "
            "kecil di Damai."
            "Perlu dibantu setting SSID, password, dan koneksikan ke 3 laptop "
            "Windows/Mac."
        ),
        category=QuestCategory.LIGHT_TECHNICAL_ASSISTANCE,
        payment_amount=150_000,
        latitude=Decimal("-1.258400"),
        longitude=Decimal("116.863200"),
        start_in_hours=36,
        expire_in_hours=144,
        applicants=(
            ApplicantSpec(
                "hendra",
                "Ini bidang saya sehari-hari kak! Bawa kabel LAN cadangan & tools "
                "lengkap. Estimasi beres 45-60 menit.",
            ),
            ApplicantSpec(
                "dimas",
                "Saya mahasiswa teknik informatika, biasa setup router dan sharing "
                "printer Wi-Fi. Estimasi selesai 1 jam.",
            ),
            ApplicantSpec(
                "fajar",
                "Bisa bantu setting router & instal driver printer untuk "
                "Windows/Mac kak. Siap datang sesuai jadwal.",
            ),
            ApplicantSpec(
                "nadia",
                "Pernah bantu setup jaringan kantor kecil untuk tim EO. Estimasi "
                "pengerjaan 1-1,5 jam.",
            ),
        ),
    ),
)

# 9 nearby open quests across Balikpapan (3 already applied to by primary user)
NEARBY_OPEN_QUESTS: tuple[OpenQuestSpec, ...] = (
    OpenQuestSpec(
        slug="nearby_klandasan_katering",
        giver_slug="sari",
        title="Ambil Pesanan Kotak Kue di Klandasan & Antar ke Damai",
        description=(
            "Ambil 2 dus kotak kue di toko bakery Klandasan lalu antar ke kantor "
            "klien di Jl. MT Haryono."
            "Harap bawa dengan hati-hati agar dus tidak miring."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=65_000,
        latitude=Decimal("-1.275200"),
        longitude=Decimal("116.831500"),
        start_in_hours=12,
        expire_in_hours=60,
        applicants=(
            ApplicantSpec(
                "primary",
                "Halo kak Sari, saya dekat Klandasan dan siap antar kue dengan "
                "hati-hati. Estimasi 40 menit sampai.",
            ),
            ApplicantSpec(
                "fajar",
                "Saya punya rak datar di motor, aman untuk dus kue. Siap jalan "
                "kapan saja.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="nearby_sepinggan_apotek",
        giver_slug="citra",
        title="Belikan Vitamin & Kebutuhan P3K di Apotek Sepinggan",
        description=(
            "Tolong belikan vitamin C, plester luka, dan termometer digital di "
            "apotek sekitar Sepinggan"
            "lalu antar ke perumahan dekat bandara."
        ),
        category=QuestCategory.BUY_ON_BEHALF,
        payment_amount=55_000,
        latitude=Decimal("-1.266300"),
        longitude=Decimal("116.898400"),
        start_in_hours=16,
        expire_in_hours=72,
        applicants=(
            ApplicantSpec(
                "primary",
                "Siap bantu belikan di apotek Sepinggan kak. Nanti saya kirim foto "
                "produk & struknya.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="nearby_ringroad_pindahan",
        giver_slug="nadia",
        title="Bantu Angkat 6 Kardus Dekorasi ke Mobil di Ring Road",
        description=(
            "Perlu 1 orang untuk membantu memindahkan 6 kardus properti dekorasi "
            "ringan dari ruko"
            "lantai 1 ke bagasi mobil pickup di area Ring Road."
        ),
        category=QuestCategory.LIGHT_PHYSICAL_ASSISTANCE,
        payment_amount=85_000,
        latitude=Decimal("-1.249800"),
        longitude=Decimal("116.879100"),
        start_in_hours=20,
        expire_in_hours=84,
        applicants=(
            ApplicantSpec(
                "primary",
                "Halo kak Nadia, saya siap bantu angkat kardus dekorasinya. "
                "Estimasi pengerjaan 45 menit.",
            ),
            ApplicantSpec(
                "bagas",
                "Siap bantu angkut barang kak, saya posisi di sekitar Balikpapan Baru.",
            ),
        ),
    ),
    OpenQuestSpec(
        slug="nearby_bb_taman",
        giver_slug="hendra",
        title="Rapikan Gudang Kecil & Sapu Teras Rumah di Balikpapan Baru",
        description=(
            "Merapikan rak perkakas di gudang ukuran 2x3 meter dan menyapu teras "
            "depan rumah."
            "Alat kebersihan sudah tersedia lengkap di lokasi."
        ),
        category=QuestCategory.CLEANING,
        payment_amount=110_000,
        latitude=Decimal("-1.244600"),
        longitude=Decimal("116.866800"),
        start_in_hours=24,
        expire_in_hours=96,
    ),
    OpenQuestSpec(
        slug="nearby_gunungbahagia_les",
        giver_slug="putri",
        title="Tutor Bahasa Inggris Percakapan 90 Menit di Gunung Bahagia",
        description=(
            "Cari tutor ramah untuk latihan conversation Bahasa Inggris persiapan "
            "wawancara kerja"
            "di kafe area Gunung Bahagia selama 90 menit."
        ),
        category=QuestCategory.TUTORING,
        payment_amount=140_000,
        latitude=Decimal("-1.262100"),
        longitude=Decimal("116.878500"),
        start_in_hours=28,
        expire_in_hours=120,
    ),
    OpenQuestSpec(
        slug="nearby_pasarbaru_antre",
        giver_slug="bagas",
        title="Antre Pengambilan Paket Cargo di Area Pasar Baru",
        description=(
            "Bantu antre di loket pengambilan paket cargo dekat Pasar Baru dengan "
            "surat kuasa"
            "yang akan dikirim via dokumen digital."
        ),
        category=QuestCategory.QUEUE_OR_WAIT,
        payment_amount=70_000,
        latitude=Decimal("-1.276800"),
        longitude=Decimal("116.839000"),
        start_in_hours=22,
        expire_in_hours=90,
    ),
    OpenQuestSpec(
        slug="nearby_karangrejo_laptop",
        giver_slug="rina",
        title="Bersihkan Fan Laptop & Instal Office di Karang Rejo",
        description=(
            "Laptop mulai agak panas saat dipakai kerja. Butuh bantuan bersihkan "
            "debu ventilasi"
            "dan bantu aktivasi paket aplikasi kerja standar."
        ),
        category=QuestCategory.LIGHT_TECHNICAL_ASSISTANCE,
        payment_amount=125_000,
        latitude=Decimal("-1.241200"),
        longitude=Decimal("116.845300"),
        start_in_hours=30,
        expire_in_hours=120,
    ),
    OpenQuestSpec(
        slug="nearby_dome_logistik",
        giver_slug="dimas",
        title="Ambil Spanduk Cetak di Percetakan & Antar ke BSCC Dome",
        description=(
            "Ambil 2 buah X-banner ukuran standar dari percetakan di MT Haryono "
            "dan serahkan ke"
            "panitia seminar di lobby BSCC Dome."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=60_000,
        latitude=Decimal("-1.257900"),
        longitude=Decimal("116.889400"),
        start_in_hours=18,
        expire_in_hours=72,
    ),
    OpenQuestSpec(
        slug="nearby_sudirman_kopi",
        giver_slug="fajar",
        title="Jasa Titip 4 Cup Kopi & Snack Rapat di Jl. Jend. Sudirman",
        description=(
            "Belikan 4 cup es kopi susu dan 1 box donat di kedai kopi area "
            "Sudirman untuk tamu rapat."
            "Biaya pembelian diganti sesuai struk saat pengantaran."
        ),
        category=QuestCategory.BUY_ON_BEHALF,
        payment_amount=50_000,
        latitude=Decimal("-1.274100"),
        longitude=Decimal("116.835800"),
        start_in_hours=14,
        expire_in_hours=48,
    ),
)


@dataclass(frozen=True)
class LifecycleQuestSpec:
    slug: str
    giver_slug: str
    adventurer_slug: str
    title: str
    description: str
    category: str
    payment_amount: int
    latitude: Decimal
    longitude: Decimal
    target_status: str  # "in_progress", "completed", "paid", "cancelled"
    apply_message: str
    evidence_count: int = 0
    rating_score: int | None = None
    rating_review: str = ""
    cancellation_reason: str = ""


# Active (in_progress / completed awaiting confirmation), Paid history, and Cancelled
LIFECYCLE_QUESTS: tuple[LifecycleQuestSpec, ...] = (
    # --- Active quests (3) ---
    LifecycleQuestSpec(
        slug="active_giver_in_progress",
        giver_slug="primary",
        adventurer_slug="rina",
        title="Bersihkan Halaman & Taman Rumah di Balikpapan Baru",
        description=(
            "Potong rumput tipis, sapu daun kering di halaman depan dan belakang, "
            "lalu masukkan"
            "ke kantong sampah taman."
        ),
        category=QuestCategory.CLEANING,
        payment_amount=180_000,
        latitude=Decimal("-1.245100"),
        longitude=Decimal("116.867500"),
        target_status="in_progress",
        apply_message=(
            "Siap bantu bersihkan halaman kak! Saya bisa bawa sarung tangan sendiri."
        ),
        evidence_count=1,
    ),
    LifecycleQuestSpec(
        slug="active_giver_completed",
        giver_slug="primary",
        adventurer_slug="dimas",
        title="Les Privat Matematika SMA 2 Jam di Gunung Bahagia",
        description=(
            "Bimbingan persiapan ujian kalkulus dasar dan trigonometri untuk kelas "
            "11 SMA"
            "selama 2 jam di ruang belajar rumah."
        ),
        category=QuestCategory.TUTORING,
        payment_amount=135_000,
        latitude=Decimal("-1.261800"),
        longitude=Decimal("116.879200"),
        target_status="completed",
        apply_message=(
            "Halo kak, saya tutor matematika SMA berpengalaman. Materi latihan soal "
            "sudah saya siapkan."
        ),
        evidence_count=2,
    ),
    LifecycleQuestSpec(
        slug="active_adventurer_in_progress",
        giver_slug="sari",
        adventurer_slug="primary",
        title="Bantu Angkut & Tata Kotak Arsip Kantor di Klandasan",
        description=(
            "Memindahkan 10 boks arsip administrasi dari ruang rapat ke rak gudang "
            "lantai 1"
            "dan memberi label tahun pada setiap boks."
        ),
        category=QuestCategory.LIGHT_PHYSICAL_ASSISTANCE,
        payment_amount=160_000,
        latitude=Decimal("-1.275600"),
        longitude=Decimal("116.832200"),
        target_status="in_progress",
        apply_message=(
            "Siap kak Sari, saya bisa langsung bantu tata boks arsipnya dengan rapi."
        ),
        evidence_count=1,
    ),
    # --- Paid quests involving primary user (5) ---
    LifecycleQuestSpec(
        slug="paid_primary_adv_1",
        giver_slug="nadia",
        adventurer_slug="primary",
        title="Antar Undangan VIP Seminar ke 3 Hotel di Sudirman",
        description=(
            "Mengantar amplop undangan resmi ke resepsionis 3 hotel sepanjang Jl. "
            "Jend. Sudirman."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=110_000,
        latitude=Decimal("-1.274500"),
        longitude=Decimal("116.834200"),
        target_status="paid",
        apply_message=(
            "Siap antar ke ketiga hotel kak Nadia, langsung saya foto tanda terimanya."
        ),
        evidence_count=2,
        rating_score=5,
        rating_review=(
            "Sangat cepat, rapi, dan update di setiap lokasi pengantaran. Recommended!"
        ),
    ),
    LifecycleQuestSpec(
        slug="paid_primary_adv_2",
        giver_slug="hendra",
        adventurer_slug="primary",
        title="Bantu Beli Kabel LAN & Switch 8-Port di Plaza Balikpapan",
        description=(
            "Belikan 1 unit switch gigabit 8-port dan 2 kabel patch Cat6 sepanjang 5 "
            "meter."
        ),
        category=QuestCategory.BUY_ON_BEHALF,
        payment_amount=95_000,
        latitude=Decimal("-1.276100"),
        longitude=Decimal("116.836400"),
        target_status="paid",
        apply_message=(
            "Kebetulan saya di dekat Plaza Balikpapan, bisa langsung cek stoknya "
            "sekarang."
        ),
        evidence_count=1,
        rating_score=5,
        rating_review=(
            "Barang sesuai spesifikasi dan pengiriman sangat tepat waktu. Terima kasih!"
        ),
    ),
    LifecycleQuestSpec(
        slug="paid_primary_giver_1",
        giver_slug="primary",
        adventurer_slug="fajar",
        title="Kirim Paket Sampel Kopi Lokal ke Bandara Sepinggan",
        description=(
            "Antar 1 kotak sampel kopi kemasan ke loket kargo domestik Bandara "
            "Sepinggan."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=85_000,
        latitude=Decimal("-1.268300"),
        longitude=Decimal("116.894400"),
        target_status="paid",
        apply_message=(
            "Siap meluncur ke Sepinggan kak, paket pasti aman sampai loket kargo."
        ),
        evidence_count=1,
        rating_score=5,
        rating_review=(
            "Fajar ramah dan sangat sigap, resi langsung dikirim lewat foto bukti."
        ),
    ),
    LifecycleQuestSpec(
        slug="paid_primary_giver_2",
        giver_slug="primary",
        adventurer_slug="putri",
        title="Bereskan Apartemen Studio Sebelum Tamu Datang di BSB",
        description=(
            "Vakum lantai, ganti seprai, dan rapikan dapur kecil di unit studio BSB."
        ),
        category=QuestCategory.CLEANING,
        payment_amount=150_000,
        latitude=Decimal("-1.273500"),
        longitude=Decimal("116.858100"),
        target_status="paid",
        apply_message=(
            "Saya biasa membersihkan apartemen studio, insyaAllah bersih kinclong "
            "dalam 2 jam."
        ),
        evidence_count=2,
        rating_score=5,
        rating_review=(
            "Hasil pembersihannya sangat rapi dan wangi, tepat waktu sesuai janji."
        ),
    ),
    LifecycleQuestSpec(
        slug="paid_primary_giver_3_unrated",
        giver_slug="primary",
        adventurer_slug="hendra",
        title="Pasang Bracket TV 43 Inci di Ruang Keluarga Damai",
        description=(
            "Memasang bracket dinding untuk TV LED 43 inci di dinding beton ruang "
            "keluarga."
        ),
        category=QuestCategory.LIGHT_TECHNICAL_ASSISTANCE,
        payment_amount=175_000,
        latitude=Decimal("-1.258900"),
        longitude=Decimal("116.864100"),
        target_status="paid",
        apply_message=(
            "Saya bawa bor beton dan waterpass sendiri kak, dijamin lurus dan kokoh."
        ),
        evidence_count=1,
        # Intentionally left unrated so primary user can test submitting a rating!
        rating_score=None,
    ),
    # --- Extra paid quests among supporting users (populates Leaderboard) ---
    LifecycleQuestSpec(
        slug="paid_support_1",
        giver_slug="sari",
        adventurer_slug="rina",
        title="Belanja Sayur & Bumbu Segar di Pasar Klandasan",
        description=(
            "Belanja bahan segar pagi hari sesuai daftar untuk kebutuhan katering "
            "siang."
        ),
        category=QuestCategory.BUY_ON_BEHALF,
        payment_amount=80_000,
        latitude=Decimal("-1.277200"),
        longitude=Decimal("116.832800"),
        target_status="paid",
        apply_message="Siap belanja pagi di Pasar Klandasan kak Sari.",
        evidence_count=1,
        rating_score=5,
        rating_review="Bahan yang dipilih segar semua, sangat membantu!",
    ),
    LifecycleQuestSpec(
        slug="paid_support_2",
        giver_slug="citra",
        adventurer_slug="dimas",
        title="Bantu Setup Spreadsheet Laporan Bulanan UMKM di Ring Road",
        description=(
            "Merapikan rumus rekap penjualan dan stok sederhana untuk toko kue rumahan."
        ),
        category=QuestCategory.LIGHT_TECHNICAL_ASSISTANCE,
        payment_amount=130_000,
        latitude=Decimal("-1.250400"),
        longitude=Decimal("116.878200"),
        target_status="paid",
        apply_message="Saya siap bantu buatkan template otomatisnya kak Citra.",
        evidence_count=1,
        rating_score=5,
        rating_review="Penjelasannya mudah dipahami dan rumusnya bekerja sempurna.",
    ),
    LifecycleQuestSpec(
        slug="paid_support_3",
        giver_slug="fajar",
        adventurer_slug="nadia",
        title="Bantu Kemas 25 Goodie Bag Acara Komunitas di MT Haryono",
        description=(
            "Menyusun isi 25 paket goodie bag dan menempel stiker label nama peserta."
        ),
        category=QuestCategory.LIGHT_PHYSICAL_ASSISTANCE,
        payment_amount=100_000,
        latitude=Decimal("-1.256200"),
        longitude=Decimal("116.865400"),
        target_status="paid",
        apply_message="Siap bantu kemas rapi dan cepat kak!",
        evidence_count=1,
        rating_score=5,
        rating_review=(
            "Pengerjaan cepat dan sangat teliti, tidak ada satu pun yang tertukar."
        ),
    ),
    LifecycleQuestSpec(
        slug="paid_support_4",
        giver_slug="rina",
        adventurer_slug="bagas",
        title="Angkut Meja Kerja Lipat dari Karang Rejo ke Damai",
        description=(
            "Bantu pindahkan 1 meja kerja lipat dan kursi kantor dengan kendaraan "
            "pickup kecil."
        ),
        category=QuestCategory.LIGHT_PHYSICAL_ASSISTANCE,
        payment_amount=140_000,
        latitude=Decimal("-1.242100"),
        longitude=Decimal("116.846800"),
        target_status="paid",
        apply_message="Siap angkut dengan aman kak Rina, saya bawa tali pengaman.",
        evidence_count=1,
        rating_score=4,
        rating_review="Barang sampai tanpa lecet, komunikasi baik.",
    ),
    LifecycleQuestSpec(
        slug="paid_support_5",
        giver_slug="dimas",
        adventurer_slug="citra",
        title="Antre Legalisir Dokumen Kampus di Balikpapan Selatan",
        description=(
            "Bantu antre loket legalisir ijazah dan ambil berkas setelah selesai dicap."
        ),
        category=QuestCategory.QUEUE_OR_WAIT,
        payment_amount=75_000,
        latitude=Decimal("-1.264500"),
        longitude=Decimal("116.881200"),
        target_status="paid",
        apply_message="Siap bantu antrekan di loket kak Dimas.",
        evidence_count=1,
        rating_score=5,
        rating_review="Sangat membantu di jam kerja, terima kasih banyak!",
    ),
    LifecycleQuestSpec(
        slug="paid_support_6",
        giver_slug="nadia",
        adventurer_slug="rina",
        title="Ambil Paket Kain di Ekspedisi Balikpapan Baru",
        description=(
            "Ambil 2 paket kain dari kantor ekspedisi dan antar ke studio acara."
        ),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=65_000,
        latitude=Decimal("-1.244200"),
        longitude=Decimal("116.866900"),
        target_status="paid",
        apply_message="Siap ambil dan antar langsung ke studio kak Nadia.",
        evidence_count=1,
        rating_score=5,
        rating_review="Respon cepat, barang sampai aman dan tepat waktu!",
    ),
    LifecycleQuestSpec(
        slug="paid_support_7",
        giver_slug="sari",
        adventurer_slug="fajar",
        title="Kirim 15 Box Nasi Kotak ke Kantor Area Sudirman",
        description=("Antar pesanan katering siang ke resepsionis gedung perkantoran."),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=75_000,
        latitude=Decimal("-1.274100"),
        longitude=Decimal("116.843200"),
        target_status="paid",
        apply_message="Saya bawa boks motor besar kak, aman tidak tumpah.",
        evidence_count=1,
        rating_score=5,
        rating_review="Pengantaran rapi dan tiba sebelum jam makan siang. Mantap!",
    ),
    LifecycleQuestSpec(
        slug="paid_support_8",
        giver_slug="hendra",
        adventurer_slug="fajar",
        title="Antar Sparepart Router dari Toko Komputer ke Damai",
        description=("Ambil pesanan kabel LAN dan adaptor router lalu kirim ke rumah."),
        category=QuestCategory.DELIVER_OR_COLLECT,
        payment_amount=55_000,
        latitude=Decimal("-1.260200"),
        longitude=Decimal("116.862500"),
        target_status="paid",
        apply_message="Langsung meluncur ke toko komputer kak Hendra.",
        evidence_count=1,
        rating_score=5,
        rating_review="Cepat banget sampainya, komunikasi juga ramah.",
    ),
    LifecycleQuestSpec(
        slug="paid_support_9",
        giver_slug="citra",
        adventurer_slug="putri",
        title="Rapikan Ruang Tamu & Dapur Setelah Acara Keluarga",
        description=(
            "Sapu, pel lantai ruang tamu, dan cuci perlengkapan makan ringan."
        ),
        category=QuestCategory.CLEANING,
        payment_amount=110_000,
        latitude=Decimal("-1.253800"),
        longitude=Decimal("116.880500"),
        target_status="paid",
        apply_message="Siap bantu bereskan rumah sampai kinclong kak Citra!",
        evidence_count=1,
        rating_score=5,
        rating_review="Kerjanya teliti, bersih sekali, dan sangat sopan.",
    ),
    LifecycleQuestSpec(
        slug="paid_support_10",
        giver_slug="bagas",
        adventurer_slug="hendra",
        title="Setting Printer WiFi & Sharing Folder Kantor Kecil",
        description=(
            "Hubungkan printer Canon ke jaringan WiFi agar bisa dipakai 3 laptop."
        ),
        category=QuestCategory.LIGHT_TECHNICAL_ASSISTANCE,
        payment_amount=120_000,
        latitude=Decimal("-1.248900"),
        longitude=Decimal("116.854200"),
        target_status="paid",
        apply_message="Siap bantu setting printer WiFi sampai semua laptop bisa print.",
        evidence_count=1,
        rating_score=5,
        rating_review="Masalah langsung beres dalam 30 menit, sangat paham teknis!",
    ),
    LifecycleQuestSpec(
        slug="paid_support_11",
        giver_slug="sari",
        adventurer_slug="dimas",
        title="Bantu Les Matematika SMP Persiapan Ujian Akhir",
        description=("Pendampingan belajar 2 jam materi aljabar dan geometri kelas 8."),
        category=QuestCategory.TUTORING,
        payment_amount=125_000,
        latitude=Decimal("-1.275500"),
        longitude=Decimal("116.835100"),
        target_status="paid",
        apply_message="Siap mengajar dengan sabar dan bawa latihan soal kak Sari.",
        evidence_count=1,
        rating_score=5,
        rating_review="Anak saya jadi cepat paham, cara mengajarnya sabar dan jelas.",
    ),
    # --- Cancelled quest (shows escrow refund in primary user's wallet statement) ---
    LifecycleQuestSpec(
        slug="cancelled_primary_1",
        giver_slug="primary",
        adventurer_slug="bagas",
        title="Antre Tiket Kapal Pelni di Pelabuhan Semayang (Dibatalkan)",
        description=(
            "Perlu bantuan antre tiket keberangkatan, dibatalkan karena jadwal "
            "perjalanan berubah."
        ),
        category=QuestCategory.QUEUE_OR_WAIT,
        payment_amount=60_000,
        latitude=Decimal("-1.274700"),
        longitude=Decimal("116.811800"),
        target_status="cancelled",
        apply_message="Siap bantu antre kak.",
        cancellation_reason="Jadwal keberangkatan ditunda minggu depan, mohon maaf.",
    ),
)


@dataclass(frozen=True)
class ReportSpec:
    slug: str
    reporter_slug: str
    target_type: str  # "quest" or "user"
    target_slug: str  # quest slug or user slug
    category: str
    reason: str
    forward_to: str = ""  # "", "quest_moderation", or "user_moderation"


SHOWCASE_REPORTS: tuple[ReportSpec, ...] = (
    ReportSpec(
        slug="report_quest_1",
        reporter_slug="dimas",
        target_type="quest",
        target_slug="nearby_pasarbaru_antre",
        category=ReportCategory.FALSE_INFORMATION,
        reason=(
            "Deskripsi quest tidak mencantumkan berat barang cargo dan lokasi "
            "loket yang tepat,"
            "berpotensi menyesatkan pelamar saat tiba di lokasi."
        ),
        forward_to="quest_moderation",
    ),
    ReportSpec(
        slug="report_quest_2",
        reporter_slug="rina",
        target_type="quest",
        target_slug="nearby_sudirman_kopi",
        category=ReportCategory.OTHER,
        reason=(
            "Perlu klarifikasi nominal penggantian belanja kopi dan snack agar "
            "tidak terjadi"
            "selisih pembayaran di luar escrow."
        ),
    ),
    ReportSpec(
        slug="report_user_1",
        reporter_slug="putri",
        target_type="user",
        target_slug="eko",
        category=ReportCategory.SPAM,
        reason=(
            "Akun ini berulang kali mengirim pesan promosi di luar topik quest "
            "saat diskusi"
            "pekerjaan sebelumnya."
        ),
        forward_to="user_moderation",
    ),
    ReportSpec(
        slug="report_user_2",
        reporter_slug="fajar",
        target_type="user",
        target_slug="bagas",
        category=ReportCategory.OTHER,
        reason=(
            "Terlambat hadir lebih dari 45 menit tanpa kabar pada janji serah "
            "terima barang sebelumnya."
        ),
    ),
)


SHOWCASE_QUEST_TITLES: tuple[str, ...] = tuple(
    q.title for q in (*PRIMARY_OPEN_QUESTS, *NEARBY_OPEN_QUESTS, *LIFECYCLE_QUESTS)
)
