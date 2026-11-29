import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../api/admin_api.dart';
import '../api/admin_media.dart';
import '../l10n/l10n.dart';
import '../theme/tokens.dart';
import '../widgets/empty_state.dart';
import '../widgets/loading_placeholder.dart';
import '../widgets/screen_body.dart';
import '../widgets/status_badge.dart';
import '../widgets/velora_button.dart';
import 'admin_common.dart';
import 'uploads/uploads_view.dart' show formatBytes;

/// How often the tab refreshes itself while it is open.
const Duration storageRefreshEvery = Duration(seconds: 15);

/// The word typed to confirm a cleanup.
const String cleanupConfirmWord = 'DELETE';

/// Admin → Storage: the media disk, the conversion queue, alerts and
/// cleanup, from the server's own reports. Nothing here is estimated: a
/// progress bar or a time left shows only when the worker reported one.
///
/// The actions are few, each confirmed, and each checked again on the
/// server: pause or resume new uploads, retry or discard a video, and ask
/// the server to clean up categories it says are safe. Files are only ever
/// deleted by the media worker, and only if cleanup is enabled there.
class StorageView extends StatefulWidget {
  const StorageView({super.key});

  @override
  State<StorageView> createState() => _StorageViewState();
}

class _StorageViewState extends State<StorageView> {
  MediaStorage? _storage;
  List<MediaJob>? _jobs;
  int _jobTotal = 0;
  String _filter = '';
  AdminException? _failure;
  DateTime? _loadedAt;
  bool _started = false;
  bool _busy = false;
  bool _loadingMore = false;
  final _chosen = <String>{};
  Timer? _timer;

  static const _filters = {
    '': <String>[],
    'received': ['received'],
    'converting': ['checking', 'converting'],
    'publishing': ['publishing', 'removing'],
    'failed': ['failed'],
  };

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_started) {
      _started = true;
      _load();
      // Removed with the tab, so it only runs while the tab is open.
      _timer = Timer.periodic(storageRefreshEvery, (_) {
        if (!_busy && mounted) _load(quietly: true);
      });
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load({bool quietly = false}) async {
    final api = AdminScope.of(context);
    if (api == null) return;
    try {
      final storage = await api.mediaStorage();
      final page = await api.mediaJobs(
        states: _filters[_filter]!,
        limit: math.max(50, _jobs?.length ?? 0),
      );
      if (!mounted) return;
      setState(() {
        _failure = null;
        _storage = storage;
        _jobs = page.jobs;
        _jobTotal = page.total;
        _loadedAt = DateTime.now();
        _chosen.removeWhere(
          (c) => !storage.preview.any((p) => p.category == c && p.requestable),
        );
      });
    } on AdminException catch (error) {
      if (!mounted) return;
      // A quiet refresh keeps what is shown; only a first load shows it.
      if (!quietly || _storage == null) setState(() => _failure = error);
    }
  }

  Future<void> _more() async {
    final api = AdminScope.of(context);
    if (api == null) return;
    setState(() => _loadingMore = true);
    try {
      final page = await api.mediaJobs(
        states: _filters[_filter]!,
        offset: _jobs?.length ?? 0,
      );
      if (!mounted) return;
      setState(() {
        _jobs = [...?_jobs, ...page.jobs];
        _jobTotal = page.total;
      });
    } on AdminException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(adminFailureMessage(context.l10n, error))),
        );
      }
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  Future<void> _act<T>(
    Future<T> Function(AdminApi api) action,
    String done,
  ) async {
    setState(() => _busy = true);
    await runAdmin(context, action, done: done);
    if (!mounted) return;
    setState(() => _busy = false);
    await _load();
  }

  Future<void> _pause() async {
    final l = context.l10n;
    final reason = await showDialog<String>(
      context: context,
      builder: (_) => const _PauseDialog(),
    );
    if (reason == null || !mounted) return;
    await _act(
      (api) => api.setUploadsPaused(true, reason: reason),
      l.storagePaused,
    );
  }

  Future<void> _resume() async {
    final l = context.l10n;
    final ok = await confirm(
      context,
      title: l.storageResumeTitle,
      message: l.storageResumeMessage,
      action: l.storageResume,
    );
    if (ok && mounted) {
      await _act((api) => api.setUploadsPaused(false), l.storageResumed);
    }
  }

  Future<void> _retry(MediaJob job) async {
    final l = context.l10n;
    final ok = await confirm(
      context,
      title: l.storageRetryTitle,
      message: l.storageRetryMessage(_jobTitle(l, job)),
      action: l.storageRetry,
    );
    if (ok && mounted) {
      await _act((api) => api.retryOriginal(job.id), l.storageRetried);
    }
  }

  Future<void> _discard(MediaJob job) async {
    final l = context.l10n;
    final ok = await confirm(
      context,
      title: l.storageDiscardTitle,
      message: l.storageDiscardMessage(_jobTitle(l, job)),
      action: l.storageDiscard,
      danger: true,
    );
    if (ok && mounted) {
      await _act((api) => api.discardOriginal(job.id), l.storageDiscarded);
    }
  }

  Future<void> _cleanup(MediaStorage storage) async {
    final l = context.l10n;
    final rows = storage.preview.where((p) => _chosen.contains(p.category));
    final bytes = rows.fold<int>(0, (sum, p) => sum + p.bytes);
    final ok = await confirm(
      context,
      title: l.storageCleanupTitle,
      message: l.storageCleanupMessage(formatBytes(bytes)),
      action: l.storageCleanupAction,
      danger: true,
      typeToConfirm: cleanupConfirmWord,
    );
    if (!ok || !mounted) return;
    final categories = _chosen.toList()..sort();
    await _act(
      (api) => api.requestCleanup(categories),
      l.storageCleanupRequested,
    );
    if (mounted) setState(_chosen.clear);
  }

  void _setFilter(String filter) {
    setState(() {
      _filter = filter;
      _jobs = null;
    });
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final failure = _failure;
    final storage = _storage;
    if (failure != null) {
      return ScreenBody(
        heading: l.adminStorage,
        children: [
          ErrorState(
            title: l.adminLoadFailed,
            message: adminFailureMessage(l, failure),
            onRetry: _load,
          ),
        ],
      );
    }
    if (storage == null) {
      return ScreenBody(
        heading: l.adminStorage,
        children: [
          Center(
            child: VeloraLoadingRegion(
              label: l.loading,
              child: const VeloraSpinner(size: 32),
            ),
          ),
        ],
      );
    }
    return ScreenBody(
      heading: l.adminStorage,
      intro: l.storageIntro,
      maxWidth: VeloraLayout.browseWidth,
      status: Wrap(
        spacing: VeloraSpacing.xs,
        runSpacing: VeloraSpacing.xs,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          if (_loadedAt case final at?)
            Text(
              l.storageUpdated(_clock(context, at)),
              style: Theme.of(context).textTheme.bodySmall,
            ),
          VeloraButton(
            label: l.refresh,
            icon: Icons.refresh,
            variant: VeloraButtonVariant.secondary,
            onPressed: _busy ? null : _load,
          ),
        ],
      ),
      children: [
        _health(l, storage),
        LayoutBuilder(
          builder: (context, box) {
            final disk = _disk(l, storage);
            final queue = _queue(l, storage);
            if (box.maxWidth < 840) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: VeloraSpacing.md,
                children: [disk, queue],
              );
            }
            return IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: VeloraSpacing.md,
                children: [
                  Expanded(child: disk),
                  Expanded(child: queue),
                ],
              ),
            );
          },
        ),
        _alerts(l, storage),
        _jobsSection(l),
        _cleanupSection(l, storage),
      ],
    );
  }

  Widget _health(AppLocalizations l, MediaStorage storage) {
    final admission = storage.admission;
    final capacity = storage.capacity;
    return AdminSection(
      title: l.storageHealth,
      status: Wrap(
        spacing: VeloraSpacing.xs,
        runSpacing: VeloraSpacing.xs,
        children: [
          storage.workerOk
              ? StatusBadge(label: l.storageWorkerOk, tone: StatusTone.success)
              : StatusBadge(
                  label: l.storageWorkerSilent,
                  tone: StatusTone.danger,
                ),
          admission.paused
              ? StatusBadge(
                  label: l.storageUploadsPaused,
                  tone: StatusTone.warning,
                )
              : StatusBadge(
                  label: l.storageUploadsOpen,
                  tone: StatusTone.success,
                ),
        ],
      ),
      children: [
        if (!storage.workerOk)
          Text(
            capacity == null
                ? l.storageNoReport
                : l.storageWorkerSilentFor((capacity.ageSeconds / 60).ceil()),
          ),
        if (admission.paused && admission.reason != null)
          Text(l.storagePausedBecause(admission.reason!)),
        Wrap(
          spacing: VeloraSpacing.sm,
          runSpacing: VeloraSpacing.xs,
          children: [
            admission.paused
                ? VeloraButton(
                    label: l.storageResume,
                    icon: Icons.play_arrow,
                    onPressed: _busy ? null : _resume,
                  )
                : VeloraButton(
                    label: l.storagePause,
                    icon: Icons.pause,
                    variant: VeloraButtonVariant.secondary,
                    onPressed: _busy ? null : _pause,
                  ),
          ],
        ),
      ],
    );
  }

  Widget _disk(AppLocalizations l, MediaStorage storage) {
    final capacity = storage.capacity;
    final theme = Theme.of(context);
    if (capacity == null) {
      return AdminSection(
        title: l.storageDisk,
        children: [Text(l.storageNoReport)],
      );
    }
    final used = capacity.totalBytes - capacity.freeBytes;
    final pct = capacity.usedPct;
    final tone = pct >= 85
        ? VeloraColors.danger
        : pct >= 75
        ? VeloraColors.warning
        : VeloraColors.success;
    return AdminSection(
      title: l.storageDisk,
      children: [
        Text(
          '${pct.toStringAsFixed(0)}%',
          style: theme.textTheme.headlineMedium?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        Semantics(
          label: l.storageUsedOf(
            formatBytes(used),
            formatBytes(capacity.totalBytes),
            pct.toStringAsFixed(0),
          ),
          child: ExcludeSemantics(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(
                value: (pct / 100).clamp(0, 1),
                minHeight: 10,
                color: tone,
                backgroundColor: VeloraColors.surfaceOverlay,
              ),
            ),
          ),
        ),
        Text(
          l.storageUsedOf(
            formatBytes(used),
            formatBytes(capacity.totalBytes),
            pct.toStringAsFixed(0),
          ),
        ),
        Text(l.storageFree(formatBytes(capacity.freeBytes))),
        Text(
          l.storageOwed(
            capacity.activeUploads,
            formatBytes(capacity.activeOwedBytes),
          ),
        ),
        if (capacity.staleUploads > 0)
          Text(
            l.storageStale(
              capacity.staleUploads,
              formatBytes(capacity.staleOwedBytes),
            ),
          ),
        if (storage.trend.length >= 2) ...[
          Text(l.storageTrend, style: theme.textTheme.labelLarge),
          _Trend(storage.trend, label: _trendLabel(l, storage.trend)),
        ],
      ],
    );
  }

  String _trendLabel(AppLocalizations l, List<MediaTrendPoint> trend) =>
      l.storageTrendSummary(
        trend.first.usedPct.toStringAsFixed(0),
        trend.last.usedPct.toStringAsFixed(0),
      );

  Widget _queue(AppLocalizations l, MediaStorage storage) {
    const shown = [
      'uploading',
      'received',
      'checking',
      'converting',
      'publishing',
      'removing',
      'failed',
    ];
    return AdminSection(
      title: l.storageQueue,
      children: [
        Wrap(
          spacing: VeloraSpacing.xs,
          runSpacing: VeloraSpacing.xs,
          children: [
            for (final state in shown)
              if (storage.count(state) > 0)
                _Count(storage.count(state), stateLabel(l, state)),
            if (shown.every((s) => storage.count(s) == 0))
              Text(l.storageQueueEmpty),
          ],
        ),
        if (storage.oldestWaitingSeconds case final seconds?)
          Text(l.storageOldestWaiting(_age(l, seconds))),
        if (storage.deferred > 0) Text(l.storageDeferred(storage.deferred)),
        Text(l.storageReady24h(storage.readyLast24h)),
        if (storage.failures.isNotEmpty) ...[
          Text(
            l.storageFailures,
            style: Theme.of(context).textTheme.labelLarge,
          ),
          for (final f in storage.failures)
            Text(
              '${stateLabel(l, f.state)} · ${failureLabel(l, f.code)} · '
              '${f.count}',
            ),
        ],
      ],
    );
  }

  Widget _alerts(AppLocalizations l, MediaStorage storage) {
    return AdminSection(
      title: l.storageAlerts,
      children: [
        if (storage.alerts.isEmpty) Text(l.storageNoAlerts),
        for (final alert in storage.alerts)
          Wrap(
            spacing: VeloraSpacing.xs,
            runSpacing: VeloraSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              StatusBadge(
                label: alert.critical ? l.storageCritical : l.storageWarning,
                tone: alert.critical ? StatusTone.danger : StatusTone.warning,
              ),
              Text(alert.summary),
              Text(
                l.storageSince(_when(context, alert.since)),
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
      ],
    );
  }

  Widget _jobsSection(AppLocalizations l) {
    final jobs = _jobs;
    final labels = {
      '': l.storageFilterUnfinished,
      'received': stateLabel(l, 'received'),
      'converting': stateLabel(l, 'converting'),
      'publishing': stateLabel(l, 'publishing'),
      'failed': stateLabel(l, 'failed'),
    };
    return AdminSection(
      title: l.storageVideos,
      children: [
        Wrap(
          spacing: VeloraSpacing.xs,
          runSpacing: VeloraSpacing.xs,
          children: [
            for (final MapEntry(:key, :value) in labels.entries)
              ChoiceChip(
                label: Text(value),
                selected: _filter == key,
                onSelected: (_) => _setFilter(key),
              ),
          ],
        ),
        if (jobs == null)
          const Center(child: VeloraSpinner(size: 24))
        else if (jobs.isEmpty)
          Text(l.storageNoVideos)
        else ...[
          for (final job in jobs)
            _JobTile(
              job: job,
              busy: _busy,
              onRetry: job.canRetry ? () => _retry(job) : null,
              onDiscard: job.canDiscard ? () => _discard(job) : null,
            ),
          if (jobs.length < _jobTotal)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: VeloraButton(
                label: l.storageShowMore(_jobTotal - jobs.length),
                variant: VeloraButtonVariant.secondary,
                onPressed: _loadingMore ? null : _more,
              ),
            ),
        ],
      ],
    );
  }

  Widget _cleanupSection(AppLocalizations l, MediaStorage storage) {
    final theme = Theme.of(context);
    final open = storage.requests.any((r) => r.open);
    final at = storage.previewAt;
    return AdminSection(
      title: l.storageCleanup,
      children: [
        Text(
          at == null
              ? l.storageCleanupNoPreview
              : l.storageCleanupIntro(_when(context, at)),
        ),
        for (final row in storage.preview)
          if (row.entries > 0)
            row.requestable
                ? CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    value: _chosen.contains(row.category),
                    onChanged: _busy || open
                        ? null
                        : (on) => setState(
                            () => on == true
                                ? _chosen.add(row.category)
                                : _chosen.remove(row.category),
                          ),
                    title: Text(categoryLabel(l, row.category)),
                    subtitle: Text(
                      l.storageEntries(row.entries, formatBytes(row.bytes)),
                    ),
                  )
                : ListTile(
                    contentPadding: const EdgeInsetsDirectional.only(
                      start: VeloraSpacing.xxl,
                    ),
                    title: Text(categoryLabel(l, row.category)),
                    subtitle: Text(
                      '${l.storageEntries(row.entries, formatBytes(row.bytes))}'
                      ' · ${row.verdict == 'review' ? l.storageNeedsReview : l.storageKept}',
                    ),
                  ),
        if (open) Text(l.storageCleanupWaiting),
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: VeloraButton(
            label: l.storageCleanupAction,
            icon: Icons.cleaning_services_outlined,
            variant: VeloraButtonVariant.danger,
            onPressed: _busy || open || _chosen.isEmpty
                ? null
                : () => _cleanup(storage),
          ),
        ),
        if (storage.requests.isNotEmpty) ...[
          Text(l.storageRecentCleanups, style: theme.textTheme.labelLarge),
          for (final r in storage.requests)
            Text(
              [
                _when(context, r.requestedAt),
                requestLabel(l, r.status),
                r.categories.map((c) => categoryLabel(l, c)).join(', '),
                if (r.bytesFreed case final freed? when freed > 0)
                  l.storageFreed(formatBytes(freed)),
                if (r.detail case final detail? when r.status != 'done') detail,
              ].join(' · '),
            ),
        ],
      ],
    );
  }

  String _jobTitle(AppLocalizations l, MediaJob job) =>
      job.season != null && job.episode != null
      ? l.storageEpisodeTitle(job.title, job.season!, job.episode!)
      : job.title;
}

String _age(AppLocalizations l, int seconds) => seconds >= 3600
    ? l.storageHours((seconds / 3600).floor())
    : l.storageMinutes(math.max(1, (seconds / 60).floor()));

String _clock(BuildContext context, DateTime at) =>
    MaterialLocalizations.of(context)
        .formatTimeOfDay(TimeOfDay.fromDateTime(at.toLocal()));

String _when(BuildContext context, DateTime at) {
  final local = at.toLocal();
  final dates = MaterialLocalizations.of(context);
  return '${dates.formatShortMonthDay(local)}, ${_clock(context, local)}';
}

/// An original's state, in the words the dashboard uses.
String stateLabel(AppLocalizations l, String state) => switch (state) {
  'uploading' => l.storageStateUploading,
  'received' => l.storageStateWaiting,
  'checking' => l.storageStateChecking,
  'converting' => l.storageStateConverting,
  'publishing' => l.storageStatePublishing,
  'removing' => l.storageStateRemoving,
  'failed' => l.storageStateFailed,
  'ready' => l.storageStateReady,
  'refused' => l.storageStateRefused,
  'removed' => l.storageStateRemoved,
  _ => state,
};

String failureLabel(AppLocalizations l, String code) => switch (code) {
  'insufficient_storage' => l.failureStorage,
  'output_limit' => l.failureOutputLimit,
  'timeout' || 'stalled' || 'probe_timeout' => l.failureTimeout,
  'ffmpeg_failed' => l.failureConversion,
  'converter_unavailable' || 'converter_io' => l.failureConverter,
  'worker_io' => l.failureWorker,
  'missing_source' => l.failureMissing,
  'publish_failed' || 'verification_failed' => l.failurePublish,
  'remove_failed' => l.failureRemove,
  _ => code,
};

String categoryLabel(AppLocalizations l, String category) => switch (category) {
  'published_leftover' => l.cleanupPublished,
  'removed_leftover' => l.cleanupRemoved,
  'refused_leftover' => l.cleanupRefused,
  'stale_workspace' => l.cleanupWorkspace,
  'expired_upload' => l.cleanupExpired,
  'quarantine_expired' => l.cleanupQuarantineExpired,
  'orphan' => l.cleanupOrphan,
  'unknown_name' => l.cleanupUnknown,
  'abandoned_upload' => l.cleanupAbandoned,
  'failed_retained' => l.cleanupFailedKept,
  'quarantined' => l.cleanupQuarantined,
  'active_upload' => l.cleanupActive,
  'failed_source' => l.cleanupFailedSource,
  'leased' || 'needed' || 'removing' => l.cleanupInUse,
  'symlink' => l.cleanupLink,
  _ => category,
};

String requestLabel(AppLocalizations l, String status) => switch (status) {
  'pending' => l.requestPending,
  'running' => l.requestRunning,
  'done' => l.requestDone,
  'refused' => l.requestRefused,
  'failed' => l.requestFailed,
  _ => status,
};

class _Count extends StatelessWidget {
  const _Count(this.count, this.label);

  final int count;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card.outlined(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.symmetric(
          horizontal: VeloraSpacing.sm,
          vertical: VeloraSpacing.xs,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$count',
              style: theme.textTheme.titleLarge?.copyWith(
                fontWeight: FontWeight.w700,
              ),
            ),
            Text(label, style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _JobTile extends StatelessWidget {
  const _JobTile({
    required this.job,
    required this.busy,
    this.onRetry,
    this.onDiscard,
  });

  final MediaJob job;
  final bool busy;
  final VoidCallback? onRetry;
  final VoidCallback? onDiscard;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final title = job.season != null && job.episode != null
        ? l.storageEpisodeTitle(job.title, job.season!, job.episode!)
        : job.title;
    final details = [
      formatBytes(job.sizeBytes),
      if (job.durationSeconds case final s?) l.storageMinutes((s / 60).round()),
      if (job.width != null && job.height != null) '${job.width}×${job.height}',
      if (job.queuePosition case final n?) l.storageQueuePlace(n),
      if (job.attempts > 0) l.storageAttempts(job.attempts),
      if (job.nextAttemptAt case final at? when at.isAfter(DateTime.now()))
        l.storageTriesAgain(_clock(context, at)),
    ].join(' · ');
    final tone = switch (job.state) {
      'failed' => StatusTone.danger,
      'converting' || 'publishing' || 'checking' => StatusTone.info,
      'received' when job.failureCode != null => StatusTone.warning,
      _ => StatusTone.neutral,
    };
    final progress = job.progress;
    return Card.outlined(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(VeloraSpacing.sm),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: VeloraSpacing.sm,
          children: [
            _Poster(job.posterUrl),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: VeloraSpacing.xxs,
                children: [
                  Wrap(
                    spacing: VeloraSpacing.xs,
                    runSpacing: VeloraSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(title, style: theme.textTheme.titleSmall),
                      StatusBadge(label: stateLabel(l, job.state), tone: tone),
                    ],
                  ),
                  Text(details, style: theme.textTheme.bodySmall),
                  if (progress != null) ...[
                    Semantics(
                      label: l.storageProgress(progress),
                      child: ExcludeSemantics(
                        child: LinearProgressIndicator(value: progress / 100),
                      ),
                    ),
                    Text(
                      [
                        l.storageProgress(progress),
                        if (job.etaSeconds case final s?)
                          formatEta(l, Duration(seconds: s)),
                      ].join(' · '),
                      style: theme.textTheme.bodySmall,
                    ),
                  ],
                  if (job.failureCode case final code?)
                    Text(
                      failureLabel(l, code),
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: job.state == 'failed'
                            ? VeloraColors.danger
                            : VeloraColors.warning,
                      ),
                    ),
                  if (job.reason case final reason?)
                    Text(reason, style: theme.textTheme.bodySmall),
                  if (onRetry != null || onDiscard != null)
                    Wrap(
                      spacing: VeloraSpacing.xs,
                      runSpacing: VeloraSpacing.xs,
                      children: [
                        if (onRetry != null)
                          VeloraButton(
                            label: l.storageRetry,
                            icon: Icons.replay,
                            variant: VeloraButtonVariant.secondary,
                            onPressed: busy ? null : onRetry,
                          ),
                        if (onDiscard != null)
                          VeloraButton(
                            label: l.storageDiscard,
                            icon: Icons.delete_outline,
                            variant: VeloraButtonVariant.danger,
                            onPressed: busy ? null : onDiscard,
                          ),
                      ],
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Poster extends StatelessWidget {
  const _Poster(this.url);

  final String? url;

  @override
  Widget build(BuildContext context) {
    const width = 48.0;
    final placeholder = Container(
      width: width,
      height: width * 1.5,
      color: VeloraColors.surfaceOverlay,
      child: const Icon(Icons.movie_outlined, color: VeloraColors.textMuted),
    );
    final link = url;
    return ExcludeSemantics(
      child: ClipRRect(
        borderRadius: BorderRadius.circular(4),
        child: link == null
            ? placeholder
            : Image.network(
                link,
                width: width,
                height: width * 1.5,
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) => placeholder,
              ),
      ),
    );
  }
}

/// The media disk's use over the last days, as a line. Read out as one
/// sentence, from the first value to the last.
class _Trend extends StatelessWidget {
  const _Trend(this.points, {required this.label});

  final List<MediaTrendPoint> points;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: label,
      child: ExcludeSemantics(
        child: SizedBox(
          height: 56,
          width: double.infinity,
          child: CustomPaint(painter: _TrendPainter(points)),
        ),
      ),
    );
  }
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.points);

  final List<MediaTrendPoint> points;

  @override
  void paint(Canvas canvas, Size size) {
    final first = points.first.at.millisecondsSinceEpoch;
    final span = math.max(1, points.last.at.millisecondsSinceEpoch - first);
    Offset at(MediaTrendPoint p) => Offset(
      size.width * (p.at.millisecondsSinceEpoch - first) / span,
      size.height * (1 - p.usedPct.clamp(0, 100) / 100),
    );
    final grid = Paint()
      ..color = VeloraColors.outlineSubtle
      ..strokeWidth = 1;
    for (final level in [0.25, 0.5, 0.75]) {
      final y = size.height * (1 - level);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
    final path = Path()..moveTo(at(points.first).dx, at(points.first).dy);
    for (final p in points.skip(1)) {
      path.lineTo(at(p).dx, at(p).dy);
    }
    canvas.drawPath(
      path,
      Paint()
        ..color = VeloraColors.accentText
        ..strokeWidth = 2
        ..style = PaintingStyle.stroke,
    );
  }

  @override
  bool shouldRepaint(_TrendPainter old) => old.points != points;
}

class _PauseDialog extends StatefulWidget {
  const _PauseDialog();

  @override
  State<_PauseDialog> createState() => _PauseDialogState();
}

class _PauseDialogState extends State<_PauseDialog> {
  final _reason = TextEditingController();

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  String get _text => _reason.text.trim();

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.storagePauseTitle),
      content: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: VeloraLayout.readingWidth),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: VeloraSpacing.sm,
          children: [
            Text(l.storagePauseMessage),
            TextField(
              controller: _reason,
              autofocus: true,
              maxLength: 200,
              decoration: InputDecoration(labelText: l.storagePauseReason),
              onChanged: (_) => setState(() {}),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        VeloraButton(
          label: l.storagePause,
          onPressed: _text.isEmpty
              ? null
              : () => Navigator.of(context).pop(_text),
        ),
      ],
    );
  }
}
