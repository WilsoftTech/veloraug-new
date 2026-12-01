import 'package:flutter/material.dart';

import '../api/admin_api.dart';
import '../l10n/l10n.dart';
import '../theme/tokens.dart';
import '../widgets/status_badge.dart';
import '../widgets/velora_button.dart';
import '../widgets/loading_placeholder.dart';
import '../widgets/velora_text_field.dart';
import 'admin_common.dart';

/// Asks for a gift voucher's plan, days, redeem-by and note, then makes one
/// for each account in [userIds]. Pops with the vouchers made.
Future<List<AdminVoucher>?> showVoucherDialog(
  BuildContext context, {
  required List<String> userIds,
  required List<AdminPassPlan> plans,
}) => showDialog<List<AdminVoucher>>(
  context: context,
  builder: (_) => _VoucherDialog(userIds: userIds, plans: plans),
);

class _VoucherDialog extends StatefulWidget {
  const _VoucherDialog({required this.userIds, required this.plans});

  final List<String> userIds;
  final List<AdminPassPlan> plans;

  @override
  State<_VoucherDialog> createState() => _VoucherDialogState();
}

class _VoucherDialogState extends State<_VoucherDialog> {
  final _form = GlobalKey<FormState>();
  final _days = TextEditingController(text: '7');
  final _within = TextEditingController(text: '30');
  final _note = TextEditingController();
  late String _plan = widget.plans.first.id;
  bool _saving = false;

  @override
  void dispose() {
    _days.dispose();
    _within.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_form.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    final made = await runAdmin(
      context,
      (api) => api.createVouchers(
        widget.userIds,
        planId: _plan,
        days: int.parse(_days.text.trim()),
        redeemWithinDays: int.parse(_within.text.trim()),
        note: _note.text,
      ),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (made != null) Navigator.of(context).pop(made);
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final title = l.voucherGiftTo(widget.userIds.length);
    return AlertDialog(
      title: Text(title),
      scrollable: true,
      content: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: VeloraLayout.readingWidth),
        child: Form(
          key: _form,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: VeloraSpacing.sm,
            children: [
              Text(l.voucherIntro),
              DropdownButtonFormField<String>(
                initialValue: _plan,
                isExpanded: true,
                decoration: InputDecoration(labelText: l.freeDaysPlan),
                items: [
                  for (final plan in widget.plans)
                    DropdownMenuItem(
                      value: plan.id,
                      child: Text(plan.displayName),
                    ),
                ],
                onChanged: (id) => setState(() => _plan = id ?? _plan),
              ),
              VeloraTextField(
                label: l.freeDaysCount,
                controller: _days,
                keyboardType: TextInputType.number,
                validator: (v) => checkNumber(l, v, min: 1, max: 90),
              ),
              VeloraTextField(
                label: l.voucherRedeemWithin,
                controller: _within,
                keyboardType: TextInputType.number,
                validator: (v) => checkNumber(l, v, min: 1, max: 365),
              ),
              VeloraTextField(
                label: l.voucherNote,
                helperText: l.voucherNoteHelp,
                controller: _note,
                maxLines: 2,
                validator: (v) =>
                    (v ?? '').trim().length > 300 ? l.tooLong(300) : null,
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.of(context).pop(),
          child: Text(l.cancel),
        ),
        VeloraButton(
          label: l.voucherSend,
          icon: Icons.card_giftcard,
          isLoading: _saving,
          onPressed: _submit,
        ),
      ],
    );
  }
}

/// Vouchers, newest first, with their state and email, to resend or
/// revoke: every account's, or [userId]'s only.
class VouchersSection extends StatefulWidget {
  const VouchersSection({super.key, this.userId, this.refresh = 0});

  final String? userId;

  /// Changed by the screen above when it made vouchers, to load again.
  final int refresh;

  @override
  State<VouchersSection> createState() => _VouchersSectionState();
}

class _VouchersSectionState extends State<VouchersSection> {
  List<AdminVoucher>? _vouchers;
  VoucherState? _state;
  bool _started = false;
  String? _busy;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_started) {
      _started = true;
      _load();
    }
  }

  @override
  void didUpdateWidget(VouchersSection old) {
    super.didUpdateWidget(old);
    if (old.refresh != widget.refresh || old.userId != widget.userId) _load();
  }

  Future<void> _load() async {
    final api = AdminScope.of(context);
    if (api == null) return;
    try {
      final found = await api.vouchers(userId: widget.userId, state: _state);
      if (mounted) setState(() => _vouchers = found);
    } on AdminException catch (error) {
      if (!mounted) return;
      setState(() => _vouchers = const []);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(adminFailureMessage(context.l10n, error))),
      );
    }
  }

  Future<void> _resend(AdminVoucher voucher) async {
    final l = context.l10n;
    if (!await confirm(
      context,
      title: l.voucherResendTitle,
      message: l.voucherResendMessage,
      action: l.voucherResend,
    )) {
      return;
    }
    if (!mounted) return;
    setState(() => _busy = voucher.id);
    final sent = await runAdmin(
      context,
      (api) => api.resendVoucher(voucher.id),
    );
    if (!mounted) return;
    setState(() => _busy = null);
    if (sent != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            sent.emailState == 'sent' ? l.voucherResent : l.voucherEmailFailed,
          ),
        ),
      );
    }
    await _load();
  }

  Future<void> _revoke(AdminVoucher voucher) async {
    final l = context.l10n;
    if (!await confirm(
      context,
      title: l.voucherRevokeTitle,
      message: l.voucherRevokeMessage,
      action: l.voucherRevoke,
      danger: true,
    )) {
      return;
    }
    if (!mounted) return;
    setState(() => _busy = voucher.id);
    await runAdmin(
      context,
      (api) => api.revokeVoucher(voucher.id),
      done: l.voucherRevoked,
    );
    if (!mounted) return;
    setState(() => _busy = null);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final vouchers = _vouchers;
    final dates = MaterialLocalizations.of(context);
    String date(DateTime at) => dates.formatMediumDate(at.toLocal());
    return AdminSection(
      title: l.vouchersTitle,
      children: [
        Wrap(
          spacing: VeloraSpacing.xs,
          runSpacing: VeloraSpacing.xs,
          children: [
            for (final (state, label) in [
              (null, l.paymentsFilterAll),
              (VoucherState.available, l.giftStateAvailable),
              (VoucherState.redeemed, l.giftStateRedeemed),
              (VoucherState.expired, l.giftStateExpired),
              (VoucherState.revoked, l.giftStateWithdrawn),
            ])
              ChoiceChip(
                label: Text(label),
                selected: _state == state,
                onSelected: (_) {
                  setState(() => _state = state);
                  _load();
                },
              ),
          ],
        ),
        if (vouchers == null)
          const Center(child: VeloraSpinner(size: 24))
        else if (vouchers.isEmpty)
          Text(l.vouchersNone)
        else
          for (final voucher in vouchers)
            ListTile(
              key: ValueKey('voucher-${voucher.id}'),
              contentPadding: EdgeInsets.zero,
              title: Text(
                [
                  l.giftLine(voucher.days, voucher.planName),
                  if (widget.userId == null)
                    voucher.contact ?? l.accountShort(voucher.userId),
                ].join(' · '),
              ),
              subtitle: Text(
                [
                  l.voucherMade(date(voucher.createdAt)),
                  if (voucher.state == VoucherState.available)
                    l.giftRedeemBy(date(voucher.redeemBy)),
                  if (voucher.redeemedAt case final at?)
                    l.voucherRedeemedOn(date(at)),
                  switch (voucher.emailState) {
                    'sent' => l.voucherEmailSent,
                    'failed' => l.voucherEmailFailedShort,
                    _ => l.voucherEmailWaiting,
                  },
                  ?voucher.note,
                ].join(' · '),
              ),
              trailing: Wrap(
                spacing: VeloraSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  StatusBadge(
                    label: switch (voucher.state) {
                      VoucherState.available => l.giftStateAvailable,
                      VoucherState.redeemed => l.giftStateRedeemed,
                      VoucherState.expired => l.giftStateExpired,
                      VoucherState.revoked => l.giftStateWithdrawn,
                    },
                    tone: switch (voucher.state) {
                      VoucherState.available => StatusTone.info,
                      VoucherState.redeemed => StatusTone.success,
                      _ => StatusTone.neutral,
                    },
                  ),
                  if (voucher.state == VoucherState.available) ...[
                    IconButton(
                      tooltip: l.voucherResend,
                      icon: const Icon(Icons.forward_to_inbox),
                      onPressed: _busy == null ? () => _resend(voucher) : null,
                    ),
                    IconButton(
                      tooltip: l.voucherRevoke,
                      icon: const Icon(Icons.block),
                      onPressed: _busy == null ? () => _revoke(voucher) : null,
                    ),
                  ],
                ],
              ),
            ),
      ],
    );
  }
}
