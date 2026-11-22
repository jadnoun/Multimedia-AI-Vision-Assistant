
import 'dart:async';
import 'dart:convert';
import 'dart:io';

class SessionBridgeService {
  static const String bridgeUrl = String.fromEnvironment(
    'SESSION_BRIDGE_URL',
    defaultValue: '',
  );

  static const String bridgeKey = String.fromEnvironment(
    'SESSION_BRIDGE_KEY',
    defaultValue: '',
  );

  static const Duration _timeout = Duration(seconds: 3);

  Future<void> announceSession(String sessionId) async {
    await _send('POST', sessionId);
  }

  Future<void> clearSession(String sessionId) async {
    await _send('DELETE', sessionId);
  }

  Future<void> _send(String method, String sessionId) async {
    if (bridgeUrl.isEmpty || bridgeKey.isEmpty) {
      return;
    }

    final client = HttpClient()..connectionTimeout = _timeout;

    try {
      final request = await client
          .openUrl(method, Uri.parse(bridgeUrl))
          .timeout(_timeout);

      request.headers.contentType = ContentType.json;
      request.headers.set('x-session-bridge-key', bridgeKey);

      request.write(jsonEncode({
        'session_id': sessionId,
      }));

      final response = await request.close().timeout(_timeout);

      await response.drain<void>().timeout(_timeout);

      if (response.statusCode != HttpStatus.ok) {
        throw HttpException(
          'Session bridge returned HTTP ${response.statusCode}',
        );
      }
    } finally {
      client.close(force: true);
    }
  }
}
