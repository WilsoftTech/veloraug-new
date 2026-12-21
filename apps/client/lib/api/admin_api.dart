import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;

import '../auth/oauth_client.dart';
import '../l10n/app_localizations.dart';
import 'admin_media.dart';
import 'catalogue_api.dart' show EditionKind, ageRatingCodes, parseAgeRating;
import 'safe_urls.dart';

/// An upload key for one item, as listed. The key itself is never listed.
class UploadKeyInfo {
  const UploadKeyInfo({
    required this.id,
    required this.label,
    required this.expiresAt,
    required this.used,
    required this.revoked,
  });

  final String id;
  final String label;
  final DateTime expiresAt;
  final bool used;
  final bool revoked;
}

/// A movie's one video, or one episode, with its newest upload's state.
class AdminItem {
  const AdminItem({
    required this.id,
    this.season,
    this.episode,
    this.episodeTitle,
    this.approved = false,
    this.video,
    this.videoReason,
    this.previewable = false,
    this.filename,
    this.creditHints,
    this.keys = const [],
    this.progress,
    this.etaSeconds,
    this.queuePosition,
    this.sizeBytes,
    this.hidden = false,
  });

  final String id;
  final int? season;
  final int? episode;
  final String? episodeTitle;
  final bool approved;

  /// The newest original's state: `uploading`, `processing`, `ready`,
  /// `failed`… or null before any upload.
  final String? video;
  final String? videoReason;
  final bool previewable;
  final String? filename;
  final String? creditHints;
  final List<UploadKeyInfo> keys;

  /// How far the media worker has got converting or publishing, 0 to 100,
  /// from its own reports. Null in any other state.
  final int? progress;

  /// Time left converting or publishing, at the rate so far.
  final int? etaSeconds;

  /// Waiting to be converted: its place in the queue, from 1.
  final int? queuePosition;
  final int? sizeBytes;

  /// Hidden from viewers on its own, apart from its series.
  final bool hidden;
}

/// A TMDB title the admin can choose.
class TmdbMatch {
  const TmdbMatch({
    required this.tmdbId,
    required this.title,
    this.originalTitle,
    this.year,
    this.overview,
    this.posterUrl,
  });

  final int tmdbId;
  final String title;
  final String? originalTitle;
  final int? year;
  final String? overview;
  final String? posterUrl;
}

/// An edition as the admin screens see it, published or not.
class AdminEdition {
  const AdminEdition({
    required this.id,
    required this.kind,
    required this.displayTitle,
    required this.language,
    required this.status,
    this.submittedYear,
    this.test = false,
    this.tmdbLookup,
    this.sourceTmdbId,
    this.sourceTitle,
    this.sourceYear,
    this.sourceOverview,
    this.detailsFrom,
    this.posterPath,
    this.posterUrl,
    this.vjId,
    this.vjName,
    this.items = const [],
    this.missing = const [],
    this.matches = const [],
    this.categories = const [],
    this.incomplete = false,
    this.overview,
    this.backdropPath,
    this.backdropUrl,
    this.trailerKey,
    this.sourceBackdropUrl,
    this.sourceTrailerKey,
    this.publishedAt,
    this.ageRating,
    this.sharedWith = 0,
  });

  final String id;
  final EditionKind kind;
  final String displayTitle;
  final int? submittedYear;
  final String language;

  /// `draft`, `published` or `hidden`.
  final String status;
  final bool test;

  /// `clear`, `choose`, `none`, `failed`, `chosen`, `manual`, or null
  /// before TMDB has been asked.
  final String? tmdbLookup;
  final int? sourceTmdbId;
  final String? sourceTitle;
  final int? sourceYear;
  final String? sourceOverview;

  /// `tmdb` or `manual`, once details are chosen.
  final String? detailsFrom;
  final String? posterPath;
  final String? posterUrl;
  final String? vjId;
  final String? vjName;
  final List<AdminItem> items;

  /// What publishing still needs, in the API's words.
  final List<String> missing;
  final List<TmdbMatch> matches;

  /// VeloraUG's own categories, such as Indian or Kids, in the order added.
  final List<String> categories;

  /// No video of it has finished uploading yet.
  final bool incomplete;

  /// The edition's own description, backdrop and trailer, which viewers see
  /// over the source's. Null: the source's show.
  final String? overview;
  final String? backdropPath;
  final String? backdropUrl;
  final String? trailerKey;
  final String? sourceBackdropUrl;
  final String? sourceTrailerKey;

  /// When it was first published. Set on a withdrawn title too.
  final DateTime? publishedAt;

  /// The source's age rating, set by an admin and shared by every VJ's
  /// edition of the title: one of [ageRatingCodes], or null.
  final String? ageRating;

  /// How many other titles share its details: changing the age rating
  /// changes theirs too, unless it is given its own copy first.
  final int sharedWith;

  /// TMDB was asked and has nothing, or couldn't be reached, and no details
  /// are chosen yet: they need typing in, or another search.
  bool get detailsMissingFromTmdb =>
      detailsFrom == null && (tmdbLookup == 'none' || tmdbLookup == 'failed');

  bool get published => status == 'published';
  bool get hidden => status == 'hidden';

  /// Back to a draft, once published.
  bool get withdrawn => status == 'draft' && publishedAt != null;
}

/// A category, with how many editions have it, for autocomplete.
class AdminCategory {
  const AdminCategory({
    required this.id,
    required this.name,
    required this.slug,
    this.editions = 0,
  });

  final String id;
  final String name;
  final String slug;
  final int editions;
}

class PosterOption {
  const PosterOption({required this.path, required this.url});

  final String path;
  final String url;
}

class PosterOptions {
  const PosterOptions({this.chosen, this.options = const []});

  final String? chosen;
  final List<PosterOption> options;
}

class CreditSuggestion {
  const CreditSuggestion({
    required this.name,
    required this.foundIn,
    this.vjId,
  });

  /// Null when the name matches no known VJ.
  final String? vjId;
  final String name;

  /// Where it was found: the file's name or one of its tags.
  final String foundIn;
}

class Credit {
  const Credit({this.vjId, this.vjName, this.suggestions = const []});

  final String? vjId;
  final String? vjName;
  final List<CreditSuggestion> suggestions;
}

class AdminVj {
  const AdminVj({
    required this.id,
    required this.name,
    required this.slug,
    this.matchNames = const [],
    this.photoUrl,
    this.bio,
    this.editions = 0,
    this.active = true,
    this.featured = false,
    this.sortOrder,
    this.links = const {},
    this.published = 0,
    this.hidden = 0,
    this.drafts = 0,
    this.viewers = 0,
  });

  final String id;
  final String name;
  final String slug;

  /// Other spellings found in file names, for suggesting credits.
  final List<String> matchNames;
  final String? photoUrl;
  final String? bio;

  /// Every title credited to them.
  final int editions;

  /// Inactive: left out of the app's VJ list; their titles stay.
  final bool active;

  /// Listed first in the app.
  final bool featured;

  /// Their place in the app's list, after featured VJs. Null for none.
  final int? sortOrder;

  /// Their own pages, by name: facebook, instagram, tiktok, youtube, x,
  /// whatsapp, website.
  final Map<String, String> links;
  final int published;
  final int hidden;
  final int drafts;

  /// Viewers of their titles in the last 30 days.
  final int viewers;
}

/// The links a VJ can have, in the order they are shown.
const List<String> vjLinkNames = [
  'facebook',
  'instagram',
  'tiktok',
  'youtube',
  'x',
  'whatsapp',
  'website',
];

/// A series edition, for adding a dropped episode to it.
class AdminSeries {
  const AdminSeries({
    required this.id,
    required this.title,
    required this.language,
    required this.status,
    this.vjId,
    this.vjName,
    this.episodes = const [],
  });

  final String id;
  final String title;
  final String language;
  final String status;
  final String? vjId;
  final String? vjName;

  /// (season, episode) of each episode it has.
  final List<(int?, int?)> episodes;

  bool hasEpisode(int season, int episode) =>
      episodes.any((e) => e.$1 == season && e.$2 == episode);
}

class AdminLanguage {
  const AdminLanguage({required this.code, required this.name});

  final String code;
  final String name;
}

/// A pass and its price, Step 10C. No price: not for sale.
class AdminPassPlan {
  const AdminPassPlan({
    required this.id,
    required this.days,
    this.priceUgx,
    String? displayName,
    this.maxDevices = 1,
    this.maxStreams = 1,
    this.featured = false,
    this.forSale = false,
    this.legacy = false,
  }) : displayName = displayName ?? id;

  /// Such as velora_prime, or a legacy day, week or month.
  final String id;
  final int days;
  final int? priceUgx;
  final String displayName;
  final int maxDevices;
  final int maxStreams;
  final bool featured;
  final bool forSale;

  /// Step 10B's passes, kept for history and never for sale again.
  final bool legacy;
}

class BillingMetrics {
  const BillingMetrics({
    required this.activeSubscribers,
    required this.byPlan,
    required this.revenueUgx,
    required this.failed,
    required this.reversed,
    required this.pending,
    required this.devices,
    required this.playing,
    this.refunded = 0,
    this.revenueTodayUgx = 0,
    this.revenue7DaysUgx = 0,
    this.successRate,
    this.endingSoon = 0,
    this.granted = 0,
    this.daily = const [],
    this.timeoutMinutes = 60,
  });

  final int activeSubscribers;

  /// Plan name, and its subscribers now.
  final List<(String, int)> byPlan;
  final int revenueUgx;
  final int failed;
  final int reversed;
  final int pending;
  final int devices;
  final int playing;

  /// Payments marked refunded in the last 30 days.
  final int refunded;
  final int revenueTodayUgx;
  final int revenue7DaysUgx;

  /// Paid of those settled in the last 30 days, 0 to 1. Null with none.
  final double? successRate;

  /// Subscribers whose pass ends within 3 days, with nothing after it.
  final int endingSoon;

  /// Free-day grants in the last 30 days.
  final int granted;

  /// The last 30 days in Kampala, oldest first.
  final List<DayRevenue> daily;

  /// A payment still open this many minutes after it began is settled.
  final int timeoutMinutes;
}

class DayRevenue {
  const DayRevenue({
    required this.day,
    required this.revenueUgx,
    required this.completed,
  });

  final DateTime day;
  final int revenueUgx;
  final int completed;
}

class AdminPayment {
  const AdminPayment({
    required this.id,
    required this.userId,
    required this.planName,
    required this.amountUgx,
    required this.state,
    required this.createdAt,
    this.method,
    this.reference,
    this.reason,
    this.contact,
    this.planId,
    this.completedAt,
    this.trackingId,
  });

  final String id;
  final String userId;
  final String planName;
  final String? planId;
  final DateTime? completedAt;

  /// Pesapal's ID for the order, once it was sent there.
  final String? trackingId;
  final int amountUgx;
  final String state;
  final DateTime createdAt;
  final String? method;
  final String? reference;
  final String? reason;

  /// Masked by the API: a***@example.com.
  final String? contact;
}

/// A page of payments, and how many match in all.
class TransactionPage {
  const TransactionPage({required this.payments, required this.total});

  final List<AdminPayment> payments;
  final int total;
}

/// One step of a payment: started, sent, completed, failed, expired,
/// reversed or refunded. [at] is null when its time wasn't recorded.
class PaymentStep {
  const PaymentStep({required this.step, this.at});

  final String step;
  final DateTime? at;
}

class AdminPass {
  const AdminPass({
    required this.id,
    required this.planName,
    required this.startsAt,
    required this.endsAt,
    this.paymentId,
    this.grantId,
    this.revokedAt,
    this.canDownload = true,
    this.voucherId,
  });

  final String id;
  final String planName;
  final DateTime startsAt;
  final DateTime endsAt;

  /// One or the other: bought, or given by an admin.
  final String? paymentId;
  final String? grantId;
  final DateTime? revokedAt;

  /// Only a bought pass downloads: free days are watch-only.
  final bool canDownload;

  /// A gift voucher's pass.
  final String? voucherId;
}

class PaymentDetail {
  const PaymentDetail({
    required this.payment,
    required this.timeline,
    this.pass,
    this.refundedAt,
  });

  final AdminPayment payment;
  final List<PaymentStep> timeline;
  final AdminPass? pass;
  final DateTime? refundedAt;
}

/// Free days an admin gave, and why.
class AdminGrant {
  const AdminGrant({
    required this.id,
    required this.planName,
    required this.days,
    required this.reason,
    required this.createdAt,
    this.grantedByEmail,
  });

  final String id;
  final String planName;
  final int days;
  final String reason;
  final DateTime createdAt;
  final String? grantedByEmail;
}

/// One account: passes, payments, grants and devices.
/// Who an account is, from Neon Auth: its email masked, as a***@example.com.
class AccountInfo {
  const AccountInfo({
    required this.joinedAt,
    this.contact,
    this.name,
    this.emailVerified = true,
    this.banned = false,
  });

  final String? contact;
  final String? name;
  final DateTime joinedAt;
  final bool emailVerified;
  final bool banned;
}

/// What an account has now: a paid plan, an admin's free days, a gift
/// voucher redeemed, or nothing.
enum AccountAccess { paid, freeDays, gift, none }

enum VoucherState { available, redeemed, expired, revoked }

/// A gift voucher: days an admin gave one account, emailed to it.
class AdminVoucher {
  const AdminVoucher({
    required this.id,
    required this.userId,
    required this.planName,
    required this.days,
    required this.maxDevices,
    required this.maxStreams,
    required this.redeemBy,
    required this.createdAt,
    required this.state,
    required this.emailState,
    required this.emailAttempts,
    this.contact,
    this.note,
    this.emailSentAt,
    this.redeemedAt,
  });

  final String id;
  final String userId;

  /// Masked: a***@example.com.
  final String? contact;
  final String planName;
  final int days;
  final int maxDevices;
  final int maxStreams;
  final String? note;
  final DateTime redeemBy;
  final DateTime createdAt;
  final VoucherState state;

  /// pending, sending, sent or failed.
  final String emailState;
  final int emailAttempts;
  final DateTime? emailSentAt;
  final DateTime? redeemedAt;
}

/// One account found by [AdminApi.findAccounts].
class AdminAccount {
  const AdminAccount({
    required this.userId,
    required this.info,
    required this.access,
    required this.activeDevices,
    this.planName,
    this.endsAt,
  });

  final String userId;
  final AccountInfo info;
  final AccountAccess access;
  final String? planName;
  final DateTime? endsAt;
  final int activeDevices;
}

class AccountSearchPage {
  const AccountSearchPage({required this.accounts, required this.hasMore});

  final List<AdminAccount> accounts;
  final bool hasMore;
}

/// A download on a paid plan, for support: 0026.
class AdminDownload {
  const AdminDownload({
    required this.id,
    required this.title,
    required this.deviceLabel,
    required this.state,
    required this.createdAt,
    this.completedAt,
  });

  final String id;
  final String title;
  final String deviceLabel;

  /// pending, completed, expired or reset.
  final String state;
  final DateTime createdAt;
  final DateTime? completedAt;
}

class AccountBilling {
  const AccountBilling({
    required this.userId,
    this.info,
    this.passes = const [],
    this.payments = const [],
    this.grants = const [],
    this.devices = const [],
    this.downloads = const [],
  });

  final String userId;

  /// Downloads on paid plans, newest first.
  final List<AdminDownload> downloads;

  /// Null when Neon Auth has no such account.
  final AccountInfo? info;
  final List<AdminPass> passes;
  final List<AdminPayment> payments;
  final List<AdminGrant> grants;
  final List<AdminDevice> devices;
}

class AdminSubscriber {
  const AdminSubscriber({
    required this.userId,
    required this.planName,
    required this.endsAt,
    required this.maxDevices,
    required this.activeDevices,
    this.contact,
  });

  final String userId;
  final String planName;
  final DateTime endsAt;
  final int maxDevices;
  final int activeDevices;
  final String? contact;
}

class AdminDevice {
  const AdminDevice({
    required this.id,
    required this.label,
    required this.platform,
    required this.lastActiveAt,
    this.revokedAt,
  });

  final String id;
  final String label;
  final String platform;
  final DateTime lastActiveAt;
  final DateTime? revokedAt;
}

class PlanChangeEntry {
  const PlanChangeEntry({
    required this.planId,
    required this.changedAt,
    this.oldPriceUgx,
    this.newPriceUgx,
  });

  final String planId;
  final DateTime changedAt;
  final int? oldPriceUgx;
  final int? newPriceUgx;
}

class AdminEntry {
  const AdminEntry({
    required this.userId,
    required this.addedAt,
    this.email,
    this.addedByEmail,
  });

  final String userId;
  final String? email;
  final String? addedByEmail;
  final DateTime addedAt;
}

/// A new upload key. [uploadKey] is shown once and never kept.
class KeyMade {
  const KeyMade({
    required this.keyId,
    required this.uploadKey,
    required this.expiresAt,
    this.editionId,
    this.itemId,
  });

  final String keyId;
  final String uploadKey;
  final DateTime expiresAt;

  /// Set when the key came with a new draft.
  final String? editionId;
  final String? itemId;
}

/// Typed-in details, when TMDB has nothing.
class ManualDetails {
  const ManualDetails({
    required this.title,
    this.overview,
    this.year,
    this.genres = const [],
    this.runtimeMinutes,
    this.ageRating,
    this.trailer,
    this.backdropPath,
  });

  final String title;
  final String? overview;
  final int? year;
  final List<String> genres;
  final int? runtimeMinutes;

  /// One of [ageRatingCodes], or null for none.
  final String? ageRating;

  /// A YouTube address or key: the edition's own trailer.
  final String? trailer;

  /// A backdrop already uploaded for this edition.
  final String? backdropPath;

  /// A copy with [backdropPath], once the chosen image is uploaded.
  ManualDetails withBackdrop(String path) => ManualDetails(
    title: title,
    overview: overview,
    year: year,
    genres: genres,
    runtimeMinutes: runtimeMinutes,
    ageRating: ageRating,
    trailer: trailer,
    backdropPath: path,
  );

  Map<String, Object?> toJson() => {
    'title': title,
    'overview': overview,
    'year': year,
    'genres': genres,
    'runtime_minutes': runtimeMinutes,
    'age_rating': ?ageRating,
    'trailer': ?trailer,
    'backdrop_path': ?backdropPath,
  };
}

/// A published title whose details, poster and backdrop can be reused.
class PublishedTitle {
  const PublishedTitle({
    required this.id,
    required this.kind,
    required this.title,
    required this.publishedAt,
    this.posterUrl,
    this.vjName,
    this.firstSeason,
    this.firstEpisode,
    this.hasOverview = false,
    this.hasTrailer = false,
    this.hasBackdrop = false,
    this.categories = const [],
  });

  final String id;
  final EditionKind kind;
  final String title;
  final DateTime publishedAt;
  final String? posterUrl;
  final String? vjName;

  /// A series' first published episode.
  final int? firstSeason;
  final int? firstEpisode;

  /// Its own extras, which can be copied when ticked.
  final bool hasOverview;
  final bool hasTrailer;
  final bool hasBackdrop;
  final List<String> categories;
}

/// A published title to share the details, poster and backdrop of, and
/// which of its own extras to copy too. Nothing extra by default.
class ReuseChoice {
  const ReuseChoice({
    required this.editionId,
    this.copyOverview = false,
    this.copyTrailer = false,
    this.copyCategories = false,
    this.replace = false,
  });

  final String editionId;
  final bool copyOverview;
  final bool copyTrailer;
  final bool copyCategories;

  /// Over what the title already has. Off: only what it lacks is filled.
  final bool replace;

  Map<String, Object?> toJson() => {
    'edition_id': editionId,
    'copy_overview': copyOverview,
    'copy_trailer': copyTrailer,
    'copy_categories': copyCategories,
    'replace': replace,
  };
}

/// What a TMDB search found: `clear`, `choose`, `none` or `failed`.
class LookupResult {
  const LookupResult({required this.outcome, required this.edition});

  final String outcome;
  final AdminEdition edition;
}

/// A title in the Library: published, hidden, or withdrawn back to a draft.
class LibraryTitle {
  const LibraryTitle({
    required this.id,
    required this.kind,
    required this.title,
    required this.state,
    required this.updatedAt,
    this.posterUrl,
    this.vjId,
    this.vjName,
    this.publishedAt,
    this.episodes = 0,
    this.hiddenEpisodes = 0,
    this.waiting = 0,
    this.viewers = 0,
    this.categories = const [],
    this.year,
  });

  final String id;
  final EditionKind kind;
  final String title;

  /// `published`, `hidden` or `withdrawn`.
  final String state;
  final DateTime updatedAt;
  final String? posterUrl;
  final String? vjId;
  final String? vjName;
  final DateTime? publishedAt;
  final int episodes;
  final int hiddenEpisodes;

  /// Episodes waiting for approval.
  final int waiting;

  /// Viewers who played part of it lately: see [LibraryPage.viewerDays].
  final int viewers;
  final List<String> categories;
  final int? year;
}

class LibraryPage {
  const LibraryPage({
    required this.titles,
    required this.total,
    this.viewerDays = 30,
  });

  final List<LibraryTitle> titles;

  /// How many match, on every page.
  final int total;
  final int viewerDays;
}

/// What a change to many titles did to each.
class BulkOutcome {
  const BulkOutcome({required this.changed, required this.skipped});

  final int changed;

  /// Title ID, and why it wasn't changed.
  final Map<String, String> skipped;
}

/// What the server is set up with: shown in Settings, changed only on the
/// server.
class ServerInfo {
  const ServerInfo({
    required this.environment,
    required this.apiVersion,
    this.schemaVersion,
    this.pesapalConfigured = false,
    this.pesapalEnvironment = 'sandbox',
    this.tmdbConfigured = false,
    this.playbackConfigured = false,
    this.serverTimeoutMinutes = 60,
    this.videoLimitGb = 50,
    this.imageLimitMb = 2,
    this.qualities = const [],
  });

  final String environment;
  final String apiVersion;
  final String? schemaVersion;
  final bool pesapalConfigured;
  final String pesapalEnvironment;
  final bool tmdbConfigured;
  final bool playbackConfigured;
  final int serverTimeoutMinutes;
  final int videoLimitGb;
  final int imageLimitMb;
  final List<String> qualities;
}

/// Settings admins change: [values] as stored, or their defaults.
class AdminSettings {
  const AdminSettings({
    required this.values,
    required this.defaults,
    required this.server,
  });

  final Map<String, Object?> values;
  final Map<String, Object?> defaults;
  final ServerInfo server;
}

enum AdminFailure {
  /// The app has no session, so it sent nothing.
  signedOut,

  /// The API refused the token: 401.
  refused,

  /// 403: this account isn't an admin.
  notAdmin,

  /// 404: it no longer exists.
  notFound,

  /// 409: publishing refused, with what is missing, or another conflict.
  conflict,

  /// 400 or 422: the API refused what was sent, and says why.
  invalid,

  /// 413 or 415: the image is too big, or isn't the image it says.
  badImage,

  /// 503: the API, its database, TMDB or playback isn't available.
  busy,

  /// No answer: no network, the API stopped, a timeout, or CORS.
  unreachable,

  /// Any other answer.
  unexpected,
}

class AdminException implements Exception {
  const AdminException(
    this.failure, {
    this.detail,
    this.missing = const [],
    this.fieldErrors = const {},
  });

  final AdminFailure failure;

  /// The API's own explanation, for a refused change. Only admins see it.
  final String? detail;

  /// For a refused publish: what is still needed.
  final List<String> missing;

  /// For refused settings: each wrong one's key, and why.
  final Map<String, String> fieldErrors;

  @override
  String toString() => 'AdminException(${failure.name})';
}

Never _bad() => throw const AdminException(AdminFailure.unexpected);

T _need<T>(Object? value) => value is T ? value : _bad();

T? _maybe<T>(Object? value) => value == null ? null : _need<T>(value);

DateTime _time(Object? value) =>
    DateTime.tryParse(_need<String>(value)) ?? _bad();

List<Map<String, Object?>> _rows(Object? value) => [
  for (final row in _need<List<Object?>>(value))
    _need<Map<String, Object?>>(row),
];

/// The admin routes, /api/v1/admin/…, with the signed-in admin's token.
///
/// The token is sent only in the Authorization header, and never logged or
/// kept. Upload keys in answers are returned to the screen once, never kept.
class AdminApi {
  AdminApi({
    required this.baseUrl,
    required this.mediaBaseUrl,
    required this.httpClient,
    required this.accessToken,
    this.timeout = const Duration(seconds: 30),
  });

  final Uri baseUrl;

  /// The only server images are uploaded to.
  final Uri mediaBaseUrl;
  final http.Client httpClient;
  final Future<String?> Function() accessToken;

  /// TMDB lookups happen while the API answers, so allow longer.
  final Duration timeout;

  /// True for an admin, false for anyone else signed in. Throws when it
  /// can't tell.
  Future<bool> isAdmin() async {
    try {
      await _send('GET', '/me');
      return true;
    } on AdminException catch (error) {
      if (error.failure == AdminFailure.notAdmin) return false;
      rethrow;
    }
  }

  Future<List<AdminEdition>> drafts() async {
    final json = _need<Map<String, Object?>>(await _send('GET', '/drafts'));
    return [for (final row in _rows(json['editions'])) _edition(row)];
  }

  /// Starts a draft, or with [seriesEditionId] adds an episode to a series.
  Future<KeyMade> createDraft({
    required EditionKind kind,
    String? title,
    int? year,
    String? language,
    String? seriesEditionId,
    int? season,
    int? episode,
    String? episodeTitle,
  }) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/drafts', {
        'kind': kind.name,
        'title': ?title,
        'year': ?year,
        'language': ?language,
        'series_edition_id': ?seriesEditionId,
        'season': ?season,
        'episode': ?episode,
        'episode_title': ?episodeTitle,
      }),
    );
    return _key(json);
  }

  /// Deletes an edition for good, with its videos. A published one only
  /// with [published], once the admin has confirmed it.
  Future<void> deleteEdition(String id, {bool published = false}) async {
    await _send(
      'DELETE',
      '/editions/${_id(id)}${published ? '?published=true' : ''}',
    );
  }

  /// Deletes every draft. Published and hidden editions stay. The IDs of
  /// the drafts the server deleted.
  Future<List<String>> deleteAllDrafts() async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/drafts/delete-all', {'confirm': 'DELETE'}),
    );
    return [
      for (final id in _need<List<Object?>>(json['ids'] ?? const []))
        _need<String>(id),
    ];
  }

  /// Published, hidden and withdrawn titles, 50 at a time.
  Future<LibraryPage> library({
    String? query,
    String? vjId,
    EditionKind? kind,
    String? category,
    String? state,
    String sort = 'newest',
    int offset = 0,
  }) async {
    final params = {
      if (query != null && query.trim().isNotEmpty) 'q': query.trim(),
      'vj': ?vjId,
      'kind': ?kind?.name,
      if (category != null && category.isNotEmpty) 'category': category,
      'state': ?state,
      'sort': sort,
      if (offset > 0) 'offset': '$offset',
    };
    final encoded = Uri(queryParameters: params).query;
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/library?$encoded'),
    );
    return LibraryPage(
      total: _need<int>(json['total']),
      viewerDays: _need<int>(json['viewer_days'] ?? 30),
      titles: [
        for (final row in _rows(json['titles']))
          LibraryTitle(
            id: _need<String>(row['id']),
            kind: row['kind'] == 'series'
                ? EditionKind.series
                : EditionKind.movie,
            title: _need<String>(row['display_title']),
            state: _need<String>(row['state']),
            updatedAt: _time(row['updated_at']),
            posterUrl: safeImageUrl(row['poster_url'], gateway: mediaBaseUrl),
            vjId: _maybe<String>(row['vj_id']),
            vjName: _maybe<String>(row['vj_name']),
            publishedAt: row['published_at'] == null
                ? null
                : _time(row['published_at']),
            episodes: _need<int>(row['episodes'] ?? 0),
            hiddenEpisodes: _need<int>(row['hidden_episodes'] ?? 0),
            waiting: _need<int>(row['waiting'] ?? 0),
            viewers: _need<int>(row['viewers'] ?? 0),
            categories: [
              for (final name in _need<List<Object?>>(
                row['categories'] ?? const [],
              ))
                _need<String>(name),
            ],
            year: _maybe<int>(row['year']),
          ),
      ],
    );
  }

  /// Changes what is given of an edition's own details. An empty
  /// [overview], [trailer] or [backdropPath] clears it, so the source's
  /// shows again. [ageRating] is the source's, shared by every VJ's edition
  /// of the title; an empty one clears it.
  Future<AdminEdition> updateDetails(
    String id, {
    String? title,
    int? year,
    bool clearYear = false,
    String? language,
    String? overview,
    String? trailer,
    String? backdropPath,
    String? ageRating,
    bool separateDetails = false,
  }) async => _edition(
    await _send('PATCH', '/editions/${_id(id)}', {
      'display_title': ?title,
      if (year != null || clearYear) 'submitted_year': year,
      'language': ?language,
      'overview': ?overview,
      'trailer': ?trailer,
      'backdrop_path': ?backdropPath,
      'age_rating': ?ageRating,
      if (separateDetails) 'separate_details': true,
    }),
  );

  /// Takes a published or hidden title back to a draft.
  Future<AdminEdition> withdraw(String id) async =>
      _edition(await _send('POST', '/editions/${_id(id)}/withdraw'));

  /// Hides, shows, withdraws or credits many titles, each on its own.
  Future<BulkOutcome> bulkChange(
    List<String> ids,
    String action, {
    String? vjId,
  }) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/library/bulk', {
        'ids': ids,
        'action': action,
        'vj_id': ?vjId,
      }),
    );
    return BulkOutcome(
      changed: _need<int>(json['changed']),
      skipped: {
        for (final row in _rows(json['results']))
          if (row['ok'] != true)
            _need<String>(row['id']): _maybe<String>(row['reason']) ?? '',
      },
    );
  }

  /// Renames or renumbers an episode. Another episode's number swaps them.
  Future<void> changeEpisode(
    String itemId, {
    int? season,
    int? episode,
    String? title,
  }) async {
    await _send('PATCH', '/items/${_id(itemId)}', {
      'season': ?season,
      'episode': ?episode,
      'episode_title': ?title,
    });
  }

  Future<void> hideEpisode(String itemId) async {
    await _send('POST', '/items/${_id(itemId)}/hide');
  }

  Future<void> showEpisode(String itemId) async {
    await _send('POST', '/items/${_id(itemId)}/show');
  }

  /// Back to waiting for approval, in Drafts.
  Future<void> withdrawEpisode(String itemId) async {
    await _send('POST', '/items/${_id(itemId)}/withdraw');
  }

  /// Deletes one episode of a series for good, with its videos.
  Future<void> deleteEpisode(String itemId) async {
    await _send('DELETE', '/items/${_id(itemId)}');
  }

  // --- Storage & media ------------------------------------------------------

  Future<MediaStorage> mediaStorage() async => _mediaStorage(
    _need<Map<String, Object?>>(await _send('GET', '/media/storage')),
  );

  /// Originals, newest change first. Without [states], the unfinished ones.
  Future<MediaJobPage> mediaJobs({
    List<String> states = const [],
    int offset = 0,
    int limit = 50,
  }) async {
    final query = Uri(
      queryParameters: {
        if (states.isNotEmpty) 'state': states,
        'offset': '$offset',
        'limit': '$limit',
      },
    ).query;
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/media/jobs?$query'),
    );
    return MediaJobPage([
      for (final row in _rows(json['jobs'])) _mediaJob(row),
    ], _need<int>(json['total']));
  }

  /// Pauses or resumes new uploads. A pause needs a [reason] admins see.
  Future<UploadAdmission> setUploadsPaused(
    bool paused, {
    String? reason,
  }) async => _admission(
    _need<Map<String, Object?>>(
      await _send('POST', '/media/admission', {
        'paused': paused,
        'reason': ?reason,
      }),
    ),
  );

  Future<void> retryOriginal(String id) async {
    await _send('POST', '/media/originals/${_id(id)}/retry');
  }

  Future<void> discardOriginal(String id) async {
    await _send('POST', '/media/originals/${_id(id)}/discard');
  }

  /// Asks the server to clean these eligible categories. Done by the media
  /// worker, and only if cleanup is enabled there.
  Future<CleanupRequestInfo> requestCleanup(List<String> categories) async =>
      _cleanupRequest(
        _need<Map<String, Object?>>(
          await _send('POST', '/media/cleanup', {'categories': categories}),
        ),
      );

  UploadAdmission _admission(Map<String, Object?> json) => UploadAdmission(
    paused: json['paused'] == true,
    reason: _maybe<String>(json['reason']),
    changedAt: json['changed_at'] == null ? null : _time(json['changed_at']),
    changedBy: _maybe<String>(json['changed_by']),
  );

  CleanupRequestInfo _cleanupRequest(Map<String, Object?> json) =>
      CleanupRequestInfo(
        id: _need<int>(json['id']),
        requestedAt: _time(json['requested_at']),
        categories: [
          for (final c in _need<List<Object?>>(json['categories']))
            _need<String>(c),
        ],
        status: _need<String>(json['status']),
        detail: _maybe<String>(json['detail']),
        bytesFreed: _maybe<int>(json['bytes_freed']),
        finishedAt: json['finished_at'] == null
            ? null
            : _time(json['finished_at']),
      );

  MediaStorage _mediaStorage(Map<String, Object?> json) {
    final cap = _maybe<Map<String, Object?>>(json['capacity']);
    return MediaStorage(
      capacity: cap == null
          ? null
          : MediaCapacity(
              freeBytes: _need<int>(cap['free_bytes']),
              totalBytes: _need<int>(cap['total_bytes']),
              usedPct: _need<num>(cap['used_pct']).toDouble(),
              ageSeconds: _need<int>(cap['age_seconds']),
              activeUploads: _need<int>(cap['active_uploads']),
              activeOwedBytes: _need<int>(cap['active_owed_bytes']),
              staleUploads: _need<int>(cap['stale_uploads']),
              staleOwedBytes: _need<int>(cap['stale_owed_bytes']),
            ),
      workerOk: json['worker_ok'] == true,
      trend: [
        for (final row in _rows(json['trend']))
          MediaTrendPoint(
            _time(row['at']),
            _need<num>(row['used_pct']).toDouble(),
          ),
      ],
      admission: _admission(_need<Map<String, Object?>>(json['admission'])),
      queue: [
        for (final row in _rows(json['queue']))
          MediaStateCount(
            _need<String>(row['state']),
            _need<int>(row['count']),
            _need<int>(row['bytes']),
          ),
      ],
      failures: [
        for (final row in _rows(json['failures']))
          MediaFailureCount(
            _need<String>(row['state']),
            _need<String>(row['code']),
            _need<int>(row['count']),
          ),
      ],
      oldestWaitingSeconds: _maybe<int>(json['oldest_waiting_seconds']),
      deferred: _maybe<int>(json['deferred']) ?? 0,
      readyLast24h: _maybe<int>(json['ready_last_24h']) ?? 0,
      alerts: [
        for (final row in _rows(json['alerts']))
          MediaAlertInfo(
            key: _need<String>(row['key']),
            severity: _need<String>(row['severity']),
            summary: _need<String>(row['summary']),
            since: _time(row['since']),
          ),
      ],
      preview: [
        for (final row in _rows(json['preview']))
          CleanupPreviewRow(
            category: _need<String>(row['category']),
            verdict: _need<String>(row['verdict']),
            entries: _need<int>(row['entries']),
            bytes: _need<int>(row['bytes']),
            requestable: row['requestable'] == true,
          ),
      ],
      previewAt: json['preview_at'] == null ? null : _time(json['preview_at']),
      requests: [
        for (final row in _rows(json['requests'])) _cleanupRequest(row),
      ],
      actions: [
        for (final row in _rows(json['actions']))
          CleanupActionInfo(
            at: _time(row['at']),
            status: _need<String>(row['status']),
            action: _need<String>(row['action']),
            category: _need<String>(row['category']),
            name: _need<String>(row['name']),
            bytes: _need<int>(row['bytes']),
          ),
      ],
    );
  }

  MediaJob _mediaJob(Map<String, Object?> row) => MediaJob(
    id: _need<String>(row['id']),
    editionId: _need<String>(row['edition_id']),
    title: _need<String>(row['title']),
    kind: _need<String>(row['kind']),
    season: _maybe<int>(row['season']),
    episode: _maybe<int>(row['episode']),
    posterUrl: safeImageUrl(row['poster_url'], gateway: mediaBaseUrl),
    state: _need<String>(row['state']),
    sizeBytes: _need<int>(row['size_bytes']),
    durationSeconds: _maybe<num>(row['duration_seconds'])?.toDouble(),
    width: _maybe<int>(row['width']),
    height: _maybe<int>(row['height']),
    progress: _maybe<int>(row['progress']),
    etaSeconds: _maybe<int>(row['eta_seconds']),
    queuePosition: _maybe<int>(row['queue_position']),
    attempts: _maybe<int>(row['attempts']) ?? 0,
    failureCode: _maybe<String>(row['failure_code']),
    reason: _maybe<String>(row['reason']),
    nextAttemptAt: row['next_attempt_at'] == null
        ? null
        : _time(row['next_attempt_at']),
    createdAt: _time(row['created_at']),
    updatedAt: _time(row['updated_at']),
    canRetry: row['can_retry'] == true,
    canDiscard: row['can_discard'] == true,
  );

  Future<AdminSettings> settings() async =>
      _settings(await _send('GET', '/settings'));

  /// Saves [changes]; a null value returns that setting to its default.
  /// A refusal names each wrong one in [AdminException.fieldErrors].
  Future<AdminSettings> saveSettings(Map<String, Object?> changes) async =>
      _settings(await _send('PATCH', '/settings', changes));

  AdminSettings _settings(Object? value) {
    final json = _need<Map<String, Object?>>(value);
    final server = _need<Map<String, Object?>>(json['server']);
    return AdminSettings(
      values: _need<Map<String, Object?>>(json['values']),
      defaults: _need<Map<String, Object?>>(json['defaults']),
      server: ServerInfo(
        environment: _need<String>(server['environment']),
        apiVersion: _need<String>(server['api_version']),
        schemaVersion: _maybe<String>(server['schema_version']),
        pesapalConfigured: server['pesapal_configured'] == true,
        pesapalEnvironment: _maybe<String>(server['pesapal_environment']) ?? '',
        tmdbConfigured: server['tmdb_configured'] == true,
        playbackConfigured: server['playback_configured'] == true,
        serverTimeoutMinutes:
            _maybe<int>(server['payment_timeout_minutes_server']) ?? 60,
        videoLimitGb: _maybe<int>(server['video_limit_gb']) ?? 50,
        imageLimitMb: _maybe<int>(server['image_limit_mb']) ?? 2,
        qualities: [
          for (final q in _need<List<Object?>>(server['qualities'] ?? const []))
            _need<String>(q),
        ],
      ),
    );
  }

  Future<AdminEdition> edition(String id) async =>
      _edition(await _send('GET', '/editions/${_id(id)}'));

  Future<AdminEdition> rename(String id, String title) async => _edition(
    await _send('PATCH', '/editions/${_id(id)}', {'display_title': title}),
  );

  Future<LookupResult> searchTmdb(String id, {String? title, int? year}) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/editions/${_id(id)}/tmdb/search', {
        'title': ?title,
        'year': ?year,
      }),
    );
    return LookupResult(
      outcome: _need<String>(json['outcome']),
      edition: _edition(json['edition']),
    );
  }

  /// Published titles to reuse the details of, by title: at most 20.
  Future<List<PublishedTitle>> publishedTitles(
    String query, {
    EditionKind? kind,
    String? exclude,
  }) async {
    final params = Uri(
      queryParameters: {
        'q': query,
        if (kind != null)
          'kind': kind == EditionKind.series ? 'series' : 'movie',
        'exclude': ?exclude,
      },
    ).query;
    final result = await _send('GET', '/published-titles?$params');
    return [
      for (final row in _rows(result))
        PublishedTitle(
          id: _need<String>(row['id']),
          kind: row['kind'] == 'series'
              ? EditionKind.series
              : EditionKind.movie,
          title: _need<String>(row['title']),
          publishedAt: _time(row['published_at']),
          posterUrl: safeImageUrl(row['poster_url'], gateway: mediaBaseUrl),
          vjName: _maybe<String>(row['vj_name']),
          firstSeason: switch (row['first_episode']) {
            [final int season, int _] => season,
            _ => null,
          },
          firstEpisode: switch (row['first_episode']) {
            [int _, final int episode] => episode,
            _ => null,
          },
          hasOverview: _need<bool>(row['has_overview'] ?? false),
          hasTrailer: _need<bool>(row['has_trailer'] ?? false),
          hasBackdrop: _need<bool>(row['has_backdrop'] ?? false),
          categories: [
            for (final name in _need<List<Object?>>(
              row['categories'] ?? const [],
            ))
              _need<String>(name),
          ],
        ),
    ];
  }

  /// Shares a published title's details, poster and backdrop, and the
  /// extras [choice] ticks.
  Future<AdminEdition> reuseTitleDetails(String id, ReuseChoice choice) async =>
      _edition(
        await _send('PUT', '/editions/${_id(id)}/source', {
          'reuse': choice.toJson(),
        }),
      );

  Future<AdminEdition> chooseTmdb(String id, int tmdbId) async => _edition(
    await _send('PUT', '/editions/${_id(id)}/source', {'tmdb_id': tmdbId}),
  );

  Future<AdminEdition> typeDetails(String id, ManualDetails details) async =>
      _edition(
        await _send('PUT', '/editions/${_id(id)}/source', {
          'manual': details.toJson(),
        }),
      );

  Future<PosterOptions> posters(String id) async {
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/editions/${_id(id)}/posters'),
    );
    return PosterOptions(
      chosen: _maybe<String>(json['chosen']),
      options: [
        for (final row in _rows(json['options']))
          if (safeImageUrl(row['url'], gateway: mediaBaseUrl) case final url?)
            PosterOption(path: _need<String>(row['path']), url: url),
      ],
    );
  }

  Future<AdminEdition> choosePoster(String id, String path) async => _edition(
    await _send('PUT', '/editions/${_id(id)}/poster', {'path': path}),
  );

  Future<Credit> credit(String id) async {
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/editions/${_id(id)}/credit'),
    );
    return Credit(
      vjId: _maybe<String>(json['vj_id']),
      vjName: _maybe<String>(json['vj_name']),
      suggestions: [
        for (final row in _rows(json['suggestions']))
          CreditSuggestion(
            vjId: _maybe<String>(row['vj_id']),
            name: _need<String>(row['name']),
            foundIn: _need<String>(row['found_in']),
          ),
      ],
    );
  }

  /// Credits a known VJ by [vjId], or adds one named [newVj] and credits
  /// them.
  Future<AdminEdition> setCredit(
    String id, {
    String? vjId,
    String? newVj,
  }) async => _edition(
    await _send('PUT', '/editions/${_id(id)}/credit', {
      'vj_id': ?vjId,
      'new_vj': ?newVj,
    }),
  );

  /// Every category, the most used first.
  Future<List<AdminCategory>> categories() async => [
    for (final row in _rows(await _send('GET', '/categories')))
      AdminCategory(
        id: _need<String>(row['id']),
        name: _need<String>(row['name']),
        slug: _need<String>(row['slug']),
        editions: _need<int>(row['editions'] ?? 0),
      ),
  ];

  /// Replaces the edition's categories. New names become categories.
  Future<AdminEdition> setCategories(String id, List<String> names) async =>
      _edition(
        await _send('PUT', '/editions/${_id(id)}/categories', {'names': names}),
      );

  /// Publishes, or throws [AdminFailure.conflict] with what is missing.
  Future<AdminEdition> publish(String id) async =>
      _edition(await _send('POST', '/editions/${_id(id)}/publish'));

  Future<AdminEdition> hide(String id) async =>
      _edition(await _send('POST', '/editions/${_id(id)}/hide'));

  Future<void> approve(String itemId) async {
    await _send('POST', '/items/${_id(itemId)}/approve');
  }

  Future<KeyMade> newKey(String itemId, {required String label}) async => _key(
    _need<Map<String, Object?>>(
      await _send('POST', '/items/${_id(itemId)}/keys', {'label': label}),
    ),
  );

  Future<String> resumeUpload(String originalId) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/uploads/${_id(originalId)}/resume'),
    );
    return _need<String>(json['resume']);
  }

  Future<void> revokeKey(String keyId) async {
    await _send('POST', '/keys/${_id(keyId)}/revoke');
  }

  /// Every series edition, in any state, for the upload screen.
  Future<List<AdminSeries>> series() async => [
    for (final row in _rows(await _send('GET', '/series')))
      AdminSeries(
        id: _need<String>(row['id']),
        title: _need<String>(row['display_title']),
        language: _need<String>(row['language']),
        status: _need<String>(row['status']),
        vjId: _maybe<String>(row['vj_id']),
        vjName: _maybe<String>(row['vj_name']),
        episodes: [
          for (final pair in _need<List<Object?>>(row['episodes'] ?? const []))
            switch (_need<List<Object?>>(pair)) {
              [final season, final episode] => (
                _maybe<int>(season),
                _maybe<int>(episode),
              ),
              _ => _bad(),
            },
        ],
      ),
  ];

  Future<List<AdminVj>> vjs() async => [
    for (final row in _rows(await _send('GET', '/vjs'))) _vj(row),
  ];

  Future<AdminVj> addVj({
    required String name,
    List<String> matchNames = const [],
    String? bio,
  }) async => _vj(
    await _send('POST', '/vjs', {
      'name': name,
      'match_names': matchNames,
      'bio': ?bio,
    }),
  );

  /// Changes what is given. [photoPath] is an uploaded image's path, or ""
  /// to remove the photo.
  Future<AdminVj> changeVj(
    String id, {
    String? name,
    List<String>? matchNames,
    String? bio,
    String? photoPath,
    bool? active,
    bool? featured,
    int? sortOrder,
    bool clearSortOrder = false,
    Map<String, String>? links,
  }) async => _vj(
    await _send('PATCH', '/vjs/${_id(id)}', {
      'name': ?name,
      'match_names': ?matchNames,
      'bio': ?bio,
      'photo_path': ?photoPath,
      'active': ?active,
      'featured': ?featured,
      if (sortOrder != null || clearSortOrder) 'sort_order': sortOrder,
      'links': ?links,
    }),
  );

  Future<AdminVj> vj(String id) async =>
      _vj(await _send('GET', '/vjs/${_id(id)}'));

  /// Moves every title of [id] to [intoId], and deletes [id]. How many
  /// titles moved, and the VJ they went to.
  Future<(int, AdminVj)> mergeVj(String id, String intoId) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/vjs/${_id(id)}/merge', {'into_id': intoId}),
    );
    return (_need<int>(json['moved']), _vj(json['into']));
  }

  /// Deletes a VJ with no titles.
  Future<void> deleteVj(String id) async {
    await _send('DELETE', '/vjs/${_id(id)}');
  }

  Future<List<AdminLanguage>> languages() async => [
    for (final row in _rows(await _send('GET', '/languages')))
      AdminLanguage(
        code: _need<String>(row['code']),
        name: _need<String>(row['name']),
      ),
  ];

  Future<void> addLanguage(String code, String name) async {
    await _send('POST', '/languages', {'code': code, 'name': name});
  }

  Future<List<AdminPassPlan>> passPlans() async => [
    for (final row in _rows(await _send('GET', '/pass-plans')))
      AdminPassPlan(
        id: _need<String>(row['id']),
        days: _need<int>(row['days']),
        priceUgx: _maybe<int>(row['price_ugx']),
        displayName: _maybe<String>(row['display_name']),
        maxDevices: _maybe<int>(row['max_devices']) ?? 1,
        maxStreams: _maybe<int>(row['max_streams']) ?? 1,
        featured: row['featured'] == true,
        forSale: row['for_sale'] == true,
        legacy: row['legacy'] == true,
      ),
  ];

  /// Whole shillings, or null to stop selling the pass.
  Future<void> setPassPrice(String planId, int? priceUgx) async {
    await _send('PATCH', '/pass-plans/${_id(planId)}', {'price_ugx': priceUgx});
  }

  /// A plan's price, whether it's on sale, and whether it's featured. What
  /// was already bought never changes.
  Future<void> updatePlan(
    String planId, {
    required int? priceUgx,
    required bool forSale,
    required bool featured,
  }) async {
    await _send('PATCH', '/pass-plans/${_id(planId)}', {
      'price_ugx': priceUgx,
      'for_sale': forSale,
      'featured': featured,
    });
  }

  Future<BillingMetrics> billingMetrics() async {
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/billing/metrics'),
    );
    return BillingMetrics(
      activeSubscribers: _need<int>(json['active_subscribers']),
      byPlan: [
        for (final row in _rows(json['by_plan']))
          (_need<String>(row['plan_name']), _need<int>(row['subscribers'])),
      ],
      revenueUgx: _need<int>(json['revenue_30_days_ugx']),
      failed: _need<int>(json['failed_30_days']),
      reversed: _need<int>(json['reversed_30_days']),
      pending: _need<int>(json['pending_now']),
      devices: _need<int>(json['active_devices']),
      playing: _need<int>(json['live_sessions']),
      refunded: _maybe<int>(json['refunded_30_days']) ?? 0,
      revenueTodayUgx: _maybe<int>(json['revenue_today_ugx']) ?? 0,
      revenue7DaysUgx: _maybe<int>(json['revenue_7_days_ugx']) ?? 0,
      successRate: (json['success_rate_30_days'] as num?)?.toDouble(),
      endingSoon: _maybe<int>(json['ending_soon']) ?? 0,
      granted: _maybe<int>(json['granted_30_days']) ?? 0,
      daily: [
        for (final row in _rows(json['daily'] ?? const <Object?>[]))
          DayRevenue(
            day: DateTime.tryParse(_need<String>(row['day'])) ?? _bad(),
            revenueUgx: _need<int>(row['revenue_ugx']),
            completed: _need<int>(row['completed']),
          ),
      ],
      timeoutMinutes: _maybe<int>(json['payment_timeout_minutes']) ?? 60,
    );
  }

  /// The query for transactions, as both the list and the export ask.
  String _transactionQuery({
    String? state,
    String? planId,
    DateTime? since,
    DateTime? until,
    String? search,
    int offset = 0,
    int? limit,
  }) {
    String day(DateTime d) =>
        '${d.year.toString().padLeft(4, '0')}-'
        '${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    return Uri(
      queryParameters: {
        'state': ?state,
        'plan': ?planId,
        if (since != null) 'since': day(since),
        if (until != null) 'until': day(until),
        if (search != null && search.trim().isNotEmpty) 'q': search.trim(),
        if (offset > 0) 'offset': '$offset',
        if (limit != null) 'limit': '$limit',
      },
    ).query;
  }

  /// Payments, newest first, filtered and searched. Stale ones are settled
  /// by the server first.
  Future<TransactionPage> transactions({
    String? state,
    String? planId,
    DateTime? since,
    DateTime? until,
    String? search,
    int offset = 0,
  }) async {
    final query = _transactionQuery(
      state: state,
      planId: planId,
      since: since,
      until: until,
      search: search,
      offset: offset,
    );
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/billing/transactions?$query'),
    );
    return TransactionPage(
      payments: [for (final row in _rows(json['payments'])) _payment(row)],
      total: _need<int>(json['total']),
    );
  }

  /// The same payments as a CSV spreadsheet's text.
  Future<String> transactionsCsv({
    String? state,
    String? planId,
    DateTime? since,
    DateTime? until,
    String? search,
  }) => _sendText(
    '/billing/transactions.csv?${_transactionQuery(state: state, planId: planId, since: since, until: until, search: search)}',
  );

  Future<PaymentDetail> paymentDetail(String id) async =>
      _paymentDetail(await _send('GET', '/billing/payments/${_id(id)}'));

  /// Asks Pesapal about one payment now. A payment given up on that was
  /// paid after all is completed.
  Future<PaymentDetail> recheckPayment(String id) async => _paymentDetail(
    await _send('POST', '/billing/payments/${_id(id)}/recheck'),
  );

  PaymentDetail _paymentDetail(Object? value) {
    final json = _need<Map<String, Object?>>(value);
    final pass = json['pass'];
    return PaymentDetail(
      payment: _payment(_need<Map<String, Object?>>(json['payment'])),
      timeline: [
        for (final row in _rows(json['timeline']))
          PaymentStep(
            step: _need<String>(row['step']),
            at: row['at'] == null ? null : _time(row['at']),
          ),
      ],
      pass: pass == null ? null : _pass(_need<Map<String, Object?>>(pass)),
      refundedAt: json['refunded_at'] == null
          ? null
          : _time(json['refunded_at']),
    );
  }

  AdminPass _pass(Map<String, Object?> row) => AdminPass(
    id: _need<String>(row['id']),
    planName: _need<String>(row['plan_name']),
    startsAt: _time(row['starts_at']),
    endsAt: _time(row['ends_at']),
    paymentId: _maybe<String>(row['payment_id']),
    grantId: _maybe<String>(row['grant_id']),
    revokedAt: row['revoked_at'] == null ? null : _time(row['revoked_at']),
    canDownload: _maybe<bool>(row['can_download']) ?? true,
    voucherId: _maybe<String>(row['voucher_id']),
  );

  AdminVoucher _voucher(Map<String, Object?> row) => AdminVoucher(
    id: _need<String>(row['id']),
    userId: _need<String>(row['user_id']),
    contact: _maybe<String>(row['contact']),
    planName: _need<String>(row['plan_name']),
    days: _need<int>(row['days']),
    maxDevices: _need<int>(row['max_devices']),
    maxStreams: _need<int>(row['max_streams']),
    note: _maybe<String>(row['note']),
    redeemBy: _time(row['redeem_by']),
    createdAt: _time(row['created_at']),
    state: switch (_need<String>(row['state'])) {
      'available' => VoucherState.available,
      'redeemed' => VoucherState.redeemed,
      'expired' => VoucherState.expired,
      _ => VoucherState.revoked,
    },
    emailState: _need<String>(row['email_state']),
    emailAttempts: _need<int>(row['email_attempts']),
    emailSentAt: row['email_sent_at'] == null
        ? null
        : _time(row['email_sent_at']),
    redeemedAt: row['redeemed_at'] == null ? null : _time(row['redeemed_at']),
  );

  /// Frees one download's place, for a support case: that device can
  /// download that title again on that plan.
  Future<void> resetDownload(String userId, String downloadId) async {
    await _send(
      'POST',
      '/billing/users/${_id(userId)}/downloads/${_id(downloadId)}/reset',
    );
  }

  /// A gift voucher for each account, each emailed its own code.
  Future<List<AdminVoucher>> createVouchers(
    List<String> userIds, {
    required String planId,
    required int days,
    required int redeemWithinDays,
    String? note,
  }) async => [
    for (final row in _rows(
      await _send('POST', '/billing/vouchers', {
        'user_ids': userIds,
        'plan_id': planId,
        'days': days,
        'redeem_within_days': redeemWithinDays,
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
      }),
    ))
      _voucher(row),
  ];

  /// Vouchers, newest first: all, one account's, or in one [state].
  Future<List<AdminVoucher>> vouchers({
    String? userId,
    VoucherState? state,
  }) async {
    final query = Uri(
      queryParameters: {
        'user_id': ?userId,
        if (state != null) 'state': state.name,
      },
    ).query;
    return [
      for (final row in _rows(
        await _send(
          'GET',
          '/billing/vouchers${query.isEmpty ? '' : '?$query'}',
        ),
      ))
        _voucher(row),
    ];
  }

  /// Emails a voucher again with a new code: the last one stops working.
  Future<AdminVoucher> resendVoucher(String voucherId) async => _voucher(
    _need<Map<String, Object?>>(
      await _send('POST', '/billing/vouchers/${_id(voucherId)}/resend'),
    ),
  );

  Future<AdminVoucher> revokeVoucher(String voucherId) async => _voucher(
    _need<Map<String, Object?>>(
      await _send('POST', '/billing/vouchers/${_id(voucherId)}/revoke'),
    ),
  );

  /// Gives an account free days on a plan, with a reason. They start when
  /// the account's passes end, or now.
  Future<AdminPass> grantDays(
    String userId, {
    required String planId,
    required int days,
    required String reason,
  }) async => _pass(
    _need<Map<String, Object?>>(
      await _send('POST', '/billing/users/${_id(userId)}/grants', {
        'plan_id': planId,
        'days': days,
        'reason': reason,
      }),
    ),
  );

  /// One account's passes, payments, grants and devices.
  Future<AccountBilling> account(String userId) async {
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/billing/users/${_id(userId)}'),
    );
    final info = json['account'];
    return AccountBilling(
      userId: userId,
      info: info == null
          ? null
          : _accountInfo(_need<Map<String, Object?>>(info)),
      passes: [for (final row in _rows(json['passes'])) _pass(row)],
      payments: [for (final row in _rows(json['payments'])) _payment(row)],
      grants: [
        for (final row in _rows(json['grants'] ?? const <Object?>[]))
          AdminGrant(
            id: _need<String>(row['id']),
            planName: _need<String>(row['plan_name']),
            days: _need<int>(row['days']),
            reason: _need<String>(row['reason']),
            createdAt: _time(row['created_at']),
            grantedByEmail: _maybe<String>(row['granted_by_email']),
          ),
      ],
      downloads: [
        for (final row in _rows(json['downloads'] ?? const <Object?>[]))
          AdminDownload(
            id: _need<String>(row['id']),
            title: _need<String>(row['title']),
            deviceLabel: _need<String>(row['device_label']),
            state: _need<String>(row['state']),
            createdAt: _time(row['created_at']),
            completedAt: row['completed_at'] == null
                ? null
                : _time(row['completed_at']),
          ),
      ],
      devices: [
        for (final row in _rows(json['devices']))
          AdminDevice(
            id: _need<String>(row['id']),
            label: _need<String>(row['label']),
            platform: _need<String>(row['platform']),
            lastActiveAt: _time(row['last_active_at']),
            revokedAt: row['revoked_at'] == null
                ? null
                : _time(row['revoked_at']),
          ),
      ],
    );
  }

  /// Payments, newest first, or only those in [state].
  Future<List<AdminPayment>> billingPayments({String? state}) async => [
    for (final row in _rows(
      await _send(
        'GET',
        state == null ? '/billing/payments' : '/billing/payments?state=$state',
      ),
    ))
      _payment(row),
  ];

  /// Marks a completed payment refunded in full, after it was refunded on
  /// Pesapal, which never tells VeloraUG. Its pass ends at once. Final.
  Future<AdminPayment> refundPayment(String id) async => _payment(
    _need<Map<String, Object?>>(
      await _send('POST', '/billing/payments/${_id(id)}/refund'),
    ),
  );

  AdminPayment _payment(Map<String, Object?> row) => AdminPayment(
    id: _need<String>(row['id']),
    userId: _need<String>(row['user_id']),
    planName: _need<String>(row['plan_name']),
    amountUgx: _need<int>(row['amount_ugx']),
    state: _need<String>(row['state']),
    createdAt: _time(row['created_at']),
    method: _maybe<String>(row['payment_method']),
    reference: _maybe<String>(row['provider_reference']),
    reason: _maybe<String>(row['reason']),
    contact: _maybe<String>(row['contact']),
    planId: _maybe<String>(row['plan_id']),
    completedAt: row['completed_at'] == null
        ? null
        : _time(row['completed_at']),
    trackingId: _maybe<String>(row['tracking_id']),
  );

  static AccountInfo _accountInfo(Map<String, Object?> row) => AccountInfo(
    contact: _maybe<String>(row['contact']),
    name: _maybe<String>(row['name']),
    joinedAt: _time(row['joined_at']),
    emailVerified: _maybe<bool>(row['email_verified']) ?? true,
    banned: _maybe<bool>(row['banned']) ?? false,
  );

  /// Every account, with a plan or without, newest first: searched by part
  /// of an email or name, or an account ID. [offset] pages through them.
  Future<AccountSearchPage> findAccounts({
    String search = '',
    int offset = 0,
  }) async {
    final query = Uri(
      queryParameters: {
        if (search.trim().isNotEmpty) 'q': search.trim(),
        if (offset > 0) 'offset': '$offset',
      },
    ).query;
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/billing/users${query.isEmpty ? '' : '?$query'}'),
    );
    return AccountSearchPage(
      hasMore: _need<bool>(json['has_more']),
      accounts: [
        for (final row in _rows(json['accounts']))
          AdminAccount(
            userId: _need<String>(row['user_id']),
            info: _accountInfo(row),
            access: switch (_need<String>(row['access'])) {
              'paid' => AccountAccess.paid,
              'free_days' => AccountAccess.freeDays,
              'gift' => AccountAccess.gift,
              _ => AccountAccess.none,
            },
            planName: _maybe<String>(row['plan_name']),
            endsAt: row['ends_at'] == null ? null : _time(row['ends_at']),
            activeDevices: _need<int>(row['active_devices']),
          ),
      ],
    );
  }

  /// Accounts with a pass now, ending soonest first: searched by account,
  /// email or phone, or only those ending within [endingWithinDays].
  Future<List<AdminSubscriber>> subscribers({
    String? search,
    int? endingWithinDays,
  }) async => [
    for (final row in _rows(
      await _send(
        'GET',
        '/billing/subscribers?${Uri(queryParameters: {if (search != null && search.trim().isNotEmpty) 'q': search.trim(), if (endingWithinDays != null) 'ending_within_days': '$endingWithinDays'}).query}',
      ),
    ))
      AdminSubscriber(
        userId: _need<String>(row['user_id']),
        planName: _need<String>(row['plan_name']),
        endsAt: _time(row['ends_at']),
        maxDevices: _need<int>(row['max_devices']),
        activeDevices: _need<int>(row['active_devices']),
        contact: _maybe<String>(row['contact']),
      ),
  ];

  /// One account's devices, removed ones included.
  Future<List<AdminDevice>> devicesOf(String userId) async {
    final json = _need<Map<String, Object?>>(
      await _send('GET', '/billing/users/${_id(userId)}'),
    );
    return [
      for (final row in _rows(json['devices']))
        AdminDevice(
          id: _need<String>(row['id']),
          label: _need<String>(row['label']),
          platform: _need<String>(row['platform']),
          lastActiveAt: _time(row['last_active_at']),
          revokedAt: row['revoked_at'] == null
              ? null
              : _time(row['revoked_at']),
        ),
    ];
  }

  /// Ends one of an account's passes now: bought, free days or a gift.
  /// What it plays stops, its downloads' places are freed, and the passes
  /// queued behind it move up. A payment stays completed.
  Future<void> revokePass(String userId, String passId) async {
    await _send(
      'POST',
      '/billing/users/${_id(userId)}/passes/${_id(passId)}/revoke',
    );
  }

  Future<void> removeDeviceOf(String userId, String deviceId) async {
    await _send(
      'DELETE',
      '/billing/users/${_id(userId)}/devices/${_id(deviceId)}',
    );
  }

  Future<List<PlanChangeEntry>> planChanges() async => [
    for (final row in _rows(await _send('GET', '/billing/plan-changes')))
      PlanChangeEntry(
        planId: _need<String>(row['plan_id']),
        changedAt: _time(row['changed_at']),
        oldPriceUgx: _maybe<int>(row['old_price_ugx']),
        newPriceUgx: _maybe<int>(row['new_price_ugx']),
      ),
  ];

  Future<List<AdminEntry>> admins() async => [
    for (final row in _rows(await _send('GET', '/admins')))
      AdminEntry(
        userId: _need<String>(row['user_id']),
        email: _maybe<String>(row['email']),
        addedByEmail: _maybe<String>(row['added_by_email']),
        addedAt: _time(row['added_at']),
      ),
  ];

  /// Adds an admin by email. They must have signed in to VeloraUG once,
  /// and confirmed that email.
  Future<void> addAdmin(String email) async {
    await _send('POST', '/admins', {'email': email});
  }

  /// The last admin can't be removed: that is a [AdminFailure.conflict].
  Future<void> removeAdmin(String userId) async {
    await _send('DELETE', '/admins/${_id(userId)}');
  }

  /// Uploads a poster for an edition, or a VJ's photo, through the media
  /// gateway, and returns its path to choose.
  Future<String> uploadImage({
    required bool poster,
    required String ownerId,
    required Uint8List bytes,
    required String contentType,
  }) async {
    final json = _need<Map<String, Object?>>(
      await _send('POST', '/images', {
        'folder': poster ? 'posters' : 'vjs',
        'owner_id': ownerId,
        'content_type': contentType,
      }),
    );
    final path = _need<String>(json['path']);
    final upload = Uri.tryParse(_need<String>(json['upload_url'])) ?? _bad();
    if (upload.scheme != mediaBaseUrl.scheme ||
        upload.host != mediaBaseUrl.host ||
        upload.port != mediaBaseUrl.port ||
        upload.userInfo.isNotEmpty ||
        !upload.path.startsWith('/i/') ||
        upload.hasQuery) {
      _bad();
    }
    final http.Response response;
    try {
      response = await httpClient
          .put(upload, headers: {'Content-Type': contentType}, body: bytes)
          .timeout(timeout);
    } on Exception {
      throw const AdminException(AdminFailure.unreachable);
    }
    switch (response.statusCode) {
      case 200 || 201:
        return path;
      case 413 || 415:
        throw const AdminException(AdminFailure.badImage);
      case 403:
        // The upload's ten minutes ran out.
        throw const AdminException(AdminFailure.conflict);
      default:
        _bad();
    }
  }

  String _id(String id) => Uri.encodeComponent(id);

  /// A GET answered with text, such as a CSV file.
  Future<String> _sendText(String path) async {
    final String? token;
    try {
      token = await accessToken();
    } on OAuthException {
      throw const AdminException(AdminFailure.unreachable);
    }
    if (token == null) throw const AdminException(AdminFailure.signedOut);
    final (route, query) = switch (path.indexOf('?')) {
      -1 => (path, null),
      final at => (path.substring(0, at), path.substring(at + 1)),
    };
    final http.Response response;
    try {
      response = await httpClient
          .get(
            baseUrl.replace(path: '/api/v1/admin$route', query: query),
            headers: {'Authorization': 'Bearer $token'},
          )
          .timeout(timeout);
    } on Exception {
      throw const AdminException(AdminFailure.unreachable);
    }
    if (response.statusCode == 200) return utf8.decode(response.bodyBytes);
    Object? json;
    try {
      json = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      json = null;
    }
    throw _failure(response.statusCode, json);
  }

  Future<Object?> _send(
    String method,
    String path, [
    Map<String, Object?>? body,
  ]) async {
    final String? token;
    try {
      token = await accessToken();
    } on OAuthException {
      throw const AdminException(AdminFailure.unreachable);
    }
    if (token == null) throw const AdminException(AdminFailure.signedOut);
    // A query, such as ?state=failed, stays a query.
    final (route, query) = switch (path.indexOf('?')) {
      -1 => (path, null),
      final at => (path.substring(0, at), path.substring(at + 1)),
    };
    final request = http.Request(
      method,
      baseUrl.replace(path: '/api/v1/admin$route', query: query),
    )..headers['Authorization'] = 'Bearer $token';
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    final http.Response response;
    try {
      response = await http.Response.fromStream(
        await httpClient.send(request).timeout(timeout),
      ).timeout(timeout);
    } on TimeoutException {
      throw const AdminException(AdminFailure.unreachable);
    } on Exception {
      throw const AdminException(AdminFailure.unreachable);
    }
    Object? json;
    try {
      json = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      json = null;
    }
    final status = response.statusCode;
    // 202: accepted, for the worker to do; 204: done, nothing to answer.
    if (status == 200 || status == 201 || status == 202 || status == 204) {
      return json;
    }
    throw _failure(status, json);
  }

  AdminException _failure(int status, Object? json) {
    final detail = json is Map<String, Object?> ? json['detail'] : null;
    String? text;
    var missing = const <String>[];
    var fields = const <String, String>{};
    if (detail is String) {
      text = detail;
    } else if (detail is Map<String, Object?>) {
      text = detail['message'] is String ? detail['message'] as String : null;
      final listed = detail['missing'];
      if (listed is List) missing = [...listed.whereType<String>()];
      final errors = detail['errors'];
      if (errors is Map<String, Object?>) {
        fields = {
          for (final MapEntry(:key, :value) in errors.entries)
            if (value is String) key: value,
        };
      }
    } else if (detail is List && status == 422) {
      text = null;
    }
    final failure = switch (status) {
      400 || 422 => AdminFailure.invalid,
      401 => AdminFailure.refused,
      403 => AdminFailure.notAdmin,
      404 => AdminFailure.notFound,
      409 => AdminFailure.conflict,
      503 => AdminFailure.busy,
      _ => AdminFailure.unexpected,
    };
    return AdminException(
      failure,
      detail: text,
      missing: missing,
      fieldErrors: fields,
    );
  }

  AdminEdition _edition(Object? value) {
    final json = _need<Map<String, Object?>>(value);
    return AdminEdition(
      id: _need<String>(json['id']),
      kind: json['kind'] == 'series' ? EditionKind.series : EditionKind.movie,
      displayTitle: _need<String>(json['display_title']),
      submittedYear: _maybe<int>(json['submitted_year']),
      language: _need<String>(json['language']),
      status: _need<String>(json['status']),
      test: _need<bool>(json['test'] ?? false),
      tmdbLookup: _maybe<String>(json['tmdb_lookup']),
      sourceTmdbId: _maybe<int>(json['source_tmdb_id']),
      sourceTitle: _maybe<String>(json['source_title']),
      sourceYear: _maybe<int>(json['source_year']),
      sourceOverview: _maybe<String>(json['source_overview']),
      detailsFrom: _maybe<String>(json['details_from']),
      posterPath: _maybe<String>(json['poster_path']),
      posterUrl: safeImageUrl(json['poster_url'], gateway: mediaBaseUrl),
      vjId: _maybe<String>(json['vj_id']),
      vjName: _maybe<String>(json['vj_name']),
      items: [for (final row in _rows(json['items'] ?? const [])) _item(row)],
      missing: [
        for (final text in _need<List<Object?>>(json['missing'] ?? const []))
          _need<String>(text),
      ],
      matches: [
        for (final row in _rows(json['matches'] ?? const []))
          TmdbMatch(
            tmdbId: _need<int>(row['tmdb_id']),
            title: _need<String>(row['title']),
            originalTitle: _maybe<String>(row['original_title']),
            year: _maybe<int>(row['year']),
            overview: _maybe<String>(row['overview']),
            posterUrl: safeImageUrl(row['poster_url'], gateway: mediaBaseUrl),
          ),
      ],
      categories: [
        for (final name in _need<List<Object?>>(json['categories'] ?? const []))
          _need<String>(name),
      ],
      incomplete: _need<bool>(json['incomplete'] ?? false),
      overview: _maybe<String>(json['overview']),
      backdropPath: _maybe<String>(json['backdrop_path']),
      backdropUrl: safeImageUrl(json['backdrop_url'], gateway: mediaBaseUrl),
      trailerKey: _maybe<String>(json['trailer_key']),
      sourceBackdropUrl: safeImageUrl(
        json['source_backdrop_url'],
        gateway: mediaBaseUrl,
      ),
      sourceTrailerKey: _maybe<String>(json['source_trailer_key']),
      publishedAt: json['published_at'] == null
          ? null
          : _time(json['published_at']),
      ageRating: parseAgeRating(json['age_rating']),
      sharedWith: _maybe<int>(json['shared_with']) ?? 0,
    );
  }

  AdminItem _item(Map<String, Object?> json) => AdminItem(
    id: _need<String>(json['id']),
    season: _maybe<int>(json['season']),
    episode: _maybe<int>(json['episode']),
    episodeTitle: _maybe<String>(json['episode_title']),
    approved: _need<bool>(json['approved'] ?? false),
    video: _maybe<String>(json['video']),
    videoReason: _maybe<String>(json['video_reason']),
    previewable: _need<bool>(json['previewable'] ?? false),
    filename: _maybe<String>(json['filename']),
    creditHints: _maybe<String>(json['credit_hints']),
    progress: _maybe<int>(json['progress']),
    etaSeconds: _maybe<int>(json['eta_seconds']),
    queuePosition: _maybe<int>(json['queue_position']),
    sizeBytes: _maybe<int>(json['size_bytes']),
    hidden: _need<bool>(json['hidden'] ?? false),
    keys: [
      for (final key in _rows(json['keys'] ?? const []))
        UploadKeyInfo(
          id: _need<String>(key['id']),
          label: _need<String>(key['label']),
          expiresAt: _time(key['expires_at']),
          used: _need<bool>(key['used'] ?? false),
          revoked: _need<bool>(key['revoked'] ?? false),
        ),
    ],
  );

  AdminVj _vj(Object? value) {
    final json = _need<Map<String, Object?>>(value);
    return AdminVj(
      id: _need<String>(json['id']),
      name: _need<String>(json['name']),
      slug: _need<String>(json['slug']),
      matchNames: [
        for (final name in _need<List<Object?>>(
          json['match_names'] ?? const [],
        ))
          _need<String>(name),
      ],
      photoUrl: safeImageUrl(json['photo_url'], gateway: mediaBaseUrl),
      bio: _maybe<String>(json['bio']),
      editions: _need<int>(json['editions'] ?? 0),
      active: _need<bool>(json['active'] ?? true),
      featured: _need<bool>(json['featured'] ?? false),
      sortOrder: _maybe<int>(json['sort_order']),
      links: {
        for (final MapEntry(:key, :value) in _need<Map<String, Object?>>(
          json['links'] ?? const <String, Object?>{},
        ).entries)
          if (value is String) key: value,
      },
      published: _need<int>(json['published'] ?? 0),
      hidden: _need<int>(json['hidden'] ?? 0),
      drafts: _need<int>(json['drafts'] ?? 0),
      viewers: _need<int>(json['viewers'] ?? 0),
    );
  }

  KeyMade _key(Map<String, Object?> json) => KeyMade(
    keyId: _need<String>(json['key_id']),
    uploadKey: _need<String>(json['upload_key']),
    expiresAt: _time(json['expires_at']),
    editionId: _maybe<String>(json['edition_id']),
    itemId: _maybe<String>(json['item_id']),
  );
}

/// Words for a failure. A refused change also shows the API's reason,
/// since only admins see these screens.
String adminFailureMessage(AppLocalizations l, AdminException error) {
  final base = switch (error.failure) {
    AdminFailure.signedOut => l.adminSignedOut,
    AdminFailure.refused => l.signInNotAccepted,
    AdminFailure.notAdmin => l.adminOnly,
    AdminFailure.notFound => l.adminNotFound,
    AdminFailure.conflict => l.adminConflict,
    AdminFailure.invalid => l.adminInvalid,
    AdminFailure.badImage => l.adminBadImage,
    AdminFailure.busy => l.busy,
    AdminFailure.unreachable => l.unreachable,
    AdminFailure.unexpected => l.somethingWentWrong,
  };
  final detail = error.detail;
  return detail == null || detail.isEmpty ? base : '$base $detail';
}

/// Gives the screens below it the admin routes. Null when this build has
/// no API or media address, or no sign-in.
class AdminScope extends InheritedWidget {
  const AdminScope({super.key, required this.api, required super.child});

  final AdminApi? api;

  static AdminApi? of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<AdminScope>()?.api;

  @override
  bool updateShouldNotify(AdminScope oldWidget) => api != oldWidget.api;
}
