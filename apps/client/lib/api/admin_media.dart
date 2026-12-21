/// Admin → Storage & media: what the API's /admin/media routes answer.
/// Sizes in bytes, times in UTC. No paths, buckets or links: the server
/// never sends them.
library;

class MediaCapacity {
  const MediaCapacity({
    required this.freeBytes,
    required this.totalBytes,
    required this.usedPct,
    required this.ageSeconds,
    required this.activeUploads,
    required this.activeOwedBytes,
    required this.staleUploads,
    required this.staleOwedBytes,
  });

  final int freeBytes;
  final int totalBytes;
  final double usedPct;

  /// How old the worker's report is.
  final int ageSeconds;
  final int activeUploads;

  /// What uploads in progress still have to send.
  final int activeOwedBytes;
  final int staleUploads;
  final int staleOwedBytes;
}

class MediaTrendPoint {
  const MediaTrendPoint(this.at, this.usedPct);

  final DateTime at;
  final double usedPct;
}

class UploadAdmission {
  const UploadAdmission({
    required this.paused,
    this.reason,
    this.changedAt,
    this.changedBy,
  });

  final bool paused;
  final String? reason;
  final DateTime? changedAt;
  final String? changedBy;
}

class MediaStateCount {
  const MediaStateCount(this.state, this.count, this.bytes);

  final String state;
  final int count;
  final int bytes;
}

class MediaFailureCount {
  const MediaFailureCount(this.state, this.code, this.count);

  final String state;
  final String code;
  final int count;
}

class MediaAlertInfo {
  const MediaAlertInfo({
    required this.key,
    required this.severity,
    required this.summary,
    required this.since,
  });

  final String key;

  /// `warning` or `critical`.
  final String severity;
  final String summary;
  final DateTime since;

  bool get critical => severity == 'critical';
}

class CleanupPreviewRow {
  const CleanupPreviewRow({
    required this.category,
    required this.verdict,
    required this.entries,
    required this.bytes,
    required this.requestable,
  });

  final String category;

  /// `eligible`, `review` or `excluded`.
  final String verdict;
  final int entries;
  final int bytes;

  /// Admins may ask for it here: an eligible category the database alone
  /// says is safe. Review ones are for the server's runbook.
  final bool requestable;
}

class CleanupRequestInfo {
  const CleanupRequestInfo({
    required this.id,
    required this.requestedAt,
    required this.categories,
    required this.status,
    this.detail,
    this.bytesFreed,
    this.finishedAt,
  });

  final int id;
  final DateTime requestedAt;
  final List<String> categories;

  /// `pending`, `running`, `done`, `refused` or `failed`.
  final String status;
  final String? detail;
  final int? bytesFreed;
  final DateTime? finishedAt;

  bool get open => status == 'pending' || status == 'running';
}

class CleanupActionInfo {
  const CleanupActionInfo({
    required this.at,
    required this.status,
    required this.action,
    required this.category,
    required this.name,
    required this.bytes,
  });

  final DateTime at;
  final String status;
  final String action;
  final String category;
  final String name;
  final int bytes;
}

class MediaStorage {
  const MediaStorage({
    this.capacity,
    required this.workerOk,
    this.trend = const [],
    required this.admission,
    this.queue = const [],
    this.failures = const [],
    this.oldestWaitingSeconds,
    this.deferred = 0,
    this.readyLast24h = 0,
    this.alerts = const [],
    this.preview = const [],
    this.previewAt,
    this.requests = const [],
    this.actions = const [],
  });

  /// Null until the worker has reported.
  final MediaCapacity? capacity;
  final bool workerOk;
  final List<MediaTrendPoint> trend;
  final UploadAdmission admission;
  final List<MediaStateCount> queue;
  final List<MediaFailureCount> failures;
  final int? oldestWaitingSeconds;

  /// Waiting to try again later, such as for disk space.
  final int deferred;
  final int readyLast24h;
  final List<MediaAlertInfo> alerts;
  final List<CleanupPreviewRow> preview;
  final DateTime? previewAt;
  final List<CleanupRequestInfo> requests;
  final List<CleanupActionInfo> actions;

  int count(String state) =>
      queue.where((q) => q.state == state).fold(0, (sum, q) => sum + q.count);
}

class MediaJob {
  const MediaJob({
    required this.id,
    required this.editionId,
    required this.title,
    required this.kind,
    this.season,
    this.episode,
    this.posterUrl,
    required this.state,
    required this.sizeBytes,
    this.durationSeconds,
    this.width,
    this.height,
    this.progress,
    this.etaSeconds,
    this.queuePosition,
    this.attempts = 0,
    this.failureCode,
    this.reason,
    this.nextAttemptAt,
    required this.createdAt,
    required this.updatedAt,
    this.canRetry = false,
    this.canDiscard = false,
  });

  final String id;
  final String editionId;
  final String title;
  final String kind;
  final int? season;
  final int? episode;
  final String? posterUrl;
  final String state;
  final int sizeBytes;
  final double? durationSeconds;
  final int? width;
  final int? height;

  /// From the worker's own reports, while converting or publishing only.
  final int? progress;
  final int? etaSeconds;

  /// Its place among originals waiting to convert, from 1.
  final int? queuePosition;
  final int attempts;
  final String? failureCode;
  final String? reason;
  final DateTime? nextAttemptAt;
  final DateTime createdAt;
  final DateTime updatedAt;
  final bool canRetry;
  final bool canDiscard;
}

class MediaJobPage {
  const MediaJobPage(this.jobs, this.total);

  final List<MediaJob> jobs;
  final int total;
}
