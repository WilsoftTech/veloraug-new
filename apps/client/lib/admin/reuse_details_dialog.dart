import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../api/admin_api.dart';
import '../api/catalogue_api.dart' show EditionKind;
import '../l10n/l10n.dart';
import '../theme/tokens.dart';
import '../widgets/movie_poster.dart';
import '../widgets/velora_button.dart';
import '../widgets/velora_text_field.dart';

/// The published title chosen, and what to copy of it.
typedef ReuseResult = ({PublishedTitle title, ReuseChoice choice});

/// Asks which published title to share the details of, and which of its
/// extras to copy. Null when cancelled.
Future<ReuseResult?> chooseTitleToReuse(
  BuildContext context, {
  required EditionKind kind,
  String? exclude,
  String initialQuery = '',
  bool offerReplace = true,
}) => showDialog<ReuseResult>(
  context: context,
  builder: (_) => ReuseDetailsDialog(
    kind: kind,
    exclude: exclude,
    initialQuery: initialQuery,
    offerReplace: offerReplace,
  ),
);

/// "Published 3 Nov 2026", or for a series "S1 E1 published 3 Nov 2026",
/// after its VJ.
String publishedTitleLine(BuildContext context, PublishedTitle title) {
  final l = context.l10n;
  final date = DateFormat.yMMMd(Localizations.localeOf(context).toLanguageTag())
      .format(title.publishedAt.toLocal());
  final season = title.firstSeason;
  final episode = title.firstEpisode;
  return [
    ?title.vjName,
    if (season != null && episode != null)
      l.reuseFirstEpisode(season, episode, date)
    else
      l.publishedOn(date),
  ].join(' · ');
}

/// Searches published titles of one kind, shows each with its poster, VJ
/// and when it (or its first episode) was published, and offers its extras
/// as unticked boxes. Pops with a [ReuseResult].
class ReuseDetailsDialog extends StatefulWidget {
  const ReuseDetailsDialog({
    super.key,
    required this.kind,
    this.exclude,
    this.initialQuery = '',
    this.offerReplace = true,
  });

  final EditionKind kind;

  /// The title being given details, kept out of the results.
  final String? exclude;
  final String initialQuery;

  /// A new draft has nothing to replace yet.
  final bool offerReplace;

  @override
  State<ReuseDetailsDialog> createState() => _ReuseDetailsDialogState();
}

class _ReuseDetailsDialogState extends State<ReuseDetailsDialog> {
  late final _query = TextEditingController(text: widget.initialQuery);
  List<PublishedTitle>? _results;
  PublishedTitle? _chosen;
  String? _problem;
  bool _searching = false;
  bool _started = false;
  bool _overview = false;
  bool _trailer = false;
  bool _categories = false;
  bool _replace = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    if (widget.initialQuery.trim().length >= 2) _search();
  }

  @override
  void dispose() {
    _query.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final l = context.l10n;
    final query = _query.text.trim();
    if (query.length < 2 || query.length > 120) {
      setState(() => _problem = l.reuseMovieQueryLength);
      return;
    }
    final api = AdminScope.of(context);
    if (api == null) {
      setState(() => _problem = l.adminNotSetUp);
      return;
    }
    setState(() {
      _searching = true;
      _problem = null;
    });
    try {
      final found = await api.publishedTitles(
        query,
        kind: widget.kind,
        exclude: widget.exclude,
      );
      if (!mounted) return;
      setState(() {
        _results = found;
        _searching = false;
        if (!found.any((t) => t.id == _chosen?.id)) _choose(null);
      });
    } on AdminException catch (error) {
      if (!mounted) return;
      setState(() {
        _searching = false;
        _problem = adminFailureMessage(l, error);
      });
    }
  }

  void _choose(PublishedTitle? title) {
    _chosen = title;
    // A new choice starts with nothing extra ticked.
    _overview = _trailer = _categories = false;
  }

  void _use() {
    final chosen = _chosen;
    if (chosen == null) return;
    Navigator.of(context).pop((
      title: chosen,
      choice: ReuseChoice(
        editionId: chosen.id,
        copyOverview: _overview,
        copyTrailer: _trailer,
        copyCategories: _categories,
        replace: _replace,
      ),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final results = _results;
    final chosen = _chosen;
    return AlertDialog(
      title: Text(l.reuseTitleDetails),
      scrollable: true,
      content: SizedBox(
        width: 460,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          spacing: VeloraSpacing.sm,
          children: [
            Text(
              widget.kind == EditionKind.series
                  ? l.reuseSearchHelpSeries
                  : l.reuseSearchHelpMovie,
            ),
            Row(
              spacing: VeloraSpacing.xs,
              children: [
                Expanded(
                  child: VeloraTextField(
                    label: l.titleToSearch,
                    controller: _query,
                    textInputAction: TextInputAction.search,
                    onFieldSubmitted: (_) => _search(),
                  ),
                ),
                IconButton(
                  tooltip: l.search,
                  icon: const Icon(Icons.search),
                  onPressed: _searching ? null : _search,
                ),
              ],
            ),
            if (_problem case final problem?)
              Text(
                problem,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            if (_searching) const LinearProgressIndicator(),
            if (results != null && results.isEmpty) Text(l.reuseNoResults),
            for (final title in results ?? const <PublishedTitle>[])
              ListTile(
                key: ValueKey('reuse-${title.id}'),
                selected: title.id == chosen?.id,
                leading: SizedBox(
                  width: 36,
                  child: MoviePoster(url: title.posterUrl),
                ),
                title: Text(title.title),
                subtitle: Text(publishedTitleLine(context, title)),
                trailing: title.id == chosen?.id
                    ? const Icon(Icons.check_circle)
                    : null,
                onTap: () => setState(() => _choose(title)),
              ),
            if (chosen != null) ...[
              const Divider(),
              Text(l.reuseShared),
              CheckboxListTile(
                key: const ValueKey('copy-overview'),
                value: _overview,
                title: Text(l.reuseCopyDescription),
                subtitle: chosen.hasOverview ? null : Text(l.reuseItHasNone),
                onChanged: chosen.hasOverview
                    ? (v) => setState(() => _overview = v ?? false)
                    : null,
              ),
              CheckboxListTile(
                key: const ValueKey('copy-trailer'),
                value: _trailer,
                title: Text(l.trailer),
                subtitle: chosen.hasTrailer ? null : Text(l.reuseItHasNone),
                onChanged: chosen.hasTrailer
                    ? (v) => setState(() => _trailer = v ?? false)
                    : null,
              ),
              CheckboxListTile(
                key: const ValueKey('copy-categories'),
                value: _categories,
                title: Text(l.categoriesSection),
                subtitle: Text(
                  chosen.categories.isEmpty
                      ? l.reuseItHasNone
                      : chosen.categories.join(', '),
                ),
                onChanged: chosen.categories.isNotEmpty
                    ? (v) => setState(() => _categories = v ?? false)
                    : null,
              ),
              if (widget.offerReplace)
                CheckboxListTile(
                  key: const ValueKey('replace'),
                  value: _replace,
                  title: Text(l.reuseReplace),
                  subtitle: Text(l.reuseReplaceHelp),
                  onChanged: (v) => setState(() => _replace = v ?? false),
                ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        VeloraButton(
          label: l.reuseUse,
          onPressed: chosen == null ? null : _use,
        ),
      ],
    );
  }
}
