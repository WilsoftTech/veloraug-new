import 'package:flutter/material.dart';

import '../l10n/l10n.dart';
import '../theme/tokens.dart';

/// "All ages", or "16+", for an age rating code. The code itself for one
/// this app doesn't know yet.
String ageRatingLabel(AppLocalizations l, String code) => switch (code) {
  'all' => l.ageRatingAll,
  '7' || '13' || '16' || '18' => l.ageRatingAndOver(code),
  _ => code,
};

/// Who a title suits, on its page: set by an admin, never TMDB's. Outlined
/// and without a star, so it can't be taken for the rating. Shows nothing
/// when no age rating is set.
class AgeRatingBadge extends StatelessWidget {
  const AgeRatingBadge({super.key, required this.code});

  final String? code;

  @override
  Widget build(BuildContext context) {
    final code = this.code;
    if (code == null) return const SizedBox.shrink();
    final l = context.l10n;
    final label = ageRatingLabel(l, code);
    return Semantics(
      container: true,
      label: code == 'all'
          ? l.ageRatingAllSemantics
          : l.ageRatingSemantics(code),
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(VeloraRadii.sm),
          border: Border.all(color: VeloraColors.outline),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(
            horizontal: VeloraSpacing.xs,
            vertical: VeloraSpacing.xxs,
          ),
          child: Text(
            label,
            style: Theme.of(context).textTheme.labelLarge?.copyWith(
              color: VeloraColors.textPrimary,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ),
    );
  }
}
