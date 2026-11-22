
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'package:ai_vision_assistant/models/question_model.dart';
import 'package:ai_vision_assistant/models/session_model.dart';
import 'package:ai_vision_assistant/services/http_api_service.dart';

void main() {
  test('HttpApiService communicates with a local test server', () async {
    // Start a temporary HTTP server on this laptop.
    final server = await HttpServer.bind(
      InternetAddress.loopbackIPv4,
      0,
    );

    addTearDown(() async {
      await server.close(force: true);
    });

    final receivedPaths = <String>[];

    server.listen((request) async {
      receivedPaths.add(
        '${request.method} ${request.uri.path}',
      );

      request.response.headers.contentType =
          ContentType.json;

      if (request.method == 'POST' &&
          request.uri.path == '/api/v1/sessions') {
        final body = jsonDecode(
          await utf8.decoder.bind(request).join(),
        ) as Map<String, dynamic>;

        expect(body['language'], 'en');
        expect(body['device_name'], 'Motorola Moto G 5G');

        request.response.statusCode = 201;
        request.response.write(jsonEncode({
          'session_id': 'test_session_123',
          'language': 'en',
          'created_at': '2026-11-21T10:00:00Z',
        }));
      } else if (request.method == 'POST' &&
          request.uri.path == '/api/v1/questions') {
        final body = jsonDecode(
          await utf8.decoder.bind(request).join(),
        ) as Map<String, dynamic>;

        expect(body['session_id'], 'test_session_123');
        expect(body['question'], 'What is in front of me?');
        expect(body['language'], 'en');

        request.response.statusCode = 200;
        request.response.write(jsonEncode({
          'answer': 'This is a simulated test answer.',
          'language': 'en',
          'uncertain': true,
          'frame_ids': <int>[],
          'created_at': '2026-11-21T10:00:01Z',
        }));
      } else if (request.method == 'DELETE' &&
          request.uri.path ==
              '/api/v1/sessions/test_session_123') {
        request.response.statusCode = 204;
      } else {
        request.response.statusCode = 404;
        request.response.write(
          jsonEncode({'detail': 'Not found'}),
        );
      }

      await request.response.close();
    });

    final api = HttpApiService(
      baseUrl: 'http://127.0.0.1:${server.port}',
    );

    // 1. Test real HTTP session creation.
    final session = await api.createSession(
      const CreateSessionRequest(
        language: 'en',
        deviceName: 'Motorola Moto G 5G',
      ),
    );

    expect(session.sessionId, 'test_session_123');
    expect(session.language, 'en');

    // 2. Test real HTTP question/answer exchange.
    final reply = await api.askQuestion(
      QuestionRequest(
        sessionId: session.sessionId,
        question: 'What is in front of me?',
        language: 'en',
      ),
    );

    expect(reply.answer, 'This is a simulated test answer.');
    expect(reply.uncertain, true);
    expect(reply.frameIds, isEmpty);

    // 3. Test real HTTP session deletion.
    await api.deleteSession(session.sessionId);

    expect(receivedPaths, [
      'POST /api/v1/sessions',
      'POST /api/v1/questions',
      'DELETE /api/v1/sessions/test_session_123',
    ]);
  });
}
