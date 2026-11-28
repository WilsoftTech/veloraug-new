/// Pesapal's payment page, shown inside VeloraUG so the viewer never leaves
/// the app to pay: an in-app web view on Android, and a sandboxed `<iframe>`
/// on the web.
///
/// The page is Pesapal's own. The viewer types their mobile money number or
/// card on it, so VeloraUG still never sees a PIN or a card number. Neither
/// view decides whether a payment went through: only the API's check does.
library;

import 'package:flutter/widgets.dart';

import '../api/pass_api.dart';

export 'pesapal_view_io.dart'
    if (dart.library.js_interop) 'pesapal_view_web.dart';

/// Builds the payment page for [page]. [onReturned] is called once Pesapal
/// sends the viewer back to VeloraUG's return address: on Android the view
/// catches the address, and on the web the return page posts a message.
/// Should neither happen, the app's own checks still notice the payment.
typedef PesapalViewBuilder = Widget Function(
  BuildContext context,
  Uri page,
  Uri apiBaseUrl,
  VoidCallback onReturned,
);

const paymentReturnPath = '/api/v1/passes/return';
const returnedMessage = 'veloraug:pesapal-returned';

bool isReturnAddress(Uri url, Uri apiBaseUrl) =>
    url.hasAuthority &&
    (url.scheme == 'https' || url.scheme == 'http') &&
    url.userInfo.isEmpty &&
    url.origin == apiBaseUrl.origin &&
    url.path == paymentReturnPath;

bool isPaymentReturnMessage(String origin, String message, Uri apiBaseUrl) =>
    origin == apiBaseUrl.origin && message == returnedMessage;

enum PaymentNavigation { allow, returned, useBrowser }

PaymentNavigation paymentNavigation(
  Uri url,
  Uri apiBaseUrl, {
  required bool isMainFrame,
}) {
  if (!isMainFrame) return PaymentNavigation.allow;
  if (isReturnAddress(url, apiBaseUrl)) return PaymentNavigation.returned;
  if (isPesapalPage(url)) return PaymentNavigation.allow;
  return PaymentNavigation.useBrowser;
}
