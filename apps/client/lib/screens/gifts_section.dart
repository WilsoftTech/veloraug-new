import 'package:flutter/material.dart';

import '../api/pass_api.dart';
import '../api/playback_api.dart';
import '../l10n/l10n.dart';
import '../theme/tokens.dart';
import '../widgets/empty_state.dart';
import '../widgets/status_badge.dart';
import '../widgets/velora_button.dart';
import 'pass_screen.dart';

/// The gift code in a link from a gift's email: ?gift=ABCD2345WXYZ, or null.
String? giftCodeIn(Uri link) {
  final code = link.queryParameters['gift']?.trim();
  if (code == null || !RegExp(r'^[A-Za-z0-9-]{12,14}$').hasMatch(code)) {
    return null;
  }
  return code.toUpperCase();
}

/// Gifts on the Plans & membership page: days an admin gave, each redeemed
/// with one tap, or with the code from its email. A gift's days start when
/// it is redeemed, after any plan already running, and are for watching
/// only.
class GiftsSection extends StatefulWidget {
  const GiftsSection({super.key, this.initialCode, this.onRedeemed});

  /// A code from a gift's email link, ready to redeem.
  final String? initialCode;

  /// After a gift is redeemed, so the membership above shows its days.
  final VoidCallback? onRedeemed;

  @override
  State<GiftsSection> createState() => _GiftsSectionState();
}

class _GiftsSectionState extends State<GiftsSection> {
  List<Gift>? _gifts;
  PassFailure? _failure;
  bool _started = false;
  String? _redeeming;
  late final _code = TextEditingController(text: widget.initialCode ?? '');
  String? _codeError;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_started) {
      _started = true;
      _load();
    }
  }

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final api = PlaybackScope.of(context);
    if (api == null) return;
    setState(() => _failure = null);
    try {
      final gifts = await api.myGifts();
      if (mounted) setState(() => _gifts = gifts);
    } on PassException catch (error) {
      if (mounted) setState(() => _failure = error.failure);
    }
  }

  Future<void> _redeem({Gift? gift}) async {
    final api = PlaybackScope.of(context);
    if (api == null) return;
    final l = context.l10n;
    final code = _code.text.trim();
    if (gift == null && code.isEmpty) {
      setState(() => _codeError = l.giftCodeNeeded);
      return;
    }
    final messenger = ScaffoldMessenger.of(context);
    setState(() {
      _redeeming = gift?.id ?? 'code';
      _codeError = null;
    });
    try {
      final made = gift == null
          ? await api.redeemGiftCode(code)
          : await api.redeemGift(gift.id);
      if (!mounted) return;
      _code.clear();
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            l.giftRedeemed(
              formatDay(context, made.startsAt),
              formatPassEnd(context, made.endsAt),
            ),
          ),
        ),
      );
      widget.onRedeemed?.call();
      await _load();
    } on PassException catch (error) {
      if (!mounted) return;
      final message = error.failure == PassFailure.notFound
          ? l.giftCodeWrong
          : passFailureMessage(l, error.failure);
      if (gift == null) {
        setState(() => _codeError = message);
      } else {
        messenger.showSnackBar(SnackBar(content: Text(message)));
        await _load();
      }
    } finally {
      if (mounted) setState(() => _redeeming = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (PlaybackScope.of(context) == null) return const SizedBox.shrink();
    final l = context.l10n;
    final gifts = _gifts;
    final failure = _failure;
    return AccountCard(
      title: l.giftsTitle,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: VeloraSpacing.sm,
        children: [
          if (failure != null)
            ErrorState(
              title: l.giftsCouldNotLoad,
              message: passFailureMessage(l, failure),
              onRetry: _load,
            )
          else if (gifts == null)
            const LinearProgressIndicator()
          else if (gifts.isEmpty)
            Text(l.giftsNone)
          else
            for (final gift in gifts) _tile(context, gift),
          Text(l.giftCodeHelp),
          Wrap(
            spacing: VeloraSpacing.sm,
            runSpacing: VeloraSpacing.sm,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              SizedBox(
                width: 260,
                child: TextField(
                  key: const ValueKey('gift-code'),
                  controller: _code,
                  textCapitalization: TextCapitalization.characters,
                  autocorrect: false,
                  onSubmitted: (_) => _redeem(),
                  decoration: InputDecoration(
                    labelText: l.giftCode,
                    hintText: 'XXXX-XXXX-XXXX',
                    errorText: _codeError,
                    errorMaxLines: 3,
                  ),
                ),
              ),
              VeloraButton(
                label: l.giftRedeem,
                icon: Icons.redeem,
                variant: VeloraButtonVariant.secondary,
                isLoading: _redeeming == 'code',
                onPressed: _redeeming == null ? () => _redeem() : null,
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _tile(BuildContext context, Gift gift) {
    final l = context.l10n;
    final theme = Theme.of(context);
    final available = gift.state == GiftState.available;
    return Card.outlined(
      key: ValueKey('gift-${gift.id}'),
      child: Padding(
        padding: const EdgeInsets.all(VeloraSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: VeloraSpacing.xs,
          children: [
            Wrap(
              spacing: VeloraSpacing.sm,
              runSpacing: VeloraSpacing.xs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  l.giftLine(gift.days, gift.planName),
                  style: theme.textTheme.titleMedium,
                ),
                StatusBadge(
                  label: switch (gift.state) {
                    GiftState.available => l.giftStateAvailable,
                    GiftState.redeemed => l.giftStateRedeemed,
                    GiftState.expired => l.giftStateExpired,
                    GiftState.withdrawn => l.giftStateWithdrawn,
                  },
                  tone: available ? StatusTone.success : StatusTone.neutral,
                ),
              ],
            ),
            if (gift.note case final note?) Text(note),
            if (available) ...[
              Text(l.giftRedeemBy(formatDay(context, gift.redeemBy))),
              Text(l.giftWatchOnly),
              VeloraButton(
                label: l.giftRedeem,
                icon: Icons.redeem,
                isLoading: _redeeming == gift.id,
                onPressed: _redeeming == null
                    ? () => _redeem(gift: gift)
                    : null,
              ),
            ],
          ],
        ),
      ),
    );
  }
}
