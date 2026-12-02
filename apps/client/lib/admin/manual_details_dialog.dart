import 'package:flutter/material.dart';

import '../api/admin_api.dart';
import '../api/catalogue_api.dart' show ageRatingCodes;
import '../l10n/l10n.dart';
import '../theme/tokens.dart';
import '../widgets/age_rating_badge.dart';
import '../widgets/velora_button.dart';
import '../widgets/velora_text_field.dart';
import 'admin_common.dart';
import 'image_picker.dart';

/// Picks an age rating, or none. Who the title suits, set by an admin: never
/// TMDB's.
class AgeRatingField extends StatelessWidget {
  const AgeRatingField({
    super.key,
    required this.value,
    required this.onChanged,
    this.enabled = true,
  });

  final String? value;
  final ValueChanged<String?> onChanged;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return DropdownButtonFormField<String?>(
      key: const ValueKey('age-rating'),
      initialValue: value,
      isExpanded: true,
      decoration: InputDecoration(
        labelText: l.ageRatingField,
        helperText: l.ageRatingHelp,
        helperMaxLines: 3,
      ),
      items: [
        DropdownMenuItem(value: null, child: Text(l.ageRatingNotSet)),
        for (final code in ageRatingCodes)
          DropdownMenuItem(value: code, child: Text(ageRatingLabel(l, code))),
      ],
      onChanged: enabled ? onChanged : null,
    );
  }
}

/// What the dialog gives back: the details, and a backdrop to upload first.
class TypedDetails {
  const TypedDetails({required this.details, this.backdrop});

  final ManualDetails details;
  final PickedImage? backdrop;
}

/// Uploads the chosen backdrop, if any, then saves the typed-in details with
/// it. The API checks everything before saving anything.
Future<AdminEdition> saveTypedDetails(
  AdminApi api,
  String editionId,
  TypedDetails typed,
) async {
  var details = typed.details;
  if (typed.backdrop case final image?) {
    final path = await api.uploadImage(
      poster: true,
      ownerId: editionId,
      bytes: image.bytes,
      contentType: image.contentType,
    );
    details = details.withBackdrop(path);
  }
  return api.typeDetails(editionId, details);
}

/// Asks for the details, then saves them. The saved edition, or null when
/// cancelled or refused: runAdmin shows why.
Future<AdminEdition?> typeDetailsFor(
  BuildContext context,
  AdminEdition edition,
) async {
  final typed = await showDialog<TypedDetails>(
    context: context,
    builder: (_) => ManualDetailsDialog(title: edition.displayTitle),
  );
  if (typed == null || !context.mounted) return null;
  return runAdmin(
    context,
    (api) => saveTypedDetails(api, edition.id, typed),
    done: context.l10n.detailsSaved,
  );
}

/// Details typed in when TMDB has nothing: the title's facts, its age
/// rating, and optionally a trailer and a backdrop. Pops with them.
class ManualDetailsDialog extends StatefulWidget {
  const ManualDetailsDialog({
    super.key,
    required this.title,
    this.pick = pickImage,
  });

  final String title;

  /// Chooses the backdrop image. The browser's file chooser, but for tests.
  final Future<PickedImage?> Function() pick;

  @override
  State<ManualDetailsDialog> createState() => _ManualDetailsDialogState();
}

class _ManualDetailsDialogState extends State<ManualDetailsDialog> {
  final _form = GlobalKey<FormState>();
  late final _title = TextEditingController(text: widget.title);
  final _year = TextEditingController();
  final _overview = TextEditingController();
  final _genres = TextEditingController();
  final _runtime = TextEditingController();
  final _trailer = TextEditingController();
  String? _ageRating;
  PickedImage? _backdrop;

  @override
  void dispose() {
    for (final c in [_title, _year, _overview, _genres, _runtime, _trailer]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _chooseBackdrop() async {
    final l = context.l10n;
    final image = await widget.pick();
    if (image == null || !mounted) return;
    if (image.bytes.length > maxImageBytes) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(l.imageTooBig)));
      return;
    }
    setState(() => _backdrop = image);
  }

  void _submit() {
    if (!(_form.currentState?.validate() ?? false)) return;
    final overview = _overview.text.trim();
    final trailer = _trailer.text.trim();
    Navigator.of(context).pop(
      TypedDetails(
        details: ManualDetails(
          title: _title.text.trim(),
          year: int.tryParse(_year.text.trim()),
          overview: overview.isEmpty ? null : overview,
          genres: [
            for (final genre in _genres.text.split(','))
              if (genre.trim().isNotEmpty) genre.trim(),
          ],
          runtimeMinutes: int.tryParse(_runtime.text.trim()),
          ageRating: _ageRating,
          trailer: trailer.isEmpty ? null : trailer,
        ),
        backdrop: _backdrop,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return AlertDialog(
      title: Text(l.typeDetails),
      content: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: VeloraLayout.readingWidth),
        child: Form(
          key: _form,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: VeloraSpacing.sm,
              children: [
                VeloraTextField(
                  label: l.originalTitle,
                  controller: _title,
                  validator: (v) =>
                      (v ?? '').trim().isEmpty ? l.required : null,
                ),
                VeloraTextField(
                  label: l.yearOptional,
                  controller: _year,
                  keyboardType: TextInputType.number,
                  validator: (v) =>
                      checkNumber(l, v, min: 1900, max: 2100, optional: true),
                ),
                VeloraTextField(
                  label: l.runtimeOptional,
                  controller: _runtime,
                  keyboardType: TextInputType.number,
                  validator: (v) =>
                      checkNumber(l, v, min: 1, max: 1000, optional: true),
                ),
                VeloraTextField(
                  label: l.genresOptional,
                  helperText: l.genresHelp,
                  controller: _genres,
                ),
                AgeRatingField(
                  value: _ageRating,
                  onChanged: (code) => setState(() => _ageRating = code),
                ),
                VeloraTextField(
                  label: l.overviewOptional,
                  controller: _overview,
                  maxLines: 5,
                ),
                VeloraTextField(
                  label: l.trailerOptional,
                  hintText: 'https://youtu.be/…',
                  controller: _trailer,
                  keyboardType: TextInputType.url,
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: VeloraButton(
                    label: l.chooseBackdrop,
                    icon: Icons.wallpaper,
                    variant: VeloraButtonVariant.secondary,
                    onPressed: _chooseBackdrop,
                  ),
                ),
                if (_backdrop != null)
                  Row(
                    spacing: VeloraSpacing.xs,
                    children: [
                      Expanded(child: Text(l.backdropChosen)),
                      TextButton(
                        onPressed: () => setState(() => _backdrop = null),
                        child: Text(l.remove),
                      ),
                    ],
                  ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        VeloraButton(label: l.save, onPressed: _submit),
      ],
    );
  }
}
