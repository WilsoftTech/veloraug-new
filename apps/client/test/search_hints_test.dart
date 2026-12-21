// Search's wording and examples: Phase 8 of docs/ai-search/.
//
// The screen invites descriptions only while the server's status says AI
// search understands them. Otherwise, including against a server older
// than this, it reads exactly as before.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:veloraug/l10n/app_localizations_en.dart';
import 'package:veloraug/screens/search_screen.dart';

import 'support.dart';

final l = AppLocalizationsEn();

FakeApi withStatus({bool? describes}) {
  final api = FakeApi()
    ..editions.addAll([card('m1', title: 'Fast X', vj: 'VJ Junior')]);
  if (describes != null) {
    api.status = {
      'maintenance': false,
      'maintenance_message': '',
      'support_email': '',
      'support_phone': '',
      'support_whatsapp': '',
      'search_describes': describes,
    };
  }
  return api;
}

Finder get _examples => find.byType(ActionChip);

void main() {
  group('without AI search', () {
    for (final (name, describes) in [
      ('an older server, with no status', null),
      ('a server with AI search off', false),
    ]) {
      testWidgets('$name: search reads as before', (tester) async {
        await pumpApp(tester, withStatus(describes: describes));
        await goTo(tester, 'Search');

        expect(find.text(l.searchLabel), findsOneWidget);
        expect(find.text(l.searchDescribeLabel), findsNothing);
        expect(find.text(l.searchIdleTitle), findsOneWidget);
        expect(find.text(l.searchIdleMessage(minSearchLength)), findsOneWidget);
        expect(_examples, findsNothing);

        await tester.enterText(find.byType(TextField), 'zzz');
        await tester.pump(searchDelay);
        await tester.pumpAndSettle();
        expect(find.text(l.searchNoneMessage('zzz')), findsOneWidget);
      });
    }
  });

  group('with AI search', () {
    testWidgets('the box and the empty screen invite descriptions', (
      tester,
    ) async {
      await pumpApp(tester, withStatus(describes: true));
      await goTo(tester, 'Search');

      expect(find.text(l.searchDescribeLabel), findsOneWidget);
      expect(find.text(l.searchDescribeIdleTitle), findsOneWidget);
      expect(find.text(l.searchDescribeIdleMessage), findsOneWidget);
      expect(_examples, findsNWidgets(3));

      final field = tester.widget<TextField>(find.byType(TextField));
      expect(field.decoration!.hintText, l.searchDescribeHint);
      expect(
        l.searchDescribeHint,
        'Search movies, series, VJs or describe what you want to watch…',
      );
    });

    testWidgets('an example is searched at once when tapped', (tester) async {
      final api = withStatus(describes: true);
      await pumpApp(tester, api);
      await goTo(tester, 'Search');

      await tester.tap(find.text(l.searchExampleFunny));
      await tester.pumpAndSettle();

      expect(api.searches.single.queryParameters['q'], l.searchExampleFunny);
      final field = tester.widget<TextField>(find.byType(TextField));
      expect(field.controller!.text, l.searchExampleFunny);
      expect(_examples, findsNothing);
      expect(
        find.text(l.searchDescribeNoneMessage(l.searchExampleFunny)),
        findsOneWidget,
      );
    });

    testWidgets('a title still finds the title', (tester) async {
      final api = withStatus(describes: true);
      await pumpApp(tester, api);
      await goTo(tester, 'Search');

      await tester.enterText(find.byType(TextField), 'fast');
      await tester.pump(searchDelay);
      await tester.pumpAndSettle();

      expect(api.searches.single.queryParameters['q'], 'fast');
      expect(find.text(l.searchResultCount(1, 'fast')), findsOneWidget);
    });

    testWidgets('clearing the box brings the examples back', (tester) async {
      await pumpApp(tester, withStatus(describes: true));
      await goTo(tester, 'Search');

      await tester.enterText(find.byType(TextField), 'fast');
      await tester.pump(searchDelay);
      await tester.pumpAndSettle();
      expect(_examples, findsNothing);

      await tester.tap(find.byTooltip(l.clearSearch));
      await tester.pumpAndSettle();
      expect(_examples, findsNWidgets(3));
    });

    testWidgets('the examples fit a small phone', (tester) async {
      await pumpApp(
        tester,
        withStatus(describes: true),
        size: const Size(320, 640),
      );
      await goTo(tester, 'Search');
      expect(_examples, findsNWidgets(3));
      expect(tester.takeException(), isNull);
    });
  });

  test('the status reads search_describes, false when absent', () async {
    final on = withStatus(describes: true);
    expect((await on.catalogue().status()).searchDescribes, isTrue);
    final older = withStatus(describes: true)
      ..status!.remove('search_describes');
    expect((await older.catalogue().status()).searchDescribes, isFalse);
    final odd = withStatus(describes: true)
      ..status!['search_describes'] = 'yes';
    expect((await odd.catalogue().status()).searchDescribes, isFalse);
  });
}
