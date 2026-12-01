import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:veloraug/screens/gifts_section.dart';

import 'support.dart';

Map<String, Object?> gift(String id, {String state = 'available'}) => {
  'id': id,
  'plan_name': 'Velora Duo',
  'days': 5,
  'max_devices': 1,
  'max_streams': 1,
  'note': 'Thanks for watching',
  'redeem_by': '2099-01-05T10:00:00Z',
  'created_at': '2026-12-01T10:00:00Z',
  'state': state,
  'redeemed_at': state == 'redeemed' ? '2026-12-02T10:00:00Z' : null,
};

Future<void> openPlans(WidgetTester tester, FakeApi api) async {
  await pumpApp(tester, api, signedIn: true, size: const Size(900, 2400));
  await goTo(tester, 'Account');
  final row = find.text('Plans & membership').first;
  await tester.ensureVisible(row);
  await tester.tap(row);
  await tester.pumpAndSettle();
}

void main() {
  test('a gift link gives its code, and nothing else does', () {
    expect(
      giftCodeIn(Uri.parse('https://app.veloraug.com/?gift=abcd2345wxyz')),
      'ABCD2345WXYZ',
    );
    expect(
      giftCodeIn(Uri.parse('https://app.veloraug.com/?gift=ABCD-2345-WXYZ')),
      'ABCD-2345-WXYZ',
    );
    for (final link in [
      'https://app.veloraug.com/',
      'https://app.veloraug.com/?gift=',
      'https://app.veloraug.com/?gift=<script>',
      'https://app.veloraug.com/?gift=ABCD',
    ]) {
      expect(giftCodeIn(Uri.parse(link)), isNull, reason: link);
    }
  });

  testWidgets('a gift is redeemed with one tap, and the plan shows it', (
    tester,
  ) async {
    final api = FakeApi()..gifts = [gift('g1'), gift('g0', state: 'expired')];
    await openPlans(tester, api);

    expect(find.text('Gifts'), findsOneWidget);
    expect(find.text('5 days of Velora Duo'), findsNWidgets(2));
    expect(find.text('Ready to redeem'), findsOneWidget);
    expect(find.text('Expired'), findsOneWidget);
    expect(find.text('Thanks for watching'), findsNWidgets(2));
    expect(find.textContaining('For watching only'), findsOneWidget);

    api
      ..gifts = [gift('g1', state: 'redeemed'), gift('g0', state: 'expired')]
      ..myPass = {
        'active': true,
        'current_ends_at': '2099-01-06T09:30:00Z',
        'ends_at': '2099-01-06T09:30:00Z',
        'checking': false,
        'current': {
          'id': 'gift-pass',
          'plan_id': 'velora_duo',
          'plan_name': 'Velora Duo',
          'starts_at': '2030-01-01T09:30:00Z',
          'ends_at': '2099-01-06T09:30:00Z',
          'max_devices': 1,
          'max_streams': 1,
          'kind': 'gift',
          'can_download': false,
        },
        'queued': [],
      };
    final redeem = find.descendant(
      of: find.byKey(const ValueKey('gift-g1')),
      matching: find.text('Redeem'),
    );
    await tester.ensureVisible(redeem);
    await tester.tap(redeem);
    await tester.pumpAndSettle();

    expect(api.redeemed, ['g1']);
    expect(find.textContaining('Gift redeemed: watch from'), findsOneWidget);
    expect(find.text('Redeemed'), findsOneWidget);
    // The membership above loaded again, and shows the gift.
    expect(find.text('Gift'), findsOneWidget);
    expect(find.text('Watch only: no downloads'), findsOneWidget);
  });

  testWidgets('a code is redeemed, and a wrong one says so', (tester) async {
    final api = FakeApi()
      ..redeemStatus = 404
      ..redeemCode = 'not_found';
    await openPlans(tester, api);
    expect(find.text('No gifts yet.'), findsOneWidget);

    final field = find.byKey(const ValueKey('gift-code'));
    await tester.ensureVisible(field);
    // With no gifts listed, the code's is the only Redeem.
    await tester.tap(find.text('Redeem').last);
    await tester.pumpAndSettle();
    expect(find.text("Enter the code from your gift's email."), findsOneWidget);
    expect(api.redeemed, isEmpty);

    await tester.enterText(field, 'abcd-2345-wxyz');
    await tester.tap(find.text('Redeem').last);
    await tester.pumpAndSettle();
    expect(api.redeemed, ['code:abcd-2345-wxyz']);
    expect(find.textContaining("That code isn't right"), findsOneWidget);

    api
      ..redeemStatus = 409
      ..redeemCode = 'redeemed';
    await tester.tap(find.text('Redeem').last);
    await tester.pumpAndSettle();
    expect(find.text('This gift has already been redeemed.'), findsOneWidget);

    api.redeemStatus = 200;
    await tester.tap(find.text('Redeem').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('Gift redeemed'), findsOneWidget);
    expect((tester.widget(field) as TextField).controller!.text, isEmpty);
  });
}
