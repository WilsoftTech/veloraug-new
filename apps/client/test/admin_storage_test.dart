import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:veloraug/admin/storage_view.dart';
import 'package:veloraug/widgets/velora_button.dart';

import 'admin_screens_test.dart' show adminApi;
import 'support.dart';

final _now = DateTime.now().toUtc();
const _gib = 1024 * 1024 * 1024;
String _ago(Duration d) => _now.subtract(d).toIso8601String();

Map<String, Object?> storageJson({
  bool workerOk = true,
  bool paused = false,
  bool withCapacity = true,
  List<Map<String, Object?>> requests = const [],
}) => {
  'capacity': withCapacity
      ? {
          'sampled_at': _ago(const Duration(minutes: 1)),
          'age_seconds': workerOk ? 20 : 900,
          'free_bytes': 300 * _gib,
          'total_bytes': 500 * _gib,
          'used_pct': 40.0,
          'active_uploads': 2,
          'active_owed_bytes': 3 * _gib,
          'stale_uploads': 1,
          'stale_owed_bytes': _gib,
        }
      : null,
  'worker_ok': workerOk,
  'trend': [
    {'at': _ago(const Duration(days: 2)), 'used_pct': 35.0},
    {'at': _ago(const Duration(hours: 1)), 'used_pct': 40.0},
  ],
  'admission': {
    'paused': paused,
    'reason': paused ? 'Storage maintenance' : null,
    'changed_at': _ago(const Duration(hours: 1)),
    'changed_by': 'admin:a1',
  },
  'queue': [
    {'state': 'received', 'count': 12, 'bytes': 13000000000},
    {'state': 'converting', 'count': 1, 'bytes': 1000000000},
    {'state': 'failed', 'count': 2, 'bytes': 2000000000},
  ],
  'failures': [
    {'state': 'failed', 'code': 'output_limit', 'count': 2},
  ],
  'oldest_waiting_seconds': 30 * 3600,
  'deferred': 1,
  'ready_last_24h': 9,
  'alerts': [
    {
      'key': 'queue_age',
      'severity': 'warning',
      'summary': 'Oldest film has waited 30 h to convert',
      'since': _ago(const Duration(hours: 2)),
    },
  ],
  'preview': [
    {
      'category': 'published_leftover',
      'verdict': 'eligible',
      'entries': 3,
      'bytes': 4 * _gib,
      'requestable': true,
    },
    {
      'category': 'orphan',
      'verdict': 'review',
      'entries': 1,
      'bytes': 50000000,
      'requestable': false,
    },
  ],
  'preview_at': _ago(const Duration(minutes: 5)),
  'requests': requests,
  'actions': [],
};

Map<String, Object?> job(
  String id, {
  String state = 'received',
  int? progress,
  int? position,
  bool retry = false,
  bool discard = false,
  String? code,
}) => {
  'id': id,
  'item_id': 'i-$id',
  'edition_id': 'e-$id',
  'title': 'Film $id',
  'kind': 'movie',
  'season': null,
  'episode': null,
  'poster_url': null,
  'state': state,
  'size_bytes': 1500000000,
  'duration_seconds': 5400.0,
  'width': 1920,
  'height': 1080,
  'progress': progress,
  'eta_seconds': progress == null ? null : 600,
  'queue_position': position,
  'attempts': retry ? 3 : 0,
  'failure_code': code,
  'reason': retry ? 'Media conversion exceeded its output limit.' : null,
  'next_attempt_at': null,
  'created_at': _ago(const Duration(hours: 3)),
  'updated_at': _ago(const Duration(minutes: 3)),
  'can_retry': retry,
  'can_discard': discard,
};

/// An admin API with a storage tab, recording what it was asked to do.
(FakeApi, List<String>) storageApi({
  Map<String, Object?>? storage,
  List<Map<String, Object?>>? jobs,
}) {
  final api = adminApi();
  final calls = <String>[];
  var current = storage ?? storageJson();
  final all =
      jobs ??
      [
        job('a', state: 'converting', progress: 40),
        job('b', position: 1, discard: true),
        job('c', state: 'failed', retry: true, code: 'output_limit'),
      ];
  api.admin.addAll({
    'GET /media/storage': (_) {
      calls.add('storage');
      return json(current);
    },
    'GET /media/jobs': (request) {
      calls.add('jobs ${request.url.queryParametersAll['state'] ?? []}');
      return json({'jobs': all, 'total': all.length});
    },
    'POST /media/admission': (request) {
      final body = jsonDecode(request.body) as Map<String, Object?>;
      calls.add('admission ${body['paused']} ${body['reason']}');
      current = storageJson(paused: body['paused'] == true);
      return json(current['admission']);
    },
    'POST /media/originals/c/retry': (_) {
      calls.add('retry c');
      return json(null, 204);
    },
    'POST /media/originals/b/discard': (_) {
      calls.add('discard b');
      return json(null, 204);
    },
    'POST /media/cleanup': (request) {
      final body = jsonDecode(request.body) as Map<String, Object?>;
      calls.add('cleanup ${body['categories']}');
      return json({
        'id': 1,
        'requested_at': _now.toIso8601String(),
        'categories': body['categories'],
        'status': 'pending',
        'detail': null,
        'bytes_freed': null,
        'finished_at': null,
      }, 202);
    },
  });
  return (api, calls);
}

Future<void> openStorage(
  WidgetTester tester,
  FakeApi api, {
  Size size = const Size(1400, 3200),
}) async {
  await pumpApp(tester, api, signedIn: true, size: size);
  await goTo(tester, 'Admin');
  await tester.ensureVisible(find.widgetWithText(Tab, 'Storage'));
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(Tab, 'Storage'));
  await tester.pumpAndSettle();
}

Future<void> tapButton(WidgetTester tester, String label) async {
  final button = find.widgetWithText(VeloraButton, label).last;
  await tester.ensureVisible(button);
  await tester.pumpAndSettle();
  await tester.tap(button);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('shows the disk, the queue, alerts, videos and cleanup', (
    tester,
  ) async {
    final (api, _) = storageApi();
    await openStorage(tester, api);

    expect(find.text('Worker reporting'), findsOneWidget);
    expect(find.text('Uploads open'), findsOneWidget);
    expect(find.text('40%'), findsOneWidget);
    expect(find.text('300 GB free'), findsOneWidget);
    expect(
      find.text('2 uploads in progress still have 3.0 GB to send'),
      findsOneWidget,
    );
    expect(
      find.bySemanticsLabel(RegExp('Disk use went from 35% to 40%')),
      findsOneWidget,
    );
    expect(find.text('Oldest waiting to convert: 30 h'), findsOneWidget);
    expect(find.text('9 ready in the last 24 hours'), findsOneWidget);
    expect(find.text('Oldest film has waited 30 h to convert'), findsOneWidget);
    expect(find.text('Film a'), findsOneWidget);
    // Rounded up, as on Drafts.
    expect(find.text('40% done · 11 min left'), findsOneWidget);
    expect(find.textContaining('Number 1 in the queue'), findsOneWidget);
    expect(find.text('The conversion grew too large'), findsOneWidget);
    // An eligible category can be chosen; one for review can't.
    expect(
      find.widgetWithText(CheckboxListTile, 'Copies of published videos'),
      findsOneWidget,
    );
    expect(
      find.widgetWithText(CheckboxListTile, 'Files with no record'),
      findsNothing,
    );
    expect(find.text('Files with no record'), findsOneWidget);
  });

  testWidgets('a silent worker is said plainly', (tester) async {
    final (api, _) = storageApi(storage: storageJson(workerOk: false));
    await openStorage(tester, api);

    expect(find.text('Worker silent'), findsOneWidget);
    expect(find.textContaining('last reported 15 min ago'), findsOneWidget);
  });

  testWidgets('pausing needs a reason, and resuming asks first', (
    tester,
  ) async {
    final (api, calls) = storageApi();
    await openStorage(tester, api);

    await tapButton(tester, 'Pause uploads');
    final pause = find.descendant(
      of: find.byType(AlertDialog),
      matching: find.widgetWithText(VeloraButton, 'Pause uploads'),
    );
    expect(tester.widget<VeloraButton>(pause).onPressed, isNull);
    await tester.enterText(find.byType(TextField).last, 'Storage maintenance');
    await tester.pump();
    await tester.tap(pause);
    await tester.pumpAndSettle();

    expect(calls, contains('admission true Storage maintenance'));
    expect(find.text('Uploads paused'), findsOneWidget);
    expect(find.text('Paused: Storage maintenance'), findsOneWidget);

    await tapButton(tester, 'Resume uploads');
    await tester.tap(find.widgetWithText(VeloraButton, 'Resume uploads').last);
    await tester.pumpAndSettle();
    expect(calls, contains('admission false null'));
  });

  testWidgets('retry and discard are asked first, then done', (tester) async {
    final (api, calls) = storageApi();
    await openStorage(tester, api);

    await tapButton(tester, 'Retry');
    expect(find.text('Convert this video again?'), findsOneWidget);
    await tester.tap(find.widgetWithText(VeloraButton, 'Retry').last);
    await tester.pumpAndSettle();
    expect(calls, contains('retry c'));
    expect(find.text('Back in the queue'), findsOneWidget);

    await tapButton(tester, 'Discard');
    expect(find.textContaining("This can't be undone"), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(calls, isNot(contains('discard b')));
    await tapButton(tester, 'Discard');
    await tester.tap(find.widgetWithText(VeloraButton, 'Discard').last);
    await tester.pumpAndSettle();
    expect(calls, contains('discard b'));
  });

  testWidgets('cleanup needs a category and the word typed', (tester) async {
    final (api, calls) = storageApi();
    await openStorage(tester, api);

    final delete = find.widgetWithText(VeloraButton, 'Delete selected');
    expect(tester.widget<VeloraButton>(delete).onPressed, isNull);
    final box = find.widgetWithText(
      CheckboxListTile,
      'Copies of published videos',
    );
    await tester.ensureVisible(box);
    await tester.tap(box);
    await tester.pumpAndSettle();
    await tapButton(tester, 'Delete selected');
    expect(find.textContaining('About 4.0 GB is deleted'), findsOneWidget);
    final go = find.descendant(
      of: find.byType(AlertDialog),
      matching: find.widgetWithText(VeloraButton, 'Delete selected'),
    );
    expect(tester.widget<VeloraButton>(go).onPressed, isNull);
    await tester.enterText(find.byType(TextField).last, cleanupConfirmWord);
    await tester.pump();
    await tester.tap(go);
    await tester.pumpAndSettle();

    expect(calls, contains('cleanup [published_leftover]'));
    expect(
      find.text('Cleanup asked for. The server does it within a minute.'),
      findsOneWidget,
    );
  });

  testWidgets('a cleanup already waiting holds the button', (tester) async {
    final (api, _) = storageApi(
      storage: storageJson(
        requests: [
          {
            'id': 4,
            'requested_at': _ago(const Duration(minutes: 1)),
            'categories': ['published_leftover'],
            'status': 'pending',
            'detail': null,
            'bytes_freed': null,
            'finished_at': null,
          },
        ],
      ),
    );
    await openStorage(tester, api);

    expect(find.text('A cleanup is waiting or running.'), findsOneWidget);
    final delete = find.widgetWithText(VeloraButton, 'Delete selected');
    expect(tester.widget<VeloraButton>(delete).onPressed, isNull);
  });

  testWidgets('filters the videos and refreshes by itself', (tester) async {
    final (api, calls) = storageApi();
    await openStorage(tester, api);

    final failed = find.widgetWithText(ChoiceChip, 'Failed');
    await tester.ensureVisible(failed);
    await tester.tap(failed);
    await tester.pumpAndSettle();
    expect(calls.last, 'jobs [failed]');

    final before = calls.where((c) => c == 'storage').length;
    await tester.pump(storageRefreshEvery);
    await tester.pumpAndSettle();
    expect(calls.where((c) => c == 'storage').length, before + 1);
  });

  testWidgets('before the worker reports, says so', (tester) async {
    final (api, _) = storageApi(
      storage: storageJson(withCapacity: false, workerOk: false),
    );
    await openStorage(tester, api);

    expect(find.text("The media worker hasn't reported yet."), findsWidgets);
  });

  testWidgets('fits a narrow phone with large text', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final (api, _) = storageApi();
    await openStorage(tester, api, size: const Size(320, 6000));

    expect(tester.takeException(), isNull);
    expect(find.text('Film c'), findsOneWidget);
  });
}
