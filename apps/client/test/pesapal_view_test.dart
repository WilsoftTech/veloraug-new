import 'package:flutter_test/flutter_test.dart';
import 'package:veloraug/screens/pesapal_view.dart';

void main() {
  final api = Uri.parse('https://api.veloraug.test');
  final callback = Uri.parse(
    'https://api.veloraug.test/api/v1/passes/return?OrderTrackingId=fixture',
  );

  test('the return must match the configured origin and exact path', () {
    expect(isReturnAddress(callback, api), isTrue);
    final local = Uri.parse('http://10.0.2.2:8000');
    expect(isReturnAddress(local.resolve(paymentReturnPath), local), isTrue);
    for (final url in [
      'https://example.test/api/v1/passes/return',
      'http://api.veloraug.test/api/v1/passes/return',
      'https://api.veloraug.test:8443/api/v1/passes/return',
      'https://api.veloraug.test/prefix/api/v1/passes/return',
      'https://api.veloraug.test/api/v1/passes/ipn',
      'https://account@api.veloraug.test/api/v1/passes/return',
    ]) {
      expect(isReturnAddress(Uri.parse(url), api), isFalse, reason: url);
    }
  });

  test('only the API origin can signal the embedded return', () {
    expect(isPaymentReturnMessage(api.origin, returnedMessage, api), isTrue);
    expect(isPaymentReturnMessage(api.origin, 'unrelated', api), isFalse);
    expect(
      isPaymentReturnMessage('https://pay.pesapal.com', returnedMessage, api),
      isFalse,
    );
  });

  test('Android keeps provider navigation and sends external challenge to fallback', () {
    final provider = Uri.parse('https://pay.pesapal.com/checkout');
    final bank = Uri.parse('https://bank.example/3ds/challenge');
    expect(
      paymentNavigation(provider, api, isMainFrame: true),
      PaymentNavigation.allow,
    );
    expect(
      paymentNavigation(callback, api, isMainFrame: true),
      PaymentNavigation.returned,
    );
    expect(
      paymentNavigation(callback, api, isMainFrame: false),
      PaymentNavigation.allow,
    );
    expect(
      paymentNavigation(bank, api, isMainFrame: true),
      PaymentNavigation.useBrowser,
    );
    expect(
      paymentNavigation(bank, api, isMainFrame: false),
      PaymentNavigation.allow,
    );
  });
}
