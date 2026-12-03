import 'package:flutter/material.dart';

import '../../api/account_api.dart';
import '../../l10n/l10n.dart';
import '../../theme/tokens.dart';
import '../../widgets/edition_cards.dart';
import '../../widgets/empty_state.dart';
import '../../widgets/loading_placeholder.dart';
import '../../widgets/movie_poster.dart';
import '../../widgets/screen_body.dart';
import '../../widgets/velora_button.dart';
import 'account_pages.dart';
import 'history_screen.dart' show formatWhen;

AccountPage downloadHistoryPage(BuildContext context) {
  final l = context.l10n;
  return AccountPage(
    title: l.downloadHistoryTitle,
    builder: (context) => const DownloadHistoryBody(),
  );
}

/// What the viewer downloaded with a plan, on any of their devices, latest
/// first, from their account. Unlike Downloads on an Android phone, it
/// lists what was downloaded in a browser or on another phone too.
/// Clearing it empties the list only: the files stay where they were saved,
/// and the plan's download allowance still counts them.
class DownloadHistoryBody extends StatefulWidget {
  const DownloadHistoryBody({super.key});

  @override
  State<DownloadHistoryBody> createState() => _DownloadHistoryBodyState();
}

class _DownloadHistoryBodyState extends State<DownloadHistoryBody> {
  List<DownloadRecord>? _records;
  AccountFailure? _failure;
  bool _started = false;
  bool _clearing = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_started) {
      _started = true;
      _load();
    }
  }

  Future<void> _load() async {
    final api = accountApiOf(context);
    setState(() {
      _failure = api == null ? AccountFailure.unreachable : null;
      _records = null;
    });
    if (api == null) return;
    try {
      final records = await api.downloadHistory();
      if (mounted) setState(() => _records = records);
    } on AccountException catch (error) {
      if (mounted) setState(() => _failure = error.failure);
    }
  }

  /// Asks, then clears it on the server, and shows the empty list.
  Future<void> _clear() async {
    final api = accountApiOf(context);
    final l = context.l10n;
    if (api == null || _clearing) return;
    final yes = await confirmClear(
      context,
      title: l.clearDownloadHistoryTitle,
      message: l.clearDownloadHistoryMessage,
    );
    if (!yes || !mounted) return;
    setState(() => _clearing = true);
    try {
      await api.clearDownloadHistory();
      if (!mounted) return;
      setState(() => _records = const []);
      showClearResult(context, l.downloadHistoryCleared);
    } on AccountException catch (error) {
      if (mounted) {
        showClearResult(context, accountFailureMessage(l, error.failure));
      }
    } finally {
      if (mounted) setState(() => _clearing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final records = _records;
    final failure = _failure;
    return RefreshIndicator(
      onRefresh: _load,
      child: ScreenBody(
        heading: l.downloadHistoryTitle,
        intro: l.downloadHistoryIntro,
        children: [
          if (failure != null)
            ErrorState(
              title: l.downloadHistoryLoadFailed,
              message: accountFailureMessage(l, failure),
              onRetry: _load,
            )
          else if (records == null)
            VeloraLoadingRegion(
              label: l.loading,
              child: const Column(
                spacing: VeloraSpacing.sm,
                children: [
                  VeloraSkeleton(height: 72),
                  VeloraSkeleton(height: 72),
                  VeloraSkeleton(height: 72),
                ],
              ),
            )
          else if (records.isEmpty)
            EmptyState(
              icon: Icons.download_for_offline_outlined,
              title: l.downloadHistoryEmptyTitle,
              message: l.downloadHistoryEmptyMessage,
            )
          else ...[
            Align(
              alignment: Alignment.centerRight,
              child: VeloraButton(
                label: l.clearDownloadHistory,
                icon: Icons.delete_sweep_outlined,
                variant: VeloraButtonVariant.tertiary,
                isLoading: _clearing,
                loadingLabel: l.saving,
                onPressed: _clear,
              ),
            ),
            for (final record in records)
              _DownloadRecordTile(key: ValueKey(record.id), record: record),
          ],
        ],
      ),
    );
  }
}

class _DownloadRecordTile extends StatelessWidget {
  const _DownloadRecordTile({super.key, required this.record});

  final DownloadRecord record;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final muted = theme.textTheme.bodySmall?.copyWith(
      color: theme.colorScheme.onSurfaceVariant,
    );
    final edition = record.edition;
    final name = edition?.title ?? record.fileTitle;
    final title = record.isEpisode
        ? l.episodeHeading(name, record.season!, record.episode!)
        : name;
    final kind = record.isEpisode ? record.episodeTitle : l.movie;
    final when = formatWhen(context, record.downloadedAt);
    final device = record.deviceLabel;
    final content = Padding(
      padding: const EdgeInsets.all(VeloraSpacing.sm),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: VeloraSpacing.sm,
        children: [
          SizedBox(
            width: VeloraLayout.thumbWidth,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(VeloraRadii.sm),
              child: MoviePoster(url: edition?.posterUrl),
            ),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: VeloraSpacing.xxs,
              children: [
                Text(title, style: theme.textTheme.titleSmall),
                if (edition != null)
                  Text([?kind, edition.label].join(' · '), style: muted)
                else
                  Text(l.downloadNoLongerAvailable, style: muted),
                Text(
                  device == null
                      ? l.downloadedAt(when)
                      : l.downloadedOnDevice(device, when),
                  style: muted,
                ),
              ],
            ),
          ),
        ],
      ),
    );
    return Card.outlined(
      clipBehavior: Clip.antiAlias,
      child: edition == null
          ? content
          : InkWell(onTap: () => openEdition(context, edition), child: content),
    );
  }
}
