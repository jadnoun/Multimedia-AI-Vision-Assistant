import 'dart:async';
import 'dart:convert';
import 'dart:io';
import '../models/question_model.dart';
import '../models/session_model.dart';
import 'api_service.dart';

class HttpApiService implements ApiService {
  HttpApiService({
    required String baseUrl,
    this.timeout = const Duration(seconds: 15),
  }) : baseUrl = baseUrl.replaceAll(RegExp(r'/$'), '');

  final String baseUrl;
  final Duration timeout;

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  Future<Map<String, dynamic>> _request({
    required String method,
    required String path,
    Map<String, dynamic>? body,
    required List<int> expectedStatusCodes,
  }) async {
    final client = HttpClient()
      ..connectionTimeout = timeout;

    try {
      final response = await (() async {
        final request = await client
            .openUrl(method, _uri(path))
            .timeout(timeout);

        request.headers.contentType =
            ContentType.json;

        request.headers.set(
          HttpHeaders.acceptHeader,
          'application/json',
        );

        if (body != null) {
          request.write(jsonEncode(body));
        }

        return request.close().timeout(timeout);
      })();

      final responseBody = await response
          .transform(utf8.decoder)
          .join()
          .timeout(timeout);

      if (!expectedStatusCodes.contains(
        response.statusCode,
      )) {
        throw HttpException(
          'API request failed: '
          '$method $path returned '
          '${response.statusCode}. '
          '$responseBody',
        );
      }

      if (responseBody.trim().isEmpty) {
        return <String, dynamic>{};
      }

      final decoded = jsonDecode(responseBody);

      if (decoded is! Map<String, dynamic>) {
        throw const FormatException(
          'API response must be a JSON object.',
        );
      }

      return decoded;
    } on SocketException catch (error) {
      throw HttpException(
        'Cannot connect to FastAPI: $error',
      );
    } on TimeoutException {
      throw TimeoutException(
        'FastAPI request timed out.',
        timeout,
      );
    } finally {
      client.close(force: true);
    }
  }

  // POST /api/v1/sessions
  @override
  Future<SessionModel> createSession(
    CreateSessionRequest request,
  ) async {
    final json = await _request(
      method: 'POST',
      path: '/api/v1/sessions',
      body: request.toJson(),
      expectedStatusCodes: [201],
    );

    return SessionModel.fromJson(json);
  }

  // POST /api/v1/questions
  @override
  Future<QuestionResponse> askQuestion(
    QuestionRequest request,
  ) async {
    final json = await _request(
      method: 'POST',
      path: '/api/v1/questions',
      body: request.toJson(),
      expectedStatusCodes: [200],
    );

    return QuestionResponse.fromJson(json);
  }

  // DELETE /api/v1/sessions/{session_id}
  @override
  Future<void> deleteSession(
    String sessionId,
  ) async {
    await _request(
      method: 'DELETE',
      path:
          '/api/v1/sessions/${Uri.encodeComponent(sessionId)}',
      expectedStatusCodes: [200, 204],
    );
  }
}
